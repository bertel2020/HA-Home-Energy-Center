"""The client of the Zeitarchiv integration, as the Energy Center asks it.

Zeitarchiv's app answers one counter request at a time and turns a second one down (429). So every
counter request of the Energy Center to one client goes through one lock, and a request that was
turned down anyway is asked again after a short wait, before the caller falls back to Home Assistant.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from functools import partial
import inspect
import json
import logging
from pathlib import Path
from typing import Any, NamedTuple

from homeassistant.core import HomeAssistant

from .archive import ARCHIVE_DOMAIN
from .const import CONF_ZA_ENTRY, DOMAIN

_LOGGER = logging.getLogger(__name__)

TIMEOUT_S = 70  # a year of months takes the app a while on a small machine
RETRY_WAITS_S = (2.0, 5.0)  # after a 429: the app was busy with another request
LOCKS = f"{DOMAIN}_zeitarchiv_locks"
# Who asks, as Zeitarchiv's app lists it under Settings -> Connection ("Requests through the integration"). Its client
# sends it along where it knows the parameter caller; an older one is asked without it.
CALLER = f"Home Energy Center {json.loads((Path(__file__).parent / 'manifest.json').read_text(encoding='utf-8'))['version']}"


class Found(NamedTuple):
    """A loaded Zeitarchiv entry and what its client can do."""

    entry: Any
    client: Any
    energy: bool  # GET /api/energy (counters)
    months: bool  # GET /api/energy/months (the dashboard's months)
    gaps_param: bool  # get_energy(..., gaps=False): the answer without the list of gaps


def chosen(conf: dict[str, Any]) -> str | None:
    """The id of the Zeitarchiv entry the setting names; None: the first one that is loaded."""
    value = conf.get(CONF_ZA_ENTRY)
    return value if isinstance(value, str) and value else None


def find(hass: HomeAssistant, need: str = "get_energy", entry_id: str | None = None) -> Found | None:
    """The first loaded Zeitarchiv entry whose client has `need`; None without one.

    With `entry_id` only that entry counts: when it is not loaded there is none (no other one takes its place)."""
    for entry in hass.config_entries.async_loaded_entries(ARCHIVE_DOMAIN):
        if entry_id is not None and entry.entry_id != entry_id:
            continue
        client = getattr(getattr(entry, "runtime_data", None), "client", None)
        if not callable(getattr(client, need, None)):
            continue
        energy = getattr(client, "get_energy", None)
        return Found(entry, client, callable(energy), callable(getattr(client, "get_energy_months", None)), _takes(energy, "gaps"))
    return None


def _takes(fn: Any, name: str) -> bool:
    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False
    return name in params or any(p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values())


def with_caller(fn: Callable[..., Any]) -> Callable[..., Any]:
    """The client's call, naming the Energy Center where the client knows the parameter caller."""
    return partial(fn, caller=CALLER) if _takes(fn, "caller") else fn


def lock(hass: HomeAssistant, client: Any) -> asyncio.Lock:
    """One lock per client for every counter request of the Energy Center."""
    locks: dict[int, tuple[Any, asyncio.Lock]] = hass.data.setdefault(LOCKS, {})
    held = locks.get(id(client))
    if held is None or held[0] is not client:  # the id of a client that is gone may be taken again
        held = locks[id(client)] = (client, asyncio.Lock())
    return held[1]


def kind(err: BaseException) -> str:
    """What went wrong, as the balance tells it: offline, busy, auth, outdated or setup."""
    status = getattr(err, "status", None)
    if status == 401 or "ZeitarchivAuthError" in {c.__name__ for c in type(err).__mro__}:
        return "auth"
    if status == 429:
        return "busy"
    if status == 409:
        return "setup"
    if getattr(err, "route_missing", False) or status in (400, 404):
        return "outdated"
    return "offline"


def error_text(err: BaseException) -> str:
    """The kind of error only, for a report: nothing of the connection itself."""
    status = getattr(err, "status", None)
    return f"{type(err).__name__} {status}" if status else type(err).__name__


async def _once(hass: HomeAssistant, client: Any, call: Callable[[], Any], timeout: float) -> dict[str, Any]:
    """One request under the client's lock. After a timeout (or a cancel) the thread still asks the app,
    so the lock stays taken until it is done; else the next request would meet a busy app."""
    guard = lock(hass, client)
    await guard.acquire()
    future: asyncio.Future[Any] | None = None
    try:
        future = hass.async_add_executor_job(call)
        async with asyncio.timeout(timeout):
            return await asyncio.shield(future)
    finally:
        if future is None or future.done():
            guard.release()
        else:
            def _free(done: asyncio.Future[Any]) -> None:
                if not done.cancelled():
                    done.exception()  # nobody waits for it any more; keep the loop's log free of "never retrieved"
                guard.release()

            future.add_done_callback(_free)


async def async_energy(hass: HomeAssistant, found: Found, entity_ids: Sequence[str], resolution: str, start: Any, end: Any,
                       tz: str | None = None, *, gaps: bool = True, waits: Sequence[float] = RETRY_WAITS_S,
                       sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep, timeout: float = TIMEOUT_S) -> dict[str, Any]:
    """GET /api/energy through the client, one request at a time; a 429 is asked again after each of `waits`.

    `gaps=False` leaves the list of gaps out where the client knows the parameter. Errors are the client's own."""
    ask = with_caller(found.client.get_energy)
    args: tuple[Any, ...] = (list(entity_ids), resolution, start, end) + ((tz,) if tz is not None else ())
    call: Callable[[], Any]
    if not gaps and found.gaps_param:
        call = lambda: ask(*args, gaps=False)  # noqa: E731
    else:
        call = lambda: ask(*args)  # noqa: E731
    return await _retrying(hass, found.client, call, waits, sleep, timeout)


async def async_call(hass: HomeAssistant, found: Found, fn: Callable[..., Any], *args: Any, waits: Sequence[float] = RETRY_WAITS_S,
                     sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep, timeout: float = TIMEOUT_S) -> Any:
    """Any other call of the client (the months of a year) under the same lock and with the same asking again after a 429."""
    return await _retrying(hass, found.client, lambda: fn(*args), waits, sleep, timeout)


async def _retrying(hass: HomeAssistant, client: Any, call: Callable[[], Any], waits: Sequence[float],
                    sleep: Callable[[float], Awaitable[Any]], timeout: float) -> Any:
    tries = [*waits, None]
    for wait in tries:
        try:
            return await _once(hass, client, call, timeout)
        except Exception as err:
            if wait is None or getattr(err, "status", None) != 429:
                raise
            _LOGGER.debug("Zeitarchiv is busy, asking again in %s s", wait)
        await sleep(wait)
    raise RuntimeError("unreachable")  # pragma: no cover
