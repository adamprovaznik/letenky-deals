"""Celý běh python -m src.fetch s falešným zdrojem (bez internetu)."""
import sqlite3
import sys

from src import fetch


class BrokenSource:
    """Zdroj, který pokaždé spadne (jako když Ryanair zablokuje servery GitHubu)."""
    def fetch(self, cfg):
        raise ConnectionError("blokováno")


def test_source_down_three_times_creates_notice(tmp_path, monkeypatch):
    path = tmp_path / "deals.db"
    monkeypatch.setattr(fetch, "DB_PATH", path)
    monkeypatch.setattr(fetch, "SOURCES", {"ryanair": BrokenSource()})
    monkeypatch.setattr(sys, "argv", ["fetch", "ryanair"])

    for i in range(3):
        fetch.main()                       # spadlý zdroj nesmí shodit celý běh
        conn = sqlite3.connect(path)
        notices = conn.execute("SELECT kind FROM notices").fetchall()
        conn.close()
        if i < 2:
            assert notices == []           # 1. a 2. chyba -> ještě ticho
    assert notices == [("ryanair_down",)]  # 3. chyba po sobě -> upozornění

    conn = sqlite3.connect(path)
    runs = conn.execute("SELECT ok FROM runs").fetchall()
    assert runs == [(0,), (0,), (0,)]


class HalfSource:
    """Ryanair, který vrátí 1 let a pak skončí po chybách (last_status = "aborted")."""
    last_status = "ok"

    def fetch(self, cfg):
        from datetime import date, datetime, timedelta, timezone
        from src.models import Deal
        HalfSource.last_status = "aborted"
        return [Deal(source="ryanair", origin="PRG", destination="BCN",
                     dep_date=date.today() + timedelta(days=3), price_czk=500,
                     booking_url="https://www.ryanair.com/x", fetched_at=datetime.now(timezone.utc),
                     airline="Ryanair")]


def test_aborted_ryanair_run_is_not_ok(tmp_path, monkeypatch):
    path = tmp_path / "deals.db"
    half = HalfSource()
    monkeypatch.setattr(fetch, "DB_PATH", path)
    monkeypatch.setattr(fetch, "SOURCES", {"ryanair": half})
    monkeypatch.setattr(fetch, "ryanair", half)   # fetch.py čte ryanair.last_status
    monkeypatch.setattr(sys, "argv", ["fetch", "ryanair"])
    fetch.main()
    conn = sqlite3.connect(path)
    assert conn.execute("SELECT deals_count, ok FROM runs").fetchall() == [(1, 0)]
    assert conn.execute("SELECT COUNT(*) FROM deals").fetchone()[0] == 1   # let se stejně uloží
