from hashlib import sha256
from pathlib import Path
import re

from lockean_lite.forward_ledger import EVENTS, LEDGER_PATH, build_ledger, load_ledger


def test_committed_forward_ledger_has_bounded_dates_and_no_private_strings():
    text = LEDGER_PATH.read_text(encoding="utf-8")
    ledger = load_ledger()
    dates = re.findall(r"\b(2026-[0-9]{2}-[0-9]{2})\b", text)
    compact_dates = re.findall(r"(?<![0-9a-f])(2026[0-9]{4})(?![0-9a-f])", text)
    assert dates and compact_dates
    assert all("2026-09-04" <= value <= "2026-10-19" for value in dates)
    assert all("20260904" <= value <= "20261019" for value in compact_dates)
    assert not re.search(
        r"(?i)(?:[a-z]:\\|\\\\users\\|https?://|\b(?:\d{1,3}\.){3}\d{1,3}\b"
        r"|\b[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}\b"
        r"|\b(?:api[_ -]?key|secret|token|password|account[_ -]?id|broker[_ -]?order[_ -]?id)\b"
        r"|\bsk-[a-z0-9_-]+|\b(?:PK|AK)[A-Z0-9]{16,}\b)", text,
    )
    manifest = {
        row["source_log_sha256"]: row["date"] for row in ledger["source_logs"]
    }
    assert len(manifest) == len(ledger["source_logs"]) == 34
    assert all(re.fullmatch(r"[a-f0-9]{64}", digest) for digest in manifest)
    dates = [day["date"] for day in ledger["days"]]
    assert dates == sorted(set(dates))
    assert len(dates) == 28
    for day in ledger["days"]:
        assert all(manifest[digest] == day["date"] for digest in day["source_log_sha256"])
        assert day["evaluated_cycles"] == day["approved_submissions"] + day["held"] + day["rejected"]
        assert day["cycle_attempts"] == day["evaluated_cycles"] + day["waiting"] + day["errors"]
    risk_day, = [day for day in ledger["days"] if day["session_label"] == "DAY15_RISK_ONLY"]
    assert risk_day["status"] == "risk_only" and risk_day["broker_day_pnl_usd"] == "-23.10"
    assert risk_day["evaluated_cycles"] == 0
    assert len(ledger["events"]) == 6
    for event in ledger["events"]:
        assert (event["status"], event["rule"]) in EVENTS.values()
        assert manifest[event["source_log_sha256"]] == event["date"]
        assert event["source_line"] > 0


def test_parser_opens_only_approved_filenames_and_projects_known_fields(tmp_path, monkeypatch):
    source = tmp_path / "lockean_lite_DAY27_20261019_100000.log"
    payload = (
        "API KEY: sk-private-example\n"
        "LOG: C:\\Users\\Person\\hidden.log order 11111111-1111-1111-1111-111111111111\n"
        "AUTONOMOUS CYCLE: SUBMITTED | paper_order_submitted\n"
        "DAY P&L: $-4.50\n"
    ).encode("utf-16")
    source.write_bytes(payload)
    for name in ("lockean_lite_DAY28_20261020_100000.log", "lockean_lite_20260903_100000.log",
                 "lockean_lite_20261019_100000.txt", "unknown.log"):
        (tmp_path / name).write_bytes(b"DO NOT OPEN")
    original = Path.read_bytes

    def read(path):
        assert path == source
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", read)
    ledger = build_ledger(tmp_path)
    day, = ledger["days"]
    assert day["broker_day_pnl_usd"] == "-4.50"
    assert day["all_in_net_pnl_usd"] is None
    assert day["approved_submissions"] == 1
    event, = ledger["events"]
    assert event["source_log_sha256"] == sha256(payload).hexdigest()
    assert event["source_line"] == 3
    assert "private-example" not in str(ledger) and "hidden.log" not in str(ledger)
