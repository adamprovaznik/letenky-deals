"""Detekce dealů: z databáze vybere lety, které jsou opravdu výhodné, a seřadí je podle skóre.

Spuštění (nejde na internet, jen čte data/deals.db):
  python -m src.deals
"""
import os
import statistics
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from ryanair.airport_utils import get_distance_between_airports, load_airports

from src import db
from src.config import load_config
from src.sources.ryanair import ryanair_url

DB_PATH = Path(__file__).parent.parent / "data" / "deals.db"
DAY_NAMES = ["po", "út", "st", "čt", "pá", "so", "ne"]


def get_baseline(conn, origin, destination, today, cfg):
    """Obvyklá LAST-MINUTE cena trasy (odlet do 7 dní) = medián denních last-minute mediánů
    za posledních 60 dní. Když je dní s daty míň než 5, vrátí None (obvyklou cenu neznáme).

    Proč jen last-minute: pro dny 0–7 se Ryanairu ptáme po dnech -> máme skutečné ceny.
    Pro dny 8–60 vrací jeden dotaz jen NEJLEVNĚJŠÍ let za celé období, medián by vyšel moc nízko."""
    first_day = (date.fromisoformat(today) - timedelta(days=cfg["baseline"]["days"])).isoformat()
    medians = [row[0] for row in conn.execute(
        """SELECT lastminute_median_czk FROM route_daily
           WHERE origin = ? AND destination = ? AND day >= ? AND lastminute_median_czk IS NOT NULL""",
        (origin, destination, first_day),
    )]
    if len(medians) < cfg["baseline"]["min_days_with_data"]:
        return None
    return round(statistics.median(medians))


def get_favorites(cfg):
    """⭐ Oblíbené destinace: z config.yaml (favorites) + z proměnné prostředí FAVORITES="AGP,LIS".
    Vrací množinu IATA kódů."""
    favorites = set(cfg.get("favorites") or [])
    for code in os.getenv("FAVORITES", "").split(","):
        code = code.strip().upper()
        if code:
            favorites.add(code)
    return favorites


def find_deals(conn, cfg, today, include_expired=False):
    """Vrátí seznam dealů (slovníky) seřazený podle skóre, nejlepší první. today = '2026-11-24'.
    include_expired=True: i lety, které poslední běh zdroje už neviděl (web je ukáže jako "už neplatí")."""
    load_airports()  # tabulka letišť se souřadnicemi (z knihovny ryanair-py)
    bands = cfg["deal_bands"]
    max_days = bands[-1]["max_days"]
    last_day = (date.fromisoformat(today) + timedelta(days=max_days)).isoformat()

    # Poslední úspěšný běh každého zdroje. Let, který tenhle běh neviděl, "už neplatí".
    last_ok_run = {}
    for row in conn.execute("SELECT source, MAX(started_at) FROM runs WHERE ok = 1 GROUP BY source"):
        last_ok_run[row[0]] = row[1]

    rows = conn.execute(
        "SELECT * FROM deals WHERE dep_date >= ? AND dep_date <= ?", (today, last_day)
    ).fetchall()

    # Cenu starší než včera bereme jako neplatnou, i když zdroj od té doby neběžel
    # (např. SerpApi s vyčerpaným limitem) – jinak by se ukazovaly staré ceny.
    yesterday = (date.fromisoformat(today) - timedelta(days=1)).isoformat()

    favorites = get_favorites(cfg)
    favorite_bonus = cfg["deals"].get("favorite_discount_bonus", 0)
    baselines = {}  # obvyklé ceny už spočítaných tras (ať se nepočítají pro každý let znovu)
    found = []
    for row in rows:
        # 1) platí ještě?
        expired = row["source"] not in last_ok_run or row["last_seen"] < last_ok_run[row["source"]]
        if row["last_seen"][:10] < yesterday:
            expired = True
        if expired and not include_expired:
            continue

        # 2) pásmo podle dnů do odletu
        days = (date.fromisoformat(row["dep_date"]) - date.fromisoformat(today)).days
        band = None
        for b in bands:
            if days <= b["max_days"]:
                band = b
                break

        # 3) obvyklá cena: od Googlu; jinak z naší historie, ale jen pro odlet do 7 dní
        #    (pro 8+ dní ji z Ryanairu spočítat nejde -> rozhodne limit za km, viz get_baseline)
        route = (row["origin"], row["destination"])
        if row["avg_price_czk"] is not None:
            usual = row["avg_price_czk"]
        elif days < cfg["baseline"]["min_days_before"]:
            if route not in baselines:
                baselines[route] = get_baseline(conn, row["origin"], row["destination"], today, cfg)
            usual = baselines[route]
        else:
            usual = None

        price = row["price_czk"]
        discount = None
        if usual is not None:
            discount = round((1 - price / usual) * 100)

        # 4) limit podle vzdálenosti (když letiště v tabulce chybí, limit nepoužijeme)
        try:
            km = get_distance_between_airports(row["origin"], row["destination"])
            limit = round(km * cfg["deals"]["absolute_max_czk_per_km"])
        except KeyError:
            km = None
            limit = None

        # 5) je to deal? (⭐ oblíbená destinace -> stačí menší sleva)
        is_favorite = row["destination"] in favorites
        bonus = favorite_bonus if is_favorite else 0
        # dvě úrovně: 💎 fakt dobrý deal (min_discount_pct) a 👍 slušná sleva (ok_discount_pct)
        by_discount = discount is not None and discount >= band["min_discount_pct"] - bonus
        by_discount_ok = discount is not None and discount >= band["ok_discount_pct"] - bonus
        by_limit = limit is not None and price <= limit
        if not by_discount_ok and not by_limit:
            continue
        # strop: i s velkou slevou musí být let levný na vzdálenost (Kč/km),
        # u krátkých letů ale aspoň max_cap_min_czk
        great_ok_price = True
        if km is not None:
            cap = max(km * cfg["deals"]["max_czk_per_km"], cfg["deals"]["max_cap_min_czk"])
            cap_ok = max(km * cfg["deals"]["max_czk_per_km_ok"], cfg["deals"]["max_cap_min_czk"])
            if price > cap_ok:
                continue
            great_ok_price = price <= cap
        great = (by_discount or by_limit) and great_ok_price

        # 6) skóre
        weights = cfg["score"]
        transfer = cfg["airports"].get(row["origin"], 0)  # cesta z Prahy na letiště
        score = 0
        if discount is not None:
            score += discount * weights["discount_pct"]
            saved = usual - price - transfer
            score += saved / 100 * weights["saved_per_100_czk"]
        else:
            # bez obvyklé ceny: o kolik % je cena pod limitem, místo slevy
            score += (1 - price / limit) * 100 * weights["discount_pct"]
            saved = None
        score += weights["proximity_max"] * max(0, 1 - days / max_days)
        if row["stops"] == 0:
            score += weights["direct"]
        if row["first_seen"][:10] == today:
            score += weights["new_today"]

        if row["booking_url"] is not None:
            url = row["booking_url"]
        else:
            url = ryanair_url(row["origin"], row["destination"], row["dep_date"])

        found.append({
            "row": row,
            "days": days,
            "band": band["name"],
            "usual": usual,
            "discount": discount,
            "saved": saved,
            "km": km,
            "limit": limit,
            "by_limit": by_limit and not by_discount,
            "great": great,           # 💎 fakt dobrý (jinak 👍 jen slušná sleva)
            "extreme": discount is not None and discount >= cfg["deals"]["extreme_discount_pct"],
            "transfer": transfer,
            "expired": expired,
            "favorite": is_favorite,
            "favorite_bonus": bonus,
            "score": round(score),
            "url": url,
        })

    found.sort(key=lambda deal: deal["score"], reverse=True)  # nejvyšší skóre první
    return found


def main():
    cfg = load_config()
    conn = db.connect(DB_PATH)
    today = datetime.now(timezone.utc).date().isoformat()
    deals = find_deals(conn, cfg, today)

    print(f"=== {len(deals)} dealů ===")
    for d in deals:
        row = d["row"]
        dep = date.fromisoformat(row["dep_date"])
        if d["extreme"]:
            line = "🚨 "
        elif d["favorite"]:
            line = "⭐ "
        else:
            line = "   "
        line += f"{row['origin']} → {row['destination']} {row['destination_name'] or ''}"
        line += f" · {DAY_NAMES[dep.weekday()]} {dep:%d. %m.}"
        if row["dep_time"] is not None:
            line += f" {row['dep_time']}"
        line += f" · {row['price_czk']} Kč"
        if d["discount"] is not None:
            line += f" (obvykle {d['usual']} Kč, −{d['discount']} %)"
        if d["by_limit"]:
            line += f" (pod limitem {d['limit']} Kč za {round(d['km'])} km)"
        if d["transfer"] > 0:
            line += f" · +{d['transfer']} Kč cesta na {row['origin']}"
        line += f" · {row['airline'] or '?'} · skóre {d['score']}"
        print(line)
        print(f"      {d['url']}")
    conn.close()


if __name__ == "__main__":
    main()
