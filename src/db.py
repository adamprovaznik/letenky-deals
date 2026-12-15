"""SQLite databáze: ukládání letů, historie cen a běhů zdrojů.

Tabulky:
  deals          1 řádek = 1 let (aktuální cena, kdy jsme ho viděli poprvé/naposledy, souhrn historie)
  price_history  ceny v čase – při změně ceny + 1× denně. 7 dní po odletu se shrne a smaže.
  runs           každý běh zdroje – podle toho poznáme, že deal "už neplatí"
  route_daily    souhrn trasy za den (medián, min, max) – z toho se počítá obvyklá cena
  returns        lety ZPĚT z destinace na naše letiště (Krok 4b)
  return_searches kdy jsme cestu zpět pro (destinace, den příletu, úsek pobytu) naposledy hledali
  alerts_sent    co už odešlo e-mailem (a za kolik) – znovu jen když zlevní (Krok 6)
  notices        upozornění pro e-mail, např. "SerpApi vyčerpáno" – 1× za období
"""
import sqlite3
import statistics
from datetime import date, timedelta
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

-- souhrn trasy za den: z toho se počítá obvyklá cena (zůstává navždy, je malý)
CREATE TABLE IF NOT EXISTS route_daily (
    origin                TEXT NOT NULL,
    destination           TEXT NOT NULL,
    day                   TEXT NOT NULL,   -- '2026-11-24' (den, kdy jsme ceny viděli, UTC)
    median_czk            INTEGER,         -- medián cen viděných 8+ dní před odletem (NULL = žádné)
    lastminute_median_czk INTEGER,         -- medián cen viděných 0–7 dní před odletem
    min_czk               INTEGER NOT NULL,
    max_czk               INTEGER NOT NULL,
    count                 INTEGER NOT NULL,  -- z kolika cen se počítalo
    PRIMARY KEY (origin, destination, day)   -- 1 trasa = 1 řádek za den
);

-- lety ZPĚT: z destinace dealu (from_airport) na jedno z našich letišť (to_airport).
-- Nepatří ke konkrétnímu dealu, ale k (destinace, den odletu tam) -> sdílí je dealy z různých letišť.
CREATE TABLE IF NOT EXISTS returns (
    id            INTEGER PRIMARY KEY,
    from_airport  TEXT NOT NULL,   -- destinace dealu, např. 'BCN'
    out_date      TEXT NOT NULL,   -- den letu TAM, ke kterému cestu zpět hledáme
    to_airport    TEXT NOT NULL,   -- naše letiště, např. 'PRG' nebo 'VIE'
    dep_date      TEXT NOT NULL,   -- den letu zpět
    dep_time      TEXT,
    airline       TEXT,
    flight_number TEXT,
    price_czk     INTEGER NOT NULL,
    source        TEXT NOT NULL,
    fetched_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_returns ON returns (from_airport, out_date);

CREATE TABLE IF NOT EXISTS return_searches (
    from_airport TEXT NOT NULL,
    out_date     TEXT NOT NULL,
    stay_from    INTEGER NOT NULL,  -- úsek pobytu ve dnech, např. 1–3
    stay_to      INTEGER NOT NULL,
    searched_at  TEXT NOT NULL,
    PRIMARY KEY (from_airport, out_date, stay_from)
);

-- co už odešlo e-mailem: klíč 'deal:12' nebo 'hit:12:PRG:2026-12-01' + cena v tu chvíli
CREATE TABLE IF NOT EXISTS alerts_sent (
    key       TEXT PRIMARY KEY,
    price_czk INTEGER NOT NULL,
    sent_at   TEXT NOT NULL
);

-- upozornění pro e-mail (1× za období, např. za měsíc)
CREATE TABLE IF NOT EXISTS notices (
    kind       TEXT NOT NULL,      -- 'serpapi_limit'
    period     TEXT NOT NULL,      -- '2026-12'
    text       TEXT NOT NULL,
    created_at TEXT NOT NULL,
    sent_at    TEXT,               -- NULL = ještě neodesláno
    PRIMARY KEY (kind, period)
);

-- průměrná denní maximální teplota v destinaci po měsících (z Open-Meteo, stahuje se 1× na destinaci)
CREATE TABLE IF NOT EXISTS climate (
    airport  TEXT NOT NULL,        -- IATA kód destinace, např. 'AGA'
    month    INTEGER NOT NULL,     -- 1–12
    tmax_c   REAL NOT NULL,        -- průměr denních maxim v °C
    PRIMARY KEY (airport, month)
);
"""

# Sloupce se souhrnem letu (zapíšou se, než se smaže jeho detailní historie).
# Přidávají se zvlášť přes ALTER TABLE, protože u už existující databáze
# "CREATE TABLE IF NOT EXISTS" nic nezmění (tabulka deals už je) -> tzv. migrace.
SUMMARY_COLUMNS = {
    "price_first": "INTEGER",            # první cena, kterou jsme viděli
    "price_min": "INTEGER",
    "price_max": "INTEGER",
    "price_min_days_before": "INTEGER",  # kolik dní před odletem byl let nejlevnější
    "price_changes": "INTEGER",          # kolikrát se cena změnila
}


def connect(path):
    """Otevře databázi (soubor vznikne sám) a vytvoří tabulky, pokud ještě nejsou.
    path=":memory:" = databáze jen v paměti (pro testy, nic se neukládá na disk)."""
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)  # složka data/
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row             # řádky jde číst podle jména: row["price_czk"]
    conn.execute("PRAGMA foreign_keys = ON")   # SQLite cizí klíče hlídá, jen když se mu to řekne
    conn.executescript(SCHEMA)

    # migrace: chybějící sloupce souhrnu doplnit (stará DB je nemá, nová taky ne -> přidají se)
    existing_columns = [row["name"] for row in conn.execute("PRAGMA table_info(deals)")]
    for column in SUMMARY_COLUMNS:
        if column not in existing_columns:
            conn.execute(f"ALTER TABLE deals ADD COLUMN {column} {SUMMARY_COLUMNS[column]}")
    conn.commit()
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


def last_runs_failed(conn, source, count):
    """True, když posledních `count` běhů zdroje nic nestáhlo (ok = 0). Méně běhů v DB -> False."""
    rows = conn.execute(
        "SELECT ok FROM runs WHERE source = ? ORDER BY started_at DESC LIMIT ?", (source, count)
    ).fetchall()
    if len(rows) < count:
        return False
    for r in rows:
        if r["ok"]:
            return False
    return True


def update_route_daily(conn, today, cfg):
    """Spočítá souhrn tras (medián, min, max…) za dnešek a za dny, které souhrn ještě nemají.
    today = '2026-11-24'. Starší dny se nepřepočítávají – jejich detailní historie už může být smazaná."""
    min_days_before = cfg["baseline"]["min_days_before"]

    days_in_history = [row[0] for row in conn.execute(
        "SELECT DISTINCT substr(seen_at, 1, 10) FROM price_history")]
    days_done = [row[0] for row in conn.execute("SELECT DISTINCT day FROM route_daily")]

    for day in days_in_history:
        if day != today and day in days_done:
            continue  # hotový starší den

        # všechny ceny viděné ten den + trasa a datum odletu letu
        rows = conn.execute(
            """SELECT d.origin, d.destination, d.dep_date, h.price_czk
               FROM price_history h JOIN deals d ON d.id = h.deal_id
               WHERE substr(h.seen_at, 1, 10) = ?""",
            (day,),
        ).fetchall()

        # roztřídit ceny podle trasy: {(origin, destination): {"normal": [...], "lastminute": [...]}}
        routes = {}
        for row in rows:
            key = (row["origin"], row["destination"])
            if key not in routes:
                routes[key] = {"normal": [], "lastminute": []}
            days_before = (date.fromisoformat(row["dep_date"]) - date.fromisoformat(day)).days
            if days_before >= min_days_before:
                routes[key]["normal"].append(row["price_czk"])
            else:
                routes[key]["lastminute"].append(row["price_czk"])

        for (origin, destination), prices in routes.items():
            all_prices = prices["normal"] + prices["lastminute"]
            median_normal = None
            if prices["normal"]:
                median_normal = round(statistics.median(prices["normal"]))
            median_lastminute = None
            if prices["lastminute"]:
                median_lastminute = round(statistics.median(prices["lastminute"]))
            # UPSERT: když řádek trasy pro ten den už je, přepíše se (ON CONFLICT ... DO UPDATE)
            conn.execute(
                """INSERT INTO route_daily (origin, destination, day, median_czk, lastminute_median_czk,
                                            min_czk, max_czk, count)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (origin, destination, day) DO UPDATE SET
                       median_czk = excluded.median_czk,
                       lastminute_median_czk = excluded.lastminute_median_czk,
                       min_czk = excluded.min_czk,
                       max_czk = excluded.max_czk,
                       count = excluded.count""",
                (origin, destination, day, median_normal, median_lastminute,
                 min(all_prices), max(all_prices), len(all_prices)),
            )
    conn.commit()


def cleanup_history(conn, today, cfg):
    """Lety, které odletěly před víc než 7 dny: shrne jejich historii do sloupců v deals
    (první/min/max cena, kdy byl nejlevnější, počet změn) a detailní historii smaže.
    Vrací počet shrnutých letů."""
    keep_days = cfg["baseline"]["history_keep_days_after_departure"]
    last_day = (date.fromisoformat(today) - timedelta(days=keep_days)).isoformat()

    deal_ids = [row[0] for row in conn.execute(
        """SELECT DISTINCT h.deal_id FROM price_history h JOIN deals d ON d.id = h.deal_id
           WHERE d.dep_date < ?""",
        (last_day,),
    )]

    for deal_id in deal_ids:
        dep_date = conn.execute("SELECT dep_date FROM deals WHERE id = ?", (deal_id,)).fetchone()[0]
        history = conn.execute(
            "SELECT price_czk, seen_at FROM price_history WHERE deal_id = ? ORDER BY id", (deal_id,)
        ).fetchall()
        prices = [row["price_czk"] for row in history]

        # kdy byl let poprvé nejlevnější -> kolik dní před odletem
        cheapest = min(prices)
        cheapest_row = history[prices.index(cheapest)]
        days_before = (date.fromisoformat(dep_date) - date.fromisoformat(cheapest_row["seen_at"][:10])).days

        # kolikrát se cena změnila (porovnání každé ceny s předchozí)
        changes = 0
        for i in range(1, len(prices)):
            if prices[i] != prices[i - 1]:
                changes += 1

        conn.execute(
            """UPDATE deals SET price_first = ?, price_min = ?, price_max = ?,
                   price_min_days_before = ?, price_changes = ? WHERE id = ?""",
            (prices[0], cheapest, max(prices), days_before, changes, deal_id),
        )
        conn.execute("DELETE FROM price_history WHERE deal_id = ?", (deal_id,))

    conn.commit()
    return len(deal_ids)


def save_returns(conn, from_airport, out_date, stay_from, stay_to, flights, searched_at):
    """Uloží lety zpět pro jeden úsek pobytu (např. 1–3 dny po odletu tam).
    Staré lety zpět z téhož úseku nejdřív smaže (nahrazují se čerstvými – cesta zpět nemá historii).
    flights = seznam slovníků: to_airport, dep_date, dep_time, airline, flight_number, price_czk, source.
    out_date, dep_date = text '2026-11-28'."""
    first = (date.fromisoformat(out_date) + timedelta(days=stay_from)).isoformat()
    last = (date.fromisoformat(out_date) + timedelta(days=stay_to)).isoformat()
    conn.execute(
        "DELETE FROM returns WHERE from_airport = ? AND out_date = ? AND dep_date >= ? AND dep_date <= ?",
        (from_airport, out_date, first, last),
    )
    for f in flights:
        conn.execute(
            """INSERT INTO returns (from_airport, out_date, to_airport, dep_date, dep_time, airline,
                                    flight_number, price_czk, source, fetched_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (from_airport, out_date, f["to_airport"], f["dep_date"], f.get("dep_time"), f.get("airline"),
             f.get("flight_number"), f["price_czk"], f["source"], searched_at),
        )
    # UPSERT: zapamatovat si, kdy jsme tenhle úsek hledali
    conn.execute(
        """INSERT INTO return_searches (from_airport, out_date, stay_from, stay_to, searched_at)
           VALUES (?, ?, ?, ?, ?)
           ON CONFLICT (from_airport, out_date, stay_from) DO UPDATE SET
               stay_to = excluded.stay_to, searched_at = excluded.searched_at""",
        (from_airport, out_date, stay_from, stay_to, searched_at),
    )
    conn.commit()


def last_return_search(conn, from_airport, out_date, stay_from):
    """Kdy jsme cestu zpět pro tenhle úsek naposledy hledali (text UTC), nebo None."""
    row = conn.execute(
        "SELECT searched_at FROM return_searches WHERE from_airport = ? AND out_date = ? AND stay_from = ?",
        (from_airport, out_date, stay_from),
    ).fetchone()
    return None if row is None else row["searched_at"]


def get_returns(conn, from_airport, out_date, stay_min, stay_max):
    """Lety zpět z from_airport pro let tam v den out_date, s pobytem stay_min–stay_max dní.
    Seřazené od nejlevnějšího."""
    first = (date.fromisoformat(out_date) + timedelta(days=stay_min)).isoformat()
    last = (date.fromisoformat(out_date) + timedelta(days=stay_max)).isoformat()
    return conn.execute(
        """SELECT * FROM returns WHERE from_airport = ? AND out_date = ? AND dep_date >= ? AND dep_date <= ?
           ORDER BY price_czk""",
        (from_airport, out_date, first, last),
    ).fetchall()


def cleanup_returns(conn, today):
    """Smaže lety zpět k letům tam, které už odletěly (nikdo je nekoupí, k ničemu nejsou)."""
    conn.execute("DELETE FROM returns WHERE out_date < ?", (today,))
    conn.execute("DELETE FROM return_searches WHERE out_date < ?", (today,))
    conn.commit()


def add_notice(conn, kind, period, text, created_at):
    """Přidá upozornění pro e-mail. Stejné (kind, period) se přidá jen jednou."""
    conn.execute(
        "INSERT OR IGNORE INTO notices (kind, period, text, created_at) VALUES (?, ?, ?, ?)",
        (kind, period, text, created_at),
    )
    conn.commit()


def save_climate(conn, airport, temps):
    """Uloží průměrné teploty destinace. temps = {měsíc: °C}."""
    for month, tmax in temps.items():
        conn.execute(
            """INSERT INTO climate (airport, month, tmax_c) VALUES (?, ?, ?)
               ON CONFLICT (airport, month) DO UPDATE SET tmax_c = excluded.tmax_c""",
            (airport, month, tmax),
        )
    conn.commit()


def get_temperature(conn, airport, dep_date):
    """Průměrná denní maximální teplota v destinaci v měsíci odletu ('2027-01-22' -> leden), nebo None."""
    month = int(dep_date[5:7])
    row = conn.execute("SELECT tmax_c FROM climate WHERE airport = ? AND month = ?",
                       (airport, month)).fetchone()
    if row is None:
        return None
    return row["tmax_c"]


def airports_with_climate(conn):
    """Množina destinací, které už teploty mají."""
    return {row[0] for row in conn.execute("SELECT DISTINCT airport FROM climate")}
