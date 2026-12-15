from datetime import date, datetime, time, timedelta, timezone

from ryanair.types import Flight  # třída letu z knihovny ryanair-py

import src.sources.ryanair as ryanair_source  # náš modul (jiné jméno, ať se to neplete s knihovnou)

FETCHED_AT = datetime(2026, 11, 24, 7, 0, tzinfo=timezone.utc)

CFG = {"sources": {"ryanair": {
    "airports": ["PRG", "BTS"],
    "days_ahead": 60,
    "day_by_day": 7,
    "pause_seconds": [0, 0],
}}}


def make_flight(**changes):
    """Let tak, jak ho vrací knihovna ryanair-py. changes přepíše vybraná pole."""
    data = dict(
        departureTime=datetime(2026, 11, 28, 6, 15),
        flightNumber="FR 1234",
        price=709.4,
        currency="CZK",
        origin="PRG",
        originFull="Prague, Czech Republic",
        destination="BCN",
        destinationFull="Barcelona, Spain",
    )
    data.update(changes)
    return Flight(**data)


# ---------- převod letu na Deal ----------

def test_flight_to_deal():
    d = ryanair_source.flight_to_deal(make_flight(), FETCHED_AT)
    assert d.source == "ryanair"
    assert d.origin == "PRG"
    assert d.destination == "BCN"
    assert d.dep_date == date(2026, 11, 28)
    assert d.dep_time == time(6, 15)
    assert d.price_czk == 709          # 709.4 zaokrouhleno
    assert d.destination_name == "Barcelona"
    assert d.country == "Spain"
    assert d.flight_number == "FR 1234"
    assert d.avg_price_czk is None     # obvyklou cenu spočítáme až v kroku 4


def test_booking_url():
    url = ryanair_source.flight_to_deal(make_flight(), FETCHED_AT).booking_url
    assert url.startswith("https://www.ryanair.com/")
    assert "dateOut=2026-11-28" in url
    assert "originIata=PRG" in url
    assert "destinationIata=BCN" in url


def test_price_rounding():
    assert ryanair_source.flight_to_deal(make_flight(price=709.6), FETCHED_AT).price_czk == 710


def test_other_currency_is_dropped():
    assert ryanair_source.flight_to_deal(make_flight(currency="EUR"), FETCHED_AT) is None


def test_name_with_comma():
    d = ryanair_source.flight_to_deal(make_flight(destinationFull="London (Stansted), United Kingdom"), FETCHED_AT)
    assert d.destination_name == "London (Stansted)"
    assert d.country == "United Kingdom"


def test_name_without_country():
    d = ryanair_source.flight_to_deal(make_flight(destinationFull="Barcelona"), FETCHED_AT)
    assert d.destination_name == "Barcelona"
    assert d.country is None


def test_bad_flight_is_dropped():
    assert ryanair_source.flight_to_deal(make_flight(price=0), FETCHED_AT) is None


# ---------- celé stahování (knihovna nahrazená falešnou) ----------

class FakeRyanair:
    """Napodobí knihovnu: každý dotaz vrátí 1 let, nebo vyhodí chybu.
    Z letišť v empty_airports nevrací nic (jako MUC, odkud Ryanair nelétá).
    Z letišť ve week_only_airports létá jen v příštích 7 dnech (konec sezóny)."""
    calls = 0
    broken = False
    empty_airports = []
    week_only_airports = []

    def __init__(self, currency=None):
        FakeRyanair.calls = 0

    def get_cheapest_flights(self, airport, date_from, date_to):
        FakeRyanair.calls += 1
        if FakeRyanair.broken:
            raise ConnectionError("403 Forbidden")
        if airport in FakeRyanair.empty_airports:
            return []
        if airport in FakeRyanair.week_only_airports and date_from > date.today() + timedelta(days=7):
            return []
        return [make_flight(origin=airport, departureTime=datetime.combine(date_from, time(6, 15)))]


def test_fetch_asks_all_days(monkeypatch):
    FakeRyanair.broken = False
    monkeypatch.setattr(ryanair_source, "Ryanair", FakeRyanair)
    deals = ryanair_source.fetch(CFG)
    # na letiště: dny 0–7 po dnech (8 dotazů) + 1 dotaz na zbytek = 9; 2 letiště = 18
    assert FakeRyanair.calls == 18
    assert len(deals) == 18
    assert ryanair_source.last_status == "ok"


def test_airport_without_flights_is_skipped(monkeypatch):
    FakeRyanair.broken = False
    FakeRyanair.empty_airports = ["BTS"]  # z BTS v testu nic nelétá
    monkeypatch.setattr(ryanair_source, "Ryanair", FakeRyanair)
    deals = ryanair_source.fetch(CFG)
    FakeRyanair.empty_airports = []
    # PRG: 9 dotazů, BTS: 2 dotazy (8–60 prázdné, kontrola 0–7 prázdná -> přeskočeno)
    assert FakeRyanair.calls == 11
    assert len(deals) == 9
    for d in deals:
        assert d.origin == "PRG"


def test_last_minute_flights_are_not_lost(monkeypatch):
    FakeRyanair.broken = False
    FakeRyanair.week_only_airports = ["BTS"]  # z BTS létá jen tento týden
    monkeypatch.setattr(ryanair_source, "Ryanair", FakeRyanair)
    deals = ryanair_source.fetch(CFG)
    FakeRyanair.week_only_airports = []
    # PRG: 9 dotazů; BTS: 8–60 (nic) + kontrola 0–7 (něco je) + 8 dní po jednom = 10
    assert FakeRyanair.calls == 19
    bts_deals = [d for d in deals if d.origin == "BTS"]
    assert len(bts_deals) == 8  # lety na každý z dnů 0–7


def test_fetch_stops_after_errors(monkeypatch):
    FakeRyanair.broken = True
    monkeypatch.setattr(ryanair_source, "Ryanair", FakeRyanair)
    deals = ryanair_source.fetch(CFG)
    assert deals == []
    assert FakeRyanair.calls == ryanair_source.MAX_ERRORS  # po 3 chybách konec, nezkouší dál
    assert ryanair_source.last_status == "aborted"   # fetch.py běh nepočítá jako úspěšný
