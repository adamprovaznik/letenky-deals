"""Stáhne dealy ze zdrojů, uloží je do databáze a vypíše přehled.

Spuštění:
  python -m src.fetch            všechny zapnuté zdroje
  python -m src.fetch ryanair    jen Ryanair
  python -m src.fetch serpapi    jen SerpApi (stojí 1 hledání za letiště!)
"""
import sys
from datetime import datetime, timezone
from pathlib import Path

from src import db
from src.config import load_config
from src.sources import ryanair, serpapi_deals

SOURCES = {"serpapi": serpapi_deals, "ryanair": ryanair}
SHOW_MAX = 50  # kolik nejlevnějších dealů vypsat
DB_PATH = Path(__file__).parent.parent / "data" / "deals.db"


def main():
    cfg = load_config()
    conn = db.connect(DB_PATH)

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
        # čas v UTC jako text '2026-11-24T07:00:00+00:00' (stejný formát jako v databázi)
        started = datetime.now(timezone.utc).isoformat(timespec="seconds")
        # Každý zdroj zvlášť: když jeden spadne, ostatní jedou dál.
        try:
            deals = SOURCES[name].fetch(cfg)
        except Exception as e:
            print(f"{name}: spadl ({type(e).__name__}) -> pokračuju dalším zdrojem")
            deals = []

        # SerpApi vyčerpaný -> upozornění do e-mailu (1× za měsíc)
        limit_reached = name == "serpapi" and serpapi_deals.last_status == "limit"
        if limit_reached:
            db.add_notice(conn, "serpapi_limit", started[:7],
                          "SerpApi: vyčerpaný měsíční limit hledání. Appka jede dál jen na zdarma "
                          "zdrojích (Ryanair) do začátku dalšího měsíce.", started)

        # 0 dealů = zdroj se přeskočil (limit SerpApi), spadl nebo nic nevrátil -> běh neplatí jako úspěšný,
        # jinak by všechny jeho dřívější dealy vypadaly, že "už neplatí".
        # Stejně tak přerušený Ryanair (po 3 chybách) – má jen část letišť.
        ok = len(deals) > 0
        if name == "ryanair" and ryanair.last_status == "aborted":
            ok = False
        db.save_run(conn, name, started, len(deals), ok=ok)

        # zdroj nic nestáhl 3 běhy po sobě -> upozornění do e-mailu (1× za den).
        # Vyčerpaný limit SerpApi je normální stav, ten se hlásí zvlášť (výš).
        if not limit_reached and db.last_runs_failed(conn, name, 3):
            db.add_notice(conn, f"{name}_down", started[:10],
                          f"{name}: posledních 3 běhů nic nestáhlo. Možná zdroj blokuje servery "
                          "GitHubu nebo změnil API – podívej se do výpisu běhu v GitHub Actions.", started)
        print(f"{name}: celkem {len(deals)} dealů")
        all_deals += deals

    # Uložit všechny zdroje NAJEDNOU: když Google i Ryanair najdou stejný let,
    # nechá se levnější cena a do historie jde jen jedna (konečná) cena.
    new, updated = db.save_deals(conn, all_deals, cfg)
    print(f"\nDo DB: nových {new}, aktualizovaných {updated}")

    # souhrn tras za dnešek (z toho se počítá obvyklá cena) a úklid historie odletěných letů
    today = datetime.now(timezone.utc).date().isoformat()
    db.update_route_daily(conn, today, cfg)
    cleaned = db.cleanup_history(conn, today, cfg)
    if cleaned > 0:
        print(f"Historie {cleaned} odletěných letů shrnuta a smazána")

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

    # velikost databáze, ať je vidět, jak roste
    deals_count = conn.execute("SELECT COUNT(*) FROM deals").fetchone()[0]
    history_count = conn.execute("SELECT COUNT(*) FROM price_history").fetchone()[0]
    daily_count = conn.execute("SELECT COUNT(*) FROM route_daily").fetchone()[0]
    size_mb = DB_PATH.stat().st_size / 1024 / 1024
    print(f"\nDB {DB_PATH.name}: {size_mb:.1f} MB · {deals_count} letů · {history_count} cen v historii"
          f" · {daily_count} denních souhrnů tras")
    # GitHub nepřijme soubor nad 100 MB -> od 50 MB upozornit (1× za měsíc), ať je čas uklidit
    if size_mb > 50:
        now_text = datetime.now(timezone.utc).isoformat(timespec="seconds")
        db.add_notice(conn, "db_size", now_text[:7],
                      f"Databáze má {size_mb:.0f} MB. GitHub přijme max 100 MB – je čas promazat staré lety.",
                      now_text)
    print("Dealy: python -m src.deals")
    conn.close()


if __name__ == "__main__":
    main()
