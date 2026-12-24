"""Web Letenky Deals (Streamlit).

Spuštění lokálně:  streamlit run app.py
Data: data/deals.db (plní python -m src.fetch a python -m src.returns).
Online (Streamlit Cloud): když data/deals.db chybí, stáhne se z adresy v DB_URL (Secrets).
"""
import os
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests
import streamlit as st

from src import db, places, web_data
from src.climate import CATEGORIES
from src.config import load_config

DEFAULT_DB = Path(__file__).parent / "data" / "deals.db"
PRAGUE = ZoneInfo("Europe/Prague")

SORTS = {
    "Skóre (nejlepší první)": ("score", False),
    "Sleva %": ("discount", False),
    "Cena tam ↑": ("price", True),
    "Cena tam ↓": ("price", False),
    "Celkem tam + zpět ↑": ("flights_total", True),
    "Ušetřeno": ("saved", False),
    "Odlet nejdřív": ("dep_date", True),
    "Vzdálenost: blízko → daleko": ("km", True),
    "Vzdálenost: daleko → blízko": ("km", False),
    "Destinace A–Z": ("destination_name", True),
    "Země A–Z": ("country", True),
}

# názvy sloupců v tabulce (klíč z web_data -> český název)
COLUMNS = {
    "icon": "", "origin": "Odkud", "destination_name": "Kam", "country": "Země",
    "continent": "Kontinent", "place": "Typ", "temp": "°C",
    "dep_date": "Odlet", "day": "Den", "dep_time": "Čas", "days": "Za dní",
    "price": "Cena Kč", "usual": "Obvykle Kč", "discount": "Sleva %", "saved": "Ušetřeno Kč",
    "km": "km", "airline": "Aerolinka",
    "back_date": "Zpět", "back_to": "Zpět do", "back_price": "Zpět Kč", "nights": "Nocí",
    "flights_total": "Celkem Kč", "score": "Skóre", "checked": "Cena ověřena",
    "url": "Koupit tam", "url_back": "Koupit zpět",
}


# 🌡️ záložka Teplo / zima: sloupce tabulky
WEATHER_COLUMNS = {
    "temp_icon": "", "temp": "°C", "destination_name": "Kam", "country": "Země",
    "continent": "Kontinent", "place": "Typ", "km_prague": "km z Prahy",
    "origin": "Odkud", "dep_date": "Odlet", "day": "Den", "price": "Cena Kč", "discount": "Sleva %",
    "back_date": "Zpět", "back_to": "Zpět do", "back_price": "Zpět Kč",
    "flights_total": "Celkem Kč", "url": "Koupit tam", "url_back": "Koupit zpět",
}


def database_path():
    """Cesta k databázi. LETENKY_DB (testy) > data/deals.db > stažení z DB_URL."""
    if os.getenv("LETENKY_DB"):
        return Path(os.getenv("LETENKY_DB"))
    if DEFAULT_DB.exists():
        return DEFAULT_DB
    url = os.getenv("DB_URL")
    if not url:
        try:
            url = st.secrets.get("DB_URL")
        except Exception:  # secrets.toml vůbec neexistuje
            url = None
    if not url:
        return None
    return download_db(url)


@st.cache_data(ttl=600)  # stáhnout znovu nejdřív po 10 minutách
def download_db(url):
    target = Path("/tmp/letenky_deals.db")
    response = requests.get(url, timeout=60)
    response.raise_for_status()
    target.write_bytes(response.content)
    return target


def local_time(utc_text):
    """'2026-11-24T07:00:00+00:00' -> '24. 11. 8:00' (pražský čas)."""
    if not utc_text:
        return ""
    t = datetime.fromisoformat(utc_text).astimezone(PRAGUE)
    return f"{t.day}. {t.month}. {t.hour}:{t.minute:02d}"


def filter_rows(rows, f):
    """Použije filtry z postranního panelu na seznam řádků."""
    result = []
    for r in rows:
        if f["origins"] and r["origin"] not in f["origins"]:
            continue
        if f["countries"] and r["country"] not in f["countries"]:
            continue
        if f["max_price"] and r["price"] > f["max_price"]:
            continue
        if f["min_discount"] and (r["discount"] or 0) < f["min_discount"]:
            continue
        if not f["days"][0] <= r["days"] <= f["days"][1]:
            continue
        if f["direct"] and not r["direct"]:
            continue
        if f["favorites"] and not r["favorite"]:
            continue
        if f["weekend"] and not r["weekend"]:
            continue
        result.append(r)
    return result


def sort_rows(rows, sort_name):
    key, ascending = SORTS[sort_name]
    present = [r for r in rows if r[key] is not None and r[key] != ""]
    missing = [r for r in rows if r[key] is None or r[key] == ""]   # bez hodnoty vždy na konec
    present.sort(key=lambda r: r[key], reverse=not ascending)
    return present + missing


def show_table(rows):
    df = pd.DataFrame(rows)
    df["checked"] = df["checked"].map(local_time)
    df["temp"] = pd.to_numeric(df["temp"]).round()   # None (teplotu neznáme) -> prázdná buňka
    df = df[list(COLUMNS)].rename(columns=COLUMNS)
    st.dataframe(
        df, hide_index=True, width="stretch",
        column_config={
            "Koupit tam": st.column_config.LinkColumn(display_text="Koupit"),
            "Koupit zpět": st.column_config.LinkColumn(display_text="Koupit"),
        },
    )


def nice_date(day_name, iso):
    """'po', '2027-01-11' -> 'po 11. 1. 2027'."""
    d = datetime.fromisoformat(iso)
    return f"{day_name} {d.day}. {d.month}. {d.year}"


def show_hit(r):
    """Karta 🔥 hitu: vlevo let tam a zpět, vpravo velká cena letenek."""
    with st.container(border=True):
        left, right = st.columns([3, 1])
        with left:
            title = f"🔥 {r['destination_name']} ({r['country']})"
            if r["weekend"]:
                title += " · 🗓️ víkend"
            if r["temp"] is not None:
                title += f" · {r['temp_icon']} {round(r['temp'])} °C"
            st.markdown(f"### {title}")
            st.caption(" · ".join(x for x in [r["continent"], r["place"]] if x))   # Afrika · 🌊 moře
            st.markdown(
                f"**Tam** {r['origin']} → {r['destination']} · {nice_date(r['day'], r['dep_date'])} "
                f"{r['dep_time']} · {r['airline']} · **{r['price']} Kč**  \n"
                f"**Zpět** {r['destination']} → {r['back_to']} · {nice_date(r['back_day'], r['back_date'])} "
                f"{r['back_time']} · Ryanair · **{r['back_price']} Kč**  \n"
                f"nocí: {r['nights']}"
            )
            cols = st.columns(3)
            cols[0].link_button("Koupit tam", r["url"], width="stretch")
            cols[1].link_button("Koupit zpět", r["url_back"], width="stretch")
            if r["url_google"]:
                cols[2].link_button("Google Flights", r["url_google"], width="stretch")
        with right:
            discount = ""
            if r["trip_discount"] is not None:
                discount = (f'<div style="font-size:1.1rem;font-weight:600;color:#21c354;">'
                            f'−{r["trip_discount"]} % oproti obvyklé ceně</div>')
            st.markdown(
                '<div style="text-align:right;">'
                '<div style="font-size:0.9rem;opacity:0.7;">letenky tam + zpět</div>'
                f'<div style="font-size:2.8rem;font-weight:800;line-height:1.1;color:#ff4b4b;">'
                f'{r["flights_total"]} Kč</div>'
                f'{discount}'
                f'<div style="font-size:0.75rem;opacity:0.5;margin-top:0.6rem;">'
                f'cena ověřena {local_time(r["checked"])}</div>'
                '</div>',
                unsafe_allow_html=True,
            )


def main():
    st.set_page_config(page_title="Letenky Deals", page_icon="✈️", layout="wide")
    st.title("✈️ Letenky Deals")

    path = database_path()
    if path is None or not Path(path).exists():
        st.warning("Databáze zatím není. Spusť `python -m src.fetch`, nebo nastav DB_URL.")
        return
    cfg = load_config()
    conn = db.connect(path)
    today = datetime.now(timezone.utc).date().isoformat()

    # ---------- postranní panel: filtry ----------
    with st.sidebar:
        st.header("Filtry")
        stay_mode = st.radio("Délka pobytu", ["Podle ceny letu", "Vlastní"], horizontal=True)
        stay = None
        if stay_mode == "Vlastní":
            stay = st.slider("Dní v destinaci", 1, 14, (3, 7))
        show_expired = st.toggle("Ukázat i neplatné (⌛)", value=False)

        # ⭐ oblíbené: pamatují se v adrese stránky (…?fav=BCN,AGP) -> stačí si stránku uložit do záložek
        names = web_data.destination_names(conn)
        saved = [code for code in st.query_params.get("fav", "").split(",") if code in names]
        favorites = st.multiselect(
            "⭐ Oblíbené destinace", sorted(names, key=lambda code: names[code]), default=saved,
            format_func=lambda code: f"{names[code]} ({code})",
            help="Oblíbené mají ⭐, víc bodů ve skóre a stačí jim menší sleva na 🔥 hit. "
                 "Pamatují se v adrese stránky – ulož si ji do záložek.")
        if favorites:
            st.query_params["fav"] = ",".join(favorites)
            st.caption(f"Pro e-mail: na GitHubu do Secretu FAVORITES vlož `{','.join(favorites)}`")
        elif "fav" in st.query_params:
            del st.query_params["fav"]
    # oblíbené z webu + z config.yaml (FAVORITES ze Secrets přidá find_deals sám)
    cfg = dict(cfg, favorites=list(cfg.get("favorites") or []) + favorites)

    rows = web_data.deal_rows(conn, cfg, today, stay=stay, include_expired=show_expired)

    with st.sidebar:
        origins = sorted({r["origin"] for r in rows})
        countries = sorted({r["country"] for r in rows if r["country"]})
        f = {
            "origins": st.multiselect("Odkud", origins),
            "countries": st.multiselect("Země", countries),
            "max_price": st.number_input("Max cena tam (Kč, 0 = bez limitu)", 0, 100000, 0, step=100),
            "min_discount": st.slider("Min. sleva %", 0, 100, 0),
            "days": st.slider("Odlet za (dní)", 0, 60, (0, 60)),
            "direct": st.checkbox("Jen přímé lety"),
            "favorites": st.checkbox("Jen ⭐ oblíbené"),
            "weekend": st.checkbox("Jen 🗓️ víkendové výlety"),
        }
        sort_name = st.selectbox("Řadit podle", list(SORTS))
        grouped = st.toggle("Seskupit podle destinace")

    tab_hits, tab_weather, tab_deals, tab_chart, tab_status = st.tabs(
        ["🔥 Hity", "🌡️ Teplo / zima", "✈️ Dealy", "📈 Graf ceny", "ℹ️ Stav"])

    # ---------- 🔥 hity ----------
    with tab_hits:
        hits = web_data.hit_rows(conn, cfg, today)
        if not hits:
            st.info("Zatím žádné hity. Potřebují cestu zpět (`python -m src.returns`) a výraznou slevu.")
        for r in hits:
            show_hit(r)

    # ---------- 🌡️ teplo / zima ----------
    with tab_weather:
        # volby: 4 kategorie z climate.py + vlastní rozsah
        choices = {}
        for name, low, high, sign in CATEGORIES:
            if low is None:
                label = f"{sign} {name} (pod {high + 1} °C)"
            elif high is None:
                label = f"{sign} {name} ({low} °C a víc)"
            else:
                label = f"{sign} {name} ({low}–{high} °C)"
            choices[label] = (low, high)
        choice = st.radio("Kam chceš?", list(choices) + ["🎚️ Vlastní rozsah"], horizontal=True)
        if choice == "🎚️ Vlastní rozsah":
            temp_from, temp_to = st.slider("Teplota °C", -30, 45, (15, 30))
        else:
            temp_from, temp_to = choices[choice]
        only_water = st.checkbox("🌊 Jen u moře / velkého jezera")
        st.caption("Teplota = průměrná denní maximální teplota v destinaci v měsíci odletu (za poslední rok, "
                   "Open-Meteo). Za každou destinaci nejlevnější deal, od nejbližší z Prahy. Platí i filtry vlevo. "
                   "Typ místa (moře, hory, poušť, město) je hrubý ruční odhad.")
        weather = web_data.weather_rows(filter_rows(rows, f), temp_from, temp_to)
        if only_water:
            weather = [r for r in weather if places.by_water(r["destination"])]
        if not weather:
            st.info("Žádný deal v tomhle rozsahu teplot (nebo teploty destinací ještě nejsou stažené).")
        else:
            df = pd.DataFrame(weather)
            df["temp"] = pd.to_numeric(df["temp"]).round()   # None (teplotu neznáme) -> prázdná buňka
            df = df[list(WEATHER_COLUMNS)].rename(columns=WEATHER_COLUMNS)
            st.dataframe(
                df, hide_index=True, width="stretch",
                column_config={
                    "Koupit tam": st.column_config.LinkColumn(display_text="Koupit"),
                    "Koupit zpět": st.column_config.LinkColumn(display_text="Koupit"),
                },
            )

    # ---------- ✈️ dealy ----------
    with tab_deals:
        shown = sort_rows(filter_rows(rows, f), sort_name)
        extreme = [r for r in shown if r["extreme"] and not r["expired"]]
        if extreme:
            st.error(f"🚨 {len(extreme)}× sleva 90 %+ – kup rychle, může to být chybová cena!")
        st.caption(f"{len(shown)} dealů · 🚨 extrémní sleva · ⭐ oblíbená · 💎 fakt dobrý · 👍 slušná sleva · ⌛ už neplatí · "
                   "kliknutím na záhlaví sloupce taky řadíš")
        if not shown:
            st.info("Žádný deal neodpovídá filtrům.")
        elif grouped:
            for best, others in web_data.group_by_destination(shown):
                label = (f"{best['icon']} {best['destination_name']} ({best['country']}) · "
                         f"nejlevněji {best['price']} Kč z {best['origin']}")
                if best["discount"] is not None:
                    label += f" (−{best['discount']} %)"
                if others:
                    label += f" · +{len(others)} dalších"
                with st.expander(label):
                    show_table([best] + others)
        else:
            show_table(shown)

    # ---------- 📈 graf ----------
    with tab_chart:
        if not rows:
            st.info("Žádné dealy.")
        else:
            labels = {f"{r['origin']} → {r['destination_name']} · {r['dep_date']} {r['dep_time']} · "
                      f"{r['price']} Kč": r for r in rows}
            r = labels[st.selectbox("Let", list(labels))]
            history = web_data.price_history(conn, r["id"])
            if history:
                st.subheader("Cena tohoto letu v čase")
                df = pd.DataFrame(history, columns=["Kdy", "Cena Kč"])
                df["Kdy"] = pd.to_datetime(df["Kdy"])
                st.line_chart(df, x="Kdy", y="Cena Kč")
            route = web_data.route_history(conn, r["origin"], r["destination"])
            if route:
                st.subheader(f"Trasa {r['origin']} → {r['destination']} po dnech")
                df = pd.DataFrame(route).rename(columns={
                    "day": "Den", "lastminute_median_czk": "Medián last-minute",
                    "median_czk": "Medián 8+ dní", "min_czk": "Min"})
                df["Den"] = pd.to_datetime(df["Den"])
                st.line_chart(df, x="Den", y=["Medián last-minute", "Medián 8+ dní", "Min"])

    # ---------- ℹ️ stav ----------
    with tab_status:
        info = web_data.status(conn)
        for run in info["runs"]:
            st.write(f"**{run['source']}**: poslední běh {local_time(run['last_run'])} · "
                     f"úspěšných {run['ok_runs']} z {run['all_runs']}")
        c = info["counts"]
        st.write(f"V databázi: {c['deals']} letů · {c['price_history']} cen v historii · "
                 f"{c['route_daily']} denních souhrnů tras · {c['returns']} letů zpět")
    conn.close()


main()
