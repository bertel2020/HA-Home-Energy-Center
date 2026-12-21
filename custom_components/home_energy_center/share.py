"""Several wallboxes share the sun, the room under the load limit and the grid operator's allowance.

Plain Python without Home Assistant imports. The wallboxes take turns in their order (the first
one first). Each one sees what it would see alone, corrected by the others:

- Sun: alone, a wallbox counts every other wallbox's draw as the house's. Shared, the draw of
  the others the Energy Center drives belongs to the pool, less what the ones before it claimed.
- Load limit: the room the meter shows, less what the ones before it add to their draw.
- §14a: the allowance from the grid, less what the ones before it take from the grid.

With one wallbox every correction is 0: it sees exactly what it saw before.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class Draw:
    """One wallbox as the others see it."""

    ev_w: float  # what it draws now
    claim_w: float = 0.0  # what it decided to draw at its last turn
    grid_w: float = 0.0  # what of that comes from the grid (beyond the sun it had)
    driven: bool = False  # the Energy Center drives it: its draw is part of the pool


def sun_extra(draws: list[Draw], me: int) -> float:
    """W to add to wallbox ``me``'s own solar figure: the others' draw, less the claims before it."""
    extra = 0.0
    for i, d in enumerate(draws):
        if i == me or not d.driven:
            continue
        extra += d.ev_w
        if i < me:
            extra -= d.claim_w
    return extra


def room_used(draws: list[Draw], me: int) -> float:
    """W of the load limit's room the wallboxes before ``me`` take by drawing more than now."""
    return sum(max(0.0, d.claim_w - d.ev_w) for d in draws[:me] if d.driven)


def grid_used(draws: list[Draw], me: int) -> float:
    """W of the grid operator's allowance the wallboxes before ``me`` take."""
    return sum(d.grid_w for d in draws[:me] if d.driven)
