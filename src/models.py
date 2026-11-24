"""Datový model: jeden deal = jeden jednosměrný let s cenou. Všechny zdroje vrací Deal."""
from dataclasses import dataclass
from datetime import date, datetime, time


# @dataclass = Python sám vytvoří __init__ z vyjmenovaných polí.
# "int | None" znamená: celé číslo, nebo None (= zdroj tuhle věc nezná).
@dataclass
class Deal:
    # povinná pole
    source: str               # "serpapi", "ryanair", ...
    origin: str               # odkud, např. "PRG"
    destination: str          # kam, např. "GDN"
    dep_date: date            # den odletu (místní čas letiště)
    price_czk: int
    booking_url: str          # bez odkazu se deal nesmí zobrazit
    fetched_at: datetime      # kdy staženo, v UTC
    # nepovinná pole (mají výchozí hodnotu None)
    dep_time: time | None = None           # Ryanair zná, Google Deals ne
    destination_name: str | None = None
    country: str | None = None
    airline: str | None = None
    flight_number: str | None = None       # Ryanair zná, např. "FR 1234"
    avg_price_czk: int | None = None       # obvyklá cena
    discount_pct: int | None = None        # sleva v %
    stops: int | None = None               # 0 = přímý let
    flight_duration_min: int | None = None

    def __post_init__(self):
        """Python ji zavolá hned po vytvoření dealu. Špatná data tu zastavíme."""
        # kód letiště = 3 velká písmena, např. "PRG"
        if len(self.origin) != 3 or not self.origin.isalpha() or not self.origin.isupper():
            raise ValueError(f"Deal: '{self.origin}' není kód letiště (3 velká písmena)")
        if len(self.destination) != 3 or not self.destination.isalpha() or not self.destination.isupper():
            raise ValueError(f"Deal: '{self.destination}' není kód letiště (3 velká písmena)")
        if self.origin == self.destination:
            raise ValueError(f"Deal: odkud a kam je stejné letiště ({self.origin})")

        # dataclass typy jen popisuje, nekontroluje -> cenu kontrolujeme sami
        if not isinstance(self.price_czk, int):
            raise ValueError(f"Deal: cena musí být celé číslo, je '{self.price_czk}'")
        if self.price_czk <= 0:
            raise ValueError(f"Deal: cena musí být > 0, je {self.price_czk}")

        if not self.booking_url:
            raise ValueError("Deal: chybí odkaz na letenku")
        if self.fetched_at.tzinfo is None:
            raise ValueError("Deal: fetched_at musí mít časové pásmo (UTC)")

    def days_to_departure(self, today):
        """Kolik dní zbývá do odletu (0 = dnes, záporné = už odletělo)."""
        return (self.dep_date - today).days

    def saved_czk(self):
        """Kolik Kč ušetříš oproti obvyklé ceně. None, když obvyklou cenu neznáme."""
        if self.avg_price_czk is None:
            return None
        return self.avg_price_czk - self.price_czk
