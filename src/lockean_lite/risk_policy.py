"""Resolve paper risk targets without changing Authority's hard order caps."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_DOWN


MAX_PROPOSAL_LOSS = Decimal("5000")
MAX_DAILY_LOSS = Decimal("10000")
ACTIVE_EQUITY_MINIMUM = Decimal("25000")
EQUITY_MAX_AGE = timedelta(seconds=30)
CENT = Decimal(".01")
MIN_BETA_OPTION_DEBIT = Decimal(".65")
SAME_DIRECTION_STOP_COOLDOWN = timedelta(minutes=15)
RISK_MODES = {"fixed_dollars", "equity_pct"}
EXECUTION_MODES = {"auto", "pdt_swing", "active_scalp"}


@dataclass(frozen=True, kw_only=True)
class DynamicSpreadRisk:
    trusted_net_debit: Decimal
    stop_loss_pct: Decimal
    daily_loss_limit_usd: Decimal
    base_trade_risk_usd: Decimal = Decimal("150")
    min_gap_risk_fraction: Decimal = Decimal(".50")
    max_contracts_cap: int = 5
    hard_proposal_max_loss_usd: Decimal = Decimal("150")
    confirmed_session_stops: int = 0
    daily_realized_pnl_usd: Decimal = Decimal(0)
    elevated_volatility: bool = False

    def evaluate(self):
        debit, stop, gap, base, hard, realized, daily = (
            Decimal(str(value)) for value in (
                self.trusted_net_debit, self.stop_loss_pct, self.min_gap_risk_fraction,
                self.base_trade_risk_usd, self.hard_proposal_max_loss_usd,
                self.daily_realized_pnl_usd, self.daily_loss_limit_usd,
            )
        )
        if (
            not all(value.is_finite() for value in (debit, stop, gap, base, hard, realized, daily))
            or min(debit, base, hard, daily) <= 0 or not (0 < stop <= 1 and 0 < gap <= 1)
            or type(self.confirmed_session_stops) is not int or self.confirmed_session_stops < 0
            or type(self.max_contracts_cap) is not int or self.max_contracts_cap < 1
            or type(self.elevated_volatility) is not bool
        ):
            raise ValueError("invalid_dynamic_risk_evidence")
        headroom = max(Decimal(0), daily + realized)
        throttles = []
        if self.elevated_volatility:
            base *= Decimal(".50")
            throttles.append("volatility_throttle")
        if self.confirmed_session_stops == 1:
            base *= Decimal(".50")
            throttles.append("post_stop_throttle")
        budget = min(base, headroom)
        if self.confirmed_session_stops >= 2:
            budget = Decimal(0)
            throttles.append("stop_count_halt")
        if not headroom:
            throttles.append("daily_loss_halt")
        maximum_loss = debit * 100
        risk = maximum_loss * max(stop, gap)
        quantity = min(int(budget // risk), int(hard // maximum_loss), self.max_contracts_cap)
        return DynamicContractSizing(quantity, budget, risk, tuple(throttles))


@dataclass(frozen=True)
class DynamicContractSizing:
    quantity: int
    effective_risk_budget: Decimal
    per_contract_risk: Decimal
    active_throttles: tuple[str, ...]

    def budget_fields(self, confirmed_stops):
        return {
            "effective_risk_budget": str(self.effective_risk_budget),
            "per_contract_risk": str(self.per_contract_risk),
            "active_throttles": list(self.active_throttles),
            "confirmed_session_stops": confirmed_stops,
        }


def compute_dynamic_contract_quantity(
    *, trusted_net_debit, stop_loss_pct, daily_loss_limit_usd,
    base_trade_risk_usd=Decimal("150"), min_gap_risk_fraction=Decimal(".50"),
    max_contracts_cap=5, hard_proposal_max_loss_usd=Decimal("150"),
    confirmed_session_stops=0, daily_realized_pnl_usd=Decimal(0), elevated_volatility=False,
) -> int:
    try:
        return DynamicSpreadRisk(
            trusted_net_debit=trusted_net_debit, stop_loss_pct=stop_loss_pct,
            daily_loss_limit_usd=daily_loss_limit_usd, base_trade_risk_usd=base_trade_risk_usd,
            min_gap_risk_fraction=min_gap_risk_fraction, max_contracts_cap=max_contracts_cap,
            hard_proposal_max_loss_usd=hard_proposal_max_loss_usd,
            confirmed_session_stops=confirmed_session_stops, daily_realized_pnl_usd=daily_realized_pnl_usd,
            elevated_volatility=elevated_volatility,
        ).evaluate().quantity
    except (ArithmeticError, ValueError):
        return 0


def post_loss_cooldown_minutes(value):
    """Validate the optional experimental post-loss timer independently of profile v2."""
    if not isinstance(value, (int, str)) or isinstance(value, bool):
        raise ValueError("invalid_post_loss_cooldown")
    text = str(value).strip()
    if not text.isascii() or not text.isdecimal() or len(text) > 3 or not 1 <= int(text) <= 120:
        raise ValueError("invalid_post_loss_cooldown")
    return int(text)


def positive_decimal(value):
    if not isinstance(value, (Decimal, str, int)) or isinstance(value, bool):
        return None
    try:
        amount = Decimal(value)
    except (InvalidOperation, ValueError):
        return None
    return amount if amount.is_finite() and amount > 0 else None


def fresh_equity(value, as_of, now):
    if (
        not isinstance(as_of, datetime) or not isinstance(now, datetime)
        or as_of.utcoffset() is None or now.utcoffset() is None
        or not timedelta(0) <= now - as_of <= EQUITY_MAX_AGE
    ):
        return None
    return positive_decimal(value)


def read_equity_sample(client):
    # This endpoint has no equity observation timestamp. Bound freshness by
    # elapsed time from the start of the authenticated broker read.
    observed = datetime.now(timezone.utc)
    try:
        account = client.get_account()
    except Exception:
        return None, observed
    return positive_decimal(getattr(account, "equity", None)), observed


@dataclass(frozen=True)
class SessionEquity:
    account: str
    market_date: date
    equity: Decimal


@dataclass(frozen=True)
class ResolvedRiskBudgets:
    per_proposal_max_loss: Decimal
    daily_loss_halt: Decimal
    execution_style: str
    current_equity: Decimal | None
    session_start_equity: Decimal | None
    active_overrides: tuple[str, ...]


def resolve_risk_budgets(
    *, risk_sizing_mode, per_proposal_max_loss, daily_loss_halt, per_proposal_equity_pct,
    daily_loss_equity_pct, current_equity, equity_as_of, now, session_start_equity, execution_style,
):
    if risk_sizing_mode not in RISK_MODES or execution_style not in EXECUTION_MODES:
        raise ValueError("invalid_risk_limits")
    current = fresh_equity(current_equity, equity_as_of, now)
    starting = positive_decimal(session_start_equity)
    if risk_sizing_mode == "equity_pct":
        if current is None or starting is None:
            raise ValueError("invalid_or_unavailable_equity")
        amounts = tuple(positive_decimal(x) for x in (per_proposal_equity_pct, daily_loss_equity_pct))
        if any(x is None or x > 100 for x in amounts):
            raise ValueError("invalid_risk_limits")
        requested = (current * amounts[0] / 100, starting * amounts[1] / 100)
    else:
        requested = tuple(positive_decimal(x) for x in (per_proposal_max_loss, daily_loss_halt))
        if any(x is None for x in requested):
            raise ValueError("invalid_risk_limits")

    overrides = []
    budgets = []
    for amount, ceiling, code in zip(requested, (MAX_PROPOSAL_LOSS, MAX_DAILY_LOSS),
                                      ("per_proposal_ceiling_clamped", "daily_loss_ceiling_clamped")):
        if amount > ceiling:
            overrides.append(code)
        budget = min(amount, ceiling).quantize(CENT, rounding=ROUND_DOWN)
        if not budget:
            raise ValueError("risk_budget_below_cent")
        budgets.append(budget)
    eligible = current is not None and current >= ACTIVE_EQUITY_MINIMUM
    if execution_style == "active_scalp" and not eligible:
        overrides.append("active_day_trading_ineligible")
    style = "active_scalp" if eligible and execution_style != "pdt_swing" else "pdt_swing"
    return ResolvedRiskBudgets(*budgets, style, current, starting, tuple(overrides))


def resolve_config_budgets(config, current_equity, equity_as_of, now, session_start_equity=None):
    return resolve_risk_budgets(
        risk_sizing_mode=config.risk_sizing_mode, per_proposal_max_loss=config.maximum_allowed_loss,
        daily_loss_halt=config.daily_loss_halt, per_proposal_equity_pct=config.per_proposal_equity_pct,
        daily_loss_equity_pct=config.daily_loss_equity_pct, current_equity=current_equity,
        equity_as_of=equity_as_of, now=now, session_start_equity=session_start_equity,
        execution_style=config.execution_style,
    )
