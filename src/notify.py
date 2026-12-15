"""Krok 6: denní e-mail se souhrnem nových (nebo zlevněných) dealů a 🔥 hitů.

Každý deal/hit přijde jen jednou; znovu jen když zlevní. Když není nic nového, e-mail neodejde.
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
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

from dotenv import load_dotenv

from src import db, web_data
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


def collect(conn, cfg, today, only_extreme=False):
    """Vrátí (hity, dealy, upozornění) k odeslání – jen nové nebo zlevněné.
    only_extreme=True (běhy přes den): jen nové 🚨 dealy, hity a upozornění počkají na ranní e-mail."""
    deals = [r for r in web_data.deal_rows(conn, cfg, today) if is_new(conn, deal_key(r), r["price"])]
    if only_extreme:
        return [], [r for r in deals if r["extreme"]][:MAX_DEALS], []
    hits = [r for r in web_data.hit_rows(conn, cfg, today) if is_new(conn, hit_key(r), r["total"])]
    # 🚨 extrémní první, pak podle skóre (deal_rows už je podle skóre)
    deals.sort(key=lambda r: not r["extreme"])
    notices = [dict(n) for n in conn.execute(
        "SELECT kind, period, text FROM notices WHERE sent_at IS NULL ORDER BY created_at")]
    return hits, deals[:MAX_DEALS], notices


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

def subject(hits, deals, notices):
    parts = []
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
    if notices and not parts:
        parts.append("upozornění")
    return "✈️ Letenky Deals: " + ", ".join(parts)


def link(url, text):
    return f'<a href="{html.escape(url)}">{html.escape(text)}</a>'


def deal_line(r):
    """Jeden řádek dealu jako HTML."""
    e = html.escape
    line = f"{r['icon']} <b>{e(r['origin'])} → {e(r['destination_name'])}</b> ({e(r['country'])})"
    if r.get("temp") is not None:
        line += f" {r['temp_icon']} {round(r['temp'])} °C"
    line += f" · {r['day']} {r['dep_date']} {e(r['dep_time'])} · <b>{r['price']} Kč</b>"
    if r["discount"] is not None:
        line += f" (obvykle {r['usual']} Kč, −{r['discount']} %)"
    if r["transfer"]:
        line += f" · +{r['transfer']} Kč cesta na {e(r['origin'])}"
    line += f" · {e(r['airline'])} · {link(r['url'], 'Koupit')}"
    if r["back_price"] is not None:
        line += (f"<br>&nbsp;&nbsp;&nbsp;zpět {r['back_date']} do {e(r['back_to'])} {r['back_price']} Kč"
                 f" · letenky celkem <b>{r['flights_total']} Kč</b> · {link(r['url_back'], 'Koupit zpět')}")
    return line


def hit_line(r):
    e = html.escape
    weekend = " 🗓️" if r["weekend"] else ""
    line = (f"🔥{weekend} <b>{e(r['destination_name'])}</b> ({e(r['country'])}) · "
            f"{r['dep_date']} – {r['back_date']} (nocí: {r['nights']}) · "
            f'<span style="font-size:18px;font-weight:bold;color:#d93025;">{r["flights_total"]} Kč</span>')
    if r.get("temp") is not None:
        line += f" · {r['temp_icon']} {round(r['temp'])} °C"
    if r["trip_discount"] is not None:
        line += f" (−{r['trip_discount']} %)"
    line += (f"<br>&nbsp;&nbsp;&nbsp;tam {e(r['origin'])} {r['price']} Kč {link(r['url'], 'Koupit')}"
             f" · zpět do {e(r['back_to'])} {r['back_price']} Kč {link(r['url_back'], 'Koupit')}")
    if r["url_google"]:
        line += " · " + link(r["url_google"], "Google Flights")
    return line


def build_html(hits, deals, notices):
    parts = ['<div style="font-family: Arial, sans-serif; font-size: 14px;">']
    for n in notices:
        parts.append(f'<p style="background:#fff3cd;padding:8px;">⚠️ {html.escape(n["text"])}</p>')
    if hits:
        parts.append("<h2>🔥 Hity (tam + zpět)</h2>")
        parts += [f"<p>{hit_line(r)}</p>" for r in hits]
    if deals:
        parts.append("<h2>✈️ Nové dealy</h2>")
        parts += [f"<p>{deal_line(r)}</p>" for r in deals]
    parts.append('<p style="color:#888;font-size:12px;">Ceny se mohou změnit – před koupí ověř. '
                 "Ceny jsou za letenky, bez cesty na letiště.</p></div>")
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
    hits, deals, notices = collect(conn, cfg, now.date().isoformat(), only_extreme="--only-extreme" in sys.argv)
    if not hits and not deals and not notices:
        print("E-mail: nic nového -> neposílám")
        return
    subject_text = subject(hits, deals, notices)
    html_body = build_html(hits, deals, notices)
    print(f"E-mail: {subject_text}")
    if dry_run:
        PREVIEW_PATH.parent.mkdir(parents=True, exist_ok=True)
        PREVIEW_PATH.write_text(html_body, encoding="utf-8")
        print(f"Náhled: {PREVIEW_PATH} (nic neodesláno)")
        return
    try:
        send_email(subject_text, html_body, build_text(hits, deals, notices))
    except Exception as e:  # nevypisovat celou chybu – může obsahovat přihlašovací údaje
        print(f"E-mail: odeslání selhalo ({type(e).__name__}) -> zkusí se příště")
        sys.exit(1)
    mark_sent(conn, hits, deals, notices, now.isoformat(timespec="seconds"))
    print("E-mail: odesláno")
    conn.close()


if __name__ == "__main__":
    main()
