from src import climate, db
from tests.test_returns import CFG, TODAY, google_deal, setup

CLIMATE_CFG = dict(CFG, climate={"enabled": True, "max_new_per_run": 25, "pause_seconds": [0, 0]})


def test_monthly_averages():
    daily = {
        "time": ["2024-01-01", "2024-01-02", "2025-01-01", "2024-07-01", "2024-07-02"],
        "temperature_2m_max": [2.0, 4.0, None, 25.0, 30.0],   # None = chybějící měření -> přeskočit
    }
    assert climate.monthly_averages(daily) == {1: 3.0, 7: 27.5}


def test_icon_uses_rounded_temperature():
    assert climate.icon(None) == ""
    assert climate.icon(23.6) == "🏖️"      # zaokrouhleno 24 -> horko
    assert climate.icon(23.4) == "☀️"      # 23 -> teplo
    assert climate.icon(17.6) == "☀️"      # 18 -> teplo
    assert climate.icon(17.4) == "🌤️"      # 17 -> příjemně
    assert climate.icon(10) == "🌤️"
    assert climate.icon(9.4) == "🧥"        # 9 -> chladno
    assert climate.icon(-12) == "🧥"        # mráz -> taky chladno


def test_fetch_climate_only_new_destinations():
    conn = setup([google_deal(), google_deal(destination="AGP", price_czk=500)])
    db.save_climate(conn, "BCN", {1: 14.0})          # BCN už teploty má
    calls = []

    def fake_get(lat, lng, today):
        calls.append((round(lat), round(lng)))
        return {11: 20.0, 12: 17.0}

    assert climate.fetch_climate(conn, CLIMATE_CFG, TODAY, get=fake_get) == 1
    assert len(calls) == 1                             # jen AGP (Málaga)
    assert db.get_temperature(conn, "AGP", "2026-12-05") == 17.0
    assert db.get_temperature(conn, "AGP", "2026-06-05") is None
    assert climate.fetch_climate(conn, CLIMATE_CFG, TODAY, get=fake_get) == 0   # podruhé nic
    assert len(calls) == 1


def test_fetch_climate_limit_per_run():
    conn = setup([google_deal(destination=c) for c in ["BCN", "AGP", "MAD"]])
    cfg = dict(CLIMATE_CFG, climate={"enabled": True, "max_new_per_run": 2, "pause_seconds": [0, 0]})
    assert climate.fetch_climate(conn, cfg, TODAY, get=lambda lat, lng, today: {11: 20.0}) == 2
    assert climate.fetch_climate(conn, cfg, TODAY, get=lambda lat, lng, today: {11: 20.0}) == 1


def test_fetch_climate_stops_after_errors():
    conn = setup([google_deal(destination=c) for c in ["BCN", "AGP", "MAD", "LIS"]])
    calls = []

    def broken(lat, lng, today):
        calls.append(1)
        raise ConnectionError("nejde to")

    assert climate.fetch_climate(conn, CLIMATE_CFG, TODAY, get=broken) == 0
    assert len(calls) == 3                             # po 3 chybách konec, LIS se už nezkouší


def test_fetch_climate_disabled():
    conn = setup([google_deal()])
    cfg = dict(CLIMATE_CFG, climate={"enabled": False, "max_new_per_run": 25, "pause_seconds": [0, 0]})
    assert climate.fetch_climate(conn, cfg, TODAY, get=lambda *a: 1 / 0) == 0


def test_fetch_climate_also_other_destinations():
    conn = setup([google_deal()])                      # platný deal jen do BCN
    db.save_deals(conn, [google_deal(destination="AGP", price_czk=2900)], CLIMATE_CFG)  # ne-deal do AGP
    got = []
    climate.fetch_climate(conn, CLIMATE_CFG, TODAY, get=lambda lat, lng, today: got.append(1) or {11: 20.0})
    assert db.airports_with_climate(conn) == {"BCN", "AGP"}   # teplotu má i destinace mimo dealy


def test_fetch_climate_stops_at_rate_limit():
    import requests
    conn = setup([google_deal(destination=c) for c in ["BCN", "AGP", "MAD"]])
    calls = []

    def limited(lat, lng, today):
        calls.append(1)
        response = requests.Response()
        response.status_code = 429
        raise requests.HTTPError("429 Too Many Requests", response=response)

    assert climate.fetch_climate(conn, CLIMATE_CFG, TODAY, get=limited) == 0
    assert len(calls) == 1                             # hned po prvním 429 konec
