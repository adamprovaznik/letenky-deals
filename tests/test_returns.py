from datetime import date, datetime, timedelta, timezone

from ryanair.types import Flight

from src import db, returns
from src.models import Deal

TODAY = "2026-11-24"
RUN1 = datetime(2026, 11, 24, 7, 0, tzinfo=timezone.utc)

CFG = {
    "airports": {"PRG": 0, "BRQ": 300, "VIE": 700},
    "deal_bands": [
        {"name": "last-minute", "max_days": 3, "min_discount_pct": 50, "ok_discount_pct": 50},
        {"name": "brzy", "max_days": 7, "min_discount_pct": 60, "ok_discount_pct": 60},
        {"name": "později", "max_days": 60, "min_discount_pct": 70, "ok_discount_pct": 70},
    ],
    "deals": {"absolute_max_czk_per_km": 0.22, "max_czk_per_km": 0.8, "max_czk_per_km_ok": 0.8, "max_cap_min_czk": 800, "extreme_discount_pct": 90},
    "baseline": {"days": 60, "min_days_with_data": 5, "min_days_before": 8,
                 "history_keep_days_after_departure": 7},
    "score": {"discount_pct": 3, "saved_per_100_czk": 2, "proximity_max": 40, "direct": 10, "new_today": 10},
    "duplicates": {"price_tolerance_pct": 5, "price_tolerance_czk": 200},
    "stay_by_price": [
        {"max_price": 1000, "min_days": 1, "max_days": 3},
        {"max_price": 3000, "min_days": 5, "max_days": 8},
        {"max_price": None, "min_days": 7, "max_days": 14},
    ],
    "returns": {"enabled": True, "max_deals": 30, "stay_chunks": [[1, 3], [4, 7], [8, 14]],
                "refresh_hours": 20, "pause_seconds": [0, 0], "max_back_times_out": 3},
    "hits": {"min_discount_pct": 70, "max_hits": 10},
    "email": {"same_destination_days": 7, "cheaper_again_pct": 10, "best_count": 6},
}


def google_deal(**changes):
    """Deal z Googlu PRG -> BCN za 4 dny (28. 11.), obvykle 3 000 Kč."""
    data = dict(
        source="serpapi", origin="PRG", destination="BCN", dep_date=date(2026, 11, 28),
        price_czk=600, avg_price_czk=3000, airline="Ryanair", stops=0,
        booking_url="https://www.google.com/travel/flights?tfs=xyz", fetched_at=RUN1,
    )
    data.update(changes)
    return Deal(**data)


def setup(flights):
    conn = db.connect(":memory:")
    db.save_deals(conn, flights, CFG)
    db.save_run(conn, "serpapi", RUN1.isoformat(), len(flights), ok=True)
    return conn


def back(to_airport, day, price, from_airport="BCN", out_date="2026-11-28", conn=None):
    """Uloží jeden let zpět rovnou do DB (bez stahování)."""
    conn.execute(
        """INSERT INTO returns (from_airport, out_date, to_airport, dep_date, dep_time, airline,
                                flight_number, price_czk, source, fetched_at)
           VALUES (?, ?, ?, ?, '20:00', 'Ryanair', 'FR 1', ?, 'ryanair', ?)""",
        (from_airport, out_date, to_airport,
         (date.fromisoformat(out_date) + timedelta(days=day)).isoformat(), price, RUN1.isoformat()),
    )


class FakeRyanair:
    """Náhrada knihovny ryanair-py: vrátí připravené lety a zapamatuje si dotazy."""

    def __init__(self, flights=None, fail=False):
        self.flights = flights or []
        self.fail = fail
        self.calls = []

    def get_cheapest_flights(self, airport, date_from, date_to):
        self.calls.append((airport, date_from, date_to))
        if self.fail:
            raise ConnectionError("blokováno")
        return [f for f in self.flights if date_from <= f.departureTime.date() <= date_to]


def flight(destination, day, price, origin="BCN", currency="CZK"):
    return Flight(departureTime=datetime(2026, 11, 28, 20, 0) + timedelta(days=day), flightNumber="FR 99",
                  price=price, currency=currency, origin=origin, originFull="Barcelona, Spain",
                  destination=destination, destinationFull="X, Y")


# ---------- délka pobytu podle ceny ----------

def test_stay_for_price():
    assert returns.stay_for_price(600, CFG) == (1, 3)
    assert returns.stay_for_price(1000, CFG) == (1, 3)      # hranice patří do levnější kategorie
    assert returns.stay_for_price(1001, CFG) == (5, 8)
    assert returns.stay_for_price(9000, CFG) == (7, 14)     # null = bez horní hranice


# ---------- stažení cest zpět ----------

def test_fetch_returns_keeps_only_our_airports_and_czk():
    conn = setup([google_deal()])
    api = FakeRyanair([flight("PRG", 2, 450), flight("VIE", 2, 300), flight("STN", 2, 100),
                       flight("BRQ", 2, 350, currency="EUR")])
    queries, saved = returns.fetch_returns(conn, CFG, TODAY, api=api, now=RUN1)
    assert queries == 3                       # 3 úseky pobytu = 3 dotazy
    assert saved == 2                         # STN není naše, BRQ není v Kč
    got = sorted(r["to_airport"] for r in db.get_returns(conn, "BCN", "2026-11-28", 1, 14))
    assert got == ["PRG", "VIE"]


def test_fetch_returns_asks_the_right_dates():
    conn = setup([google_deal()])
    api = FakeRyanair()
    returns.fetch_returns(conn, CFG, TODAY, api=api, now=RUN1)
    assert api.calls[0] == ("BCN", date(2026, 11, 29), date(2026, 12, 1))   # pobyt 1–3 dny
    assert api.calls[2] == ("BCN", date(2026, 12, 6), date(2026, 12, 12))   # pobyt 8–14 dní


def test_same_destination_and_day_searched_once():
    conn = setup([google_deal(), google_deal(origin="VIE", airline="Wizz Air")])
    api = FakeRyanair()
    returns.fetch_returns(conn, CFG, TODAY, api=api, now=RUN1)
    assert len(api.calls) == 3   # PRG i VIE do BCN ve stejný den -> hledá se jen jednou


def test_no_return_search_where_ryanair_does_not_fly():
    # deal ze SerpApi do Tokia (Ryanair tam nelétá) -> na Ryanair se vůbec neptáme
    tokyo = google_deal(destination="NRT", airline="ANA", price_czk=6000, avg_price_czk=20000)
    conn = setup([tokyo, google_deal()])
    api = FakeRyanair()
    returns.fetch_returns(conn, CFG, TODAY, api=api, now=RUN1)
    assert {call[0] for call in api.calls} == {"BCN"}


def test_fresh_search_is_not_repeated():
    conn = setup([google_deal()])
    returns.fetch_returns(conn, CFG, TODAY, api=FakeRyanair(), now=RUN1)
    api = FakeRyanair()
    returns.fetch_returns(conn, CFG, TODAY, api=api, now=RUN1 + timedelta(hours=5))
    assert api.calls == []       # po 5 h ještě ne
    returns.fetch_returns(conn, CFG, TODAY, api=api, now=RUN1 + timedelta(hours=21))
    assert len(api.calls) == 3   # po 21 h znovu


def test_refresh_replaces_old_returns():
    conn = setup([google_deal()])
    returns.fetch_returns(conn, CFG, TODAY, api=FakeRyanair([flight("PRG", 2, 450)]), now=RUN1)
    later = RUN1 + timedelta(hours=21)
    returns.fetch_returns(conn, CFG, TODAY, api=FakeRyanair([flight("PRG", 2, 999)]), now=later)
    prices = [r["price_czk"] for r in db.get_returns(conn, "BCN", "2026-11-28", 1, 14)]
    assert prices == [999]       # stará cena nahrazená, žádný duplikát


def test_errors_stop_after_three():
    conn = setup([google_deal()])
    api = FakeRyanair(fail=True)
    queries, saved = returns.fetch_returns(conn, CFG, TODAY, api=api, now=RUN1)
    assert (queries, saved) == (0, 0)
    assert len(api.calls) == 3


# ---------- výlety a 🔥 hity ----------

def test_trip_uses_cheapest_return_including_transfer():
    conn = setup([google_deal()])
    back("PRG", 2, 450, conn=conn)
    back("VIE", 2, 200, conn=conn)        # 200 + 700 cesta z Vídně = 900 -> dražší než Praha
    trip = returns.make_trip(conn, returns.find_deals(conn, CFG, TODAY)[0], CFG)
    assert trip["back"]["to_airport"] == "PRG"
    assert trip["total"] == 600 + 450
    assert trip["nights"] == 2
    assert trip["url_back"].startswith("https://www.ryanair.com/")
    assert "originIata=BCN" in trip["url_back"]
    assert trip["url_google"] is not None   # zpět na stejné letiště -> i zpáteční odkaz Googlu


def test_trip_prefers_stay_by_price():
    conn = setup([google_deal()])          # 600 Kč -> pobyt 1–3 dny
    back("PRG", 2, 450, conn=conn)
    back("PRG", 6, 100, conn=conn)         # levnější, ale 6 dní -> mimo obvyklý pobyt
    deal = returns.find_deals(conn, CFG, TODAY)[0]
    assert returns.make_trip(conn, deal, CFG)["back"]["price_czk"] == 450
    assert returns.make_trip(conn, deal, CFG, stay=(4, 7))["back"]["price_czk"] == 100  # posuvník


def test_trip_falls_back_to_any_stay():
    conn = setup([google_deal()])          # 1–3 dny nic -> vezme nejlevnější v 1–14 dnech
    back("PRG", 6, 300, conn=conn)
    back("PRG", 10, 200, conn=conn)
    trip = returns.make_trip(conn, returns.find_deals(conn, CFG, TODAY)[0], CFG)
    assert trip["back"]["price_czk"] == 200
    assert trip["nights"] == 10


def test_trip_too_expensive_return_falls_back_or_hides():
    conn = setup([google_deal()])          # obvykle 3 000 Kč
    back("PRG", 2, 5000, conn=conn)        # v obvyklém pobytu jen drahá
    deal = returns.find_deals(conn, CFG, TODAY)[0]
    assert returns.make_trip(conn, deal, CFG) is None                     # nic levnějšího -> neukazovat
    back("PRG", 5, 900, conn=conn)
    assert returns.make_trip(conn, deal, CFG)["back"]["price_czk"] == 900  # levnější o pár dní později
    assert returns.make_trip(conn, deal, CFG, stay=(1, 3)) is None         # posuvník: drahá -> neukazovat


def test_trip_limit_without_usual_price():
    conn = setup([google_deal()])          # let tam 600 Kč
    back("PRG", 2, 1900, conn=conn)
    deal = returns.find_deals(conn, CFG, TODAY)[0]
    deal["usual"] = None                   # obvyklou cenu neznáme -> zpět max 3 × 600 = 1 800 Kč
    assert returns.make_trip(conn, deal, CFG) is None
    back("PRG", 3, 1700, conn=conn)
    assert returns.make_trip(conn, deal, CFG)["back"]["price_czk"] == 1700


def test_hit_by_total_discount():
    conn = setup([google_deal()])
    back("PRG", 2, 450, conn=conn)         # celkem 1 050 vs. obvykle 2 × 3 000 = 6 000 -> −82 %
    hits = returns.find_hits(conn, CFG, TODAY)
    assert len(hits) == 1
    assert hits[0]["discount"] == 82


def test_not_hit_when_return_is_expensive():
    conn = setup([google_deal()])
    back("PRG", 2, 2500, conn=conn)        # celkem 3 100 vs. 6 000 -> −48 %
    assert returns.find_hits(conn, CFG, TODAY) == []


def test_favorite_lowers_hit_threshold():
    conn = setup([google_deal()])
    back("PRG", 2, 1400, conn=conn)        # celkem 2 000 vs. 6 000 -> −67 %
    deal = returns.find_deals(conn, CFG, TODAY)[0]
    assert returns.find_hits(conn, CFG, TODAY, found=[deal]) == []
    deal["favorite_bonus"] = 15            # oblíbená -> stačí 55 %
    assert len(returns.find_hits(conn, CFG, TODAY, found=[deal])) == 1


def test_max_hits():
    flights = [google_deal(destination=code, price_czk=500) for code in ["BCN", "AGP", "MAD"]]
    conn = setup(flights)
    for code in ["BCN", "AGP", "MAD"]:
        back("PRG", 2, 300, from_airport=code, conn=conn)
    cfg = dict(CFG, hits={"min_discount_pct": 70, "max_hits": 2})
    assert len(returns.find_hits(conn, cfg, TODAY)) == 2


def test_google_oneway_url():
    url = returns.google_oneway_url("BCN", "PRG", "2026-11-30")
    assert url.startswith("https://www.google.com/travel/flights?q=")
    assert "BCN" in url and "2026-11-30" in url


def test_trip_weekend_flag():
    # deal pá 27. 11. 2026, zpět ne 29. 11. -> víkend
    conn = setup([google_deal(dep_date=date(2026, 11, 27))])
    back("PRG", 2, 450, out_date="2026-11-27", conn=conn)
    trip = returns.make_trip(conn, returns.find_deals(conn, CFG, TODAY)[0], CFG)
    assert trip["weekend"]
