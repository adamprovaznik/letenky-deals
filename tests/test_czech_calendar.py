from datetime import date

from src.czech_calendar import easter_sunday, holidays, is_free_day, is_weekend_trip


def test_easter():
    assert easter_sunday(2026) == date(2026, 4, 5)
    assert easter_sunday(2027) == date(2027, 3, 28)


def test_holidays():
    h = holidays(2027)
    assert date(2027, 3, 26) in h     # Velký pátek
    assert date(2027, 3, 29) in h     # Velikonoční pondělí
    assert date(2027, 5, 1) in h
    assert date(2027, 12, 24) in h
    assert date(2027, 3, 30) not in h


def test_free_day():
    assert is_free_day(date(2026, 12, 12))      # sobota
    assert is_free_day(date(2026, 11, 17))      # úterý, ale svátek
    assert not is_free_day(date(2026, 12, 9))   # středa


# prosinec 2026: pá 11. 12., so 12., ne 13., po 14.
def test_weekend_trips():
    assert is_weekend_trip("2026-12-11", "2026-12-13")       # pá -> ne
    assert is_weekend_trip("2026-12-10", "2026-12-13")       # čt -> ne (± 1 den)
    assert is_weekend_trip("2026-12-11", "2026-12-14")       # pá -> po
    assert is_weekend_trip("2026-12-10", "2026-12-14")       # čt -> po
    assert is_weekend_trip("2026-12-12", "2026-12-13")       # so -> ne
    assert is_weekend_trip("2026-12-11", "2026-12-12")       # pá -> so
    assert not is_weekend_trip("2026-12-09", "2026-12-13")   # st -> ne: 2 pracovní dny navíc
    assert not is_weekend_trip("2026-12-07", "2026-12-09")   # po -> st: žádný volný den
    assert not is_weekend_trip("2026-12-11", "2026-12-20")   # moc dlouhé


def test_long_weekend_around_holiday():
    # Velikonoce 2027: pá 26. 3. a po 29. 3. svátek -> čt 25. 3. -> út 30. 3. je prodloužený víkend
    assert is_weekend_trip("2027-03-25", "2027-03-30")
    # 17. 11. 2026 je úterý: so 14. 11. -> st 18. 11. (po 16. je jediný pracovní den mezi)
    assert is_weekend_trip("2026-11-14", "2026-11-18")
