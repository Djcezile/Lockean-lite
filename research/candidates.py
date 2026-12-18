"""Fixed strategy families and candidate grids, with no inference or network calls."""

from dataclasses import dataclass
from datetime import time
from decimal import Decimal
from functools import lru_cache

from lockean_lite.backtest_runner import evaluate_strategy_signal, resolve_strategy

from .audit_baseline import NY

D = Decimal


@dataclass(frozen=True)
class Candidate:
    name: str
    rule: str
    variant: str
    threshold: Decimal = D(0)
    volume_multiplier: Decimal = D("1.10")
    range_multiplier: Decimal = D("1.10")
    flat_slope: Decimal = D(".0008")


GRID = (
    Candidate("Auto-Regime", "auto_regime", "built-in"),
    Candidate("SMA", "baseline_rule", "built-in 5/20"),
    Candidate("RSI", "rsi_mean_reversion", "built-in 14/30/55"),
    Candidate("Momentum", "momentum_breakout", "built-in 10"),
    Candidate("VWAP / Opening-Range Breakout", "orb", "expansion 1.10×"),
    Candidate("VWAP / Opening-Range Breakout", "orb", "expansion 1.25×",
              volume_multiplier=D("1.25"), range_multiplier=D("1.25")),
    Candidate("VWAP Standard-Deviation Reversion", "reversion", "1.5 standard deviations", D("1.5")),
    Candidate("VWAP Standard-Deviation Reversion", "reversion", "2.0 standard deviations", D("2")),
    Candidate("Passive Single-Leg Spread Capture", "passive", "inside quote 30%", D(".30")),
    Candidate("Passive Single-Leg Spread Capture", "passive", "inside quote 45%", D(".45")),
)


@lru_cache(maxsize=4)
def _builtin(rule):
    return resolve_strategy(rule)


def _end_time(frame):
    return frame.at.astimezone(NY).time()


def _weighted_levels(frames):
    weights = sum(frame.bar.volume for frame in frames)
    typical = [((frame.bar.high + frame.bar.low + frame.bar.close) / 3, frame.bar.volume) for frame in frames]
    mean = sum(price * volume for price, volume in typical) / weights
    variance = sum((price - mean) ** 2 * volume for price, volume in typical) / weights
    return mean, variance.sqrt()


def signal(candidate, frames):
    """Evaluate completed bars from one session, including the decision bar."""
    if not frames:
        return 0
    if candidate.rule in {"auto_regime", "baseline_rule", "rsi_mean_reversion", "momentum_breakout"}:
        action, _, _ = evaluate_strategy_signal(_builtin(candidate.rule), tuple(frame.bar for frame in frames))
        return {"LONG": 1, "SHORT": -1}.get(action, 0)

    last = frames[-1]
    if _end_time(last) <= time(9, 45) or len(frames) < 5:
        return 0
    vwap, deviation = _weighted_levels(frames)
    previous, current = frames[-2].bar.close, last.bar.close
    if candidate.rule == "orb":
        opening = [frame.bar for frame in frames if _end_time(frame) <= time(9, 45)]
        if not opening:
            return 0
        high, low = max(bar.high for bar in opening), min(bar.low for bar in opening)
        history = [frame.bar for frame in frames[-7:-1]]
        volume_mean = D(sum(bar.volume for bar in history)) / len(history)
        range_mean = sum(bar.high - bar.low for bar in history) / len(history)
        if last.bar.volume < candidate.volume_multiplier * volume_mean or last.bar.high - last.bar.low < candidate.range_multiplier * range_mean:
            return 0
        if previous <= high < current and current > vwap:
            return 1
        if previous >= low > current and current < vwap:
            return -1
        return 0
    if candidate.rule == "reversion":
        if len(frames) < 8 or not deviation:
            return 0
        previous_vwap, _ = _weighted_levels(frames[:-4])
        recent_change = abs(current - frames[-6].bar.close) / vwap
        if abs(vwap - previous_vwap) / previous_vwap > candidate.flat_slope or recent_change > candidate.flat_slope * 2:
            return 0
        if current <= vwap - candidate.threshold * deviation:
            return 1
        if current >= vwap + candidate.threshold * deviation:
            return -1
        return 0
    if candidate.rule == "passive":
        return 1 if current >= vwap else -1
    raise ValueError("Unknown offline candidate")


def choose_contracts(candidate, frame, direction):
    kind = "call" if direction == 1 else "put"
    day = frame.at.astimezone(NY).date()
    quotes = [quote for quote in frame.quotes if quote.kind == kind and quote.expiration >= day]
    if candidate.rule == "passive":
        eligible = [quote for quote in quotes if D(".15") <= abs(quote.delta) <= D(".30")
                    and quote.size >= 2 and 0 < quote.ask - quote.bid <= quote.mid * D(".30")]
        selected = min(eligible, key=lambda q: (q.expiration, (q.ask - q.bid) / q.mid, q.contract), default=None)
        return (selected,) if selected else ()
    spot = frame.bar.close
    by_strike = {(q.expiration, q.strike): q for q in quotes if q.size}
    eligible = []
    for long in quotes:
        if not long.size:
            continue
        for width in (D(1), D(2)):
            short = by_strike.get((long.expiration, long.strike + direction * width))
            if short and D(".20") <= long.mid - short.mid < width - D(".05"):
                eligible.append((long, short))
    if not eligible:
        return ()
    return min(eligible, key=lambda legs: (
        legs[0].expiration, abs(legs[0].strike - spot), abs(legs[0].strike - legs[1].strike),
        legs[0].contract, legs[1].contract,
    ))
