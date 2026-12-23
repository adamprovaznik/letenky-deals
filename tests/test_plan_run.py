from datetime import datetime, timezone

from src import db, plan_run

CFG = {"schedule": {"full_from_hour_utc": 6, "min_hours_between_runs": 5}}


def at(text):
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


def test_first_run_of_day_is_full():
    conn = db.connect(":memory:")
    db.save_run(conn, "ryanair", "2026-12-23T05:00:00+00:00", 900, ok=True)   # před hodinou free
    assert plan_run.decide(conn, CFG, at("2026-12-23T06:20"))[0] == "full"


def test_before_full_hour_is_free_or_skip():
    conn = db.connect(":memory:")
    assert plan_run.decide(conn, CFG, at("2026-12-23T03:20"))[0] == "free"     # ještě nic neběželo
    db.save_run(conn, "ryanair", "2026-12-23T03:20:00+00:00", 900, ok=True)
    assert plan_run.decide(conn, CFG, at("2026-12-23T05:20"))[0] == "skip"     # 2 h od posledního


def test_serpapi_only_once_a_day():
    conn = db.connect(":memory:")
    db.save_run(conn, "serpapi", "2026-12-23T07:00:00+00:00", 0, ok=False)    # i neúspěšný se počítá
    db.save_run(conn, "ryanair", "2026-12-23T07:00:00+00:00", 900, ok=True)
    assert plan_run.decide(conn, CFG, at("2026-12-23T09:20"))[0] == "skip"     # 2,3 h -> nic
    assert plan_run.decide(conn, CFG, at("2026-12-23T12:20"))[0] == "free"     # 5,3 h -> jen Ryanair
    assert plan_run.decide(conn, CFG, at("2026-12-24T06:20"))[0] == "full"     # další den zase full


def test_main_writes_github_output(tmp_path, monkeypatch, capsys):
    out = tmp_path / "out.txt"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.setattr(plan_run, "DB_PATH", tmp_path / "deals.db")
    plan_run.main()
    assert out.read_text(encoding="utf-8").startswith("mode=")
    assert "Režim:" in capsys.readouterr().out
