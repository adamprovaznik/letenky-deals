"""SerpApi – Google Flights Deals. Vrací seznam Deal (jednosměrné lety, ceny v Kč).

Když je vyčerpaný limit nebo SerpApi nefunguje, vrátí prázdný seznam – appka jede dál bez něj.
"""
import os
from datetime import date, datetime, timedelta, timezone

import requests
from dotenv import load_dotenv

from src.models import Deal

# Jak dopadl poslední fetch: "ok", "limit" (vyčerpaný limit), "no_key", "error".
# fetch.py podle "limit" zapíše upozornění, které pak přijde e-mailem.
last_status = "ok"

SEARCH_URL = "https://serpapi.com/search"
ACCOUNT_URL = "https://serpapi.com/account"  # stav účtu, do limitu se nepočítá


def fetch(cfg):
    global last_status
    settings = cfg["sources"]["serpapi"]
    last_status = "error"

    load_dotenv()  # načte .env do proměnných prostředí
    api_key = os.getenv("SERPAPI_KEY")
    if not api_key:
        print("SerpApi: chybí SERPAPI_KEY v .env -> přeskakuju")
        last_status = "no_key"
        return []

    # 1) kolik hledání už tento měsíc proběhlo
    # Pozor: text chyby z requests obsahuje celou adresu i s api_key -> vypisujeme jen typ chyby.
    try:
        account = requests.get(ACCOUNT_URL, params={"api_key": api_key}, timeout=15).json()
    except requests.RequestException as e:
        print(f"SerpApi: nejde zjistit stav účtu ({type(e).__name__}) -> přeskakuju")
        return []
    if "error" in account:
        print(f"SerpApi: {account['error']} -> přeskakuju")
        return []

    used = account.get("this_month_usage")
    if used is None:
        print("SerpApi: účet nevrátil počet hledání -> pro jistotu přeskakuju")
        return []
    remaining = settings["hard_stop"] - used
    print(f"SerpApi: tento měsíc použito {used} hledání, do stopky zbývá {max(remaining, 0)}")
    if remaining <= 0:
        print("SerpApi: limit vyčerpaný -> přeskakuju (ostatní zdroje jedou dál)")
        last_status = "limit"
        return []

    # 2) hledání: 1 dotaz = 1 letiště. Když zbývá míň hledání než letišť, vezmou se jen první.
    airports = settings["airports"][:remaining]
    today = date.today()
    last_day = today + timedelta(days=settings["days_ahead"])
    fetched_at = datetime.now(timezone.utc)
    deals = []
    for airport in airports:
        params = {
            "engine": "google_flights_deals",
            "departure_id": airport,
            "type": "2",  # jednosměrně (funguje jen spolu s outbound_date)
            "outbound_date": f"{today},{last_day}",
            "currency": "CZK",
            "gl": "cz",
            "hl": "cs",
            "api_key": api_key,
        }
        try:
            data = requests.get(SEARCH_URL, params=params, timeout=60).json()
        except requests.RequestException as e:
            print(f"SerpApi {airport}: chyba spojení ({type(e).__name__}) -> další letiště")
            continue
        if "error" in data:
            print(f"SerpApi {airport}: {data['error']} -> další letiště")
            continue
        new_deals = parse_deals(data, fetched_at)
        print(f"SerpApi {airport}: {len(new_deals)} dealů")
        deals += new_deals
    last_status = "ok"
    return deals


def parse_deals(data, fetched_at):
    """Převede odpověď SerpApi (slovník z JSONu) na seznam Deal. Vadné položky přeskočí."""
    deals = []
    for item in data.get("deals", []):
        try:
            deal = Deal(
                source="serpapi",
                origin=item["departure_airport_code"],
                destination=item["arrival_airport_code"],
                dep_date=date.fromisoformat(item["outbound_date"]),
                price_czk=item["price"],
                booking_url=item["flight_link"],
                fetched_at=fetched_at,
                destination_name=item.get("name"),  # .get = když chybí, dá None
                country=item.get("country"),
                airline=item.get("airline"),
                avg_price_czk=item.get("average_price"),
                discount_pct=item.get("discount_percentage"),
                stops=item.get("stops"),
                flight_duration_min=item.get("flight_duration"),
            )
        except (KeyError, ValueError) as e:
            # KeyError = chybí povinné pole, ValueError = Deal neprošel kontrolou
            print(f"SerpApi: přeskakuju vadný deal ({type(e).__name__}: {e})")
            continue
        deals.append(deal)
    return deals
