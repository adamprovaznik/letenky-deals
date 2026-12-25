from src import db, notify
from tests.test_returns import CFG, RUN1, TODAY, back, google_deal, setup


def test_new_deal_and_hit_are_collected_once():
    conn = setup([google_deal()])
    back("PRG", 2, 450, conn=conn)
    hits, deals, notices = notify.collect(conn, CFG, TODAY)
    assert len(hits) == 1 and len(deals) == 1 and notices == []
    notify.mark_sent(conn, hits, deals, notices, RUN1.isoformat())
    assert notify.collect(conn, CFG, TODAY) == ([], [], [])   # podruhé nic


def test_cheaper_deal_is_sent_again():
    conn = setup([google_deal()])
    hits, deals, notices = notify.collect(conn, CFG, TODAY)
    notify.mark_sent(conn, hits, deals, notices, RUN1.isoformat())
    conn.execute("UPDATE deals SET price_czk = 500")             # zlevnil
    assert len(notify.collect(conn, CFG, TODAY)[1]) == 1
    conn.execute("UPDATE deals SET price_czk = 650")             # zdražil -> ne
    assert notify.collect(conn, CFG, TODAY)[1] == []


def test_notice_once_per_period():
    conn = setup([])
    db.add_notice(conn, "serpapi_limit", "2026-11", "SerpApi došlo", RUN1.isoformat())
    db.add_notice(conn, "serpapi_limit", "2026-11", "SerpApi došlo", RUN1.isoformat())  # podruhé nic
    hits, deals, notices = notify.collect(conn, CFG, TODAY)
    assert len(notices) == 1
    notify.mark_sent(conn, hits, deals, notices, RUN1.isoformat())
    assert notify.collect(conn, CFG, TODAY)[2] == []


def test_email_content():
    conn = setup([google_deal(destination_name="Barcelona", country="Spain")])
    back("PRG", 2, 450, conn=conn)
    hits, deals, notices = notify.collect(conn, CFG, TODAY)
    body = notify.build_html(hits, deals, notices)
    assert "Barcelona" in body and "1 050 Kč" in body
    assert "https://www.ryanair.com/" in body                    # odkaz na cestu zpět
    assert notify.subject(hits, deals, notices) == "✈️ Letenky Deals: 🔥 1 hit"   # deal = stejný let jako hit -> jen 1×


def test_extreme_first_and_in_subject():
    conn = setup([google_deal(), google_deal(destination="AGP", price_czk=200, avg_price_czk=3000)])
    hits, deals, notices = notify.collect(conn, CFG, TODAY)
    assert deals[0]["extreme"]                                    # −93 % první
    assert notify.subject(hits, deals, notices).startswith("✈️ Letenky Deals: 🚨 1× sleva 90 %+")


def test_only_extreme_during_day():
    # 1 obyčejný deal (−70 %) a 1 extrémní (−93 %); přes den se pošle jen ten extrémní
    conn = setup([google_deal(), google_deal(destination="AGP", price_czk=200, avg_price_czk=3000)])
    hits, deals, notices = notify.collect(conn, CFG, TODAY, only_extreme=True)
    assert hits == [] and notices == []
    assert [r["destination"] for r in deals] == ["AGP"]
    notify.mark_sent(conn, hits, deals, notices, RUN1.isoformat())
    assert notify.collect(conn, CFG, TODAY, only_extreme=True)[1] == []      # podruhé nic
    morning = notify.collect(conn, CFG, TODAY)[1]                               # ráno zbytek
    assert [r["destination"] for r in morning] == ["BCN"]


def test_only_extreme_nothing_to_send():
    conn = setup([google_deal()])                                  # jen −70 % -> přes den nic
    assert notify.collect(conn, CFG, TODAY, only_extreme=True) == ([], [], [])


def test_send_email_without_password_fails(monkeypatch):
    monkeypatch.setattr(notify, "load_dotenv", lambda: None)
    monkeypatch.delenv("GMAIL_USER", raising=False)
    monkeypatch.delenv("GMAIL_APP_PASSWORD", raising=False)
    try:
        notify.send_email("x", "<p>x</p>", "x")
        assert False, "mělo selhat"
    except RuntimeError as e:
        assert "GMAIL" in str(e)


def test_send_email_uses_ssl(monkeypatch):
    sent = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            sent["server"] = (host, port)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def login(self, user, password):
            sent["login"] = user

        def send_message(self, msg):
            sent["to"] = msg["To"]
            if msg["Bcc"]:
                sent["bcc"] = msg["Bcc"]

    monkeypatch.setattr(notify, "load_dotenv", lambda: None)
    monkeypatch.setattr(notify.smtplib, "SMTP_SSL", FakeSMTP)
    monkeypatch.setenv("GMAIL_USER", "ja@gmail.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "heslo")
    monkeypatch.delenv("EMAIL_TO", raising=False)
    notify.send_email("Předmět", "<p>x</p>", "x")
    assert sent == {"server": ("smtp.gmail.com", 465), "login": "ja@gmail.com", "to": "ja@gmail.com"}


def test_send_email_more_recipients_hidden(monkeypatch):
    sent = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def login(self, user, password):
            pass

        def send_message(self, msg):
            sent["to"] = msg["To"]
            sent["bcc"] = msg["Bcc"]

    monkeypatch.setattr(notify, "load_dotenv", lambda: None)
    monkeypatch.setattr(notify.smtplib, "SMTP_SSL", FakeSMTP)
    monkeypatch.setenv("GMAIL_USER", "bot@gmail.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "heslo")
    monkeypatch.setenv("EMAIL_TO", "a@x.cz, b@y.cz")
    notify.send_email("Předmět", "<p>x</p>", "x")
    # příjemci jsou ve skryté kopii, v "To" je jen odesílatel
    assert sent == {"to": "bot@gmail.com", "bcc": "a@x.cz, b@y.cz"}


def test_email_shows_temperature():
    conn = setup([google_deal()])
    db.save_climate(conn, "BCN", {11: 17.4})
    hits, deals, notices = notify.collect(conn, CFG, TODAY)
    html_text = notify.build_html(hits, deals, notices)
    assert "🌤️ 17 °C" in html_text


def test_email_grouped_by_temperature_with_usual_price():
    conn = setup([google_deal(), google_deal(destination="AGP", destination_name="Málaga")])
    db.save_climate(conn, "BCN", {11: 17.4})   # Příjemně
    db.save_climate(conn, "AGP", {11: 24.0})   # Horko
    hits, deals, notices = notify.collect(conn, CFG, TODAY)
    html_text = notify.build_html(hits, deals, notices)
    # Horko je v e-mailu před Příjemně a Málaga je ve skupině Horko
    assert html_text.index("🏖️ Horko") < html_text.index("Málaga") < html_text.index("🌤️ Příjemně")
    assert "obvykle <s>" in html_text and "−" in html_text   # obvyklá cena a sleva


def test_email_unknown_usual_price():
    conn = setup([google_deal()])
    hits, deals, notices = notify.collect(conn, CFG, TODAY)
    deals[0]["usual"] = None                     # obvyklou cenu zatím neznáme
    assert "obvyklá cena<br>zatím neznámá" in notify.build_html([], deals, [])


def test_rule1_one_deal_per_destination():
    from datetime import date
    conn = setup([google_deal(), google_deal(dep_date=date(2026, 11, 29), price_czk=550)])
    hits, deals, notices = notify.collect(conn, CFG, TODAY)
    assert [r["price"] for r in deals] == [550]                   # jen nejlevnější do BCN


def test_rule2_same_destination_again_only_when_10_pct_cheaper():
    from datetime import date
    conn = setup([google_deal()])                                 # BCN za 600 Kč
    hits, deals, notices = notify.collect(conn, CFG, TODAY)
    notify.mark_sent(conn, hits, deals, notices, RUN1.isoformat())
    db.save_deals(conn, [google_deal(dep_date=date(2026, 11, 29), price_czk=570)], CFG)   # jen −5 %
    assert notify.collect(conn, CFG, TODAY)[1] == []
    db.save_deals(conn, [google_deal(dep_date=date(2026, 11, 30), price_czk=500)], CFG)   # −17 %
    assert [r["price"] for r in notify.collect(conn, CFG, TODAY)[1]] == [500]


def test_best_deals_repeat_even_when_already_sent():
    conn = setup([google_deal()])
    hits, deals, notices = notify.collect(conn, CFG, TODAY)
    notify.mark_sent(conn, [], deals, notices, RUN1.isoformat())   # BCN už přišel
    best = notify.best_deals(conn, CFG, TODAY, [])
    assert [r["destination"] for r in best] == ["BCN"] and best[0]["seen_before"]
    html_text = notify.build_html([], [], [], best)
    assert "🏆 Nejlepší dealy teď" in html_text and "🔁 už bylo" in html_text
    assert notify.subject([], [], [], best) == "✈️ Letenky Deals: 🏆 top 1"


def test_best_deals_skip_hit_destinations():
    conn = setup([google_deal()])
    back("PRG", 2, 450, conn=conn)
    hits = notify.collect(conn, CFG, TODAY)[0]
    assert hits and notify.best_deals(conn, CFG, TODAY, hits) == []   # BCN je hit -> ne 2×


def test_best_deals_always_one_hot():
    conn = setup([google_deal(), google_deal(destination="AGP", destination_name="Málaga", price_czk=700),
                  google_deal(destination="HRG", destination_name="Hurghada", price_czk=900)])
    db.save_climate(conn, "BCN", {11: 15.0})
    db.save_climate(conn, "AGP", {11: 20.0})                     # teplo
    db.save_climate(conn, "HRG", {11: 27.0})                     # horko, ale nejhorší skóre
    cfg = dict(CFG, email=dict(CFG["email"], best_count=2))
    best = [r["destination"] for r in notify.best_deals(conn, cfg, TODAY, [])]
    assert best == ["BCN", "HRG"]                                # poslední místo dostane horko
    db.save_climate(conn, "BCN", {11: 25.0})                     # horko je už mezi nejlepšími
    assert [r["destination"] for r in notify.best_deals(conn, cfg, TODAY, [])] == ["BCN", "AGP"]


def test_best_deals_warm_when_no_hot():
    conn = setup([google_deal(), google_deal(destination="AGP", destination_name="Málaga", price_czk=900)])
    db.save_climate(conn, "BCN", {11: 15.0})
    db.save_climate(conn, "AGP", {11: 20.0})                     # horko není -> aspoň teplo
    cfg = dict(CFG, email=dict(CFG["email"], best_count=1))
    assert [r["destination"] for r in notify.best_deals(conn, cfg, TODAY, [])] == ["AGP"]
