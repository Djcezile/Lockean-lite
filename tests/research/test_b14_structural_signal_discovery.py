from datetime import date, timedelta
from decimal import Decimal
from hashlib import sha256

import json
from types import SimpleNamespace

import numpy as np
import pytest

from research.b14_structural_signal_discovery import (
    CUTOFF, Event, MarketDay, approximate_costs, apply_gate, check_window, compression_events,
    evaluate_matching, gap_event, grid, independent_momentum, load_approved, nr7_range,
    measurement_tape, opening_range_events, prior_vix_by_session, run_study, signal_tape, squeeze_ranges,
)


def day(closes, *, highs=None, lows=None, volume=None, opening=100):
    closes = np.asarray(closes, dtype=float)
    high = closes.copy() if highs is None else np.asarray(highs, dtype=float)
    low = closes.copy() if lows is None else np.asarray(lows, dtype=float)
    volume = np.ones(len(closes)) if volume is None else np.asarray(volume, dtype=float)
    return MarketDay(Decimal(str(opening)), closes, high, low, volume)


@pytest.mark.parametrize("length", [15, 30])
def test_opening_range_waits_for_causal_break_and_failed_breakout(length):
    closes = [99] * (length - 1) + [105, 106, 104]
    tape = day(closes)
    assert opening_range_events(tape, length, 20) == (Event(length + 1, 1), Event(length + 2, -1))
    assert opening_range_events(day(closes[:length]), length, 20) == (None, None)
    assert opening_range_events(day(closes + [1000]), length, 20) == opening_range_events(tape, length, 20)
    assert opening_range_events(tape, length, 3) == (None, Event(length + 2, -1))


def test_failed_breakout_inclusive_fifteen_bar_limit():
    first = [99, *([100] * 14), 101]
    assert opening_range_events(day(first + [101] * 14 + [100]), 15, 10)[1] == Event(31, -1)
    assert opening_range_events(day(first + [101] * 15 + [100]), 15, 10)[1] is None


def test_noon_bar_cannot_begin_opening_breakout():
    tape = day([100] * 149 + [101, 100])
    assert opening_range_events(tape, 15, 10) == (None, None)


def test_gap_buckets_and_prior_vix_ignore_same_date_and_unpaired_closes():
    d1, d2, d3 = (date(2025, 7, n) for n in (1, 2, 3))
    assert prior_vix_by_session((d1, d3), {d1: 17, d2: 22, d3: 33}) == {d3: 17}
    assert prior_vix_by_session((d1, d2, d3), {d1: 17, d3: 33}) == {d2: 17}
    assert gap_event(day([100] * 5, opening="100.25"), Decimal("100")) == ("moderate", Event(5, 1))
    assert gap_event(day([100] * 5, opening="99.40"), Decimal("100")) == ("moderate", Event(5, -1))
    assert gap_event(day([100] * 5, opening="100.61"), Decimal("100")) == ("large", Event(5, 1))
    assert gap_event(day([100] * 5), None) is None


def test_nr7_uses_just_the_supplied_completed_prior_ranges():
    wide, narrow = (110, 90), (101, 99)
    assert nr7_range([wide] * 6 + [narrow]) == narrow
    assert nr7_range([wide] * 5 + [narrow, wide]) is None
    assert nr7_range([wide] * 5 + [narrow]) is None


def test_compression_excludes_break_bar_and_uses_preceding_volume():
    closes = [100] * 60 + [102, 90]
    volumes = [2] * 60 + [3, 10000]
    tape = day(closes, volume=volumes)
    assert squeeze_ranges(tape)[0].tolist() == [100, 102]
    prior = np.zeros(2)
    assert compression_events(tape, (101, 99), prior) == (Event(61, 1), Event(61, 1))
    too_thin = day(closes, volume=[*volumes[:60], 2.99, 10000])
    assert compression_events(too_thin, (101, 99), prior)[1] is None


def test_no_prior_squeeze_reference_cannot_trigger_a_squeeze():
    tape = day([100] * 60 + [102], volume=[1] * 60 + [3])
    assert compression_events(tape, (101, 99), None) == (Event(61, 1), None)


def test_digest_mismatch_precedes_any_spy_parse(tmp_path):
    manifest = tmp_path / "study_manifest.json"
    vix = tmp_path / "pre-rnd-vix.json"
    manifest.write_bytes(b"not JSON")
    vix.write_bytes(b"other")
    with pytest.raises(ValueError, match="pre-rnd-vix.json digest mismatch"):
        load_approved(manifest, vix, spy_sha=sha256(b"not JSON").hexdigest())


def test_cutoff_and_sorting_are_strict():
    assert check_window((date(2024, 1, 3), date(2026, 10, 19)))
    for values in ((CUTOFF,), (date(2026, 10, 19), date(2024, 1, 3)), (date(2024, 1, 3),) * 2):
        with pytest.raises(ValueError, match="chronological"):
            check_window(values)


def test_independent_momentum_uses_fixed_clocks_and_non_overlapping_horizons():
    tape = day(np.arange(101, 491))
    assert [e.minute for e in independent_momentum(tape, 120)] == [5, 150, 270]
    assert all(e.direction == 1 for e in independent_momentum(tape, 120))
    assert [e.minute for e in independent_momentum(tape, "EOD")] == [5]


def test_random_derangements_preserve_strata_and_allow_thin_nonzero_pools():
    strata = [(0, 0)] * 30 + [(0, 1)] * 4 + [(1, 1)] * 5 + [(1, 2)]
    one, two = evaluate_matching(strata), evaluate_matching(strata)
    assert np.array_equal(one.targets, two.targets)
    for d, key in enumerate(strata[:-1]):
        assert d not in one.targets[:, d]
        assert all(strata[i] == key for i in one.targets[:, d])
    assert one.alternatives.tolist() == [29] * 30 + [3] * 4 + [4] * 5 + [0]
    assert (one.targets[:, -1] == -1).all()


def test_cost_reference_thresholds_and_net_drawdown():
    costs = approximate_costs(np.array([4.0, -2.0, -1.0]), np.array([100.0, 100.0, 100.0]))
    assert costs == pytest.approx({
        "equity_net_expectancy_bps": -2 / 3, "equity_net_expectancy_dollars_per_100_shares": -2 / 3,
        "after_1_50_reference_dollars": -7 / 6, "after_4_30_reference_dollars": -119 / 30,
        "max_net_drawdown_bps": 5, "max_net_drawdown_dollars_per_100_shares": 5,
    })


def test_registered_grid_and_both_period_gate_adjustment():
    assert len(set(grid())) == 88
    good = dict(trades=30, median_alternative_slots=25, excess_vs_random_bps=1.2,
                excess_vs_momentum_bps=1.1, equity_net_expectancy_bps=0.1, empirical_one_sided_p=.012)
    fail = dict(good, excess_vs_momentum_bps=0)
    rows = [dict(period_a=good.copy(), period_b=good.copy(), full=good.copy()),
            dict(period_a=good.copy(), period_b=fail, full={**good, "empirical_one_sided_p": None})]
    apply_gate(rows)
    assert rows[0]["period_a"]["fdr_adjusted_p"] == pytest.approx(.0144)
    assert rows[0]["gate"] == "QUALIFIED_FOR_INSTRUMENT_TEST"
    assert rows[1]["gate"] == "STOP_AND_REASSESS"


def test_full_minute_horizon_uses_only_later_extrema():
    tape = day([100] * 20 + [102] + [101] * 58 + [99, 100], highs=[100] * 19 + [400] + [102] + [101] * 58 + [99, 100])
    results, prices = measurement_tape([tape], 60, {20})
    assert prices[0, 20] == 100
    assert results[0, 20] == pytest.approx([-100, -100, 200, 100])


def test_loaded_vix_wrapper_rejects_protected_date_even_with_matching_test_digest(tmp_path, monkeypatch):
    manifest = tmp_path / "study_manifest.json"
    vix = tmp_path / "pre-rnd-vix.json"
    before = date(2026, 10, 19)
    manifest.write_bytes(b"synthetic SPY manifest")
    vix.write_text(json.dumps({
        "schema": "lockean.offline.vix-closes.v1",
        "closes": [{"date": str(before), "close": 17}, {"date": str(CUTOFF), "close": 18}],
    }), encoding="utf-8")
    monkeypatch.setattr("research.b14_structural_signal_discovery.load_historical_spy", lambda *_: (
        [SimpleNamespace(day=before, frames=())], {"_observed_spy_days": {before}},
    ))
    with pytest.raises(ValueError, match="pre-R&D"):
        load_approved(manifest, vix, spy_sha=sha256(manifest.read_bytes()).hexdigest(),
                      vix_sha=sha256(vix.read_bytes()).hexdigest())


def synthetic_full_session(day, opening):
    frames = []
    for minute in range(390):
        price = Decimal(str(opening + minute * .01))
        bar = SimpleNamespace(open=price, close=price, high=price, low=price, volume=100)
        frames.append(SimpleNamespace(bar=bar))
    return SimpleNamespace(day=day, frames=tuple(frames))


def test_signal_tape_does_not_bridge_missing_previous_full_close_or_read_future_day():
    dates = (date(2025, 6, 26), date(2025, 6, 27), date(2025, 6, 30))
    first, third = synthetic_full_session(dates[0], 100), synthetic_full_session(dates[2], 140)
    previous = {dates[2]: dates[1]}
    partial = signal_tape([first], [first], previous)
    extended = signal_tape([first, third], [first, third], previous)
    assert extended[dates[0]][1] == partial[dates[0]][1]
    assert extended[dates[2]][1].overnight_gap is None


def test_synthetic_study_keeps_periods_separate_and_scores_every_configuration():
    dates = [start + timedelta(days=i) for start in (date(2025, 5, 1), date(2025, 7, 1)) for i in range(30)]
    sessions = [synthetic_full_session(day, 100) for day in dates]
    rows, periods = run_study(sessions, sessions, dict(zip(dates[1:], dates)), dict.fromkeys(dates, 17))
    assert periods == {"period_a": 30, "period_b": 30}
    assert len(rows) == 88
    assert all(row["full"]["trades"] == row["period_a"]["trades"] + row["period_b"]["trades"] for row in rows)
    matched = [row["period_b"] for row in rows if row["period_b"]["empirical_one_sided_p"] is not None]
    assert matched
    assert all(item["median_alternative_slots"] == 29 and item["fdr_adjusted_p"] == 1 for item in matched)
