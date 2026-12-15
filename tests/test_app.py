"""Web se spustí bez chyby (Streamlit AppTest = "prohlížeč" bez prohlížeče)."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src import db
from src.config import load_config
from src.models import Deal

AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
APP = str(Path(__file__).parent.parent / "app.py")


@pytest.fixture
def db_file(tmp_path, monkeypatch):
    cfg = load_config()
    now = datetime.now(timezone.utc)
    dep = now.date() + timedelta(days=2)
    path = tmp_path / "test.db"
    conn = db.connect(path)
    deal = Deal(source="serpapi", origin="PRG", destination="GDN", dep_date=dep, price_czk=600,
                avg_price_czk=3000, airline="Ryanair", stops=0, destination_name="Gdańsk", country="Poland",
                booking_url="https://www.google.com/travel/flights?tfs=xyz", fetched_at=now)
    db.save_deals(conn, [deal], cfg)
    db.save_run(conn, "serpapi", now.isoformat(timespec="seconds"), 1, ok=True)
    db.save_returns(conn, "GDN", dep.isoformat(), 1, 3, [{
        "to_airport": "PRG", "dep_date": (dep + timedelta(days=2)).isoformat(), "dep_time": "20:00",
        "airline": "Ryanair", "flight_number": "FR 1", "price_czk": 400, "source": "ryanair"}],
        now.isoformat(timespec="seconds"))
    conn.close()
    monkeypatch.setenv("LETENKY_DB", str(path))
    return path


def test_app_runs(db_file):
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert len(at.tabs) == 5
    assert any("Gdańsk" in m.value for m in at.markdown)   # 🔥 hit je vidět


def test_app_without_database(tmp_path, monkeypatch):
    monkeypatch.setenv("LETENKY_DB", str(tmp_path / "neni.db"))
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert at.warning


def test_app_filters_and_grouping(db_file):
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.sidebar.toggle[1].set_value(True).run()            # seskupit podle destinace
    assert not at.exception
    assert any("Gdańsk" in e.label for e in at.expander)
    at.sidebar.radio[0].set_value("Vlastní").run()          # vlastní délka pobytu
    assert not at.exception
    at.sidebar.checkbox[2].set_value(True).run()            # jen víkendové výlety
    assert not at.exception


def test_app_weather_tab(db_file):
    conn = db.connect(db_file)
    db.save_climate(conn, "GDN", {m: 5.0 for m in range(1, 13)})    # Gdaňsk -> chladno
    conn.close()
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    at.radio[0].set_value(at.radio[0].options[2]).run()           # 🧥 Chladno
    assert not at.exception
    assert len(at.dataframe) >= 1
    at.radio[0].set_value("🎚️ Vlastní rozsah").run()
    assert not at.exception


def test_app_favorites_from_url(db_file):
    at = AppTest.from_file(APP, default_timeout=30)
    at.query_params["fav"] = "GDN,XXX"                 # XXX v databázi není -> ignorovat
    at.run()
    assert not at.exception
    assert at.sidebar.multiselect[0].value == ["GDN"]
    at.sidebar.checkbox[1].set_value(True).run()       # jen ⭐ oblíbené
    assert not at.exception
    assert any("GDN" in str(c.value) for c in at.caption)  # řádek pro Secret FAVORITES
