from datetime import date
from hashlib import sha256

import numpy as np
import pytest

from research.b13_1_underlying_signal_qualification import (
    bh_adjust, build_matching, forward_measure, verify_inputs, window_days,
)


def test_both_input_digests_are_required_before_payload_loading(tmp_path):
    spy = tmp_path / "study_manifest.json"
    vix = tmp_path / "pre-rnd-vix.json"
    spy.write_bytes(b"pinned spy")
    vix.write_bytes(b"pinned vix")
    spy_sha, vix_sha = (sha256(p.read_bytes()).hexdigest() for p in (spy, vix))
    verify_inputs(spy, vix, spy_sha, vix_sha)
    vix.write_bytes(b"modified")
    with pytest.raises(ValueError, match="digest"):
        verify_inputs(spy, vix, spy_sha, vix_sha)


def test_input_window_rejects_dates_at_or_after_protected_boundary():
    assert window_days((date(2024, 1, 3), date(2026, 10, 19))) == (date(2024, 1, 3), date(2026, 10, 19))
    with pytest.raises(ValueError, match="window"):
        window_days((date(2024, 1, 3), date(2026, 10, 20)))


@pytest.mark.parametrize(("side", "expected"), [
    (1, (100, 100, 300, 200)),
    (-1, (-100, -100, 200, 300)),
])
def test_signed_returns_and_excursions(side, expected):
    assert forward_measure(100, 101, [102, 103], [98, 99], side) == pytest.approx(expected)
    assert forward_measure(100, 102, [102], [101], 1)[3] == 0


def test_day_permutations_are_seeded_one_to_one_and_require_25_alternatives():
    strata = [(0, 1)] * 26 + [(1, 1)] * 25
    control = build_matching(strata, trials=50, seed=7)
    repeat = build_matching(strata, trials=50, seed=7)
    assert np.array_equal(control.targets, repeat.targets)
    assert control.alternatives.tolist() == [25] * 26 + [24] * 25
    assert np.all(control.targets[:, :26] != np.arange(26))
    assert np.all(np.sort(control.targets[:, :26], axis=1) == np.arange(26))
    assert np.all(control.targets[:, 26:] == -1)


def test_bh_adjustment_is_monotone_and_returns_original_order():
    assert bh_adjust([.04, .001, .03, .8, .002]) == pytest.approx([.05, .005, .05, .8, .005])
    assert bh_adjust([.05, 1, .05]) == pytest.approx([.075, 1, .075])



def test_moving_whole_day_schedule_preserves_nonoverlap_and_exact_times():
    from research.b13_1_underlying_signal_qualification import Config, HorizonData, select_trades

    data = HorizonData((14, 29, 44), (44, 59, 74), np.zeros((26, 3, 4)))
    direction = np.ones((26, 3, 4), dtype=np.int8)
    strength = np.full((26, 3), 30)
    signals = select_trades(Config("breakout", 25, 22, 30), data, direction, strength, [19] * 26)
    assert [(slot, side) for day, slot, side in signals if day == 0] == [(0, 1), (2, 1)]
    match = build_matching([(0, 1)] * 26, trials=5)
    for assignment in match.targets:
        schedules = {}
        for day, slot, _ in signals:
            schedules.setdefault(assignment[day], []).append((data.entry[slot], data.exit[slot]))
        assert len(schedules) == 26
        assert all(intervals == [(14, 44), (44, 74)] for intervals in schedules.values())


def test_inadequate_matching_preserves_signal_metrics_but_withholds_inference():
    from research.b13_1_underlying_signal_qualification import HorizonData, summarize

    observations = np.ones((25, 2, 4))
    observations[..., 1] = 10
    horizon = HorizonData((14, 44), (44, 74), observations)
    controls = build_matching([(0, 0)] * 25, trials=10)
    trades = [(day, slot, 1) for day in range(25) for slot in range(2)]
    draws = np.tile(np.arange(25), (100, 1))
    metrics = summarize(trades, horizon, np.ones((25, 2)), controls, draws)
    assert metrics["trades"] == 50
    assert metrics["mean_signed_dollars_per_100_shares"] == 10
    assert metrics["median_alternative_slots"] == metrics["min_alternative_slots"] == 24
    assert metrics["matching_status"] == "INSUFFICIENT_ALTERNATIVES"
    assert metrics["empirical_one_sided_p"] is None


def test_gate_checks_both_periods_and_keeps_missing_tests_in_family():
    from research.b13_1_underlying_signal_qualification import apply_decision_gate

    valid = {"trades": 40, "min_alternative_slots": 25, "excess_vs_random_bps": 1,
             "empirical_one_sided_p": .01, "fdr_adjusted_p": None}
    stable = {name: valid.copy() for name in ("period_a", "period_b", "full")}
    unstable = {name: valid.copy() for name in ("period_a", "period_b", "full")}
    unstable["period_b"].update(excess_vs_random_bps=-1)
    unstable["full"].update(empirical_one_sided_p=None)
    apply_decision_gate([stable, unstable])
    assert stable["gate"] == "PASS_TO_B13_2"
    assert stable["period_a"]["fdr_adjusted_p"] == pytest.approx(.012)
    assert unstable["gate"] == "REASSESS_SIGNAL_FAMILY"
    assert unstable["full"]["fdr_adjusted_p"] is None
