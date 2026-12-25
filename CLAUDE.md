# Poznámky pro Clauda (implementace)

Technické instrukce pro vývoj. Popis projektu je v README.md, rešerše zdrojů v ZDROJE-DAT.md.

## ⚠️ Aktuální rozhodnutí jsou v PLAN.md
PLAN.md má přednost před starším textem níže (zdroje, letiště, hosting, deduplikace, e-mail místo Telegramu). Při rozporu platí PLAN.md.

## 🗂️ Aktuální struktura a příkazy (15. 12. 2026)
| Soubor | Co dělá | Spuštění |
|---|---|---|
| `src/fetch.py` | stáhne dealy (SerpApi, Ryanair) → DB | `python -m src.fetch [ryanair\|serpapi]` |
| `src/deals.py` | detekce dealů, obvyklá cena, skóre, ⭐ oblíbené | `python -m src.deals` |
| `src/returns.py` | cesta zpět (Ryanair) + 🔥 hity | `python -m src.returns [--hits]` |
| `src/climate.py` | průměrné teploty destinací po měsících (Open-Meteo, 1× na destinaci) → filtr 🌡️ | `python -m src.climate` |
| `src/plan_run.py` | režim automatického běhu: full (1× denně) / free / skip (Ryanair < 5 h) | `python -m src.plan_run` |
| `src/places.py` | kontinent (ze souboru letišť) a typ místa (ruční seznam: moře, jezero, hory, poušť, město) | – |
| `src/notify.py` | denní e-mail (Gmail): nahoře 🏆 top 6 (i opakovaně, aspoň 1 🏖️ horko 24 °C+), pak nové ve 4 skupinách podle teploty (24+ / 18–23 / 10–17 / ≤9 °C), 1 deal na destinaci, destinace znovu po 7 dnech / −10 % | `python -m src.notify [--dry-run] [--only-extreme]` |
| `src/web_data.py` + `app.py` | web (Streamlit) | `streamlit run app.py` |
| `src/czech_calendar.py` | svátky, víkendové výlety | – |
| `src/db.py` | SQLite: deals, price_history, runs, route_daily, returns, return_searches, alerts_sent, notices, climate | – |
| `.github/workflows/` | fetch.yml (start každé 2 h, režim rozhodne plan_run, DB ve větvi `data`), tests.yml | GitHub Actions |
| `requirements-fetch.txt` | knihovny jen pro stahování (Actions); `requirements.txt` = vše (testy, web) | – |
- Testy: `python -m pytest -q` (bez internetu). Nasazení: NASAZENI.md. Sekce „Rozsah verze 1“ a „Struktura projektu (návrh)“ níže jsou starší návrh – platí PLAN.md a tahle tabulka.

## 🔒 Repo může být veřejné – pravidla (povinné)
- Žádné klíče, hesla, tokeny ani osobní údaje (e-mail příjemce, jména) v kódu, configu ani v commitech. Vše přes `.env` lokálně a **GitHub Secrets** v Actions.
- `config.yaml` jen neosobní nastavení. Osobní věci (e-mail, případně oblíbené destinace) přes Secrets/env proměnné.
- Před zveřejněním repa zkontrolovat celou git historii na uniklé klíče (např. `git log -p | grep -i key`). Při úniku klíč rotovat.
- Nikdy necommitovat `.env`, `serpapi_*.json` s klíčem v URL (odpovědi SerpApi obsahují `search_metadata` – zkontrolovat, že tam klíč není; jinak tyto soubory do .gitignore).

## Cíl produktu (důležité)
- NE vyhledávač destinací. Uživatel nezadává cíl ani datum.
- Appka sama projíždí odlety z vybraných letišť **kamkoliv** a hlásí jen dealy s **obrovskou slevou** a brzkým odletem.
- Raději méně alertů, ale opravdu dobrých.

## Kontext
- Adam: Python ok, základní HTML/CSS, VŠE (databáze, datová analytika). Vysvětlovat česky, stručně v bodech, po krocích.
- Vývoj na Windows (`C:\Hry\FUN\letenky-deals`), později možná WSL. Má i MacBook.
- ⚠️ Z Claude prostředí (cloud i device VM) vrací `services-api.ryanair.com` a `be.wizzair.com` 403 od proxy (blokovaný host). Skripty proti aerolinkám spouští Adam lokálně (venv), ne Claude. Claude píše kód + testy s mock daty.

## Rozsah verze 1
- **Hlavní zdroj: SerpApi Google Flights Deals API** (oficiální API, klíč, free 250 hledání/měsíc).
- Záložní / doplňkové: Ryanair (`ryanair-py`), Wizz Air (`Flywizz`).
- **Všechny ceny v CZK** (`currency=CZK` u všech zdrojů). Žádné převody měn.
- Nic placeného.
- Okno: odlety dnes+0 až dnes+60 (nastavitelné). Pásma:
  - **last-minute** ≤ 3 dny → alert od slevy 50 %+
  - **brzy** ≤ 7 dní → alert od 60 %+
  - **později** 8–60 dní → alert jen u extrémních akcí (70 %+ nebo pod absolutní limit 500 Kč)
  - prahy v `config.yaml` per pásmo
- Jen jednosměrné lety (zpáteční až později).
- Výstup: Telegram zpráva + CSV/SQLite.

## Letiště (IATA)
- ČR: PRG, BRQ, OSR, PED (KLV jen chartery → zatím ne)
- AT/SK: VIE, BTS
- PL: KTW, WRO
- DE: BER, NUE, MUC (DRS, LEJ bez Ryanairu v 2026)
- Konfigurovatelné v `config.yaml`, ne natvrdo v kódu.

## Struktura projektu (návrh)
```
letenky-deals/
  config.yaml          # letiště, okno dní, prahy dealů, telegram
  src/
    sources/
      base.py          # interface: fetch(origin, date_from, date_to) -> list[Fare]
      ryanair.py
      wizzair.py
    models.py          # dataclass Fare
    db.py              # SQLite (sqlite3, bez ORM)
    baseline.py        # výpočet obvyklé ceny
    deals.py           # detekce dealů
    notify.py          # Telegram
    run.py             # jeden běh: fetch -> uložit -> deals -> notify
  app.py               # Streamlit (verze 2)
  tests/               # pytest, mock odpovědi, žádné živé dotazy
  data/fares.db        # .gitignore
```

## Datový model
`Fare`: source, airline, origin, destination, dep_datetime (lokální čas + tz), price_czk (int), avg_price_czk (z Google Deals, může chybět), discount_pct (z Google Deals, může chybět), fetched_at (UTC), booking_url, flight_number (pokud je).

SQLite tabulka `fares`:
- všechny sloupce výše
- index na (origin, destination, dep_date), (fetched_at)
- Historii nemazat bez shrnutí. Platí (24. 11. 2026): detail ceny letu (`price_history`) se 7 dní po odletu shrne do `deals` a smaže; souhrny tras (`route_daily`) se nemažou nikdy. Viz PLAN.md Krok 4a.

Tabulka `alerts_sent` (origin, destination, dep_datetime, price) → neposílat stejný deal dvakrát.

## Detekce dealu
⚠️ Aktuální pravidla (obvyklá cena z `route_daily`, limit 0,22 Kč/km) jsou v PLAN.md – text níže je starší návrh.
- `baseline` trasy = medián cen (origin, destination) z posledních 30–60 dní, všechny odlety. Min. 10 záznamů, jinak baseline neznámá.
- Deal když platí aspoň jedno:
  - `price_czk <= baseline * (1 - discount_threshold)` (default 0,5 = sleva 50 %+)
  - `price_czk <= absolute_max_czk` (default 600 Kč)
- A zároveň `days_to_departure <= max_days` (default 60); práh slevy podle pásma (viz Rozsah). Skóre: čím blíž odlet, tím vyšší bonus.
- Skóre pro řazení: sleva v % + bonus za ≤ 3 dny.
- Když baseline chybí (nová trasa) → jen absolutní limit.
- Měna: vše rovnou v CZK z API (`currency=CZK`). Když by zdroj CZK neuměl → záznam zahodit a zalogovat, nepřevádět.
- U SerpApi Deals: když přijde `discount_percentage` / `average_price` od Googlu, použít je jako první signál; vlastní baseline jako kontrola.

## Zdroje – jak volat
### SerpApi Google Flights Deals (hlavní)
- `GET https://serpapi.com/search` s `engine=google_flights_deals`, `api_key` z `.env`.
- `departure_id=PRG,VIE,BTS,...` (víc letišť čárkou v JEDNOM dotazu), `type=2` (jednosměrně), `outbound_date=<dnes>,<dnes+60>` (okno; případně 2 dotazy: dnes..+7 a +8..+60, ať last-minute nezapadne), `currency=CZK`, `gl=cz`, `hl=cs`, volitelně `max_price`.
- Vrací per deal: `price`, `average_price`, `discount_percentage` (ne vždy), `departure_airport_code`, `arrival_airport_code`, `airline`, `stops`, `flight_link`.
- Cache SerpApi 1 h (zdarma) → nevolat častěji než 1×/h.
- Rozpočet: free 250/měsíc → max ~8 dotazů/den. Plán: 2–3 běhy denně × 1–3 dotazy (skupiny letišť). Počítadlo dotazů v DB, při 230/měsíc stop.
- ✅ OTESTOVÁNO 23. 11. 2026 (PRG): `type=2` + `outbound_date=<od>,<do>` vrací 30 jednosměrných dealů s `outbound_date`, `price`, `average_price`, `discount_percentage`, `airline`, `stops`, `flight_link`. Bez `outbound_date` se `type=2` ignoruje a vrací zpáteční (`outbound_date` + `return_date`).
- Pole data je `outbound_date` (ne `start_date`). Bez `gl`/`hl` default `us`/`en`, ceny přesto v CZK.
- Max 30 dealů na dotaz → víc letišť/pásem = víc dotazů. Ověřit ještě `departure_id` s víc letišti čárkou.

### Ryanair (`ryanair-py`, v3)
- `Ryanair(currency="EUR")`
- `get_cheapest_flights(origin, date_from, date_to, destination_airport=None, max_price=None)` → nejlevnější let do každé destinace (max 1 na destinaci).
- `get_all_flights(origin, date, destination)` → všechny lety na trase v den.
- Pro last-minute: pro každé letiště zavolat `get_cheapest_flights` po jednotlivých dnech (dnes..dnes+7 po dnech; dál dopředu stačí cenový kalendář po měsících), ať máme cenu na den, ne jen minimum za celé okno.
- Ověřit signatury v aktuální verzi (API knihovny se mezi verzemi měnilo).

### Wizz Air (`Flywizz`)
- `WizzAir()` + `TimetableSearch(origin, destination, date_from, date_to)` → `get_timetable` = nejlevnější cena na den + všechny odlety.
- Potřebuje znát trasy: stáhnout `asset/map` (velký JSON ~650 kB) → cache na 1 den (`CachingTransport`).
- Wizz je citlivý na rychlost → max ~1 dotaz / 2–3 s, exponenciální backoff, při 429 přeskočit běh.

### Obecně pro všechny zdroje
- `requests`/`httpx` s timeoutem 15 s, retry max 2× s backoffem.
- Jitter mezi dotazy (1–3 s). Celý běh klidně pár minut, to nevadí.
- Běh 3–4× denně (Windows Task Scheduler / cron ve WSL), ne častěji.
- Každý zdroj izolovaně: když jeden spadne, ostatní běží dál, chyba do logu.
- User-Agent běžného prohlížeče, žádné obcházení captchy ani blokací. Když nás zablokují → přestat, ne obcházet.

## Telegram
- Bot přes BotFather, token + chat_id v `.env` (python-dotenv). `.env` do `.gitignore`.
- Zpráva: `PRG → BCN · zítra 6:15 · 590 Kč (obvykle 1 900 Kč, −69 %) · Ryanair · <odkaz>`
- Max 10 dealů na zprávu, seřazené podle skóre.

## Pravidla (povinné)
- Jen osobní použití, nízký počet dotazů.
- Žádný přeprodej, žádné rezervace přes API aerolinek, jen odkaz na jejich web.
- Žádné obcházení blokací, captch, rate limitů.
- Tokeny a klíče nikdy v kódu ani v gitu.
- Testy nesmí volat živá API (mock JSON fixtures v `tests/fixtures/`).

## Verze 2 (až po verzi 1)
- Streamlit: tabulka dealů, filtry (letiště, max cena, dny do odletu), graf ceny trasy (Altair/Plotly).
- Travelpayouts Data API (token z registrace): `/v1/prices/cheap`, `/v2/prices/latest`, GraphQL. Data jsou cache 2–7 dní → používat na baseline a affiliate odkazy, NE na last-minute alerty.
- fast-flights (Google Flights) na ověření ceny dealu před odesláním (EU cookies consent!).

## Pořadí práce
1. Projekt + venv + `requirements.txt` + `config.yaml`.
2. `models.py` + `db.py` + testy.
3. `sources/ryanair.py` → Adam ručně otestuje 1 letiště lokálně.
4. `sources/wizzair.py`.
5. `baseline.py` + `deals.py` + testy s fixtures.
6. SerpApi Deals klient (`sources/google_deals.py`) + počítadlo kvóty.
7. `notify.py` (Telegram).
8. `run.py` + naplánované spouštění.
9. Pár dní sbírat data (baseline potřebuje historii) → pak ladit prahy.
10. Verze 2.
