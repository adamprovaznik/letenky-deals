"""Stáhne dealy ze zdrojů a vypíše je.

Spuštění:
  python -m src.fetch            všechny zapnuté zdroje
  python -m src.fetch ryanair    jen Ryanair
  python -m src.fetch serpapi    jen SerpApi (stojí 1 hledání za letiště!)
"""
import sys

from src.config import load_config
from src.sources import ryanair, serpapi_deals

SOURCES = {"serpapi": serpapi_deals, "ryanair": ryanair}
SHOW_MAX = 50  # kolik nejlevnějších dealů vypsat


def main():
    cfg = load_config()

    # které zdroje: z příkazové řádky (python -m src.fetch ryanair), jinak všechny
    if len(sys.argv) > 1:
        wanted = sys.argv[1:]
    else:
        wanted = list(SOURCES)

    all_deals = []
    for name in wanted:
        if name not in SOURCES:
            print(f"Neznámý zdroj '{name}', znám: {', '.join(SOURCES)}")
            continue
        if not cfg["sources"][name].get("enabled"):
            print(f"{name}: vypnutý v config.yaml -> přeskakuju")
            continue

        print(f"\n=== {name} ===")
        # Každý zdroj zvlášť: když jeden spadne, ostatní jedou dál.
        try:
            deals = SOURCES[name].fetch(cfg)
        except Exception as e:
            print(f"{name}: spadl ({type(e).__name__}) -> pokračuju dalším zdrojem")
            continue
        print(f"{name}: celkem {len(deals)} dealů")
        all_deals += deals

    # seřadit od nejlevnějšího (key = podle čeho se řadí)
    all_deals.sort(key=lambda deal: deal.price_czk)

    print(f"\n=== {SHOW_MAX} nejlevnějších z {len(all_deals)} ===")
    for d in all_deals[:SHOW_MAX]:
        line = f"{d.origin} → {d.destination} {d.destination_name or ''} · {d.dep_date:%d. %m.}"
        if d.dep_time is not None:
            line += f" {d.dep_time:%H:%M}"
        line += f" · {d.price_czk} Kč"
        if d.avg_price_czk is not None:
            line += f" (obvykle {d.avg_price_czk} Kč"
            if d.discount_pct is not None:
                line += f", −{d.discount_pct} %"
            line += ")"
        line += f" · {d.airline or '?'} · {d.source}"
        print(line)
        print(f"    {d.booking_url}")


if __name__ == "__main__":
    main()
