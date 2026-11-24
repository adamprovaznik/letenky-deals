from datetime import date, datetime, time, timezone

from src import db
from src.models import Deal

CFG = {"duplicates": {"price_tolerance_pct": 5, "price_tolerance_czk": 200}}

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


def test_db_file_is_created(tmp_path):
    path = tmp_path / "data" / "deals.db"   # složka data/ ještě neexistuje
    conn = db.connect(path)
    db.save_deals(conn, [ryanair_deal()], CFG)
    conn.close()
    assert path.exists()
    # znovu otevřít: tabulky už jsou, data zůstala
    conn = db.connect(path)
    assert count(conn, "deals") == 1
