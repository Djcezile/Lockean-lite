"""Run one paper entry cycle with credentials owned by the calling web session."""

from contextlib import ExitStack, suppress
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import partial
from threading import Lock
from uuid import uuid4
from zoneinfo import ZoneInfo

from alpaca.data.historical import OptionHistoricalDataClient, StockHistoricalDataClient
from alpaca.trading.requests import GetCalendarRequest
from openai import APITimeoutError
from requests.exceptions import Timeout

from lockean_lite.alpaca_client_factory import create_paper_trading_client
from lockean_lite.alpaca_credentials import PAPER_ALPACA_URL, PaperEndpointError
from lockean_lite.automation.session_plan import following_friday
from lockean_lite.autonomous_session import DEFAULT_EOD_ENTRY_CUTOFF_MINUTES
from lockean_lite.decision_report import BetaCycleReport
from lockean_lite.execution_gateway import PaperSubmissionUnconfirmed
from lockean_lite.openai_recommendation_model import create_openai_recommendation_model
from lockean_lite.paper_portfolio_snapshot import read_live_paper_portfolio_snapshot
from lockean_lite.portfolio_gate import PortfolioEntryDecision, evaluate_portfolio_entry
from lockean_lite.production_runtime import SessionCycleClients, run_live_production_autonomous_cycle
from lockean_lite.session_loss_loop_policy import read_session_loss_loop_state
from lockean_lite.vix_history_source import ResilientVixHistorySource, fetch_official_vix_history


NEW_YORK = ZoneInfo("America/New_York")
STOP_LOSS_HALT_REASON = "session_stop_loss_limit_reached"
# Serialize same-account cycles inside one server process without storing account IDs.
_ACCOUNT_LOCKS = tuple(Lock() for _ in range(64))

_HOLD_MESSAGES = {
    "portfolio_spread_limit_reached": "The account has reached its open or pending position cap.",
    STOP_LOSS_HALT_REASON: "Session entry halted after confirmed stop-loss",
    "daily_loss_limit_reached": "The account has reached its daily loss halt.",
    "market_closed": "Alpaca reports that the market is closed.",
    "end_of_day_entry_cutoff": "The market is too close to its scheduled close for a new entry.",
    "completed_session_mismatch": "Select the latest completed market session.",
    "expiration_in_past": "Select an expiration on or after the current market date.",
    "agent_declined_trade": "The AI reviewed the evidence and declined a trade.",
}


@dataclass(frozen=True)
class BetaSessionConfig:
    alpaca_key: str = field(default="", repr=False)
    alpaca_secret: str = field(default="", repr=False)
    openai_key: str = field(default="", repr=False)
    symbol: str = "SPY"
    max_position_cap: int = 5
    daily_loss_halt: Decimal = Decimal("750")
    alpaca_base_url: str = field(default=PAPER_ALPACA_URL, repr=False)
    maximum_allowed_loss: Decimal = Decimal("150")


def configure_beta_alpaca_timeouts(client) -> None:
    # alpaca-py 0.44 lacks public request timeout and zero-retry settings.
    client._session.request = partial(client._session.request, timeout=(5, 15))
    client._retry = 0


def _close_client(close) -> None:
    # Preserve the decision report if a transport fails during cleanup.
    with suppress(Exception):
        close()


def _market_entry_check(client) -> tuple[PortfolioEntryDecision, datetime | None]:
    clock = client.get_clock()
    if not clock.is_open:
        return PortfolioEntryDecision(False, "market_closed"), None
    if clock.timestamp.utcoffset() is None or clock.next_close.utcoffset() is None:
        return PortfolioEntryDecision(False, "market_clock_invalid"), None
    if clock.next_close - clock.timestamp <= timedelta(minutes=DEFAULT_EOD_ENTRY_CUTOFF_MINUTES):
        return PortfolioEntryDecision(False, "end_of_day_entry_cutoff"), None
    return PortfolioEntryDecision(True, "market_open"), clock.timestamp.astimezone(NEW_YORK)


def _session_stop_loss_halted(trading_client, now: datetime) -> bool:
    state = read_session_loss_loop_state(
        trading_client=trading_client, now=now, maximum_stop_loss_fills=1,
    )
    return state.halt_all_entries or state.confirmed_stop_loss_fills > 0


def _hold(reason: str, message: str | None = None) -> BetaCycleReport:
    return BetaCycleReport(
        "HOLD", reason, message or _HOLD_MESSAGES.get(
            reason, f"The cycle held at this safety check: {reason.replace('_', ' ')}.",
        ),
    )


def _error_report(error: Exception) -> BetaCycleReport:
    if isinstance(error, PaperEndpointError):
        return _hold("paper_endpoint_required", f"Alpaca trading requires {PAPER_ALPACA_URL}.")
    if isinstance(error, PaperSubmissionUnconfirmed):
        return BetaCycleReport(
            "SUBMISSION_UNCONFIRMED", "paper_submission_unconfirmed",
            "Alpaca did not confirm the order outcome. Check paper orders before retrying.",
            authority_status="AUTHORIZED",
        )
    if isinstance(error, (TimeoutError, Timeout, APITimeoutError)) or isinstance(
        error.__cause__, (TimeoutError, Timeout, APITimeoutError)
    ):
        return _hold("provider_timeout", "A provider request timed out. No new order was attempted.")
    if isinstance(error, ValueError) and str(error) in {
        "ai_recommendation_invalid_json", "ai_recommendation_schema_invalid",
        "ai_model_empty_response",
    }:
        return _hold("ai_invalid_response", "The AI returned an unusable response. No order was attempted.")
    if isinstance(error, ValueError) and str(error) == "ai_model_request_failed":
        return _hold("ai_request_failed", "OpenAI could not complete the request. Check the session key and try again.")
    return _hold("cycle_unavailable", "The paper cycle could not complete. Check the provider connection and session configuration.")


def run_single_beta_cycle(
    config: BetaSessionConfig, *, completed_through: date | None = None,
    expiration: date | None = None,
) -> BetaCycleReport:
    """Evaluate one SPY paper entry using explicit credentials and no scheduler."""
    if not all(isinstance(value, str) and value.strip() for value in (
        config.alpaca_key, config.alpaca_secret,
    )):
        return _hold("missing_alpaca_credentials", "Enter the Alpaca paper API key and secret for this session.")
    if not isinstance(config.openai_key, str) or not config.openai_key.strip():
        return _hold("missing_openai_key", "Enter an OpenAI API key for this session.")
    if not isinstance(config.symbol, str) or config.symbol.strip().upper() != "SPY":
        return _hold("unsupported_symbol", "The paper strategy currently supports SPY only.")
    try:
        daily_loss = Decimal(str(config.daily_loss_halt))
        proposal_limit = Decimal(str(config.maximum_allowed_loss))
    except ArithmeticError:
        return _hold("invalid_risk_limits", "Enter positive risk limits and a per-proposal loss cap of $150 or less.")
    if (
        type(config.max_position_cap) is not int
        or config.max_position_cap <= 0
        or not daily_loss.is_finite()
        or daily_loss <= 0
        or not proposal_limit.is_finite()
        or not 0 < proposal_limit <= Decimal("150")
    ):
        return _hold("invalid_risk_limits", "Enter positive risk limits and a per-proposal loss cap of $150 or less.")
    if any(value is not None and type(value) is not date for value in (completed_through, expiration)):
        return _hold("invalid_dates", "Enter valid completed-session and expiration dates.")

    try:
        with ExitStack() as resources:
            trading = create_paper_trading_client(
                config.alpaca_key, config.alpaca_secret, base_url=config.alpaca_base_url,
            )
            resources.callback(_close_client, trading._session.close)
            configure_beta_alpaca_timeouts(trading)
            account_id = trading.get_account().id
            if not account_id:
                return _hold("account_identity_unavailable")
            lock = _ACCOUNT_LOCKS[hash(account_id) % len(_ACCOUNT_LOCKS)]
            if not lock.acquire(blocking=False):
                return _hold("cycle_busy", "A paper cycle is already running. Try again after it completes.")
            resources.callback(lock.release)

            market, clock_time = _market_entry_check(trading)
            if clock_time is None:
                return _hold(market.reason)
            if _session_stop_loss_halted(trading, clock_time):
                return _hold(STOP_LOSS_HALT_REASON)

            today = clock_time.date()
            calendar = trading.get_calendar(GetCalendarRequest(
                start=today - timedelta(days=14), end=today,
            ))
            prior_sessions = [session.date for session in calendar if session.date < today]
            if not prior_sessions:
                return _hold("completed_session_mismatch")
            if completed_through is None:
                completed_through = max(prior_sessions)
            if max(prior_sessions) != completed_through:
                return _hold("completed_session_mismatch")
            if expiration is None:
                expiration = following_friday(today)
            if expiration < today:
                return _hold("expiration_in_past")

            def portfolio_check():
                return evaluate_portfolio_entry(
                    snapshot=read_live_paper_portfolio_snapshot(trading_client=trading),
                    maximum_open_spreads=config.max_position_cap,
                    maximum_daily_loss=daily_loss,
                )

            def recheck_entry():
                risk = portfolio_check()
                if not risk.allowed:
                    return risk
                market, latest_time = _market_entry_check(trading)
                if latest_time is None:
                    return market
                if latest_time.date() != today:
                    return PortfolioEntryDecision(False, "completed_session_mismatch")
                if _session_stop_loss_halted(trading, latest_time):
                    return PortfolioEntryDecision(False, STOP_LOSS_HALT_REASON)
                return risk

            gate = portfolio_check()
            if not gate.allowed:
                return _hold(gate.reason)

            stock = StockHistoricalDataClient(config.alpaca_key, config.alpaca_secret)
            resources.callback(_close_client, stock._session.close)
            configure_beta_alpaca_timeouts(stock)
            options = OptionHistoricalDataClient(config.alpaca_key, config.alpaca_secret)
            resources.callback(_close_client, options._session.close)
            configure_beta_alpaca_timeouts(options)
            model = create_openai_recommendation_model(api_key=config.openai_key)
            resources.callback(_close_client, model.client.close)
            result = run_live_production_autonomous_cycle(
                completed_through=completed_through,
                expiration=expiration,
                maximum_allowed_loss=proposal_limit,
                authorization_signing_key=uuid4().bytes,
                agent_activity_mode="profit_first",
                session_clients=SessionCycleClients(trading, stock, options, model, recheck_entry),
                vix_history_source=ResilientVixHistorySource(fetcher=fetch_official_vix_history),
            )
            if result.status == "SUBMITTED":
                order_id = result.execution_proof.broker_order_id if result.execution_proof else None
                report = BetaCycleReport(
                    "SUBMITTED", result.reason, "Alpaca accepted a paper order.", order_id,
                )
            else:
                report = _hold(result.reason)
            diagnostics = dict(
                entry.split("=", 1)
                for entry in getattr(result, "diagnostics", ())
                if entry.startswith(("agent_decision=", "agent_rationale="))
            )
            return replace(
                report,
                authority_status=getattr(result, "authority_status", "NOT_REACHED"),
                ai_decision=diagnostics.get("agent_decision"),
                ai_rationale=diagnostics.get("agent_rationale"),
            )
    except Exception as error:
        return _error_report(error)
