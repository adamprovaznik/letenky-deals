from src import db, web_data
from tests.test_returns import CFG, RUN1, TODAY, back, google_deal, setup


def test_deal_rows_with_return():
    conn = setup([google_deal()])
    back("PRG", 2, 450, conn=conn)
    rows = web_data.deal_rows(conn, CFG, TODAY)
    assert len(rows) == 1
    r = rows[0]
    assert r["destination"] == "BCN" and r["price"] == 600 and r["discount"] == 80
    assert r["back_to"] == "PRG" and r["total"] == 1050 and r["nights"] == 2
    assert r["day"] == "so"                       # 28. 11. 2026 je sobota
    assert r["url"].startswith("https://www.google.com")


def test_deal_rows_without_return():
    conn = setup([google_deal()])
    r = web_data.deal_rows(conn, CFG, TODAY)[0]
    assert r["back_price"] is None and r["total"] is None


def test_stay_slider_changes_return():
    conn = setup([google_deal()])
    back("PRG", 2, 450, conn=conn)
    back("PRG", 6, 300, conn=conn)
    assert web_data.deal_rows(conn, CFG, TODAY)[0]["back_price"] == 450              # podle ceny: 1–3 dny
    assert web_data.deal_rows(conn, CFG, TODAY, stay=(4, 7))[0]["back_price"] == 300  # posuvník


def test_hit_rows():
    conn = setup([google_deal()])
    back("PRG", 2, 450, conn=conn)
    rows = web_data.hit_rows(conn, CFG, TODAY)
    assert len(rows) == 1 and rows[0]["trip_discount"] == 82


def test_group_by_destination():
    rows = [{"destination": "BCN", "price": 1}, {"destination": "AGP", "price": 2},
            {"destination": "BCN", "price": 3}]
    groups = web_data.group_by_destination(rows)
    assert [g[0]["destination"] for g in groups] == ["BCN", "AGP"]
    assert [r["price"] for r in groups[0][1]] == [3]


def test_history_and_status():
    conn = setup([google_deal()])
    deal_id = conn.execute("SELECT id FROM deals").fetchone()[0]
    assert web_data.price_history(conn, deal_id) == [(RUN1.isoformat(timespec="seconds"), 600)]
    db.update_route_daily(conn, TODAY, CFG)
    assert web_data.route_history(conn, "PRG", "BCN")[0]["lastminute_median_czk"] == 600
    st = web_data.status(conn)
    assert st["counts"]["deals"] == 1
    assert st["runs"][0]["source"] == "serpapi"


def test_deal_rows_have_temperature():
    conn = setup([google_deal()])                     # PRG -> BCN 28. 11.
    assert web_data.deal_rows(conn, CFG, TODAY)[0]["temp"] is None
    db.save_climate(conn, "BCN", {11: 17.4})
    r = web_data.deal_rows(conn, CFG, TODAY)[0]
    assert r["temp"] == 17.4
    assert r["temp_icon"] == "🌤️"


def test_weather_rows_cheapest_per_destination_nearest_first():
    flights = [
        google_deal(destination="AGA", price_czk=900),                  # Agadir, daleko
        google_deal(destination="BCN", price_czk=800),                  # Barcelona, blíž
        google_deal(destination="BCN", price_czk=600, origin="VIE"),    # levnější, ale +700 cesta do Vídně
        google_deal(destination="KUS", price_czk=500),                  # Kulusuk (Grónsko) – chladno
        google_deal(destination="MAD", price_czk=500),                  # teplotu neznáme -> vynechat
    ]
    conn = setup(flights)
    db.save_climate(conn, "AGA", {11: 25.0})
    db.save_climate(conn, "BCN", {11: 19.6})                           # zaokrouhleno 20 -> teplo
    db.save_climate(conn, "KUS", {11: -5.0})
    rows = web_data.deal_rows(conn, CFG, TODAY)

    warm = web_data.weather_rows(rows, 20, None)
    assert [r["destination"] for r in warm] == ["BCN", "AGA"]          # od nejbližší
    assert warm[0]["origin"] == "PRG"                                  # 800 + 0 < 600 + 700
    assert warm[0]["km_prague"] < warm[1]["km_prague"]

    cold = web_data.weather_rows(rows, None, 7)
    assert [r["destination"] for r in cold] == ["KUS"]
    assert web_data.weather_rows(rows, 8, 19) == []


def test_destination_names():
    conn = setup([google_deal(), google_deal(destination="AGP", destination_name=None)])
    names = web_data.destination_names(conn)
    assert names["AGP"] == "AGP"                       # bez názvu -> kód
    assert set(names) == {"BCN", "AGP"}


def test_places_continent_and_type():
    from src import places
    assert places.continent("HRG") == "Afrika"
    assert places.continent("BCN") == "Evropa"
    assert places.tags("HRG") == "🌊 moře · 🏜️ poušť"
    assert places.tags("XXX") == ""                # neznámé letiště -> nic
    assert places.by_water("GVA") and not places.by_water("MAD")
