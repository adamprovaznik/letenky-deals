"""Ryanair přes knihovnu ryanair-py (bez klíče, zdarma). Vrací seznam Deal."""
import random
import time
from datetime import date, datetime, timedelta, timezone

from ryanair import Ryanair  # knihovna ryanair-py (ne tento soubor)

from src.models import Deal

MAX_ERRORS = 3  # po tolika chybách Ryanair vzdáme (asi nás blokují -> neobcházet)

# Jak dopadl poslední fetch: "ok", nebo "aborted" (skončil po MAX_ERRORS chybách, data jsou neúplná).
# fetch.py pak běh nepočítá jako úspěšný -> lety z letišť, na která nedošlo, nevypadají jako neplatné.
last_status = "ok"


def fetch(cfg):
    global last_status
    last_status = "ok"
    settings = cfg["sources"]["ryanair"]
    pause_from, pause_to = settings["pause_seconds"]
    today = date.today()
    fetched_at = datetime.now(timezone.utc)

    # Jaké úseky dat se budou ptát (od, do):
    # 1. dny 8–60 jedním dotazem -> nejlevnější let do každé destinace za celé období.
    #    Je první schválně: když tady nic není, Ryanair z letiště nelétá a zbytek se přeskočí.
    # 2. dny 0–7 po jednotlivých dnech -> cena na každý den.
    ranges = []
    ranges.append((today + timedelta(days=settings["day_by_day"] + 1),
                   today + timedelta(days=settings["days_ahead"])))
    for day in range(settings["day_by_day"] + 1):
        d = today + timedelta(days=day)
        ranges.append((d, d))

    api = Ryanair(currency="CZK")
    deals = []
    errors = 0
    for airport in settings["airports"]:
        airport_count = 0
        for date_from, date_to in ranges:
            failed = False
            try:
                flights = api.get_cheapest_flights(airport, date_from, date_to)
            except Exception as e:
                failed = True
                errors += 1
                print(f"Ryanair {airport} {date_from}: chyba ({type(e).__name__}: {e})")
                if errors >= MAX_ERRORS:
                    print(f"Ryanair: {errors} chyby -> končím s Ryanairem")
                    last_status = "aborted"
                    return deals
                flights = []

            for flight in flights:
                deal = flight_to_deal(flight, fetched_at)
                if deal is not None:
                    deals.append(deal)
                    airport_count += 1

            time.sleep(random.uniform(pause_from, pause_to))  # pauza, ať Ryanair nezatěžujeme

            # Po prvním dotazu (8–60 dní): žádný let a žádná chyba -> možná odsud Ryanair nelétá.
            # Ověříme jedním dotazem celý příští týden (0–7), ať nepřijdeme o last-minute lety
            # (např. poslední lety sezóny). Když je i ten prázdný, letiště přeskočíme.
            if (date_from, date_to) == ranges[0] and len(flights) == 0 and not failed:
                try:
                    week = api.get_cheapest_flights(airport, today, today + timedelta(days=settings["day_by_day"]))
                except Exception:
                    week = None  # chyba -> nevíme, radši projdeme dny 0–7 normálně
                time.sleep(random.uniform(pause_from, pause_to))
                if week == []:
                    print(f"Ryanair {airport}: v příštích {settings['days_ahead']} dnech žádný let -> přeskakuju")
                    break
        print(f"Ryanair {airport}: {airport_count} letů")
    return deals


def ryanair_url(origin, destination, dep_date):
    """Odkaz na rezervaci na ryanair.com. Do DB se neukládá – kdykoli se dá poskládat znovu."""
    return ("https://www.ryanair.com/cz/cs/trip/flights/select?adults=1&teens=0&children=0&infants=0"
            f"&dateOut={dep_date}&isReturn=false"
            f"&originIata={origin}&destinationIata={destination}")


def flight_to_deal(flight, fetched_at):
    """Převede jeden let z knihovny ryanair-py na Deal. Když let nejde použít, vrátí None."""
    if flight.currency != "CZK":
        print(f"Ryanair: let {flight.flightNumber} je v {flight.currency}, ne v CZK -> zahazuju")
        return None

    # destinationFull je např. "Gdansk, Poland" -> název "Gdansk", země "Poland"
    if ", " in flight.destinationFull:
        name, country = flight.destinationFull.rsplit(", ", 1)  # rozdělí u poslední čárky
    else:
        name, country = flight.destinationFull, None

    dep_date = flight.departureTime.date()
    url = ryanair_url(flight.origin, flight.destination, dep_date)

    try:
        return Deal(
            source="ryanair",
            origin=flight.origin,
            destination=flight.destination,
            dep_date=dep_date,
            dep_time=flight.departureTime.time(),
            price_czk=round(flight.price),  # knihovna dává desetinné číslo -> celé Kč
            booking_url=url,
            fetched_at=fetched_at,
            destination_name=name,
            country=country,
            airline="Ryanair",
            flight_number=flight.flightNumber,
            stops=0,  # Ryanair prodává jen přímé lety
        )
    except ValueError as e:
        print(f"Ryanair: přeskakuju vadný let ({e})")
        return None
