from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from lockean_lite.backtest_runner import BacktestConfig, run_backtest
from lockean_lite.market_evidence import MarketBar


D = Decimal


def bars(*prices):
    start = datetime(2024, 1, 2, tzinfo=timezone.utc)
    return [
        MarketBar(
            start + timedelta(days=i), D(open_), D(max(open_, close)),
            D(min(open_, close)), D(close), 1000,
        )
        for i, (open_, close) in enumerate(prices)
    ]


def test_next_open_cash_costs_pnl_and_drawdown():
    series = bars((10, 10), (12, 12), (20, 8), (15, 15))
    result = run_backtest(
        series,
        config=BacktestConfig(
            initial_cash=D("100"), maximum_allowed_loss=D("100"),
            fast_window=1, slow_window=2, slippage_bps=D("100"), fee_per_order=D("1"),
        ),
    )
    buy, sell = result.trade_log
    assert (buy.signal_at, buy.bar_timestamp, buy.price) == (
        series[1].timestamp, series[2].timestamp, D("20.20"),
    )
    assert (sell.signal_at, sell.bar_timestamp, sell.price) == (
        series[2].timestamp, series[3].timestamp, D("14.85"),
    )
    assert sell.realized_pnl == D("-7.35")
    assert [point.equity for point in result.equity_curve] == [
        D("100"), D("100"), D("86.80"), D("92.65"),
    ]
    assert result.total_return_pct == D("-7.35")
    assert result.max_drawdown_pct == D("13.20")
    assert result.win_rate_pct == 0


def test_next_close_and_final_signal_without_fill():
    series = bars((10, 10), (12, 12), (20, 8))
    result = run_backtest(
        series, config=BacktestConfig(fast_window=1, slow_window=2, fill_at="close")
    )
    buy, = result.trade_log
    assert buy.price == D("8")
    assert buy.bar_timestamp == series[-1].timestamp
    assert result.decisions[-1].reason == "no_next_bar"
    assert result.win_rate_pct is None


def test_gap_is_rechecked_by_authority_at_fill():
    result = run_backtest(
        bars((10, 10), (12, 12), (30, 13)),
        config=BacktestConfig(
            fast_window=1, slow_window=2, maximum_allowed_loss=D("20"),
        ),
    )
    assert result.trade_log == ()
    decision = result.decisions[1]
    assert decision.authority_reached
    assert decision.reason == "max_loss_exceeds_limit"
    assert not decision.receipt_issued
    assert not decision.broker_order_submitted

def test_future_bar_prices_cannot_change_earlier_decisions():
    config = BacktestConfig(fast_window=1, slow_window=2)
    rising = run_backtest(bars((10, 10), (12, 12), (25, 30)), config=config)
    falling = run_backtest(bars((10, 10), (12, 12), (25, 5)), config=config)
    assert rising.decisions[:2] == falling.decisions[:2]
    assert rising.trade_log == falling.trade_log
    assert rising.equity_curve[:2] == falling.equity_curve[:2]


def test_ai_provider_uses_only_relative_closes_and_counts_profitable_exit():
    import json

    prompts = []

    def model(prompt):
        prompts.append(prompt)
        return json.dumps({"exposure": "LONG" if len(prompts) == 1 else "FLAT"})

    result = run_backtest(
        bars((10, 10), (12, 12), (15, 16), (18, 18)),
        signal_mode="ai_provider",
        model_callable=model,
        config=BacktestConfig(fast_window=1, slow_window=2),
    )

    assert [json.loads(prompt.split(". ")[-1]) for prompt in prompts] == [
        ["1.000000", "1.200000"], ["1.000000", "1.333333"],
    ]
    assert result.trade_log[-1].realized_pnl == D("3")
    assert result.win_rate_pct == D("100")
    assert result.total_return_pct == D("0.03")
    assert result.decisions[1].ai_recommendation_reached
    assert result.to_dict()["trade_log"][-1]["realized_pnl"] == 3.0
    json.dumps(result.to_dict(), allow_nan=False)


def test_historical_runner_loads_local_csv(tmp_path):
    from lockean_lite.backtest_runner import run_historical_backtest

    series = bars((10, 10), (12, 12), (13, 13))
    sample = tmp_path / "stock.csv"
    sample.write_text(
        "symbol,timestamp,open,high,low,close,volume\n"
        + "".join(
            f"SPY,{bar.timestamp.isoformat()},{bar.open},{bar.high},{bar.low},"
            f"{bar.close},{bar.volume}\n"
            for bar in series
        ),
        encoding="utf-8",
    )

    result = run_historical_backtest(
        "SPY", start=series[0].timestamp, end=series[-1].timestamp, sample_csv=sample,
        config=BacktestConfig(fast_window=1, slow_window=2),
    )
    assert result == run_backtest(
        series, config=BacktestConfig(fast_window=1, slow_window=2),
    )

def strategy_bars(closes):
    return tuple(bars(*((close, close) for close in closes)))


def test_default_sma_strategy():
    from lockean_lite.backtest_runner import resolve_strategy, strategy_signal

    strategy = resolve_strategy("baseline_rule")
    assert (strategy.param_1, strategy.param_2) == (5, 20)
    assert strategy_signal(strategy, strategy_bars([10] * 15 + [12] * 5))[0] == "LONG"
    assert strategy_signal(strategy, strategy_bars([12] * 15 + [10] * 5))[0] == "SHORT"


def test_default_rsi_strategy_enters_and_exits():
    from lockean_lite.backtest_runner import resolve_strategy, strategy_signal

    strategy = resolve_strategy("rsi_mean_reversion")
    assert (strategy.param_1, strategy.param_2, strategy.exit_threshold) == (14, 30, 55)
    assert strategy_signal(strategy, strategy_bars(range(25, 10, -1)))[0] == "LONG"
    assert strategy_signal(strategy, strategy_bars(range(10, 25)))[0] == "SHORT"
    assert strategy_signal(strategy, strategy_bars([10] * 15))[0] == "HOLD"


def test_default_momentum_strategy_uses_prior_bars():
    from lockean_lite.backtest_runner import resolve_strategy, strategy_signal

    strategy = resolve_strategy("momentum_breakout")
    assert strategy.param_1 == 10
    assert strategy_signal(strategy, strategy_bars([10] * 10 + [12]))[0] == "LONG"
    assert strategy_signal(strategy, strategy_bars([10] * 10 + [8]))[0] == "SHORT"


def test_custom_breakout_parameters_and_optional_ai_veto_in_replay():
    from lockean_lite.backtest_runner import StrategyConfig

    series = strategy_bars([10, 10, 12, 9, 9])
    strategy = StrategyConfig("Short range", "momentum_breakout", 2, custom_ai_instructions="Check follow-through.")
    result = run_backtest(series, strategy=strategy)
    assert (result.trade_log[0].signal_at, result.trade_log[0].bar_timestamp) == (
        series[2].timestamp, series[3].timestamp,
    )
    prompts = []

    def model(prompt):
        prompts.append(prompt)
        return '{"exposure":"FLAT"}'

    result = run_backtest(series, strategy=strategy, model_callable=model)
    assert len(prompts) == 2
    assert '"Check follow-through."' in prompts[0]
    assert result.trade_log == ()

def test_short_replay_marks_liability_and_covers_at_next_open():
    series = bars((20, 20), (19, 19), (18, 23), (12, 12))
    result = run_backtest(series, config=BacktestConfig(
        initial_cash=D("100"), fast_window=1, slow_window=2,
        slippage_bps=D("100"), fee_per_order=D("1"),
    ))
    short, cover = result.trade_log
    assert (short.side, short.signal_at, short.bar_timestamp, short.price) == (
        "SHORT", series[1].timestamp, series[2].timestamp, D("17.82"),
    )
    assert (cover.side, cover.signal_at, cover.bar_timestamp, cover.price) == (
        "COVER", series[2].timestamp, series[3].timestamp, D("12.12"),
    )
    assert cover.realized_pnl == D("3.70")
    assert result.equity_curve[2].shares == -1
    assert result.equity_curve[2].equity == D("93.82")
    assert result.max_drawdown_pct == D("6.18")
    assert result.total_return_pct == D("3.70")
    assert result.win_rate_pct == D("100")


def test_final_close_covers_open_short_and_long_only_stays_flat():
    series = bars((20, 20), (19, 19), (18, 16), (12, 12))
    settings = dict(initial_cash=D("100"), fast_window=1, slow_window=2)
    result = run_backtest(series, config=BacktestConfig(**settings))
    assert result.trade_log[-1].forced_exit
    assert result.trade_log[-1].side == "COVER"
    assert result.trade_log[-1].bar_timestamp == series[-1].timestamp
    assert result.trade_log[-1].realized_pnl == D("6")
    assert result.equity_curve[-1].shares == 0
    assert not run_backtest(series, config=BacktestConfig(**settings, allow_short=False)).trade_log


def test_ai_short_proposal_respects_long_only_setting():
    series = bars((20, 20), (19, 19), (18, 16), (12, 12))
    for enabled in (True, False):
        result = run_backtest(
            series, signal_mode="ai_provider",
            config=BacktestConfig(fast_window=1, slow_window=2, allow_short=enabled),
            model_callable=lambda _: '{"exposure":"SHORT"}',
        )
        if enabled:
            assert result.trade_log[0].side == "SHORT"
        else:
            assert not result.trade_log
            assert result.decisions[1].reason == "short_selling_disabled"

def test_short_cannot_open_and_cover_at_same_final_close():
    result = run_backtest(
        bars((20, 20), (19, 19), (18, 18)),
        config=BacktestConfig(fast_window=1, slow_window=2, fill_at="close"),
    )
    assert not result.trade_log
    assert result.decisions[1].reason == "no_short_holding_period"

def test_symmetric_rsi_rejects_overlapping_thresholds():
    import pytest
    from lockean_lite.backtest_runner import StrategyConfig

    for entry, exit_ in [(60, 80), (30, 40)]:
        with pytest.raises(ValueError, match="entry below 50 and exit above 50"):
            StrategyConfig("RSI", "rsi_mean_reversion", 14, entry, exit_threshold=exit_)


@pytest.mark.parametrize("closes,expected", [
    ([100 + (index % 2) for index in range(40)], "rsi_mean_reversion"),
    (list(range(100, 140)), "baseline_rule"),
    ([*range(100, 139), 180], "momentum_breakout"),
])
def test_auto_regime_routes_completed_bars_and_records_strategy(closes, expected):
    from lockean_lite.backtest_runner import STRATEGY_LABELS, route_auto_regime, run_backtest

    series = strategy_bars(closes)
    mode, regime = route_auto_regime(series)
    assert mode == expected
    assert STRATEGY_LABELS[expected] in regime
    assert route_auto_regime(series[:27]) is None

    replay = run_backtest(series, signal_mode="auto_regime")
    assert replay.decisions[-1].regime == regime
    prefix = run_backtest(series[:-1], signal_mode="auto_regime")
    assert replay.decisions[-2].regime == prefix.decisions[-1].regime
