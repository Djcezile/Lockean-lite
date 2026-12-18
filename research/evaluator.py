"""Chronological offline execution and walk-forward evaluation."""

from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime, time, timedelta
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from hashlib import sha256
from math import sqrt
from statistics import fmean, pstdev

from .audit_baseline import (
    CUTOFF, Costs, MIDPOINT, MULTIPLIER, NY, Quote, Trade, diagnostics, execution_cashflow, market_regime,
)
from .candidates import GRID, choose_contracts, signal

D = Decimal
REJECTED = "REJECTED FOR LIVE/PAPER PROMOTION"


@dataclass(frozen=True)
class Simulation:
    capital: Decimal = D(10000)
    max_debit: Decimal = D(150)
    stop_pct: Decimal = D(25)
    target_pct: Decimal = D(30)
    trailing_activation: Decimal = D(8)
    trailing_pullback: Decimal = D(4)
    hold_bars: int = 6
    partial_probability: Decimal = D(".45")
    miss_probability: Decimal = D(".25")
    adverse_multiplier: Decimal = D(".35")
    seed: int = 27

    def __post_init__(self):
        values = (self.capital, self.max_debit, self.stop_pct, self.target_pct, self.trailing_activation,
                  self.trailing_pullback, self.partial_probability, self.miss_probability, self.adverse_multiplier)
        if (not all(value.is_finite() and value >= 0 for value in values) or not 0 < self.max_debit <= self.capital
                or min(self.stop_pct, self.target_pct, self.trailing_activation, self.trailing_pullback) <= 0
                or not D(".40") <= self.partial_probability <= D(".50")
                or self.partial_probability + self.miss_probability > 1
                or self.hold_bars < 2 or type(self.seed) is not int):
            raise ValueError("Invalid offline execution assumptions")


@dataclass(frozen=True)
class DayResult:
    trades: tuple[Trade, ...]
    marks: tuple[Decimal, ...]
    counts: Counter


def _fill_quantity(seed, tag, requested, available, config):
    key = int.from_bytes(sha256(f"{seed}:{tag}".encode()).digest()[:8], "big")
    draw = D(key) / (2 ** 64)
    if draw < config.miss_probability:
        return 0
    if requested > 1 and draw < config.miss_probability + config.partial_probability:
        return min(1, available)
    return min(requested, available)


def _rated_move(frames, entry, horizon, direction):
    return direction * (frames[horizon].bar.close - frames[entry].bar.close)


def _excursions(mid_marks, debit):
    path = [D(0), *mid_marks]
    return max(path) * 100 / debit, min(path) * 100 / debit


def _next_exit_quotes(frames, observed, contracts):
    decision_at = frames[observed].at
    for i in range(observed + 1, len(frames)):
        quotes = frames[i].execution_quotes(contracts, decision_at)
        if quotes:
            return i, quotes
    raise ValueError("A held position lacks a fresh exit quote before the scheduled close")


def _vertical(candidate, session, i, direction, legs, costs, cfg, counts):
    frames = session.frames
    entry_i = i + 1
    frame = frames[entry_i]
    contracts = tuple(q.contract for q in legs)
    entry_quotes = frame.execution_quotes(contracts, frames[i].at)
    if not entry_quotes:
        counts["vertical_entry_stale_quote"] += 1
        return None
    opening = execution_cashflow(entry_quotes, (1, -1), 1, costs)
    entry_mid = execution_cashflow(entry_quotes, (1, -1), 1, MIDPOINT)
    width = abs(legs[0].strike - legs[1].strike) * 100
    if (min(q.size for q in entry_quotes) < 1 or entry_mid >= 0
            or not 0 < -opening <= min(cfg.max_debit, width - 5)):
        counts["vertical_entry_rejected"] += 1
        return None
    counts["vertical_entry_filled"] += 1
    end = len(frames) - 1
    horizon = min(entry_i + cfg.hold_bars, end)
    peak, exit_i, reason = D(0), horizon, "Time limit" if horizon < end else "Scheduled close"
    for observed in range(entry_i, horizon):
        quotes = frames[observed].lookup(contracts)
        exit_now = execution_cashflow(quotes, (-1, 1), 1, costs)
        current = (opening + exit_now) * 100 / -opening
        peak = max(peak, current)
        if current <= -cfg.stop_pct:
            reason = "Stop loss"
        elif current >= cfg.target_pct:
            reason = "Profit target"
        elif peak >= cfg.trailing_activation and peak - current >= cfg.trailing_pullback:
            reason = "Trailing profit"
        else:
            continue
        exit_i = observed + 1
        break
    exit_i, exit_quotes = _next_exit_quotes(frames, exit_i - 1, contracts)
    if min(q.size for q in exit_quotes) < 1:
        raise ValueError("Held vertical lacks sufficient exit quote size")
    marks = [opening + execution_cashflow(f.lookup(contracts), (-1, 1), 1, costs)
             for f in frames[entry_i:exit_i + 1]]
    mid_marks = [entry_mid + execution_cashflow(f.lookup(contracts), (-1, 1), 1, MIDPOINT)
                 for f in frames[entry_i:exit_i + 1]]
    horizon_mid = entry_mid + execution_cashflow(frames[horizon].lookup(contracts), (-1, 1), 1, MIDPOINT)
    mfe, mae = _excursions(mid_marks, -entry_mid)
    return Trade(session.day, frames[i].at, frame.at, frames[exit_i].at, direction,
                 market_regime(frames[:i + 1]), marks[-1], mid_marks[-1], mid_marks[-1] - marks[-1], D(0),
                 horizon_mid, _rated_move(frames, entry_i, horizon, direction), mfe, mae, reason, 1), marks, exit_i


def _adverse(post, after, delta, side, quantity, cfg, costs):
    if costs == MIDPOINT:
        return D(0)
    move = (after.bar.close - post.bar.close) * delta
    return max(D(0), -side * move) * 100 * quantity * cfg.adverse_multiplier


def _passive(candidate, session, i, direction, leg, costs, cfg, counts):
    frames = session.frames
    contracts = (leg.contract,)
    entry_i = i + 1
    if entry_i + 3 >= len(frames):
        return None
    posted, entry = frames[i], frames[entry_i]
    limit = (leg.bid + candidate.threshold * (leg.ask - leg.bid)).quantize(D(".01"), rounding=ROUND_FLOOR)
    if not leg.bid < limit < leg.ask:
        counts["passive_no_inside_tick"] += 1
        return None
    counts["passive_entry_posted"] += 1
    fresh_entry = entry.execution_quotes(contracts, posted.at)
    if not fresh_entry:
        counts["passive_entry_stale_quote"] += 1
        counts["passive_entry_unfilled"] += 1
        return None
    (arrival,) = fresh_entry
    # A top-of-book observation only qualifies a modeled fill lottery. It is not queue evidence.
    qty = (_fill_quantity(cfg.seed, f"{posted.at}:entry", 2, arrival.size, cfg)
           if arrival.ask <= limit else 0)
    if not qty:
        counts["passive_entry_unfilled"] += 1
        return None
    price = arrival.mid if costs == MIDPOINT else limit
    opening = execution_cashflow((arrival,), (1,), qty, costs, passive_price=price)
    if -opening > cfg.max_debit:
        counts["passive_entry_budget_rejected"] += 1
        return None
    counts["passive_entry_partial" if qty == 1 else "passive_entry_full"] += 1
    open_penalty = _adverse(posted, entry, leg.delta, 1, qty, cfg, costs)
    horizon = min(entry_i + cfg.hold_bars, len(frames) - 3)
    posted_exit = frames[horizon]
    (exit_post_quote,) = posted_exit.lookup(contracts)
    sell_limit = (exit_post_quote.ask - candidate.threshold * (exit_post_quote.ask - exit_post_quote.bid)).quantize(
        D(".01"), rounding=ROUND_CEILING,
    )
    checked_i = horizon + 1
    checked = frames[checked_i]
    (check_quote,) = checked.lookup(contracts)
    eligible_exit = (checked.execution_quotes(contracts, posted_exit.at)
                     and exit_post_quote.bid < sell_limit < exit_post_quote.ask and check_quote.bid >= sell_limit)
    closed_passive = _fill_quantity(cfg.seed, f"{posted_exit.at}:exit", qty, check_quote.size, cfg) if eligible_exit else 0
    counts["passive_exit_posted"] += 1
    if closed_passive < qty:
        counts["passive_exit_crossed_remainder"] += 1
    if closed_passive:
        counts["passive_exit_inside_fill"] += 1
    crossed = qty - closed_passive
    exit_i, final_quote = checked_i, check_quote
    if crossed:
        exit_i, (final_quote,) = _next_exit_quotes(frames, checked_i, contracts)
    last = frames[exit_i]
    if crossed > final_quote.size:
        raise ValueError("Held passive option lacks sufficient fallback exit quote size")
    sell_cash = (execution_cashflow((check_quote,), (-1,), closed_passive, costs,
                                    passive_price=check_quote.mid if costs == MIDPOINT else sell_limit)
                 if closed_passive else D(0))
    penalty = open_penalty + _adverse(posted_exit, checked, exit_post_quote.delta, -1, closed_passive, cfg, costs)
    net = opening + sell_cash - penalty
    if crossed:
        net += execution_cashflow((final_quote,), (-1,), crossed, costs)
    entry_mid = -arrival.mid * 100 * qty
    gross_mid = entry_mid + (closed_passive * check_quote.mid + crossed * final_quote.mid) * 100
    marks, mid_marks = [], []
    for n in range(entry_i, exit_i):
        (q,) = frames[n].lookup(contracts)
        if n >= checked_i:
            cash = execution_cashflow((q,), (-1,), crossed, costs)
            marks.append(opening + sell_cash + cash - penalty)
            mid_marks.append(entry_mid + (closed_passive * check_quote.mid + crossed * q.mid) * 100)
        else:
            marks.append(opening + execution_cashflow((q,), (-1,), qty, costs) - open_penalty)
            mid_marks.append(entry_mid + q.mid * 100 * qty)
    marks.append(net)
    mid_marks.append(gross_mid)
    mfe, mae = _excursions(mid_marks, -entry_mid)
    return Trade(session.day, posted.at, entry.at, last.at, direction, market_regime(frames[:i + 1]), net,
                 gross_mid, gross_mid - net - penalty, penalty,
                 entry_mid + exit_post_quote.mid * 100 * qty, _rated_move(frames, entry_i, horizon, direction),
                 mfe, mae, "Timed passive exit" if not crossed else "Crossed remaining contracts", qty), marks, exit_i


def simulate_day(candidate, session, costs, cfg):
    frames = session.frames
    trades, marks = [], []
    counts = Counter()
    i = 0
    realized = D(0)
    while i < len(frames):
        frame = frames[i]
        marks.append(realized)
        if (frame.at < frames[0].start + timedelta(minutes=5)
                or frame.at >= frames[-1].at - timedelta(minutes=30)):
            i += 1
            continue
        direction = signal(candidate, frames[:i + 1])
        legs = choose_contracts(candidate, frame, direction) if direction else ()
        if direction:
            counts["directional_signals"] += 1
            horizon = min(i + 1 + cfg.hold_bars, len(frames) - 1)
            move = _rated_move(frames, i + 1, horizon, direction)
            counts["directional_signals_correct"] += int(move > 0)
            counts["directional_signals_flat"] += int(move == 0)
        if not legs:
            if direction:
                counts["no_eligible_contract"] += 1
            i += 1
            continue
        if candidate.rule == "passive":
            result = _passive(candidate, session, i, direction, legs[0], costs, cfg, counts)
        else:
            result = _vertical(candidate, session, i, direction, legs, costs, cfg, counts)
        if result is None:
            i += 1
            continue
        trade, path, exit_idx = result
        trades.append(trade)
        marks.extend(realized + mark for mark in path)
        realized += trade.net
        i = exit_idx + 1
    return DayResult(tuple(trades), tuple(marks), counts)


@dataclass(frozen=True, slots=True)
class EntryQuoteProvenance:
    role: str
    contract: str
    available_at: datetime
    snapshot_at: datetime
    bid: Decimal
    ask: Decimal
    source: str = "SYNTHETIC_FIXTURE"


@dataclass(frozen=True, slots=True)
class EntryFill:
    qty: int
    entry_midpoint: Decimal
    entry_fill_price: Decimal
    entry_fees: Decimal
    long_leg: Quote
    short_leg: Quote | None
    quote_provenance: tuple[EntryQuoteProvenance, ...]

    @property
    def legs(self):
        return (self.long_leg,) if self.short_leg is None else (self.long_leg, self.short_leg)

    @property
    def width(self):
        if self.short_leg is None:
            return max(D(".01"), self.long_leg.ask - self.long_leg.bid)
        return abs(self.long_leg.strike - self.short_leg.strike)

    @property
    def debit(self):
        return self.entry_fill_price * MULTIPLIER * self.qty + self.entry_fees


@dataclass(frozen=True, slots=True)
class FrozenEntry:
    entry_id: str
    timestamp: datetime
    signal_at: datetime
    strategy: str
    regime: str
    direction: int
    entry_atr: Decimal
    fill: EntryFill
    opposite_fill: EntryFill

    @property
    def qty(self):
        return self.fill.qty

    @property
    def entry_midpoint(self):
        return self.fill.entry_midpoint

    @property
    def entry_fill_price(self):
        return self.fill.entry_fill_price

    @property
    def entry_fees(self):
        return self.fill.entry_fees

    @property
    def long_leg(self):
        return self.fill.long_leg

    @property
    def short_leg(self):
        return self.fill.short_leg

    @property
    def quote_provenance(self):
        return self.fill.quote_provenance


def _stage_one_opening(candidate, decision, arrival, direction, costs, max_debit):
    available = tuple(q for q in decision.quotes if q.available_at is not None and q.available_at <= decision.at)
    picked = choose_contracts(candidate, replace(decision, quotes=available), direction)
    if not picked:
        return None
    quotes = arrival.execution_quotes(tuple(leg.contract for leg in picked), decision.at)
    if not quotes or any(quote.size < 1 for quote in quotes):
        return None
    if any((a.kind, a.strike, a.expiration) != (b.kind, b.strike, b.expiration) for a, b in zip(picked, quotes)):
        raise ValueError("A frozen entry contract changed terms between decision and fill")
    sides = (1, -1) if len(quotes) == 2 else (1,)
    cash = -execution_cashflow(quotes, sides, 1, costs)
    midpoint = -execution_cashflow(quotes, sides, 1, MIDPOINT) / MULTIPLIER
    fees = sum(costs.fee(side) for side in sides)
    premium = (cash - fees) / MULTIPLIER
    long, short = quotes[0], quotes[1] if len(quotes) == 2 else None
    cap = min(max_debit, abs(long.strike - short.strike) * MULTIPLIER - 5) if short else max_debit
    if midpoint <= 0 or premium <= 0 or not cash <= cap:
        return None
    provenance = tuple(EntryQuoteProvenance(
        role, q.contract, q.available_at, arrival.at, q.bid, q.ask,
    ) for role, q in zip(("long", "short"), quotes))
    return EntryFill(1, midpoint, premium, fees, long, short, provenance)


def extract_frozen_entries(candidate, session, costs=Costs(), cfg=Simulation()):
    """Freeze synthetic, paired entry opportunities from each completed decision prefix."""
    if session.day >= CUTOFF:
        raise ValueError("Stage 1 requires synthetic sessions before the protected period")
    open_at = datetime.combine(session.day, time(9, 30), NY)
    last_entry_decision = datetime.combine(session.day, time(15, 30), NY)
    entries = []
    atr = D(0)
    previous_close = None
    for i, arrival in enumerate(session.frames):
        if (arrival.at.utcoffset() is None or arrival.at.astimezone(NY).date() != session.day
                or (i and session.frames[i - 1].at >= arrival.at)):
            raise ValueError("Stage 1 entry observations must be chronological within their declared session")
        bar = arrival.bar
        true_range = bar.high - bar.low
        if previous_close is not None:
            true_range = max(true_range, abs(bar.high - previous_close), abs(bar.low - previous_close))
        previous_close = bar.close
        periods = min(14, i + 1)
        atr += (true_range - atr) / periods
        if i == 0:
            continue
        decision = session.frames[i - 1]
        if not open_at + timedelta(minutes=5) <= decision.at < last_entry_decision:
            continue
        # Selection sees completed observations at the signal. The fill uses only the next snapshot.
        prefix = session.frames[:i]
        direction = signal(candidate, prefix)
        if direction not in (-1, 1):
            continue
        fill = _stage_one_opening(candidate, decision, arrival, direction, costs, cfg.max_debit)
        opposite = _stage_one_opening(candidate, decision, arrival, -direction, costs, cfg.max_debit)
        if fill is None or opposite is None:
            continue
        # Common support makes the randomized comparison retain every original opportunity.
        key = f"stage1:{candidate.name}:{candidate.variant}:{decision.at.isoformat()}"
        entries.append(FrozenEntry(sha256(key.encode()).hexdigest(), arrival.at, decision.at,
                                   candidate.name, market_regime(prefix), direction, atr, fill, opposite))
    return tuple(entries)


def walk_forward(days, *, train_size, test_size, embargo=1, anchored=True):
    ordered = tuple(days)
    if tuple(sorted(set(ordered))) != ordered or min(train_size, test_size) < 1 or embargo < 0:
        raise ValueError("Walk-forward dates must be unique and chronological")
    folds = []
    for start in range(train_size + embargo, len(ordered) - test_size + 1, test_size):
        end_train = start - embargo
        first = 0 if anchored else end_train - train_size
        folds.append((ordered[first:end_train], ordered[start:start + test_size]))
    if not folds:
        raise ValueError("Too few sessions for a complete out-of-sample window")
    return tuple(folds)


def _risk_metrics(daily, path):
    peak = path[0]
    drawdown = dd_pct = D(0)
    for point in path:
        peak = max(peak, point)
        drawdown = max(drawdown, peak - point)
        dd_pct = max(dd_pct, (peak - point) * 100 / peak)
    returns = [float(new / old - 1) for old, new in zip(daily, daily[1:]) if old > 0]
    mean = fmean(returns) if returns else 0
    deviation = pstdev(returns) if len(returns) > 1 else 0
    downside = sqrt(fmean(min(0, r) ** 2 for r in returns)) if len(returns) > 1 else 0
    return {"max_drawdown_dollars": float(drawdown), "max_drawdown_pct": float(dd_pct),
            "sharpe": sqrt(252) * mean / deviation if deviation else None,
            "sortino": sqrt(252) * mean / downside if downside else None}


def _trade_metrics(results):
    trades = tuple(trade for day in results for trade in day.trades)
    net = sum((trade.net for trade in trades), D(0))
    wins = sum((trade.net for trade in trades if trade.net > 0), D(0))
    losses = -sum((trade.net for trade in trades if trade.net < 0), D(0))
    return {"net_profit": float(net), "profit_factor": float(wins / losses) if losses else "Infinity" if wins else None,
            "expectancy": float(net / len(trades)) if trades else None, "trades": len(trades),
            "trades_per_day": len(trades) / len(results) if results else None}


def summarize(results, capital):
    path, daily = [capital], [capital]
    for day in results:
        path.extend(daily[-1] + mark for mark in day.marks)
        daily.append(path[-1])
    if min(path) <= 0:
        raise ValueError("Fixed-size research path exceeds available study capital")
    return {**_trade_metrics(results), **_risk_metrics(daily, path)}


def _training_summary(fits, capital):
    pooled = _trade_metrics([day for fit in fits for day in fit])
    fold_metrics = [summarize(fit, capital) for fit in fits]
    # A repeated training date contributes to pooled expectancy, never to a fabricated continuous equity path.
    return {**pooled, "worst_fold_drawdown_dollars": max(m["max_drawdown_dollars"] for m in fold_metrics),
            "worst_fold_drawdown_pct": max(m["max_drawdown_pct"] for m in fold_metrics),
            "fold_metrics": fold_metrics}


def acceptance_gate(oos, in_sample):
    expectancy, prior = oos["expectancy"], in_sample["expectancy"]
    retention = expectancy / prior if expectancy is not None and prior is not None and prior > 0 else None
    pf = oos["profit_factor"]
    reasons = []
    if oos["net_profit"] <= 0:
        reasons.append("OOS net profit must be positive")
    if pf != "Infinity" and (pf is None or pf < 1.30):
        reasons.append("OOS profit factor is below 1.30 or unavailable")
    if oos["max_drawdown_pct"] > 8:
        reasons.append("OOS drawdown is above 8%")
    if oos["trades"] < 30:
        reasons.append("Fewer than 30 OOS trades")
    if retention is None or retention < .60:
        reasons.append("OOS/IS expectancy retention is below 60% or unavailable")
    # This harness never authenticates evidence or grants deployment approval.
    return {"numeric_pass": not reasons, "retention": retention, "eligible": False, "status": REJECTED,
            "failures": reasons, "evidence_note": "A numerical screen cannot establish execution or promotion eligibility."}


def _benchmark(sessions, capital):
    start = sessions[0].frames[0].bar.close
    path = [capital]
    daily = [capital]
    for session in sessions:
        path.extend(capital * frame.bar.close / start for frame in session.frames)
        daily.append(path[-1])
    return {"net_profit": float(path[-1] - capital), "return_pct": float((path[-1] / capital - 1) * 100),
            **_risk_metrics(daily, path)}


def evaluate(sessions, *, train_size, test_size, embargo=1, anchored=True, costs=Costs(), config=Simulation()):
    by_day = {session.day: session for session in sessions}
    folds = walk_forward([session.day for session in sessions], train_size=train_size, test_size=test_size,
                         embargo=embargo, anchored=anchored)
    cache = {}

    def replay(candidate, date, model):
        key = candidate, date, model
        if key not in cache:
            cache[key] = simulate_day(candidate, by_day[date], model, config)
        return cache[key]

    benchmark = _benchmark([by_day[day] for _, test in folds for day in test], config.capital)
    rows = []
    for name in dict.fromkeys(candidate.name for candidate in GRID):
        variants = [candidate for candidate in GRID if candidate.name == name]
        logs = []
        cost_is, mid_is, cost_oos, mid_oos = [], [], [], []
        for train, test in folds:
            ranked = [(c, [replay(c, day, costs) for day in train]) for c in variants]
            chosen, fit = max(ranked, key=lambda row: sum(t.net for d in row[1] for t in d.trades))
            logs.append({"training": [str(d) for d in train], "testing": [str(d) for d in test],
                         "selected": chosen.variant})
            cost_is.append(fit)
            mid_is.append([replay(chosen, day, MIDPOINT) for day in train])
            cost_oos.extend(replay(chosen, day, costs) for day in test)
            mid_oos.extend(replay(chosen, day, MIDPOINT) for day in test)
        row = {"strategy": name, "folds": logs}
        for label, fit, held in (("costed", cost_is, cost_oos), ("midpoint", mid_is, mid_oos)):
            # Overlapping anchored training windows are disclosed as pooled, repeated fits.
            train_summary, test_summary = _training_summary(fit, config.capital), summarize(held, config.capital)
            gate = acceptance_gate(test_summary, train_summary)
            counts = sum((day.counts for day in held), Counter())
            diag = diagnostics([trade for day in held for trade in day.trades], counts)
            diag["all_attempted_directional_signal_accuracy"] = (
                counts["directional_signals_correct"] / counts["directional_signals"] if counts["directional_signals"] else None
            )
            row[label] = {"in_sample": train_summary, "out_of_sample": test_summary,
                          "retention": gate["retention"], "diagnostics": diag}
            if label == "costed":
                row["gate"] = gate
        row["costed_minus_midpoint_oos_net"] = (
            row["costed"]["out_of_sample"]["net_profit"] - row["midpoint"]["out_of_sample"]["net_profit"]
        )
        rows.append(row)
    baseline = next(row for row in rows if row["strategy"] == "Auto-Regime")
    for row in rows:
        for label in ("costed", "midpoint"):
            stats = row[label]["out_of_sample"]
            stats["vs_spy_dollars"] = stats["net_profit"] - benchmark["net_profit"]
            stats["vs_auto_regime_dollars"] = stats["net_profit"] - baseline[label]["out_of_sample"]["net_profit"]
    return sorted(rows, key=lambda row: row["costed"]["out_of_sample"]["net_profit"], reverse=True), benchmark
