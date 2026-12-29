from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from lockean_lite import beta_session, risk_policy
from lockean_lite.lockean_authority import LockeanAuthority
from lockean_lite.option_leg import OptionLeg
from lockean_lite.trade_proposal import TradeProposal


@pytest.mark.parametrize(("overrides", "expected"), [
    ({}, 3),
    ({"trusted_net_debit": "2.68"}, 0),
    ({"trusted_net_debit": "2.68", "hard_proposal_max_loss_usd": 350}, 1),
    ({"trusted_net_debit": "1", "confirmed_session_stops": 1, "hard_proposal_max_loss_usd": 500}, 1),
    ({"trusted_net_debit": "1", "elevated_volatility": True, "hard_proposal_max_loss_usd": 500}, 1),
    ({"trusted_net_debit": "1", "elevated_volatility": True, "confirmed_session_stops": 1}, 0),
    ({"confirmed_session_stops": 2}, 0),
    ({"daily_realized_pnl_usd": -750}, 0),
    ({"daily_realized_pnl_usd": -724.99}, 1),
    ({"daily_realized_pnl_usd": -725.01}, 0),
    ({"max_contracts_cap": 2}, 2),
    ({"trusted_net_debit": "NaN"}, 0),
])
def test_dynamic_contract_limits(overrides, expected):
    fields = {"trusted_net_debit": ".50", "stop_loss_pct": ".20", "daily_loss_limit_usd": 750}
    assert risk_policy.compute_dynamic_contract_quantity(**(fields | overrides)) == expected


def test_authority_checks_trusted_debit_and_recomputes_ceiling():
    evidence = risk_policy.DynamicSpreadRisk(
        trusted_net_debit=Decimal("1.00"), stop_loss_pct=Decimal(".25"),
        hard_proposal_max_loss_usd=Decimal("500"), daily_loss_limit_usd=Decimal("750"),
        confirmed_session_stops=1,
    )
    authority = LockeanAuthority(Decimal(500), b"synthetic-key", beta_contract_cap=5,
                                 vertical_risk_provider=lambda proposal: evidence)
    expiry = date(2026, 1, 9)
    legs = (OptionLeg("call", Decimal(700), expiry, "buy"), OptionLeg("call", Decimal(705), expiry, "sell"))
    from lockean_lite.paper_account_snapshot import PaperAccountSnapshot
    from lockean_lite.proposal_fingerprint import fingerprint_trade_proposal

    account = PaperAccountSnapshot("ACTIVE", "USD", False, Decimal(5000), 3, 3)

    def evaluate(candidate):
        validated = SimpleNamespace(proposal_fingerprint=fingerprint_trade_proposal(candidate))
        return authority.evaluate(candidate, account, validated)

    accepted = evaluate(TradeProposal("approved", "SPY", "bull_call_spread", 1, legs, Decimal("1.00")))
    assert accepted.authorization_receipt is not None
    oversized = evaluate(TradeProposal("oversized", "SPY", "bull_call_spread", 2, legs, Decimal("1.00")))
    assert oversized.reason == "dynamic_contract_limit_exceeded"
    assert oversized.authorization_receipt is None
    repriced = evaluate(TradeProposal("repriced", "SPY", "bull_call_spread", 1, legs, Decimal(".90")))
    assert repriced.reason == "dynamic_trusted_debit_mismatch"
    assert repriced.authorization_receipt is None


@pytest.mark.parametrize(("count", "quantity"), [(0, 3), (1, 1), (2, 0)])
def test_sizing_rebuilds_stop_throttle_without_local_state(count, quantity):
    now = datetime(2026, 1, 6, 16, tzinfo=timezone.utc)
    fills = [
        SimpleNamespace(id=str(i), client_order_id="lockean-sl-call-fixture", status="filled",
                        filled_at=now-timedelta(minutes=i+1), filled_qty="1")
        for i in range(count)
    ]
    client = Mock()
    client.get_orders.side_effect = lambda *, filter: [] if filter.status == "open" else fills
    client.get_all_positions.return_value = []
    client.get_account.return_value = SimpleNamespace(equity="100000", last_equity="100000")
    risk = beta_session.read_dynamic_spread_risk(
        client, now, trusted_net_debit=Decimal("1.00"), stop_loss_pct=Decimal(".25"),
        hard_proposal_max_loss_usd=Decimal("500"), daily_loss_limit_usd=Decimal("750"),
        max_contracts_cap=5, elevated_volatility=False,
    )
    assert risk.confirmed_session_stops == count
    assert risk_policy.compute_dynamic_contract_quantity(**vars(risk)) == quantity


@pytest.mark.parametrize(("day_pnl", "unrealized", "expected"), [
    ("-100", "50", "-150"), ("-150", "-50", "-150"),
])
def test_dynamic_realized_estimate_cannot_use_open_gains_to_offset_losses(day_pnl, unrealized, expected):
    client = Mock()
    client.get_account.return_value = SimpleNamespace(equity=str(100000 + Decimal(day_pnl)), last_equity="100000")
    client.get_orders.return_value = []
    client.get_all_positions.return_value = [SimpleNamespace(unrealized_intraday_pl=unrealized)]
    evidence = beta_session.read_dynamic_spread_risk(
        client, datetime(2026, 1, 6, 16, tzinfo=timezone.utc),
        trusted_net_debit=Decimal("1"), stop_loss_pct=Decimal(".25"),
        hard_proposal_max_loss_usd=Decimal("500"), daily_loss_limit_usd=Decimal("750"),
        max_contracts_cap=5, elevated_volatility=False,
    )
    assert evidence.daily_realized_pnl_usd == Decimal(expected)



@pytest.mark.parametrize(("stops", "capacity", "expected", "race"), [
    (0, 5, 2, False), (1, 5, 1, False), (2, 5, 0, False), (0, 1, 1, False), (0, 5, 2, True),
])
def test_legacy_profit_first_cycle_uses_dynamic_risk(monkeypatch, stops, capacity, expected, race):
    from lockean_lite import production_runtime as runtime
    from lockean_lite.autonomous_cycle import AutonomousTradeCycleResult
    from lockean_lite.option_quote_snapshot import OptionQuoteSnapshot
    from lockean_lite.paper_account_snapshot import PaperAccountSnapshot
    from lockean_lite.proposal_fingerprint import fingerprint_trade_proposal

    now = datetime(2026, 1, 6, 16, tzinfo=timezone.utc)
    expiry = date(2026, 1, 9)
    broker = Mock()
    broker.get_clock.return_value = SimpleNamespace(is_open=True, timestamp=now, next_close=now+timedelta(hours=3))
    broker.get_account.return_value = SimpleNamespace(equity="100000", last_equity="100000")
    broker.get_all_positions.return_value = []
    broker.get_orders.side_effect = lambda *, filter: [
        SimpleNamespace(id=str(i), client_order_id="lockean-sl-call-fixture", status="filled",
                        filled_at=now-timedelta(minutes=i+1), filled_qty="1")
        for i in range(stops)
    ] if filter.status == "all" else []
    chain = (
        OptionQuoteSnapshot("buy", "SPY", "call", Decimal(700), expiry, Decimal("1.60"), Decimal("1.65"), now, "alpaca"),
        OptionQuoteSnapshot("sell", "SPY", "call", Decimal(705), expiry, Decimal("1"), Decimal("1.05"), now, "alpaca"),
    )
    monkeypatch.setenv("ALPACA_API_KEY", "synthetic-key")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "synthetic-secret")
    monkeypatch.setattr(runtime, "create_paper_trading_client_from_environment", lambda: broker)
    monkeypatch.setattr(runtime, "OptionHistoricalDataClient", Mock())
    monkeypatch.setattr(runtime, "create_openai_recommendation_model", Mock())
    monkeypatch.setattr(runtime, "build_agent_market_context", Mock(return_value={}))
    monkeypatch.setattr(runtime, "read_spy_directional_candidate_quotes", Mock(return_value=chain))
    monkeypatch.setattr(runtime, "read_live_paper_portfolio_snapshot", Mock(return_value=SimpleNamespace(
        managed_spreads=0, pending_mleg_orders=(), pending_spread_units=0, options_buying_power=Decimal(500),
    )))
    gateway = Mock()
    loss_state = SimpleNamespace(remaining_stop_loss_capacity=capacity)
    allow = runtime.PortfolioEntryDecision(True, "synthetic_allowed")
    for checker in ("evaluate_entry_proposal_policy", "evaluate_profit_first_entry", "evaluate_session_loss_loop_proposal"):
        monkeypatch.setattr(runtime, checker, Mock(return_value=allow))
    monkeypatch.setattr(runtime, "PaperExecutionGateway", gateway)
    proposal = TradeProposal("legacy", "SPY", "defined_risk_option", 5, (
        OptionLeg("call", Decimal(700), expiry, "buy"), OptionLeg("call", Decimal(705), expiry, "sell"),
    ), Decimal(".65"))

    def exercise(**kwargs):
        kwargs["candidate_quotes_provider"]()
        if not expected:
            with pytest.raises(ValueError, match="session_stop_loss_limit_reached"):
                kwargs["beta_sizer"](proposal)
            return AutonomousTradeCycleResult("REJECTED", "session_stop_loss_limit_reached")
        sized = kwargs["beta_sizer"](proposal)
        assert sized.contracts == expected
        account = PaperAccountSnapshot("ACTIVE", "USD", False, Decimal(500), 3, 3)
        validated = SimpleNamespace(proposal_fingerprint=fingerprint_trade_proposal(sized))
        assert kwargs["authority"].evaluate(sized, account, validated).authorization_receipt
        assert kwargs["proposal_policy_checker"](sized, chain).allowed
        if race:
            loss_state.remaining_stop_loss_capacity = 1
        recheck = gateway.call_args.kwargs["before_submit"]()
        assert recheck.allowed is not race
        if race:
            assert recheck.reason == "session_stop_loss_capacity_reached"
        return AutonomousTradeCycleResult("SUBMITTED", "synthetic", authority_status="AUTHORIZED")

    monkeypatch.setattr(runtime, "run_autonomous_trade_cycle", exercise)
    result = runtime.run_production_autonomous_cycle(
        spy_evidence=SimpleNamespace(bars=[SimpleNamespace(close=Decimal(700))]),
        vix_evidence=SimpleNamespace(bars=[SimpleNamespace(close=Decimal(22))]),
        expiration=expiry, maximum_allowed_loss=Decimal(150), authorization_signing_key=b"synthetic",
        agent_activity_mode="profit_first", loss_loop_state_provider=lambda: loss_state,
        profit_first_risk=runtime.ProfitFirstSpreadRisk(Decimal(".25"), Decimal(750), 5),
    )
    assert any(item.startswith("spread_risk=") and "effective_risk_budget" in item for item in result.diagnostics)
    broker.submit_order.assert_not_called()
