"""Test: last-minute dealy z Prahy na příštích 7 dní (Google Flights Deals přes SerpApi). 1 spuštění = 1 hledání."""
import os
from datetime import date, timedelta

import requests
from dotenv import load_dotenv

load_dotenv()
KEY = os.getenv("SERPAPI_KEY")
if not KEY:
    raise SystemExit("Chybí SERPAPI_KEY v souboru .env")

dnes = date.today()
params = {
    "engine": "google_flights_deals",
    "departure_id": "PRG",
    "type": "2",  # jednosměrně (funguje jen spolu s outbound_date)
    "outbound_date": f"{dnes},{dnes + timedelta(days=7)}",
    "currency": "CZK",
    "api_key": KEY,
}
data = requests.get("https://serpapi.com/search", params=params, timeout=90).json()
if "error" in data:
    raise SystemExit(f"Chyba SerpApi: {data['error']}")

deals = sorted(data.get("deals", []), key=lambda x: -(x.get("discount_percentage") or 0))
print(f"Nalezeno dealů: {len(deals)}\n")
for d in deals:
    print(f"{d['outbound_date']} | PRG → {d['name']} ({d['arrival_airport_code']}) | {d['price']} Kč "
          f"(obvykle {d.get('average_price', '?')}, -{d.get('discount_percentage', '?')} %) | {d.get('airline', '')}")
