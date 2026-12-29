"""Synthetic broker and quote fixtures for the beta protective-exit boundary."""

from dataclasses import replace
from datetime import timedelta, datetime, timezone
from decimal import Decimal
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from requests.exceptions import Timeout

from lockean_lite import beta_session as beta
from lockean_lite.trade_journal import TradeJournal, journal_id, pending_protective_exits, protective_exit_event


LONG = "SPY240105C00470000"
SHORT = "SPY240105C00475000"
ORPHAN = "SPY240105P00470000"
CLOSE = datetime(2024, 1, 3, 21, tzinfo=timezone.utc)
ACCOUNT = journal_id("fixture-account")
SECRET = "synthetic-credential-must-not-be-journaled"


def position(symbol, qty):
    return SimpleNamespace(symbol=symbol, asset_class="us_option", qty=str(qty), current_price="34.50")


def spread_order(order_id, *, opening=False, qty=3, filled=3, status="filled"):
    legs = [
        SimpleNamespace(symbol=symbol, position_intent=intent, filled_qty=str(filled))
        for symbol, intent in zip((LONG, SHORT), ("buy_to_open", "sell_to_open") if opening else
                                  ("sell_to_close", "buy_to_close"))
    ]
    return SimpleNamespace(
        id=order_id, client_order_id="lockean-sl-call-fixture", order_class="mleg",
        type="limit", status=status, qty=str(qty), filled_qty=str(filled), legs=legs,
        filled_avg_price="1.00" if opening else "-.70", limit_price="-.70",
        submitted_at=CLOSE-timedelta(hours=2 if opening else 0, minutes=10),
        filled_at=CLOSE-timedelta(hours=1 if opening else 0, minutes=8) if filled else None,
    )


@pytest.fixture
def paper(monkeypatch, tmp_path):
    trader = Mock()
    trader._base_url = beta.PAPER_ALPACA_URL
    trader.get_account.return_value = SimpleNamespace(
        id="fixture-account", status="ACTIVE", trading_blocked=False, currency="USD",
        cash="100000", equity="100000", last_equity="100000",
    )
    clock = SimpleNamespace(is_open=True, timestamp=CLOSE-timedelta(minutes=55), next_close=CLOSE)
    trader.get_clock.return_value = clock
    trader.get_all_positions.return_value = [position(LONG, 3), position(SHORT, -3)]
    trader.submit_order.return_value = SimpleNamespace(id="replacement")
    closed, opened = [spread_order("original-entry", opening=True)], []
    trader.get_orders.side_effect = lambda *, filter: closed if filter.status == "closed" else opened
    quotes = Mock()
    monkeypatch.setattr(beta, "create_paper_trading_client", Mock(return_value=trader))
    monkeypatch.setattr(beta, "configure_beta_alpaca_timeouts", Mock())
    monkeypatch.setattr(beta, "OptionHistoricalDataClient", Mock(return_value=quotes))
    monkeypatch.setattr(beta, "StockHistoricalDataClient", Mock())
    entry_cycle = Mock(side_effect=AssertionError("Degraded protection must not reach entry evaluation"))
    monkeypatch.setattr(beta, "run_live_production_autonomous_cycle", entry_cycle)
    journal = TradeJournal(tmp_path / "journal.jsonl")
    settings = beta.BetaSessionConfig(
        alpaca_key="fixture-key", alpaca_secret=SECRET, openai_key="fixture-model-key",
        protective_journal=journal, protective_account=ACCOUNT,
    )
    return SimpleNamespace(trader=trader, clock=clock, opened=opened, closed=closed, quotes=quotes,
                           settings=settings, journal=journal, entry_cycle=entry_cycle)


def quote_pair(paper, *, stale=False, long_bid="2"):
    at = paper.clock.timestamp - timedelta(seconds=61 if stale else 0)
    paper.quotes.get_option_latest_quote.return_value = {
        LONG: SimpleNamespace(symbol=LONG, bid_price=long_bid, ask_price="2.10", timestamp=at),
        SHORT: SimpleNamespace(symbol=SHORT, bid_price=".99", ask_price="1.00", timestamp=at),
    }


def audit_rows(paper):
    return [row for row in paper.journal.read(ACCOUNT) if row["kind"] == "protective_exit_degraded"]


def seed_stop(paper, prior):
    state = beta.OptionProfitState(
        Decimal(0), False, False, "RISK_STOP_EXIT",
        beta.PendingOptionClose(prior.id, LONG, SHORT, int(prior.qty)),
    )
    identity = frozenset({LONG, SHORT}), frozenset({"original-entry"}), Decimal(1)
    paper.journal.append(ACCOUNT, [protective_exit_event(identity, state, "submitted", paper.clock.timestamp)])
    paper.trader.get_order_by_id.return_value = prior


@pytest.mark.parametrize("eod", [False, True], ids=["active-stop", "1555-et"])
@pytest.mark.parametrize("quote_failure", ["missing", "stale", "timeout"])
def test_prolonged_quote_outage_holds_entries_and_escalates_until_fresh(paper, monkeypatch, quote_failure, eod):
    with monkeypatch.context() as patch:
        if eod:
            paper.clock.timestamp = CLOSE - timedelta(minutes=5)
        else:
            seed_stop(paper, spread_order("prior-stop", filled=0, status="canceled"))
        if quote_failure == "missing":
            patch.setattr(beta, "_close_quote", Mock(return_value=None))
        elif quote_failure == "timeout":
            paper.quotes.get_option_latest_quote.side_effect = Timeout(SECRET)
        for _ in range(3):
            if quote_failure == "stale":
                quote_pair(paper, stale=True)
            report = beta.run_single_beta_cycle(paper.settings, eod_only=eod, monitor_share_exits=True)
            assert report.status == "HOLD" and report.reason == "spread_exit_escalation_required"
            assert "Alpaca Paper" in report.message
            paper.clock.timestamp += timedelta(seconds=10)
        paper.trader.submit_order.assert_not_called()
        paper.entry_cycle.assert_not_called()

    rows = audit_rows(paper)
    assert len(rows) == 3
    assert all(row["disposition"] == "escalated" and row["reason"] == "spread_quote_unavailable" for row in rows)
    assert all(row["exit_trigger"] == ("EOD_FLATTENED" if eod else "RISK_STOP_EXIT") for row in rows)
    assert SECRET not in json.dumps(rows)
    if eod:
        assert beta.run_single_beta_cycle(paper.settings).reason == "end_of_day_entry_cutoff"
    paper.quotes.get_option_latest_quote.side_effect = None
    quote_pair(paper)
    recovered = beta.run_single_beta_cycle(paper.settings, eod_only=eod, monitor_share_exits=True)
    assert recovered.status == ("EOD_FLATTENED" if eod else "RISK_STOP_EXIT")
    assert recovered.receipt_fingerprint and recovered.authority_status == "AUTHORIZED"
    assert paper.trader.submit_order.call_args.kwargs["order_data"].qty == 3


def test_manual_reduction_during_gateway_checks_requires_new_smaller_authorization(paper, monkeypatch):
    paper.clock.timestamp = CLOSE-timedelta(minutes=5)
    quote_pair(paper)
    check_market = beta._share_close_market
    calls = 0

    def reduce_before_submission(trader, *, eod_only):
        nonlocal calls
        calls += 1
        if calls == 2:
            paper.trader.get_all_positions.return_value = [position(LONG, 1), position(SHORT, -1)]
            paper.closed.append(spread_order("manual-reduction", qty=2, filled=2))
        return check_market(trader, eod_only=eod_only)

    monkeypatch.setattr(beta, "_share_close_market", reduce_before_submission)
    first = beta.run_single_beta_cycle(paper.settings, eod_only=True)
    assert first.status == "HOLD" and first.reason == "spread_inventory_changed"
    paper.trader.submit_order.assert_not_called()
    [bounded] = [row for row in audit_rows(paper) if row["disposition"] == "bounded"]
    assert (bounded["requested_qty"], bounded["verified_qty"]) == (3, 1)
    second = beta.run_single_beta_cycle(paper.settings, eod_only=True)
    assert second.status == "EOD_FLATTENED" and second.receipt_fingerprint
    order = paper.trader.submit_order.call_args.kwargs["order_data"]
    assert order.qty == 1
    assert [leg.position_intent for leg in order.legs] == ["sell_to_close", "buy_to_close"]


def test_orphan_alongside_balanced_spread_does_not_clear_exposure_or_allow_entries(paper):
    paper.trader.get_all_positions.return_value.append(position(ORPHAN, 1))
    quote_pair(paper)
    state = {}
    report = beta.run_single_beta_cycle(paper.settings, monitor_share_exits=True, option_profit_state=state)
    assert report.status == "HOLD" and report.reason == "spread_inventory_unreconciled"
    paper.trader.submit_order.assert_not_called()
    paper.entry_cycle.assert_not_called()
    [row] = audit_rows(paper)
    assert row["disposition"] == "escalated" and row["reason"] == "spread_inventory_unreconciled"


@pytest.mark.parametrize("eod", [False, True])
def test_position_api_timeout_preserves_pending_stop_and_audits_without_secrets(paper, eod):
    seed_stop(paper, spread_order("prior-stop", filled=0, status="canceled"))
    if eod:
        paper.clock.timestamp = CLOSE-timedelta(minutes=5)
    paper.trader.get_all_positions.side_effect = Timeout(SECRET)
    state = {}
    report = beta.run_single_beta_cycle(paper.settings, eod_only=eod, monitor_share_exits=True, option_profit_state=state)
    assert report.status == "HOLD" and report.reason == "spread_exit_escalation_required"
    paper.trader.submit_order.assert_not_called()
    paper.entry_cycle.assert_not_called()
    [pending] = pending_protective_exits(paper.journal.read(ACCOUNT))
    assert pending["order_id"] == "prior-stop" and pending["exit_trigger"] == "RISK_STOP_EXIT"
    [row] = audit_rows(paper)
    assert row["reason"] == "spread_inventory_unavailable"
    assert SECRET not in json.dumps(row)


def test_extra_fill_during_cancel_waits_for_holdings_then_reprices_exact_remainder(paper):
    prior = spread_order("partial-close", status="partially_filled", filled=1)
    prior.submitted_at = paper.clock.timestamp - timedelta(seconds=11)
    prior.filled_at = paper.clock.timestamp - timedelta(seconds=3)
    paper.opened[:] = [prior]
    paper.trader.get_order_by_id.return_value = prior
    paper.trader.get_all_positions.return_value = [position(LONG, 2), position(SHORT, -2)]
    quote_pair(paper)
    assert beta.monitor_beta_share_exits(paper.settings, {}, protective_only=True).status == "STALE_EXIT_CANCELED"
    prior.status = "canceled"
    prior.filled_qty = "2"
    for leg in prior.legs:
        leg.filled_qty = "2"
    prior.filled_at = paper.clock.timestamp
    paper.opened.clear()
    paper.closed.append(prior)

    # The terminal order says two filled but the holdings endpoint still reports two remaining.
    waiting = beta.monitor_beta_share_exits(paper.settings, {}, protective_only=True)
    assert waiting.status == "HOLD"
    paper.trader.submit_order.assert_not_called()
    [pending] = pending_protective_exits(paper.journal.read(ACCOUNT))
    assert pending["order_id"] == "partial-close"

    paper.trader.get_all_positions.return_value = [position(LONG, 1), position(SHORT, -1)]
    replacement = beta.monitor_beta_share_exits(paper.settings, {}, protective_only=True)
    assert replacement.status == "RISK_STOP_EXIT" and replacement.receipt_fingerprint
    order = paper.trader.submit_order.call_args.kwargs["order_data"]
    assert (order.qty, order.limit_price) == (1, -.68)
    assert beta.monitor_beta_share_exits(paper.settings, {}, protective_only=True).reason == "spread_close_pending"
    paper.trader.submit_order.assert_called_once()
    rows = audit_rows(paper)
    assert any(row["disposition"] == "bounded" and row["verified_qty"] == 1 for row in rows)
    assert any(row["reason"] == "spread_close_pending" for row in rows)


def test_eod_working_close_survives_restart_when_open_orders_lag(paper):
    paper.clock.timestamp = CLOSE-timedelta(minutes=5)
    quote_pair(paper)
    first = beta.run_single_beta_cycle(paper.settings, eod_only=True, option_profit_state={})
    assert first.status == "EOD_FLATTENED" and first.receipt_fingerprint

    # OPEN still omits the new order and its direct lookup is temporarily unavailable.
    paper.trader.get_order_by_id.side_effect = Timeout(SECRET)
    second = beta.run_single_beta_cycle(paper.settings, eod_only=True, option_profit_state={})
    assert second.status == "HOLD" and second.reason == "spread_close_pending"
    paper.trader.submit_order.assert_called_once()

@pytest.mark.parametrize("fills_before_last_read", [False, True])
def test_new_working_close_seen_with_final_holdings_blocks_submission(paper, monkeypatch, fills_before_last_read):
    paper.clock.timestamp = CLOSE - timedelta(minutes=5)
    quote_pair(paper)
    check_market = Mock(wraps=beta._share_close_market)
    monkeypatch.setattr(beta, "_share_close_market", check_market)
    holdings = paper.trader.get_all_positions.return_value

    def holdings_then_order_appears():
        if check_market.call_count >= 2:
            paper.opened[:] = [spread_order("external-close", filled=0, status="new")]
        return holdings

    if fills_before_last_read:
        def read_orders(*, filter):
            if filter.status == "closed":
                return paper.closed
            observed = list(paper.opened)
            if filter.limit == 100:
                # The aggregate snapshot sees the close working. It disappears
                # from the later OPEN lookup before CLOSED and positions update.
                paper.opened.clear()
            return observed

        paper.trader.get_orders.side_effect = read_orders

    paper.trader.get_all_positions.side_effect = holdings_then_order_appears
    report = beta.run_single_beta_cycle(paper.settings, eod_only=True)
    assert report.status == "HOLD" and report.reason == "spread_close_pending"
    paper.trader.submit_order.assert_not_called()
    assert any(row["reason"] == "spread_close_pending" for row in audit_rows(paper))

def test_partial_eod_close_keeps_durable_cancel_replace_path(paper):
    paper.clock.timestamp = CLOSE-timedelta(minutes=5)
    quote_pair(paper)
    assert beta.run_single_beta_cycle(paper.settings, eod_only=True).status == "EOD_FLATTENED"

    prior = spread_order("replacement", status="partially_filled", filled=1)
    prior.client_order_id = "ll-beta-out-eod"
    prior.limit_price = "-1.00"
    prior.submitted_at = paper.clock.timestamp
    paper.clock.timestamp += timedelta(seconds=11)
    prior.filled_at = paper.clock.timestamp - timedelta(seconds=3)
    paper.trader.get_order_by_id.return_value = prior
    paper.trader.get_all_positions.return_value = [position(LONG, 2), position(SHORT, -2)]
    paper.opened[:] = [prior]
    quote_pair(paper)
    assert beta.run_single_beta_cycle(paper.settings, eod_only=True).status == "STALE_EXIT_CANCELED"
    paper.trader.cancel_order_by_id.assert_called_once_with("replacement")
    paper.opened.clear()
    prior.status = "canceled"
    paper.closed.append(prior)
    paper.trader.submit_order.return_value = SimpleNamespace(id="eod-retry")
    second = beta.run_single_beta_cycle(paper.settings, eod_only=True)
    assert second.status == "EOD_FLATTENED" and second.receipt_fingerprint
    order = paper.trader.submit_order.call_args.kwargs["order_data"]
    assert (order.qty, order.limit_price) == (2, -.98)
    [pending] = pending_protective_exits(paper.journal.read(ACCOUNT))
    assert (pending["order_id"], pending["previous_order_id"], pending["retry_count"]) == ("eod-retry", "replacement", 1)

@pytest.mark.parametrize("mismatch", ["legs", "quantity"])
def test_eod_partial_cancellation_checks_journaled_identity(paper, mismatch):
    paper.clock.timestamp = CLOSE-timedelta(minutes=5)
    quote_pair(paper)
    assert beta.run_single_beta_cycle(paper.settings, eod_only=True).status == "EOD_FLATTENED"

    prior = spread_order("replacement", status="partially_filled", filled=1)
    prior.client_order_id = "ll-beta-out-eod"
    prior.submitted_at = paper.clock.timestamp
    paper.clock.timestamp += timedelta(seconds=11)
    prior.filled_at = paper.clock.timestamp - timedelta(seconds=3)
    entry = paper.closed[0]
    if mismatch == "legs":
        symbols = ("SPY240105C00480000", "SPY240105C00485000")
        for i, symbol in enumerate(symbols):
            prior.legs[i].symbol = entry.legs[i].symbol = symbol
    else:
        symbols = LONG, SHORT
        prior.qty = entry.qty = entry.filled_qty = "4"
        for leg in entry.legs:
            leg.filled_qty = "4"
    remaining = int(prior.qty) - 1
    paper.trader.get_all_positions.return_value = [
        position(symbols[0], remaining), position(symbols[1], -remaining),
    ]
    paper.trader.get_order_by_id.return_value = prior
    paper.opened[:] = [prior]

    held = beta.run_single_beta_cycle(paper.settings, eod_only=True)
    assert held.status == "HOLD" and held.reason == "spread_close_pending"
    paper.trader.cancel_order_by_id.assert_not_called()
    paper.trader.submit_order.assert_called_once()
    [pending] = pending_protective_exits(paper.journal.read(ACCOUNT))
    assert (pending["long_symbol"], pending["short_symbol"], pending["contracts"]) == (LONG, SHORT, 3)

def test_stop_intent_survives_rejected_gateway_recheck_and_restart(paper, monkeypatch):
    quote_pair(paper, long_bid="1.65")
    with monkeypatch.context() as patch:
        # The quote passes signal evaluation, then ages out during the gateway's final check.
        patch.setattr(beta, "monotonic", Mock(side_effect=[0, 61]))
        denied = beta.monitor_beta_share_exits(paper.settings, {}, protective_only=True, option_profit_state={})
    assert denied.status == "HOLD" and denied.reason == "spread_exit_escalation_required"
    paper.trader.submit_order.assert_not_called()

    paper.quotes.get_option_latest_quote.return_value = None
    still_out = beta.monitor_beta_share_exits(paper.settings, {}, protective_only=True, option_profit_state={})
    assert still_out.status == "HOLD" and still_out.reason == "spread_exit_escalation_required"
    assert audit_rows(paper)[-1]["exit_trigger"] == "RISK_STOP_EXIT"
    # One-shot entries cannot jump ahead of the latch.
    assert beta.run_single_beta_cycle(paper.settings).reason == "spread_close_pending"

    quote_pair(paper, long_bid="2.00")
    retried = beta.monitor_beta_share_exits(paper.settings, {}, protective_only=True, option_profit_state={})
    assert retried.status == "RISK_STOP_EXIT" and retried.receipt_fingerprint
    assert retried.authority_status == "AUTHORIZED"
    observe_flat = Mock()
    observing = replace(paper.settings, protective_flat_observer=observe_flat)
    # OPEN and direct order confirmation may lag the submission.
    paper.trader.get_order_by_id.side_effect = Timeout("synthetic order read outage")
    waiting = beta.monitor_beta_share_exits(observing, {}, protective_only=True, option_profit_state={})
    assert waiting.reason == "spread_close_pending"
    observe_flat.assert_not_called()
    paper.trader.submit_order.assert_called_once()
    paper.trader.get_order_by_id.side_effect = None
    paper.trader.get_order_by_id.return_value = spread_order("replacement")
    paper.closed.append(paper.trader.get_order_by_id.return_value)
    paper.trader.get_all_positions.return_value = []
    assert beta.monitor_beta_share_exits(observing, {}, protective_only=True, option_profit_state={}) is None
    observe_flat.assert_called_once_with()
    assert not pending_protective_exits(paper.journal.read(ACCOUNT))
    paper.trader.submit_order.assert_called_once()



@pytest.mark.parametrize("submit_during_monitor", [False, True], ids=["after-trigger", "before-trigger"])
def test_restored_intent_requires_matching_broker_fills_to_reconcile_external_close(paper, monkeypatch, submit_during_monitor):
    from lockean_lite.trade_journal import pending_protective_exit_intents

    quote_pair(paper, long_bid="1.65")
    read_close_quote = beta._close_quote
    manual = spread_order("manual-close")
    manual.submitted_at = paper.clock.timestamp + timedelta(seconds=1)

    def advance_before_latching(*args):
        evidence = read_close_quote(*args)
        paper.clock.timestamp += timedelta(seconds=2)
        paper.opened.append(manual)
        return evidence

    with monkeypatch.context() as patch:
        if submit_during_monitor:
            patch.setattr(beta, "_close_quote", advance_before_latching)
        patch.setattr(beta, "monotonic", Mock(side_effect=[0, 61]))
        denied = beta.monitor_beta_share_exits(paper.settings, {}, protective_only=True, option_profit_state={})
    expected = "spread_close_pending" if submit_during_monitor else "spread_exit_escalation_required"
    assert denied.reason == expected
    paper.trader.submit_order.assert_not_called()
    paper.opened.clear()

    observer = Mock()
    observing = replace(paper.settings, protective_flat_observer=observer)
    paper.clock.timestamp += timedelta(seconds=5)
    manual.filled_at = paper.clock.timestamp - timedelta(seconds=1)
    paper.trader.get_all_positions.return_value = []
    paper.closed.append(manual)
    manual.legs[0].filled_qty = "2"
    held = beta.monitor_beta_share_exits(observing, {}, protective_only=True, option_profit_state={})
    assert held.reason == "spread_close_pending"
    observer.assert_not_called()

    manual.legs[0].filled_qty = "3"
    paper.opened.append(spread_order("working", status="new", filled=0))
    assert beta.monitor_beta_share_exits(observing, {}, protective_only=True, option_profit_state={}).reason == "spread_close_pending"
    observer.assert_not_called()
    paper.opened.clear()
    assert beta.monitor_beta_share_exits(observing, {}, protective_only=True, option_profit_state={}) is None
    assert not pending_protective_exit_intents(paper.journal.read(ACCOUNT))
    assert beta.monitor_beta_share_exits(paper.settings, {}, protective_only=True, option_profit_state={}) is None
    observer.assert_called_once_with()
    paper.trader.submit_order.assert_not_called()



@pytest.mark.parametrize("evidence", [
    "accepted_unfilled", "partial", "competing_order", "orphan",
    "positions_unavailable", "order_unavailable", "journal_unavailable", "verified_flat",
    "accepted_share", "verified_flat_share", "intentional_carry", "orphan_opted_out",
    "verified_share_retry", "share_retry_quantity_mismatch", "share_retry_overlap", "local_share_protection",
    "wrong_share_symbol", "wrong_share_quantity",
])
def test_profile_completion_reconciles_protective_obligations_after_restart(
    paper, monkeypatch, tmp_path, evidence,
):
    from io import StringIO

    from lockean_lite import session_launcher
    from lockean_lite.automation.notification import build_notification_payload
    from lockean_lite.automation.session_watchdog import (
        AlertLedger, discover_session_evidence, dispatch_new_alerts, evaluate_session_health,
    )
    from lockean_lite.backtest_runner import resolve_strategy
    from lockean_lite.decision_report import BetaCycleReport
    from lockean_lite.session_sync import StrategyProfile
    from lockean_lite.trade_journal import pending_protective_exit_intents, protective_exit_intent_event

    before_close = CLOSE - timedelta(minutes=1)
    initial_clock = SimpleNamespace(is_open=True, timestamp=before_close, next_close=CLOSE)
    closed_clock = SimpleNamespace(is_open=False, timestamp=CLOSE, next_close=CLOSE)
    market_date = CLOSE.date()
    paper.trader.get_all_positions.return_value = []
    prior = spread_order("accepted-paper-option-id")
    known_order = evidence in {"accepted_unfilled", "partial", "order_unavailable", "verified_flat"}
    if known_order:
        state = beta.OptionProfitState(
            Decimal(0), False, False, "EOD_FLATTENED",
            beta.PendingOptionClose(prior.id, LONG, SHORT, 3),
        )
        identity = frozenset({LONG, SHORT}), frozenset({"original-entry"}), Decimal(1)
        paper.journal.append(ACCOUNT, [protective_exit_event(identity, state, "submitted", before_close)])
        paper.trader.get_order_by_id.return_value = prior

    if evidence == "accepted_unfilled":
        prior.status = "new"
        prior.filled_qty = "0"
        paper.opened.append(prior)
        paper.trader.get_all_positions.return_value = [position(LONG, 3), position(SHORT, -3)]
    elif evidence == "partial":
        # Broker OPEN and holdings can lag. The known order alone disproves flatness.
        prior.status = "partially_filled"
        prior.filled_qty = "1"
        for leg in prior.legs:
            leg.filled_qty = "1"
    elif evidence == "competing_order":
        spread = SimpleNamespace(long_symbol=LONG, short_symbol=SHORT, contracts=3,
                                 entry_debit_per_contract=Decimal(1))
        paper.journal.append(ACCOUNT, [protective_exit_intent_event(
            "restart-intent", spread, frozenset({"original-entry"}), "RISK_STOP_EXIT",
            before_close - timedelta(seconds=1), before_close - timedelta(seconds=2),
        )])
        paper.opened.append(spread_order("competing-order", filled=0, status="new"))
    elif evidence in {"orphan", "orphan_opted_out"}:
        paper.trader.get_all_positions.return_value = [position(ORPHAN, -1)]
    elif evidence == "positions_unavailable":
        paper.trader.get_all_positions.side_effect = Timeout(SECRET)
    elif evidence == "order_unavailable":
        paper.trader.get_order_by_id.side_effect = Timeout(SECRET)
    elif evidence == "verified_flat":
        paper.closed.append(prior)
    elif evidence in {"accepted_share", "verified_flat_share", "wrong_share_symbol", "wrong_share_quantity"}:
        order_id = "accepted-paper-share-id"
        paper.journal.append(ACCOUNT, [{
            "kind": "decision", "event_id": "paper-share-close", "at": before_close.isoformat(),
            "order": journal_id(order_id), "share_close_order_hashes": [journal_id(order_id)],
            "authority": "AUTHORIZED", "status": "EOD_FLATTENED", "share_symbol": "SH", "share_quantity": "3",
        }])
        if evidence != "accepted_share":
            broker_symbol = "SPY" if evidence == "wrong_share_symbol" else "SH"
            broker_qty = "2" if evidence == "wrong_share_quantity" else "3"
            paper.closed.append(SimpleNamespace(
                id=order_id, symbol=broker_symbol, side="sell", position_intent="sell_to_close",
                status="filled", qty=broker_qty, filled_qty=broker_qty,
                submitted_at=before_close, filled_at=CLOSE-timedelta(seconds=5),
            ))
    elif evidence in {"verified_share_retry", "share_retry_quantity_mismatch", "share_retry_overlap"}:
        first_at = before_close - timedelta(minutes=1)
        retry_at = before_close
        qty = "1" if evidence == "share_retry_quantity_mismatch" else "2"
        cancel_at = retry_at + timedelta(seconds=1) if evidence == "share_retry_overlap" else retry_at - timedelta(seconds=1)
        for order in (
            SimpleNamespace(id="first-sell", status="canceled", qty="3", filled_qty="1",
                            submitted_at=first_at, canceled_at=cancel_at),
            SimpleNamespace(id="retry-sell", status="filled", qty=qty, filled_qty=qty,
                            submitted_at=retry_at, filled_at=retry_at+timedelta(seconds=1)),
        ):
            order.symbol, order.side, order.position_intent = "SH", "sell", "sell_to_close"
            paper.closed.append(order)
            paper.journal.append(ACCOUNT, [{
                "kind": "decision", "event_id": journal_id(order.id), "at": order.submitted_at.isoformat(),
                "order": journal_id(order.id), "share_close_order_hashes": [journal_id(order.id)],
                "authority": "AUTHORIZED", "status": "RISK_STOP_EXIT",
            }])
    elif evidence == "intentional_carry":
        paper.trader.get_all_positions.return_value = [position(LONG, 3), position(SHORT, -3)]
    elif evidence == "local_share_protection":
        paper.trader.get_all_positions.return_value = [position("SH", 3)]

    carry_modes = {"intentional_carry", "orphan_opted_out", "local_share_protection"}
    settings = replace(paper.settings, auto_flatten_eod=evidence not in carry_modes)
    profile = StrategyProfile.from_config(resolve_strategy("auto_regime"), settings)
    creds = SimpleNamespace(api_key="fixture-key", secret_key=SECRET)
    automation = tmp_path / "automation"
    (automation / "state").mkdir(parents=True)
    for marker in ("started", "completed"):
        (automation / "state" / f"{marker}_{market_date.isoformat()}.json").write_text("{}")
    logger = Mock(return_value=BetaCycleReport("HOLD", "synthetic_last_cycle", "Synthetic cycle"))
    monkeypatch.setattr(session_launcher, "sleep", Mock())
    delivered = []
    summaries = []

    for start in (before_close - timedelta(minutes=1), before_close):
        # A new launcher state and new watchdog instance use the existing journal and alert ledger.
        paper.trader.get_clock.side_effect = None
        paper.trader.get_clock.return_value = initial_clock
        original_read = paper.journal.read

        def complete_cycle(*_args, **kwargs):
            paper.trader.get_clock.return_value = closed_clock
            if evidence == "local_share_protection":
                kwargs["profit_state"]["SH"] = SimpleNamespace(protective_sells=(("missing-sell", Decimal(3)),))
            if evidence == "journal_unavailable":
                monkeypatch.setattr(paper.journal, "read", Mock(side_effect=OSError(SECRET)))
            return logger()

        monkeypatch.setattr(session_launcher, "run_single_beta_cycle", complete_cycle)
        monkeypatch.setattr(session_launcher, "monitor_beta_share_exits", complete_cycle)
        code, path = session_launcher.run_logged_session(
            repo_root=tmp_path, day_number=1, completed_through=market_date-timedelta(days=1),
            expiration=market_date, now=start, console=StringIO(),
            session_main=lambda _: session_launcher.run_adaptive_session(
                paper.trader, creds, profile, paper.journal, ACCOUNT, market_date, None,
            ),
        )
        summaries.append(path.read_text(encoding="utf-8"))
        if evidence == "journal_unavailable":
            monkeypatch.setattr(paper.journal, "read", original_read)
        assert code == (1 if evidence == "journal_unavailable" else 0)
        events = evaluate_session_health(
            now=CLOSE + timedelta(minutes=1), market_date=market_date,
            market_open=CLOSE-timedelta(hours=6, minutes=30), market_close=CLOSE,
            evidence=discover_session_evidence(repo_root=tmp_path, automation_root=automation, market_date=market_date),
            heartbeat_timeout=timedelta(minutes=3), completion_grace=timedelta(minutes=15),
        )
        dispatch_new_alerts(
            events, market_date=market_date, ledger=AlertLedger(tmp_path / "delivery.json"),
            sender=lambda event, day: delivered.append(
                (event.code, build_notification_payload(event, market_date=day.isoformat()))
            ),
        )

    flat = evidence in {"verified_flat", "verified_flat_share", "verified_share_retry"}
    expected_codes = []
    if not flat and evidence != "intentional_carry":
        expected_codes.append("protective_exit_unresolved_at_completion")
    if evidence == "journal_unavailable":
        expected_codes.append("unexpected_terminal")
    for log in summaries:
        if evidence == "intentional_carry":
            assert "PROFILE PROTECTIVE EXIT AT COMPLETION:" not in log
        else:
            state = "RECONCILED FLAT" if flat else "UNRESOLVED"
            assert f"PROFILE PROTECTIVE EXIT AT COMPLETION: {state}" in log
        assert SECRET not in log and "accepted-paper-option-id" not in log and "accepted-paper-share-id" not in log
    assert [code for code, _ in delivered] == expected_codes
    assert SECRET not in repr(delivered) and "accepted-paper-" not in repr(delivered)
    records = paper.journal.read(ACCOUNT)
    if known_order:
        assert bool(pending_protective_exits(records)) is not flat
    if evidence == "competing_order":
        assert pending_protective_exit_intents(records)
    paper.trader.submit_order.assert_not_called()
    paper.trader.cancel_order_by_id.assert_not_called()
