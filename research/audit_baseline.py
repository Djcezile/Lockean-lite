"""Point-in-time quotes, cost assumptions, and retrospective diagnostics."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from lockean_lite.market_evidence import MarketBar

NY = ZoneInfo("America/New_York")
CUTOFF = date(2026, 10, 20)
D = Decimal
MULTIPLIER = D(100)


@dataclass(frozen=True)
class Quote:
    contract: str
    kind: str
    expiration: date
    strike: Decimal
    bid: Decimal
    ask: Decimal
    delta: Decimal
    size: int
    available_at: datetime | None = None

    def __post_init__(self):
        numbers = (self.strike, self.bid, self.ask, self.delta)
        if (not all(value.is_finite() for value in numbers) or not self.contract
                or self.kind not in {"call", "put"} or not self.ask >= self.bid > 0 or self.strike <= 0
                or not -1 <= self.delta <= 1 or (self.kind == "call" and self.delta < 0)
                or (self.kind == "put" and self.delta > 0) or type(self.size) is not int or self.size < 0):
            raise ValueError("Invalid option quote")

    @property
    def mid(self):
        return (self.bid + self.ask) / 2


@dataclass(frozen=True)
class Frame:
    start: datetime
    bar: MarketBar
    quotes: tuple[Quote, ...]

    @property
    def at(self):
        return self.bar.timestamp

    def lookup(self, contracts):
        by_id = {quote.contract: quote for quote in self.quotes}
        if any(contract not in by_id for contract in contracts):
            raise ValueError("A selected contract lacks a required quote")
        return tuple(by_id[contract] for contract in contracts)

    def execution_quotes(self, contracts, after):
        quotes = self.lookup(contracts)
        if all(q.available_at is not None and after < q.available_at <= self.at for q in quotes):
            return quotes
        return ()


@dataclass(frozen=True)
class Session:
    day: date
    frames: tuple[Frame, ...]


@dataclass(frozen=True)
class Costs:
    crossing: Decimal = D(".5")
    broker: Decimal = D(".05")
    exchange: Decimal = D(".02")
    regulatory_sell: Decimal = D(".03")

    def __post_init__(self):
        numbers = (self.crossing, self.broker, self.exchange, self.regulatory_sell)
        if not all(n.is_finite() and n >= 0 for n in numbers) or self.crossing > 1:
            raise ValueError("Costs must be nonnegative and crossing must be at most one quoted spread")

    def fee(self, side):
        return self.broker + self.exchange + (self.regulatory_sell if side == -1 else D(0))


MIDPOINT = Costs(D(0), D(0), D(0), D(0))


def execution_cashflow(quotes, sides, quantity, costs, *, passive_price=None):
    """Cash change in dollars, with a per-contract fee on each leg."""
    if len(quotes) != len(sides) or not quotes or quantity <= 0 or any(side not in (-1, 1) for side in sides):
        raise ValueError("Invalid legs, sides or execution quantity")
    if passive_price is not None and (len(quotes) != 1 or passive_price <= 0 or not passive_price.is_finite()):
        raise ValueError("Invalid inside-quote limit")
    result = D(0)
    for quote, side in zip(quotes, sides):
        price = quote.mid + side * costs.crossing * (quote.ask - quote.bid)
        if passive_price is not None:
            price = passive_price
        # A full-width stress cannot credit a negative sale price.
        result += -side * max(D(0), price) * MULTIPLIER - costs.fee(side)
    return result * quantity


@dataclass(frozen=True)
class Trade:
    day: date
    signal_at: datetime
    entry_at: datetime
    exit_at: datetime
    direction: int
    regime: str
    net: Decimal
    gross_mid: Decimal
    crossing_and_fees: Decimal
    adverse_penalty: Decimal
    horizon_mid: Decimal
    direction_move: Decimal
    mfe_pct: Decimal
    mae_pct: Decimal
    reason: str
    quantity: int


def market_regime(frames):
    closes = [frame.bar.close for frame in frames[-12:]]
    path = sum(abs(b - a) for a, b in zip(closes, closes[1:]))
    return "trend" if len(closes) >= 6 and path and abs(closes[-1] - closes[0]) / path >= D(".55") else "chop"


def diagnostics(trades, counters):
    count = len(trades)
    divide = lambda numerator, denominator: float(numerator / denominator) if denominator else None
    by_regime = defaultdict(list)
    for trade in trades:
        by_regime[trade.regime].append(trade)
    return {
        "directional_accuracy": divide(sum(trade.direction_move > 0 for trade in trades), count),
        "directional_flat_count": sum(trade.direction_move == 0 for trade in trades),
        "matched_trade_midpoint_pnl": float(sum(trade.gross_mid for trade in trades)),
        "implementation_shortfall": float(sum(trade.crossing_and_fees for trade in trades)),
        "adverse_selection_charge": float(sum(trade.adverse_penalty for trade in trades)),
        "actual_exit_minus_fixed_horizon_midpoint": float(sum(trade.gross_mid - trade.horizon_mid for trade in trades)),
        "average_mfe_pct": divide(sum(trade.mfe_pct for trade in trades), count),
        "average_mae_pct": divide(sum(trade.mae_pct for trade in trades), count),
        "exit_reasons": dict(Counter(trade.reason for trade in trades)),
        "by_regime": {regime: {
            "trades": len(rows),
            "net": float(sum(trade.net for trade in rows)),
            "directional_accuracy": divide(sum(trade.direction_move > 0 for trade in rows), len(rows)),
        } for regime, rows in sorted(by_regime.items())},
        "order_simulation": dict(sorted(counters.items())),
    }


_DECISIONS = frozenset({
    "SUBMITTED", "HOLD", "SUBMISSION_UNCONFIRMED", "EOD_FLATTENED", "MANUAL_FLATTENED",
    "SIGNAL_FLIP_EXIT", "TAKE_PROFIT_EXIT", "TRAILING_PROFIT_EXIT", "RISK_STOP_EXIT",
    "STALE_ORDER_CANCELED", "STALE_EXIT_CANCELED", "OPEN_ORDERS_CANCELED",
})
_REASONS = frozenset({
    "Profit target reached", "Gain fell from its peak", "Loss limit reached",
    "Closed near the end of the day", "Close requested by the user", "Broker confirmed a close",
})


def _journal_category(value, allowed, other):
    return value if isinstance(value, str) and value in allowed else other


def summarize_journal(rows):
    """Use new decision summaries and latest unretracted closes from approved slices."""
    from lockean_lite.trade_journal import completed_trades

    trades = [row for row in completed_trades(rows) if row.get("net_pnl") is not None]
    net = sum((D(row["net_pnl"]) for row in trades), D(0))
    peak = [D(row["peak_gain"]) for row in trades if row["peak_gain"] is not None]
    dip = [D(row["worst_dip"]) for row in trades if row["worst_dip"] is not None]
    grouping = defaultdict(list)
    for row in trades:
        side = _journal_category(row.get("direction"), {"Bullish", "Bearish"}, "Unknown")
        grouping[side].append(D(row["net_pnl"]))
    return {
        "status": "AVAILABLE" if rows else "NO_APPROVED_JOURNAL_INPUT",
        "decisions": dict(Counter(_journal_category(row.get("status"), _DECISIONS, "Other decision")
                                  for row in rows if row["kind"] == "decision")),
        "confirmed_priced_trades": len(trades),
        "pnl_before_fees": float(net) if trades else None,
        "exit_reasons": dict(Counter(_journal_category(reason, _REASONS, "Other recorded close")
                                     for row in trades for reason in str(row.get("exit_reason")).split(", "))),
        "observed_peaks": len(peak),
        "average_observed_peak_pct": float(sum(peak) / len(peak)) if peak else None,
        "observed_dips": len(dip),
        "average_observed_dip_pct": float(sum(dip) / len(dip)) if dip else None,
        "direction": {side: {"trades": len(values), "profit_before_fees": float(sum(values))}
                      for side, values in sorted(grouping.items())},
        "option_execution_friction": "UNKNOWN_FROM_JOURNAL",
    }
