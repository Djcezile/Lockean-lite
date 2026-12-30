from dataclasses import replace
from decimal import Decimal

from research.inputs import synthetic_sessions
from research.edge_discovery_sweep import Config, Trade, score, sweep, synthetic_vix

D = Decimal


def test_friction_and_sample_floor():
    trades = [Trade(D("1"), D("1.20"), 2)] * 29
    result = score([trades], D(10000))
    assert result["gross_pnl"] == 1160
    assert result["slippage"] == 232
    assert result["fees"] == 17.4
    assert result["net_pnl"] == 910.6
    assert result["sample_status"] == "INSUFFICIENT_SAMPLE"
    assert score([trades + trades[:1]], D(10000))["sample_status"] == "EXPLORATORY"


def test_sweep_deterministic_and_both_sizes_are_scored():
    sessions = synthetic_sessions(12)
    vix = synthetic_vix(sessions)
    baseline = Config(adx_min=20, vix_max=28, rsi_low=40, rsi_high=85, dte=7,
                      target=25, stop=20, cutoff="15:55", sizing="static")
    configs = [baseline, replace(baseline, sizing="b11")]
    first = sweep(sessions, vix, configs)
    assert first == sweep(sessions, vix, list(reversed(configs)))
    assert {row["config"]["sizing"] for row in first} == {"static", "b11"}
    assert any(row["trades"] for row in first)
    for row in first:
        assert round(row["gross_pnl"] - row["slippage"] - row["fees"], 2) == row["net_pnl"]



def test_local_vix_uses_prior_close_and_rejects_protected_dates(tmp_path):
    from hashlib import sha256
    import json
    import pytest

    from research.edge_discovery_sweep import approved_vix

    session = synthetic_sessions(1)[0]
    path = tmp_path / "pre-rnd-vix.json"

    def read(rows):
        raw = json.dumps({"schema": "lockean.offline.vix-closes.v1", "closes": rows}).encode()
        path.write_bytes(raw)
        return approved_vix(path, sha256(raw).hexdigest(), [session])

    prior = {"date": "2026-01-02", "close": "19"}
    same_day = {"date": session.day.isoformat(), "close": "29"}
    assert read([prior, same_day])[session.day] == D(19)
    evidence = {}
    assert approved_vix(path, sha256(path.read_bytes()).hexdigest(), [session],
                        allow_initial_missing=True, evidence=evidence, observed_spy_days={session.day}) == {}
    assert evidence["vix_dates_without_spy_excluded"] == ["2026-01-02"]
    with pytest.raises(ValueError, match="pre-R&D"):
        read([prior, {"date": "2026-10-20", "close": "22"}])


def test_grid_has_matched_sizing_and_approved_dimensions():
    from research.edge_discovery_sweep import parameter_grid

    grid = parameter_grid()
    assert len(grid) == len(set(grid)) == 1944
    assert {config.dte for config in grid} == {1, 3, 7}
    assert {replace(config, sizing="static") for config in grid} == {
        config for config in grid if config.sizing == "static"
    }



def test_next_bar_gap_prices_the_strike_fixed_at_signal_close():
    from research.edge_discovery_sweep import _signal_strike, _vertical_marks

    frames = synthetic_sessions(1)[0].frames[:2]
    flat, gap = [500, 500], [500, 505]
    strike = _signal_strike(flat, 1)
    assert _signal_strike(gap, 1) == strike
    assert _vertical_marks(frames, gap, strike, 1, 3, D(19))[1] > _vertical_marks(frames, flat, strike, 1, 3, D(19))[1]



def test_founder_wrapper_uses_bar_end_and_skips_incomplete_sessions(tmp_path):
    from datetime import date, timedelta
    from hashlib import sha256
    import json

    from research.edge_discovery_sweep import load_historical_spy
    from research.audit_baseline import NY
    from datetime import datetime

    opening = datetime(2024, 1, 3, 9, 30, tzinfo=NY)
    bars = [
        {"timestamp": (opening + timedelta(minutes=i)).isoformat(),
         "open": 470, "high": 471, "low": 469, "close": 470, "volume": 100}
        for i in range(390)
    ]
    bars.append({**bars[0], "timestamp": (opening + timedelta(days=1)).isoformat()})
    path = tmp_path / "study_manifest.json"
    raw = json.dumps({"symbol": "SPY", "timeframe": "1Min", "start_date": "2024-01-01",
                      "end_date": "2026-10-19", "bars": bars, "bar_count": 391}).encode()
    path.write_bytes(raw)
    sessions, evidence = load_historical_spy(path, sha256(raw).hexdigest())
    assert len(sessions) == 1
    assert evidence["incomplete_sessions_excluded"] == ["2024-01-04"]
    assert sessions[0].frames[0].at == opening + timedelta(minutes=1)
    assert sessions[0].day == date(2024, 1, 3)
