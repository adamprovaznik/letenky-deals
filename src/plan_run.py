"""Rozhodne, co má automatický běh na GitHubu dělat: "full", "free" nebo "skip".

Proč: GitHub spouští rozvrhy (cron) zdarma, ale nespolehlivě – běhy chodí o hodiny později nebo vypadnou.
Proto workflow startuje každé 2 hodiny a o režimu nerozhoduje čas v rozvrhu, ale data v databázi:
  full = první běh dne po full_from_hour_utc, kdy SerpApi dnes ještě neběželo
         (SerpApi + Ryanair + souhrnný e-mail) -> SerpApi nikdy víc než 1× denně
  skip = Ryanair běžel před méně než min_hours_between_runs hodinami -> nic nestahovat (šetříme Ryanair)
  free = jinak (jen Ryanair; e-mail jen při 🚨)

Spuštění:
  python -m src.plan_run      vypíše režim; na GitHubu ho zapíše i do $GITHUB_OUTPUT (mode=...)
"""
import os
from datetime import datetime, timezone
from pathlib import Path

from src import db
from src.config import load_config

DB_PATH = Path(__file__).parent.parent / "data" / "deals.db"


def decide(conn, cfg, now):
    """Vrátí (režim, důvod). now = aktuální čas v UTC (datetime s časovou zónou)."""
    settings = cfg["schedule"]
    today = now.date().isoformat()

    # SerpApi dnes už běželo? (i neúspěšně -> když SerpApi nefunguje, nezkoušet to každé 2 hodiny)
    serpapi_today = conn.execute(
        "SELECT COUNT(*) FROM runs WHERE source = 'serpapi' AND started_at >= ?", (today,)
    ).fetchone()[0] > 0
    if not serpapi_today and now.hour >= settings["full_from_hour_utc"]:
        return "full", "první běh dne -> SerpApi + souhrnný e-mail"

    row = conn.execute("SELECT MAX(started_at) FROM runs WHERE source = 'ryanair'").fetchone()
    if row[0] is not None:
        hours = (now - datetime.fromisoformat(row[0])).total_seconds() / 3600
        if hours < settings["min_hours_between_runs"]:
            return "skip", f"Ryanair běžel před {hours:.1f} h -> tentokrát nic"
    return "free", "jen Ryanair"


def main():
    cfg = load_config()
    conn = db.connect(DB_PATH)
    mode, reason = decide(conn, cfg, datetime.now(timezone.utc))
    conn.close()
    print(f"Režim: {mode} ({reason})")
    # na GitHubu zapsat výsledek pro další kroky workflow
    output = os.getenv("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as f:
            f.write(f"mode={mode}\n")


if __name__ == "__main__":
    main()
