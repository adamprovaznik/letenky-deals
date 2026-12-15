"""Krok 4b: cesta zpět a 🔥 hity.

1) fetch_returns: u nejlepších dealů stáhne z Ryanairu lety ZPĚT z destinace na naše letiště.
   1 dotaz = 1 úsek pobytu (např. 1–3 dny) -> Ryanair vrátí nejlevnější let do KAŽDÉHO letiště,
   kam z destinace létá. Necháme jen naše letiště (z config.yaml).
2) find_hits: spojí deal tam + nejlevnější cestu zpět v délce pobytu podle ceny a vybere výlety,
   které jsou celkově výrazně pod obvyklou cenou.

Spuštění:
  python -m src.returns          stáhne cesty zpět (jde na internet) a vypíše hity
  python -m src.returns --hits   jen vypíše hity z databáze (bez internetu)
"""
import random
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

from src import db
from src.config import load_config
from src.czech_calendar import is_weekend_trip
from src.deals import find_deals
from src.sources.ryanair import ryanair_url

DB_PATH = Path(__file__).parent.parent / "data" / "deals.db"
MAX_ERRORS = 3  # po tolika chybách Ryanair vzdáme (asi nás blokují -> neobcházet)


# ---------- délka pobytu ----------

def stay_for_price(price_czk, cfg):
    """Výchozí délka pobytu (min_days, max_days) podle ceny letu tam. Tabulka v config.yaml."""
    for rule in cfg["stay_by_price"]:
        if rule["max_price"] is None or price_czk <= rule["max_price"]:
            return rule["min_days"], rule["max_days"]
    last = cfg["stay_by_price"][-1]
    return last["min_days"], last["max_days"]


# ---------- odkazy ----------

def google_oneway_url(origin, destination, dep_date):
    """Záložní odkaz do Google Flights (jednosměrně), když cestu zpět nenajdeme sami."""
    text = f"Flights from {origin} to {destination} on {dep_date} one way"
    return "https://www.google.com/travel/flights?q=" + quote(text)


def google_return_url(origin, destination, out_date, back_date):
    """Odkaz do Google Flights na zpáteční letenku (tam i zpět na stejné letiště)."""
    text = f"Flights from {origin} to {destination} on {out_date} returning {back_date}"
    return "https://www.google.com/travel/flights?q=" + quote(text)


def return_url(row):
    """Odkaz na koupi letu zpět (řádek z tabulky returns)."""
    if row["source"] == "ryanair":
        return ryanair_url(row["from_airport"], row["to_airport"], row["dep_date"])
    return google_oneway_url(row["from_airport"], row["to_airport"], row["dep_date"])


# ---------- stažení cest zpět ----------

def searches_needed(found, cfg):
    """Které úseky (destinace, den tam, úsek pobytu) se mají hledat. Bere nejlepších max_deals dealů,
    stejnou destinaci a den hledá jen jednou (deal z PRG i VIE do BCN ve stejný den = 1 hledání).
    Vrací seznam (from_airport, out_date, stay_from, stay_to)."""
    settings = cfg["returns"]
    wanted = []
    seen = set()
    for d in found[:settings["max_deals"]]:
        key = (d["row"]["destination"], d["row"]["dep_date"])
        if key in seen:
            continue
        seen.add(key)
        for stay_from, stay_to in settings["stay_chunks"]:
            wanted.append((key[0], key[1], stay_from, stay_to))
    return wanted


def is_fresh(searched_at, now, refresh_hours):
    """True, když poslední hledání proběhlo před méně než refresh_hours hodinami."""
    if searched_at is None:
        return False
    return now - datetime.fromisoformat(searched_at) < timedelta(hours=refresh_hours)


def flights_to_returns(flights, our_airports):
    """Převede lety z ryanair-py na slovníky pro db.save_returns. Jen lety na naše letiště a v Kč."""
    result = []
    for f in flights:
        if f.destination not in our_airports or f.currency != "CZK":
            continue
        result.append({
            "to_airport": f.destination,
            "dep_date": f.departureTime.date().isoformat(),
            "dep_time": f.departureTime.strftime("%H:%M"),
            "airline": "Ryanair",
            "flight_number": f.flightNumber,
            "price_czk": round(f.price),
            "source": "ryanair",
        })
    return result


def fetch_returns(conn, cfg, today, api=None, now=None):
    """Stáhne cesty zpět pro nejlepší dealy. api = objekt s get_cheapest_flights (v testech náhrada).
    Vrací (počet dotazů, počet uložených letů zpět)."""
    settings = cfg["returns"]
    if not settings.get("enabled"):
        print("Cesta zpět: vypnutá v config.yaml")
        return 0, 0
    if now is None:
        now = datetime.now(timezone.utc)
    if api is None:
        from ryanair import Ryanair  # import až tady, ať testy nepotřebují síť
        api = Ryanair(currency="CZK")

    pause_from, pause_to = settings["pause_seconds"]
    our_airports = set(cfg["airports"])
    # Cestu zpět hledat jen z destinací, kam Ryanair podle našich dat létá. Deal ze SerpApi třeba
    # do Tokia by u Ryanairu skončil chybou -> po 3 chybách by se hledání zastavilo pro všechny.
    ryanair_destinations = {row[0] for row in conn.execute(
        "SELECT DISTINCT destination FROM deals WHERE airline = 'Ryanair'")}
    found = []
    for d in find_deals(conn, cfg, today):
        if d["row"]["destination"] in ryanair_destinations:
            found.append(d)
    queries = 0
    saved = 0
    errors = 0
    for from_airport, out_date, stay_from, stay_to in searches_needed(found, cfg):
        last = db.last_return_search(conn, from_airport, out_date, stay_from)
        if is_fresh(last, now, settings["refresh_hours"]):
            continue
        first = date.fromisoformat(out_date) + timedelta(days=stay_from)
        last_day = date.fromisoformat(out_date) + timedelta(days=stay_to)
        try:
            flights = api.get_cheapest_flights(from_airport, first, last_day)
        except Exception as e:
            errors += 1
            print(f"Cesta zpět {from_airport} {first}–{last_day}: chyba ({type(e).__name__})")
            if errors >= MAX_ERRORS:
                print(f"Cesta zpět: {errors} chyby -> končím")
                break
            continue
        queries += 1
        returns = flights_to_returns(flights, our_airports)
        db.save_returns(conn, from_airport, out_date, stay_from, stay_to, returns,
                        now.isoformat(timespec="seconds"))
        saved += len(returns)
        if pause_to > 0:
            time.sleep(random.uniform(pause_from, pause_to))  # pauza, ať Ryanair nezatěžujeme
    db.cleanup_returns(conn, today)
    return queries, saved


# ---------- 🔥 hity ----------

def best_return(conn, deal, stay_min, stay_max, cfg):
    """Nejlevnější cesta zpět k dealu v délce pobytu stay_min–stay_max (včetně ceny cesty
    z letiště domů). Vrací (řádek returns, cena zpět + cesta domů), nebo (None, None)."""
    row = deal["row"]
    best = None
    best_cost = None
    for r in db.get_returns(conn, row["destination"], row["dep_date"], stay_min, stay_max):
        cost = r["price_czk"] + cfg["airports"].get(r["to_airport"], 0)
        if best_cost is None or cost < best_cost:
            best, best_cost = r, cost
    return best, best_cost


def make_trip(conn, deal, cfg, stay=None):
    """Výlet = deal tam + nejlevnější cesta zpět. stay = (min, max) dní; None = podle ceny letu tam,
    a když tam nic rozumného není, nejlevnější v jakékoliv délce pobytu.
    Vrací slovník s cenami a odkazy, nebo None, když cestu zpět neznáme nebo je moc drahá."""
    row = deal["row"]
    # Cesta zpět je "moc drahá", když stojí víc než obvyklý let tam (pak to není výhodný výlet).
    # Když obvyklou cenu neznáme: víc než N× cena letu tam (N v config.yaml) – škáluje se s trasou.
    if deal["usual"] is not None:
        max_back = deal["usual"]
    else:
        max_back = row["price_czk"] * cfg["returns"]["max_back_times_out"]

    if stay is None:
        # 1) obvyklá délka pobytu podle ceny letu tam
        stay = stay_for_price(row["price_czk"], cfg)
        back, back_cost = best_return(conn, deal, stay[0], stay[1], cfg)
        # 2) nic rozumného -> nejlevnější cesta zpět v jakékoliv délce pobytu, kterou hledáme (1–14 dní)
        if back is None or back["price_czk"] > max_back:
            chunks = cfg["returns"]["stay_chunks"]
            shortest = min(c[0] for c in chunks)
            longest = max(c[1] for c in chunks)
            back, back_cost = best_return(conn, deal, shortest, longest, cfg)
    else:
        back, back_cost = best_return(conn, deal, stay[0], stay[1], cfg)  # délka z posuvníku na webu

    # 3) pořád nic nebo moc drahé -> cestu zpět neukazovat
    if back is None or back["price_czk"] > max_back:
        return None
    transfer_out = cfg["airports"].get(row["origin"], 0)
    total = row["price_czk"] + transfer_out + back_cost
    nights = (date.fromisoformat(back["dep_date"]) - date.fromisoformat(row["dep_date"])).days

    # obvyklá cena výletu = 2× obvyklá cena letu tam + 2× cesta na letiště, odkud se letí
    # (hrubý odhad: obvyklou cenu cesty zpět zatím neznáme -> předpoklad, že je stejná jako tam)
    usual_total = None
    discount = None
    if deal["usual"] is not None:
        usual_total = 2 * deal["usual"] + 2 * transfer_out
        discount = round((1 - total / usual_total) * 100)

    google = None
    if back["to_airport"] == row["origin"]:
        google = google_return_url(row["origin"], row["destination"], row["dep_date"], back["dep_date"])

    weekend_cfg = cfg.get("weekend", {})
    weekend = is_weekend_trip(row["dep_date"], back["dep_date"],
                              weekend_cfg.get("max_workdays_between", 1), weekend_cfg.get("max_nights", 5))

    return {
        "deal": deal,
        "back": back,
        "nights": nights,
        "weekend": weekend,
        "total": total,
        "usual_total": usual_total,
        "discount": discount,
        "saved": None if usual_total is None else usual_total - total,
        "url_out": deal["url"],
        "url_back": return_url(back),
        "url_google": google,
    }


def find_hits(conn, cfg, today, found=None):
    """🔥 Hity: výlety tam + zpět s délkou pobytu podle ceny, které jsou celkově o hits.min_discount_pct+
    levnější než obvykle. Když obvyklou cenu neznáme (deal jen přes limit za km), je hit výlet,
    jehož letenky tam + zpět jsou pod 2× limit. Seřazené od nejlepšího, max hits.max_hits."""
    if found is None:
        found = find_deals(conn, cfg, today)
    min_discount = cfg["hits"]["min_discount_pct"]
    hits = []
    for deal in found:
        trip = make_trip(conn, deal, cfg)
        if trip is None:
            continue
        bonus = deal.get("favorite_bonus", 0)  # oblíbená destinace -> nižší práh
        if trip["discount"] is not None:
            if trip["discount"] >= min_discount - bonus:
                hits.append(trip)
        elif deal["limit"] is not None:
            flights = deal["row"]["price_czk"] + trip["back"]["price_czk"]
            if flights <= 2 * deal["limit"]:
                trip["by_limit"] = True
                hits.append(trip)

    # řazení: sleva (bez slevy = 0), pak ušetřené Kč, pak nižší cena
    hits.sort(key=lambda t: (-(t["discount"] or 0), -(t["saved"] or 0), t["total"]))
    return hits[:cfg["hits"]["max_hits"]]


def print_hits(hits):
    print(f"\n=== 🔥 hity: {len(hits)} ===")
    for t in hits:
        row = t["deal"]["row"]
        back = t["back"]
        line = "🗓️" if t["weekend"] else ""
        line += (f"🔥 {row['origin']} → {row['destination']} {row['destination_name'] or ''}"
                f" · {row['dep_date']} – {back['dep_date']} (nocí: {t['nights']})"
                f" · tam {row['price_czk']} Kč + zpět do {back['to_airport']} {back['price_czk']} Kč"
                f" · celkem {t['total']} Kč")
        if t["discount"] is not None:
            line += f" (obvykle ~{t['usual_total']} Kč, −{t['discount']} %)"
        print(line)
        print(f"      tam:  {t['url_out']}")
        print(f"      zpět: {t['url_back']}")


def main():
    cfg = load_config()
    conn = db.connect(DB_PATH)
    today = datetime.now(timezone.utc).date().isoformat()
    if "--hits" not in sys.argv:
        queries, saved = fetch_returns(conn, cfg, today)
        print(f"Cesta zpět: {queries} dotazů na Ryanair, uloženo {saved} letů zpět")
    print_hits(find_hits(conn, cfg, today))
    conn.close()


if __name__ == "__main__":
    main()
