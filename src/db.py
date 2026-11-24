"""SQLite databáze: ukládání letů, historie cen a běhů zdrojů.

Tabulky:
  deals          1 řádek = 1 let (aktuální cena, kdy jsme ho viděli poprvé/naposledy)
  price_history  ceny v čase – při změně ceny + 1× denně (nikdy nemazat, počítá se z ní obvyklá cena)
  runs           každý běh zdroje – podle toho poznáme, že deal "už neplatí"
"""
import sqlite3
from pathlib import Path

# SQL příkazy pro vytvoření tabulek. "IF NOT EXISTS" = když už tabulka je, nic se nestane.
SCHEMA = """
CREATE TABLE IF NOT EXISTS deals (
    id                  INTEGER PRIMARY KEY,   -- číslo řádku, SQLite ho přidělí sám
    origin              TEXT NOT NULL,
    destination         TEXT NOT NULL,
    dep_date            TEXT NOT NULL,         -- '2026-11-28' (SQLite nemá typ datum -> text)
    dep_time            TEXT,                  -- '06:15', nebo NULL když čas neznáme
    airline             TEXT,
    flight_number       TEXT,
    price_czk           INTEGER NOT NULL,      -- aktuální cena
    avg_price_czk       INTEGER,
    discount_pct        INTEGER,
    source              TEXT NOT NULL,         -- odkud je aktuální cena
    booking_url         TEXT,                  -- jen odkaz Googlu; Ryanair se poskládá z trasy a data
    destination_name    TEXT,
    country             TEXT,
    stops               INTEGER,
    flight_duration_min INTEGER,
    first_seen          TEXT NOT NULL,         -- UTC, '2026-11-24T07:00:00+00:00'
    last_seen           TEXT NOT NULL
);
-- index = "rejstřík", ať hledání podle trasy a dne nemusí procházet celou tabulku
CREATE INDEX IF NOT EXISTS idx_deals_route ON deals (origin, destination, dep_date);

CREATE TABLE IF NOT EXISTS price_history (
    id        INTEGER PRIMARY KEY,
    deal_id   INTEGER NOT NULL REFERENCES deals(id),  -- cizí klíč: ke kterému letu cena patří
    price_czk INTEGER NOT NULL,
    source    TEXT NOT NULL,
    seen_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_history_deal ON price_history (deal_id);

CREATE TABLE IF NOT EXISTS runs (
    id          INTEGER PRIMARY KEY,
    source      TEXT NOT NULL,
    started_at  TEXT NOT NULL,
    deals_count INTEGER NOT NULL,
    ok          INTEGER NOT NULL      -- 1 = přišla data, 0 = zdroj spadl nebo nic nevrátil
);
"""


def connect(path):
    """Otevře databázi (soubor vznikne sám) a vytvoří tabulky, pokud ještě nejsou.
    path=":memory:" = databáze jen v paměti (pro testy, nic se neukládá na disk)."""
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)  # složka data/
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row             # řádky jde číst podle jména: row["price_czk"]
    conn.execute("PRAGMA foreign_keys = ON")   # SQLite cizí klíče hlídá, jen když se mu to řekne
    conn.executescript(SCHEMA)
    return conn


def save_deals(conn, deals, cfg):
    """Uloží seznam Deal ze VŠECH zdrojů jednoho běhu (proto najednou, ne po zdrojích).
    Stejný let, který už v DB je, jen aktualizuje (žádné duplikáty).
    Vrací (počet nových, počet aktualizovaných)."""
    new_count = 0
    updated_count = 0
    # lety uložené v tomto běhu: id -> (konečná cena, zdroj, čas).
    # Podle toho poznáme "stejný běh" a historii zapíšeme až s konečnou cenou.
    this_run = {}

    for deal in deals:
        seen_at = deal.fetched_at.isoformat(timespec="seconds")
        dep_date = deal.dep_date.isoformat()
        if deal.dep_time is None:
            dep_time = None
        else:
            dep_time = deal.dep_time.strftime("%H:%M")
        # odkaz Ryanairu neukládáme (poskládá se z trasy a data) -> menší databáze
        if deal.source == "ryanair":
            booking_url = None
        else:
            booking_url = deal.booking_url

        existing = find_same_deal(conn, deal, dep_time, cfg)

        if existing is None:
            # ---- nový let -> INSERT ----
            cursor = conn.execute(
                """INSERT INTO deals (origin, destination, dep_date, dep_time, airline, flight_number,
                       price_czk, avg_price_czk, discount_pct, source, booking_url,
                       destination_name, country, stops, flight_duration_min, first_seen, last_seen)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (deal.origin, deal.destination, dep_date, dep_time, deal.airline, deal.flight_number,
                 deal.price_czk, deal.avg_price_czk, deal.discount_pct, deal.source, booking_url,
                 deal.destination_name, deal.country, deal.stops, deal.flight_duration_min,
                 seen_at, seen_at),
            )
            deal_id = cursor.lastrowid  # id, které SQLite novému řádku přidělil
            price = deal.price_czk
            source = deal.source
            new_count += 1
        else:
            # ---- let už v DB je -> UPDATE ----
            deal_id = existing["id"]
            # Dva různé zdroje ve stejném běhu (např. Google i Ryanair) -> necháme levnější.
            # Jinak platí nejnovější cena (cena mohla i zdražit).
            same_run = deal_id in this_run
            if same_run and existing["source"] != deal.source and existing["price_czk"] <= deal.price_czk:
                price = existing["price_czk"]
                source = existing["source"]
            else:
                price = deal.price_czk
                source = deal.source
            # COALESCE(?, sloupec) = vezmi novou hodnotu, a když je NULL, nech starou.
            # Takže prázdná hodnota nic nepřepíše (Ryanair nezná obvyklou cenu, Google nezná čas).
            conn.execute(
                """UPDATE deals SET
                       price_czk = ?, source = ?, last_seen = ?,
                       dep_time = COALESCE(?, dep_time),
                       flight_number = COALESCE(?, flight_number),
                       avg_price_czk = COALESCE(?, avg_price_czk),
                       discount_pct = COALESCE(?, discount_pct),
                       booking_url = COALESCE(?, booking_url),
                       destination_name = COALESCE(?, destination_name),
                       country = COALESCE(?, country),
                       stops = COALESCE(?, stops),
                       flight_duration_min = COALESCE(?, flight_duration_min)
                   WHERE id = ?""",
                (price, source, seen_at, dep_time, deal.flight_number, deal.avg_price_czk,
                 deal.discount_pct, booking_url, deal.destination_name, deal.country, deal.stops,
                 deal.flight_duration_min, deal_id),
            )
            updated_count += 1

        this_run[deal_id] = (price, source, seen_at)

    # ---- historie ceny: 1 záznam za let a běh (konečná cena),
    #      jen když se cena změnila, nebo když dnes ještě záznam nemá ----
    for deal_id in this_run:
        price, source, seen_at = this_run[deal_id]
        last = conn.execute(
            "SELECT price_czk, seen_at FROM price_history WHERE deal_id = ? ORDER BY id DESC LIMIT 1",
            (deal_id,),
        ).fetchone()
        # seen_at[:10] = jen datum '2026-11-24' z '2026-11-24T07:00:00+00:00'
        if last is None or last["price_czk"] != price or last["seen_at"][:10] != seen_at[:10]:
            conn.execute(
                "INSERT INTO price_history (deal_id, price_czk, source, seen_at) VALUES (?, ?, ?, ?)",
                (deal_id, price, source, seen_at),
            )

    conn.commit()  # uloží všechno naráz (transakce) – rychlejší a při pádu nezůstane půlka
    return new_count, updated_count


def find_same_deal(conn, deal, dep_time, cfg):
    """Najde v DB stejný let (podle pravidel o duplikátech v PLAN.md). Když není, vrátí None."""
    # kandidáti: stejná trasa, den a aerolinka.
    # "airline IS ?" místo "=": IS umí porovnat i NULL (když aerolinku neznáme).
    candidates = conn.execute(
        "SELECT * FROM deals WHERE origin = ? AND destination = ? AND dep_date = ? AND airline IS ?",
        (deal.origin, deal.destination, deal.dep_date.isoformat(), deal.airline),
    ).fetchall()

    tolerance_pct = cfg["duplicates"]["price_tolerance_pct"]
    tolerance_czk = cfg["duplicates"]["price_tolerance_czk"]

    for row in candidates:
        # 1) oba znají čas -> stejný let jen když čas sedí (ranní a večerní let jsou 2 lety)
        if row["dep_time"] is not None and dep_time is not None:
            if row["dep_time"] == dep_time:
                return row
            continue

        # 2) stejný zdroj a čas chybí (Google vs. Google) -> stejný let
        if row["source"] == deal.source:
            return row

        # 3) jiný zdroj, jednomu chybí čas -> stejný let, jen když je cena skoro stejná:
        #    rozdíl max 5 % z levnější ceny A zároveň max 200 Kč
        cheaper = min(row["price_czk"], deal.price_czk)
        tolerance = min(cheaper * tolerance_pct / 100, tolerance_czk)
        if abs(row["price_czk"] - deal.price_czk) <= tolerance:
            return row

    return None


def save_run(conn, source, started_at, deals_count, ok):
    """Zapíše jeden běh zdroje do tabulky runs."""
    conn.execute(
        "INSERT INTO runs (source, started_at, deals_count, ok) VALUES (?, ?, ?, ?)",
        (source, started_at, deals_count, 1 if ok else 0),
    )
    conn.commit()
