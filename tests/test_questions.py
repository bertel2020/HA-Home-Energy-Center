"""The questions the house answers: which sentence is which, and what it says."""

from datetime import datetime
import re

import pytest

from custom_components.home_energy_center.questions import EXAMPLES, KEYS, LANGS, answer, clean_name, example, match, questions

NOW = datetime(2026, 12, 27, 11, 2)
TODAY, TOMORROW = (lambda h, m=0: datetime(2026, 12, 27, h, m)), (lambda h, m=0: datetime(2026, 12, 28, h, m))
NAMES = ["Spülmaschine", "Trockner (Keller)", "E-Bike-Lader"]
FACTS = {
    "start": {"runs": [{"name": "Spülmaschine", "start": TOMORROW(11), "unit": "eur", "cost": 0.09, "now_cost": 0.41, "sun": 0.95}]},
    "now": {"color": "green", "flat": False, "cost": 0.08, "until": TODAY(15), "next": None, "worst": (TODAY(18), 0.37)},
    "power": {"house": 2700, "mix": {"sun": 0.0, "battery": 0.4, "grid": 0.6}, "car": 7000},
    "top": {"devices": [("Herd", 1400), ("Wärmepumpe", 620), ("Server", None)]},
    "battery": {"stores": [{"name": "Akku", "soc": 62, "reserve": 7, "charge": 0, "empty": TOMORROW(5)}]},
    "car": {"cars": [{"soc": 54, "goal": 80, "connected": True, "first": TOMORROW(1), "end": TOMORROW(4)}]},
    "sun": {"today": 12.0, "tomorrow": 16.1, "left": 4.0},
    "cost": {"cost": 0.94, "own": 0.61, "kwh": 4.7},
    "why": {"cost": 4.9, "usual": 3.1, "diff": 1.8, "kind": "more", "why": [0, 1], "others": False, "colder": 4.2, "items": [
        {"k": "dev", "name": "Wärmepumpe", "eur": 1.05, "now": 8.4, "usual": 4.8}, {"k": "sun", "eur": 0.55, "now": 2.1, "usual": 4.0}]},
}


def say(key, facts, lang="de", arg=None, **kw):
    return answer(key, facts, lang, NOW, arg, **kw)


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("key", KEYS)
def test_every_question_has_an_answer(key, lang):
    arg = "tomorrow" if key == "sun" else None
    said, unknown = say(key, FACTS[key], lang, arg), say(key, {}, lang, arg)
    assert said and unknown.startswith(("Das weiß ich gerade nicht", "I cannot tell right now")) and said != unknown
    # To be spoken: units as words.
    assert not re.search(r"kWh|kW\b|\bct\b|€|%|\{|\bW\b", said)


@pytest.mark.parametrize("lang", LANGS)
def test_the_examples_are_understood(lang):
    asked = questions(KEYS, NAMES)
    for key in EXAMPLES[lang]:
        for name in NAMES if key == "start" else [""]:
            found = match(example(key, lang, name), asked)
            assert (found.key, found.lang) == (key, lang)
            if name:
                assert found.arg == clean_name(name).lower()


@pytest.mark.parametrize(("text", "want"), [
    ("wann soll ich den trockner keller anmachen", ("start", "trockner keller")),
    ("Wann soll ich den E Bike Lader starten?", ("start", "e-bike-lader")),
    ("Reicht der Speicher noch?", ("battery", None)),
    ("Wie viel Sonne kommt heute?", ("sun", "today")),
    ("Wieviel Strom brauchen wir im Moment", ("power", None)),
    ("Soll ich jetzt waschen?", ("now", None)),
    ("Wie voll ist das Auto?", ("car", None)),
])
def test_other_ways_to_ask(text, want):
    found = match(text, questions(KEYS, NAMES))
    assert (found.key, found.arg) == want


@pytest.mark.parametrize("text", ["Mach das Licht an", "Wann soll ich den Rasenmäher starten?", "Starte die Spülmaschine", "", "Akku", "Wie warm ist es?"])
def test_the_rest_stays_with_home_assistant(text):
    assert match(text, questions(KEYS, NAMES)) is None


def test_only_what_is_there():
    assert {x.key for x in questions(["power", "cost"], NAMES)} == {"power", "cost"}
    assert questions(["start"], []) == []
    # Twice the same name is one question.
    assert len(questions(["start"], ["Trockner", "trockner"])) == len(LANGS)


def test_names_are_cleaned():
    assert clean_name("Trockner (Keller)") == "Trockner Keller"
    assert clean_name("Wasch/Trockner 2.0") == "Wasch Trockner 2 0"
    assert clean_name(" [x|y]* ") == "x y"


def test_start():
    run = FACTS["start"]["runs"][0]
    assert say("start", FACTS["start"]) == "Am besten morgen um 11 Uhr. Dann reicht die Sonne, und das Programm kostet etwa 9 Cent statt 41 Cent jetzt."
    assert say("start", {"runs": [{**run, "start": NOW}]}) == "Am besten jetzt. Die Sonne reicht, das Programm kostet etwa 9 Cent."
    # No gain is none to mention.
    assert "statt" not in say("start", {"runs": [{**run, "now_cost": 0.09}]})
    assert say("start", {"runs": [{"name": "Trockner", "state": "running"}]}) == "Trockner läuft schon."
    assert say("start", {"runs": [{"name": "Trockner", "planned": TOMORROW(3, 15)}]}) == "Trockner ist schon eingeplant, Start morgen um 3 Uhr 15."
    # Two of the same name: both.
    both = say("start", {"runs": [run, {"name": "Spülmaschine", "state": "running"}]})
    assert both.startswith("Gerät 1: Am besten") and "Gerät 2: Spülmaschine läuft schon." in both


def test_start_says_by_when_and_in_what_it_counts():
    """The best start only looks as far as the finish time, and not every appliance counts in money."""
    run = {"name": "Waschmaschine", "start": NOW, "finish": TODAY(18), "unit": "eur", "cost": 0.77, "now_cost": 0.77, "sun": 0}
    later = {"start": TOMORROW(2), "cost": 0.38}
    said = lambda lang="de", **x: say("start", {"runs": [{**run, **x}]}, lang)  # noqa: E731
    assert said() == "Am besten jetzt, damit alles bis 18 Uhr fertig ist. Das Programm kostet etwa 77 Cent."
    assert said(later=later).endswith("etwa 77 Cent. Wenn es länger dauern darf: morgen um 2 Uhr sind es nur etwa 38 Cent.")
    assert said("en", later=later) == (
        "Best right now, to be done by 6 PM. The programme costs about 77 cents. If it may take longer: tomorrow at 2 AM it is only about 38 cents.")
    assert said(start=TOMORROW(3), finish=TOMORROW(7)).startswith("Am besten morgen um 3 Uhr, damit alles bis morgen 7 Uhr fertig ist.")
    # Little to gain by waiting: not worth a sentence.
    assert "länger" not in said(later={"start": TOMORROW(2), "cost": 0.70})
    assert "länger" not in said(cost=0.05, later={"start": TOMORROW(2), "cost": 0.02})
    # For the greenest power: grams; for the most sun: what the grid adds. Never money.
    green = said(unit="g", cost=364.5, now_cost=364.5, later={"start": TOMORROW(11), "cost": 79.9})
    assert "etwa 365 Gramm CO₂." in green and "nur etwa 80 Gramm CO₂." in green
    sun = said(unit="kwh", cost=0.55, now_cost=0.55, later={"start": TOMORROW(10), "cost": 0.28})
    assert "etwa 0,6 Kilowattstunden aus dem Netz." in sun and "nur etwa 0,3 Kilowattstunden aus dem Netz." in sun
    assert "365 grams of CO₂" in said("en", unit="g", cost=364.5) and "0.6 kilowatt hours from the grid" in said("en", unit="kwh", cost=0.55)
    assert not re.search("Cent|Euro", green + sun)
    # Nothing it could be counted in: only the time.
    assert said(unit=None, later=later) == "Am besten jetzt, damit alles bis 18 Uhr fertig ist."


def test_now():
    f = FACTS["now"]
    assert say("now", f) == "Ja, noch bis 15 Uhr. Eine Kilowattstunde kostet jetzt etwa 8 Cent, um 18 Uhr wären es 37 Cent."
    red = {**f, "color": "red", "cost": 0.37, "next": TOMORROW(10), "next_cost": 0.08}
    assert say("now", red) == "Besser warten. Morgen ab 10 Uhr kostet eine Kilowattstunde etwa 8 Cent statt 37 Cent."
    assert say("now", {**red, "next": TOMORROW(0)}).startswith("Besser warten. Ab Mitternacht kostet")
    assert say("now", {**f, "until": TOMORROW(0)}).startswith("Ja, noch bis Mitternacht.")
    assert say("now", {**f, "color": "yellow", "flat": True}).startswith("Heute ist es egal")
    # The price of the next good time, not of the cheapest hour of all; none that is not lower.
    assert "etwa 16 Cent statt 37 Cent" in say("now", {**red, "next_cost": 0.16, "best": (TOMORROW(3), 0.1)})
    held = {**red, "color": "yellow", "cost": 0.101, "next_cost": 0.099}
    assert say("now", held) == "Es geht, ein guter Zeitpunkt ist es gerade nicht."
    assert say("now", {**red, "next_cost": 0.4}) == "Besser warten, der Strom ist gerade teuer."


def test_power_and_top():
    assert say("power", FACTS["power"]) == "Gerade 2,7 Kilowatt, dazu lädt das Auto mit 7 Kilowatt. 40 Prozent kommen aus dem Akku, der Rest aus dem Netz."
    assert say("power", {"house": 644, "mix": {"sun": 1.0}}) == "Gerade 640 Watt. Alles kommt aus der Sonne."
    assert say("top", FACTS["top"]) == "Herd mit 1,4 Kilowatt, danach Wärmepumpe mit 620 Watt."
    assert say("top", {"devices": [("Herd", 1400)], "cars": [(None, None, 7000)]}) == "Das Auto mit 7 Kilowatt, danach Herd mit 1,4 Kilowatt."
    assert say("top", {"devices": [("Herd", 0)]}) == "Gerade braucht kein einzelnes Gerät nennenswert Strom."


def test_battery():
    x = FACTS["battery"]["stores"][0]
    assert say("battery", FACTS["battery"]) == "Der Akku ist zu 62 Prozent voll. Das reicht etwa bis morgen um 5 Uhr."
    assert say("battery", {"stores": [{**x, "soc": 7}]}) == "Der Akku ist leer, er steht bei 7 Prozent."
    assert say("battery", {"stores": [{**x, "empty": None, "known": True}]}).endswith("bis morgen Abend nicht leer.")
    two = say("battery", {"stores": [{**x, "name": "Keller"}, {**x, "name": "Balkon", "soc": 7}]})
    assert "Keller ist zu 62 Prozent voll" in two and "Balkon ist leer" in two


def test_car():
    x = FACTS["car"]["cars"][0]
    assert say("car", FACTS["car"]) == "Das Auto ist bei 54 Prozent. Geladen wird morgen ab 1 Uhr, 80 Prozent sind gegen 4 Uhr erreicht."
    assert say("car", {"cars": [{**x, "charging": True, "end": TODAY(15)}]}) == "Das Auto lädt gerade und erreicht 80 Prozent gegen 15 Uhr."
    assert say("car", {"cars": [{**x, "connected": False}]}) == "Das Auto ist nicht angeschlossen und zu 54 Prozent geladen."
    assert say("car", {"cars": [{**x, "soc": None}]}) == "Das Auto lädt morgen ab 1 Uhr und ist gegen 4 Uhr fertig."
    two = say("car", {"cars": [{**x, "name": "Audi"}, {**x, "name": "", "box": "Garage", "connected": False}]})
    assert two.startswith("Audi ist bei 54 Prozent.") and "Das Auto an der Wallbox Garage ist nicht angeschlossen" in two
    assert "nicht ganz" in say("car", {"cars": [{**x, "short": True}]})


def test_why_yesterday_was_expensive():
    f = FACTS["why"]
    assert say("why", f) == ("Gestern hat der Strom 4 Euro 90 gekostet. Das sind 1 Euro 80 mehr als sonst. "
                             "Den größten Unterschied machen Wärmepumpe und weniger Sonne. Es war 4 Grad kälter als an den Vergleichstagen.")
    assert say("why", f, "en").startswith("Electricity cost 4 euros 90 yesterday. That is 1 euro 80 more than usual.")
    assert say("why", {**f, "kind": "same", "why": []}).endswith("Das ist etwa so viel wie sonst.")
    assert say("why", {**f, "kind": "less", "diff": -2.0, "why": [], "colder": None}).endswith("Das sind 2 Euro weniger als sonst. Mehrere kleine Dinge kommen zusammen.")
    assert say("why", {**f, "why": [], "others": True, "colder": None}).endswith("Den größten Unterschied machen Geräte ohne eigenen Zähler.")
    price = {"k": "price", "eur": 1.2, "now": 0.36, "usual": 0.28}
    assert "macht der höhere Strompreis." in say("why", {**f, "why": [0], "items": [price]})
    assert say("why", {"cost": 4.9}) == "Gestern hat der Strom 4 Euro 90 gekostet."
    assert say("why", {"cost": -0.6}) == "Gestern hat der Strom unterm Strich 60 Cent eingebracht."


def test_sun_and_cost():
    assert say("sun", FACTS["sun"], arg="tomorrow") == "Morgen etwa 16 Kilowattstunden, etwas mehr als heute."
    assert say("sun", FACTS["sun"], arg="today") == "Heute etwa 12 Kilowattstunden, davon kommen noch etwa 4."
    assert say("cost", FACTS["cost"]) == "Bis jetzt 94 Cent. 61 Prozent des Stroms kamen aus Sonne und Akku."
    assert say("cost", {"cost": 2.31, "kwh": 4.7}) == "Bis jetzt 2 Euro 31 für 4,7 Kilowattstunden aus dem Netz."
    assert say("cost", {"cost": 2.31, "kwh": 4.7}, "en") == "2 euros 31 so far, for 4.7 kilowatt hours from the grid."


@pytest.mark.parametrize(("currency", "cost", "de", "en"), [
    ("CHF", 2.5, "2 Franken 50", "2 francs 50"), ("CHF", 0.27, "27 Rappen", "27 rappen"),
    ("GBP", 1.0, "1 Pfund", "1 pound"), ("GBP", 0.01, "1 Penny", "1 penny"), ("GBP", 0.3, "30 Pence", "30 pence"),
    ("USD", 2.31, "2 Dollar 31", "2 dollars 31"), ("SEK", 12.0, "12 Kronen", "12 kronor"),
    ("CZK", 5.2, "5,2 Kronen", "5.2 korunas"), ("HUF", 70.4, "70 Forint", "70 forints"),
    ("BRL", 2.5, "2,5 BRL", "2.5 BRL"), ("EUR", 1.0, "1 Euro", "1 euro"),
])
def test_money_in_home_assistants_currency(currency, cost, de, en):
    assert say("cost", {"cost": cost}, currency=currency) == f"Bis jetzt {de}."
    assert say("cost", {"cost": cost}, "en", currency=currency) == f"{en} so far."
    assert say("cost", {"cost": -cost}, currency=currency) == f"Bis jetzt minus {de}."
