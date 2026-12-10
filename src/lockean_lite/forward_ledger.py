"""Build the public ledger by projecting approved paper logs onto a fixed schema."""

import argparse
from collections import Counter
from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re


START = date(2026, 9, 4)
END = date(2026, 10, 19)
LEDGER_PATH = Path(__file__).with_name("data") / "verified_forward_ledger.json"
LOG_NAME = re.compile(r"lockean_lite_(?:(DAY[0-9]{1,2}(?:_RISK_ONLY)?)_)?([0-9]{8})_[0-9]{6}\.log")
TIMESTAMP = re.compile(r"^([0-9]{4}-[0-9]{2}-[0-9]{2})T\S+[ \t]+")
CYCLE = re.compile(r"AUTONOMOUS CYCLE:[ \t]*(SUBMITTED|NO_TRADE|REJECTED|ERROR|WAITING)(?:[ \t]*\|.*)?")
MONEY = re.compile(
    r"(DAY P&L|BROKER DAY P&L|NET EQUITY CHANGE|ALL-IN NET P&L):[ \t]*"
    r"(UNKNOWN|[-+]?\$[-+]?[0-9][0-9,]{0,10}\.[0-9]{2})"
)
# A fixed allowlist prevents unexpected log values from entering the public events.
EVENTS = {
    "AUTONOMOUS CYCLE: SUBMITTED | paper_order_submitted": ("SUBMITTED", "paper_order_submitted"),
    "AUTONOMOUS CYCLE: REJECTED | autonomous_contract_quantity_must_be_one": (
        "REJECTED", "autonomous_contract_quantity_must_be_one",
    ),
    "AUTONOMOUS CYCLE: REJECTED | entry_conflicts_with_pending_exit_order": (
        "REJECTED", "entry_conflicts_with_pending_exit_order",
    ),
    "AUTONOMOUS CYCLE: NO_TRADE | agent_declined_trade": ("HOLD", "agent_declined_trade"),
    "ENTRY AUTHORITY: DISABLED | risk_management_only": ("HOLD", "risk_management_only"),
    "AUTONOMOUS CYCLE: NO_TRADE | profit_first_trend_not_confirmed": (
        "HOLD", "profit_first_trend_not_confirmed",
    ),
}


def approved_sources(directory: Path):
    root = directory.resolve(strict=True)
    for path in sorted(root.iterdir(), key=lambda item: item.name):
        match = LOG_NAME.fullmatch(path.name)
        if match is None:
            continue
        label, date_token = match.groups()
        try:
            session_date = datetime.strptime(date_token, "%Y%m%d").date()
        except ValueError:
            continue
        if not START <= session_date <= END:
            continue
        if path.is_symlink() or not path.is_file() or path.resolve().parent != root:
            continue
        yield session_date, path, label


def _project_log(raw: bytes, session_date: date):
    encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    counts = Counter()
    money = {}
    events = {}
    active_date = session_date.isoformat()
    for line_number, line in enumerate(raw.decode(encoding).splitlines(), start=1):
        line = line.strip()
        timestamp = TIMESTAMP.match(line)
        if timestamp:
            active_date = timestamp[1]
            line = line[timestamp.end():]
        if active_date != session_date.isoformat():
            continue
        cycle = CYCLE.fullmatch(line)
        if cycle:
            counts[cycle[1]] += 1
        value = MONEY.fullmatch(line)
        if value:
            amount = value[2].replace("$", "").replace(",", "")
            money[value[1]] = None if amount == "UNKNOWN" else f"{Decimal(amount):.2f}"
        if line in EVENTS:
            events.setdefault(EVENTS[line], line_number)
    return counts, money, events


def build_ledger(directory: Path) -> dict:
    grouped = {}
    sources = []
    events = {}
    entries = sorted(approved_sources(directory), key=lambda entry: (entry[0], entry[1].name))
    for session_date, path, label in entries:
        raw = path.read_bytes()
        digest = sha256(raw).hexdigest()
        session = session_date.isoformat()
        counts, money, captured = _project_log(raw, session_date)
        sources.append({"file": path.name, "date": session, "source_log_sha256": digest})
        day = grouped.setdefault(session, {"labels": set(), "counts": Counter(), "sources": [], "money": {}})
        if label:
            day["labels"].add(label)
        day["counts"].update(counts)
        day["sources"].append(digest)
        day["money"].update(money)
        for (status, rule), line in captured.items():
            events.setdefault((status, rule), {
                "date": session, "status": status, "rule": rule,
                "source_log_sha256": digest, "source_line": line,
            })

    days = []
    for session, day in grouped.items():
        counts, amounts = day["counts"], day["money"]
        labels = sorted(day["labels"])
        basis = "BROKER DAY P&L" if "BROKER DAY P&L" in amounts else "DAY P&L"
        submitted = counts["SUBMITTED"]
        if any(label.endswith("_RISK_ONLY") for label in labels):
            status = "risk_only"
        elif submitted:
            status = "paper_entries_submitted"
        elif counts["NO_TRADE"] or counts["REJECTED"]:
            status = "no_entry_submissions_recorded"
        else:
            status = "no_completed_entry_cycles_recorded"
        days.append({
            "date": session,
            "session_label": " / ".join(labels) if labels else "Unnumbered",
            "status": status,
            "cycle_attempts": sum(counts.values()),
            "evaluated_cycles": submitted + counts["NO_TRADE"] + counts["REJECTED"],
            "approved_submissions": submitted,
            "held": counts["NO_TRADE"],
            "rejected": counts["REJECTED"],
            "waiting": counts["WAITING"],
            "errors": counts["ERROR"],
            "broker_day_pnl_usd": amounts.get(basis),
            "broker_day_pnl_basis": (
                ("session_summary" if basis == "BROKER DAY P&L" else "last_logged_snapshot")
                if basis in amounts else None
            ),
            "net_equity_change_usd": amounts.get("NET EQUITY CHANGE"),
            "all_in_net_pnl_usd": amounts.get("ALL-IN NET P&L"),
            "source_log_sha256": day["sources"],
        })
    return {
        "schema_version": 1,
        "period_start": START.isoformat(),
        "period_end": END.isoformat(),
        "source_logs": sources,
        "days": days,
        "events": sorted(events.values(), key=lambda event: (event["date"], event["source_line"])),
    }


def load_ledger() -> dict:
    return json.loads(LEDGER_PATH.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the approved pre-R&D paper ledger.")
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    ledger = build_ledger(args.source)
    if not ledger["days"]:
        parser.error("No approved paper logs found.")
    LEDGER_PATH.parent.mkdir(exist_ok=True)
    LEDGER_PATH.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
