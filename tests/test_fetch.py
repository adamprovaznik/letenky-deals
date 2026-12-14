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
