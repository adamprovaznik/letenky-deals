# 🗺️ PLAN – Letenky Deals

Plán stavby krok za krokem. Rozhodnutí z plánování 23. 11. 2026.
Postup: malé kroky, každý krok = funguje + commit do gitu. U každého kroku víš, co se naučíš.

---

## Rozhodnutí

### Co appka dělá
- Lovec dealů **kamkoliv**. Cíl ani datum nezadávám.
- Hlásí jen **velké slevy**, nejvíc last-minute, ale i dál dopředu, když je akce skvělá.
- Všechny ceny v **CZK**.

### Zdroje dat
| Zdroj | Letiště | Okno odletu | Jak často | Limit |
|---|---|---|---|---|
| **SerpApi – Google Flights Deals** (všechny aerolinky, Google rovnou dává obvyklou cenu + slevu) | PRG, BTS, KTW, VIE, WRO, BER | 0–7 dní, jednosměrky | 1× denně ráno | 6 letišť ≈ 180/měsíc |
| **SerpApi – zpáteční dealy** (Google vybere termín návratu) | jen PRG | – | 1× denně | ≈ 30/měsíc |
| **SerpApi – Calendar** (záloha na cestu zpět) | top deal bez zpáteční varianty | – | max 1× denně | ≈ 30/měsíc |
| **fast-flights** (neoficiální Google, zdarma) | cesty zpět | 1–14 dní po příletu | **každé 3 h**, jen u nových dealů | bez limitu, může se rozbít |
| **Ryanair** (`ryanair-py`, bez klíče) | všechna výše + MUC, BRQ, OSR, PED, NUE | 0–60 dní + cesty zpět | **každé 3 h: 8, 11, 14, 17, 20, 23, 2 h** | bez limitu (slušně, s pauzami) |
| **Wizz Air** (`Flywizz`, zdarma) | BTS, KTW, WRO, PRG… | cesty zpět (později i dealy) | **každé 3 h**, s Ryanairem | bez limitu, citlivý na rychlost |

**Rozpočet SerpApi:** 180 + 30 + 30 = **~240 / 250**. Počítadlo v DB, tvrdý stop na 245.

### Pravidla dealu
| Odlet | Upozornit od slevy |
|---|---|
| do 3 dnů | 50 %+ |
| do 7 dnů | 60 %+ |
| 8–60 dní | 70 %+ |
- **Ve všech pásmech navíc: limit podle vzdálenosti** – deal, když cena ≤ vzdálenost × **0,22 Kč/km** (rozhodnuto 24. 11.). Pevný limit 500 Kč by dal ~92 „dealů“ na běh (hlavně krátké lety). Vzdálenost z `ryanair-py` (OurAirports).
  - Dálkové lety (Asie apod.) řeší sleva od Googlu, ne limit. Kdyby přibyl dálkový zdroj bez slevy → limit po pásmech vzdálenosti.
- Sleva: u SerpApi proti `average_price` od Googlu. U Ryanairu proti obvyklé **last-minute** ceně trasy – jen pro odlet do 7 dní (viz Krok 4a). Pro 8–60 dní Ryanair obvyklou cenu neumí → jen limit za km.
- 🚨 Sleva 90 %+ = „extrémní“.
- Všechny prahy v `config.yaml`.

### Duplikáty
- **Mezi zdroji:** duplikát = stejné `odkud + kam + den odletu + aerolinka` **a cena je skoro stejná**.
  - „Skoro stejná“ = rozdíl je **max 5 % A zároveň max 200 Kč** (obojí v config.yaml: `price_tolerance_pct`, `price_tolerance_czk`).
  - Tolerance = `min(5 % z levnější ceny, 200 Kč)`. U levných letenek rozhodují procenta, u drahých částka.
  - V toleranci → 1 deal, nechá se **levnější** cena. Když jeden zdroj zná čas odletu, doplní se.
  - Mimo toleranci → **2 různé lety** (např. ranní a večerní let stejný den).
- Dva lety stejný den v jiný čas (oba se známým časem) = 2 různé lety.
- **Mezi běhy:** deal je v DB jen jednou → aktualizuje se `last_seen` a cena.
- E-mail o dealu **jen jednou**. Znovu jen když **zlevní**.
- Deal, který v dalším běhu chybí → na webu „už neplatí“.

### Řazení dealů
- **Výchozí řazení = skóre** (nahoře nejlepší). Skóre skládá:
  - sleva v % ⭐⭐⭐
  - ušetřené Kč (obvyklá − aktuální) ⭐⭐
  - blízkost odletu (čím dřív, tím víc) ⭐⭐
  - odletové letiště: k ceně se připočte cena cesty **z Prahy** ⭐⭐
  - přímý let ⭐
  - nový deal (objevil se dnes) ⭐
- Cena cesty na letiště (config.yaml, `transfer_cost_czk`, výchozí odhad): PRG 0, BRQ/PED ~300, ostatní (VIE, BTS, OSR, KTW, WRO, NUE, BER, MUC) ~500–800 Kč.
- Váhy skóre v config.yaml.
- **Na webu:** řazení kliknutím na sloupec (skóre, sleva %, cena, ušetřeno, datum odletu, **destinace**, **země**).
- Přepínač **„seskupit podle destinace“**: 1 řádek = 1 destinace s nejlepším dealem, rozbalením ostatní termíny / letiště.
- Filtry: odletové letiště, max cena, min sleva, jen přímé, jen do X dnů, země/destinace.

### Cesta zpět a délka pobytu
- Ke každému dealu se dohledají lety zpět z destinace na **kterékoliv z našich letišť**, s odletem **1–14 dní** po příletu.
- Pořadí zdrojů pro cestu zpět: **Ryanair → Wizz Air → fast-flights** (vše zdarma) → SerpApi Calendar jen pro top deal dne bez zpáteční varianty.
- Ke každému dealu se uloží **víc variant zpět** (různé dny, letiště, aerolinky); na webu rozbalitelné.
- 1 dotaz SerpApi = 1 trasa zpět (ceny na víc dní), proto jen záloha.
- Navíc „hotové zpáteční dealy“ z PRG (SerpApi bez `type=2`, 1 dotaz/den) jako samostatná sekce na webu.
- Uloží se nejlevnější zpáteční let pro každou délku pobytu (1, 2, … 14 dní).
- **Výchozí délka pobytu podle cenové kategorie letu tam** (config.yaml `stay_by_price`):
  | Cena letu tam | Výchozí pobyt |
  |---|---|
  | velmi levné, do 1 000 Kč | 1–3 dny |
  | střední, 1 000–3 000 Kč | 5–8 dní (kolem týdne) |
  | dražší, nad 3 000 Kč | 7–14 dní |
- Na webu **posuvník „délka pobytu“**: když ho nastavíš, přebije výchozí kategorie (pro všechny dealy). Tlačítko „podle ceny“ vrátí výchozí chování.
- U každého dealu se ukáže nejlevnější návrat v příslušném rozmezí:
  `PRG → Málaga 28. 11. · 690 Kč | zpět 2. 12. do BRQ · 540 Kč | 4 dny | celkem ~1 530 Kč (vč. cesty z/na letiště)`
- Filtr a řazení i podle **celkové ceny** (tam + zpět + cesta na letiště).
- Když nic nenajde žádný zdroj → jen odkaz do Google Flights („zpět: ověř v odkazu“).
- Časy odletu/příletu ukazovat, kde je známe (Ryanair); u Google dealů jen datum + odkaz.

### 🔥 Hity (nejlepší kombinace tam + zpět)
- Samostatná sekce **nahoře na webu** a **na začátku e-mailu**.
- Hit = konkrétní výlet **tam + zpět s přesnými daty**, kde:
  - délka pobytu sedí do kategorie podle ceny (viz tabulka výše), a
  - **celková cena** (tam + zpět + cesta na letiště) je **výrazně pod obvyklou** cenou výletu do té destinace na podobný počet dní (výchozí **−70 %+**, config `hit_min_discount`).
- Obvyklá cena výletu = **primárně naše historie** (medián celkových cen kombinací do destinace, podobná délka ±1 den). Google `average_price` jen jako záložní/doplňkový údaj. Test 23. 11.: všech 30 Google zpátečních dealů z PRG mělo podle Googlu −50 %+ (23× −60 %+) → Googlu nevěřit naslepo.
- Ukázka: `🔥 Málaga · 28. 11.–1. 12. (3 dny) · celkem 1 230 Kč · obvykle ~4 100 Kč · −70 %`
- **Max 10 hitů** (config `max_hits`), řazeno podle slevy a ušetřených Kč.
- Po 2–3 týdnech sběru dat zkontrolovat počty a doladit `hit_min_discount`.
- Na začátku (než je historie) jen z Google zpátečních dealů a z absolutních limitů.

### Vzdálenost destinace
- Délka letu z Googlu (`flight_duration`) + vzdálenost v km ze souřadnic letišť (OurAirports, public domain).
- Na webu řazení/seskupení podle vzdálenosti (blízko ↔ daleko) a podle ceny destinace (levné ↔ drahé).

### Další funkce (schváleno 23. 11.)
- **⭐ Oblíbené destinace** (config `favorites`): u nich nižší hranice slevy (o 15 procentních bodů), na webu i v e-mailu označené ⭐.
- **🚨 Extrémní slevy 90 %+**: zvýraznit nahoře, v e-mailu jako první („kup rychle, může to být chybová cena“).
- **🗓️ Víkendové výlety**: filtr na webu. Odlet čt/pá/so, návrat ne/po (víkend ± 1 den). Počítat i české státní svátky (prodloužené víkendy).
- **📈 Grafy**: vývoj ceny trasy v čase (z `price_history`) u každého dealu na webu.
- **SerpApi došel limit** → poslat 1 e-mail („SerpApi vyčerpáno, jedu jen na zdarma zdrojích do <datum obnovy>“). **Zbytek appky běží dál** bez SerpApi (Ryanair, Wizz, fast-flights, web, e-maily). Každý zdroj izolovaný: pád jednoho nesmí shodit ostatní.

### Kde to běží (vše zdarma)
- **GitHub Actions**: spouští skripty podle rozvrhu **4× denně** (8:17 full = SerpApi + Ryanair + e-mail; 12:17, 16:17, 20:17 free = jen Ryanair, e-mail jen při 🚨). Změněno 15. 12. z 7× na 4× (pravidlo CLAUDE.md „3–4× denně“, šetří Ryanair i minuty).
  - ⚠️ Cron v GitHubu je v **UTC** → Praha v zimě UTC+1, v létě UTC+2. Převést (nebo hlídat čas ve skriptu).
  - ⚠️ Minuty: 2 000 min/měsíc **pro celý účet** (všechna soukromá repa dohromady). Veřejná repa = zdarma bez limitu. Odhad: 4 běhy × ~4–6 min × 30 ≈ 500–700 min → vejde se i do soukromého repa. Při veřejném repu bez limitu.
  - Mezi dotazy na aerolinky pauzy 1–3 s, ať nás nezablokují.
- **Databáze**: SQLite soubor v repozitáři (Action ho po běhu commitne).
- **Web**: Streamlit Community Cloud, napojený na GitHub repo. Tabulka dealů, filtry, **odkazy na konkrétní letenky**.
- **E-mail**: Gmail s „heslem aplikace“, **1 souhrn denně ráno**.
- Tajné klíče (SerpApi, Gmail) v **GitHub Secrets** / lokálně v `.env`.

```
GitHub Actions ──► SerpApi (1×/den) + Ryanair/Wizz/fast-flights (každé 3 h, 8–2 h)
       │
       ├─► SQLite (data/deals.db v repu)
       ├─► e-mail se souhrnem (1×/den)
       ▼
Streamlit web ──► čte DB ──► tabulka dealů + odkazy
```

### Odkazy na letenky (povinné u KAŽDÉHO dealu)
- Ryanair / Wizz: odkaz **přímo na rezervaci** na webu aerolinky (předvyplněné odkud, kam, datum).
- SerpApi / fast-flights: `flight_link` → Google Flights na ten let a datum → odtud proklik ke koupi.
- Hit (tam + zpět): **2 odkazy** (tam a zpět zvlášť, jsou to 2 samostatné letenky) + odkaz na Google Flights se zpáteční kombinací.
- Když zdroj odkaz nevrátí → **záložní odkaz** poskládaný do Google Flights (odkud, kam, datum). Deal bez odkazu se nesmí zobrazit.
- Na webu i v e-mailu: „cena ověřena <čas>“ – cena se může mezi tím změnit.

---

## Kroky

Každý krok: Claude Code v **plan mode** → schválit → kód → spustit → pochopit → `git commit`.

### Krok 0 – Příprava ✅ / ⏳
- [x] Rešerše zdrojů (ZDROJE-DAT.md)
- [x] Test Ryanair (funguje, CZK)
- [x] Test SerpApi (funguje, 30 dealů / dotaz, `type=2` + okno dat)
- [x] `git init` + první commit
- 🎓 Naučíš se: virtuální prostředí, `.env`, git základy

### Krok 1 – Konfigurace a datový model
- `config.yaml` (letiště, okna, prahy), `src/models.py` (třída `Deal`)
- ✔ Hotovo když: skript načte config a vypíše ho
- 🎓 YAML, dataclasses, struktura projektu

### Krok 2 – Zdroje dat jako moduly
- `src/sources/serpapi_deals.py`, `src/sources/ryanair.py` → obě vrací seznam `Deal`
- Hlídání limitu SerpApi přes Account API (`this_month_usage`, do limitu se nepočítá); stop při 245/měsíc (`hard_stop` v config.yaml). Při vyčerpání se SerpApi přeskočí, ostatní zdroje jedou dál.
- ✔ Hotovo když: `python -m src.fetch` vypíše dealy z obou zdrojů ve stejném formátu
- 🎓 moduly, společné rozhraní, práce s API, ošetření chyb

### Krok 3 – Databáze
- `src/db.py`: SQLite tabulky `deals`, `price_history`, `runs` (rozhodnuto 24. 11.)
  - `deals`: 1 řádek = 1 let, aktuální cena, `first_seen` / `last_seen`
  - `price_history`: záznam **při změně ceny + 1× denně** i beze změny (ať medián váží každý den stejně). Nikdy nemazat.
  - `runs`: každý běh zdroje (čas, počet, ok). Slouží pro „už neplatí“ (deal neviděl poslední úspěšný běh) a později zdraví zdrojů. Nahrazuje `serpapi_usage` (limit SerpApi se bere z Account API).
  - Odkaz Ryanairu se **neukládá** (poskládá se z trasy + data), ukládá se jen odkaz Googlu → menší DB.
- Ukládání s **deduplikací** (viz pravidla výše) v Pythonu (tolerance ceny se nedá vyjádřit přes SQL UNIQUE/UPSERT)
- `fetch.py` po běhu vypíše velikost DB (MB, počet letů a cen)
- ⚠️ Růst DB: odhad ~50–70 MB/rok. Pro SQLite OK. **Rozhodnout v kroku 7** podle reálných čísel, jak DB držet mimo git (cache/artifact/online DB, nebo commit 1×/den). Záloha: shrnout historii starší 90 dní do měsíčních souhrnů trasy – jen se souhlasem Adama (porušuje „nikdy nemazat“).
- ✔ Hotovo když: 2× po sobě spuštěný fetch neudělá duplikáty
- 🎓 SQL, primární/unikátní klíče, UPSERT (využiješ z VŠE databází)

### Krok 4a – Detekce dealů (cesta tam)
- `src/deals.py` (`python -m src.deals`, jen čte DB): pásma, prahy, limit za km, skóre (viz Řazení dealů), jen platné lety (`runs`)
- **Obvyklá cena** (rozhodnuto 24. 11.):
  - tabulka `route_daily`: 1 řádek = trasa × den (medián 8+ dní, medián last-minute 0–7 dní, min, max, počet) – UPSERT po každém běhu
  - obvyklá cena = **medián denních last-minute mediánů** za 60 dní, min. 5 dní dat
  - jen pro odlet do 7 dní: pro 8–60 dní Ryanair vrací 1 dotazem jen nejlevnější let za celé období → medián by byl moc nízký
- **Historie**: 7 dní po odletu se detail letu shrne do `deals` (první/min/max cena, kolik dní předem byl nejlevnější, počet změn) a smaže → `price_history` přestane růst
- Testy s vymyšlenými daty (`pytest`)
- ✔ Hotovo když: testy procházejí a skript vypíše jen „opravdové“ dealy
- 🎓 logika, statistika (medián), UPSERT, migrace DB, testování

### Krok 4b – Cesta zpět a 🔥 hity ✅ (udělal Claude v chatu, 8. 12.)
- `src/returns.py` (`python -m src.returns`; `--hits` = jen výpis bez internetu)
- Cesta zpět **jen z Ryanairu** (zdarma): u nejlepších 30 dealů, 3 úseky pobytu (1–3, 4–7, 8–14 dní) = 3 dotazy na destinaci a den; stejná destinace a den se hledá jednou; znovu nejdřív po 20 h
  - 1 dotaz vrátí nejlevnější let do každého našeho letiště v úseku → víc variant (různá letiště)
  - tabulky `returns`, `return_searches`; po odletu tam se smažou
- Výlet = tam + nejlevnější zpět v délce pobytu podle ceny (`stay_by_price`) + cesta na/z letiště
- 🔥 Hit = celkem −70 %+ proti „2 × obvyklá cena tam + 2 × cesta na letiště“ (hrubý odhad – obvyklou cenu cesty zpět zatím neznáme); bez obvyklé ceny hit, když letenky tam + zpět ≤ 2 × limit za km
- Odkazy: tam, zpět (Ryanair), a zpáteční Google Flights, když se vrací na stejné letiště
- ⏳ Ještě ne: Wizz Air a fast-flights pro cestu zpět (nejde otestovat z Claude prostředí – blokované) → Později
- 🎓 práce s API, testy s falešným API (FakeRyanair), řazení podle více klíčů

### Doplňky ✅ (Claude v chatu, 8. 12.)
- ⭐ Oblíbené destinace: `favorites` v config.yaml nebo `FAVORITES=AGP,LIS` v .env / Secrets (repo může být veřejné); práh slevy −15 bodů (`deals.favorite_discount_bonus`), platí i pro 🔥 hity
- 🗓️ Víkendové výlety: `src/czech_calendar.py` – české svátky (vč. Velikonoc) a `is_weekend_trip` (max 1 pracovní den mezi odletem a návratem, aspoň 1 volný den, max 5 nocí); výlet má příznak `weekend`
- 🚨 Extrémní slevy 90 %+ už byly z kroku 4a

### Krok 5 – Web (Streamlit) lokálně ✅ (Claude v chatu, 8. 12.)
- `app.py` (`streamlit run app.py`) – jen UI; data skládá `src/web_data.py` (testovatelné bez prohlížeče)
- Záložky: 🔥 Hity (karty s tlačítky Koupit tam / zpět / Google) · ✈️ Dealy (tabulka) · 📈 Graf ceny (let + trasa po dnech) · ℹ️ Stav (běhy zdrojů, velikost DB)
- Filtry: odkud, země, max cena, min sleva, odlet za X dní, jen přímé, jen ⭐, jen 🗓️ víkendy; délka pobytu „podle ceny“ / vlastní posuvník; ⌛ i neplatné
- Řazení: skóre, sleva, cena ↑↓, celkem tam+zpět, ušetřeno, odlet, vzdálenost ↑↓, destinace, země (+ klik na záhlaví)
- Seskupení podle destinace (rozbalovací řádky), 🚨 upozornění na slevy 90 %+, „cena ověřena“ v pražském čase
- Online: když `data/deals.db` chybí, stáhne DB z `DB_URL` (Secrets) – viz krok 7/8
- Testy: `tests/test_web_data.py`, `tests/test_app.py` (Streamlit AppTest)
- ✔ Hotovo když: `streamlit run app.py` ukáže dealy z DB
- 🎓 Streamlit, pandas, UI

### Krok 6 – E-mail ✅ (Claude v chatu, 8. 12.)
- `src/notify.py` (`python -m src.notify`, `--dry-run` = jen náhled do `data/email_preview.html`)
- Gmail přes SMTP SSL, `.env`/Secrets: `GMAIL_USER`, `GMAIL_APP_PASSWORD` (heslo aplikace), `EMAIL_TO`
- Obsah: ⚠️ upozornění → 🔥 hity → 🚨 extrémní → nové dealy (max 30), u každého odkazy Koupit tam/zpět
- Každá položka jen 1× (`alerts_sent`), znovu jen když zlevní; bez novinek e-mail neodejde
- SerpApi vyčerpáno → `notices` (1× za měsíc) → přijde v nejbližším e-mailu, zbytek appky jede dál
- Zbývá Adam: vytvořit heslo aplikace v Google účtu (vyžaduje dvoufázové ověření) a otestovat `python -m src.notify`

### Krok 7 – GitHub + automatizace ✅ kód / ⏳ nasazení dělá Adam (návod: NASAZENI.md)
- `.github/workflows/fetch.yml`: 8:17 Praha = full (SerpApi + Ryanair + cesta zpět + e-mail); 12:17, 16:17, 20:17 = free (Ryanair + cesta zpět, e-mail jen s novými 🚨 dealy). Cron je v UTC → v létě o hodinu později. Ruční spuštění tlačítkem.
- Úpravy 15. 12. (Claude Code): 7 → 4 běhy denně; minuta :17 místo :00 (v celou hodinu GitHub běhy zpožďuje); fetch instaluje jen `requirements-fetch.txt` (bez streamlit/pandas); **pojistka**: když nejde stáhnout větev `data` (výpadek), běh skončí chybou místo přepsání dat prázdnou DB; upozornění e-mailem, když zdroj 3 běhy po sobě nic nestáhne (`<zdroj>_down` v `notices`).
- Kontrola 15. 12. (Claude Code), opraveno:
  - cesta zpět jen z destinací, kam létá Ryanair (deal ze SerpApi do Asie by jinak po 3 chybách zastavil hledání pro všechny);
  - kroky workflow mají časové limity (knihovna Ryanairu nemá timeout spojení → zamrznutí by zablokovalo uložení DB);
  - přerušený běh Ryanairu (3 chyby) se nepočítá jako úspěšný → lety z nezpracovaných letišť nevypadají jako neplatné;
  - cena neviděná od předevčírka = neplatná (staré dealy SerpApi při vyčerpaném limitu);
  - upozornění, když DB přeroste 50 MB (GitHub bere max 100 MB);
  - krok „Udržet rozvrh zapnutý“ (GitHub jinak vypne rozvrh po 60 dnech bez aktivity);
  - ověřeno simulací 7 dní celé appky (falešný Ryanair) + web nad simulovanou DB + nanečisto kroky načtení/uložení DB.
- **Databáze ve větvi `data`** (rozhodnuto 8. 12.): 1 soubor `deals.db`, 1 commit, přepisuje se `--force` → historie repa neroste. Běhy se nikdy nepřekrývají (`concurrency`).
- `.github/workflows/tests.yml`: testy při každém pushi
- Zkontrolováno nástrojem actionlint (bez chyb). Naostro nespuštěno (z Claude prostředí nejde).
- Minuty: Ryanair (11 letišť × 9 dotazů s pauzou) + cesta zpět ≈ 4–8 min/běh × 4 běhy × 30 ≈ 500–1 000 min/měsíc → vejde se i do 2 000 min soukromého repa. Veřejné repo je bez limitu a je potřeba pro web přes `raw.githubusercontent.com`.
- Ověřit, jestli Ryanair funguje z GitHub serverů (jinak Ryanair z notebooku)
- ✔ Hotovo když: Action sama proběhne a ve větvi `data` je `deals.db`
- 🎓 GitHub Actions, cron, CI, Secrets

### Krok 8 – Web online ⏳ (dělá Adam, návod: NASAZENI.md)
- Streamlit Community Cloud → repo → `app.py`; v Secrets `DB_URL = "https://raw.githubusercontent.com/<uživatel>/<repo>/data/deals.db"` (funguje u veřejného repa)
- ✔ Hotovo když: web běží na veřejné adrese a ukazuje čerstvá data
- 🎓 deployment

### Později
- Odhad ceny se zavazadlem, štítek ⚠️ u nepraktických časů (brzy ráno / pozdě v noci)
- Export do kalendáře (.ics) – nepovinné
- Wizz Air i pro hledání dealů, ladění prahů podle reálných dat, charterová místa (Exim/Fischer, Čedok)
- Cesta zpět i z Wizz Air a fast-flights (zatím jen Ryanair – Claude v chatu nemohl otestovat, servery blokované)
- Obvyklá cena cesty zpět (zatím se u hitů předpokládá stejná jako tam)
- SerpApi „hotové zpáteční dealy“ z PRG a SerpApi Calendar jako záloha cesty zpět (zatím neudělané)
- **Ryanair cenový kalendář 1× denně** (1 dotaz = ceny na měsíc pro 1 trasu, ~390 dotazů/den) → obvyklá cena i pro odlety 8–60 dní. `ryanair-py` to neumí, endpoint ověřit lokálně. Ukládat do `route_daily.median_czk`.
- Ochrana obvyklé ceny proti dlouhé akci na celé trase (nepočítat ceny označené jako deal) – až podle dat
