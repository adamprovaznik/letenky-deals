"""Krok 6: denní e-mail se souhrnem nových (nebo zlevněných) dealů a 🔥 hitů.

Každý deal/hit přijde jen jednou; znovu jen když zlevní. Za destinaci jen nejlevnější deal
a stejná destinace znovu až po 7 dnech, pokud mezitím nezlevní o 10 %+ (config.yaml: email).
Nahoře vždy 🏆 N nejlepších dealů (+ nejlepší teplý, když mezi nimi není) – opakují se, i když už přišly. Když není nic nového, e-mail neodejde.
Upozornění (např. vyčerpané SerpApi) přijde vždy, ale jen 1× za měsíc.

Nastavení v .env (lokálně) / GitHub Secrets:
  GMAIL_USER=tvuj@gmail.com
  GMAIL_APP_PASSWORD=xxxx xxxx xxxx xxxx   (heslo aplikace z Google účtu, ne běžné heslo!)
  EMAIL_TO=kam@posilat.cz                  (když chybí, posílá se na GMAIL_USER)
  EMAIL_TO=prvni@x.cz, druhy@y.cz          (víc příjemců čárkou -> skrytá kopie, navzájem se nevidí)

Spuštění:
  python -m src.notify            pošle e-mail (a zapamatuje si, co odešlo)
  python -m src.notify --dry-run  jen uloží náhled do data/email_preview.html, nic neodešle
  python -m src.notify --only-extreme  pošle jen nové 🚨 dealy (běhy přes den), jinak nic
"""
import html
import os
import smtplib
import sys
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path

from dotenv import load_dotenv

from src import climate, db, web_data
from src.config import load_config

DB_PATH = Path(__file__).parent.parent / "data" / "deals.db"
PREVIEW_PATH = Path(__file__).parent.parent / "data" / "email_preview.html"
MAX_DEALS = 30  # víc dealů do jednoho e-mailu nedávat (zbytek je na webu)


# ---------- co poslat ----------

def deal_key(r):
    return f"deal:{r['id']}"


def hit_key(r):
    return f"hit:{r['id']}:{r['back_to']}:{r['back_date']}"


def is_new(conn, key, price):
    """True, když položka ještě neodešla, nebo od té doby zlevnila."""
    row = conn.execute("SELECT price_czk FROM alerts_sent WHERE key = ?", (key,)).fetchone()
    return row is None or price < row["price_czk"]


def sent_recently(conn, cfg, destination, price, today):
    """Pravidlo 2: True, když tahle destinace přišla v e-mailu za posledních N dní
    a teď není aspoň o X % levnější než nejlevnější, co tehdy přišlo."""
    days = cfg["email"]["same_destination_days"]
    since = (date.fromisoformat(today) - timedelta(days=days)).isoformat()
    row = conn.execute(
        """SELECT MIN(a.price_czk) FROM alerts_sent a JOIN deals d ON a.key = 'deal:' || d.id
           WHERE d.destination = ? AND a.sent_at >= ?""",
        (destination, since),
    ).fetchone()
    if row[0] is None:
        return False                       # za posledních N dní nepřišla -> poslat
    limit = row[0] * (1 - cfg["email"]["cheaper_again_pct"] / 100)
    return price > limit                   # není o X % levnější -> neposílat


def collect(conn, cfg, today, only_extreme=False):
    """Vrátí (hity, dealy, upozornění) k odeslání – jen nové nebo zlevněné.
    only_extreme=True (běhy přes den): jen nové 🚨 dealy, hity a upozornění počkají na ranní e-mail."""
    deals = [r for r in web_data.deal_rows(conn, cfg, today) if is_new(conn, deal_key(r), r["price"])]
    # pravidlo 2: destinace z posledních 7 dní znovu jen když zlevnila o 10 %+ (🚨 extrémní vždy)
    deals = [r for r in deals if r["extreme"] or not sent_recently(conn, cfg, r["destination"], r["price"], today)]
    # pravidlo 1: za každou destinaci jen nejlevnější deal (ostatní termíny jsou na webu)
    cheapest = {}
    for r in deals:
        if r["destination"] not in cheapest or r["price"] < cheapest[r["destination"]]["price"]:
            cheapest[r["destination"]] = r
    deals = [r for r in deals if cheapest[r["destination"]] is r]
    if only_extreme:
        return [], [r for r in deals if r["extreme"]][:MAX_DEALS], []
    hits = [r for r in web_data.hit_rows(conn, cfg, today) if is_new(conn, hit_key(r), r["total"])]
    # 🚨 extrémní první, pak podle skóre (deal_rows už je podle skóre)
    deals.sort(key=lambda r: not r["extreme"])
    notices = [dict(n) for n in conn.execute(
        "SELECT kind, period, text FROM notices WHERE sent_at IS NULL ORDER BY created_at")]
    return hits, deals[:MAX_DEALS], notices


def best_deals(conn, cfg, today, hits):
    """🏆 N nejlepších 💎 dealů podle skóre (1 na destinaci) – v e-mailu vždy, i když už přišly.
    Aspoň jeden musí být 🏖️ Horko (24 °C+): když mezi nimi není, poslední místo dostane nejlepší
    horký deal. Když horký deal vůbec není, aspoň ☀️ teplý (18 °C+).
    Destinace, které jsou mezi hity, vynechá (hit je lepší)."""
    hit_places = [r["destination"] for r in hits]
    rows = [r for r in web_data.deal_rows(conn, cfg, today)      # už seřazené podle skóre, nejlepší první
            if r["destination"] not in hit_places]
    best = []
    used = []
    for r in rows:
        if not r["great"] or r["destination"] in used:
            continue
        best.append(r)
        used.append(r["destination"])
        if len(best) == cfg["email"]["best_count"]:
            break
    # 🏖️ aspoň jedno horko (skupina 0); když žádný horký deal není, aspoň ☀️ teplo (skupina 1).
    # Bere i 👍 slušné dealy, když 💎 horký není.
    for group in [0, 1]:
        if any(temperature_group(r) <= group for r in best):
            break                                    # už tam je -> nic neměnit
        warm = [r for r in rows if temperature_group(r) == group and r["destination"] not in used]
        if warm:
            if len(best) == cfg["email"]["best_count"]:
                best.pop()                           # uvolnit poslední místo
            best.append(warm[0])
            break
    for r in best:
        r["seen_before"] = not is_new(conn, deal_key(r), r["price"])   # 🔁 už v některém e-mailu byl
    return best


def mark_sent(conn, hits, deals, notices, sent_at):
    """Zapamatuje si, co odešlo (UPSERT – u zlevněných přepíše cenu)."""
    items = [(hit_key(r), r["total"]) for r in hits] + [(deal_key(r), r["price"]) for r in deals]
    for key, price in items:
        conn.execute(
            """INSERT INTO alerts_sent (key, price_czk, sent_at) VALUES (?, ?, ?)
               ON CONFLICT (key) DO UPDATE SET price_czk = excluded.price_czk, sent_at = excluded.sent_at""",
            (key, price, sent_at),
        )
    for n in notices:
        conn.execute("UPDATE notices SET sent_at = ? WHERE kind = ? AND period = ?",
                     (sent_at, n["kind"], n["period"]))
    conn.commit()


# ---------- jak to vypadá ----------

def subject(hits, deals, notices, best=None):
    best = best or []
    parts = []
    hit_places = [r["destination"] for r in hits]
    deals = [r for r in deals if r["destination"] not in hit_places]   # destinace už je mezi hity -> nepočítat 2×
    extreme = sum(1 for r in deals if r["extreme"])
    if extreme:
        parts.append(f"🚨 {extreme}× sleva 90 %+")
    # čeština: 1 hit, 2–4 hity, 5+ hitů
    if len(hits) == 1:
        parts.append("🔥 1 hit")
    elif 2 <= len(hits) <= 4:
        parts.append(f"🔥 {len(hits)} hity")
    elif hits:
        parts.append(f"🔥 {len(hits)} hitů")
    if len(deals) == 1:
        parts.append("1 nový deal")
    elif 2 <= len(deals) <= 4:
        parts.append(f"{len(deals)} nové dealy")
    elif deals:
        parts.append(f"{len(deals)} nových dealů")
    if best:
        parts.append(f"🏆 top {len(best)}")
    if notices and not parts:
        parts.append("upozornění")
    return "✈️ Letenky Deals: " + ", ".join(parts)


def link(url, text):
    """Odkaz jako malé modré tlačítko."""
    return (f'<a href="{html.escape(url)}" style="background:#1a73e8;color:#ffffff;text-decoration:none;'
            f'padding:4px 10px;border-radius:4px;font-size:13px;">{html.escape(text)}</a>')


def kc(number):
    """1050 -> '1 050 Kč' (mezera mezi tisíci, ať se číslo dobře čte)."""
    return f"{number:,} Kč".replace(",", " ")


def nice_date(r, prefix):
    """'po 12. 1. 6:15' z dep_date / back_date (prefix 'dep' nebo 'back')."""
    if prefix == "dep":
        d, day, time = r["dep_date"], r["day"], r["dep_time"]
    else:
        d, day, time = r["back_date"], r["back_day"], r["back_time"]
    text = f"{day} {int(d[8:10])}. {int(d[5:7])}."
    if time:
        text += f" {time}"
    return text


def card(r, is_hit):
    """Jedna karta (hit nebo deal) jako HTML tabulka – tabulky fungují ve všech poštovních programech.
    Vlevo: kam, kdy, odkazy. Vpravo: velká cena, obvyklá cena a sleva."""
    e = html.escape

    # --- vpravo: cena, obvyklá cena, sleva ---
    if is_hit:
        price = r["flights_total"]
        price_label = "tam + zpět"
        usual = None if r["usual"] is None else 2 * r["usual"]   # obvyklá cena tam + obvyklá zpět (odhad)
    else:
        price = r["price"]
        price_label = "jen tam"
        usual = r["usual"]
    if usual is not None and usual > price:
        discount = round((1 - price / usual) * 100)
        right = (f'<div style="font-size:24px;font-weight:bold;color:#d93025;">{kc(price)}</div>'
                 f'<div style="font-size:12px;color:#888;">{price_label}</div>'
                 f'<div style="font-size:13px;color:#888;">obvykle <s>{kc(usual)}</s></div>'
                 f'<div style="font-size:16px;font-weight:bold;color:#188038;">−{discount} %</div>')
    else:
        right = (f'<div style="font-size:24px;font-weight:bold;color:#d93025;">{kc(price)}</div>'
                 f'<div style="font-size:12px;color:#888;">{price_label}</div>'
                 f'<div style="font-size:12px;color:#888;">obvyklá cena<br>zatím neznámá</div>')

    # --- vlevo: nadpis ---
    if is_hit:
        badge = "🔥 HIT"
    elif r["extreme"]:
        badge = "🚨"
    else:
        badge = "✈️"
    title = f"{badge} <b style=\"font-size:16px;\">{e(r['destination_name'])}</b>"
    if r["country"]:
        title += f" <span style=\"color:#888;\">({e(r['country'])})</span>"
    if r.get("temp") is not None:
        title += f" · {r['temp_icon']} {round(r['temp'])} °C"
    if r["favorite"]:
        title += " · ⭐"
    if is_hit and r["weekend"]:
        title += " · 🗓️ víkend"
    if r.get("seen_before"):
        title += ' <span style="font-size:12px;color:#888;">· 🔁 už bylo</span>'
    # malým šedým písmem: kontinent a typ místa (Afrika · 🌊 moře · 🏜️ poušť)
    small = " · ".join(x for x in [r.get("continent"), r.get("place")] if x)
    if small:
        title += f'<br><span style="font-size:12px;color:#888;">{e(small)}</span>'

    # --- vlevo: řádky Tam / Zpět ---
    rows = [f"<b>Tam:</b> {nice_date(r, 'dep')} z {e(r['origin'])}"]
    if r["airline"]:
        rows[0] += f" · {e(r['airline'])}"
    if r["back_price"] is not None:
        rows[0] += f" · {kc(r['price'])}"
    rows[0] += " " + link(r["url"], "Koupit")
    if r["back_price"] is not None:
        rows.append(f"<b>Zpět:</b> {nice_date(r, 'back')} do {e(r['back_to'])} · {kc(r['back_price'])} "
                    + link(r["url_back"], "Koupit"))
        nights = f"{r['nights']} nocí"
        if r["nights"] == 1:
            nights = "1 noc"
        elif 2 <= r["nights"] <= 4:
            nights = f"{r['nights']} noci"
        rows.append(f'<span style="color:#888;">{nights}</span>')
    if is_hit and r["url_google"]:
        rows.append(f'<a href="{e(r["url_google"])}" style="font-size:12px;">porovnat na Google Flights</a>')

    left = f'<div style="margin-bottom:6px;">{title}</div>' + "".join(
        f'<div style="margin:4px 0;">{row}</div>' for row in rows)
    return ('<table width="100%" cellpadding="10" cellspacing="0" '
            'style="border:1px solid #ddd;border-radius:8px;margin:0 0 10px 0;border-collapse:separate;">'
            f'<tr><td valign="top">{left}</td>'
            f'<td valign="top" align="right" width="130" style="white-space:nowrap;">{right}</td></tr></table>')


def temperature_group(r):
    """Do které teplotní skupiny řádek patří: index v climate.CATEGORIES, bez teploty = poslední."""
    if r.get("temp") is None:
        return len(climate.CATEGORIES)
    for i, (name, low, high, sign) in enumerate(climate.CATEGORIES):
        if climate.in_range(r["temp"], low, high):
            return i
    return len(climate.CATEGORIES)


def group_title(i):
    if i == len(climate.CATEGORIES):
        return "❓ Teplota zatím neznámá"
    name, low, high, sign = climate.CATEGORIES[i]
    if low is None:
        return f"{sign} {name} (do {high} °C)"
    if high is None:
        return f"{sign} {name} ({low} °C a víc)"
    return f"{sign} {name} ({low}–{high} °C)"


def build_html(hits, deals, notices, best=None):
    best = best or []
    parts = ['<div style="font-family:Arial,sans-serif;font-size:14px;max-width:640px;">']
    for n in notices:
        parts.append(f'<p style="background:#fff3cd;padding:8px;">⚠️ {html.escape(n["text"])}</p>')
    # 🏆 nejlepší dealy nahoře – i když už přišly (🔁), ať je nepřehlédneš
    if best:
        parts.append('<h2 style="margin:20px 0 8px 0;border-bottom:2px solid #eee;">🏆 Nejlepší dealy teď</h2>')
        parts += [card(r, is_hit=False) for r in best]
    # destinace, která už je mezi hity, se mezi dealy neopakuje (1 karta na destinaci)
    hit_places = [r["destination"] for r in hits]
    deals = [r for r in deals if r["destination"] not in hit_places]
    # nové věci ve 3 částech: 🔥 hity, 💎 fakt dobré, 👍 slušné; v každé skupiny podle teploty
    sections = [
        ("🔥 Nové hity (tam + zpět)", hits, True),
        ("💎 Nové fakt dobré dealy", [r for r in deals if r["great"]], False),
        ("👍 Slušné slevy", [r for r in deals if not r["great"]], False),
    ]
    for title, rows, is_hit in sections:
        if not rows:
            continue
        parts.append(f'<h2 style="margin:28px 0 4px 0;border-bottom:2px solid #eee;">{title}</h2>')
        for i in range(len(climate.CATEGORIES) + 1):     # Horko, Teplo, Příjemně, Chladno, neznámá
            group = [r for r in rows if temperature_group(r) == i]
            if not group:
                continue
            parts.append(f'<h3 style="margin:14px 0 6px 0;color:#555;">{group_title(i)}</h3>')
            parts += [card(r, is_hit=is_hit) for r in group]
    parts.append('<p style="color:#888;font-size:12px;">🔥 HIT = levně tam i zpět · 💎 fakt dobrý deal · '
                 "👍 slušná sleva · 🚨 = sleva 90 %+.<br>Teplota = průměrné denní maximum v měsíci odletu. "
                 "Obvyklá cena u hitu = 2× obvyklá cena tam (odhad).<br>"
                 "Ceny jsou za letenky, bez cesty na letiště, a mohou se změnit – před koupí ověř.</p></div>")
    return "\n".join(parts)


def build_text(hits, deals, notices):
    """Obyčejný text pro poštovní programy bez HTML."""
    lines = [f"! {n['text']}" for n in notices]
    for r in hits:
        lines.append(f"HIT {r['destination_name']} {r['dep_date']}-{r['back_date']} celkem {r['flights_total']} Kč: "
                     f"tam {r['url']} | zpět {r['url_back']}")
    for r in deals:
        lines.append(f"{r['origin']} -> {r['destination_name']} {r['dep_date']} {r['price']} Kč: {r['url']}")
    return "\n".join(lines)


# ---------- odeslání ----------

def send_email(subject_text, html_body, text_body):
    load_dotenv()
    user = os.getenv("GMAIL_USER")
    password = os.getenv("GMAIL_APP_PASSWORD")
    to = os.getenv("EMAIL_TO") or user
    if not user or not password:
        raise RuntimeError("chybí GMAIL_USER nebo GMAIL_APP_PASSWORD v .env / Secrets")
    msg = EmailMessage()
    msg["Subject"] = subject_text
    msg["From"] = user
    if "," in to:
        # víc příjemců -> skrytá kopie (Bcc), ať nikdo nevidí cizí e-maily; "To" = odesílatel sám
        msg["To"] = user
        msg["Bcc"] = to
    else:
        msg["To"] = to
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as smtp:  # SSL = šifrované spojení
        smtp.login(user, password)
        smtp.send_message(msg)


def main():
    dry_run = "--dry-run" in sys.argv
    cfg = load_config()
    conn = db.connect(DB_PATH)
    now = datetime.now(timezone.utc)
    today = now.date().isoformat()
    only_extreme = "--only-extreme" in sys.argv
    hits, deals, notices = collect(conn, cfg, today, only_extreme=only_extreme)
    best = []
    if not only_extreme:
        best = best_deals(conn, cfg, today, hits)
        best_places = [r["destination"] for r in best]
        deals = [r for r in deals if r["destination"] not in best_places]   # už jsou nahoře v 🏆
    if not hits and not deals and not notices and not best:
        print("E-mail: nic nového -> neposílám")
        return
    subject_text = subject(hits, deals, notices, best)
    html_body = build_html(hits, deals, notices, best)
    print(f"E-mail: {subject_text}")
    if dry_run:
        PREVIEW_PATH.parent.mkdir(parents=True, exist_ok=True)
        PREVIEW_PATH.write_text(html_body, encoding="utf-8")
        print(f"Náhled: {PREVIEW_PATH} (nic neodesláno)")
        return
    try:
        send_email(subject_text, html_body, build_text(hits, best + deals, notices))
    except Exception as e:  # nevypisovat celou chybu – může obsahovat přihlašovací údaje
        print(f"E-mail: odeslání selhalo ({type(e).__name__}) -> zkusí se příště")
        sys.exit(1)
    mark_sent(conn, hits, deals + best, notices, now.isoformat(timespec="seconds"))
    print("E-mail: odesláno")
    conn.close()


if __name__ == "__main__":
    main()
