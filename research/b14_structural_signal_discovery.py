"""B14 exploratory SPY structural hypotheses and independently timed benchmarks."""

import argparse
from collections import deque
from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal
from itertools import product
import json
from pathlib import Path

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from .audit_baseline import CUTOFF
from .b12_structural_edge_sweep import FIRST, SPLIT
from .b13_1_underlying_signal_qualification import (
    MIN_ALTERNATIVES, MIN_TRADES, PERIODS, SPY_SHA256, TRIALS, VIX_SHA256,
    _cluster_interval, bh_adjust, build_bootstrap, build_matching, verify_inputs,
    window_days,
)
from .edge_discovery_sweep import _approved_json, load_historical_spy


SEED = 1402026
HORIZONS = (60, 120, 240, "EOD")
VIX_BUCKETS = ("below_18", "18_to_below_24", "24_or_higher")
GAP_BUCKETS = ("moderate", "large")
QUALIFIED = "QUALIFIED_FOR_INSTRUMENT_TEST"
STOP = "STOP_AND_REASSESS"
PRIOR_CONFIG_COUNTS = {"B11": 1944, "B12": 576, "B13.1": 240}
EQUITY_COST_BPS = 1.0
SINGLE_LEG_REFERENCE = 1.50
SPREAD_REFERENCE = 4.30
COST_METRICS = (
    "equity_net_expectancy_bps", "equity_net_expectancy_dollars_per_100_shares",
    "after_1_50_reference_dollars", "after_4_30_reference_dollars",
    "max_net_drawdown_bps", "max_net_drawdown_dollars_per_100_shares",
)
SESSION_MINUTES = 390
NOON = 150
EOD = 375


@dataclass(frozen=True)
class Event:
    minute: int  # Minutes elapsed since 09:30 at the completed reference close.
    direction: int


@dataclass(frozen=True)
class MarketDay:
    opening: Decimal
    close: np.ndarray
    high: np.ndarray
    low: np.ndarray
    volume: np.ndarray

    @classmethod
    def from_session(cls, session):
        bars = [frame.bar for frame in session.frames]
        return cls(bars[0].open, *(np.array([float(getattr(bar, key)) for bar in bars])
                                  for key in ("close", "high", "low", "volume")))


@dataclass(frozen=True)
class Config:
    hypothesis: str
    signal: str
    horizon: int | str
    opening_minutes: int | None = None
    gap_bucket: str | None = None
    vix_bucket: str | None = None


@dataclass(frozen=True)
class Signals:
    opening: dict
    overnight_gap: tuple | None
    compression: dict


def grid():
    ranges = (Config("A", signal, horizon, opening_minutes=minutes)
              for signal, minutes, horizon in product(("continuation", "failed_breakout_proxy"), (15, 30), HORIZONS))
    gaps = (Config("B", signal, horizon, gap_bucket=gap, vix_bucket=vix)
            for signal, gap, vix, horizon in product(("continuation", "fade"), GAP_BUCKETS, (*VIX_BUCKETS, None), HORIZONS))
    compression = (Config("C", signal, horizon)
                   for signal, horizon in product(("nr7", "causal_squeeze"), HORIZONS))
    return (*ranges, *gaps, *compression)


def check_window(days):
    return window_days(days)


def prior_vix_by_session(observed_days, closes):
    return {current: closes[previous] for previous, current in zip(observed_days, observed_days[1:])
            if previous in closes}


def load_approved(manifest, vix_path, *, spy_sha=SPY_SHA256, vix_sha=VIX_SHA256):
    verify_inputs(manifest, vix_path, spy_sha, vix_sha)
    sessions, coverage = load_historical_spy(manifest, spy_sha)
    observed = sorted(coverage.pop("_observed_spy_days"))
    payload = _approved_json(vix_path, vix_sha, "pre-rnd-vix.json")
    if payload.get("schema") == "lockean.offline.vix-closes.v1":
        records = payload["closes"]
    elif payload.get("symbol") == "VIX" and payload.get("row_count") == len(payload.get("records", ())):
        records = payload["records"]
    else:
        raise ValueError("Unsupported approved VIX wrapper")
    days = [date.fromisoformat(row["date"]) for row in records]
    if not days or days != sorted(set(days)) or any(day >= CUTOFF for day in days):
        raise ValueError("VIX dates must be unique, chronological, and pre-R&D")
    values = [Decimal(str(row["close"])) for row in records]
    if any(not value.is_finite() or not 0 < value <= 200 for value in values):
        raise ValueError("Invalid approved VIX close")
    prior_days = dict(zip(observed[1:], observed))
    prior = prior_vix_by_session(observed, dict(zip(days, values)))
    eligible = tuple(session for session in sessions if session.day >= FIRST and session.day in prior)
    checked = check_window(session.day for session in eligible)
    full_days = {session.day for session in sessions}
    coverage.update(
        vix_rows=len(days), vix_first_date=str(days[0]), vix_last_date=str(days[-1]),
        gap_previous_full_close_unavailable=[str(session.day) for session in eligible
                                             if prior_days[session.day] not in full_days],
        missing_prior_vix_excluded=[str(session.day) for session in sessions if session.day not in prior],
        first_session=str(checked[0]), last_session=str(checked[-1]), evaluated_sessions=len(checked),
        evaluated_minute_bars=sum(len(session.frames) for session in eligible),
    )
    return sessions, eligible, prior_days, prior, coverage


def opening_range_events(day, minutes, atr20):
    if len(day.close) <= minutes:
        return None, None
    upper, lower = max(day.high[:minutes]), min(day.low[:minutes])
    continuation = reversal = None
    outside = None
    checked_first_break = False
    for minute, close in enumerate(day.close[minutes:NOON + 14], minutes + 1):
        direction = 1 if close > upper else -1 if close < lower else 0
        if direction:
            if minute < NOON and not checked_first_break:
                if atr20 is not None and upper - lower <= 1.5 * atr20:
                    continuation = Event(minute, direction)
                checked_first_break = True
            if minute < NOON and (outside is None or direction != outside.direction):
                outside = Event(minute, direction)
        elif outside is not None:
            if minute - outside.minute <= 15:
                reversal = Event(minute, -outside.direction)
                break
            outside = None
    return continuation, reversal


def gap_event(day, previous_close):
    if previous_close is None or len(day.close) < 5:
        return None
    gap = (day.opening - previous_close) / previous_close
    if abs(gap) < Decimal(".0025"):
        return None
    bucket = "moderate" if abs(gap) <= Decimal(".006") else "large"
    return bucket, Event(5, 1 if gap > 0 else -1)


def nr7_range(completed_ranges):
    if len(completed_ranges) < 7:
        return None
    previous = completed_ranges[-1]
    if previous[0] - previous[1] == min(high - low for high, low in completed_ranges[-7:]):
        return previous
    return None


def squeeze_ranges(day):
    # Exclude the candidate minute from each 60-minute range.
    return (sliding_window_view(day.high[:-1], 60).max(axis=1),
            sliding_window_view(day.low[:-1], 60).min(axis=1))


def compression_events(day, prior_nr7, prior_squeeze):
    averages = sliding_window_view(day.volume[:-1], 20).mean(axis=1)
    volume_ok = (averages > 0) & (day.volume[20:] >= 1.5 * averages)
    nr7 = squeeze = None
    if prior_nr7 is not None:
        nr7 = _first_expansion(day.close[20:], *prior_nr7, volume_ok, 21)
    if prior_squeeze is not None:
        high, low = squeeze_ranges(day)
        squeeze = _first_expansion(day.close[60:], high, low, volume_ok[40:] & (high - low <= prior_squeeze), 61)
    return nr7, squeeze


def _first_expansion(close, upper, lower, volume_ok, first_minute):
    candidates = np.flatnonzero(volume_ok & ((close > upper) | (close < lower)))
    if not len(candidates):
        return None
    index = int(candidates[0])
    boundary = upper if np.isscalar(upper) else upper[index]
    return Event(first_minute + index, 1 if close[index] > boundary else -1)


def signal_tape(all_sessions, eligible, previous_observed):
    admitted = {session.day for session in eligible}
    history = deque(maxlen=7)
    prior_squeezes = deque(maxlen=20)
    true_ranges = deque(maxlen=20)
    previous = None
    result = {}
    for session in all_sessions:
        tape = MarketDay.from_session(session)
        previous_close = None
        if previous is not None and previous.day == previous_observed.get(session.day):
            previous_close = previous.frames[-1].bar.close

        if session.day in admitted:
            atr20 = sum(true_ranges) / 20 if len(true_ranges) == 20 and np.isfinite(true_ranges).all() else None
            opening = {minutes: opening_range_events(tape, minutes, atr20) for minutes in (15, 30)}
            quartile = np.quantile(prior_squeezes, .25, axis=0) if len(prior_squeezes) == 20 else None
            nr7, squeeze = compression_events(tape, nr7_range(list(history)), quartile)
            result[session.day] = (tape, Signals(
                opening, gap_event(tape, previous_close), {"nr7": nr7, "causal_squeeze": squeeze},
            ))

        highest, lowest = float(tape.high.max()), float(tape.low.min())
        history.append((highest, lowest))
        high, low = squeeze_ranges(tape)
        prior_squeezes.append(high - low)
        if previous_close is not None:
            close = float(previous_close)
            true_ranges.append(max(highest - lowest, highest - close, close - lowest))
        else:
            # A missing 15:59 close invalidates that day's exact true range.
            # Retain the missing observation in the rolling 20-session window.
            true_ranges.append(float("nan"))
        previous = session
    return result


def vix_bucket(close):
    if close < 18:
        return VIX_BUCKETS[0]
    return VIX_BUCKETS[1] if close < 24 else VIX_BUCKETS[2]


def end_minute(entry, horizon):
    end = EOD if horizon == "EOD" else entry + horizon
    return end if entry + 30 <= end <= SESSION_MINUTES else None


def signal_for(config, signals):
    if config.hypothesis == "A":
        return signals.opening[config.opening_minutes][int(config.signal == "failed_breakout_proxy")]
    if config.hypothesis == "C":
        return signals.compression[config.signal]
    gap = signals.overnight_gap
    if gap is None or gap[0] != config.gap_bucket:
        return None
    event = gap[1]
    return event if config.signal == "continuation" else Event(event.minute, -event.direction)


def independent_momentum(day, horizon):
    available = 0
    events = []
    for minute in (5, *range(30, SESSION_MINUTES, 30)):
        end = end_minute(minute, horizon)
        if end is None:
            break
        if minute < available:
            continue
        previous = float(day.opening) if minute == 5 else day.close[minute - 6]
        last = day.close[minute - 1]
        if last != previous:
            events.append(Event(minute, 1 if last > previous else -1))
            available = end
    return events


def evaluate_matching(strata):
    matching = build_matching(strata, seed=SEED)
    # The B13.1 builder omits thin strata. B14's floor applies to the median,
    # so retain smaller pools if every trade still has an alternative date.
    rng = np.random.default_rng(SEED + 1)
    for day, pool in matching.pools.items():
        if len(pool) <= 1 or len(pool) > MIN_ALTERNATIVES or day != pool[0]:
            continue
        for trial in range(TRIALS):
            draw = rng.permutation(pool)
            while np.any(draw == pool):
                draw = rng.permutation(pool)
            matching.targets[trial, pool] = draw
    return matching


def measurement_tape(tapes, horizon, minutes):
    # Indexed by day and completed entry minute. Each row holds the exact same
    # entry clock and holding period for the event and all matched dates.
    closes = np.array([day.close for day in tapes])
    highs = np.array([day.high for day in tapes])
    lows = np.array([day.low for day in tapes])
    data = np.full((len(tapes), SESSION_MINUTES + 1, 4), np.nan)
    reference = np.full((len(tapes), SESSION_MINUTES + 1), np.nan)
    for minute in sorted(minutes):
        end = end_minute(minute, horizon)
        start = closes[:, minute - 1]
        change = closes[:, end - 1] - start
        favorable = np.maximum(0, highs[:, minute:end].max(axis=1) - start)
        adverse = np.maximum(0, start - lows[:, minute:end].min(axis=1))
        factor = 10000 / start
        data[:, minute] = np.column_stack((change * factor, change * 100, favorable * factor, adverse * factor))
        reference[:, minute] = start
    return data, reference


def approximate_costs(bps, reference_prices):
    dollars_per_bps = reference_prices / 100
    gross = bps * dollars_per_bps
    net_bps = bps - EQUITY_COST_BPS
    net_dollars = net_bps * dollars_per_bps
    cumulative_bps = np.r_[0, net_bps.cumsum()]
    cumulative_dollars = np.r_[0, net_dollars.cumsum()]
    return {
        "equity_net_expectancy_bps": float(net_bps.mean()),
        "equity_net_expectancy_dollars_per_100_shares": float(net_dollars.mean()),
        "after_1_50_reference_dollars": float(gross.mean() - SINGLE_LEG_REFERENCE),
        "after_4_30_reference_dollars": float(gross.mean() - SPREAD_REFERENCE),
        "max_net_drawdown_bps": float((np.maximum.accumulate(cumulative_bps) - cumulative_bps).max()),
        "max_net_drawdown_dollars_per_100_shares": float(
            (np.maximum.accumulate(cumulative_dollars) - cumulative_dollars).max()),
    }


def _trade_arrays(trades):
    return np.array([(day, event.minute, event.direction) for day, event in trades], dtype=np.int32).T


def summarize(trades, momentum, data, reference, matching, draws):
    count = len(trades)
    n_benchmark = len(momentum)
    result = {
        "trades": count, "sample_status": "EXPLORATORY" if count >= MIN_TRADES else "INSUFFICIENT_SAMPLE",
        "mean_signed_return_bps": None, "mean_signed_dollars_per_100_shares": None,
        "mean_mfe_bps": None, "mean_mae_bps": None, "mfe_mae_ratio": None,
        "momentum_trades": n_benchmark, "momentum_mean_bps": None, "momentum_equity_net_expectancy_bps": None,
        "excess_vs_momentum_bps": None,
        "matching_status": "NO_TRADES", "min_alternative_slots": None, "median_alternative_slots": None,
        "matched_random_mean_bps": None, "matched_random_equity_net_expectancy_bps": None,
        "random_excess_ci95_bps": None, "excess_vs_random_bps": None,
        "empirical_one_sided_p": None, "fdr_adjusted_p": None,
    }
    result.update(dict.fromkeys(COST_METRICS))
    if n_benchmark:
        days, minutes, sides = _trade_arrays(momentum)
        result["momentum_mean_bps"] = float((data[days, minutes, 0] * sides).mean())
        result["momentum_equity_net_expectancy_bps"] = result["momentum_mean_bps"] - EQUITY_COST_BPS
    if not count:
        return result
    days, minutes, sides = _trade_arrays(trades)
    returns, dollars, highs, lows = data[days, minutes].T
    signed = returns * sides
    favorable = float(np.where(sides > 0, highs, lows).mean())
    adverse = float(np.where(sides > 0, lows, highs).mean())
    slots = matching.alternatives[days]
    minimum, median = int(slots.min()), float(np.median(slots))
    covered = minimum > 0 and median >= MIN_ALTERNATIVES
    result.update(
        mean_signed_return_bps=float(signed.mean()),
        mean_signed_dollars_per_100_shares=float((dollars * sides).mean()),
        mean_mfe_bps=favorable, mean_mae_bps=adverse, mfe_mae_ratio=favorable / adverse if adverse else None,
        min_alternative_slots=minimum, median_alternative_slots=median,
        matching_status="MATCHED" if covered else "INSUFFICIENT_ALTERNATIVES",
    )
    result.update(approximate_costs(signed, reference[days, minutes]))
    if n_benchmark:
        result["excess_vs_momentum_bps"] = result["mean_signed_return_bps"] - result["momentum_mean_bps"]
    if not covered or count < MIN_TRADES:
        return result
    expected = np.array([
        side * data[pool[pool != day], minute, 0].mean()
        for day, minute, side in zip(days, minutes, sides) for pool in (matching.pools[day],)
    ])
    null = (data[matching.targets[:, days], minutes, 0] * sides).mean(axis=1)
    result.update(
        matched_random_mean_bps=float(expected.mean()),
        matched_random_equity_net_expectancy_bps=float(expected.mean() - EQUITY_COST_BPS),
        excess_vs_random_bps=float((signed - expected).mean()),
        random_excess_ci95_bps=_cluster_interval(days, signed - expected, draws, len(data)),
        empirical_one_sided_p=(1 + int((null >= signed.mean() - 1e-12).sum())) / (TRIALS + 1),
    )
    return result


def apply_gate(rows):
    tests = [row[period] for row in rows for period in PERIODS]
    observed = [item["empirical_one_sided_p"] for item in tests]
    for item, raw, adjusted in zip(tests, observed, bh_adjust([p if p is not None else 1 for p in observed])):
        item["fdr_adjusted_p"] = adjusted if raw is not None else None
    for row in rows:
        row["gate"] = QUALIFIED if all(_qualifies(row[label]) for label in PERIODS[:2]) else STOP


def _qualifies(item):
    return (
        item["trades"] >= MIN_TRADES
        and item["fdr_adjusted_p"] is not None and item["fdr_adjusted_p"] < .10
        and item["median_alternative_slots"] >= MIN_ALTERNATIVES
        and item["excess_vs_random_bps"] > 0 and (item["excess_vs_momentum_bps"] or 0) > 0
        and item["equity_net_expectancy_bps"] > 0
    )


def run_study(all_sessions, eligible, previous_observed, prior):
    days = check_window(session.day for session in eligible)
    observed = signal_tape(all_sessions, eligible, previous_observed)
    tapes, signals = zip(*(observed[day] for day in days))
    buckets = [vix_bucket(prior[day]) for day in days]
    ids = ["period_a" if day < SPLIT else "period_b" for day in days]
    groups = {period: np.flatnonzero(np.array(ids) == period) for period in PERIODS[:2]}
    matching = evaluate_matching(list(zip(ids, buckets)))
    bootstrap = build_bootstrap(groups, seed=SEED + 2)
    rows = []
    for horizon in HORIZONS:
        subset = [config for config in grid() if config.horizon == horizon]
        scheduled = [(idx, event) for idx, day in enumerate(tapes) for event in independent_momentum(day, horizon)]
        selected = {}
        for config in subset:
            selected[config] = [
                (idx, event) for idx, record in enumerate(signals)
                if (config.vix_bucket is None or buckets[idx] == config.vix_bucket)
                and (event := signal_for(config, record)) is not None and end_minute(event.minute, horizon) is not None
            ]
        minutes = {e.minute for _, e in scheduled}
        minutes.update(e.minute for trades in selected.values() for _, e in trades)
        data, reference = measurement_tape(tapes, horizon, minutes)
        for config, trades in selected.items():
            benchmark = [(idx, event) for idx, event in scheduled
                         if config.vix_bucket is None or buckets[idx] == config.vix_bucket]
            row = {"config": asdict(config)}
            for period in PERIODS:
                signal_rows = [row for row in trades if period == "full" or ids[row[0]] == period]
                momentum_rows = [row for row in benchmark if period == "full" or ids[row[0]] == period]
                row[period] = summarize(signal_rows, momentum_rows, data, reference, matching, bootstrap[period])
            rows.append(row)
    apply_gate(rows)
    return rows, {period: len(indices) for period, indices in groups.items()}

def _label(config):
    description = f"{config['hypothesis']} {config['signal'].replace('_', ' ')}"
    if config["opening_minutes"]:
        description += f" / {config['opening_minutes']}m opening range"
    if config["gap_bucket"]:
        vix = config["vix_bucket"] or "all"
        description += f" / {config['gap_bucket']} gap / VIX {vix.replace('_', ' ')}"
    duration = "EOD" if config["horizon"] == "EOD" else f"{config['horizon']}m"
    return f"{description} / {duration}"


def representatives(configurations):
    def rank(row):
        metrics = row["period_a"]
        excess = metrics["excess_vs_random_bps"]
        return excess is None, -(excess or 0), -(metrics["mean_signed_return_bps"] or 0)

    return [min((row for row in configurations if row["config"]["hypothesis"] == family), key=rank)
            for family in ("A", "B", "C")]


def _display(value, digits=2):
    return "—" if value is None else f"{value:.{digits}f}"


def _pair(row, key, digits=2):
    return " / ".join(_display(row[p][key], digits) for p in PERIODS[:2])


def render_markdown(report):
    coverage, rows = report["coverage"], report["configurations"]
    lines = [
        "# B14 structural SPY signal discovery", "",
        "**In-sample / exploratory design. Both periods informed earlier studies.**", "",
        f"**Decision gate: {report['decision_gate']}**", "",
        f"Evaluated {coverage['evaluated_minute_bars']:,} one-minute bars across {coverage['evaluated_sessions']} complete "
        f"sessions from {coverage['first_session']} through {coverage['last_session']}.",
        f"Period A has {report['period_sessions']['period_a']} sessions. Period B has {report['period_sessions']['period_b']}.",
        f"Cumulative configurations: {report['cumulative_configuration_count']:,} "
        f"(B11 1,944 + B12 576 + B13.1 240 + B14 {len(rows)}).",
        f"SPY SHA-256: {report['spy_sha256']}",
        f"VIX SHA-256: {report['vix_sha256']}", "",
        "Participants in the matched test are date-matched within period and prior-session VIX regime. "
        "The 1,000 assignments preserve exact time within the 30-minute bucket, direction, and horizon. "
        "Inference requires 30 trades and 25 median alternative slots with an alternative for every trade.",
        "The momentum benchmark selects entries at 09:35 and half-hour boundaries on eligible dates using the preceding "
        "five completed minutes. It operates independently of structural entry dates and timestamps.",
        "The gate requires positive 1.0 bps cost-adjusted expectancy, positive excess against both controls, and "
        "matched-random BH q < 0.10 in both periods. BH covers the 264 B14 configuration-window tests. "
        "The adjustment does not cover selection in earlier studies.",
        "The failed-breakout reversal is an OHLCV price-action proxy. The $1.50 and $4.30 hurdles are applied separately to "
        "underlying 100-share equivalents. The experiment uses no actual options fills or option marks.",
        "Drawdown is measured on the path of closed underlying exposures after the 1.0 bps equity charge.", "",
        "## Family representatives selected using Period A", "",
        "| Configuration | Trades A / B | Signed bps A / B | MFE/MAE A / B | Excess vs random A / B | Excess vs momentum A / B | FDR q A / B |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in representatives(rows):
        lines.append(
            f"| {_label(row['config'])} | {_pair(row, 'trades', 0)} | {_pair(row, 'mean_signed_return_bps')} | "
            f"{_pair(row, 'mfe_mae_ratio')} | {_pair(row, 'excess_vs_random_bps')} | "
            f"{_pair(row, 'excess_vs_momentum_bps')} | {_pair(row, 'fdr_adjusted_p', 3)} |"
        )
    lines.extend([
        "", "## All configurations and windows", "",
        "| Configuration | Period | Trades | Signed bps | MFE / MAE bps | Ratio | Equity net bps | $1.50 / $4.30 net $ "
        "| Equity DD bps / $ | Random bps / excess | 95% excess CI | Momentum trades / bps / excess "
        "| Empirical p / FDR q | Slots min / median | Status |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ])
    for row in rows:
        for period in PERIODS:
            item = row[period]
            def value(key, digits=2):
                return _display(item[key], digits)

            ci = item["random_excess_ci95_bps"]
            interval = "—" if ci is None else f"[{ci[0]:.2f}, {ci[1]:.2f}]"
            lines.append(
                f"| {_label(row['config'])} | {period} | {item['trades']} | {value('mean_signed_return_bps')} | "
                f"{value('mean_mfe_bps')} / {value('mean_mae_bps')} | {value('mfe_mae_ratio')} | "
                f"{value('equity_net_expectancy_bps')} | {value('after_1_50_reference_dollars')} / "
                f"{value('after_4_30_reference_dollars')} | {value('max_net_drawdown_bps')} / "
                f"{value('max_net_drawdown_dollars_per_100_shares')} | {value('matched_random_mean_bps')} / "
                f"{value('excess_vs_random_bps')} | {interval} | {item['momentum_trades']} / {value('momentum_mean_bps')} / "
                f"{value('excess_vs_momentum_bps')} | {value('empirical_one_sided_p', 3)} / {value('fdr_adjusted_p', 3)} | "
                f"{value('min_alternative_slots', 0)} / {value('median_alternative_slots', 1)} | "
                f"{item['sample_status']} / {item['matching_status']} |"
            )
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--vix", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("research/reports"))
    args = parser.parse_args(argv)
    paths = [args.output_dir / f"b14_structural_signal_summary.{ext}" for ext in ("md", "json")]
    if any(path.exists() for path in paths):
        parser.error("Use a fresh output directory to preserve existing evidence")
    all_sessions, sessions, prev_days, prior_vix, coverage = load_approved(args.manifest, args.vix)
    rows, periods = run_study(all_sessions, sessions, prev_days, prior_vix)
    counts = {**PRIOR_CONFIG_COUNTS, "B14": len(rows)}
    report = {
        "schema": "lockean.offline.b14-structural-signal.v1",
        "scope": "IN_SAMPLE_EXPLORATORY_REUSED_PERIODS",
        "protocol": "research/B14_PROTOCOL.md",
        "holdout_accessed": False,
        "spy_sha256": SPY_SHA256, "vix_sha256": VIX_SHA256,
        "coverage": coverage, "period_sessions": periods,
        "configuration_counts": counts, "cumulative_configuration_count": sum(counts.values()),
        "parameters": {
            "period_a": [str(FIRST), "2025-06-30"], "period_b": [str(SPLIT), "2026-10-19"],
            "horizons": list(HORIZONS), "eod_et": "15:45", "equity_cost_bps": EQUITY_COST_BPS,
            "single_leg_reference_dollars": SINGLE_LEG_REFERENCE, "spread_reference_dollars": SPREAD_REFERENCE,
            "match_seed": SEED, "random_trials": TRIALS, "fdr_test_count": len(rows) * len(PERIODS),
            "fdr_threshold": .10, "minimum_trades": MIN_TRADES, "minimum_median_alternatives": MIN_ALTERNATIVES,
            "numpy_version": np.__version__,
        },
        "decision_gate": QUALIFIED if any(row["gate"] == QUALIFIED for row in rows) else STOP,
        "configurations": rows,
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for path, content in zip(paths, (render_markdown(report), json.dumps(report, allow_nan=False) + "\n")):
        with path.open("x", encoding="utf-8", newline="\n") as output:
            output.write(content)


if __name__ == "__main__":
    main()
