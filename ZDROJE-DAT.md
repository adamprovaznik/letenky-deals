# 📚 Zdroje dat o cenách letenek (rešerše, listopad 2026)

Přehled všech cest, jak získat ceny letenek. Zaměření: **last-minute dealy** z/do ČR, Vídně, Bratislavy, Polska a Německa.

Legenda:
- ✅ dostupné hned a zdarma / levně
- ⚠️ dostupné, ale s háčkem
- ❌ pro jednotlivce nedostupné

---

## 1. Rychlé shrnutí

| Zdroj | Přístup | Cena | Data | Low-costy (Ryanair, Wizz) | Na last-minute |
|---|---|---|---|---|---|
| Ryanair (neoficiální API) | ✅ bez klíče | 0 | živé | ✅ Ryanair | ⭐⭐⭐ |
| Wizz Air (neoficiální API) | ✅ bez klíče | 0 | živé | ✅ Wizz | ⭐⭐⭐ |
| Travelpayouts Data API | ✅ registrace | 0 (affiliate) | cache 2–7 dní | částečně | ⭐ |
| Google Flights Deals (SerpApi) | ✅ klíč | 250/měsíc zdarma | živé + obvyklá cena + sleva | ✅ | ⭐⭐⭐ |
| Google Flights (fast-flights) | ✅ | 0 | živé | ✅ | ⭐⭐ |
| Ignav | ✅ | 1 000 dotazů zdarma | „živé“ | neznámé | ⭐⭐ |
| Duffel | ✅ | platí se za hledání bez prodeje | živé | easyJet, Transavia… | ⭐⭐ |
| Apify scrapery | ✅ | 0,35–9 USD / 1 000 výsledků | živé | ✅ | ⭐⭐ |
| Lufthansa Open API | ⚠️ partner plán | 0 | živé | Eurowings | ⭐ |
| KAYAK Price Insights | ⚠️ affiliate, na dotaz | ? | cache + predikce | ✅ | ⭐ |
| Skyscanner | ❌ partner (~100k MAU) | dohodou | živé | ✅ | – |
| Kiwi Tequila | ❌ jen na pozvání | – | – | – | – |
| Amadeus | ❌ jen Enterprise | dohodou | – | – | – |

👉 **Pro start (přes API):** SerpApi Google Flights Deals (Google sám počítá slevu proti obvyklé ceně), doplněk Ryanair + Wizz napřímo. Travelpayouts pro affiliate odkazy. Vše v CZK.

---

## 2. Oficiální API a affiliate programy

### ❌ Amadeus
- Self-Service portál zrušen **17. 7. 2026**. Klíče přestaly fungovat, zůstal jen Enterprise přes obchodní smlouvu. ([zdroj](https://ignav.com/docs/amadeus-self-service-shutdown))
- GitHub knihovny (amadeus-python atd.) jsou archivované. ([zdroj](https://github.com/amadeus4dev))
- Pro nás nepoužitelné.

### ❌ Skyscanner
- Jen pro partnery. Minimum cca **100 000 MAU**, schvalování případ od případu. ([zdroj](https://ignav.com/docs/comparisons))
- Živé ceny musí spustit uživatel. Na automatické hlídání cen na pozadí to podle dokumentace není. ([zdroj](https://ignav.com/docs/comparisons))
- Neoficiální „Skyscanner“ API na RapidAPI (např. Sky Scrapper) mají cca 100 dotazů/měsíc zdarma, ale nejsou oficiální. ([zdroj](https://thunderbit.com/cs/blog/best-flight-api-with-free-tiers))

### ❌ Kiwi.com Tequila
- API jen na pozvání pro vybrané partnery. ([zdroj](https://ignav.com/docs/comparisons))
- Přes Travelpayouts jen pro projekty s 50 000+ MAU. ([zdroj](https://thunderbit.com/cs/blog/best-flight-api-with-free-tiers))

### ✅ Travelpayouts (Aviasales) Data API
- Zdarma po registraci a připojení k programu Aviasales. ([zdroj](https://support.travelpayouts.com/hc/en-us/articles/204529267))
- **Data jsou z cache** podle toho, co hledali uživatelé Aviasales. Drží se 2–7 dní. ([zdroj](https://support.travelpayouts.com/hc/en-us/articles/203956083-Requirements-for-Aviasales-data-API-access))
- Trh se určuje podle místa odletu. Když na daném trhu nikdo nehledal, data chybí. ([zdroj](https://support.travelpayouts.com/hc/en-us/articles/203956163))
- Limity: `/v1/prices/cheap` a `/v2/prices/latest` 300/min, `/v1/prices/monthly` 60/min. ([zdroj](https://support.travelpayouts.com/hc/en-us/articles/4402565416594))
- Je tu i GraphQL (`/graphql/v1/query`). ([zdroj](https://support.travelpayouts.com/hc/en-us/articles/4417975783314))
- Výdělek: provize cca 1,1–1,5 % z ceny letenky. ([zdroj](https://thunderbit.com/cs/blog/best-flight-api-with-free-tiers))
- Živé Search API jen od 50 000 MAU. ([zdroj](https://support.travelpayouts.com/hc/en-us/articles/30565016140434))
- ⚠️ Pro last-minute slabé: cena může být několik dní stará. Dobré na „typickou cenu trasy“ a na affiliate odkazy.

### ⚠️ Duffel
- Okamžitá registrace, REST API, knihovna pro Python. ([zdroj](https://geekflare.com/guides/flight-booking-api/))
- Testovací režim má jen **vymyšlená sandbox data**. ([zdroj](https://thunderbit.com/cs/blog/best-flight-api-with-free-tiers))
- Ceny: 3 USD za objednávku, 1 % z hodnoty u Managed Content, 2 USD za doplňkovou službu, 0,005 USD za hledání nad poměr 1 500 hledání : 1 prodej. ([zdroj](https://www.xpay.sh/agent-ready-index/duffel/))
- ⚠️ Bez prodejů se platí **každé hledání**. Výpočet: povolený počet = prodeje × 1 500, zbytek × 0,005 USD. ([zdroj](https://help.duffel.com/hc/en-gb/articles/4412912264466-What-is-Excess-Search)) Při 0 prodejích = 1 000 hledání stojí 5 USD.
- Aerolinky: např. easyJet ([zdroj](https://duffel.com/blog/easyjet-live-on-duffel)), Transavia ([zdroj](https://duffel.com/flights/airlines/transavia)), Austrian ([zdroj](https://duffel.com/flights/airlines/austrian-airlines)). Ryanair ani Wizz jsem tam nepotvrdil.
- Je to API na **prodej** letenek, ne na hlídání cen.

### ✅ Ignav
- Self-serve, API klíč po ověření e-mailu. Vrací ceny a odkazy na koupi, neprodává letenky. ([zdroj](https://ignav.com/docs/comparisons))
- **1 000 dotazů zdarma** (jednorázově), pak 2 USD za 1 000 úspěšných dotazů. Bez limitů rychlosti. ([zdroj](https://ignav.com/pricing))
- Endpointy: jednosměrné, zpáteční, flexibilní hledání, nejlevnější dny (až 31 dní v jednom dotazu). ([zdroj](https://ignav.com/pricing))
- ⚠️ Neuvádí, odkud data bere ani které aerolinky pokrývá. Nutné otestovat na trasách z PRG.

### ⚠️ KAYAK Flights Price Insights API
- Vrací nejlevnější ceny, které uživatelé KAYAKu nedávno viděli. Umí cíl „kamkoliv“ a kalendář. ([zdroj](https://developers.kayak.com/flights-price-insights-api))
- Kalendář vrací buď reálně viděné ceny, nebo **predikce** (`predicted: true`). ([zdroj](https://developers.kayak.com/flights-price-insights-api))
- Affiliate program, přístup přes „Get in touch“. Cena neuvedená.

### ⚠️ Lufthansa Open API
- Dva plány, oba zdarma: Open (referenční a provozní data) a **Partner (ceny, deeplinky)**. ([zdroj](https://developer.lufthansa.com/product))
- Partner plán má „BestFares“ = nejlepší cena na den/měsíc. ([zdroj](https://developer.lufthansa.com/docs/read/api_partner/offers))
- Pokrývá skupinu Lufthansa včetně Eurowings a Austrian. Partner plán je ale potřeba si vyžádat.

### ❌ Ostatní velcí
- Expedia Rapid API: nutné stát se partnerem. Booking.com Flights: jen pro řízené affiliate partnery. ([zdroj](https://ignav.com/docs/comparisons))
- Travelport má od června 2026 Ryanair přes jeho digitální API, s poplatkem „Content Access Fee“. Jen pro cestovky. ([zdroj](https://support.travelport.com/webhelp/uAPI/Content/Air/ACH_CarrierFunctionality/Supplier_Requirements_Ryanair.htm))
- Wizz Air prodává přes Kyte API, opět jen pro cestovky. ([zdroj](https://www.altexsoft.com/travel-industry-news/wizz-air-opens-api-access-to-travel-sellers-through-kyte/))

---

## 3. Google Flights (neoficiálně)

### ✅ fast-flights (Python, zdarma)
- Open-source scraper Google Flights přes Base64 Protobuf parametr `tfs`. `pip install fast-flights`. ([zdroj](https://www.github.com/AWeirdDev/flights))
- ⚠️ V EU je nutné projít souhlasem s cookies, jinak blokace. Knihovna na to má třídu `Cookies`. ([zdroj](https://pypi.org/project/fast-flights/1.2))
- Existuje fork `faster-flights` s podporou zpátečních a multi-city letů. ([zdroj](https://pypi.org/project/faster-flights/))
- Výhoda: jeden zdroj pro skoro všechny aerolinky. Nevýhoda: Google to může kdykoliv rozbít.

### ⚠️ SerpApi (placené, stabilnější)
- Free 250 hledání/měsíc, Starter 25 USD / 1 000, Developer 75 USD / 5 000. ([zdroj](https://serpapi.com/pricing), [free plán](https://serpapi.com/))
- ⭐ **Google Flights Deals API** (`engine=google_flights_deals`): dealy z daného letiště, každý s `price`, `average_price` (typická cena trasy) a `discount_percentage` (ne vždy). Umí víc letišť najednou, jednosměrky (`type=2`), okno dat a `currency`. Cache 1 h je zdarma. ([zdroj](https://serpapi.com/google-flights-deals-api))
- Další enginy: Google Flights Calendar (ceny po dnech) ([zdroj](https://serpapi.com/google-flights-calendar-api)), Google Travel Explore ([zdroj](https://serpapi.com/google-travel-explore-api)).
- Alternativy: SearchAPI.io, Bright Data. ([zdroj](https://brightdata.com/products/serp-api/google-search/flights))

### ⚠️ FlightAPI.io
- Hledání cen pro 700+ aerolinek. Lite 49 USD/měsíc (30k kreditů), jednosměrný dotaz = 2 kredity. ([zdroj](https://thunderbit.com/cs/blog/best-flight-api-with-free-tiers))

---

## 4. Přímo od aerolinek (neoficiální endpointy)

Tohle je **nejlepší zdroj pro last-minute**: živé ceny, zdarma, přesně od aerolinek, které z ČR létají nejvíc.

### ✅ Ryanair
- Knihovna `ryanair-py` (aktuálně v3.0.0) bere data přímo z API Ryanairu, **bez API klíče**. ([zdroj](https://pypi.org/project/ryanair-py))
- Umí: nejlevnější let z letiště do každé destinace v rozmezí dat, zpáteční kombinace, všechny lety na trase v daný den, `max_price`. ([zdroj](https://pypi.org/project/ryanair-py/2.3.0/), [changelog](https://data.safetycli.com/changelogs/ryanair-py))
- Příklad přímo na „zítra“: `api.get_cheapest_flights("DUB", tomorrow, tomorrow + timedelta(days=1))`. ([zdroj](https://pypi.org/project/ryanair-py/2.2.0/))
- Zdroj dat: veřejné API cenového kalendáře `farfnd/v4`, které používá web ryanair.com. Vrací nejlevnější cenu na den. ([zdroj](https://apify.com/crawlerbros/ryanair-scraper))
- Další knihovny: `Flyan` (Python, i MCP server) ([zdroj](https://pypi.org/project/Flyan/0.4.2/)), `@2bad/ryanair` (TypeScript) ([zdroj](https://github.com/2BAD/ryanair)).

### ✅ Wizz Air
- Knihovna `Flywizz` (Python). ([zdroj](https://pypi.org/project/Flywizz))
- Endpointy: `search/flightDates` (dny provozu, levné), `search/timetableV2` (nejlevnější cena na den + všechny odlety), `asset/farechart` (cenový pruh kolem data). ([zdroj](https://socket.dev/pypi/package/flywizz))
- Wizz omezuje rychlost dotazů. Když se to přežene, detailní hledání selže. ([zdroj](https://anything.notte.cc/marketplace/c9a36c68-1d1b-4eaa-a48e-57e6a4895b12))
- Seznam letišť/tras: `be.wizzair.com/<verze>/Api/asset/map`. ([zdroj](https://apify.com/mscraper/wizzair-scraper/api/openapi))

### ⚠️ easyJet, Eurowings a další
- Žádná známá stabilní open-source knihovna. Existují placené Apify scrapery pro easyJet za cca 1,70–2,25 USD / 1 000 výsledků. ([zdroj](https://apify.com/rigelbytes/easyJet-scraper), [zdroj](https://apify.com/maximedupre/easyjet-scraper))
- Eurowings jde oficiálně přes Lufthansa Open API (viz výše).

### ✅ Hotové scrapery na Apify (když nechceš nic udržovat)
- Ryanair Low Fare Finder: od 0,35 USD / 1 000 cen, dvouměsíční kalendář trasy ≈ 0,03 USD, umí posílat alerty do Telegramu. ([zdroj](https://apify.com/euroscrape/ryanair-low-fares.md))
- Wizz Air scrapery (kalendář, nejlevnější dny). ([zdroj](https://apify.com/benthepythondev/wizzair-flight-scraper))
- Flight Prices Europe: Ryanair, Wizz a Google Flights v jednom. ([zdroj](https://apify.com/makework36/flight-prices-europe.md))

### ⚠️ AZair (azair.eu)
- Vyhledávač low-costů s flexibilními daty, 100+ aerolinek. ([zdroj](https://www.producthunt.com/products/azair))
- Nemá veřejné JSON API. Existuje komunitní MCP server, který parsuje HTML. ([zdroj](https://glama.ai/mcp/servers/d9p0hp9oy0))

---

## 5. Data o letištích, trasách a letových řádech (bez cen)

- **OurAirports**: všechna letiště světa, public domain, aktualizace denně. CSV: `davidmegginson.github.io/ourairports-data/airports.csv`. ([zdroj](https://github.com/davidmegginson/ourairports-data))
- **OpenFlights**: letiště, aerolinky a ~67 000 tras, licence ODbL (nutné uvést zdroj). ([zdroj](https://apify.com/ninhothedev/airports-airlines-scraper.md)) ⚠️ Trasy jsou dost zastaralé. Aktuální trasy je lepší brát přímo z API Ryanairu a Wizzu.
- **AeroDataBox**: letové řády a stav letů, free 600 jednotek/měsíc. ([zdroj](https://thunderbit.com/cs/blog/best-flight-api-with-free-tiers))
- **Aviationstack**: free 100 dotazů/měsíc, od 49,99 USD. **FlightAware AeroAPI**: osobní tarif s kreditem 5 USD/měsíc. ([zdroj](https://thunderbit.com/cs/blog/best-flight-api-with-free-tiers))
- Tyhle služby **neřeší ceny**. Hodí se jen na „kdo odkud létá“.

---

## 6. Jak fungují last-minute ceny (důležité!)

### Běžné letenky: last-minute většinou NEzlevňuje
- „Pravidlo 21 dní“: nejlevněji od otevření prodeje do cca 3 týdnů před odletem, pak zdražení ve 14 a 7 dnech. ([zdroj](https://www.kayak.co.uk/magazine/guide-to-last-minute-flights/))
- Studie dat Ryanairu: ceny v posledních 2–3 týdnech před odletem obecně stoupají. ([zdroj](https://dipartimenti.unicatt.it/politica_economica/politica-economica-Alde_Nico_Piga_cattolica_MI.pdf))
- Aerolinky prázdná letadla na poslední chvíli zlevňují velmi zřídka. ([zdroj](https://money.com/are-flights-cheaper-last-minute))

### Kdy last-minute deal přesto existuje
- **Málo vytížené lety:** levný let je vlastně signál, že se let neprodává. Ceny pak klesají, když se místa neprodávají dost rychle. ([zdroj](https://www.irishtimes.com/life-style/travel/2024/07/27/air-fare-wars-why-summer-flight-prices-are-nosediving-and-where-to-find-the-best-bargains))
- **Den v týdnu:** studie Ryanairu našla pokles cen i 2 dny před odletem, ale jen u pondělí a úterý. ([zdroj](https://pp.fberg.tuke.sk/optilog/pub17/lf/189130.pdf))
- **Mimo byznys trasy:** ceny můžou být nejnižší den nebo dva před odletem na trasách, kde nelétají byznysmeni. ([zdroj](https://money.com/are-flights-cheaper-last-minute/?amp=true))
- **Klasické aerolinky:** pár dní před odletem nemusí být neobvyklé, že nejlevnější je full-service aerolinka, ne low-cost. ([zdroj](https://core.ac.uk/download/288392061.pdf))

### 🎯 Charterová místa bez zájezdu (největší šance na „zítra skoro zadarmo“)
- U zájezdů ceny můžou klesat skoro až do odbavení, tedy cca 4 h před odletem. ([zdroj](https://prg.aero/en/book-your-holiday-tour-directly-airport-cedok-travel-agency-opens-new-sales-point))
- CK prodávají volná místa v charterech i samostatně: Exim/Fischer (`eximtours.cz/letenky`), Čedok (Last Minute → Charterové lety), TUI SK (Samostatné letenky). ([zdroj](https://www.cestujlevne.com/diskuze/6-cestujeme-vzduchem/19958-letenkovy-koutek/strana-2))
- Odlety i z regionů: Brno, Ostrava, Pardubice, Karlovy Vary, České Budějovice. ([zdroj](https://levnocestovani.cz/zajezdy/odlety-praha/fischer))
- ⚠️ Žádné API. Data jen ze stránek CK, takže je potřeba zkontrolovat jejich podmínky použití.

### Empty legs (soukromé tryskáče)
- Prázdné přelety tryskáčů se slevou až 90 %. ([zdroj](https://www.globeair.com/empty-leg-flights))
- Pořád ale tisíce USD za celé letadlo, např. Vídeň–Graz 6 000 USD. ([zdroj](https://samchui.com/?p=41643)) Smysl jen pro skupinu.
- Avi-Go nabízí Empty Legs API pro firmy. ([zdroj](https://avi-go.com/newsroom/articles/discounted-private-jet-flights))
- Česká nabídka např. charteradvisory.cz. ([zdroj](https://www.charteradvisory.cz/en/empty-legs))

### Chybové ceny (error fares)
- Jack's Flight Club odhaduje, že 70–80 % firem chybové ceny dodrží, ale nemusí. ([zdroj](https://www.which.co.uk/news/article/error-fare-aIQQR9w9VR5T))

---

## 7. Konkurence (CZ i svět)

- **Kiwi.com** (Brno): velký vyhledávač, API zavřené.
- **Pelikán**: akční letenky, newsletter. Ceny přes akční letenky bývají jiné (lepší) než ve vyhledávači. ([zdroj](https://www.cestujlevne.com/diskuze/6-cestujeme-vzduchem/20033-ota-a-letenky-fr/strana-6))
- **cestujlevne.com**: ručně vybírané akce, často odkaz přímo na web aerolinky. ([zdroj](https://www.cestujlevne.com/blog/kde-hledat-nejlevnejsi-letenky))
- **loudavymkrokem.cz**: ukazuje cenu vs. „obvykle“, slevu v % a štítek „chybová cena“. ([zdroj](https://loudavymkrokem.cz/letenky/?lkf_d=BRU)) Přesně model, který chceme.
- **Jack's Flight Club, Secret Flying**: newslettery s dealy, přesměrování na aerolinku. ([zdroj](https://uk.news.yahoo.com/error-fares-advantage-cheap-flight-060059354.html))
- **AZair**: low-costy s flexibilními daty. ([zdroj](https://azair.com))

👉 Mezera: nikdo se nezaměřuje čistě na **„letí to do 72 hodin a je to pod obvyklou cenou“** z ČR + okolí.

---

## 8. Letiště a aerolinky v regionu (stav 2026)

### Česko
- **Praha (PRG):** top dopravci podle kapacity Ryanair, Smartwings, easyJet, Wizz Air, KLM. ([zdroj](https://www.prg.aero/en/exotic-destinations-european-capitals-and-direct-ski-resort-connections-winter-flight-schedule)) Low-costy měly v roce 2025 podíl 45 % cestujících. ([zdroj](https://www.prg.aero/en/return-record-numbers-prague-airport-handles-close-178-million-passengers-2025)) Zima 2026/27: rekordních 145 destinací, nově např. Poprad (Wizz), Turín a Palermo (Ryanair, Wizz). ([zdroj](https://www.expats.cz/czech-news/article/winter-travel-boost-prague-airport-expands-to-record-145-destinations))
- **Brno (BRQ):** jen pár pravidelných linek (hlavně Ryanair) + chartery. ([zdroj](https://ct24.ceskatelevize.cz/clanek/regiony/brno-ma-opet-tri-pravidelne-letecke-linky-k-londynu-a-milanu-pribyl-berlin-66615))
- **Ostrava (OSR):** Ryanair Málaga a Girona nově celoročně. ([zdroj](https://energozrouti.cz/clanek/nove-letecke-linky-z-ceska-od-rijna))
- **Pardubice (PED):** Ryanair léto 2026 se 4 linkami do Španělska. ([zdroj](https://corporate.ryanair.com/?p=29622))
- **Karlovy Vary (KLV), Č. Budějovice:** hlavně chartery CK.

### Okolí
- **Vídeň (VIE):** Wizz Air zavřel bázi v březnu 2026, Ryanair omezuje, letenková daň 12 EUR. ([zdroj](https://www.travelextra.ie/?p=155668))
- **Bratislava (BTS):** zima 2026/27 rekordních 53 linek, Wizz 27, Ryanair 24. ([zdroj](https://www.routesonline.com/airports/5277/bratislava-international-airport/news/299667155/historic-number-of-scheduled-routes-from-bratislava-in-winter-53-scheduled-routes-to-43-destinations-in-27-countries/))
- **Katovice (KTW):** Ryanair v létě 2026 s 9 letadly a 26 destinacemi. ([zdroj](https://www.planes.cz/index.php/en/article/210574/wizz-air-and-ryanair-announce-four-new-routes-from-katowice)) Wizz zde má velkou bázi a rekordní léto 2026. ([zdroj](https://www.tanie-loty.com.pl/czytelnia/aktualnosci/wizz-air-mocno-rosnie-w-katowicach-rekordowe-lato-i-13-nowych-tras-w-ofercie/))
- **Vratislav (WRO):** Wizz od června 2026 třetí letadlo na bázi. ([zdroj](https://ssr-weu.wizzair.com/en-gb/information-and-services/about-us/news/wizz-air-expands-in-wroclaw))
- **Německo:** Ryanair v roce 2026 vůbec nelétá do Drážďan, Lipska a Dortmundu. ([zdroj](https://euroweeklynews.com/2026/01/06/flying-with-ryanair-in-2026-these-routes-are-disappearing-across-europe/)) Od zimy 2026/27 zavírá bázi v Berlíně a půlí tam kapacitu. ([zdroj](https://aviationweek.com/air-transport/airports-networks/ryanair-exits-berlin-base-blames-rising-costs)) Nové linky naopak přidal v Norimberku. ([zdroj](https://www.iamexpat.nl/expat-info/germany-news/ryanair-reduces-flights-berlin-and-hamburg-more-cologne))

👉 Pro low-costy z okolí dávají největší smysl: **PRG, BTS, KTW, VIE, WRO**, pak BRQ, OSR, PED. Z Německa hlavně **BER, NUE, MUC**.

---

## 9. Právní stránka

- Soud EU (Ryanair v PR Aviation, C-30/14): provozovatel webu může zakázat scraping v podmínkách použití, i když data nejsou chráněná databázovým právem. ([zdroj](https://www.pinsentmasons.com/out-law/news/website-operators-can-prohibit-screen-scraping-of-unprotected-data-via-terms-and-conditions-says-eu-court-in-ryanair-case))
- Podmínky Ryanairu povolují jen soukromé, nekomerční použití webu. Automatizované stahování dat pro komerční účely je bez licence zakázané. ([zdroj](https://huffingtonpost.co.uk/entry/antiscreen-scraping-terms-and-conditions_b_6478966))
- Ryanair vs. Booking.com (USA): porota dala v roce 2024 za pravdu Ryanairu. Soudce v lednu 2025 verdikt upravil (Ryanair neprokázal škodu 5 000 USD), Ryanair se odvolal. ([zdroj](https://www.ch-aviation.com/news/156303))
- Irský soud vydal trvalý zákaz scraperu Flightbox. ([zdroj](https://www.traveldailynews.com/aviation/ryanair-welcomed-high-court-ruling-confirming-screenscraping-is-unlawful/))

👉 **Prakticky:** pro osobní hlídač cen s pár dotazy denně je riziko malé. Jakmile by to bylo komerční (reklamy, předplatné, přeprodej), potřebuješ oficiální/affiliate zdroje. Nikdy letenky nepřeprodávat, vždy odkazovat přímo na web aerolinky.

⚠️ Nejsem právník. Tohle je přehled, ne právní rada.
