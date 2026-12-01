from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from alpaca.trading.client import TradingClient

from lockean_lite.alpaca_client_factory import create_paper_trading_client
from lockean_lite.alpaca_credentials import load_alpaca_credentials_from_environment
from lockean_lite.beta_session import BetaSessionConfig, run_single_beta_cycle
from lockean_lite.execution_gateway import PaperExecutionGateway


NOW = datetime(2024, 1, 3, 16, tzinfo=timezone.utc)


@pytest.mark.parametrize("url", [
    "https://api.alpaca.markets",
    "http://paper-api.alpaca.markets",
    "https://paper-api.alpaca.markets.example",
    "https://paper-api.alpaca.markets/v2",
])
def test_non_paper_url_rejected(url, monkeypatch):
    with pytest.raises(ValueError, match="https://paper-api.alpaca.markets"):
        create_paper_trading_client("key", "secret", base_url=url)
    monkeypatch.setenv("APCA_API_BASE_URL", url)
    with pytest.raises(ValueError, match="https://paper-api.alpaca.markets"):
        load_alpaca_credentials_from_environment()
    client = TradingClient("key", "secret", url_override=url)
    with pytest.raises(ValueError, match="https://paper-api.alpaca.markets"):
        PaperExecutionGateway(client=client, signing_key=b"test")


def config(**kwargs):
    return BetaSessionConfig(
        alpaca_key="session-alpaca", alpaca_secret="session-secret",
        openai_key="session-openai", **kwargs,
    )


def run(config):
    return run_single_beta_cycle(
        config, completed_through=date(2024, 1, 2), expiration=date(2024, 1, 5),
    )


@pytest.fixture
def beta(monkeypatch):
    from lockean_lite import beta_session

    client = Mock()
    client.get_account.return_value = SimpleNamespace(id="paper-account")
    client.get_orders.return_value = []
    client.get_clock.return_value = SimpleNamespace(
        is_open=True, timestamp=NOW, next_close=NOW + timedelta(hours=3),
    )
    client.get_calendar.return_value = [
        SimpleNamespace(date=date(2024, 1, 2)), SimpleNamespace(date=date(2024, 1, 3)),
    ]
    factory = Mock(return_value=client)
    monkeypatch.setattr(beta_session, "create_paper_trading_client", factory)
    for name in ("OptionHistoricalDataClient", "StockHistoricalDataClient",
                 "configure_beta_alpaca_timeouts", "create_openai_recommendation_model"):
        monkeypatch.setattr(beta_session, name, Mock())
    monkeypatch.setattr(beta_session, "read_live_paper_portfolio_snapshot", Mock(
        return_value=SimpleNamespace(
            status="ACTIVE", trading_blocked=False, options_buying_power=Decimal("500"),
            day_pl=Decimal("0"), managed_spreads=0,
        )
    ))
    cycle = Mock(return_value=SimpleNamespace(status="NO_TRADE", reason="agent_declined_trade"))
    monkeypatch.setattr(beta_session, "run_live_production_autonomous_cycle", cycle)
    return beta_session, factory, cycle, client


def test_session_credentials_override_environment(beta, monkeypatch):
    module, factory, cycle, _ = beta
    monkeypatch.setenv("ALPACA_API_KEY", "environment-key")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "environment-secret")
    monkeypatch.setenv("OPENAI_API_KEY", "environment-openai")
    report = run(config())
    assert report.status == "HOLD"
    assert report.reason == "agent_declined_trade"
    assert factory.call_args.args == ("session-alpaca", "session-secret")
    module.StockHistoricalDataClient.assert_called_once_with("session-alpaca", "session-secret")
    module.OptionHistoricalDataClient.assert_called_once_with("session-alpaca", "session-secret")
    assert module.create_openai_recommendation_model.call_args.kwargs["api_key"] == "session-openai"
    assert cycle.call_count == 1
    import os
    assert os.environ["ALPACA_API_KEY"] == "environment-key"
    assert "session-secret" not in repr(config())


@pytest.mark.parametrize(("error", "reason", "message"), [
    (TimeoutError("sensitive-key"), "provider_timeout", "timed out"),
    (ValueError("ai_recommendation_invalid_json"), "ai_invalid_response", "unusable response"),
])
def test_external_errors_return_safe_holds(beta, error, reason, message):
    _, _, cycle, client = beta
    cycle.side_effect = error
    report = run(config())
    assert report.status == "HOLD"
    assert report.reason == reason
    assert message in report.message
    assert "sensitive-key" not in repr(report)
    client.submit_order.assert_not_called()


def test_missing_credentials_do_not_fall_back_to_shared_environment(beta, monkeypatch):
    _, factory, _, _ = beta
    monkeypatch.setenv("ALPACA_API_KEY", "shared-key")
    report = run(BetaSessionConfig(alpaca_secret="session", openai_key="session"))
    assert (report.status, report.reason) == ("HOLD", "missing_alpaca_credentials")
    factory.assert_not_called()

def test_beta_rechecks_portfolio_and_halts_on_daily_loss(beta):
    module, _, cycle, _ = beta

    def fake_cycle(*, session_clients, **kwargs):
        module.read_live_paper_portfolio_snapshot.return_value.day_pl = Decimal("-35")
        decision = session_clients.check_entry()
        assert not decision.allowed
        return SimpleNamespace(status="REJECTED", reason=decision.reason)

    cycle.side_effect = fake_cycle
    report = run(config(daily_loss_halt=Decimal("35")))
    assert (report.status, report.reason) == ("HOLD", "daily_loss_limit_reached")


def test_beta_blocks_at_cap_before_inference(beta):
    module, _, cycle, _ = beta
    module.read_live_paper_portfolio_snapshot.return_value.managed_spreads = 1
    report = run(config(max_position_cap=1))
    assert (report.status, report.reason) == ("HOLD", "portfolio_spread_limit_reached")
    cycle.assert_not_called()
    module.create_openai_recommendation_model.assert_not_called()


def test_submission_timeout_is_not_reported_as_a_hold(beta):
    from lockean_lite.execution_gateway import PaperSubmissionUnconfirmed

    _, _, cycle, _ = beta
    cycle.side_effect = PaperSubmissionUnconfirmed()
    report = run(config())
    assert report.status == "SUBMISSION_UNCONFIRMED"
    assert "Check paper orders before retrying" in report.message

def test_malformed_model_output_becomes_hold(beta):
    from lockean_lite.ai_recommendation_provider import StructuredAIRecommendationProvider

    _, _, cycle, client = beta
    provider = StructuredAIRecommendationProvider(
        proposal_id_provider=lambda: "test", model_callable=lambda _: "{broken",
    )
    cycle.side_effect = lambda **_: provider(())
    report = run(config())
    assert (report.status, report.reason) == ("HOLD", "ai_invalid_response")
    client.submit_order.assert_not_called()


def test_confirmed_stop_loss_halts_beta_before_inference(beta):
    from alpaca.trading.enums import QueryOrderStatus

    module, _, cycle, client = beta
    client.get_orders.return_value = [SimpleNamespace(
        id="filled-stop",
        client_order_id="lockean-sl-call-test",
        filled_qty="1",
        filled_at=NOW - timedelta(minutes=10),
    )]

    report = run(config())

    assert (report.status, report.reason) == ("HOLD", "session_stop_loss_limit_reached")
    assert report.message == "Session entry halted after confirmed stop-loss"
    request = client.get_orders.call_args.kwargs["filter"]
    assert request.status == QueryOrderStatus.CLOSED
    assert request.until == NOW
    cycle.assert_not_called()
    module.create_openai_recommendation_model.assert_not_called()
    client.submit_order.assert_not_called()


def test_stop_loss_fill_seen_during_cycle_blocks_the_final_entry_check(beta):
    _, _, cycle, client = beta
    client.get_orders.side_effect = [
        [],
        [SimpleNamespace(
            id="filled-stop", client_order_id="lockean-sl-put-test",
            filled_qty="1", filled_at=NOW - timedelta(seconds=1),
        )],
    ]

    def fake_cycle(*, session_clients, **kwargs):
        gate = session_clients.check_entry()
        assert not gate.allowed
        return SimpleNamespace(status="REJECTED", reason=gate.reason)

    cycle.side_effect = fake_cycle
    report = run(config())

    assert (report.status, report.reason) == ("HOLD", "session_stop_loss_limit_reached")
    assert report.message == "Session entry halted after confirmed stop-loss"
    assert client.get_orders.call_count == 2
    client.submit_order.assert_not_called()


def test_unfilled_stop_order_does_not_halt_beta(beta):
    _, _, cycle, client = beta
    client.get_orders.return_value = [SimpleNamespace(
        id="cancelled-stop", client_order_id="lockean-sl-call-test", filled_qty="0",
        filled_at=None,
    )]

    assert run(config()).reason == "agent_declined_trade"
    cycle.assert_called_once()


def test_unavailable_stop_loss_history_holds_beta(beta):
    _, _, cycle, client = beta
    client.get_orders.side_effect = TimeoutError("timeout")
    assert run(config()).reason == "provider_timeout"
    cycle.assert_not_called()

def test_session_stop_loss_halt_flag_blocks_beta(beta, monkeypatch):
    module, _, cycle, _ = beta
    monkeypatch.setattr(module, "read_session_loss_loop_state", Mock(
        return_value=SimpleNamespace(halt_all_entries=True, confirmed_stop_loss_fills=0)
    ))
    assert run(config()).reason == "session_stop_loss_limit_reached"
    cycle.assert_not_called()

@pytest.mark.parametrize("rising", [True, False])
def test_baseline_paper_cycle_runs_without_openai(beta, monkeypatch, rising):
    import json
    from lockean_lite.ai_recommendation_provider import StructuredAIRecommendationProvider

    module, _, cycle, _ = beta
    closes = [Decimal("470")] * 15 + [Decimal("475" if rising else "465")] * 5
    daily = Mock(return_value=SimpleNamespace(
        bars=tuple(SimpleNamespace(close=close) for close in closes),
    ))
    quotes = Mock(return_value=[
        SimpleNamespace(underlying_symbol="SPY", option_type="call", strike=Decimal("475"),
                        ask_price=Decimal("2"), bid_price=Decimal("1.9"), expiration=date(2024, 1, 5)),
        SimpleNamespace(underlying_symbol="SPY", option_type="call", strike=Decimal("480"),
                        ask_price=Decimal("1.1"), bid_price=Decimal("1"), expiration=date(2024, 1, 5)),
    ])
    monkeypatch.setattr(module, "read_spy_daily_evidence", daily)
    monkeypatch.setattr(module, "read_spy_directional_candidate_quotes", quotes)

    def production(*, session_clients, agent_activity_mode, **kwargs):
        assert agent_activity_mode == "profit_first"
        response = json.loads(session_clients.model("ignored prompt"))
        provider = StructuredAIRecommendationProvider(
            proposal_id_provider=lambda: "baseline-test", model_callable=lambda _: json.dumps(response),
        )
        recommendation = provider(())
        if rising:
            assert recommendation.contracts == 1
            assert (recommendation.buy_strike, recommendation.sell_strike) == (
                Decimal("475"), Decimal("480"),
            )
            return SimpleNamespace(status="REJECTED", reason="max_loss_exceeds_limit")
        assert recommendation is None
        return SimpleNamespace(status="NO_TRADE", reason="agent_declined_trade")

    cycle.side_effect = production
    report = run(BetaSessionConfig(alpaca_key="paper", alpaca_secret="secret", signal_mode="baseline_rule"))

    assert report.status == "HOLD"
    assert report.reason == ("max_loss_exceeds_limit" if rising else "paper_equity_short_unsupported")
    module.create_openai_recommendation_model.assert_not_called()
    daily.assert_called_once()
    assert quotes.call_count == int(rising)


def test_baseline_mode_preserves_stop_loss_halt(beta):
    module, _, cycle, client = beta
    client.get_orders.return_value = [SimpleNamespace(
        id="stop", client_order_id="lockean-sl-call-confirmed", filled_qty="1", filled_at=NOW,
    )]
    report = run(BetaSessionConfig(alpaca_key="paper", alpaca_secret="secret", signal_mode="baseline_rule"))
    assert (report.status, report.reason) == ("HOLD", "session_stop_loss_limit_reached")
    cycle.assert_not_called()
    module.create_openai_recommendation_model.assert_not_called()

def test_live_custom_strategy_supplies_thesis_only_after_eligible_signal(beta, monkeypatch):
    from lockean_lite.backtest_runner import StrategyConfig

    module, _, cycle, _ = beta
    evidence = SimpleNamespace(bars=tuple(
        SimpleNamespace(close=Decimal(close)) for close in [10, 11, 13]
    ))
    monkeypatch.setattr(module, "read_spy_daily_evidence", Mock(return_value=evidence))
    advice = module.create_openai_recommendation_model.return_value
    advice.return_value = "test-model-response"

    def test_cycle(*, session_clients, **kwargs):
        assert session_clients.model("Structured prompt") == "test-model-response"
        return SimpleNamespace(status="NO_TRADE", reason="agent_declined_trade")

    cycle.side_effect = test_cycle
    strategy = StrategyConfig("Fast trend", "baseline_rule", 1, 3, "Consider momentum.")
    result = run(config(signal_mode="baseline_rule", strategy=strategy))
    assert result.status == "HOLD"
    assert '"Consider momentum."' in advice.call_args.args[0]
    evidence.bars = tuple(SimpleNamespace(close=Decimal(close)) for close in [13, 11, 10])
    cycle.side_effect = lambda *, session_clients, **kwargs: SimpleNamespace(
        status="NO_TRADE", reason="agent_declined_trade"
    ) if '"NO_TRADE"' in session_clients.model("Structured prompt") else None
    assert run(config(signal_mode="baseline_rule", strategy=strategy)).status == "HOLD"
    advice.assert_called_once()

@pytest.mark.parametrize("require_trend", [False, True])
def test_beta_sma_reaches_authority_without_profit_first_market_prefilter(beta, monkeypatch, require_trend):
    from lockean_lite import autonomous_cycle, production_runtime
    from lockean_lite.market_evidence import MarketBar, MarketEvidence
    from lockean_lite.option_quote_snapshot import OptionQuoteSnapshot

    module, _, _, client = beta
    client._base_url = "https://paper-api.alpaca.markets"
    expiration = date(2024, 1, 5)
    bars = tuple(
        MarketBar(NOW - timedelta(days=19 - i), price, price, price, price, 1000)
        for i, price in enumerate(Decimal(460 + index) for index in range(20))
    )
    spy = MarketEvidence("spy", "SPY", NOW, "alpaca", bars)
    vix = MarketEvidence("vix", "VIX", NOW, "cboe", bars)
    quotes = (
        OptionQuoteSnapshot("buy", "SPY", "call", Decimal("480"), expiration,
                            Decimal("1.59"), Decimal("1.60"), NOW, "alpaca"),
        OptionQuoteSnapshot("sell", "SPY", "call", Decimal("482"), expiration,
                            Decimal("1"), Decimal("1.01"), NOW, "alpaca"),
    )
    context = Mock(return_value={"trend": "FAIL"})
    for target in (production_runtime, autonomous_cycle):
        monkeypatch.setattr(target, "build_agent_market_context", context)
    for target in (production_runtime, module):
        monkeypatch.setattr(target, "read_spy_daily_evidence", Mock(return_value=spy))
        monkeypatch.setattr(target, "read_spy_directional_candidate_quotes", Mock(return_value=quotes))
    monkeypatch.setattr(production_runtime, "read_spy_intraday_context", Mock(return_value={}))
    monkeypatch.setattr(production_runtime, "read_cboe_vix_daily_evidence", Mock(return_value=vix))
    source = Mock()
    source.read.return_value = SimpleNamespace(csv_text="", mode="TEST", cache_age_seconds=0)
    monkeypatch.setattr(module, "ResilientVixHistorySource", Mock(return_value=source))
    monkeypatch.setattr(production_runtime, "read_live_paper_portfolio_snapshot", Mock())
    monkeypatch.setattr(production_runtime, "evaluate_entry_proposal_policy",
                        Mock(return_value=SimpleNamespace(allowed=True)))
    monkeypatch.setattr(production_runtime, "create_paper_account_snapshot",
                        Mock(return_value=SimpleNamespace(status="INACTIVE")))
    monkeypatch.setattr(module, "run_live_production_autonomous_cycle",
                        production_runtime.run_live_production_autonomous_cycle)

    result = run(BetaSessionConfig(
        alpaca_key="paper", alpaca_secret="secret", signal_mode="baseline_rule",
        require_profit_first_trend=require_trend,
    ))

    assert result.status == "HOLD"
    if require_trend:
        assert result.reason == "profit_first_trend_not_confirmed"
        assert result.authority_status == "NOT_REACHED"
        production_runtime.read_spy_directional_candidate_quotes.assert_not_called()
    else:
        assert result.reason == "account_not_active"
        assert result.authority_status == "REJECTED"
        module.read_spy_directional_candidate_quotes.assert_called_once()
    client.submit_order.assert_not_called()

@pytest.mark.parametrize(("allow_short", "reason"), [
    (True, "paper_equity_short_unsupported"),
    (False, "short_selling_disabled"),
])
def test_live_ai_bearish_output_fails_closed_before_order(beta, allow_short, reason):
    module, _, cycle, client = beta
    module.create_openai_recommendation_model.return_value.return_value = '{"option_type":"put"}'
    cycle.side_effect = lambda *, session_clients, **kwargs: session_clients.model("test")

    result = run(config(allow_short=allow_short))

    assert (result.status, result.reason) == ("HOLD", reason)
    assert result.authority_status == "NOT_REACHED"
    client.submit_order.assert_not_called()


def test_independent_authority_rejects_naked_equity_short():
    from lockean_lite.lockean_authority import LockeanAuthority
    from lockean_lite.trade_proposal import TradeProposal

    authority = LockeanAuthority(maximum_allowed_loss=Decimal("150"))
    decision = authority.evaluate(TradeProposal("short", "SPY", "equity_short", 1))
    assert (decision.status, decision.reason) == ("REJECTED", "unsupported_strategy")
    assert decision.authorization_receipt is None
