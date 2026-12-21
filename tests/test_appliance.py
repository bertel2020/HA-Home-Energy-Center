"""Appliances with a start window: runs, the learnt programme and the best start."""

import pytest

from custom_components.home_energy_center.appliance import (
    Program, Run, Slot, best_start, find_runs, last_start, learn, manual_program, run_cost, take,
)

M = 60.0  # one minute in seconds


def _wash(t0: float) -> list[tuple[float, float]]:
    """A 90-minute wash: 30 min heating at 2000 W, a 5-minute soak, 55 min at 200 W."""
    return [(t0, 2000.0), (t0 + 30 * M, 2.0), (t0 + 35 * M, 200.0), (t0 + 90 * M, 1.0)]


def test_a_run_with_a_short_pause_is_one_run() -> None:
    runs = find_runs(_wash(0.0), until=200 * M)
    assert len(runs) == 1
    r = runs[0]
    assert r.start == 0.0 and r.end == 90 * M
    assert r.wh == pytest.approx(1000 + 2 * 5 / 60 + 200 * 55 / 60)  # the soak at 2 W counts too
    # Quarters from the start: two of heating, then the soak and the spin.
    assert r.quarters[0] == pytest.approx(500) and r.quarters[1] == pytest.approx(500)
    assert len(r.quarters) == 6


def test_a_run_still_going_or_just_ended_is_left_out() -> None:
    assert find_runs(_wash(0.0), until=95 * M) == []  # off for only 5 minutes
    assert find_runs(_wash(0.0)[:2], until=20 * M) == []
    assert len(find_runs(_wash(0.0), until=100 * M)) == 1


def test_two_runs_a_blip_and_an_outage() -> None:
    samples = [*_wash(0.0), (300 * M, 80.0), (301 * M, 0.0), *_wash(600 * M)]
    runs = find_runs(samples, until=900 * M)
    assert [r.start for r in runs] == [0.0, 600 * M]  # the minute at 80 W is no programme
    # An unavailable reading counts as off: the run ends there.
    cut = [(0.0, 2000.0), (20 * M, None), (60 * M, 5.0)]
    assert [r.end for r in find_runs(cut, until=90 * M)] == [20 * M]


def test_the_programme_is_the_median_run_with_its_shape() -> None:
    runs = [find_runs(_wash(0.0), until=200 * M)[0]] * 3
    short = Run(start=0.0, end=60 * M, wh=600.0, quarters=[150.0] * 4)
    prog = learn([*runs, short])
    assert prog is not None and prog.runs == 4
    assert prog.seconds == 90 * M and len(prog.profile) == 6
    assert prog.profile[0] > prog.profile[-1]  # heating first
    assert prog.wh == pytest.approx(runs[0].wh, rel=0.01)
    assert learn([]) is None


def test_only_the_latest_runs_teach() -> None:
    old = Run(0.0, 4 * 3600, 4000.0, [250.0] * 16)
    new = Run(0.0, 30 * M, 500.0, [250.0, 250.0])
    assert learn([old] * 5 + [new] * 10).seconds == 30 * M


def test_a_programme_set_by_hand() -> None:
    prog = manual_program(150, 1.0)
    assert prog is not None and len(prog.profile) == 10 and prog.wh == pytest.approx(1000) and prog.runs == 0
    assert manual_program(0, 1.0) is None and manual_program(60, 0) is None


def _day(sun: list[float], price: float = 0.30) -> list[Slot]:
    return [Slot(w, price) for w in sun]


def test_it_waits_for_the_sun() -> None:
    prog = Program(profile=[500.0, 500.0], seconds=30 * M)
    slots = _day([0, 0, 0, 2000, 2000, 2000, 0, 0])
    plan = best_start(prog, slots, latest=6)
    assert plan.index == 3 and plan.cost == 0 and plan.sun_share == 1
    assert plan.now_cost == pytest.approx(0.30) and plan.now_sun_share == 0
    assert plan.saving == pytest.approx(0.30) and not plan.late


def test_the_heater_goes_where_the_sun_is_strongest() -> None:
    prog = Program(profile=[500.0, 50.0], seconds=30 * M)
    # Sun only in slot 2: the heavy quarter must land there, not the light one.
    plan = best_start(prog, _day([0, 0, 2000, 0, 0]), latest=3)
    assert plan.index == 2


def test_the_cheapest_quarters_without_sun_and_earlier_on_a_tie() -> None:
    prog = Program(profile=[250.0], seconds=15 * M)
    slots = [Slot(0, 0.40), Slot(0, 0.20), Slot(0, 0.30), Slot(0, 0.20)]
    assert best_start(prog, slots, latest=3).index == 1
    assert best_start(prog, _day([0, 0, 0]), latest=2).index == 0  # nothing to win: now
    # Unknown weights count as nothing: only the sun decides.
    assert best_start(prog, [Slot(0, None), Slot(1500, None)], latest=1).index == 1


def test_the_deadline() -> None:
    prog = Program(profile=[250.0] * 4, seconds=60 * M)
    t0 = 1000 * M
    assert last_start(t0, t0 + 2 * 3600, prog) == 4  # start at 1:00 at the latest, done at 2:00
    assert last_start(t0, t0 + 59 * M, prog) < 0
    sun = _day([0, 0, 0, 0, 0, 0, 3000, 3000, 3000, 3000])
    assert best_start(prog, sun, latest=4).index == 4  # as much of the late sun as the deadline allows
    late = best_start(prog, sun, latest=-1)
    assert late.index == 0 and late.late
    # Not enough forecast for even one run.
    assert best_start(prog, sun[:3], latest=5) is None
    # The deadline beyond the forecast: only starts the slots can tell about.
    assert best_start(prog, sun, latest=50).index == 6


def test_a_planned_run_leaves_less_sun_for_the_next() -> None:
    prog = Program(profile=[500.0, 500.0], seconds=30 * M)
    slots = _day([0, 2000, 2000, 2000, 2000, 0])
    first = best_start(prog, slots, latest=4)
    assert first.index == 1
    rest = take(prog, slots, first.index)
    assert [s.surplus_w for s in rest] == [0, 0, 0, 2000, 2000, 0]
    assert slots[1].surplus_w == 2000  # the input is left alone
    assert best_start(prog, rest, latest=4).index == 3
    assert run_cost(prog.profile, rest, 1) == (pytest.approx(0.30), 0.0)


async def test_the_settings_of_appliances_are_checked(hass, hass_ws_client) -> None:
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.home_energy_center.const import DOMAIN

    w = {"unit_of_measurement": "W"}
    hass.states.async_set("sensor.grid", "100", w)
    hass.states.async_set("sensor.washer", "0", w)
    hass.states.async_set("sensor.dish", "0", w)
    hass.states.async_set("button.washer_start", "unknown")
    hass.states.async_set("switch.dish_plug", "on")
    hass.states.async_set("binary_sensor.washer_remote", "off")
    hass.states.async_set("switch.rod", "off")
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)

    async def save(extra: dict) -> dict:
        await client.send_json_auto_id({"type": "home_energy_center/config/set", "config": {"grid_power": "sensor.grid", **extra}})
        return (await client.receive_json())["result"]

    two = {"appliances": ["sensor.washer", "sensor.dish"]}
    ok = await save({**two, "appliance_setup": {
        "sensor.washer": {"start": "button.washer_start", "ready": "binary_sensor.washer_remote", "finish": 18, "prefer": "sun"},
        "sensor.dish": {"start": "switch.dish_plug", "off_after": True, "minutes": 150, "kwh": 1.1},
    }})
    assert ok["ok"] is True
    assert entry.options["appliance_setup"]["sensor.dish"]["off_after"] is True
    # Only a notification: no start entity at all.
    assert (await save({**two, "appliance_setup": {"sensor.dish": {"finish": 7}}}))["ok"] is True

    def errors(setup: dict, **more) -> dict:
        return save({**two, **more, "appliance_setup": setup})

    assert (await errors({"sensor.other": {"finish": 18}}))["errors"] == {"appliance_setup": "invalid"}
    assert (await errors({"sensor.washer": {"start": "sensor.grid"}}))["errors"] == {"ap~start~sensor.washer": "invalid"}
    assert (await errors({"sensor.washer": {"start": "button.gone"}}))["errors"] == {"ap~start~sensor.washer": "entity_not_found"}
    assert (await errors({"sensor.washer": {"ready": "switch.rod"}}))["errors"] == {"ap~ready~sensor.washer": "invalid"}
    assert (await errors({"sensor.washer": {"finish": 24}}))["errors"] == {"ap~finish~sensor.washer": "invalid"}
    assert (await errors({"sensor.washer": {"prefer": "fast"}}))["errors"] == {"ap~prefer~sensor.washer": "invalid"}
    # One socket starts one appliance, and not one the surplus control switches too.
    same = {"sensor.washer": {"start": "switch.dish_plug"}, "sensor.dish": {"start": "switch.dish_plug"}}
    assert set((await errors(same))["errors"]) == {"ap~start~sensor.washer", "ap~start~sensor.dish"}
    assert (await errors({"sensor.washer": {"start": "switch.rod"}}, switched=["switch.rod"]))["errors"] == {"ap~start~sensor.washer": "duplicate"}
    assert (await save({"appliances": ["sensor.washer", "sensor.washer"]}))["errors"] == {"appliances": "duplicate"}
