"""Data pro web (app.py). Jen čte databázi a skládá řádky tabulek – žádné Streamlit věci,
ať jdou funkce otestovat bez prohlížeče."""
from datetime import date

from ryanair.airport_utils import get_distance_between_airports, load_airports

from src import db, places
from src.climate import icon, in_range
from src.deals import DAY_NAMES, find_deals
from src.returns import find_hits, make_trip


def deal_row(deal, trip):
    """Jeden řádek tabulky dealů: deal tam + (když je) nejlevnější cesta zpět."""
    row = deal["row"]
    dep = date.fromisoformat(row["dep_date"])
    if deal["expired"]:
        icon = "⌛"
    elif deal["extreme"]:
        icon = "🚨"
    elif deal["favorite"]:
        icon = "⭐"
    elif deal["great"]:
        icon = "💎"   # fakt dobrý deal
    else:
        icon = "👍"   # slušná sleva
    result = {
        "id": row["id"],
        "icon": icon,
        "origin": row["origin"],
        "destination": row["destination"],
        "destination_name": row["destination_name"] or row["destination"],
        "country": row["country"] or "",
        "continent": places.continent(row["destination"]),   # Evropa, Afrika, Asie…
        "place": places.tags(row["destination"]),            # 🌊 moře · ⛰️ hory … ('' = nevíme)
        "dep_date": row["dep_date"],
        "day": DAY_NAMES[dep.weekday()],
        "dep_time": row["dep_time"] or "",
        "days": deal["days"],
        "price": row["price_czk"],
        "usual": deal["usual"],
        "discount": deal["discount"],
        "saved": deal["saved"],
        "transfer": deal["transfer"],
        "km": None if deal["km"] is None else round(deal["km"]),
        "duration_min": row["flight_duration_min"],
        "airline": row["airline"] or "",
        "direct": row["stops"] == 0,
        "score": deal["score"],
        "url": deal["url"],
        "checked": row["last_seen"],            # kdy jsme cenu naposledy viděli (UTC)
        "expired": deal["expired"],
        "favorite": deal["favorite"],
        "great": deal["great"],                  # 💎 fakt dobrý deal / 👍 slušná sleva
        "extreme": deal["extreme"],
        # cesta zpět (None = nenašli jsme)
        "back_date": None, "back_day": None, "back_time": None, "back_to": None, "back_price": None,
        "nights": None, "flights_total": None,   # letenky tam + zpět (bez cesty na letiště) – ukazuje se
        "total": None,                           # i s cestou na letiště a zpět domů – jen pro řazení hitů
        "trip_discount": None, "weekend": False, "url_back": None, "url_google": None,
    }
    if trip is not None:
        result.update({
            "back_date": trip["back"]["dep_date"],
            "back_day": DAY_NAMES[date.fromisoformat(trip["back"]["dep_date"]).weekday()],
            "back_time": trip["back"]["dep_time"] or "",
            "flights_total": row["price_czk"] + trip["back"]["price_czk"],
            "back_to": trip["back"]["to_airport"],
            "back_price": trip["back"]["price_czk"],
            "nights": trip["nights"],
            "total": trip["total"],
            "trip_discount": trip["discount"],
            "weekend": trip["weekend"],
            "url_back": trip["url_back"],
            "url_google": trip["url_google"],
        })
    return result


def add_temperature(conn, row):
    """Doplní do řádku průměrnou teplotu v destinaci v měsíci odletu (None = zatím neznáme)."""
    row["temp"] = db.get_temperature(conn, row["destination"], row["dep_date"])
    row["temp_icon"] = icon(row["temp"])


def deal_rows(conn, cfg, today, stay=None, include_expired=False):
    """Řádky tabulky dealů. stay = (min, max) dní pobytu, None = podle ceny letu tam."""
    rows = []
    for deal in find_deals(conn, cfg, today, include_expired=include_expired):
        row = deal_row(deal, make_trip(conn, deal, cfg, stay=stay))
        add_temperature(conn, row)
        rows.append(row)
    return rows


def hit_rows(conn, cfg, today):
    """Řádky 🔥 hitů (délka pobytu vždy podle ceny)."""
    rows = []
    for trip in find_hits(conn, cfg, today):
        row = deal_row(trip["deal"], trip)
        add_temperature(conn, row)
        rows.append(row)
    return rows


def weather_rows(rows, temp_from, temp_to):
    """🌡️ Teplo / zima: dealy s teplotou temp_from–temp_to °C (obě včetně, None = bez hranice).
    Za každou destinaci jen nejlevnější (podle ceny i s cestou na letiště), seřazené od nejbližší.
    Neplatné (⌛) a dealy bez známé teploty vynechá."""
    cheapest = {}
    for r in rows:
        if r["expired"] or r["temp"] is None:
            continue
        if not in_range(r["temp"], temp_from, temp_to):
            continue
        cost = r["price"] + r["transfer"]
        best = cheapest.get(r["destination"])
        if best is None or cost < best["price"] + best["transfer"]:
            cheapest[r["destination"]] = r
    load_airports()  # tabulka letišť se souřadnicemi (z knihovny ryanair-py)
    result = []
    for r in cheapest.values():
        r = dict(r)  # kopie, ať se nemění řádky v ostatních záložkách
        try:
            r["km_prague"] = round(get_distance_between_airports("PRG", r["destination"]))
        except Exception:  # letiště, které knihovna nezná
            r["km_prague"] = None
        result.append(r)
    # od nejbližší (vzdálenost z Prahy); neznámá vzdálenost na konec
    result.sort(key=lambda r: (r["km_prague"] is None, r["km_prague"] or 0, r["price"]))
    return result


def group_by_destination(rows):
    """Seskupí řádky podle destinace. Vrací seznam (nejlepší řádek, ostatní řádky),
    pořadí podle toho, jak přišly (= podle řazení tabulky)."""
    groups = {}
    order = []
    for r in rows:
        key = r["destination"]
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(r)
    return [(groups[k][0], groups[k][1:]) for k in order]


def price_history(conn, deal_id):
    """Vývoj ceny jednoho letu: seznam (kdy, cena)."""
    return [(r["seen_at"], r["price_czk"]) for r in conn.execute(
        "SELECT seen_at, price_czk FROM price_history WHERE deal_id = ? ORDER BY seen_at", (deal_id,))]


def route_history(conn, origin, destination):
    """Denní souhrn trasy: seznam slovníků day, median_czk, lastminute_median_czk, min_czk, max_czk."""
    return [dict(r) for r in conn.execute(
        """SELECT day, median_czk, lastminute_median_czk, min_czk, max_czk FROM route_daily
           WHERE origin = ? AND destination = ? ORDER BY day""", (origin, destination))]


def status(conn):
    """Poslední běh každého zdroje + velikost DB, pro stránku Stav."""
    runs = [dict(r) for r in conn.execute(
        """SELECT source, MAX(started_at) AS last_run,
                  SUM(CASE WHEN ok = 1 THEN 1 ELSE 0 END) AS ok_runs, COUNT(*) AS all_runs
           FROM runs GROUP BY source""")]
    counts = {table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
              for table in ["deals", "price_history", "route_daily", "returns"]}
    return {"runs": runs, "counts": counts}


def destination_names(conn):
    """Všechny destinace v databázi pro výběr ⭐ oblíbených: {kód: název}, např. {"BCN": "Barcelona"}."""
    names = {}
    for row in conn.execute("SELECT destination, MAX(destination_name) FROM deals GROUP BY destination"):
        names[row[0]] = row[1] or row[0]
    return names
