"""České státní svátky a víkendové výlety (bez další knihovny).

is_weekend_trip: výlet se vejde do víkendu / prodlouženého víkendu kolem svátku, ± 1 den.
"""
from datetime import date, timedelta

# pevné svátky (měsíc, den)
FIXED_HOLIDAYS = [(1, 1), (5, 1), (5, 8), (7, 5), (7, 6), (9, 28), (10, 28), (11, 17), (12, 24), (12, 25), (12, 26)]


def easter_sunday(year):
    """Velikonoční neděle (gregoriánský kalendář, tzv. anonymní algoritmus)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return date(year, month, day)


def holidays(year):
    """Množina dnů, kdy je v Česku státní svátek (vč. Velkého pátku a Velikonočního pondělí)."""
    days = {date(year, m, d) for m, d in FIXED_HOLIDAYS}
    easter = easter_sunday(year)
    days.add(easter - timedelta(days=2))  # Velký pátek
    days.add(easter + timedelta(days=1))  # Velikonoční pondělí
    return days


def is_free_day(d):
    """Sobota, neděle nebo státní svátek."""
    return d.weekday() >= 5 or d in holidays(d.year)


def is_weekend_trip(out_date, back_date, max_workdays_between=1, max_nights=5):
    """True, když výlet tam (out_date) a zpět (back_date) zabere skoro jen volné dny.

    Pravidlo: mezi odletem a návratem (bez nich) je nejvýš max_workdays_between pracovních dní
    a aspoň jeden volný den; nejvýš max_nights nocí. Příklady (bez svátků):
      pá -> ne ✔   čt -> ne ✔ (± 1 den)   pá -> po ✔   čt -> po ✔   st -> ne ✘ (2 pracovní dny)
      po -> st ✘ (žádný volný den)"""
    if isinstance(out_date, str):
        out_date = date.fromisoformat(out_date)
    if isinstance(back_date, str):
        back_date = date.fromisoformat(back_date)
    nights = (back_date - out_date).days
    if nights < 1 or nights > max_nights:
        return False
    workdays = 0
    free_days = 0
    d = out_date + timedelta(days=1)
    while d < back_date:
        if is_free_day(d):
            free_days += 1
        else:
            workdays += 1
        d += timedelta(days=1)
    # krátký výlet so -> ne: mezi nimi jen sobota/neděle; pá -> so: mezi nimi nic -> volný den je návrat
    if free_days == 0 and nights == 1 and is_free_day(back_date):
        free_days = 1
    return workdays <= max_workdays_between and free_days >= 1
