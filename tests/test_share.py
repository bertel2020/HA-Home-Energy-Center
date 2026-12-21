"""Several wallboxes share the sun, the load limit's room and the §14a allowance in their order."""

from __future__ import annotations

from custom_components.home_energy_center.share import Draw, grid_used, room_used, sun_extra


def test_one_wallbox_sees_what_it_saw_alone() -> None:
    draws = [Draw(ev_w=4000.0, claim_w=4000.0, grid_w=500.0, driven=True)]
    assert sun_extra(draws, 0) == 0 and room_used(draws, 0) == 0 and grid_used(draws, 0) == 0


def test_the_first_gets_the_sun_and_the_second_what_is_left() -> None:
    # 6 kW go out to the grid while the second car takes 2 kW: alone, each would see 6 kW (+ its own draw).
    # Grid -6000, first 0 W, second 2000 W: the pool is 8 kW.
    first = Draw(ev_w=0.0, claim_w=4140.0, driven=True)  # it decided on 6 A on three phases
    second = Draw(ev_w=2000.0, claim_w=2000.0, driven=True)
    draws = [first, second]
    own_first, own_second = 0.0 + 6000.0, 2000.0 + 6000.0  # available_w of each alone
    assert own_first + sun_extra(draws, 0) == 8000.0  # all of the pool
    assert own_second + sun_extra(draws, 1) == 8000.0 - 4140.0  # what the first left


def test_a_wallbox_the_energy_center_does_not_drive_is_house_load() -> None:
    draws = [Draw(ev_w=0.0, claim_w=0.0, driven=True), Draw(ev_w=3000.0, claim_w=3000.0, driven=False)]
    assert sun_extra(draws, 0) == 0.0 and room_used(draws, 1) == 0.0


def test_room_and_allowance_go_to_the_first_one_first() -> None:
    draws = [Draw(ev_w=1000.0, claim_w=4000.0, grid_w=3000.0, driven=True),
             Draw(ev_w=0.0, claim_w=0.0, driven=True),
             Draw(ev_w=500.0, claim_w=200.0, grid_w=200.0, driven=True)]
    assert room_used(draws, 0) == 0 and room_used(draws, 1) == 3000.0 and room_used(draws, 2) == 3000.0
    assert grid_used(draws, 1) == 3000.0 and grid_used(draws, 2) == 3000.0
    assert room_used(draws + [Draw(ev_w=0.0)], 3) == 3000.0  # going down frees nothing before it happened
