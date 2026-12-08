import json
from datetime import date, datetime, timezone
from pathlib import Path

import requests

from src.sources import serpapi_deals

# skutečná odpověď SerpApi z 23. 11. (jen dealy, bez search_metadata s klíčem)
FIXTURE = Path(__file__).parent / "fixtures" / "google_deals_prg.json"
FETCHED_AT = datetime(2026, 11, 23, 8, 0, tzinfo=timezone.utc)

# minimální config: 6 letišť, stop na 245 hledání
CFG = {"sources": {"serpapi": {
    "airports": ["PRG", "BTS", "KTW", "VIE", "WRO", "BER"],
    "days_ahead": 7,
    "hard_stop": 245,
}}}


def load_fixture():
    with open(FIXTURE, encoding="utf-8") as f:
        return json.load(f)


# ---------- převod odpovědi na Deal ----------

def test_parse_all_deals():
    deals = serpapi_deals.parse_deals(load_fixture(), FETCHED_AT)
    assert len(deals) == 30
    for d in deals:
        assert d.origin == "PRG"
        assert d.source == "serpapi"


def test_parse_first_deal():
    d = serpapi_deals.parse_deals(load_fixture(), FETCHED_AT)[0]
    assert d.destination == "GDN"
    assert d.dep_date == date(2026, 11, 28)
    assert d.price_czk == 709
    assert d.avg_price_czk == 2341
    assert d.discount_pct == 70
    assert d.airline == "Ryanair"
    assert d.booking_url.startswith("https://www.google.com/travel/flights")


def test_missing_discount_is_none():
    item = load_fixture()["deals"][0]
    del item["discount_percentage"]
    del item["average_price"]
    d = serpapi_deals.parse_deals({"deals": [item]}, FETCHED_AT)[0]
    assert d.discount_pct is None
    assert d.avg_price_czk is None


def test_bad_deal_is_skipped():
    data = load_fixture()
    del data["deals"][0]["arrival_airport_code"]  # první deal pokazíme
    deals = serpapi_deals.parse_deals(data, FETCHED_AT)
    assert len(deals) == 29  # vadný vynechán, zbytek zůstal


def test_no_deals_in_answer():
    assert serpapi_deals.parse_deals({}, FETCHED_AT) == []


# ---------- limit a chyby (internet nahrazený falešnými odpověďmi) ----------

class FakeResponse:
    """Napodobí odpověď z requests.get – umí jen .json()."""
    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


def fake_serpapi(monkeypatch, used, search_answer=None):
    """Místo internetu: účet vrátí 'used' hledání, hledání vrátí search_answer.
    Vrací seznam adres, na které se appka ptala (ať víme, kolik hledání proběhlo)."""
    calls = []

    def fake_get(url, params, timeout):
        calls.append(url)
        if url == serpapi_deals.ACCOUNT_URL:
            return FakeResponse({"this_month_usage": used})
        return FakeResponse(search_answer)

    # monkeypatch = dočasná náhrada jen po dobu testu, pak se vše vrátí
    monkeypatch.setenv("SERPAPI_KEY", "testovaci-klic")
    monkeypatch.setattr(serpapi_deals.requests, "get", fake_get)
    return calls


def test_limit_reached_skips_search(monkeypatch):
    calls = fake_serpapi(monkeypatch, used=245)
    assert serpapi_deals.fetch(CFG) == []
    assert calls == [serpapi_deals.ACCOUNT_URL]  # jen dotaz na účet, žádné hledání
    assert serpapi_deals.last_status == "limit"   # fetch.py podle toho pošle upozornění e-mailem


def test_limit_over_skips_search(monkeypatch):
    calls = fake_serpapi(monkeypatch, used=300)
    assert serpapi_deals.fetch(CFG) == []
    assert calls == [serpapi_deals.ACCOUNT_URL]


def test_only_remaining_searches_are_used(monkeypatch):
    calls = fake_serpapi(monkeypatch, used=243, search_answer=load_fixture())
    deals = serpapi_deals.fetch(CFG)
    assert serpapi_deals.last_status == "ok"
    searches = [url for url in calls if url == serpapi_deals.SEARCH_URL]
    assert len(searches) == 2  # zbývají 2 hledání -> jen 2 letiště ze 6
    assert len(deals) == 60    # 2 × 30 dealů z fixture


def test_error_from_serpapi_does_not_crash(monkeypatch):
    fake_serpapi(monkeypatch, used=10, search_answer={"error": "Your account has run out of searches."})
    assert serpapi_deals.fetch(CFG) == []


def test_no_internet_does_not_crash(monkeypatch):
    def broken_get(url, params, timeout):
        raise requests.ConnectionError("žádný internet")

    monkeypatch.setenv("SERPAPI_KEY", "testovaci-klic")
    monkeypatch.setattr(serpapi_deals.requests, "get", broken_get)
    assert serpapi_deals.fetch(CFG) == []


def test_missing_key_skips(monkeypatch):
    monkeypatch.setenv("SERPAPI_KEY", "")  # prázdný klíč = jako by chyběl
    monkeypatch.setattr(serpapi_deals, "load_dotenv", lambda: None)  # nenačítat skutečný .env
    assert serpapi_deals.fetch(CFG) == []
