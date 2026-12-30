"""B12 offline research with theoretical SPY vertical prices and matched timing controls."""

import argparse
from bisect import bisect_right
from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from enum import Enum
from functools import lru_cache
from hashlib import file_digest, sha256
from itertools import product
import json
from math import ceil, erf, log, sqrt
from pathlib import Path
from random import Random
from statistics import fmean

from lockean_lite.market_evidence import MarketBar
from lockean_lite.risk_policy import compute_dynamic_contract_quantity

from .audit_baseline import CUTOFF, NY, Frame, Session
from .edge_discovery_sweep import _indicator_rows, approved_vix, load_historical_spy

D = Decimal
SPY_SHA256 = "9e5f39bb415b7e56377caaec874a4fe02343370b49d7637279dd4e47241cf504"
VIX_SHA256 = "35b285feab7f982a4278d8e48279201a7ff1f45d9b27c8c51fe1e36c49467b12"
FIRST = date(2024, 1, 3)
SPLIT = date(2025, 7, 1)
TAKE, STOP = 35, 25
START_CENTS = 1_000_000
DAILY_LOSS_CENTS = 75_000
BENCHMARK_COUNT = 6
RANDOM_TRIALS = 999
BOOTSTRAP_TRIALS = 999
BOOTSTRAP_BLOCK_SESSIONS = 5
SEED = 1202026
MODEL_YEAR_SECONDS = 365 * 86400


class Regime(str, Enum):
    CROSS = "marketable_cross"
    PASSIVE = "passive_mid_limit"
    OPTIMISTIC = "optimistic_mid"

    @property
    def cost(self):
        return D(self.cost_cents) / 100

    @property
    def cost_cents(self):
        return {self.CROSS: 430, self.PASSIVE: 180, self.OPTIMISTIC: 130}[self]


@dataclass(frozen=True, order=True)
class Config:
    width: int
    dte: int
    hold_sessions: int
    adx_min: int
    vix_max: int
    confirmation: str
    regime: Regime
    sizing: str


def grid():
    return tuple(Config(*values) for values in product(
        (5, 10), (5, 10, 14), (1, 3), (25, 30), (22, 26), ("breakout", "pullback"),
        tuple(Regime), ("b11", "static"),
    ))


def verify_digest(path, expected):
    if path.is_symlink():
        raise ValueError("Pinned input cannot be a symlink")
    with path.open("rb") as source:
        if file_digest(source, "sha256").hexdigest() != expected:
            raise ValueError(f"Pinned {path.name} digest mismatch")


def partition_sessions(days):
    days = tuple(days)
    if not days or days != tuple(sorted(set(days))) or any(not FIRST <= day < CUTOFF for day in days):
        raise ValueError("Sessions violate the chronological discovery window")
    return tuple(day for day in days if day < SPLIT), tuple(day for day in days if day >= SPLIT)


def passive_fill(posted, arrival, draw):
    """Probability rises on adverse price moves; a fill pays the posted limit."""
    if arrival > posted:
        return None
    adverse = posted - arrival
    probability = .90 if adverse >= D(".05") else .70 if adverse >= D(".02") else .35
    return posted if draw < probability else None


def stable_seed(*parts):
    raw = json.dumps(parts, separators=(",", ":"), default=str).encode()
    return int.from_bytes(sha256(raw).digest()[:8], "big")


def matched_trials(slots, *, seed, trials=RANDOM_TRIALS):
    if trials < 100 or not slots or any(not slot for slot in slots):
        raise ValueError("Matched controls need nonempty matches and at least 100 trials")
    rng = Random(seed)
    return tuple(fmean(rng.choice(slot) for slot in slots) for _ in range(trials))


def _resample(sessions):
    for session in sessions:
        if len(session.frames) != 390:
            raise ValueError("B12 requires complete 390-minute SPY sessions")
        bars = []
        for start in range(0, len(session.frames), 15):
            group = session.frames[start:start + 15]
            material = [frame.bar for frame in group]
            bars.append(Frame(group[0].start, MarketBar(
                material[-1].timestamp, material[0].open,
                max(bar.high for bar in material), min(bar.low for bar in material),
                material[-1].close, sum(bar.volume for bar in material),
            ), ()))
        yield Session(session.day, tuple(bars))


@dataclass(frozen=True)
class Signal:
    trend: int
    breakout: int
    pullback: int
    adx: float


def _signal_rows(sessions):
    daily = []
    for session, indicators in zip(sessions, _indicator_rows(sessions)):
        direction = 0
        if len(daily) >= 50:
            difference = fmean(daily[-20:]) - fmean(daily[-50:])
            direction = (difference > 0) - (difference < 0)
        rows = []
        bars = [f.bar for f in session.frames]
        for i, (bar, (intraday, _, adx)) in enumerate(zip(bars, indicators)):
            momentum = (bar.close > bars[i - 4].close) - (bar.close < bars[i - 4].close) if i >= 4 else 0
            breakout = pullback = 0
            if i >= 8 and direction and direction == intraday:
                previous = bars[i - 8:i]
                mean = sum(item.close for item in previous[:-1]) / 7
                if direction > 0:
                    breakout = int(bar.close > max(item.high for item in previous))
                    pullback = int(previous[-1].low <= mean and bar.close > previous[-1].high)
                else:
                    breakout = -int(bar.close < min(item.low for item in previous))
                    pullback = -int(previous[-1].high >= mean and bar.close < previous[-1].low)
            rows.append(Signal(momentum, breakout, pullback, adx))
        daily.append(bars[-1].close)
        yield tuple(rows)


@dataclass(frozen=True)
class Contract:
    long_strike: int
    width: int
    side: int
    expiry_day: date
    expiry_epoch: float


@dataclass(frozen=True)
class Outcome:
    contract: Contract
    signal: int
    entry: int
    exit: int
    debit: int
    credit: int
    adverse: int
    stopped: bool


@dataclass(frozen=True)
class Trade:
    outcome: Outcome
    qty: int
    net: int
    equity: int
    session_pnl: int
    session_stops: int


def _vertical_cents(spot, strike, width, side, years, volatility):
    short_strike = strike + side * width
    if years <= 0:
        price = max(0, side * (spot - strike)) - max(0, side * (spot - short_strike))
        return round(price * 100)
    scale = volatility * sqrt(years)

    def premium(k):
        d1 = log(spot / k) / scale + scale / 2
        d2 = d1 - scale
        n1 = (1 + erf(side * d1 / sqrt(2))) / 2
        n2 = (1 + erf(side * d2 / sqrt(2))) / 2
        return side * (spot * n1 - k * n2)

    return round(100 * min(width, max(0, premium(strike) - premium(short_strike))))


class Tape:
    def __init__(self, sessions, vix, incomplete=()):
        self.sessions = tuple(_resample(sessions))
        self.days = tuple(session.day for session in self.sessions)
        self.starts = {day: 26 * i for i, day in enumerate(self.days)}
        self.missing = tuple(sorted(incomplete))
        self.vix = vix
        self.features = tuple(signal for day in _signal_rows(self.sessions) for signal in day)
        self.frames = tuple(frame for day in self.sessions for frame in day.frames)
        self.spots = tuple(float(frame.bar.close) for frame in self.frames)
        self.epochs = tuple(frame.at.timestamp() for frame in self.frames)
        self.mark = lru_cache(maxsize=180_000)(self._mark)
        self.contract = lru_cache(maxsize=75_000)(self._contract)
        self.outcome = lru_cache(maxsize=140_000)(self._outcome)

    def day(self, index):
        return self.days[index // 26]

    def bounds(self, days):
        return self.starts[days[0]], self.starts[days[-1]] + 25

    def _mark(self, contract, index):
        return _vertical_cents(
            self.spots[index], contract.long_strike, contract.width, contract.side,
            (contract.expiry_epoch - self.epochs[index]) / MODEL_YEAR_SECONDS, float(self.vix[self.day(index)]) / 100,
        )

    def _contract(self, signal, width, dte, side):
        spot, day = self.spots[signal], self.day(signal)
        expiry = day + timedelta(days=dte)
        end = datetime.combine(expiry, time(16), NY).timestamp()
        strike = round(spot)
        years, volatility = (end - self.epochs[signal]) / MODEL_YEAR_SECONDS, float(self.vix[day]) / 100
        # Search outward for the nearest strike costing at most $1.10 at
        # decision time. Both modes retain the same $150 premium ceiling.
        low, high = 0, min(strike - width - 1, ceil(4 * spot * volatility * sqrt(years))) if side < 0 else ceil(4 * spot * volatility * sqrt(years))
        while low < high:
            distance = (low + high) // 2
            if _vertical_cents(spot, strike + side * distance, width, side, years, volatility) > 110:
                low = distance + 1
            else:
                high = distance
        return Contract(strike + side * low, width, side, expiry, end)

    def entry_window(self, signal, hold, dte, upper):
        entry = signal + 1
        if entry > upper or self.day(signal) != self.day(entry):
            return None
        day = self.day(entry)
        last_day = min(entry // 26 + hold - 1, upper // 26,
                       bisect_right(self.days, day + timedelta(days=dte)) - 1)
        next_gap = bisect_right(self.missing, day)
        if next_gap < len(self.missing) and self.missing[next_gap] <= self.days[last_day]:
            last_day = min(last_day, bisect_right(self.days, self.missing[next_gap]) - 1)
        # Entry and normal scheduled exits are bounded by 15:45 ET.
        cutoff = min(last_day * 26 + 24, upper)
        if entry >= cutoff or entry % 26 >= 24:
            return None
        return entry, cutoff

    def _outcome(self, signal, side, width, dte, hold, regime, upper):
        window = self.entry_window(signal, hold, dte, upper)
        if window is None:
            return None
        entry, cutoff = window
        contract = self.contract(signal, width, dte, side)
        posted, arrival = self.mark(contract, signal), self.mark(contract, entry)
        debit = arrival
        if regime is Regime.PASSIVE:
            draw = stable_seed(SEED, "passive", self.frames[signal].at, width, dte, side) / 2**64
            if passive_fill(D(posted) / 100, D(arrival) / 100, draw) is None:
                return None
            debit = posted
        stopped = False
        exit_index = cutoff
        for index in range(entry + 1, cutoff):
            observed = self.mark(contract, index)
            stopped = observed * 100 <= debit * (100 - STOP)
            if stopped or observed * 100 >= debit * (100 + TAKE):
                exit_index = index + 1
                break
        return Outcome(contract, signal, entry, exit_index, debit, self.mark(contract, exit_index),
                       max(0, debit - arrival), stopped)


def _qty(outcome, cfg, vix, equity, session_pnl, stops):
    # Half of the configured slippage is charged on entry for the premium
    # cap. The fee is included in cash affordability and all net returns.
    limit_debit = D(outcome.debit) / 100 + D(cfg.regime.cost_cents - 30) / 20000
    premium_cents = outcome.debit * 100
    if not D(".65") <= limit_debit <= D("1.50") or equity < premium_cents + cfg.regime.cost_cents:
        return 0
    size = 1
    if cfg.sizing == "b11":
        size = compute_dynamic_contract_quantity(
            trusted_net_debit=limit_debit, stop_loss_pct=D(STOP) / 100,
            daily_loss_limit_usd=D(DAILY_LOSS_CENTS) / 100, daily_realized_pnl_usd=D(session_pnl) / 100,
            confirmed_session_stops=stops, elevated_volatility=vix >= 22,
        )
    return min(size, equity // (premium_cents + cfg.regime.cost_cents))


def _net(outcome, qty, regime):
    return ((outcome.credit - outcome.debit) * 100 - regime.cost_cents) * qty


def _candidates(tape, cfg, bounds, directional):
    lower, upper = bounds
    for index in range(lower, upper):
        features = tape.features[index]
        if directional:
            if features.trend:
                yield index, features.trend
        elif (features.adx >= cfg.adx_min and tape.vix[tape.day(index)] < cfg.vix_max
              and (side := getattr(features, cfg.confirmation))):
            yield index, side


def simulate(tape, cfg, bounds, *, directional=False, signals=None):
    trades = []
    daily = {}
    equity = START_CENTS
    resume, upper = bounds
    attempts = modeled_fills = 0
    for signal, side in signals if signals is not None else _candidates(tape, cfg, bounds, directional):
        if signal < resume or tape.entry_window(signal, cfg.hold_sessions, cfg.dte, upper) is None:
            continue
        day = tape.day(signal)
        pnl, stops = daily.get(day, (0, 0))
        if stops >= 2 or pnl <= -DAILY_LOSS_CENTS:
            continue
        attempts += 1
        outcome = tape.outcome(signal, side, cfg.width, cfg.dte, cfg.hold_sessions, cfg.regime, upper)
        if outcome is None:
            continue
        modeled_fills += 1
        qty = _qty(outcome, cfg, tape.vix[day], equity, pnl, stops)
        if qty == 0:
            continue
        net = _net(outcome, qty, cfg.regime)
        trades.append(Trade(outcome, qty, net, equity, pnl, stops))
        equity += net
        exit_day = tape.day(outcome.exit)
        exit_pnl, exit_stops = daily.get(exit_day, (0, 0))
        daily[exit_day] = exit_pnl + net, exit_stops + int(outcome.stopped)
        resume = outcome.exit
    return trades, attempts, modeled_fills


def score(tape, cfg, simulations):
    peak = equity = START_CENTS
    worst = worst_pct = 0
    trades = []
    attempts = modeled_fills = 0
    for piece, requested, fills in simulations:
        attempts += requested
        modeled_fills += fills
        for trade in piece:
            trades.append(trade)
            outcome = trade.outcome
            for index in range(outcome.entry, outcome.exit + 1):
                point = equity + ((tape.mark(outcome.contract, index) - outcome.debit) * 100 - cfg.regime.cost_cents) * trade.qty
                peak = max(peak, point)
                worst = max(worst, peak - point)
                worst_pct = max(worst_pct, 100 * (peak - point) / peak)
            equity += trade.net
    wins = [t.net for t in trades if t.net > 0]
    losses = [-t.net for t in trades if t.net < 0]
    net = equity - START_CENTS
    friction = cfg.regime.cost_cents * sum(t.qty for t in trades)
    hold_minutes = [(tape.epochs[t.outcome.exit] - tape.epochs[t.outcome.entry]) / 60 for t in trades]
    return {
        "trades": len(trades), "contracts": sum(t.qty for t in trades),
        "fill_attempts": attempts, "modeled_fills": modeled_fills,
        "modeled_fill_rate": modeled_fills / attempts if attempts else None,
        "net_pnl": net / 100, "gross_pnl": (net + friction) / 100,
        "round_trip_friction": friction / 100,
        "passive_adverse_debit": sum(t.outcome.adverse * t.qty for t in trades),
        "expectancy": net / (100 * len(trades)) if trades else None,
        "win_rate": len(wins) / len(trades) if trades else None,
        "profit_factor": sum(wins) / sum(losses) if losses else "Infinity" if wins else None,
        "max_drawdown_dollars": worst / 100, "max_drawdown_pct": worst_pct,
        "mean_hold_minutes": fmean(hold_minutes) if hold_minutes else None,
        "sample_status": "EXPLORATORY" if len(trades) >= 30 else "INSUFFICIENT_SAMPLE",
    }


def _matched_slots(tape, cfg, bounds, trades):
    """Condition on realized duration and size; preserve one-position exposure."""
    lower, upper = bounds
    slots = []
    for i, trade in enumerate(trades):
        original = trade.outcome
        before = (trades[i - 1].outcome.exit + original.signal) // 2 if i else lower
        after = (original.exit + trades[i + 1].outcome.signal) // 2 if i + 1 < len(trades) else upper
        start = tape.starts[tape.day(original.signal)]
        duration = tape.epochs[original.exit] - tape.epochs[original.entry]
        options = []
        for signal in range(max(start, before), min(start + 25, upper)):
            alternative = tape.outcome(signal, original.contract.side, cfg.width, cfg.dte,
                                       cfg.hold_sessions, cfg.regime, upper)
            if (alternative is None or alternative.exit > after
                    or tape.epochs[alternative.exit] - tape.epochs[alternative.entry] != duration):
                continue
            if _qty(alternative, cfg, tape.vix[tape.day(signal)], trade.equity,
                    trade.session_pnl, trade.session_stops) < trade.qty:
                continue
            options.append(_net(alternative, trade.qty, cfg.regime))
        if trade.net not in options:
            raise ValueError("Matching failed to reproduce the observed position")
        slots.append(tuple(options))
    return tuple(slots)


def _directional_uncertainty(tape, bounds, observed, benchmark, seed):
    """Pair exit-session totals in circular blocks to retain short serial dependence."""
    if min(len(observed), len(benchmark)) < 30:
        return None
    first, last = (index // 26 for index in bounds)
    count = last - first + 1
    if count < BOOTSTRAP_BLOCK_SESSIONS:
        return None
    days = [[0, 0, 0, 0] for _ in range(count)]
    for offset, trades in ((0, observed), (2, benchmark)):
        for trade in trades:
            row = days[trade.outcome.exit // 26 - first]
            row[offset] += trade.net
            row[offset + 1] += 1
    actual = fmean(t.net for t in observed) - fmean(t.net for t in benchmark)
    rng = Random(seed)
    estimates = []
    for _ in range(BOOTSTRAP_TRIALS):
        left = right = left_count = right_count = 0
        for position in range(0, count, BOOTSTRAP_BLOCK_SESSIONS):
            start = rng.randrange(count)
            for shift in range(min(count - position, BOOTSTRAP_BLOCK_SESSIONS)):
                pnl, n, base, base_n = days[(start + shift) % count]
                left += pnl
                left_count += n
                right += base
                right_count += base_n
        if left_count and right_count:
            estimates.append(left / left_count - right / right_count)
    if len(estimates) < 100:
        return None
    estimates.sort()
    width = len(estimates) - 1
    return {
        "seed": seed, "usable_trials": len(estimates), "block_sessions": BOOTSTRAP_BLOCK_SESSIONS,
        "bootstrap_95pct_interval": [estimates[int(width * q)] / 100 for q in (.025, .975)],
        "centered_bootstrap_upper_tail_p": (1 + sum(value - actual >= actual for value in estimates)) / (len(estimates) + 1),
    }


def _benchmark(tape, cfg, bounds, simulation, observed, label):
    trades = simulation[0]
    directional_sim = simulate(tape, cfg, bounds, directional=True)
    directional = score(tape, cfg, [directional_sim])
    direction_stats = _directional_uncertainty(tape, bounds, trades, directional_sim[0],
                                               stable_seed(SEED, cfg, label, "directional"))
    record = {
        "directional": directional, "directional_uncertainty": direction_stats,
        "excess_net_expectancy_vs_directional": (
            observed["expectancy"] - directional["expectancy"]
            if observed["expectancy"] is not None and directional["expectancy"] is not None else None
        ),
        "random": None,
    }
    if not trades:
        return record
    slots = _matched_slots(tape, cfg, bounds, trades)
    seed = stable_seed(SEED, cfg, label)
    trials = matched_trials(slots, seed=seed)
    actual = fmean(trade.net for trade in trades)
    pvalue = (1 + sum(value >= actual for value in trials)) / (len(trials) + 1)
    percentile = 100 * (sum(value < actual for value in trials) + .5 * sum(value == actual for value in trials)) / len(trials)
    record["random"] = {
        "seed": seed, "trials": len(trials), "slots": len(slots),
        "slots_with_alternatives": sum(len(slot) > 1 for slot in slots),
        "candidate_times_per_slot": fmean(map(len, slots)),
        "expectancy": fmean(trials) / 100,
        "excess_net_expectancy_vs_random": (actual - fmean(trials)) / 100,
        "empirical_upper_tail_p": pvalue, "percentile_rank": percentile,
        "trial_expectancies": [value / 100 for value in trials],
    }
    return record


def _rank_key(item):
    cfg, row, _ = item
    a = row["period_a"]
    return (a["trades"] < 30, a["expectancy"] is None, -(a["expectancy"] or 0), -a["trades"], cfg)


def _select_benchmarks(ranked):
    selected = []
    for regime in Regime:
        signals = set()
        for candidate in ranked:
            cfg = candidate[0]
            identity = (cfg.width, cfg.dte, cfg.hold_sessions, cfg.adx_min, cfg.vix_max, cfg.confirmation)
            if cfg.regime is regime and identity not in signals:
                selected.append(candidate)
                signals.add(identity)
                if len(signals) == BENCHMARK_COUNT // len(Regime):
                    break
    return sorted(selected, key=_rank_key)


def evaluate(tape):
    period_a, period_b = partition_sessions(tape.days)
    if not period_a or not period_b:
        raise ValueError("Both chronological periods must have admitted sessions")
    a_bounds, b_bounds = tape.bounds(period_a), tape.bounds(period_b)

    @lru_cache(maxsize=None)
    def eligible(adx, vix, mode, bounds):
        # These are the only fields inspected by the entry filter.
        cfg = Config(5, 5, 1, adx, vix, mode, Regime.CROSS, "static")
        return tuple(_candidates(tape, cfg, bounds, False))

    ranked = []
    for cfg in grid():
        a, b = (simulate(tape, cfg, bounds, signals=eligible(cfg.adx_min, cfg.vix_max, cfg.confirmation, bounds))
                for bounds in (a_bounds, b_bounds))
        row = {"config": asdict(cfg), "period_a": score(tape, cfg, [a]), "period_b": score(tape, cfg, [b]),
               "full": score(tape, cfg, [a, b])}
        ranked.append((cfg, row, (a, b)))
    ranked.sort(key=_rank_key)
    selected = _select_benchmarks(ranked)
    indexed = {cfg: row for cfg, row, _ in ranked}
    for cfg, row, (a, b) in selected:
        paired = indexed[Config(cfg.width, cfg.dte, cfg.hold_sessions, cfg.adx_min, cfg.vix_max,
                                cfg.confirmation, cfg.regime, "static" if cfg.sizing == "b11" else "b11")]
        row["sizing_counterpart"] = {
            "sizing": paired["config"]["sizing"],
            **{period: paired[period] for period in ("period_a", "period_b", "full")},
        }
        benchmarks = row["benchmarks"] = {
            "period_a": _benchmark(tape, cfg, a_bounds, a, row["period_a"], "A"),
            "period_b": _benchmark(tape, cfg, b_bounds, b, row["period_b"], "B"),
        }
        random_b = benchmarks["period_b"]["random"]
        direction_b = benchmarks["period_b"]["directional_uncertainty"]
        family_size = 2 * len(selected)
        if random_b is not None:
            random_b["bonferroni_p"] = min(1, random_b["empirical_upper_tail_p"] * family_size)
        if direction_b is not None:
            direction_b["bonferroni_p"] = min(1, direction_b["centered_bootstrap_upper_tail_p"] * family_size)
        row["positive_and_stable"] = all(
            row[period]["trades"] >= 30 and row[period]["expectancy"] > 0 for period in ("period_a", "period_b")
        )
        row["outperformance_supported"] = bool(
            row["positive_and_stable"] and random_b and direction_b
            and random_b["slots_with_alternatives"] >= 30 and random_b["bonferroni_p"] < .05
            and direction_b["bonferroni_p"] < .05
            and random_b["excess_net_expectancy_vs_random"] > 0
            and benchmarks["period_b"]["excess_net_expectancy_vs_directional"] > 0
        )
    return [row for _, row, _ in ranked]


def load_inputs(manifest, vix_path):
    verify_digest(manifest, SPY_SHA256)
    verify_digest(vix_path, VIX_SHA256)
    sessions, coverage = load_historical_spy(manifest, SPY_SHA256)
    vix = approved_vix(vix_path, VIX_SHA256, sessions, allow_initial_missing=True, evidence=coverage,
                       observed_spy_days=coverage.pop("_observed_spy_days", None))
    coverage["missing_prior_vix_excluded"] = [str(session.day) for session in sessions if session.day not in vix]
    sessions = tuple(session for session in sessions if session.day in vix)
    partition_sessions(session.day for session in sessions)
    coverage.update(
        evaluated_minute_bars=sum(len(session.frames) for session in sessions),
        evaluated_sessions=len(sessions), first_session=str(sessions[0].day), last_session=str(sessions[-1].day),
        first_bar_start=sessions[0].frames[0].start.isoformat(), last_bar_end=sessions[-1].frames[-1].at.isoformat(),
    )
    return sessions, vix, coverage


def _label(cfg):
    return (f"${cfg['width']} / {cfg['dte']} DTE / {cfg['hold_sessions']} session(s) / "
            f"ADX {cfg['adx_min']} / VIX < {cfg['vix_max']} / {cfg['confirmation']} / "
            f"{Regime(cfg['regime']).value} / {cfg['sizing']}")


def _money(value):
    return "—" if value is None else f"{value:+.2f}"


def render_markdown(report):
    cover = report["coverage"]
    configurations = report["configurations"]
    sufficient_positive_b = sum(row["period_b"]["trades"] >= 30 and row["period_b"]["expectancy"] > 0
                                for row in configurations)
    selected = [row for row in configurations if "benchmarks" in row]
    supported = sum(row["outperformance_supported"] for row in selected)
    lines = [
        "# B12 structural edge and benchmarks", "",
        "**Founder-approved historical SPY and prior VIX inputs. Theoretical option marks and simulated execution.**", "",
        f"Evaluated {cover['evaluated_minute_bars']:,} one-minute bars in {cover['evaluated_sessions']} complete sessions "
        f"({cover['first_session']} to {cover['last_session']}).",
        f"- Approved SPY SHA-256 `{report['spy_sha256']}`",
        f"- Approved VIX SHA-256 `{report['vix_sha256']}`", "",
        report["model"], "",
        "Period A ranks the grid and selects two distinct signal/structure configurations per execution regime. Period B "
        "evaluates the frozen selections. Positive results are exploratory modeled estimates.",
        f"{sufficient_positive_b} of {len(configurations)} configurations were positive in B with at least 30 trades. "
        f"{supported} of {len(selected)} frozen selections met the two-benchmark outperformance criteria.",
        "Matched trials condition on filled entries, original account risk state, side, exact quantity, same date, "
        "hold time, nonoverlapping trade windows, and identical market/exit rules. Singleton slots retain their original trade. "
        "The simple benchmark uses the sign of the prior hour's SPY move. Its expectancy difference uses a paired five-session block bootstrap.",
        "Round-trip cost per contract: marketable $4.30 ($4.00 slippage plus $0.30 fees), "
        "passive $1.80 ($1.50 plus $0.30), optimistic $1.30 ($1.00 plus $0.30). "
        "The passive posted-limit disadvantage also enters gross P&L.",
        "Full-window drawdown stitches the independently reset A/B paths and includes theoretical liquidation marks. "
        "Positions are flattened before known gaps in the admitted SPY coverage as an offline censoring rule.", "",
        "## Period A selections", "",
        "| Width / horizon / filter / execution / sizing | A trades | A net/trade | B trades | B net/trade | B excess vs random | B directional net/trade | B random p (adjusted) | B directional p (adjusted) | B random slots with alternatives |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in report["configurations"]:
        if "benchmarks" not in row:
            continue
        a, b, control = row["period_a"], row["period_b"], row["benchmarks"]["period_b"]
        random = control["random"] or {}
        pvalue = random.get("bonferroni_p")
        direction_p = (control["directional_uncertainty"] or {}).get("bonferroni_p")
        alternative_count = f"{random['slots_with_alternatives']}/{random['slots']}" if random else "—"
        lines.append(
            f"| {_label(row['config'])} | {a['trades']} | {_money(a['expectancy'])} | {b['trades']} | {_money(b['expectancy'])} | "
            f"{_money(random.get('excess_net_expectancy_vs_random'))} | {_money(control['directional']['expectancy'])} | "
            f"{'—' if pvalue is None else f'{pvalue:.3f}'} | {'—' if direction_p is None else f'{direction_p:.3f}'} | {alternative_count} |"
        )
    lines += [
        "", "## Paired B11 versus static sizing", "",
        "| Selection | B11 A / B net per trade | Static A / B net per trade |",
        "|---|---:|---:|",
    ]
    for row in report["configurations"]:
        if "sizing_counterpart" not in row:
            continue
        pair = {row["config"]["sizing"]: row, row["sizing_counterpart"]["sizing"]: row["sizing_counterpart"]}
        b11, static = pair["b11"], pair["static"]
        lines.append(
            f"| {_label(row['config'])} | {_money(b11['period_a']['expectancy'])} / {_money(b11['period_b']['expectancy'])} | "
            f"{_money(static['period_a']['expectancy'])} / {_money(static['period_b']['expectancy'])} |"
        )
    lines += [
        "", "## All configurations ranked by Period A", "",
        "| Width / horizon / filter / execution / sizing | A trades | A net/trade | B trades | B net/trade | Full net | Full max DD $ / % | Full win rate | Full PF | Full sample |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for row in report["configurations"]:
        a, b, full = (row[key] for key in ("period_a", "period_b", "full"))
        rate = full["win_rate"]
        pf = full["profit_factor"]
        lines.append(
            f"| {_label(row['config'])} | {a['trades']} | {_money(a['expectancy'])} | {b['trades']} | {_money(b['expectancy'])} | "
            f"{_money(full['net_pnl'])} | {full['max_drawdown_dollars']:.2f} / {full['max_drawdown_pct']:.2f}% | "
            f"{'—' if rate is None else f'{rate:.1%}'} | {'—' if pf is None else pf if isinstance(pf, str) else f'{pf:.2f}'} | {full['sample_status']} |"
        )
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--vix", required=True, type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("research/reports"))
    args = parser.parse_args(argv)
    files = [args.output_dir / f"b12_structural_edge_summary.{ext}" for ext in ("md", "json")]
    if any(path.exists() for path in files):
        parser.error("Use a fresh directory to preserve earlier evidence")
    sessions, vix, coverage = load_inputs(args.manifest, args.vix)
    missing = [date.fromisoformat(day) for day in coverage["incomplete_sessions_excluded"]]
    tape = Tape(sessions, vix, missing)
    rows = evaluate(tape)
    report = {
        "schema": "lockean.offline.b12-structural-edge.v1",
        "spy_sha256": SPY_SHA256, "vix_sha256": VIX_SHA256, "coverage": coverage,
        "model": "European lognormal SPY vertical marks using prior-date VIX as flat implied volatility, zero rates and "
                 "dividends. Strike and theoretical expiry fixed at signal close. Changes in spot, remaining calendar "
                 "time and prior VIX drive delta, theta and vega exposure. Strikes/expiries are theoretical.",
        "assumptions": {
            "decision_interval_minutes": 15, "eod_exit_et": "15:45", "target_pct": TAKE, "stop_pct": STOP,
            "starting_equity": START_CENTS / 100, "full_debit_cap": 150, "daily_loss_limit": DAILY_LOSS_CENTS / 100,
            "max_stops_per_day": 2, "sma_daily_windows": [20, 50], "strict_intraday_alignment": "SMA50/200 and VWAP",
            "contract_budget_target": 1.10, "random_seed": SEED, "random_trials_per_config_period": RANDOM_TRIALS,
            "directional_bootstrap_trials": BOOTSTRAP_TRIALS, "bootstrap_block_sessions": BOOTSTRAP_BLOCK_SESSIONS,
            "costs_per_contract": {mode.value: float(mode.cost) for mode in Regime},
            "fee_per_contract": .30,
            "slippage_per_contract": {mode.value: (mode.cost_cents - 30) / 100 for mode in Regime},
            "passive": "Next 15-minute mark must be at or below posted midpoint. Fill odds are 35%, 70% on >= $0.02 "
                       "deterioration, and 90% on >= $0.05. A fill pays posted limit rather than receiving price improvement. "
                       "Passive adverse debit already enters P&L through the worse entry and is shown separately.",
            "optimistic": "All modeled eligible quotes fill at next mark under the lower cost assumption.",
            "marketable": "All modeled eligible quotes fill at next mark plus the configured round-trip cost.",
            "period_a": ["2024-01-03", "2025-06-30"], "period_b": ["2025-07-01", "2026-10-19"],
        },
        "configurations": rows,
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for path, body in zip(files, (render_markdown(report), json.dumps(report, allow_nan=False) + "\n")):
        with path.open("x", encoding="utf-8", newline="\n") as output:
            output.write(body)


if __name__ == "__main__":
    main()
