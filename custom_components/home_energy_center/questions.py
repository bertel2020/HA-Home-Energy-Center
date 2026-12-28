"""Questions the house answers: the sentences Assist listens for, and what it says. German and English.

Pure Python, unit-tested. A sentence template knows (a|b) for a choice and [a] for what may be left
out; Assist reads the same notation. Answers are meant to be spoken: units as words, no symbols.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache
import re
from typing import Any

LANGS = ("de", "en")
KEYS = ("start", "now", "power", "top", "battery", "car", "sun", "cost", "why")
SOON = timedelta(minutes=10)  # a start this close is "now"
# What a run is counted in, and what a later start must save to be worth a sentence.
GAIN = {"eur": 0.05, "kwh": 0.1, "g": 50}

_START_DE = "(starten|anmachen|anschalten|einschalten|anstellen|laufen lassen|laufen)"
_THE_DE = "[der|die|das|den|dem|mein|meine|meinen|unser|unsere|unseren]"
_NOW_DE = "(gerade|jetzt|aktuell|im moment|momentan)"
_CHORE_DE = "(waschen|trocknen|spülen|kochen|backen|saugen|bügeln|einschalten|anmachen|laden)"
_STORE_DE = "(akku|batterie|speicher|stromspeicher|hausakku)"
_CAR_DE = "(auto|wagen|e auto|e-auto|elektroauto)"
_THE_EN = "[the|my|our]"
_NOW_EN = "(now|right now|at the moment|currently)"
_CHORE_EN = "(do the laundry|do laundry|wash|do the washing|run the dishwasher|cook|bake|iron|vacuum|charge)"
_STORE_EN = "(battery|home battery|storage)"
_CAR_EN = "(car|ev|electric car)"

# {name}: an appliance; {day}: today or tomorrow. The first sentence is the one shown as the example.
SENTENCES: dict[str, dict[str, list[str]]] = {
    "de": {
        "start": [
            f"wann soll (ich|man|ich denn) {_THE_DE} {{name}} [am besten] {_START_DE}",
            f"wann soll {_THE_DE} {{name}} [am besten] (starten|laufen)",
            f"wann (kann|sollte) ich {_THE_DE} {{name}} [am besten|am günstigsten] {_START_DE}",
            f"wann (läuft|startet) {_THE_DE} {{name}} [am besten|am günstigsten]",
            f"wann ist [die] beste zeit für {_THE_DE} {{name}}",
        ],
        "now": [
            f"ist {_NOW_DE} ein guter zeitpunkt [(zum|fürs) {_CHORE_DE}]",
            f"ist {_NOW_DE} ein guter zeitpunkt (um|dafür) [etwas] [(einzuschalten|anzumachen)]",
            f"ist das {_NOW_DE} ein guter zeitpunkt [(zum|fürs) {_CHORE_DE}]",
            f"soll ich {_NOW_DE} {_CHORE_DE}",
            f"(kann|sollte) ich {_NOW_DE} [günstig] {_CHORE_DE}",
            f"ist [der] strom {_NOW_DE} (günstig|billig)",
            f"lohnt es sich {_NOW_DE} [(zu|zum)] {_CHORE_DE}",
        ],
        "power": [
            f"(wie viel|wieviel) strom (verbrauchen|brauchen|ziehen) wir [{_NOW_DE}]",
            f"(wie viel|wieviel) (verbrauchen|brauchen) wir {_NOW_DE} [an] [strom]",
            f"(wie viel|wieviel) strom (verbraucht|braucht|zieht) [{_NOW_DE}] (das|unser) haus [{_NOW_DE}]",
            f"wie hoch ist [{_NOW_DE}] (der|unser) [aktuelle|aktueller] (stromverbrauch|verbrauch) [{_NOW_DE}]",
        ],
        "top": [
            f"(was|welches gerät|wer) (braucht|verbraucht|zieht|frisst) [{_NOW_DE}] [am] (meisten|den meisten) strom [{_NOW_DE}]",
            f"(was|welches gerät|wer) (braucht|verbraucht|zieht|frisst) [{_NOW_DE}] am meisten [{_NOW_DE}]",
        ],
        "battery": [
            f"wie lange (reicht|hält) {_THE_DE} {_STORE_DE} [noch]",
            f"reicht {_THE_DE} {_STORE_DE} [noch] [(bis morgen|bis morgen früh|über nacht|für die nacht|heute nacht)]",
            f"wie voll (ist|sind) {_THE_DE} {_STORE_DE} [{_NOW_DE}]",
        ],
        "car": [
            f"wann ist {_THE_DE} {_CAR_DE} [wieder|endlich] (voll|fertig|geladen|aufgeladen|vollgeladen|fertig geladen)",
            f"wie voll ist {_THE_DE} {_CAR_DE} [{_NOW_DE}]",
            f"wie lange (lädt|braucht) {_THE_DE} {_CAR_DE} [noch] [zum laden]",
        ],
        "sun": [
            "(wie viel|wieviel) (sonne|solarstrom|sonnenstrom|strom vom dach) (kommt|gibt es|haben wir|bekommen wir|erwarten wir) {day}",
            "(wie viel|wieviel) (sonne|solarstrom|sonnenstrom) (kommt|gibt es|haben wir|bekommen wir) {day} [noch]",
        ],
        "cost": [
            "was hat [uns] [der] strom heute [bisher|schon|bis jetzt] gekostet",
            "(wie viel|wieviel) hat [uns] [der] strom heute [bisher|schon|bis jetzt] gekostet",
            "wie hoch sind [die|unsere] stromkosten [von] heute",
        ],
        "why": [
            "warum war [der] [strom] gestern so (teuer|günstig|billig)",
            "warum war [der] strom gestern so (teuer|günstig|billig)",
            "warum hat [der] strom gestern so (viel|wenig) gekostet",
            "was hat [uns] [der] strom gestern gekostet",
            "(wie viel|wieviel) hat [uns] [der] strom gestern gekostet",
        ],
    },
    "en": {
        "start": [
            f"when should (i|we) (start|run|turn on|switch on) {_THE_EN} {{name}}",
            f"when should {_THE_EN} {{name}} (start|run)",
            f"when is [the] (best|cheapest) time (for|to run|to start) {_THE_EN} {{name}}",
        ],
        "now": [
            f"is {_NOW_EN} a good time to {_CHORE_EN}",
            f"is {_NOW_EN} a good time [(to switch something on|to turn something on)]",
            f"is it a good time [(to|for)] {_CHORE_EN} [{_NOW_EN}]",
            f"should i {_CHORE_EN} {_NOW_EN}",
            f"is (power|electricity) cheap {_NOW_EN}",
        ],
        "power": [
            f"how much (power|electricity) are we using [{_NOW_EN}]",
            f"how much (power|electricity) (does|is) the house (use|using|need) [{_NOW_EN}]",
        ],
        "top": [
            f"(what|which device) (is using|uses|needs) [the] most (power|electricity) [{_NOW_EN}]",
        ],
        "battery": [
            f"how long will {_THE_EN} {_STORE_EN} last",
            f"how long does {_THE_EN} {_STORE_EN} last",
            f"how full is {_THE_EN} {_STORE_EN} [{_NOW_EN}]",
        ],
        "car": [
            f"when (is|will) {_THE_EN} {_CAR_EN} [be] (full|charged|ready|fully charged)",
            f"how full is {_THE_EN} {_CAR_EN} [{_NOW_EN}]",
        ],
        "sun": [
            "how much (sun|solar power|solar energy|solar) (will we get|do we get|is coming|can we expect) {day}",
        ],
        "cost": [
            "(what|how much) did (power|electricity) cost [us] today [so far]",
            "(what|how much) has (power|electricity) cost [us] today [so far]",
        ],
        "why": [
            "why was [(power|electricity)] yesterday so (expensive|cheap)",
            "why was (power|electricity) so (expensive|cheap) yesterday",
            "why did (power|electricity) cost so (much|little) yesterday",
            "(what|how much) did (power|electricity) cost [us] yesterday",
        ],
    },
}
# As people write them, for the settings and the search.
EXAMPLES: dict[str, dict[str, str]] = {
    "de": {
        "start": "Wann soll ich {name} starten?", "now": "Ist jetzt ein guter Zeitpunkt zum Waschen?",
        "power": "Wie viel Strom verbrauchen wir gerade?", "top": "Was braucht gerade am meisten Strom?",
        "battery": "Wie lange reicht der Akku?", "car": "Wann ist das Auto voll?",
        "sun": "Wie viel Sonne kommt morgen?", "cost": "Was hat der Strom heute gekostet?",
        "why": "Warum war gestern so teuer?",
    },
    "en": {
        "start": "When should I start {name}?", "now": "Is now a good time to do the laundry?",
        "power": "How much power are we using right now?", "top": "What is using the most power right now?",
        "battery": "How long will the battery last?", "car": "When will the car be full?",
        "sun": "How much sun will we get tomorrow?", "cost": "What did electricity cost today?",
        "why": "Why was electricity so expensive yesterday?",
    },
}
DAYS = {"de": {"today": "heute", "tomorrow": "morgen"}, "en": {"today": "today", "tomorrow": "tomorrow"}}


@dataclass(frozen=True, slots=True)
class Question:
    """One question in one language, with every way to put it."""

    key: str
    lang: str
    arg: str | None  # the appliance's cleaned name, or the day
    sentences: tuple[str, ...]


def clean_name(name: str) -> str:
    """A name as it can stand in a sentence: only letters, digits, hyphens and single spaces."""
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s-]|_", " ", name)).strip(" -")


def _spoken_name(name: str) -> str:
    """Also without its hyphens: speech recognition writes either."""
    plain = clean_name(name.replace("-", " "))
    return name if plain == name else f"({name}|{plain})"


def questions(have: Iterable[str], names: Iterable[str]) -> list[Question]:
    """All that can be asked here. ``have``: the keys there are values for; ``names``: the appliances."""
    have, clean = set(have), list(dict.fromkeys(n.lower() for x in names if (n := clean_name(x))))
    out: list[Question] = []
    for lang in LANGS:
        for key in KEYS:
            if key not in have:
                continue
            args: list[tuple[str | None, dict[str, str]]] = [(None, {})]
            if key == "start":
                args = [(n, {"name": _spoken_name(n)}) for n in clean]
            elif key == "sun":
                args = [(d, {"day": word}) for d, word in DAYS[lang].items()]
            out += [Question(key, lang, arg, tuple(x.format(**fill) for x in SENTENCES[lang][key])) for arg, fill in args]
    return out


@lru_cache(maxsize=1024)
def _pattern(sentence: str) -> re.Pattern[str]:
    """The template as a pattern for a normalised text, in which every word ends with a space."""
    out, close = [], []
    for part in re.findall(r"[()\[\]|]|[^()\[\]|\s]+", sentence):
        if part in "([":
            out.append("(?:")
            close.append(")" if part == "(" else ")?")
        elif part in ")]":
            out.append(close.pop())
        else:
            out.append("|" if part == "|" else f"{re.escape(part)} ")
    return re.compile("".join(out))


def match(text: str, asked: Iterable[Question]) -> Question | None:
    """The question a written text puts."""
    text = "".join(f"{w} " for w in re.sub(r"[^\w\s-]", " ", text).lower().split())
    return next((x for x in asked if any(_pattern(s.lower()).fullmatch(text) for s in x.sentences)), None)


def example(key: str, lang: str, name: str = "") -> str:
    """The question as shown; the article only where the name tells it."""
    if name and lang == "en":
        name = f"the {name}"
    elif name:
        low = name.lower()
        name = f"die {name}" if low.endswith("maschine") else f"den {name}" if low.endswith(("trockner", "spüler", "herd", "ofen", "lader")) else name
    return EXAMPLES[lang][key].format(name=name)


# ---------------------------------------------------------------------- answers

T: dict[str, dict[str, str]] = {
    "de": {
        "unknown": "Das weiß ich gerade nicht, die Werte fehlen noch.",
        "unknown_forecast": "Das weiß ich gerade nicht, die Prognose fehlt noch.",
        "start_now": "Am besten jetzt{by}.", "start_later": "Am besten {when}{by}.", "done_by": ", damit alles {when} fertig ist",
        "longer": "Wenn es länger dauern darf: {when} sind es nur etwa {cost}.", "grams": "{x} Gramm CO₂", "grid_kwh": "{x} Kilowattstunden aus dem Netz",
        "run_kwh": "Das Programm braucht {then}etwa {cost}{instead}.", "run_g": "Das Programm verursacht {then}etwa {cost}{instead}.",
        "run_cost": "Das Programm kostet {then}etwa {cost}{instead}.", "run_sun": "{Then}reicht die Sonne, und das Programm kostet etwa {cost}{instead}.",
        "then": "dann ", "Then": "Dann ", "now_sun": "Die Sonne reicht, das Programm kostet etwa {cost}.", "instead": " statt {cost} jetzt",
        "running": "{name} läuft schon.", "planned": "{name} ist schon eingeplant, Start {when}.",
        "nth": "Gerät {n}: {x}",
        "yes": "Ja.", "yes_until": "Ja, noch {when}.",
        "kwh_now": "Eine Kilowattstunde kostet jetzt etwa {a}.", "kwh_vs": "Eine Kilowattstunde kostet jetzt etwa {a}, {when} wären es {b}.",
        "ok": "Es geht, ein guter Zeitpunkt ist es gerade nicht.", "ok_better": "Es geht. {When} ist es günstiger, dann kostet eine Kilowattstunde etwa {b} statt {a}.",
        "wait": "Besser warten, der Strom ist gerade teuer.", "wait_until": "Besser warten. {When} kostet eine Kilowattstunde etwa {b} statt {a}.",
        "same": "Heute ist es egal, der Strom kostet fast immer gleich viel.",
        "power": "Gerade {w}{car}.", "power_car": ", dazu lädt das Auto mit {w}",
        "all_sun": "Alles kommt aus der Sonne.", "all_battery": "Alles kommt aus dem Akku.", "all_grid": "Alles kommt aus dem Netz.",
        "of_sun": "{p} Prozent kommen aus der Sonne", "of_battery": "{p} Prozent aus dem Akku", "of_battery_first": "{p} Prozent kommen aus dem Akku",
        "rest_battery": "der Rest aus dem Akku", "rest_grid": "der Rest aus dem Netz",
        "top": "{name} mit {w}", "then_top": ", danach {x}", "car": "Das Auto", "car_at": "Das Auto an der Wallbox {box}", "top_none": "Gerade braucht kein einzelnes Gerät nennenswert Strom.",
        "store": "Der Akku", "bat_empty": "{store} ist leer, er steht bei {p} Prozent.", "bat_empty_named": "{store} ist leer, bei {p} Prozent.",
        "bat": "{store} ist zu {p} Prozent voll{charging}.", "charging": " und lädt gerade",
        "bat_until": "Das reicht etwa bis {when}.", "bat_enough": "Nach der Prognose wird er bis morgen Abend nicht leer.",
        "car_away": "{car} ist nicht angeschlossen.", "car_away_soc": "{car} ist nicht angeschlossen und zu {p} Prozent geladen.",
        "car_done": "{car} ist fertig geladen, bei {p} Prozent.", "car_done_x": "{car} ist fertig geladen.",
        "car_charging": "{car} lädt gerade und erreicht {goal} Prozent gegen {when}.", "car_charging_x": "{car} lädt gerade{at}. Wann es fertig ist, weiß ich nicht.",
        "at_soc": " und ist bei {p} Prozent", "car_plan": "{car} ist bei {p} Prozent. Geladen wird {first}, {goal} Prozent sind gegen {when} erreicht.",
        "car_plan_x": "{car} lädt {first} und ist gegen {when} fertig.", "car_short": "{car} ist bei {p} Prozent. Geladen wird {first}, {goal} Prozent schafft es bis zur Abfahrt nicht ganz.",
        "car_idle": "{car} ist bei {p} Prozent und lädt gerade nicht.", "car_idle_x": "{car} lädt gerade nicht.",
        "sun_today": "Heute etwa {kwh} Kilowattstunden{left}.", "sun_left": ", davon kommen noch etwa {kwh}", "sun_done": ", mehr kommt heute nicht",
        "sun_tomorrow": "Morgen etwa {kwh} Kilowattstunden{vs}.",
        "much_more": ", deutlich mehr als heute", "more": ", etwas mehr als heute", "same_sun": ", etwa so viel wie heute",
        "less": ", etwas weniger als heute", "much_less": ", deutlich weniger als heute",
        "cost": "Bis jetzt {cost}.", "cost_kwh": "Bis jetzt {cost} für {kwh} Kilowattstunden aus dem Netz.", "own": "{p} Prozent des Stroms kamen aus Sonne und Akku.",
        "why_cost": "Gestern hat der Strom {cost} gekostet.", "why_earned": "Gestern hat der Strom unterm Strich {cost} eingebracht.", "why_more": "Das sind {diff} mehr als sonst.", "why_less": "Das sind {diff} weniger als sonst.", "why_same": "Das ist etwa so viel wie sonst.",
        "why_one": "Den größten Unterschied macht {a}.", "why_two": "Den größten Unterschied machen {a} und {b}.", "why_many": "Mehrere kleine Dinge kommen zusammen.", "why_others": "Den größten Unterschied machen Geräte ohne eigenen Zähler.",
        "why_colder": "Es war {n} Grad kälter als an den Vergleichstagen.", "why_warmer": "Es war {n} Grad wärmer als an den Vergleichstagen.",
        "w_dev": "{name}", "w_car": "das Auto", "w_sun": "die Sonne", "w_sunMore": "mehr Sonne", "w_sunLess": "weniger Sonne", "w_priceUp": "der höhere Strompreis", "w_priceDown": "der niedrigere Strompreis",
    },
    "en": {
        "unknown": "I cannot tell right now, the values are still missing.",
        "unknown_forecast": "I cannot tell right now, the forecast is still missing.",
        "start_now": "Best right now{by}.", "start_later": "Best {when}{by}.", "done_by": ", to be done by {when}",
        "longer": "If it may take longer: {when} it is only about {cost}.", "grams": "{x} grams of CO₂", "grid_kwh": "{x} kilowatt hours from the grid",
        "run_kwh": "The programme {then}needs about {cost}{instead}.", "run_g": "The programme {then}causes about {cost}{instead}.",
        "run_cost": "The programme {then}costs about {cost}{instead}.", "run_sun": "{Then}the sun is enough, and the programme costs about {cost}{instead}.",
        "then": "then ", "Then": "Then ", "now_sun": "The sun is enough, the programme costs about {cost}.", "instead": " instead of {cost} now",
        "running": "{name} is running already.", "planned": "{name} is planned already, starting {when}.",
        "nth": "Device {n}: {x}",
        "yes": "Yes.", "yes_until": "Yes, {when}.",
        "kwh_now": "A kilowatt hour costs about {a} now.", "kwh_vs": "A kilowatt hour costs about {a} now, {when} it would be {b}.",
        "ok": "It is fine, but not a good time.", "ok_better": "It is fine. {When} it is cheaper, a kilowatt hour then costs about {b} instead of {a}.",
        "wait": "Better wait, electricity is expensive right now.", "wait_until": "Better wait. {When} a kilowatt hour costs about {b} instead of {a}.",
        "same": "Today it makes no difference, electricity costs nearly the same all the time.",
        "power": "{w} right now{car}.", "power_car": ", and the car is charging with {w}",
        "all_sun": "All of it comes from the sun.", "all_battery": "All of it comes from the battery.", "all_grid": "All of it comes from the grid.",
        "of_sun": "{p} percent come from the sun", "of_battery": "{p} percent from the battery", "of_battery_first": "{p} percent come from the battery",
        "rest_battery": "the rest from the battery", "rest_grid": "the rest from the grid",
        "top": "{name} with {w}", "then_top": ", followed by {x}", "car": "The car", "car_at": "The car at the wallbox {box}", "top_none": "No single device is using much power right now.",
        "store": "The battery", "bat_empty": "{store} is empty, it stands at {p} percent.", "bat_empty_named": "{store} is empty, at {p} percent.",
        "bat": "{store} is {p} percent full{charging}.", "charging": " and charging",
        "bat_until": "That lasts until about {when}.", "bat_enough": "By the forecast it will not run empty before tomorrow evening.",
        "car_away": "{car} is not plugged in.", "car_away_soc": "{car} is not plugged in and charged to {p} percent.",
        "car_done": "{car} is charged, at {p} percent.", "car_done_x": "{car} is charged.",
        "car_charging": "{car} is charging and reaches {goal} percent around {when}.", "car_charging_x": "{car} is charging{at}. I do not know when it will be done.",
        "at_soc": " and at {p} percent", "car_plan": "{car} is at {p} percent. It charges {first} and reaches {goal} percent around {when}.",
        "car_plan_x": "{car} charges {first} and is done around {when}.", "car_short": "{car} is at {p} percent. It charges {first}, but will not quite reach {goal} percent before departure.",
        "car_idle": "{car} is at {p} percent and not charging right now.", "car_idle_x": "{car} is not charging right now.",
        "sun_today": "About {kwh} kilowatt hours today{left}.", "sun_left": ", about {kwh} of them still to come", "sun_done": ", no more is coming today",
        "sun_tomorrow": "About {kwh} kilowatt hours tomorrow{vs}.",
        "much_more": ", much more than today", "more": ", a little more than today", "same_sun": ", about as much as today",
        "less": ", a little less than today", "much_less": ", much less than today",
        "cost": "{cost} so far.", "cost_kwh": "{cost} so far, for {kwh} kilowatt hours from the grid.", "own": "{p} percent of the electricity came from sun and battery.",
        "why_cost": "Electricity cost {cost} yesterday.", "why_earned": "All in all, electricity earned {cost} yesterday.", "why_more": "That is {diff} more than usual.", "why_less": "That is {diff} less than usual.", "why_same": "That is about as much as usual.",
        "why_one": "The biggest difference comes from {a}.", "why_two": "The biggest difference comes from {a} and {b}.", "why_many": "Several small things add up.", "why_others": "The biggest difference comes from devices without a meter of their own.",
        "why_colder": "It was {n} degrees colder than on the days compared.", "why_warmer": "It was {n} degrees warmer than on the days compared.",
        "w_dev": "{name}", "w_car": "the car", "w_sun": "the sun", "w_sunMore": "more sun", "w_sunLess": "less sun", "w_priceUp": "the higher electricity price", "w_priceDown": "the lower electricity price",
    },
}
WEEKDAYS = {
    "de": ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"),
    "en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
}


# How amounts are spoken: one, several, one hundredth, several of them, and the digits where nobody says
# the hundredths. A currency that is not here is said by its code.
_CROWN = ("Krone", "Kronen", "Öre", "Öre", 2)
MONEY: dict[str, dict[str, tuple[str, str, str, str, int]]] = {
    "de": {
        "EUR": ("Euro", "Euro", "Cent", "Cent", 2), "CHF": ("Franken", "Franken", "Rappen", "Rappen", 2),
        "GBP": ("Pfund", "Pfund", "Penny", "Pence", 2), **dict.fromkeys(("USD", "CAD", "AUD", "NZD"), ("Dollar", "Dollar", "Cent", "Cent", 2)),
        **dict.fromkeys(("SEK", "NOK", "DKK"), _CROWN), "PLN": ("Złoty", "Złoty", "Groszy", "Groszy", 2),
        "CZK": ("Krone", "Kronen", "", "", 2), "HUF": ("Forint", "Forint", "", "", 0),
    },
    "en": {
        "EUR": ("euro", "euros", "cent", "cents", 2), "CHF": ("franc", "francs", "rappen", "rappen", 2),
        "GBP": ("pound", "pounds", "penny", "pence", 2), **dict.fromkeys(("USD", "CAD", "AUD", "NZD"), ("dollar", "dollars", "cent", "cents", 2)),
        "SEK": ("krona", "kronor", "öre", "öre", 2), **dict.fromkeys(("NOK", "DKK"), ("krone", "kroner", "øre", "øre", 2)),
        "PLN": ("zloty", "zlotys", "grosz", "groszy", 2), "CZK": ("koruna", "korunas", "", "", 2), "HUF": ("forint", "forints", "", "", 0),
    },
}


class _Say:
    """Numbers, amounts and times as they are spoken."""

    def __init__(self, lang: str, now: datetime, currency: str = "EUR") -> None:
        self.lang, self.now, self.t = lang, now, T[lang]
        self.coins = MONEY[lang].get(currency, (currency, currency, "", "", 2))

    def __call__(self, key: str, **p: Any) -> str:
        return self.t[key].format(**p)

    def num(self, v: float, digits: int = 0) -> str:
        text = f"{abs(v):.{digits}f}"
        if digits:
            text = text.rstrip("0").rstrip(".")
        return ("minus " if v < 0 and float(text) else "") + (text.replace(".", ",") if self.lang == "de" else text)

    def kwh(self, v: float) -> str:
        return self.num(v, 0 if abs(v) >= 9.95 else 1)

    def watts(self, w: float) -> str:
        if abs(w) < 995:
            return f"{self.num(round(w, -1) if abs(w) >= 100 else w)} Watt" if self.lang == "de" else f"{self.num(round(w, -1) if abs(w) >= 100 else w)} watts"
        return f"{self.num(w / 1000, 1)} {'Kilowatt' if self.lang == 'de' else 'kilowatts'}"

    def money(self, eur: float) -> str:
        """An amount in Home Assistant's currency."""
        one, many, cent, some, digits = self.coins
        if not cent:
            text = self.num(eur, 0 if abs(eur) >= 20 else digits)
            return f"{text} {one if text == '1' else many}"
        cents = round(abs(eur) * 100)
        whole, rest = divmod(cents, 100)
        minus = "minus " if eur < 0 and cents else ""
        if not whole:
            return f"{minus}{rest} {cent if rest == 1 else some}"
        return f"{minus}{whole} {one if whole == 1 else many}{f' {rest}' if rest else ''}"

    def amount(self, v: float, unit: str) -> str:
        """What a run takes: money, grid energy or CO₂."""
        if unit == "eur":
            return self.money(v)
        return self("grams", x=self.num(v + 1e-6)) if unit == "g" else self("grid_kwh", x=self.num(v + 1e-6, 1))

    def clock(self, at: datetime) -> str:
        """The time alone: "11 Uhr", "11 Uhr 30", "11:30 AM"."""
        if self.lang == "de":
            return f"{at.hour} Uhr" + (f" {at.minute}" if at.minute else "")
        return f"{at.hour % 12 or 12}" + (f":{at.minute:02d}" if at.minute else "") + (" AM" if at.hour < 12 else " PM")

    def _day(self, at: datetime) -> str:
        days = (at.date() - self.now.date()).days
        if days <= 0:
            return ""
        if days == 1:
            return DAYS[self.lang]["tomorrow"]
        return WEEKDAYS[self.lang][at.weekday()]

    def _midnight(self, at: datetime) -> str:
        """The coming midnight has a name, "tomorrow at 0" is misleading."""
        coming = (at.date() - self.now.date()).days == 1 and not at.hour and not at.minute
        return ("Mitternacht" if self.lang == "de" else "midnight") if coming else ""

    def when(self, at: datetime, prep: str = "at") -> str:
        """With its day: "morgen um 11 Uhr", "tomorrow at 11 AM". prep: at, from, or "" for none ("morgen 11 Uhr")."""
        word = {"de": {"at": "um", "from": "ab", "until": "bis"}, "en": {"at": "at", "from": "from", "until": "until"}}[self.lang].get(prep, "")
        if self._midnight(at):
            return f"{word} {self._midnight(at)}".strip()
        day = self._day(at)
        parts = (word, day, self.clock(at)) if prep == "until" else (day, word, self.clock(at))
        return " ".join(x for x in parts if x)

    def by(self, at: datetime) -> str:
        """After a preposition: "morgen um 11 Uhr", but today only "11 Uhr"."""
        if self._midnight(at):
            return self._midnight(at)
        day = self._day(at)
        return self.when(at) if day else self.clock(at)


def _up(text: str) -> str:
    return text[:1].upper() + text[1:]


def _round(at: datetime, minutes: int = 15) -> datetime:
    """Nobody says "at 11:07"."""
    off = timedelta(minutes=at.minute % minutes, seconds=at.second, microseconds=at.microsecond)
    return at - off + (timedelta(minutes=minutes) if off >= timedelta(minutes=minutes) / 2 else timedelta())


def worth_waiting(cost: float | None, later: float | None, unit: str | None) -> bool:
    """Whether a later start saves enough to name it: for the answer and for the panel's dialog."""
    return unit in GAIN and cost is not None and later is not None and cost - later >= max(GAIN[unit], 0.2 * abs(cost))


def _start(s: _Say, f: dict[str, Any]) -> str:
    runs = f.get("runs") or []

    def one(x: dict[str, Any]) -> str:
        if x.get("state") == "running":
            return s("running", name=x["name"])
        if x.get("planned"):
            return s("planned", name=x["name"], when=s.when(_round(x["planned"], 5)))
        at, unit = x.get("start"), x.get("unit")
        if at is None:
            return s("unknown_forecast")
        end = x.get("finish")
        by = s("done_by", when=s.when(end, "until") if s.lang == "de" else s.by(end)) if end else ""
        soon = at - s.now <= SOON
        first = s("start_now", by=by) if soon else s("start_later", when=s.when(_round(at)), by=by)
        cost, now_cost = x.get("cost"), x.get("now_cost")
        if unit not in GAIN or cost is None:
            return first
        amount, sunny = s.amount(cost, unit), (x.get("sun") or 0) >= 0.85
        instead = ""
        if not soon and now_cost is not None and s.amount(now_cost, unit) != amount and now_cost > cost:
            instead = s("instead", cost=s.amount(now_cost, unit))
        if sunny and unit == "eur":
            more = s("now_sun", cost=amount) if soon else s("run_sun", Then=s("Then"), cost=amount, instead=instead)
        else:
            more = s({"eur": "run_cost", "kwh": "run_kwh", "g": "run_g"}[unit], then="" if soon else s("then"), cost=amount, instead=instead)
        later = x.get("later")  # the best start without the finish time
        if later and worth_waiting(cost, later["cost"], unit):
            more += " " + s("longer", when=s.when(_round(later["start"])), cost=s.amount(later["cost"], unit))
        return f"{first} {more}"

    if len(runs) < 2:
        return one(runs[0]) if runs else s("unknown")
    return " ".join(s("nth", n=i, x=one(x)) for i, x in enumerate(runs, 1))  # the same name twice


def _now(s: _Say, f: dict[str, Any]) -> str:
    color = f.get("color")
    if not color:
        return s("unknown_forecast")
    if f.get("flat"):
        return s("same")
    a, until, after = s.money(f["cost"]), f.get("until"), f.get("next")
    if color == "green":
        first = s("yes_until", when=s.when(until, "until")) if until else s("yes")
        worst = f.get("worst")
        return f"{first} " + (s("kwh_vs", a=a, when=s.when(worst[0]), b=s.money(worst[1])) if worst and worst[1] > f["cost"] and s.money(worst[1]) != a else s("kwh_now", a=a))
    name = "ok" if color == "yellow" else "wait"
    then = f.get("next_cost")  # of that time, not of the cheapest hour of all
    if after is None or then is None or then >= f["cost"] or s.money(then) == a:
        return s(name)
    return s("ok_better" if name == "ok" else "wait_until", When=_up(s.when(after, "from")), a=a, b=s.money(then))


def _power(s: _Say, f: dict[str, Any]) -> str:
    if f.get("house") is None:
        return s("unknown")
    car = f.get("car") or 0
    first = s("power", w=s.watts(f["house"]), car=s("power_car", w=s.watts(car)) if car > 100 else "")
    mix = {k: round(100 * v) for k, v in (f.get("mix") or {}).items() if v and v >= 0.03}
    if not mix or f["house"] < 1:
        return first
    parts = [k for k in ("sun", "battery", "grid") if k in mix]
    if len(parts) == 1:
        return f"{first} {s(f'all_{parts[0]}')}"
    *lead, last = parts
    said = [s(f"of_{k}" + ("_first" if k == "battery" and not i else ""), p=mix[k]) for i, k in enumerate(lead)]
    return f"{first} {', '.join([*said, s(f'rest_{last}')])}."


def _top(s: _Say, f: dict[str, Any]) -> str:
    known = [(n, w) for n, w in f.get("devices") or [] if w is not None] + [
        (_car_name(s, n, box), w) for n, box, w in f.get("cars") or [] if w is not None]
    if not known:
        return s("unknown")
    most = sorted((x for x in known if x[1] >= 5), key=lambda x: -x[1])[:2]
    if not most:
        return s("top_none")
    said = [s("top", name=n, w=s.watts(w)) for n, w in most]
    return said[0] + "".join(s("then_top", x=x) for x in said[1:]) + "."


def _car_name(s: _Say, name: str | None, box: str | None) -> str:
    return name or (s("car_at", box=box) if box else s("car"))


def _battery(s: _Say, f: dict[str, Any]) -> str:
    stores, out = f.get("stores") or [], []
    for x in stores:
        own = len(stores) > 1
        name, soc = x["name"] if own else s("store"), x.get("soc")
        if soc is None:
            continue
        p, charging = s.num(soc), (x.get("charge") or 0) > 50
        if soc <= (x.get("reserve") or 0) + 1 and not charging:
            out.append(s("bat_empty_named" if own else "bat_empty", store=name, p=p))
            continue
        out.append(s("bat", store=name, p=p, charging=s("charging") if charging else ""))
        if x.get("empty"):
            out.append(s("bat_until", when=s.by(x["empty"])))
        elif x.get("known") and not own:
            out.append(s("bat_enough"))
    return " ".join(out) or s("unknown")


def _car(s: _Say, f: dict[str, Any]) -> str:
    cars, out = f.get("cars") or [], []
    for x in cars:
        car = _car_name(s, x.get("name"), x.get("box")) if len(cars) > 1 else s("car")
        soc, goal, first, end = x.get("soc"), x.get("goal"), x.get("first"), x.get("end")
        p, g = (None if v is None else s.num(v) for v in (soc, goal))
        if x.get("connected") is False:
            out.append(s("car_away", car=car) if p is None else s("car_away_soc", car=car, p=p))
        elif x.get("charging"):
            if end and g:
                out.append(s("car_charging", car=car, goal=g, when=s.by(_round(end))))
            else:
                out.append(s("car_charging_x", car=car, at=s("at_soc", p=p) if p else ""))
        elif x.get("done"):
            out.append(s("car_done", car=car, p=p) if p else s("car_done_x", car=car))
        elif first and end:
            start, end = s.when(_round(first), "from"), _round(end)
            when = s.clock(end) if end.date() == _round(first).date() else s.by(end)
            if p is None or g is None:
                out.append(s("car_plan_x", car=car, first=start, when=when))
            else:
                out.append(s("car_short" if x.get("short") else "car_plan", car=car, p=p, goal=g, first=start, when=when))
        elif p is not None:
            out.append(s("car_idle", car=car, p=p))
        elif x.get("connected") is not None:
            out.append(s("car_idle_x", car=car))
    return " ".join(out) or s("unknown")


def _sun(s: _Say, f: dict[str, Any], day: str | None) -> str:
    today, tomorrow, left = f.get("today"), f.get("tomorrow"), f.get("left")
    if day == "today":
        if today is None:
            return s("unknown_forecast")
        rest = "" if left is None else s("sun_done") if left < 0.1 else s("sun_left", kwh=s.kwh(left)) if left < today - 0.1 else ""
        return s("sun_today", kwh=s.kwh(today), left=rest)
    if tomorrow is None:
        return s("unknown_forecast")
    vs = ""
    if today and today >= 0.5:
        ratio = tomorrow / today
        vs = s("much_more" if ratio >= 1.6 else "more" if ratio >= 1.15 else "same_sun" if ratio > 0.87 else "less" if ratio > 0.6 else "much_less")
    return s("sun_tomorrow", kwh=s.kwh(tomorrow), vs=vs)


def _cost(s: _Say, f: dict[str, Any]) -> str:
    if f.get("cost") is None:
        return s("unknown")
    own, cost = f.get("own"), _up(s.money(f["cost"])) if s.lang == "en" else s.money(f["cost"])
    if own is not None and own >= 0.005:
        return f"{s('cost', cost=cost)} {s('own', p=s.num(own * 100))}"
    return s("cost", cost=cost) if f.get("kwh") is None else s("cost_kwh", cost=cost, kwh=s.kwh(f["kwh"]))


def _why(s: _Say, f: dict[str, Any]) -> str:
    """Yesterday's costs, and what made the difference if there is one (daycost.py)."""
    if f.get("cost") is None:
        return s("unknown")
    out = [s("why_earned" if f["cost"] < 0 else "why_cost", cost=s.money(abs(f["cost"])))]
    kind = f.get("kind")
    if kind is None:  # too few days to compare with
        return out[0]
    out.append(s(f"why_{kind}", diff=s.money(abs(f["diff"]))))
    if kind == "same":
        return " ".join(out)

    def name(x: dict[str, Any]) -> str:
        up = x["now"] > x["usual"]
        if x["k"] == "sun":
            return s("w_sunMore" if up and x["eur"] < 0 else "w_sunLess" if not up and x["eur"] > 0 else "w_sun")
        return s("w_priceUp" if up else "w_priceDown") if x["k"] == "price" else s(f"w_{x['k']}", name=x.get("name"))

    said = [name(f["items"][i]) for i in f["why"]]
    out.append(s("why_two", a=said[0], b=said[1]) if len(said) > 1 else s("why_one", a=said[0]) if said else s("why_others" if f["others"] else "why_many"))
    if f.get("colder") is not None:
        out.append(s("why_colder" if f["colder"] > 0 else "why_warmer", n=s.num(abs(f["colder"]))))
    return " ".join(out)


def answer(key: str, facts: dict[str, Any], lang: str, now: datetime, arg: str | None = None, currency: str = "EUR") -> str:
    """What the house says. ``now`` and all times in local time; missing values are said, never guessed."""
    s = _Say(lang, now, currency)
    if key == "sun":
        return _sun(s, facts, arg)
    return {"start": _start, "now": _now, "power": _power, "top": _top, "battery": _battery, "car": _car, "cost": _cost, "why": _why}[key](s, facts)
