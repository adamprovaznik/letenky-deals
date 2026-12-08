import pytest

from src.config import load_config

VALID = """
currency: CZK
airports: {PRG: 0, VIE: 700}
sources:
  serpapi: {enabled: true, airports: [PRG, VIE], days_ahead: 7, monthly_limit: 250, hard_stop: 245}
deal_bands:
  - {name: last-minute, max_days: 3, min_discount_pct: 50}
  - {name: brzy, max_days: 7, min_discount_pct: 60}
duplicates: {price_tolerance_pct: 5, price_tolerance_czk: 200}
deals: {absolute_max_czk_per_km: 0.22, extreme_discount_pct: 90}
baseline: {days: 60, min_days_with_data: 5, min_days_before: 8, history_keep_days_after_departure: 7}
score: {discount_pct: 3, saved_per_100_czk: 2, proximity_max: 40, direct: 10, new_today: 10}
"""


def write(tmp_path, text):
    p = tmp_path / "config.yaml"
    p.write_text(text, encoding="utf-8")
    return p


def test_real_config_loads():
    cfg = load_config()
    assert cfg["currency"] == "CZK"
    assert "PRG" in cfg["airports"]


def test_valid_config(tmp_path):
    cfg = load_config(write(tmp_path, VALID))
    assert cfg["airports"]["VIE"] == 700


def test_unknown_airport_in_source(tmp_path):
    with pytest.raises(ValueError, match="PGR"):
        load_config(write(tmp_path, VALID.replace("[PRG, VIE]", "[PGR, VIE]")))


def test_bad_airport_code(tmp_path):
    with pytest.raises(ValueError, match="kód letiště"):
        load_config(write(tmp_path, VALID.replace("VIE: 700", "vie: 700")))


def test_bands_not_sorted(tmp_path):
    with pytest.raises(ValueError, match="seřazené"):
        load_config(write(tmp_path, VALID.replace("max_days: 7", "max_days: 2")))


def test_discount_out_of_range(tmp_path):
    with pytest.raises(ValueError, match="0–100"):
        load_config(write(tmp_path, VALID.replace("min_discount_pct: 60", "min_discount_pct: 160")))


def test_hard_stop_over_limit(tmp_path):
    with pytest.raises(ValueError, match="hard_stop"):
        load_config(write(tmp_path, VALID.replace("hard_stop: 245", "hard_stop: 300")))


@pytest.mark.parametrize("text", ["", "jen text bez struktury"])
def test_empty_or_broken_config(tmp_path, text):
    with pytest.raises(ValueError, match="prázdný"):
        load_config(write(tmp_path, text))


BANDS = """deal_bands:
  - {name: last-minute, max_days: 3, min_discount_pct: 50}
  - {name: brzy, max_days: 7, min_discount_pct: 60}
"""


# (co v VALID nahradit, čím, jaký text čekáme v chybě)
@pytest.mark.parametrize("old, new, error", [
    ("currency: CZK", "currency: EUR", "CZK"),
    ("airports: {PRG: 0, VIE: 700}", "airports: {}", "chybí seznam"),
    ("VIE: 700", "VIE: -100", "cena cesty"),
    ("VIE: 700", "VIE: sedmset", "cena cesty"),
    ("min_discount_pct: 60", "min_discount_pct: -1", "0–100"),
    (BANDS, "", "deal_bands"),
    ("{name: brzy, max_days: 7, min_discount_pct: 60}", "{name: brzy, max_days: 7}", "min_discount_pct"),
    ("duplicates: {price_tolerance_pct: 5, price_tolerance_czk: 200}", "", "duplicates"),
    ("score: {", "skore: {", "score"),
])
def test_invalid_config(tmp_path, old, new, error):
    assert old in VALID  # pojistka: kdyby se VALID změnil, replace by tiše nic neudělal
    with pytest.raises(ValueError, match=error):
        load_config(write(tmp_path, VALID.replace(old, new)))


def test_discount_boundaries_ok(tmp_path):
    text = VALID.replace("min_discount_pct: 50", "min_discount_pct: 0").replace(
        "min_discount_pct: 60", "min_discount_pct: 100")
    load_config(write(tmp_path, text))  # 0 a 100 % jsou ještě v pořádku → žádná chyba


STAY = """
stay_by_price:
  - {max_price: 1000, min_days: 1, max_days: 3}
  - {max_price: null, min_days: 7, max_days: 14}
"""


def test_stay_by_price_ok(tmp_path):
    cfg = load_config(write(tmp_path, VALID + STAY))
    assert cfg["stay_by_price"][-1]["max_price"] is None


def test_stay_by_price_last_must_be_null(tmp_path):
    with pytest.raises(ValueError, match="null"):
        load_config(write(tmp_path, VALID + STAY.replace("max_price: null", "max_price: 5000")))


def test_stay_by_price_min_over_max(tmp_path):
    with pytest.raises(ValueError, match="min_days"):
        load_config(write(tmp_path, VALID + STAY.replace("min_days: 1, max_days: 3", "min_days: 4, max_days: 3")))
