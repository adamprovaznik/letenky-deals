"""Teplota v destinaci: průměrná denní maximální teplota po měsících (pro filtr 🌡️ teplo / zima).

Odkud: Open-Meteo (zdarma, bez klíče) – denní maxima za poslední celý rok -> průměr za každý měsíc.
Klima se nemění -> každá destinace se stáhne jen JEDNOU a uloží do tabulky climate.
Nejdřív destinace platných dealů, pak všechny ostatní z databáze (ať má teplotu každá).
Za jeden běh max N nových destinací (config.yaml), ať jsme k Open-Meteo ohleduplní.
Když Open-Meteo odpoví "moc dotazů" (HTTP 429), běh hned skončí a pokračuje se příště.
Souřadnice letišť bere z knihovny Ryanairu (soubor s 9 000+ letišti, je v počítači, nic se nestahuje).

Spuštění:
  python -m src.climate      stáhne teploty pro destinace, které je ještě nemají
"""
import random
import time
from datetime import date, datetime, timezone
from pathlib import Path

import requests
from ryanair.airport_utils import load_airports

from src import db
from src.config import load_config
from src.deals import find_deals

DB_PATH = Path(__file__).parent.parent / "data" / "deals.db"
URL = "https://archive-api.open-meteo.com/v1/archive"
MAX_ERRORS = 3  # po tolika chybách skončit (Open-Meteo nefunguje nebo nás omezuje -> neobcházet)

# kategorie pro web a e-mail: (název, od °C, do °C, ikona) – obě hranice včetně, celé stupně;
# None = bez hranice. Teplota se vždy nejdřív zaokrouhlí, ať "20 °C" na webu = kategorie Teplo.
CATEGORIES = [
    ("Horko", 24, None, "🏖️"),     # pláž, koupání
    ("Teplo", 18, 23, "☀️"),       # v tričku na slunci
    ("Příjemně", 10, 17, "🌤️"),    # lehká bunda
    ("Chladno", None, 9, "🧥"),     # zimní bunda
]


def in_range(tmax, low, high):
    """True, když zaokrouhlená teplota je v rozsahu low–high (obě včetně, None = bez hranice)."""
    t = round(tmax)
    return (low is None or t >= low) and (high is None or t <= high)


def icon(tmax):
    """Ikona podle teploty: 24 -> ☀️, 12 -> 🌤️, 3 nebo −5 -> 🧥. Bez teploty -> ''."""
    if tmax is None:
        return ""
    for name, low, high, sign in CATEGORIES:
        if in_range(tmax, low, high):
            return sign
    return ""


def monthly_averages(daily):
    """Z odpovědi Open-Meteo (daily: time + temperature_2m_max) spočítá {měsíc: průměr °C}."""
    sums = {}
    counts = {}
    for day, tmax in zip(daily["time"], daily["temperature_2m_max"]):
        if tmax is None:      # chybějící měření přeskočit
            continue
        month = int(day[5:7])
        sums[month] = sums.get(month, 0) + tmax
        counts[month] = counts.get(month, 0) + 1
    result = {}
    for month in sums:
        result[month] = round(sums[month] / counts[month], 1)
    return result


def download(lat, lng, today):
    """Stáhne denní maxima za poslední celý rok a vrátí {měsíc: průměr °C}.
    (1 rok místo víc let: Open-Meteo počítá dlouhé dotazy jako víc dotazů -> méně narážíme na limit)"""
    year = date.fromisoformat(today).year
    params = {
        "latitude": lat,
        "longitude": lng,
        "start_date": f"{year - 1}-01-01",
        "end_date": f"{year - 1}-12-31",
        "daily": "temperature_2m_max",
        "timezone": "GMT",
    }
    response = requests.get(URL, params=params, timeout=15)
    response.raise_for_status()
    return monthly_averages(response.json()["daily"])


def fetch_climate(conn, cfg, today, get=None):
    """Stáhne teploty pro destinace platných dealů, které je ještě nemají (nejlepší dealy první).
    get = funkce (lat, lng, today) -> {měsíc: °C}; v testech náhrada. Vrací počet nových destinací."""
    settings = cfg["climate"]
    if not settings.get("enabled"):
        print("Teploty: vypnuté v config.yaml")
        return 0
    if get is None:
        get = download
    airports = load_airports()
    known = db.airports_with_climate(conn)

    # 1) destinace platných dealů (find_deals je seřazené podle skóre), 2) pak všechny ostatní z databáze
    wanted = []
    for d in find_deals(conn, cfg, today):
        code = d["row"]["destination"]
        if code not in known and code not in wanted and code in airports:
            wanted.append(code)
    for (code,) in conn.execute("SELECT DISTINCT destination FROM deals ORDER BY destination"):
        if code not in known and code not in wanted and code in airports:
            wanted.append(code)

    pause_from, pause_to = settings["pause_seconds"]
    done = 0
    errors = 0
    for code in wanted[:settings["max_new_per_run"]]:
        airport = airports[code]
        try:
            temps = get(airport.lat, airport.lng, today)
        except Exception as e:
            # Open-Meteo hlásí "moc dotazů" -> hned skončit, příští běh pokračuje (limit neobcházet)
            response = getattr(e, "response", None)
            if response is not None and response.status_code == 429:
                print("Teploty: Open-Meteo hlásí moc dotazů (429) -> končím, pokračuje se příště")
                break
            errors += 1
            print(f"Teploty {code}: chyba ({type(e).__name__})")
            if errors >= MAX_ERRORS:
                print(f"Teploty: {errors} chyby -> končím")
                break
            continue
        db.save_climate(conn, code, temps)
        done += 1
        if pause_to > 0:
            time.sleep(random.uniform(pause_from, pause_to))  # pauza, ať Open-Meteo nezatěžujeme
    print(f"Teploty: {done} nových destinací, zbývá {len(wanted) - done}")
    return done


def main():
    cfg = load_config()
    conn = db.connect(DB_PATH)
    today = datetime.now(timezone.utc).date().isoformat()
    fetch_climate(conn, cfg, today)
    conn.close()


if __name__ == "__main__":
    main()
