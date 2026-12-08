"""Data pro web (app.py). Jen čte databázi a skládá řádky tabulek – žádné Streamlit věci,
ať jdou funkce otestovat bez prohlížeče."""
from datetime import date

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
    else:
        icon = ""
    result = {
        "id": row["id"],
        "icon": icon,
        "origin": row["origin"],
        "destination": row["destination"],
        "destination_name": row["destination_name"] or row["destination"],
        "country": row["country"] or "",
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
        "extreme": deal["extreme"],
        # cesta zpět (None = nenašli jsme)
        "back_date": None, "back_to": None, "back_price": None, "nights": None,
        "total": None, "trip_discount": None, "weekend": False, "url_back": None, "url_google": None,
    }
    if trip is not None:
        result.update({
            "back_date": trip["back"]["dep_date"],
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


def deal_rows(conn, cfg, today, stay=None, include_expired=False):
    """Řádky tabulky dealů. stay = (min, max) dní pobytu, None = podle ceny letu tam."""
    rows = []
    for deal in find_deals(conn, cfg, today, include_expired=include_expired):
        rows.append(deal_row(deal, make_trip(conn, deal, cfg, stay=stay)))
    return rows


def hit_rows(conn, cfg, today):
    """Řádky 🔥 hitů (délka pobytu vždy podle ceny)."""
    rows = []
    for trip in find_hits(conn, cfg, today):
        rows.append(deal_row(trip["deal"], trip))
    return rows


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
