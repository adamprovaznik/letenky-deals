# ✈️ Letenky Deals

Hlídač **last-minute dealů** na letenky **kamkoliv**. Cíl cesty nezadáváš. Appka sama najde lety, které odlétají brzy (do pár dní) a mají **obrovskou slevu** proti obvyklé ceně.

Není to vyhledávač („odkud–kam–kdy“). Je to lovec dealů: „zítra letí něco z Prahy za zlomek ceny, chceš?“

## Cíl
- Najít lety s obrovskou slevou. Hlavně last-minute (do 7 dní), ale klidně i **dál dopředu (až ~60 dní)**, když je akce opravdu skvělá.
- Odlety z ČR a okolí: Praha, Brno, Ostrava, Pardubice, Vídeň, Bratislava, Katovice, Vratislav, Berlín, Norimberk, Mnichov.
- Poslat upozornění (Telegram / e-mail), když se objeví deal.

## Je to reálné?
- **Celý Skyscanner: ne.** Velké API jsou jen pro partnery (Skyscanner, Kiwi) nebo skončila (Amadeus, 17. 7. 2026).
- **Last-minute hlídač: ano.** Ryanair a Wizz Air mají veřejná data o cenách, ke kterým existují hotové Python knihovny. Jsou to dvě největší low-cost aerolinky v regionu.
- Detailní rešerše všech zdrojů je v [ZDROJE-DAT.md](ZDROJE-DAT.md).

## Důležitá realita o last-minute
- Běžné letenky **většinou zdražují** v posledních 2–3 týdnech před odletem.
- Deal na poslední chvíli vzniká hlavně, když se **let neprodává** (mimo sezónu, uprostřed týdne, méně populární trasy).
- Největší šance na „zítra skoro zadarmo“: **volná místa v charterech** cestovek (Exim/Fischer, Čedok), které se prodávají i bez zájezdu.
- Proto appka musí znát **obvyklou cenu trasy**. Bez historie nepoznáš, jestli je 900 Kč deal, nebo normál.

## Jak to bude fungovat
1. Skript několikrát denně zavolá **Google Flights Deals API** (přes SerpApi) a stáhne dealy na příštích ~60 dní (čím blíž odlet, tím vyšší priorita). Google rovnou vrací i obvyklou cenu a slevu v %. Doplňkově Ryanair a Wizz Air.
2. Uloží je do databáze (SQLite) i s historií.
3. Spočítá obvyklou cenu každé trasy.
4. Deal = let odlétá brzy **a** sleva je obrovská (výchozí **50 %+** proti obvyklé ceně, nastavitelné) nebo je cena pod pevný limit.
5. Pošle upozornění + odkaz přímo na web aerolinky.
6. Streamlit stránka s přehledem dealů.

## Plán
### Verze 1: hlídač pro mě
- [ ] Google Flights Deals API (SerpApi, free 250 hledání/měsíc), vše v CZK
- [ ] Ryanair + Wizz Air jako doplněk
- [ ] SQLite s historií cen
- [ ] Výpočet „obvyklé ceny“ a detekce dealů
- [ ] Upozornění do Telegramu

### Verze 2: přehled a další zdroje
- [ ] Streamlit přehled dealů (filtry: letiště, cena, kolik dní do odletu)
- [ ] Graf vývoje ceny trasy
- [ ] Travelpayouts Data API pro další aerolinky + affiliate odkazy
- [ ] Google Flights (fast-flights) na ověření ceny

### Někdy později
- [ ] Charterová místa bez zájezdu (Exim/Fischer, Čedok)
- [ ] easyJet, Eurowings
- [ ] Veřejný web / Telegram kanál

## Bezpečně a slušně
- Jen pár dotazů denně, žádné zahlcování serverů.
- Jen pro osobní použití. Žádný přeprodej letenek.
- Vždy odkaz přímo na web aerolinky.
- Kdyby to mělo být komerční → přejít na oficiální/affiliate zdroje.

## Stack
Python · SerpApi (Google Flights Deals) · ryanair-py · Flywizz · SQLite · Streamlit · Telegram bot

Všechny ceny v **CZK**.

## Náklady
Verze 1 a 2: **0 Kč**.

## Stav
🔍 Rešerše hotová, připraveno na verzi 1
