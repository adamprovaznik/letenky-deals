from datetime import date, datetime, timedelta, timezone

from ryanair.airport_utils import get_distance_between_airports, load_airports

from src import db, deals
from src.models import Deal

TODAY = "2026-11-24"
RUN1 = datetime(2026, 11, 24, 7, 0, tzinfo=timezone.utc)
RUN2 = datetime(2026, 11, 24, 10, 0, tzinfo=timezone.utc)

CFG = {
    "airports": {"PRG": 0, "VIE": 700},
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
}


def ryanair_deal(**changes):
    """Ryanair let PRG -> BCN (nezná obvyklou cenu)."""
    data = dict(
        source="ryanair", origin="PRG", destination="BCN", dep_date=date(2026, 11, 28),
        price_czk=500, airline="Ryanair", stops=0, booking_url="https://www.ryanair.com/...",
        fetched_at=RUN1,
    )
    data.update(changes)
    return Deal(**data)


def setup(flights, daily_medians=None, destination="BCN"):
    """Databáze v paměti: uloží lety, úspěšný běh a denní mediány trasy (pro obvyklou cenu)."""
    conn = db.connect(":memory:")
    db.save_deals(conn, flights, CFG)
    db.save_run(conn, "ryanair", RUN1.isoformat(), len(flights), ok=True)
    db.save_run(conn, "serpapi", RUN1.isoformat(), len(flights), ok=True)
    # denní last-minute mediány za předchozí dny (23. 11., 22. 11., ...)
    for i, median in enumerate(daily_medians or []):
        day = (date(2026, 11, 23) - timedelta(days=i)).isoformat()
        conn.execute(
            """INSERT INTO route_daily (origin, destination, day, lastminute_median_czk, min_czk, max_czk, count)
               VALUES ('PRG', ?, ?, ?, ?, ?, 9)""",
            (destination, day, median, median, median),
        )
    return conn


def found_prices(conn):
    return [d["row"]["price_czk"] for d in deals.find_deals(conn, CFG, TODAY)]


# ---------- obvyklá cena ----------

def test_baseline_needs_5_days():
    conn = setup([], daily_medians=[1500, 1500, 1500, 1500])
    assert deals.get_baseline(conn, "PRG", "BCN", TODAY, CFG) is None
    conn = setup([], daily_medians=[1500, 1500, 1500, 1500, 1500])
    assert deals.get_baseline(conn, "PRG", "BCN", TODAY, CFG) == 1500


def test_baseline_is_median_of_daily_medians():
    # akční den (400) medián neposune
    conn = setup([], daily_medians=[1500, 1400, 400, 1600, 1500])
    assert deals.get_baseline(conn, "PRG", "BCN", TODAY, CFG) == 1500


def test_baseline_ignores_days_older_than_60():
    # 60 dní po 1000 Kč, pak 30 starších dní po 9999 Kč -> staré dny se nesmí započítat
    conn = setup([], daily_medians=[1000] * 60 + [9999] * 30)
    assert deals.get_baseline(conn, "PRG", "BCN", TODAY, CFG) == 1000


# ---------- je to deal? ----------

def test_ryanair_deal_by_discount():
    # obvyklá cena 1500, za 4 dny (pásmo "brzy" = 60 %+)
    conn = setup([ryanair_deal(price_czk=500)], daily_medians=[1500] * 5)   # -67 % -> deal
    assert found_prices(conn) == [500]
    conn = setup([ryanair_deal(price_czk=700)], daily_medians=[1500] * 5)   # -53 % -> málo
    assert found_prices(conn) == []


def test_no_baseline_for_8_plus_days():
    # za 10 dní: obvyklou cenu z Ryanairu nepočítáme (8–60 dní) -> −67 % nestačí, rozhoduje limit za km
    conn = setup([ryanair_deal(price_czk=500, dep_date=date(2026, 12, 4))], daily_medians=[1500] * 5)
    assert found_prices(conn) == []  # PRG–BCN ~1 350 km × 0,22 = ~297 Kč, 500 Kč je nad limitem


def test_band_boundary_3_days():
    # -53 %: za 3 dny stačí 50 % (last-minute), za 4 dny je potřeba 60 % (brzy)
    conn = setup([ryanair_deal(price_czk=700, dep_date=date(2026, 11, 27))], daily_medians=[1500] * 5)
    assert found_prices(conn) == [700]
    conn = setup([ryanair_deal(price_czk=700, dep_date=date(2026, 11, 28))], daily_medians=[1500] * 5)
    assert found_prices(conn) == []


def test_google_average_price_is_used():
    google = ryanair_deal(source="serpapi", destination="GDN", price_czk=709, avg_price_czk=2341,
                          booking_url="https://www.google.com/travel/flights?tfs=xyz")
    conn = setup([google])  # žádná naše historie, obvyklou cenu dá Google
    found = deals.find_deals(conn, CFG, TODAY)
    assert len(found) == 1
    assert found[0]["discount"] == 70
    assert found[0]["url"].startswith("https://www.google.com")


def test_limit_by_distance_without_baseline():
    load_airports()
    km = get_distance_between_airports("PRG", "AGP")  # Praha -> Málaga
    limit = round(km * 0.22)
    conn = setup([ryanair_deal(destination="AGP", price_czk=limit)])        # přesně na limitu -> deal
    found = deals.find_deals(conn, CFG, TODAY)
    assert len(found) == 1
    assert found[0]["by_limit"]
    assert found[0]["url"].startswith("https://www.ryanair.com/")  # odkaz poskládaný
    conn = setup([ryanair_deal(destination="AGP", price_czk=limit + 1)])    # o 1 Kč víc -> ne
    assert found_prices(conn) == []


def test_extreme_discount():
    conn = setup([ryanair_deal(price_czk=140)], daily_medians=[1500] * 5)  # -91 %
    assert deals.find_deals(conn, CFG, TODAY)[0]["extreme"]


# ---------- platnost ----------

def test_deal_not_seen_by_last_run_is_skipped():
    conn = setup([ryanair_deal(price_czk=500)], daily_medians=[1500] * 5)
    db.save_run(conn, "ryanair", RUN2.isoformat(), 900, ok=True)  # novější běh let už neviděl
    assert found_prices(conn) == []


def test_failed_run_does_not_hide_deals():
    conn = setup([ryanair_deal(price_czk=500)], daily_medians=[1500] * 5)
    db.save_run(conn, "ryanair", RUN2.isoformat(), 0, ok=False)  # spadlý běh se nepočítá
    assert found_prices(conn) == [500]


def test_price_older_than_yesterday_is_expired():
    # Google deal viděný 24. 11.; SerpApi pak neběží (limit) -> 25. 11. ještě platí, 26. 11. už ne
    google = ryanair_deal(source="serpapi", destination="GDN", price_czk=709, avg_price_czk=2341,
                          dep_date=date(2026, 12, 20), booking_url="https://www.google.com/travel/flights?tfs=xyz")
    conn = setup([google])
    assert len(deals.find_deals(conn, CFG, "2026-11-25")) == 1
    assert deals.find_deals(conn, CFG, "2026-11-26") == []


def test_departed_flight_is_skipped():
    conn = setup([ryanair_deal(price_czk=500, dep_date=date(2026, 11, 23))], daily_medians=[1500] * 5)
    assert found_prices(conn) == []


# ---------- skóre ----------

def test_score_example():
    # PRG -> GDN za 709 Kč, obvykle 2 341 (Google), za 4 dny, přímý, nový dnes:
    # sleva 70 % × 3 = 210 | ušetřeno 1 632 Kč / 100 × 2 = 32,6 | blízkost 40 × (1 − 4/60) = 37,3
    # | přímý 10 | nový 10  -> 300
    google = ryanair_deal(source="serpapi", destination="GDN", price_czk=709, avg_price_czk=2341,
                          booking_url="https://www.google.com/travel/flights?tfs=xyz")
    conn = setup([google])
    assert deals.find_deals(conn, CFG, TODAY)[0]["score"] == 300


def test_transfer_cost_lowers_score():
    from_prg = ryanair_deal(price_czk=500)
    from_vie = ryanair_deal(price_czk=500, origin="VIE")
    conn = setup([from_prg, from_vie], daily_medians=[1500] * 5)
    for i in range(5):  # obvyklá cena i pro VIE -> BCN
        day = (date(2026, 11, 23) - timedelta(days=i)).isoformat()
        conn.execute("""INSERT INTO route_daily (origin, destination, day, lastminute_median_czk,
                                                 min_czk, max_czk, count)
                        VALUES ('VIE', 'BCN', ?, 1500, 1500, 1500, 9)""", (day,))
    found = deals.find_deals(conn, CFG, TODAY)
    assert [d["row"]["origin"] for d in found] == ["PRG", "VIE"]  # Praha první, Vídeň má +700 Kč cestu
    assert found[0]["score"] - found[1]["score"] == 14            # 700 Kč / 100 × 2 body


# ---------- ⭐ oblíbené ----------

def test_favorite_needs_smaller_discount(monkeypatch):
    monkeypatch.delenv("FAVORITES", raising=False)
    cfg = dict(CFG, deals=dict(CFG["deals"], favorite_discount_bonus=15))
    # −53 % za 4 dny: normálně je potřeba 60 %
    conn = setup([ryanair_deal(price_czk=700)], daily_medians=[1500] * 5)
    assert deals.find_deals(conn, cfg, TODAY) == []
    cfg["favorites"] = ["BCN"]            # oblíbená -> stačí 45 %
    found = deals.find_deals(conn, cfg, TODAY)
    assert len(found) == 1 and found[0]["favorite"]


def test_favorites_from_env(monkeypatch):
    monkeypatch.setenv("FAVORITES", "agp, LIS,")
    assert deals.get_favorites({"favorites": ["OPO"]}) == {"AGP", "LIS", "OPO"}


def test_expired_deal_only_on_request():
    conn = setup([ryanair_deal(price_czk=500)], daily_medians=[1500] * 5)
    db.save_run(conn, "ryanair", RUN2.isoformat(), 900, ok=True)  # novější běh let už neviděl
    assert found_prices(conn) == []
    found = deals.find_deals(conn, CFG, TODAY, include_expired=True)
    assert len(found) == 1 and found[0]["expired"]


def test_expensive_for_distance_is_not_deal():
    # −75 % oproti Googlu, ale 1 500 Kč za 530 km (PRG -> GDN) je moc -> strop max(530 × 0,8; 800) = 800 Kč
    google = ryanair_deal(source="serpapi", destination="GDN", price_czk=1500, avg_price_czk=6000,
                          booking_url="https://www.google.com/travel/flights?tfs=xyz")
    assert deals.find_deals(setup([google]), CFG, TODAY) == []


def test_great_and_ok_levels():
    import copy
    cfg = copy.deepcopy(CFG)
    cfg["deal_bands"][1]["ok_discount_pct"] = 40      # brzy: 💎 od 60 %, 👍 od 40 %
    cfg["deals"]["max_czk_per_km_ok"] = 1.2
    google = dict(source="serpapi", destination="GDN", booking_url="https://www.google.com/travel/flights?tfs=xyz")
    great = ryanair_deal(price_czk=600, avg_price_czk=2400, **google)              # −75 %, levné -> 💎
    ok = ryanair_deal(price_czk=600, avg_price_czk=1100, **google)                 # −45 % -> 👍
    pricey = ryanair_deal(price_czk=1200, avg_price_czk=6000, **google)            # −80 %, ale 2,3 Kč/km -> nic
    assert [d["great"] for d in deals.find_deals(setup([great]), cfg, TODAY)] == [True]
    assert [d["great"] for d in deals.find_deals(setup([ok]), cfg, TODAY)] == [False]
    assert deals.find_deals(setup([pricey]), cfg, TODAY) == []
