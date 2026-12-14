import sqlite3
from datetime import date, datetime, time, timezone

from src import db
from src.models import Deal

CFG = {
    "duplicates": {"price_tolerance_pct": 5, "price_tolerance_czk": 200},
    "baseline": {"min_days_before": 8, "history_keep_days_after_departure": 7},
}

# časy běhů (UTC). Jedno volání save_deals = jeden běh.
RUN1 = datetime(2026, 11, 24, 7, 0, tzinfo=timezone.utc)    # dnes ráno
RUN1_LATER = datetime(2026, 11, 24, 7, 5, tzinfo=timezone.utc)
RUN2 = datetime(2026, 11, 24, 10, 0, tzinfo=timezone.utc)   # dnes o 3 h později
RUN2_LATER = datetime(2026, 11, 24, 10, 5, tzinfo=timezone.utc)
NEXT_DAY = datetime(2026, 11, 25, 7, 0, tzinfo=timezone.utc)


def ryanair_deal(**changes):
    """Let z Ryanairu: zná čas, nezná obvyklou cenu."""
    data = dict(
        source="ryanair", origin="PRG", destination="BCN", dep_date=date(2026, 11, 28),
        dep_time=time(6, 15), price_czk=709, airline="Ryanair", flight_number="FR 1234",
        booking_url="https://www.ryanair.com/...", fetched_at=RUN1,
    )
    data.update(changes)
    return Deal(**data)


def google_deal(**changes):
    """Deal ze SerpApi (Google): nezná čas, zná obvyklou cenu a slevu."""
    data = dict(
        source="serpapi", origin="PRG", destination="BCN", dep_date=date(2026, 11, 28),
        price_czk=720, airline="Ryanair", avg_price_czk=2341, discount_pct=69,
        booking_url="https://www.google.com/travel/flights?tfs=xyz", fetched_at=RUN1,
    )
    data.update(changes)
    return Deal(**data)


def count(conn, table):
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def all_deals(conn):
    return conn.execute("SELECT * FROM deals ORDER BY id").fetchall()


def history_prices(conn):
    return [row["price_czk"] for row in conn.execute("SELECT price_czk FROM price_history ORDER BY id")]


# ---------- základ ----------

def test_new_deal_is_saved():
    conn = db.connect(":memory:")
    new, updated = db.save_deals(conn, [ryanair_deal()], CFG)
    assert (new, updated) == (1, 0)
    row = all_deals(conn)[0]
    assert row["origin"] == "PRG"
    assert row["dep_date"] == "2026-11-28"
    assert row["dep_time"] == "06:15"
    assert row["price_czk"] == 709
    assert row["first_seen"] == "2026-11-24T07:00:00+00:00"
    assert count(conn, "price_history") == 1


def test_same_deal_twice_is_not_duplicated():
    conn = db.connect(":memory:")
    db.save_deals(conn, [ryanair_deal()], CFG)
    new, updated = db.save_deals(conn, [ryanair_deal(fetched_at=RUN2)], CFG)
    assert (new, updated) == (0, 1)
    assert count(conn, "deals") == 1
    row = all_deals(conn)[0]
    assert row["first_seen"] == "2026-11-24T07:00:00+00:00"  # poprvé viděn ráno
    assert row["last_seen"] == "2026-11-24T10:00:00+00:00"   # naposledy o 3 h později


def test_ryanair_url_is_not_stored_google_is():
    conn = db.connect(":memory:")
    db.save_deals(conn, [ryanair_deal(), google_deal(destination="MAD")], CFG)
    rows = all_deals(conn)
    assert rows[0]["booking_url"] is None
    assert rows[1]["booking_url"].startswith("https://www.google.com")


# ---------- historie cen ----------

def test_same_price_same_day_no_new_history():
    conn = db.connect(":memory:")
    db.save_deals(conn, [ryanair_deal()], CFG)
    db.save_deals(conn, [ryanair_deal(fetched_at=RUN2)], CFG)
    assert history_prices(conn) == [709]


def test_same_price_next_day_adds_history():
    conn = db.connect(":memory:")
    db.save_deals(conn, [ryanair_deal()], CFG)
    db.save_deals(conn, [ryanair_deal(fetched_at=NEXT_DAY)], CFG)
    assert history_prices(conn) == [709, 709]  # 1× denně i beze změny ceny


def test_price_change_adds_history_and_updates_price():
    conn = db.connect(":memory:")
    db.save_deals(conn, [ryanair_deal()], CFG)
    db.save_deals(conn, [ryanair_deal(price_czk=990, fetched_at=RUN2)], CFG)
    assert count(conn, "deals") == 1
    assert all_deals(conn)[0]["price_czk"] == 990  # zdražilo -> platí nová cena
    assert history_prices(conn) == [709, 990]      # stará cena v historii zůstala


def test_two_sources_every_run_history_does_not_flip():
    # Google (720) i Ryanair (709) najdou stejný let v každém běhu.
    # Historie nesmí kmitat 720 -> 709 -> 720 -> 709, jen jedna konečná cena za běh.
    conn = db.connect(":memory:")
    db.save_deals(conn, [google_deal(), ryanair_deal(fetched_at=RUN1_LATER)], CFG)
    db.save_deals(conn, [google_deal(fetched_at=RUN2), ryanair_deal(fetched_at=RUN2_LATER)], CFG)
    assert all_deals(conn)[0]["price_czk"] == 709
    assert history_prices(conn) == [709]


# ---------- duplikáty mezi zdroji (oba zdroje v jednom běhu = jedno volání) ----------

def test_google_then_ryanair_same_run_merged():
    conn = db.connect(":memory:")
    db.save_deals(conn, [google_deal(), ryanair_deal(fetched_at=RUN1_LATER)], CFG)  # 720 bez času, 709 v 06:15
    assert count(conn, "deals") == 1
    row = all_deals(conn)[0]
    assert row["price_czk"] == 709       # levnější
    assert row["source"] == "ryanair"
    assert row["dep_time"] == "06:15"    # čas doplněn z Ryanairu
    assert row["avg_price_czk"] == 2341  # obvyklá cena od Googlu zůstala
    assert row["booking_url"].startswith("https://www.google.com")  # odkaz Googlu zůstal


def test_ryanair_then_google_same_run_keeps_cheaper():
    conn = db.connect(":memory:")
    db.save_deals(conn, [ryanair_deal(), google_deal(fetched_at=RUN1_LATER)], CFG)  # 709, pak 720
    assert count(conn, "deals") == 1
    row = all_deals(conn)[0]
    assert row["price_czk"] == 709       # levnější zůstala
    assert row["source"] == "ryanair"
    assert row["dep_time"] == "06:15"    # čas nesmazán (Google ho nezná)
    assert row["avg_price_czk"] == 2341  # obvyklá cena doplněna z Googlu


def test_other_source_in_later_run_newest_price_wins():
    conn = db.connect(":memory:")
    db.save_deals(conn, [ryanair_deal()], CFG)                 # 1. běh: jen Ryanair 709
    db.save_deals(conn, [google_deal(fetched_at=RUN2)], CFG)  # 2. běh: jen Google 720
    assert count(conn, "deals") == 1
    assert all_deals(conn)[0]["price_czk"] == 720  # jiný běh -> platí nejnovější cena


def test_price_outside_tolerance_is_other_flight():
    conn = db.connect(":memory:")
    db.save_deals(conn, [ryanair_deal(), google_deal(price_czk=1500)], CFG)
    assert count(conn, "deals") == 2


def test_two_flights_same_day_different_time():
    conn = db.connect(":memory:")
    morning = ryanair_deal()
    evening = ryanair_deal(dep_time=time(18, 40), flight_number="FR 5678", price_czk=1200)
    db.save_deals(conn, [morning, evening], CFG)
    assert count(conn, "deals") == 2


def test_other_airline_is_other_flight():
    conn = db.connect(":memory:")
    db.save_deals(conn, [ryanair_deal(), google_deal(airline="Wizz Air")], CFG)
    assert count(conn, "deals") == 2


def test_unknown_airline_matches_unknown():
    conn = db.connect(":memory:")
    db.save_deals(conn, [google_deal(airline=None)], CFG)
    db.save_deals(conn, [google_deal(airline=None, fetched_at=RUN2)], CFG)
    assert count(conn, "deals") == 1


# ---------- hranice tolerance: min(5 % z levnější ceny, 200 Kč) ----------

def merged(price_ryanair, price_google):
    """True, když se lety za tyto ceny sloučí do jednoho."""
    conn = db.connect(":memory:")
    db.save_deals(conn, [ryanair_deal(price_czk=price_ryanair), google_deal(price_czk=price_google)], CFG)
    return count(conn, "deals") == 1


def test_tolerance_cheap_ticket_percent():
    assert merged(1000, 1050)        # 5 % z 1000 = 50 Kč -> ještě stejný
    assert not merged(1000, 1051)    # o 51 Kč -> jiný let


def test_tolerance_expensive_ticket_200_czk():
    assert merged(6000, 6200)        # 5 % by bylo 300, ale max 200 Kč -> ještě stejný
    assert not merged(6000, 6201)


# ---------- běhy a soubor ----------

def test_save_run():
    conn = db.connect(":memory:")
    db.save_run(conn, "ryanair", "2026-11-24T07:00:00+00:00", 960, ok=True)
    db.save_run(conn, "serpapi", "2026-11-24T07:00:00+00:00", 0, ok=False)
    rows = conn.execute("SELECT source, deals_count, ok FROM runs ORDER BY id").fetchall()
    assert [tuple(r) for r in rows] == [("ryanair", 960, 1), ("serpapi", 0, 0)]


def test_last_runs_failed():
    conn = db.connect(":memory:")
    db.save_run(conn, "ryanair", "2026-11-24T07:00:00+00:00", 960, ok=True)
    db.save_run(conn, "ryanair", "2026-11-24T11:00:00+00:00", 0, ok=False)
    db.save_run(conn, "ryanair", "2026-11-24T15:00:00+00:00", 0, ok=False)
    assert not db.last_runs_failed(conn, "ryanair", 3)    # 3. od konce byl ok
    db.save_run(conn, "ryanair", "2026-11-24T19:00:00+00:00", 0, ok=False)
    assert db.last_runs_failed(conn, "ryanair", 3)        # 3 chyby po sobě
    db.save_run(conn, "serpapi", "2026-11-24T07:00:00+00:00", 0, ok=False)
    assert not db.last_runs_failed(conn, "serpapi", 3)    # jen 1 běh -> ještě nehlásit


def test_db_file_is_created(tmp_path):
    path = tmp_path / "data" / "deals.db"   # složka data/ ještě neexistuje
    conn = db.connect(path)
    db.save_deals(conn, [ryanair_deal()], CFG)
    conn.close()
    assert path.exists()
    # znovu otevřít: tabulky už jsou, data zůstala
    conn = db.connect(path)
    assert count(conn, "deals") == 1


# ---------- denní souhrn trasy (route_daily) ----------

def daily(conn, destination="BCN"):
    return conn.execute(
        "SELECT * FROM route_daily WHERE destination = ? ORDER BY day", (destination,)
    ).fetchall()


def test_route_daily_medians():
    conn = db.connect(":memory:")
    # 24. 11.: lety za 10, 11, 12 dní (normální ceny) a 1 let za 4 dny (last-minute)
    flights = [
        ryanair_deal(dep_date=date(2026, 12, 4), price_czk=1000),
        ryanair_deal(dep_date=date(2026, 12, 5), price_czk=1200),
        ryanair_deal(dep_date=date(2026, 12, 6), price_czk=1500),
        ryanair_deal(dep_date=date(2026, 11, 28), price_czk=2500),
    ]
    db.save_deals(conn, flights, CFG)
    db.update_route_daily(conn, "2026-11-24", CFG)
    row = daily(conn)[0]
    assert row["day"] == "2026-11-24"
    assert row["median_czk"] == 1200             # medián z 1000, 1200, 1500 (8+ dní)
    assert row["lastminute_median_czk"] == 2500  # jen let za 4 dny
    assert row["min_czk"] == 1000
    assert row["max_czk"] == 2500
    assert row["count"] == 4


def test_route_daily_today_is_recomputed_not_duplicated():
    conn = db.connect(":memory:")
    db.save_deals(conn, [ryanair_deal(dep_date=date(2026, 12, 10), price_czk=1000)], CFG)
    db.update_route_daily(conn, "2026-11-24", CFG)
    # další běh téhož dne: cena se změnila -> dnešní souhrn se přepočítá (UPSERT), řádek zůstane 1
    db.save_deals(conn, [ryanair_deal(dep_date=date(2026, 12, 10), price_czk=800, fetched_at=RUN2)], CFG)
    db.update_route_daily(conn, "2026-11-24", CFG)
    rows = daily(conn)
    assert len(rows) == 1
    assert rows[0]["median_czk"] == 900  # medián z 1000 a 800
    assert rows[0]["count"] == 2


def test_route_daily_old_day_is_not_recomputed():
    conn = db.connect(":memory:")
    db.save_deals(conn, [ryanair_deal(dep_date=date(2026, 12, 10), price_czk=1000)], CFG)
    db.update_route_daily(conn, "2026-11-24", CFG)
    conn.execute("UPDATE route_daily SET median_czk = 1 WHERE day = '2026-11-24'")  # označíme si ho
    db.update_route_daily(conn, "2026-11-25", CFG)  # další den: 24. 11. už se nepřepočítá
    assert daily(conn)[0]["median_czk"] == 1


def test_route_daily_backfills_missing_day():
    conn = db.connect(":memory:")
    db.save_deals(conn, [ryanair_deal(dep_date=date(2026, 12, 10), price_czk=1000)], CFG)  # 24. 11.
    db.update_route_daily(conn, "2026-11-26", CFG)  # souhrn spuštěn až 26. 11. -> 24. 11. se dopočítá
    assert [r["day"] for r in daily(conn)] == ["2026-11-24"]


# ---------- shrnutí a smazání historie odletěných letů ----------

def test_cleanup_summarizes_and_deletes_old_history():
    conn = db.connect(":memory:")
    flight = dict(dep_date=date(2026, 11, 28))  # odlet 28. 11.
    db.save_deals(conn, [ryanair_deal(price_czk=900, **flight)], CFG)
    db.save_deals(conn, [ryanair_deal(price_czk=700, fetched_at=NEXT_DAY, **flight)], CFG)
    db.save_deals(conn, [ryanair_deal(price_czk=1100, fetched_at=datetime(2026, 11, 27, 7, 0, tzinfo=timezone.utc),
                                      **flight)], CFG)
    assert history_prices(conn) == [900, 700, 1100]

    assert db.cleanup_history(conn, "2026-12-04", CFG) == 0  # 6 dní po odletu -> ještě ne
    assert db.cleanup_history(conn, "2026-12-06", CFG) == 1  # 8 dní po odletu -> shrnout a smazat

    row = all_deals(conn)[0]
    assert row["price_first"] == 900
    assert row["price_min"] == 700
    assert row["price_max"] == 1100
    assert row["price_min_days_before"] == 3   # nejlevnější 25. 11., odlet 28. 11.
    assert row["price_changes"] == 2           # 900 -> 700 -> 1100
    assert row["price_czk"] == 1100            # samotný let zůstal
    assert count(conn, "price_history") == 0   # detailní historie smazaná


def test_cleanup_keeps_future_flights():
    conn = db.connect(":memory:")
    db.save_deals(conn, [ryanair_deal(dep_date=date(2026, 12, 20))], CFG)
    db.cleanup_history(conn, "2026-12-06", CFG)
    assert count(conn, "price_history") == 1


def test_old_database_gets_new_columns(tmp_path):
    # databáze z kroku 3 (bez sloupců souhrnu) -> connect je doplní a data zůstanou
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.execute("""CREATE TABLE deals (id INTEGER PRIMARY KEY, origin TEXT NOT NULL, destination TEXT NOT NULL,
                   dep_date TEXT NOT NULL, dep_time TEXT, airline TEXT, flight_number TEXT,
                   price_czk INTEGER NOT NULL, avg_price_czk INTEGER, discount_pct INTEGER,
                   source TEXT NOT NULL, booking_url TEXT, destination_name TEXT, country TEXT,
                   stops INTEGER, flight_duration_min INTEGER, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL)""")
    old.execute("""INSERT INTO deals (origin, destination, dep_date, price_czk, source, first_seen, last_seen)
                   VALUES ('PRG', 'BCN', '2026-11-28', 709, 'ryanair', 'x', 'x')""")
    old.commit()
    old.close()

    conn = db.connect(path)
    columns = [row["name"] for row in conn.execute("PRAGMA table_info(deals)")]
    assert "price_min" in columns
    assert "price_min_days_before" in columns
    assert count(conn, "deals") == 1
