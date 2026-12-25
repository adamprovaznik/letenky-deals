# ✈️ Letenky Deals

### 👉 [Otevřít web: letenky-deals.streamlit.app](https://letenky-deals.streamlit.app/)

Hlídač **levných letenek kamkoliv** z Česka a okolí. Nezadáváš, kam ani kdy chceš letět.
Appka sama několikrát denně projde odlety a ukáže jen lety s **obrovskou slevou** proti obvyklé ceně,
hlavně na poslední chvíli (do týdne).

Není to vyhledávač „odkud–kam–kdy“. Je to lovec dealů: *„v sobotu letí něco z Katovic na Maltu za 500 Kč, chceš?“*

---

## Co na webu najdeš
| Záložka | Co ukazuje |
|---|---|
| 🔥 **Hity** | celé výlety **tam + zpět** výrazně pod obvyklou cenou, rovnou s odkazy na koupi |
| 🌡️ **Teplo / zima** | nejlevnější deal do každé destinace podle teploty (🏖️ horko 24 °C+, ☀️ teplo 18–23, 🌤️ příjemně 10–17, 🧥 chladno), filtr „jen u moře“ |
| ✈️ **Dealy** | všechny aktuální levné lety tam: 💎 fakt dobré, 👍 slušné slevy, 🚨 sleva 90 %+ |
| 📈 **Graf ceny** | jak se vyvíjela cena letu a trasy |
| ℹ️ **Stav** | kdy appka naposledy stahovala data |

U každé destinace je teplota v měsíci odletu, kontinent a typ místa (🌊 moře, ⛰️ hory, 🏜️ poušť, 🏙️ město).

## Odkud se létá
Praha, Brno, Ostrava, Pardubice · Vídeň, Bratislava · Katovice, Vratislav · Berlín, Norimberk, Mnichov.
Do celkové ceny se nepočítá cesta na letiště, appka ji ale zohlední při řazení (Praha je výhodnější než Mnichov).

## Jak to funguje
1. **Stahování** – GitHub Actions spouští skript zhruba 4× denně: ceny z Ryanairu a 1× denně z Google Flights (přes SerpApi, i ostatní aerolinky).
2. **Obvyklá cena** – appka si ukládá historii cen každé trasy a počítá z ní obvyklou cenu (u Google dealů ji dodá Google).
3. **Deal** = let výrazně pod obvyklou cenou (podle toho, jak brzo letí, 50–75 %+) a zároveň levný na vzdálenost.
4. **Cesta zpět** – u nejlepších dealů dohledá nejlevnější let zpět → 🔥 hit.
5. **Teploty** – průměrné teploty destinací z Open-Meteo.
6. **Výstup** – web (Streamlit) a ranní e-mail se souhrnem: nahoře nejlepší dealy, pak nové věci.

Všechno běží **zdarma** (GitHub Actions, Streamlit Community Cloud, free limity API). Všechny ceny jsou v **Kč**.

## Pro vývojáře
```bash
python -m venv .venv && .venv\Scripts\activate   # Windows
pip install -r requirements.txt
python -m pytest -q          # testy (bez internetu)
streamlit run app.py         # web lokálně
```
- Struktura projektu a příkazy: [CLAUDE.md](CLAUDE.md) · plán a rozhodnutí: [PLAN.md](PLAN.md)
- Nasazení (GitHub Actions, Secrets, Streamlit): [NASAZENI.md](NASAZENI.md)
- Rešerše zdrojů dat: [ZDROJE-DAT.md](ZDROJE-DAT.md)
- Nastavení prahů, letišť a e-mailu: [config.yaml](config.yaml)

Stack: Python · SQLite · Streamlit · pandas · ryanair-py · SerpApi (Google Flights Deals) · Open-Meteo · GitHub Actions

## Slušně a bezpečně
- Jen pár dotazů denně, žádné zahlcování serverů ani obcházení blokací.
- Jen pro osobní použití, žádný přeprodej. Vždy odkaz přímo na web aerolinky nebo Google Flights.
- Ceny se mohou změnit – před koupí vždy ověř.
