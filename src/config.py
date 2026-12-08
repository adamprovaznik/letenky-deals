"""Načtení a kontrola config.yaml. Spuštění: python -m src.config"""
from pathlib import Path

import yaml

# config.yaml leží o složku výš než tento soubor (src/ -> kořen projektu)
DEFAULT_PATH = Path(__file__).parent.parent / "config.yaml"


def load_config(path=DEFAULT_PATH):
    """Přečte config.yaml, zkontroluje ho a vrátí jako slovník (dict)."""
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)  # safe_load = jen data, nespustí žádný kód
    check_config(cfg)
    return cfg


def check_config(cfg):
    """Když je v configu chyba, vyhodí ValueError s popisem. Jinak nic nedělá."""

    # 1) soubor musí obsahovat "klíč: hodnota"
    if not isinstance(cfg, dict):
        raise ValueError("config: soubor je prázdný nebo nemá tvar 'klíč: hodnota'")

    # 2) měna – všechno počítáme v Kč
    if cfg.get("currency") != "CZK":
        raise ValueError(f"config: currency musí být CZK, je '{cfg.get('currency')}'")

    # 3) letiště a cena cesty na ně
    airports = cfg.get("airports")
    if not airports:
        raise ValueError("config: chybí seznam 'airports'")
    for code in airports:
        cost = airports[code]
        # kód letiště = text ze 3 velkých písmen, např. "PRG"
        if not isinstance(code, str) or len(code) != 3 or not code.isalpha() or not code.isupper():
            raise ValueError(f"config: '{code}' není kód letiště (3 velká písmena)")
        if not isinstance(cost, int) or cost < 0:
            raise ValueError(f"config: cena cesty na {code} musí být celé číslo >= 0")

    # 4) zdroje – jejich letiště musí být v seznamu výše
    sources = cfg.get("sources", {})
    for name in sources:
        src = sources[name]
        for code in src.get("airports", []):
            if code not in airports:
                raise ValueError(f"config: zdroj '{name}' má letiště {code}, které není v 'airports'")
        if "hard_stop" in src and src["hard_stop"] > src["monthly_limit"]:
            raise ValueError(f"config: zdroj '{name}' má hard_stop větší než monthly_limit")

    # 5) pásma dealů
    bands = cfg.get("deal_bands")
    if not bands:
        raise ValueError("config: chybí 'deal_bands'")
    previous_days = -1
    for band in bands:
        for key in ["name", "max_days", "min_discount_pct"]:
            if key not in band:
                raise ValueError(f"config: v pásmu {band} chybí {key}")
        if band["max_days"] < previous_days:
            raise ValueError("config: 'deal_bands' musí být seřazené podle max_days (od nejmenšího)")
        previous_days = band["max_days"]
        if band["min_discount_pct"] < 0 or band["min_discount_pct"] > 100:
            raise ValueError(f"config: pásmo '{band['name']}' má slevu mimo 0–100 %")

    # 6) duplikáty
    dup = cfg.get("duplicates", {})
    for key in ["price_tolerance_pct", "price_tolerance_czk"]:
        if key not in dup:
            raise ValueError(f"config: v 'duplicates' chybí {key}")

    # 7) nastavení dealů, obvyklé ceny a skóre – sekce musí existovat
    for section in ["deals", "baseline", "score"]:
        if section not in cfg:
            raise ValueError(f"config: chybí sekce '{section}'")

    # 8) délka pobytu podle ceny (Krok 4b) – nepovinná sekce, když je, musí dávat smysl
    stay = cfg.get("stay_by_price")
    if stay is not None:
        previous_price = 0
        for i, rule in enumerate(stay):
            for key in ["max_price", "min_days", "max_days"]:
                if key not in rule:
                    raise ValueError(f"config: ve 'stay_by_price' chybí {key}")
            if rule["min_days"] < 1 or rule["min_days"] > rule["max_days"]:
                raise ValueError("config: 'stay_by_price' musí mít 1 <= min_days <= max_days")
            last = i == len(stay) - 1
            if rule["max_price"] is None and not last:
                raise ValueError("config: 'max_price: null' smí mít jen poslední řádek 'stay_by_price'")
            if rule["max_price"] is not None and rule["max_price"] <= previous_price:
                raise ValueError("config: 'stay_by_price' musí být seřazené podle max_price (od nejmenší)")
            if rule["max_price"] is not None:
                previous_price = rule["max_price"]
        if stay[-1]["max_price"] is not None:
            raise ValueError("config: poslední řádek 'stay_by_price' musí mít max_price: null")


def print_config(cfg):
    print("Měna:", cfg["currency"])

    print("\nLetiště (cesta z Prahy):")
    for code in cfg["airports"]:
        print(f"  {code}  {cfg['airports'][code]} Kč")

    print("\nZdroje:")
    for name in cfg["sources"]:
        src = cfg["sources"][name]
        if src.get("enabled"):
            state = "zapnuto"
        else:
            state = "vypnuto"
        airports = ", ".join(src["airports"])
        print(f"  {name} ({state}): {airports} · 0–{src['days_ahead']} dní")

    print("\nPásma dealů:")
    for band in cfg["deal_bands"]:
        line = f"  {band['name']}: do {band['max_days']} dní -> sleva {band['min_discount_pct']} %+"
        print(line)
    print(f"  ve všech pásmech také: cena pod {cfg['deals']['absolute_max_czk_per_km']} Kč/km")

    dup = cfg["duplicates"]
    print(f"\nDuplikáty: tolerance min({dup['price_tolerance_pct']} %, {dup['price_tolerance_czk']} Kč)")


# spustí se jen při "python -m src.config", ne při importu z jiného souboru
if __name__ == "__main__":
    print_config(load_config())
