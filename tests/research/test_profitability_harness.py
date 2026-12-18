from datetime import date, timedelta
from decimal import Decimal as D
import json

import pytest

from research.audit_baseline import Costs, Quote, execution_cashflow
from research.evaluator import acceptance_gate, walk_forward
from research.run_study import main


def test_vertical_costs_use_both_legs_at_entry_and_exit():
    expires = date(2026, 9, 18)
    legs = (
        Quote("long", "call", expires, D(500), D("2.10"), D("2.20"), D(".50"), 20),
        Quote("short", "call", expires, D(501), D("1.40"), D("1.50"), D(".40"), 20),
    )
    midpoint = Costs(D(0), D(0), D(0), D(0))
    crossing = Costs(D(".5"), D(".10"), D(".02"), D(".03"))
    buy = execution_cashflow(legs, (1, -1), 1, crossing)
    sell = execution_cashflow(legs, (-1, 1), 1, crossing)
    assert execution_cashflow(legs, (1, -1), 1, midpoint) == D("-70")
    assert buy == D("-80.27")
    assert buy + sell == D("-20.54")


def test_walk_forward_embargo_and_oos_disjoint():
    dates = [date(2026, 9, 1) + timedelta(days=i) for i in range(20)]
    folds = walk_forward(dates, train_size=5, test_size=3, embargo=1)
    seen = set()
    for train, test in folds:
        assert max(train) + timedelta(days=1) < min(test)
        assert not seen.intersection(test)
        seen.update(test)
    assert len(folds) == 4


def test_promotion_gate_checks_numeric_boundaries_and_evidence():
    good = dict(net_profit=60, profit_factor=1.30, max_drawdown_pct=8, trades=30, expectancy=6)
    assert acceptance_gate(good, {"expectancy": 10})["numeric_pass"]
    assert not acceptance_gate(good, {"expectancy": 10})["eligible"]
    for field, value in (("net_profit", 0), ("profit_factor", 1.29), ("max_drawdown_pct", 8.01),
                         ("trades", 29), ("expectancy", 5.99)):
        assert not acceptance_gate({**good, field: value}, {"expectancy": 10})["numeric_pass"]
    assert not acceptance_gate(good, {"expectancy": 0})["numeric_pass"]


def test_cli_builds_the_two_reproducible_reports(tmp_path):
    args = ["--output-dir", str(tmp_path), "--sessions", "12", "--train-size", "5", "--test-size", "3"]
    assert main(args) == 0
    json_file = tmp_path / "profitability_audit_summary.json"
    first = json_file.read_bytes()
    assert main(args) == 0
    assert first == json_file.read_bytes()
    report = json.loads(first)
    assert len(report["strategies"]) == 7
    assert report["evidence"]["options_profitability"] == "UNKNOWN"
    assert all(not row["gate"]["eligible"] for row in report["strategies"])
    markdown = (tmp_path / "profitability_audit_summary.md").read_text(encoding="utf-8")
    assert "Week 4" in markdown and "Colossian" in markdown



def test_decision_prefix_and_exit_use_later_unchanged_contract_snapshot(monkeypatch):
    from dataclasses import replace
    from research import evaluator
    from research.candidates import Candidate
    from research.inputs import synthetic_sessions

    original, = synthetic_sessions(1)
    frames = list(original.frames)
    first = frames[0]
    selected = tuple(q for q in first.quotes if q.contract in {"call-0", "call-1"})
    assert tuple(q.contract for q in selected) == ("call-0", "call-1")
    # Change only the later ask. At the decision, the signal sees no quote or bar from this frame.
    frames[1] = replace(frames[1], quotes=tuple(
        replace(q, ask=q.ask + D(".15")) if q.contract == "call-0" else q for q in frames[1].quotes
    ))
    session = replace(original, frames=tuple(frames))
    observed = []

    def decisions(candidate, prefix):
        observed.append(prefix[-1].at)
        return int(len(prefix) == 1)

    monkeypatch.setattr(evaluator, "signal", decisions)
    monkeypatch.setattr(evaluator, "choose_contracts", lambda candidate, frame, direction: selected)
    cfg = evaluator.Simulation(stop_pct=D(1))
    trial = evaluator.simulate_day(Candidate("test", "orb", "fixed"), session, Costs(), cfg)
    trade, = trial.trades
    assert observed[0] == frames[0].at
    assert trade.signal_at == frames[0].at and trade.entry_at == frames[1].at
    assert trade.reason == "Stop loss" and trade.exit_at == frames[2].at
    assert trade.net == (
        execution_cashflow(frames[1].lookup(("call-0", "call-1")), (1, -1), 1, Costs())
        + execution_cashflow(frames[2].lookup(("call-0", "call-1")), (-1, 1), 1, Costs())
    )
    assert len(trial.marks) == len(frames)
    original_exit = frames[2]
    frames[2] = replace(frames[2], quotes=tuple(
        replace(q, available_at=frames[1].at) if q.contract == "call-1" else q for q in frames[2].quotes
    ))
    result = evaluator.simulate_day(Candidate("test", "orb", "fixed"),
                                    replace(session, frames=tuple(frames)), Costs(), cfg)
    assert result.trades[0].exit_at == frames[3].at
    frames[2] = replace(original_exit, quotes=tuple(q for q in original_exit.quotes if q.contract != "call-0"))
    with pytest.raises(ValueError, match="selected contract lacks"):
        evaluator.simulate_day(Candidate("test", "orb", "fixed"), replace(session, frames=tuple(frames)), Costs(), cfg)


def test_out_of_sample_variant_is_never_considered_for_training(monkeypatch):
    from collections import Counter
    from types import SimpleNamespace
    from research import evaluator
    from research.candidates import Candidate
    from research.inputs import synthetic_sessions

    sessions = synthetic_sessions(5)
    first_oos = sessions[-2].day
    candidates = tuple(Candidate("Auto-Regime", "auto_regime", key) for key in ("train-winner", "future-winner"))
    monkeypatch.setattr(evaluator, "GRID", candidates)
    accesses = []

    def replay(candidate, session, costs, config):
        accesses.append((candidate.variant, session.day))
        net = D(1 if candidate.variant == "train-winner" else 0)
        if session.day >= first_oos and candidate.variant == "future-winner":
            net = D(5000)
        trade = SimpleNamespace(net=net, gross_mid=net, crossing_and_fees=D(0), adverse_penalty=D(0),
                                horizon_mid=net, direction_move=D(0), mfe_pct=D(0), mae_pct=D(0),
                                regime="chop", reason="Time limit")
        return evaluator.DayResult((trade,), (net,), Counter())

    monkeypatch.setattr(evaluator, "simulate_day", replay)
    rows, _ = evaluator.evaluate(sessions, train_size=2, test_size=2, embargo=1)
    row, = rows
    assert row["folds"][0]["selected"] == "train-winner"
    assert ("future-winner", first_oos) not in accesses
    assert all(day != sessions[2].day for _, day in accesses)
    assert row["costed"]["out_of_sample"]["net_profit"] == 2


def test_passive_partial_and_crossed_remainder_charge_adverse_selection(monkeypatch):
    from collections import Counter
    from dataclasses import replace
    from research import evaluator
    from research.candidates import Candidate
    from research.inputs import synthetic_sessions

    session, = synthetic_sessions(1)
    frames = list(session.frames)
    position = 4
    q = Quote("test-call", "call", date(2026, 2, 1), D(510), D(".90"), D("1"), D(".20"), 2)
    for i in range(position, position + 6):
        frames[i] = replace(frames[i], quotes=(replace(q, available_at=frames[i].at),))
    entry = position + 1
    frames[entry] = replace(frames[entry], quotes=(replace(q, bid=D(".87"), ask=D(".92"), available_at=frames[entry].at),),
                            bar=replace(frames[entry].bar, close=frames[position].bar.close - 1))
    session = replace(session, frames=tuple(frames))
    monkeypatch.setattr(evaluator, "_fill_quantity", lambda *args: 1)
    actual = Counter()
    cfg = evaluator.Simulation(hold_bars=2)
    candidate = Candidate("Passive", "passive", "inside", D(".30"))
    trade, path, last = evaluator._passive(candidate, session, position, 1, q, Costs(), cfg, actual)
    assert trade.quantity == 1 and actual["passive_entry_partial"] == 1
    assert actual["passive_exit_crossed_remainder"] == 1
    assert trade.adverse_penalty == D(7) and trade.net == path[-1]
    assert trade.signal_at < trade.entry_at < trade.exit_at == frames[last].at


def test_rejects_protected_manifest_before_opening_any_listed_payload(tmp_path, monkeypatch):
    from hashlib import sha256
    from pathlib import Path
    from research.inputs import MANIFEST, load_approved_inputs
    manifest = tmp_path / "study_manifest.json"
    files = [{
        "date": date_string, "file": f"{date_string}.json", "sha256": "a" * 64,
    } for date_string in ("2026-10-19", "2026-10-20")]
    data = json.dumps({"schema": MANIFEST, "scope": "pre-rnd-offline", "sessions": files}).encode()
    manifest.write_bytes(data)
    opened = []
    read = Path.read_bytes

    def track_reader(path):
        opened.append(path.name)
        return read(path)

    monkeypatch.setattr(Path, "read_bytes", track_reader)
    with pytest.raises(ValueError, match="outside scope"):
        load_approved_inputs(manifest, sha256(data).hexdigest())
    assert opened == ["study_manifest.json"]


def test_pre_cutoff_manifest_and_underlier_proxy_have_distinct_evidence(tmp_path):
    from hashlib import sha256
    from research.inputs import MANIFEST, SCHEMA, load_approved_inputs, synthetic_sessions
    session, = synthetic_sessions(1)
    day = session.day.isoformat()
    payload = {
        "schema": SCHEMA, "date": day, "symbol": "SPY",
        "open_at": session.frames[0].start.isoformat(), "close_at": session.frames[-1].at.isoformat(),
        "bars": [
            {"start": frame.start.isoformat(), "end": frame.at.isoformat(), "available_at": frame.at.isoformat(),
             **{key: str(getattr(frame.bar, key)) for key in ("open", "high", "low", "close")},
             "volume": frame.bar.volume}
            for frame in session.frames
        ],
    }
    raw = json.dumps(payload).encode()
    source = tmp_path / f"{day}.json"
    source.write_bytes(raw)
    manifest = tmp_path / "study_manifest.json"
    metadata = json.dumps({"schema": MANIFEST, "scope": "pre-rnd-offline", "sessions": [
        {"date": day, "file": source.name, "sha256": sha256(raw).hexdigest()},
    ]}).encode()
    manifest.write_bytes(metadata)
    sessions, journal, evidence, digest = load_approved_inputs(manifest, sha256(metadata).hexdigest())
    assert evidence == "LOCAL_SPY_WITH_MODELED_OPTIONS" and digest == sha256(metadata).hexdigest()
    assert len(sessions) == 1 and sessions[0].frames[0].quotes and not journal
    source.write_bytes(raw + b" ")
    with pytest.raises(ValueError, match="preapproved digest"):
        load_approved_inputs(manifest, digest)



def test_later_frame_cannot_fill_using_a_quote_from_the_decision_time(monkeypatch):
    from dataclasses import replace
    from research import evaluator
    from research.candidates import Candidate
    from research.inputs import synthetic_sessions

    session, = synthetic_sessions(1)
    frames = list(session.frames)
    frames[1] = replace(frames[1], quotes=tuple(
        replace(q, available_at=frames[0].at)
        if q.contract == "call-0" else q for q in frames[1].quotes
    ))
    monkeypatch.setattr(evaluator, "signal", lambda candidate, prefix: int(len(prefix) == 1))
    result = evaluator.simulate_day(Candidate("test", "orb", "fixed"),
                                    replace(session, frames=tuple(frames)), Costs(), evaluator.Simulation())
    assert not result.trades
    assert result.counts["vertical_entry_stale_quote"] == 1


def test_passive_sale_charges_rising_option_only_on_passive_filled_quantity(monkeypatch):
    from collections import Counter
    from dataclasses import replace
    from research import evaluator
    from research.candidates import Candidate
    from research.inputs import synthetic_sessions

    session, = synthetic_sessions(1)
    frames = list(session.frames)
    post = 4
    entry, posted_exit, checked = post + 1, post + 3, post + 4
    template = Quote("test-call", "call", date(2026, 2, 1), D(510), D(".90"), D("1"), D(".20"), 2)
    for i in range(post, post + 6):
        frames[i] = replace(frames[i], quotes=(replace(template, available_at=frames[i].at),))
    entry_quote = replace(frames[entry].quotes[0], bid=D(".87"), ask=D(".92"))
    check_quote = replace(frames[checked].quotes[0], bid=D(".98"), ask=D("1.04"))
    frames[entry] = replace(frames[entry], quotes=(entry_quote,),
                            bar=replace(frames[entry].bar, close=frames[post].bar.close))
    frames[checked] = replace(frames[checked], quotes=(check_quote,),
                              bar=replace(frames[checked].bar, close=frames[posted_exit].bar.close + 1))
    monkeypatch.setattr(evaluator, "_fill_quantity", lambda seed, tag, *rest: 1 if tag.endswith(":exit") else 2)
    cfg = evaluator.Simulation(max_debit=D(200), hold_bars=2)
    trial = evaluator._passive(Candidate("Passive", "passive", "inside", D(".30")),
                               replace(session, frames=tuple(frames)), post, 1,
                               frames[post].quotes[0], Costs(), cfg, Counter())
    trade, _, _ = trial
    assert trade.quantity == 2
    assert trade.adverse_penalty == D("7.00")


def test_journal_report_keys_cannot_expose_free_text():
    from research.audit_baseline import summarize_journal

    timestamp = "2026-09-09T15:00:00+00:00"
    note = "private-fixture-note"
    rows = [
        {"kind": "decision", "status": note},
        {"kind": "trade", "trade": "opaque", "at": timestamp, "entry_at": timestamp,
         "closed_at": timestamp, "direction": note, "net_pnl": "-2", "exit_reason": note},
    ]
    report = summarize_journal(rows)
    assert note not in json.dumps(report)
    assert report["decisions"] == {"Other decision": 1}
    assert report["exit_reasons"] == {"Other recorded close": 1}
