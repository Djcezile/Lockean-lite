"""Replay completed stock bars with next-bar fills and a cash-only ledger."""

from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal

from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.timeframe import TimeFrame

from lockean_lite.data_loader import load_historical_bars
from lockean_lite.decision_report import BacktestDecisionReport
from lockean_lite.lockean_authority import LockeanAuthority
from lockean_lite.market_evidence import MarketBar


ZERO = Decimal("0")
HUNDRED = Decimal("100")


@dataclass(frozen=True)
class BacktestConfig:
    initial_cash: Decimal = Decimal("10000")
    maximum_allowed_loss: Decimal = Decimal("1000")
    shares: int = 1
    fast_window: int = 5
    slow_window: int = 20
    fill_at: Literal["open", "close"] = "open"
    slippage_bps: Decimal = ZERO
    fee_per_order: Decimal = ZERO

    def __post_init__(self) -> None:
        for name in ("initial_cash", "maximum_allowed_loss", "slippage_bps", "fee_per_order"):
            value = Decimal(str(getattr(self, name)))
            if not value.is_finite() or value < 0:
                raise ValueError(f"{name} must be finite and nonnegative")
            object.__setattr__(self, name, value)
        if self.initial_cash == ZERO or self.slippage_bps >= 10000:
            raise ValueError("initial_cash must be positive and slippage_bps below 10000")
        if any(type(value) is not int for value in (self.shares, self.fast_window, self.slow_window)):
            raise ValueError("shares and window sizes must be integers")
        if self.shares < 1 or not 0 < self.fast_window < self.slow_window:
            raise ValueError("Require positive shares and 0 < fast_window < slow_window")
        if self.fill_at not in {"open", "close"}:
            raise ValueError("fill_at must be open or close")


@dataclass(frozen=True)
class SimulatedFill:
    signal_at: datetime
    bar_timestamp: datetime
    fill_at: str
    side: str
    shares: int
    price: Decimal
    fee: Decimal
    realized_pnl: Decimal | None = None


@dataclass(frozen=True)
class EquityPoint:
    timestamp: datetime
    equity: Decimal
    cash: Decimal
    shares: int
    drawdown_pct: Decimal


@dataclass(frozen=True)
class BacktestSummary:
    signal_mode: str
    initial_cash: Decimal
    ending_equity: Decimal
    total_return_pct: Decimal
    max_drawdown_pct: Decimal
    win_rate_pct: Decimal | None
    trade_log: tuple[SimulatedFill, ...]
    equity_curve: tuple[EquityPoint, ...]
    decisions: tuple[BacktestDecisionReport, ...]

    def to_dict(self) -> dict:
        """Return ISO timestamps and numeric values for JSON and chart rendering."""
        def serialize(value):
            if isinstance(value, datetime):
                return value.isoformat()
            if isinstance(value, Decimal):
                return float(value)
            if isinstance(value, dict):
                return {key: serialize(item) for key, item in value.items()}
            if isinstance(value, tuple):
                return [serialize(item) for item in value]
            return value

        return serialize(asdict(self))


def _validate_bars(bars: tuple[MarketBar, ...]) -> None:
    previous = None
    for bar in bars:
        if bar.timestamp.utcoffset() is None:
            raise ValueError("Bar timestamps must include a time zone")
        if previous is not None and bar.timestamp <= previous:
            raise ValueError("Bars must be in strictly increasing chronological order")
        if any(not price.is_finite() or price <= ZERO for price in (bar.open, bar.close)):
            raise ValueError("Bar open and close must be finite and positive")
        previous = bar.timestamp


def run_backtest(
    bars: Iterable[MarketBar],
    *,
    signal_mode: Literal["baseline_rule", "ai_provider"] = "baseline_rule",
    config: BacktestConfig = BacktestConfig(),
    openai_api_key: str | None = None,
    model_callable: Callable[[str], str] | None = None,
) -> BacktestSummary:
    """Replay one symbol. Use completed bars with their source timestamp labels.

    Open fills use only the later bar's open. Close fills use that bar's close.
    Positions left open at the end are marked to the final close. Win rate counts
    completed round trips after fees. Slippage applies adversely on each side.
    """
    series = tuple(bars)
    _validate_bars(series)

    if signal_mode not in {"baseline_rule", "ai_provider"}:
        raise ValueError("unsupported_backtest_signal_mode")
    provider = None
    if signal_mode == "ai_provider":
        from lockean_lite.ai_recommendation_provider import (
            HistoricalStockRecommendationProvider,
            STOCK_EXPOSURE_SCHEMA,
        )

        if model_callable is None:
            if not openai_api_key or not openai_api_key.strip():
                raise ValueError("ai_provider requires an OpenAI API key or a model callable")
            from openai import OpenAI
            from lockean_lite.openai_recommendation_model import OpenAIRecommendationModel

            model_callable = OpenAIRecommendationModel(
                client=OpenAI(
                    api_key=openai_api_key, base_url="https://api.openai.com/v1",
                    timeout=15.0, max_retries=0,
                ),
                schema_name="historical_stock_exposure",
                schema=STOCK_EXPOSURE_SCHEMA,
            )
        provider = HistoricalStockRecommendationProvider(model_callable)

    authority = LockeanAuthority(maximum_allowed_loss=config.maximum_allowed_loss)
    cash = peak = config.initial_cash
    shares = 0
    entry_cost = ZERO
    slip = config.slippage_bps / Decimal("10000")
    closes = deque(maxlen=config.slow_window)
    trades = []
    curve = []
    decisions = []

    for index, bar in enumerate(series):
        if decisions and decisions[-1].status == "PENDING":
            decision = decisions[-1]
            buying = decision.signal == "BUY"
            price = getattr(bar, config.fill_at) * (1 + slip if buying else 1 - slip)
            quantity = config.shares if buying else shares
            fee = config.fee_per_order
            pnl = None
            if buying:
                entry_cost = quantity * price + fee
                authorization = authority.evaluate_simulated_stock_entry(
                    proposal_id=decision.as_of.isoformat(),
                    maximum_loss=entry_cost,
                    available_cash=cash,
                )
                decision = replace(decision, authority_reached=True)
                if authorization.status == "AUTHORIZED":
                    cash -= entry_cost
                    shares = quantity
                else:
                    decisions[-1] = replace(
                        decision, status="REJECTED", reason=authorization.reason
                    )
            else:
                proceeds = quantity * price - fee
                if cash + proceeds >= ZERO:
                    cash += proceeds
                    shares = 0
                    pnl = proceeds - entry_cost
                else:
                    decisions[-1] = replace(
                        decision, status="REJECTED", reason="insufficient_cash_for_exit_fee"
                    )

            if decisions[-1].status == "PENDING":
                trades.append(SimulatedFill(
                    decision.as_of, bar.timestamp, config.fill_at, decision.signal,
                    quantity, price, fee, pnl,
                ))
                decisions[-1] = replace(decision, status="FILLED", reason="simulated_fill")

        equity = cash + shares * bar.close
        peak = max(peak, equity)
        curve.append(EquityPoint(
            bar.timestamp, equity, cash, shares, (peak - equity) / peak * HUNDRED
        ))

        closes.append(bar.close)
        if len(closes) < config.slow_window:
            decisions.append(BacktestDecisionReport(
                bar.timestamp, "HOLD", "NO_ORDER", "warming_up"
            ))
            continue

        # A final-bar recommendation cannot fill, so avoid spending an API call.
        if provider is not None and index == len(series) - 1:
            decisions.append(BacktestDecisionReport(
                bar.timestamp, "HOLD", "NO_ORDER", "no_next_bar"
            ))
            continue
        history = tuple(closes)
        if provider is not None:
            long = provider(history) == "LONG"
        else:
            fast = sum(history[-config.fast_window:]) / config.fast_window
            slow = sum(history) / config.slow_window
            long = fast > slow
        side = "HOLD"
        if long and not shares:
            side = "BUY"
        elif not long and shares:
            side = "SELL"
        decisions.append(BacktestDecisionReport(
            bar.timestamp, side, "NO_ORDER" if side == "HOLD" else "PENDING",
            "exposure_unchanged" if side == "HOLD" else "awaiting_next_bar",
            ai_recommendation_reached=provider is not None,
            ai_rationale=provider.last_rationale if provider is not None else None,
        ))

    if decisions and decisions[-1].status == "PENDING":
        decisions[-1] = replace(decisions[-1], status="NO_ORDER", reason="no_next_bar")
    ending = curve[-1].equity if curve else config.initial_cash
    exits = [trade.realized_pnl for trade in trades if trade.realized_pnl is not None]
    wins = sum(pnl > ZERO for pnl in exits)
    return BacktestSummary(
        signal_mode=signal_mode,
        initial_cash=config.initial_cash,
        ending_equity=ending,
        total_return_pct=(ending - config.initial_cash) / config.initial_cash * HUNDRED,
        max_drawdown_pct=max((point.drawdown_pct for point in curve), default=ZERO),
        win_rate_pct=HUNDRED * wins / len(exits) if exits else None,
        trade_log=tuple(trades),
        equity_curve=tuple(curve),
        decisions=tuple(decisions),
    )


def run_historical_backtest(
    symbol: str,
    *,
    start: datetime,
    end: datetime,
    timeframe: TimeFrame = TimeFrame.Day,
    sample_csv: str | Path | None = None,
    client: StockHistoricalDataClient | None = None,
    signal_mode: Literal["baseline_rule", "ai_provider"] = "baseline_rule",
    config: BacktestConfig = BacktestConfig(),
    openai_api_key: str | None = None,
) -> BacktestSummary:
    """Load a historical window of completed bars and replay it."""
    bars = load_historical_bars(
        symbol, start=start, end=end, timeframe=timeframe, sample_csv=sample_csv, client=client,
    )
    return run_backtest(
        bars, signal_mode=signal_mode, config=config, openai_api_key=openai_api_key,
    )
