"""Test: nejlevnější lety Ryanairu z Prahy na příštích 7 dní (bez API klíče)."""
from datetime import date, timedelta

from ryanair import Ryanair

api = Ryanair(currency="CZK")
dnes = date.today()
lety = api.get_cheapest_flights("PRG", dnes, dnes + timedelta(days=7))
print(f"Nalezeno letů: {len(lety)}\n")
for f in sorted(lety, key=lambda x: x.price)[:20]:
    print(f"{f.origin} → {f.destinationFull} | {f.departureTime:%d.%m. %H:%M} | {f.price} {f.currency}")
