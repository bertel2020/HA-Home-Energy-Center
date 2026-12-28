"""The prepayment check: the billing year, the forecast, the bonus and what the payment should be."""

from datetime import date, timedelta

import pytest

from custom_components.home_energy_center.prepay import (
    DayUse, add_month, current, evaluate, payments, plus_months, ten, usual_price, year_begin,
)

TODAY = date(2026, 12, 28)


def days(kwh=10.0, first=date(2025, 12, 28), price=0.3, last=TODAY):
    out, d = {}, first
    while d < last:
        k = kwh(d) if callable(kwh) else kwh
        if k is not None:
            out[d] = DayUse(k, k * price, 24)
        d += timedelta(days=1)
    return out


def cfg(eur=100.0, start="2026-04-01", n=12, **more):
    return {"start": start, "n": n, "pays": [{"from": start, "eur": eur}], "year_kwh": None, "bonus": None, **more}


def check(c, use=None, today=TODAY, price=0.3, base=10.0):
    return evaluate(c, days() if use is None else use, today, lambda d: price, lambda d: base)


def bonus(value, kind="pct", base="use", how="bill", year="2026-04-01"):
    return {"kind": kind, "value": value, "base": base, "how": how, "year": year}


def test_the_billing_year() -> None:
    assert year_begin(date(2026, 4, 1), TODAY) == date(2026, 4, 1)
    assert year_begin(date(2023, 4, 12), TODAY) == date(2026, 4, 12)
    assert year_begin(date(2023, 12, 29), TODAY) == date(2025, 12, 29)
    assert year_begin(date(2025, 12, 28), TODAY) == TODAY
    assert year_begin(date(2024, 2, 29), date(2027, 1, 5)) == date(2026, 2, 28)
    assert plus_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert [ten(x) for x in (145, 144.9, -145, -146)] == [150, 140, -140, -150]


def test_a_year_that_costs_more_than_is_paid() -> None:
    # 365 days of 3 EUR and 12 base fees: 1215 EUR against 12 payments of 85 EUR.
    x = check(cfg(85))
    assert (x["state"], x["kind"], x["total"], x["paid"], x["diff"]) == ("result", "more", 1220, 1020, 200)
    assert (x["begin"], x["end"], x["next"]) == ("2026-04-01", "2027-03-31", "2027-04-01")
    assert (x["paid_n"], x["left"], x["paid_now"]) == (9, 3, 765)
    assert x["fit"] == 102  # 1215 / 12 = 101.25
    assert x["even"] == 152  # 85 and a third of 200
    # 271 whole days since April and nine base fees, the last for 27 of 31 days.
    assert x["so_far"] == pytest.approx(271 * 3 + 80 + 10 * 27 / 31, abs=0.01)
    assert [m["state"] for m in x["months"]] == ["past"] * 8 + ["now"] + ["next"] * 3
    assert sum(m["eur"] for m in x["months"]) == pytest.approx(1215)
    assert x["range"] == ten(94 * 3 * 0.15) and x["gaps"] == 0


def test_a_payment_that_fits_or_is_too_much() -> None:
    assert check(cfg(100))["kind"] == "fit"
    less = check(cfg(130))
    assert (less["kind"], less["diff"]) == ("less", -340)


def test_the_months_ahead_are_as_a_year_earlier() -> None:
    # From January to March 20 kWh a day, else 10: 90 dearer days are still to come.
    x = check(cfg(100), days(lambda d: 20.0 if d.month < 4 else 10.0))
    assert [round(m["eur"]) for m in x["months"]] == [100, 103, 100, 103, 103, 100, 103, 100, 103, 196, 178, 196]
    assert x["total"] == ten(275 * 3 + 90 * 6 + 120)


def test_amounts_count_from_their_day() -> None:
    c = cfg(pays=[{"from": "2026-04-01", "eur": 85.0}, {"from": "2026-10-01", "eur": 110.0}])
    x = check(c)
    assert x["groups"] == [[6, 85.0], [6, 110.0]] and x["paid"] == 1170 and x["now"] == 110
    assert x["paid_now"] == 6 * 85 + 3 * 110
    assert current(c, TODAY)["pays"] == [{"month": 0, "eur": 85.0}, {"month": 6, "eur": 110.0}]
    # In the next billing year the last amount goes on from its first day.
    assert current(c, date(2027, 5, 1))["pays"] == [{"month": 0, "eur": 110.0}]
    assert payments(c, date(2027, 4, 1)) == [110.0] * 12


def test_fewer_payments() -> None:
    x = check(cfg(100, n=11))
    assert x["paid"] == 1100 and x["fit"] == 111 and (x["paid_n"], x["left"]) == (9, 2)
    # In the last month nothing is left to pay.
    end = date(2027, 3, 10)
    x = check(cfg(100, n=11), days(first=date(2026, 3, 10), last=end), end)
    assert (x["paid_n"], x["left"], x["even"]) == (11, 0, None)


def test_a_bonus() -> None:
    use = check(cfg(85, bonus=bonus(15)))  # 15 % of 1095 EUR
    assert use["bonus"]["eur"] == 160 and use["diff"] == 40 and use["kind"] == "fit" and use["fit"] == 102
    assert check(cfg(85, bonus=bonus(15, base="all")))["bonus"]["eur"] == 180
    assert check(cfg(85, bonus=bonus(120, "eur")))["diff"] == 80
    cash = check(cfg(85, bonus=bonus(120, "eur", how="cash")))
    assert (cash["bonus"]["eur"], cash["off"], cash["diff"]) == (120, 0, 200)
    # It is of one billing year only.
    old = cfg(85, bonus=bonus(15, year="2025-04-01"))
    assert check(old)["bonus"] is None and current(old, TODAY)["bonus"] is None


def test_the_first_year() -> None:
    new = days(first=date(2026, 10, 4))
    x = check(cfg(85), new)
    assert x["state"] == "first" and x["since"] == "2026-10-04" and "diff" not in x
    x = check(cfg(85, year_kwh=4000), new)
    assert (x["state"], x["total"], x["diff"], x["months"], x["so_far"]) == ("rough", 1320, 300, [], None)
    assert x["range"] == 180
    assert check(cfg(85), {})["state"] == "first"
    # A whole year measured, but not the billing year: the months ahead come from the one before.
    assert check(cfg(85), days())["state"] == "result"


def test_a_few_days_without_values() -> None:
    use = days()
    for i in range(10):
        del use[date(2026, 8, 1) + timedelta(days=i)]
    use[date(2026, 8, 20)] = DayUse(1, 0.3, 5)  # five hours are no day
    x = check(cfg(85), use)
    assert x["state"] == "result" and x["gaps"] == 11 and x["total"] == 1220


def test_a_year_that_begins_on_the_twelfth() -> None:
    x = check(cfg(100, start="2026-04-12"))
    assert x["end"] == "2027-04-11" and x["months"][8] == {**x["months"][8], "from": "2026-12-12", "state": "now"}
    assert x["paid_n"] == 9 and x["total"] == 1220
    today = check(cfg(100, start="2025-12-28"))  # begins today: nothing is known yet
    assert today["begin"] == "2026-12-28" and today["so_far"] == 0 and today["paid_n"] == 1 and today["state"] == "result"


def test_prices_and_months_from_the_archive() -> None:
    use = days(price=0.2)
    for d, u in use.items():
        if d >= TODAY - timedelta(days=30):
            u.eur = u.kwh * 0.4
    assert usual_price(use, TODAY) == pytest.approx(0.4)
    assert usual_price(days(lambda d: 0.0 if d >= date(2026, 11, 20) else 5.0), TODAY) == pytest.approx(0.3)
    assert usual_price({}, TODAY) is None
    out = {}
    add_month(out, {"k": "2026-02", "hours": 14 * 24, "grid_import_kwh": 140.0, "import_cost_eur": None}, 0.3)
    assert min(out) == date(2026, 2, 15) and len(out) == 14 and out[date(2026, 2, 28)].eur == pytest.approx(3)
