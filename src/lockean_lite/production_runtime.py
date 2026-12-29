import json
import os
from dataclasses import dataclass, replace
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Callable
from uuid import uuid4

from alpaca.data.historical import (
    OptionHistoricalDataClient,
    StockHistoricalDataClient,
)

from lockean_lite.ai_recommendation_provider import (
    StructuredAIRecommendationProvider,
)
from lockean_lite.agent_market_context import (
    build_agent_market_context,
)
from lockean_lite.alpaca_account_reader import (
    read_paper_account_snapshot_from_environment,
)
from lockean_lite.alpaca_client_factory import (
    create_paper_trading_client_from_environment,
)
from lockean_lite.alpaca_credentials import (
    load_alpaca_credentials_from_environment,
)
from lockean_lite.alpaca_option_quote_adapter import (
    EMPTY_OPTION_CHAIN, OptionDiscoveryError, read_spy_directional_candidate_quotes,
)
from lockean_lite.autonomous_cycle import (
    AutonomousTradeCycleResult,
    run_autonomous_trade_cycle,
)
from lockean_lite.entry_portfolio_policy import (
    evaluate_entry_proposal_policy,
)
from lockean_lite.evidence_ingestion import (
    read_cboe_vix_daily_evidence,
    read_spy_daily_evidence,
)
from lockean_lite.evidence_validation import validate_market_evidence_for_proposal
from lockean_lite.execution_gateway import (
    PaperExecutionGateway,
)
from lockean_lite.intraday_market_context import (
    read_spy_intraday_context,
)
from lockean_lite.lockean_authority import (
    LockeanAuthority,
)
from lockean_lite.openai_recommendation_model import (
    create_openai_recommendation_model,
)
from lockean_lite.paper_account_snapshot import create_paper_account_snapshot
from lockean_lite.paper_portfolio_snapshot import (
    read_live_paper_portfolio_snapshot,
)
from lockean_lite.portfolio_gate import (
    PortfolioEntryDecision,
    _committed_spread_units,
    evaluate_session_stop_loss_capacity,
)
from lockean_lite.profit_first_entry_policy import (
    evaluate_profit_first_entry,
    evaluate_profit_first_market_context,
)
from lockean_lite.safe_error_reporting import (
    safe_exception_reason,
)
from lockean_lite.session_loss_loop_policy import (
    evaluate_session_loss_loop_proposal,
)
from lockean_lite.vix_history_source import (
    ResilientVixHistorySource,
    fetch_official_vix_history,
)


DEFAULT_STRIKE_WINDOW = Decimal("20")
DEFAULT_HISTORY_START = datetime(
    2025,
    1,
    1,
    tzinfo=timezone.utc,
)
DEFAULT_MAXIMUM_SAME_STRUCTURE_UNITS = 2
DEFAULT_VIX_CACHE_MAX_AGE_SECONDS = 900

_DEFAULT_VIX_SOURCE = None
_DEFAULT_VIX_FETCHER_ID = None


@dataclass(frozen=True, repr=False)
class SessionCycleClients:
    trading: object
    stock_data: object
    option_data: object
    model: Callable[[str], str]
    check_entry: Callable[[], PortfolioEntryDecision]
    route_bearish: Callable[[], None] | None = None
    beta_sizer: Callable | None = None
    beta_cap: int | None = None
    shares_only: bool = False
    observe_quotes: Callable | None = None
    allow_empty_chain: bool = False
    beta_pdt_swing: bool = False
    observe_spy_price: Callable | None = None
    option_quote_clock: Callable[[], datetime] | None = None
    vertical_risk_provider: Callable | None = None
    observe_vix: Callable | None = None


@dataclass(frozen=True)
class ProfitFirstSpreadRisk:
    stop_loss_pct: Decimal
    daily_loss_limit_usd: Decimal
    maximum_open_spreads: int


def _get_default_vix_source():
    global _DEFAULT_VIX_SOURCE
    global _DEFAULT_VIX_FETCHER_ID

    fetcher_id = id(fetch_official_vix_history)
    if (
        _DEFAULT_VIX_SOURCE is None
        or _DEFAULT_VIX_FETCHER_ID != fetcher_id
    ):
        _DEFAULT_VIX_SOURCE = ResilientVixHistorySource(
            fetcher=fetch_official_vix_history,
            maximum_cache_age_seconds=(
                DEFAULT_VIX_CACHE_MAX_AGE_SECONDS
            ),
        )
        _DEFAULT_VIX_FETCHER_ID = fetcher_id

    return _DEFAULT_VIX_SOURCE


def run_live_production_autonomous_cycle(
    *,
    completed_through: date,
    expiration: date,
    maximum_allowed_loss: Decimal,
    authorization_signing_key: bytes,
    proposal_id_provider=None,
    agent_activity_mode: str = "balanced",
    maximum_same_structure_units: int = DEFAULT_MAXIMUM_SAME_STRUCTURE_UNITS,
    vix_history_source=None,
    loss_loop_state=None,
    loss_loop_state_provider=None,
    session_clients: SessionCycleClients | None = None,
    require_profit_first_trend: bool = True,
    profit_first_risk: ProfitFirstSpreadRisk | None = None,
):
    if not authorization_signing_key:
        raise ValueError(
            "authorization_signing_key_required"
        )
    if not require_profit_first_trend and session_clients is None:
        raise ValueError("optional_profit_first_prefilter_requires_beta_session")

    if session_clients is None:
        credentials = load_alpaca_credentials_from_environment()
        stock_client = StockHistoricalDataClient(credentials.api_key, credentials.secret_key)
    else:
        stock_client = session_clients.stock_data

    source = (
        vix_history_source
        if vix_history_source is not None
        else _get_default_vix_source()
    )
    vix_read = source.read()

    spy_evidence = read_spy_daily_evidence(
        client=stock_client,
        completed_through=completed_through,
        start=DEFAULT_HISTORY_START,
    )

    vix_evidence = (
        read_cboe_vix_daily_evidence(
            csv_text=vix_read.csv_text,
            completed_through=completed_through,
        )
    )

    try:
        intraday_context = read_spy_intraday_context(
            client=stock_client,
        )
        intraday_status = intraday_context.get(
            "intraday_status",
            "UNKNOWN",
        ).lower()
        intraday_reason = intraday_context.get(
            "intraday_reason",
            "alpaca_iex_minute",
        )
        intraday_diagnostic = (
            f"intraday_context={intraday_status}:{intraday_reason}"
        )
    except Exception as error:
        intraday_reason = safe_exception_reason(error)
        intraday_context = {
            "intraday_status": "UNAVAILABLE",
            "intraday_source": "unavailable",
            "intraday_error": intraday_reason,
        }
        intraday_diagnostic = (
            "intraday_context=unavailable:"
            f"{intraday_reason}"
        )

    result = run_production_autonomous_cycle(
        spy_evidence=spy_evidence,
        vix_evidence=vix_evidence,
        intraday_context=intraday_context,
        expiration=expiration,
        maximum_allowed_loss=(
            maximum_allowed_loss
        ),
        authorization_signing_key=(
            authorization_signing_key
        ),
        proposal_id_provider=(
            proposal_id_provider
        ),
        agent_activity_mode=(
            agent_activity_mode
        ),
        maximum_same_structure_units=(
            maximum_same_structure_units
        ),
        loss_loop_state=loss_loop_state,
        loss_loop_state_provider=loss_loop_state_provider,
        **({"session_clients": session_clients} if session_clients is not None else {}),
        **({"profit_first_risk": profit_first_risk} if profit_first_risk is not None else {}),
        **({"require_profit_first_trend": False} if not require_profit_first_trend else {}),
    )

    if isinstance(result, AutonomousTradeCycleResult):
        vix_diagnostic = (
            f"vix_source={vix_read.mode}:"
            f"cache_age_seconds={vix_read.cache_age_seconds}"
        )
        return replace(
            result,
            diagnostics=(
                result.diagnostics
                + (
                    vix_diagnostic,
                    intraday_diagnostic,
                )
            ),
        )

    return result


def run_production_autonomous_cycle(
    *,
    spy_evidence,
    vix_evidence,
    expiration: date,
    maximum_allowed_loss: Decimal,
    authorization_signing_key: bytes,
    proposal_id_provider=None,
    strike_window: Decimal = DEFAULT_STRIKE_WINDOW,
    agent_activity_mode: str = "balanced",
    maximum_same_structure_units: int = DEFAULT_MAXIMUM_SAME_STRUCTURE_UNITS,
    intraday_context: dict[str, str] | None = None,
    loss_loop_state=None,
    loss_loop_state_provider=None,
    session_clients: SessionCycleClients | None = None,
    require_profit_first_trend: bool = True,
    profit_first_risk: ProfitFirstSpreadRisk | None = None,
):
    if not authorization_signing_key:
        raise ValueError(
            "authorization_signing_key_required"
        )
    if not require_profit_first_trend and session_clients is None:
        raise ValueError("optional_profit_first_prefilter_requires_beta_session")

    if maximum_same_structure_units <= 0:
        raise ValueError(
            "maximum_same_structure_units_must_be_positive"
        )

    if proposal_id_provider is None:
        proposal_id_provider = (
            lambda: str(uuid4())
        )

    if session_clients is None:
        trading_client = create_paper_trading_client_from_environment()
        option_data_client = OptionHistoricalDataClient(
            os.environ["ALPACA_API_KEY"], os.environ["ALPACA_SECRET_KEY"],
        )
        model = create_openai_recommendation_model()
        if profit_first_risk is not None:
            original_model = model
            target_cap = min(5, profit_first_risk.maximum_open_spreads, maximum_same_structure_units)

            def model(prompt):
                return original_model(prompt + f"\nSuggest an integer target of 1 to {target_cap} contracts. "
                                      "The independent risk checks determine the allowed quantity.")
        account_snapshot_provider = read_paper_account_snapshot_from_environment
    else:
        trading_client = session_clients.trading
        option_data_client = session_clients.option_data
        model = session_clients.model

        def account_snapshot_provider():
            return create_paper_account_snapshot(trading_client.get_account())

    provider_kwargs = {
        "proposal_id_provider": (
            proposal_id_provider
        ),
        "model_callable": model,
        "maximum_allowed_loss": (
            maximum_allowed_loss
        ),
    }

    recommendation_mode = agent_activity_mode
    if agent_activity_mode == "profit_first" and not require_profit_first_trend:
        recommendation_mode = "balanced"
    if recommendation_mode != "balanced":
        provider_kwargs["activity_mode"] = recommendation_mode

    recommendation_provider = (
        StructuredAIRecommendationProvider(
            **provider_kwargs
        )
    )

    latest_spy_close = (
        spy_evidence.bars[-1].close
    )
    if session_clients is not None and session_clients.observe_vix is not None:
        session_clients.observe_vix(vix_evidence.bars[-1].close if vix_evidence.bars else None)

    if session_clients is not None and session_clients.observe_spy_price is not None:
        latest_spy_close = session_clients.observe_spy_price(latest_spy_close, intraday_context or {})

    minimum_strike = (
        latest_spy_close
        - strike_window
    ).quantize(
        Decimal("1")
    )

    maximum_strike = (
        latest_spy_close
        + strike_window
    ).quantize(
        Decimal("1")
    )

    profit_first_market_context = None
    if agent_activity_mode == "profit_first" and require_profit_first_trend:
        profit_first_market_context = build_agent_market_context(
            spy_evidence=spy_evidence,
            vix_evidence=vix_evidence,
            intraday_context=intraday_context,
        )

    quotes_for_sizing = ()

    def candidate_quotes_provider():
        nonlocal quotes_for_sizing
        if session_clients and session_clients.beta_cap is not None:
            # Validate shared SPY/VIX evidence before dispatch, including ETF-only signals.
            from lockean_lite.trade_proposal import TradeProposal
            evidence = validate_market_evidence_for_proposal(
                proposal=TradeProposal("preflight", "SPY", "preflight", 1),
                spy_evidence=spy_evidence, vix_evidence=vix_evidence,
            )
            if not evidence.accepted:
                raise ValueError(evidence.reason)
        if session_clients is not None and session_clients.shares_only:
            return ()
        quote_clock = session_clients.option_quote_clock if session_clients else None
        try:
            quotes = read_spy_directional_candidate_quotes(
                trading_client=trading_client, option_data_client=option_data_client,
                expiration=expiration, minimum_strike=minimum_strike, maximum_strike=maximum_strike,
                **({"quote_clock": quote_clock} if quote_clock is not None else {}),
            )
        except OptionDiscoveryError as error:
            if not (quote_clock is not None and session_clients.allow_empty_chain and str(error) == EMPTY_OPTION_CHAIN):
                raise
            quotes = ()
        if session_clients and session_clients.observe_quotes:
            session_clients.observe_quotes(quotes)
        quotes_for_sizing = quotes
        return quotes

    def current_loss_loop():
        return loss_loop_state_provider() if loss_loop_state_provider is not None else loss_loop_state

    def proposal_policy_checker(proposal, candidate_quotes):
        if (
            session_clients is not None and session_clients.route_bearish is not None
            and len(proposal.legs) == 2 and all(leg.option_type == "put" for leg in proposal.legs)
        ):
            evidence = validate_market_evidence_for_proposal(
                proposal=proposal, spy_evidence=spy_evidence, vix_evidence=vix_evidence,
            )
            if not evidence.accepted:
                return PortfolioEntryDecision(False, evidence.reason)
            session_clients.route_bearish()
        if agent_activity_mode == "profit_first":
            profit_decision = evaluate_profit_first_entry(
                proposal=proposal,
                market_context=profit_first_market_context or {},
                **({"require_market_context": False} if not require_profit_first_trend else {}),
            )
            if not profit_decision.allowed:
                return profit_decision

        portfolio_snapshot = read_live_paper_portfolio_snapshot(
            trading_client=trading_client,
        )
        portfolio_decision = evaluate_entry_proposal_policy(
            proposal=proposal,
            candidate_quotes=candidate_quotes,
            snapshot=portfolio_snapshot,
            maximum_same_structure_units=(
                maximum_same_structure_units
            ),
        )
        if not portfolio_decision.allowed:
            return portfolio_decision
        refreshed_loss_loop_state = current_loss_loop()
        if refreshed_loss_loop_state is None:
            return portfolio_decision
        capacity_decision = evaluate_session_stop_loss_capacity(
            snapshot=portfolio_snapshot,
            remaining_capacity=(
                refreshed_loss_loop_state.remaining_stop_loss_capacity
            ),
        )
        if not capacity_decision.allowed:
            return capacity_decision
        if (profit_first_risk is not None
                and _committed_spread_units(portfolio_snapshot) + proposal.contracts
                > refreshed_loss_loop_state.remaining_stop_loss_capacity):
            return PortfolioEntryDecision(False, "session_stop_loss_capacity_reached")
        return evaluate_session_loss_loop_proposal(
            proposal=proposal,
            state=refreshed_loss_loop_state,
        )

    sized = None
    sizing_audit = {}

    def legacy_vertical_risk(proposal):
        # Import locally because the beta session composes this runtime.
        from lockean_lite.beta_session import _fresh_option, _market_entry_check, read_dynamic_spread_risk
        from lockean_lite.proposal_pricing import derive_bull_call_spread_limit_debit
        from lockean_lite.risk_policy import positive_decimal

        market, now = _market_entry_check(trading_client)
        if not market.allowed or now is None:
            raise ValueError(market.reason)
        buy, sell = (next(leg for leg in proposal.legs if leg.side == side) for side in ("buy", "sell"))
        pair = []
        for leg in (buy, sell):
            matches = [q for q in quotes_for_sizing if (q.underlying_symbol, q.option_type, q.expiration, q.strike)
                       == (proposal.symbol, leg.option_type, leg.expiration, leg.strike)]
            if len(matches) != 1 or not _fresh_option(matches[0].quote_timestamp, now):
                raise ValueError("option_quote_stale")
            pair.append(matches[0])
        debit = derive_bull_call_spread_limit_debit(
            symbol=proposal.symbol, buy_leg=buy, sell_leg=sell, buy_quote=pair[0], sell_quote=pair[1],
        )
        vix = positive_decimal(vix_evidence.bars[-1].close) if vix_evidence.bars else None
        risk = read_dynamic_spread_risk(
            trading_client, now, trusted_net_debit=debit, stop_loss_pct=profit_first_risk.stop_loss_pct,
            hard_proposal_max_loss_usd=maximum_allowed_loss, daily_loss_limit_usd=profit_first_risk.daily_loss_limit_usd,
            max_contracts_cap=target_cap, elevated_volatility=vix is None or vix >= 22,
        )
        sizing_audit.update(risk.evaluate().budget_fields(risk.confirmed_session_stops))
        return risk

    def legacy_size(proposal):
        nonlocal sized
        sizing_audit["proposed_contracts"] = proposal.contracts
        risk = legacy_vertical_risk(proposal)
        snapshot = read_live_paper_portfolio_snapshot(trading_client=trading_client)
        committed = _committed_spread_units(snapshot)
        remaining = profit_first_risk.maximum_open_spreads - committed
        loss_loop = current_loss_loop()
        if loss_loop is not None:
            stop_capacity = loss_loop.remaining_stop_loss_capacity - committed
            if stop_capacity <= 0:
                raise ValueError("session_stop_loss_capacity_reached")
            remaining = min(remaining, stop_capacity)
        cash_capacity = int(snapshot.options_buying_power // (risk.trusted_net_debit * 100))
        quantity = max(0, min(risk.evaluate().quantity, remaining, cash_capacity, proposal.contracts))
        sizing_audit["sized_contracts"] = quantity
        if not quantity:
            if risk.confirmed_session_stops >= 2:
                raise ValueError("session_stop_loss_limit_reached")
            raise ValueError("dynamic_contract_limit_exceeded")
        sized = replace(proposal, contracts=quantity, net_debit=risk.trusted_net_debit)
        return sized

    def legacy_recheck():
        from lockean_lite.beta_session import _fresh_option, _market_entry_check

        try:
            risk = legacy_vertical_risk(sized)
            if risk.trusted_net_debit != sized.net_debit or sized.contracts > risk.evaluate().quantity:
                return PortfolioEntryDecision(False, "dynamic_contract_limit_exceeded")
            snapshot = read_live_paper_portfolio_snapshot(trading_client=trading_client)
            if _committed_spread_units(snapshot) + sized.contracts > profit_first_risk.maximum_open_spreads:
                return PortfolioEntryDecision(False, "portfolio_spread_limit_reached")
            if sized.net_debit * sized.contracts * 100 > snapshot.options_buying_power:
                return PortfolioEntryDecision(False, "insufficient_options_buying_power")
            decision = proposal_policy_checker(sized, quotes_for_sizing)
            if not decision.allowed:
                return decision
            market, now = _market_entry_check(trading_client)
            if market.allowed and not all(
                _fresh_option(q.quote_timestamp, now) for q in quotes_for_sizing
                if any((q.option_type, q.expiration, q.strike) == (leg.option_type, leg.expiration, leg.strike)
                       for leg in sized.legs)
            ):
                return PortfolioEntryDecision(False, "option_quote_stale")
            return market
        except Exception:
            return PortfolioEntryDecision(False, "dynamic_risk_evidence_unavailable")

    if profit_first_risk is not None and (session_clients is not None or agent_activity_mode != "profit_first"):
        raise ValueError("invalid_profit_first_risk_mode")
    beta_cap = session_clients.beta_cap if session_clients is not None else None
    authority = LockeanAuthority(
        **({"beta_contract_cap": beta_cap, "beta_pdt_swing": session_clients.beta_pdt_swing,
            "vertical_risk_provider": session_clients.vertical_risk_provider}
           if beta_cap is not None else {}),
        **({"vertical_risk_provider": legacy_vertical_risk} if profit_first_risk is not None else {}),
        maximum_allowed_loss=(
            maximum_allowed_loss
        ),
        authorization_signing_key=(
            authorization_signing_key
        ),
    )

    execution_gateway = (
        PaperExecutionGateway(
            client=trading_client,
            signing_key=(
                authorization_signing_key
            ),
            **({"before_submit": session_clients.check_entry} if session_clients is not None else {}),
            **({"before_submit": legacy_recheck} if profit_first_risk is not None else {}),
        )
    )

    result = run_autonomous_trade_cycle(
        **({"beta_sizer": session_clients.beta_sizer} if beta_cap is not None else {}),
        **({"beta_sizer": legacy_size} if profit_first_risk is not None else {}),
        spy_evidence=spy_evidence,
        vix_evidence=vix_evidence,
        intraday_context=intraday_context,
        candidate_quotes_provider=(
            candidate_quotes_provider
        ),
        recommendation_provider=(
            recommendation_provider
        ),
        account_snapshot_provider=account_snapshot_provider,
        authority=authority,
        execution_gateway=(
            execution_gateway
        ),
        proposal_policy_checker=(
            proposal_policy_checker
        ),
        market_context_policy_checker=(
            evaluate_profit_first_market_context
            if agent_activity_mode == "profit_first" and require_profit_first_trend
            else None
        ),
    )
    if sizing_audit:
        sizing_audit["authorized_contracts"] = sized.contracts if sized is not None and result.authority_status == "AUTHORIZED" else 0
        return replace(result, diagnostics=result.diagnostics + (
            "spread_risk=" + json.dumps(sizing_audit, sort_keys=True),
        ))
    return result
