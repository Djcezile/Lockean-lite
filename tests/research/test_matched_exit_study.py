from dataclasses import FrozenInstanceError, replace
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
import json

import pytest

from research.audit_baseline import Costs
from research.candidates import Candidate
from research.evaluator import extract_frozen_entries
from research.exit_policies import POLICIES
from research.inputs import synthetic_sessions
from research.matched_exit_study import PROMOTION_REJECTED, compare_policies, randomize_entries
from research.run_study import main

ROOT = Path(__file__).resolve().parents[2]
PUBLISHED = {
    "profitability_audit_summary.json": "be1526ffd0538c1f643c81894d47335db6dd1d7bac8925604435b7caa87ae8fa",
    "profitability_audit_summary.md": "2dcc09aadfc362d863a004b233a41e735b6d9d7771bbb893f0f88013c514dcb7",
}


def test_grid_has_exactly_twelve_immutable_policies_in_preregistered_order():
    assert tuple(policy.name for policy in POLICIES) == (
        "control_baseline", "fixed_tight_15_25", "fixed_balanced_20_35", "fixed_wide_30_50",
        "atr_vol_1x_2x", "atr_vol_15x_3x", "trail_early_5_3", "trail_trend_10_5",
        "time_scalp_3bar", "time_swing_12bar", "time_eod_hold", "regime_adaptive",
    )
    fixed = {
        "control_baseline": (25, 30, 6, (8, 4)), "fixed_tight_15_25": (15, 25, 6, None),
        "fixed_balanced_20_35": (20, 35, 8, None), "fixed_wide_30_50": (30, 50, 10, None),
        "trail_early_5_3": (25, None, 10, (5, 3)), "trail_trend_10_5": (25, None, 12, (10, 5)),
        "time_scalp_3bar": (25, 30, 3, None), "time_swing_12bar": (25, 40, 12, None),
        "time_eod_hold": (25, 40, None, None), "regime_adaptive": (15, 20, 4, None),
    }
    for policy in POLICIES:
        rule = policy.rule
        if policy.name in fixed:
            assert (rule.stop_pct, rule.target_pct, rule.hold_bars, rule.trailing) == fixed[policy.name]
    assert POLICIES[4].rule.thresholds(D(".10"), D(2)) == (5, 10)
    assert POLICIES[5].rule.thresholds(D(".10"), D(2)) == (D("7.5"), 15)
    trend = POLICIES[-1].for_regime("trend")
    assert (trend.stop_pct, trend.target_pct, trend.hold_bars, trend.trailing) == (25, None, 12, (8, 4))
    with pytest.raises(FrozenInstanceError):
        POLICIES[0].name = "changed"


def test_frozen_vertical_entry_is_prefix_invariant_and_records_both_quotes(monkeypatch):
    session, = synthetic_sessions(1)
    candidate = Candidate("Frozen test", "baseline_rule", "fixed")
    monkeypatch.setattr("research.evaluator.signal", lambda _, prefix: int(len(prefix) == 4))
    whole, = extract_frozen_entries(candidate, session)
    prefix, = extract_frozen_entries(candidate, replace(session, frames=session.frames[:5]))
    assert prefix == whole
    assert prefix.short_leg is not None
    assert len(prefix.quote_provenance) == 2
    assert all(prefix.signal_at < quote.available_at <= prefix.timestamp for quote in prefix.quote_provenance)
    assert prefix.entry_fill_price > prefix.entry_midpoint and prefix.entry_fees > 0
    frames = list(session.frames[:5])
    frames[-1] = replace(frames[-1], quotes=tuple(
        replace(quote, available_at=prefix.signal_at) if quote.contract == prefix.short_leg.contract else quote
        for quote in frames[-1].quotes
    ))
    assert extract_frozen_entries(candidate, replace(session, frames=tuple(frames))) == ()
    with pytest.raises(FrozenInstanceError):
        prefix.qty = 99


def test_matched_and_portfolio_use_the_same_openings_and_scope_drawdown(monkeypatch):
    session, = synthetic_sessions(1)
    candidate = Candidate("Frozen test", "baseline_rule", "fixed")
    monkeypatch.setattr("research.evaluator.signal", lambda _, prefix: int(4 <= len(prefix) <= 6))
    universe = extract_frozen_entries(candidate, session)
    assert len(universe) == 3
    comparisons = compare_policies(universe, (session,), costs=Costs(), capital=D(150))
    for row in comparisons.values():
        assert tuple(result.entry for result in row.matched) == universe
        assert row.portfolio.entry_ids == tuple(entry.entry_id for entry in universe)
        assert len(row.portfolio.taken) + len(row.portfolio.skipped) == len(universe)
        assert "max_drawdown_pct" not in row.matched_metrics
        assert "max_drawdown_pct" in row.portfolio.metrics
        assert row.portfolio.metrics["skipped_concurrency"] > 0
    small = compare_policies(universe, (session,), costs=Costs(), capital=D(1))
    assert all(row.portfolio.metrics["skipped_capital"] == len(universe) for row in small.values())
    assert all(row.portfolio.metrics["max_drawdown_pct"] == 0 for row in small.values())


def test_randomized_directions_keep_all_entry_opportunities(monkeypatch):
    session, = synthetic_sessions(1)
    candidate = Candidate("Frozen test", "baseline_rule", "fixed")
    monkeypatch.setattr("research.evaluator.signal", lambda _, prefix: int(4 <= len(prefix) <= 9))
    universe = extract_frozen_entries(candidate, session)
    randomized = randomize_entries(universe)
    assert randomized == randomize_entries(universe)
    assert [(entry.entry_id, entry.timestamp, entry.qty) for entry in randomized] == [
        (entry.entry_id, entry.timestamp, entry.qty) for entry in universe
    ]
    assert {entry.direction for entry in randomized} == {-1, 1}


def test_cli_writes_only_separate_synthetic_reports_and_is_reproducible(tmp_path):
    args = ["--matched-exit-study", "--output-dir", str(tmp_path), "--sessions", "8",
            "--train-size", "3", "--test-size", "2"]
    assert main(args) == 0
    path = tmp_path / "matched_exit_study.json"
    contents = path.read_bytes()
    assert (tmp_path / "matched_exit_study.md").exists()
    assert main(args) == 0 and path.read_bytes() == contents
    report = json.loads(contents)
    assert report["evidence"]["type"] == "SYNTHETIC_ONLY"
    assert report["promotion"] == PROMOTION_REJECTED
    assert len(report["policies"]) == 12
    assert report["randomized_direction"]["seed"] == 42
    assert report["entry_universe"]["ids_sha256"] == report["randomized_direction"]["ids_sha256"]
    seen = set()
    for fold in report["split"]["folds"]:
        assert max(fold["training"]) < min(fold["testing"]) < "2026-10-20"
        assert max(fold["testing"]) < "2026-10-20"
        assert not seen.intersection(fold["testing"])
        seen.update(fold["testing"])
    for row in report["policies"]:
        assert row["out_of_sample"]["matched"]["trades"] == report["entry_universe"]["out_of_sample_count"]
        assert row["randomized_out_of_sample"]["matched"]["trades"] == report["entry_universe"]["out_of_sample_count"]
        assert "drawdown" not in json.dumps(row["out_of_sample"]["matched"])
        size = len(report["entry_universe"]["out_of_sample_ids"])
        for cohort in ("out_of_sample", "randomized_out_of_sample"):
            portfolio = row[cohort]["portfolio"]
            skipped = {reason: [index for start, end in blocks for index in range(start, end)]
                       for reason, blocks in portfolio["skip_ranges"].items()}
            assert len(skipped["concurrency"]) == portfolio["skipped_concurrency"]
            assert len(skipped["capital"]) == portfolio["skipped_capital"]
            assert all(0 <= index < size for indexes in skipped.values() for index in indexes)
            assert not set(skipped["concurrency"]).intersection(skipped["capital"])
    for name, expected in PUBLISHED.items():
        assert sha256((ROOT / "research" / "reports" / name).read_bytes()).hexdigest() == expected
        assert not (tmp_path / name).exists()



def test_single_leg_has_provenance_without_a_short_leg(monkeypatch):
    session, = synthetic_sessions(1)
    monkeypatch.setattr("research.evaluator.signal", lambda _, prefix: int(len(prefix) == 4))
    entry, = extract_frozen_entries(Candidate("Single", "passive", "fixed", D(".30")), session)
    assert entry.short_leg is None and entry.long_leg.kind == "call"
    assert len(entry.quote_provenance) == 1 and entry.entry_fees == Costs().fee(1)
    assert entry.opposite_fill.short_leg is None and entry.opposite_fill.long_leg.kind == "put"


def test_costed_round_trip_and_time_policy_deadlines(monkeypatch):
    from research.audit_baseline import NY

    session, = synthetic_sessions(1)
    templates = session.frames[4].quotes
    session = replace(session, frames=tuple(replace(frame, quotes=tuple(
        replace(q, bid=q.mid - D(".01"), ask=q.mid + D(".01"), available_at=frame.at)
        for q in templates
    )) for frame in session.frames))
    monkeypatch.setattr("research.evaluator.signal", lambda _, prefix: int(len(prefix) == 4))
    entries = extract_frozen_entries(Candidate("Frozen test", "baseline_rule", "fixed"), session)
    runs = compare_policies(entries, (session,))
    baseline, = runs["control_baseline"].matched
    timed, = runs["time_scalp_3bar"].matched
    end, = runs["time_eod_hold"].matched
    assert baseline.offset == 6 and timed.offset == 3
    assert end.exit_at.astimezone(NY).strftime("%H:%M") == "15:55"
    assert baseline.net == D("-4.34")
    assert runs["control_baseline"].matched_metrics["transaction_cost_drag"] == 4.34
    assert runs["control_baseline"].portfolio.metrics["max_drawdown_dollars"] == 4.34


def test_stage_one_cannot_open_a_local_input_manifest(tmp_path, monkeypatch):
    from research import inputs

    def forbidden(*args):
        pytest.fail("Stage 1 must never open a local data manifest")

    monkeypatch.setattr(inputs, "load_approved_inputs", forbidden)
    with pytest.raises(SystemExit) as error:
        main(["--matched-exit-study", "--manifest", str(tmp_path / "study_manifest.json"),
              "--manifest-sha256", "a" * 64])
    assert error.value.code == 2


def test_existing_sequential_simulator_source_is_unchanged():
    from inspect import getsource
    from research.evaluator import simulate_day

    assert sha256(getsource(simulate_day).encode()).hexdigest() == (
        "9bb2e4c5ab133e4f654397133e1f3d3a4d540a874f85b4941807704c0180380c"
    )
