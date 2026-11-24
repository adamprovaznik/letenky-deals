from datetime import date, datetime, timezone

import pytest

from src.models import Deal


def make_deal(**changes):
    """Deal podle reálné odpovědi SerpApi (PRG → Gdańsk).

    make_deal(price_czk=0) = stejný deal, jen s cenou 0.
    **changes posbírá všechna pojmenovaná pole do slovníku, data.update je přepíše.
    """
    data = dict(
        source="serpapi",
        origin="PRG",
        destination="GDN",
        dep_date=date(2026, 11, 28),
        price_czk=709,
        booking_url="https://www.google.com/travel/flights?tfs=xyz",
        fetched_at=datetime(2026, 11, 24, 7, 0, tzinfo=timezone.utc),
        destination_name="Gdańsk",
        country="Poland",
        airline="Ryanair",
        avg_price_czk=2341,
        discount_pct=70,
        stops=0,
        flight_duration_min=80,
    )
    data.update(changes)
    return Deal(**data)


def test_create_deal():
    d = make_deal()
    assert d.destination == "GDN"
    assert d.dep_time is None  # Google Deals čas odletu neposílá


def test_days_to_departure():
    assert make_deal().days_to_departure(date(2026, 11, 24)) == 4
    assert make_deal().days_to_departure(date(2026, 11, 28)) == 0   # odlet dnes
    assert make_deal().days_to_departure(date(2026, 11, 30)) == -2  # už odletělo


def test_saved_czk():
    assert make_deal().saved_czk() == 2341 - 709
    assert make_deal(avg_price_czk=None).saved_czk() is None


@pytest.mark.parametrize("changes", [
    {"origin": "prg"},
    {"destination": "GDNX"},
    {"destination": "PRG"},             # odkud = kam
    {"price_czk": 0},
    {"price_czk": -100},
    {"price_czk": 709.5},               # ne celé číslo
    {"price_czk": "709"},               # text místo čísla
    {"booking_url": ""},
    {"fetched_at": datetime(2026, 11, 24, 7, 0)},  # bez časového pásma
])
def test_invalid_deal(changes):
    with pytest.raises(ValueError):
        make_deal(**changes)
