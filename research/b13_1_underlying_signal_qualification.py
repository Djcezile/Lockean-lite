"""B13.1 exploratory qualification of underlying SPY signals on fixed horizons."""

import argparse
from collections import defaultdict, deque
from dataclasses import asdict, dataclass
from itertools import product
import json
from pathlib import Path

import numpy as np

from .b12_structural_edge_sweep import (
    SPY_SHA256, VIX_SHA256, SPLIT, _resample, _signal_rows, load_inputs, partition_sessions, verify_digest,
)
from .edge_discovery_sweep import _indicator_rows

FAMILIES = ("breakout", "pullback", "sma_crossover", "rsi_reversion")
ADX_LIMITS = (20, 25, 30)
VIX_LIMITS = (18, 22, 26, None)
HORIZONS = (30, 60, 120, 240, "EOD")
PERIODS = ("period_a", "period_b", "full")
MIN_TRADES = 30
MIN_ALTERNATIVES = 25
TRIALS = 1000
BLOCK_SESSIONS = 5
SEED = 13012026
EOD_END_MINUTE = 374  # Zero-based bar index whose close is 15:45 ET.


@dataclass(frozen=True)
class Config:
    family: str
    adx_min: int
    vix_max: int | None
    horizon: int | str


@dataclass(frozen=True)
class DayMatching:
    targets: np.ndarray
    alternatives: np.ndarray
    pools: dict


@dataclass(frozen=True)
class HorizonData:
    entry: tuple
    exit: tuple
    observations: np.ndarray


def verify_inputs(manifest, vix, manifest_sha=SPY_SHA256, vix_sha=VIX_SHA256):
    verify_digest(manifest, manifest_sha)
    verify_digest(vix, vix_sha)


def window_days(days):
    days = tuple(days)
    partition_sessions(days)
    return days


def forward_measure(reference, terminal, highs, lows, direction):
    """Signed bps, dollars per 100 shares, and favorable/adverse excursion bps."""
    if direction not in (-1, 1):
        raise ValueError("Direction must be +1 or -1")
    start = float(reference)
    high = max(0, float(max(highs)) - start)
    low = max(0, start - float(min(lows)))
    movement = direction * (float(terminal) - start)
    favorable, adverse = (high, low) if direction > 0 else (low, high)
    factor = 10000 / start
    return movement * factor, movement * 100, favorable * factor, adverse * factor


def volatility_bucket(vix):
    return sum(vix >= threshold for threshold in (18, 22, 26))


def build_matching(strata, *, trials=TRIALS, seed=SEED):
    """Permute entire days without replacement and exclude self-matches."""
    by_stratum = defaultdict(list)
    for day, key in enumerate(strata):
        by_stratum[key].append(day)
    count = len(strata)
    targets = np.full((trials, count), -1, dtype=np.int32)
    alternatives = np.zeros(count, dtype=np.int32)
    pools = {}
    rng = np.random.default_rng(seed)
    for members in by_stratum.values():
        members = np.array(members, dtype=np.int32)
        alternatives[members] = len(members) - 1
        for member in members:
            pools[int(member)] = members
        if len(members) <= MIN_ALTERNATIVES:
            continue
        for i in range(trials):
            draw = rng.permutation(members)
            while np.any(draw == members):
                draw = rng.permutation(members)
            targets[i, members] = draw
    return DayMatching(targets, alternatives, pools)


def bh_adjust(pvalues):
    """Benjamini-Hochberg, preserving the order of the submitted family."""
    order = sorted(range(len(pvalues)), key=pvalues.__getitem__)
    output = [1.0] * len(pvalues)
    running = 1.0
    for rank, index in reversed(tuple(enumerate(order, 1))):
        running = min(running, pvalues[index] * len(order) / rank)
        output[index] = running
    return output


def _other_families(resampled):
    closes = deque(maxlen=20)
    previous_close = previous_spread = previous_rsi = None
    up = down = 0.0
    deltas = 0
    for session in resampled:
        rows = []
        for frame in session.frames:
            close = float(frame.bar.close)
            closes.append(close)
            crossover = reversal = 0
            if len(closes) == 20:
                spread = sum(tuple(closes)[-5:]) / 5 - sum(closes) / 20
                if previous_spread is not None:
                    crossover = (1 if previous_spread <= 0 < spread else
                                 -1 if previous_spread >= 0 > spread else 0)
                previous_spread = spread
            if previous_close is not None:
                delta = close - previous_close
                deltas += 1
                # Standard first 14-observation seed followed by Wilder smoothing.
                if deltas <= 14:
                    up += max(delta, 0) / 14
                    down += max(-delta, 0) / 14
                else:
                    up += (max(delta, 0) - up) / 14
                    down += (max(-delta, 0) - down) / 14
                if deltas >= 14:
                    rsi = 100 * up / (up + down) if up + down else 50
                    if previous_rsi is not None:
                        reversal = (1 if previous_rsi >= 30 > rsi else
                                    -1 if previous_rsi <= 70 < rsi else 0)
                    previous_rsi = rsi
            previous_close = close
            rows.append((crossover, reversal))
        yield tuple(rows)


def signal_tape(sessions):
    """A minute is available at its end; entry filters run on completed 15m bars."""
    bars = tuple(_resample(sessions))
    signs = np.zeros((len(bars), 26, len(FAMILIES)), dtype=np.int8)
    adx = np.empty((len(bars), 26))
    for k, (base, other, indicators) in enumerate(zip(
        _signal_rows(bars), _other_families(bars), _indicator_rows(bars)
    )):
        for j, (signal, (cross, rsi), (_, _, strength)) in enumerate(zip(base, other, indicators)):
            signs[k, j] = signal.breakout, signal.pullback, cross, rsi
            adx[k, j] = strength
    return signs, adx


def horizon_tape(sessions, horizon):
    entry = tuple(range(14, 390, 15))
    ends = tuple(EOD_END_MINUTE if horizon == "EOD" else minute + horizon for minute in entry)
    valid = tuple(minute for minute, end in zip(entry, ends) if minute + 30 <= end < 390)
    exits = ends[:len(valid)]
    data = np.empty((len(sessions), len(valid), 4))
    momentum = np.empty((len(sessions), len(valid)), dtype=np.int8)
    for day, session in enumerate(sessions):
        series = tuple(frame.bar for frame in session.frames)
        close = tuple(bar.close for bar in series)
        high = tuple(bar.high for bar in series)
        low = tuple(bar.low for bar in series)
        for slot, (start, end) in enumerate(zip(valid, exits)):
            data[day, slot] = forward_measure(close[start], close[end], high[start + 1:end + 1], low[start + 1:end + 1], 1)
            previous = close[start - 15] if start >= 15 else series[0].open
            momentum[day, slot] = 1 if close[start] >= previous else -1
    return HorizonData(valid, exits, data), momentum


def select_trades(cfg, horizon, signs, strength, vix):
    field = FAMILIES.index(cfg.family)
    trades = []
    for day, volatility in enumerate(vix):
        if cfg.vix_max is not None and volatility >= cfg.vix_max:
            continue
        previous_end = -1
        for slot, start in enumerate(horizon.entry):
            side = signs[day, slot, field]
            if side and start >= previous_end and strength[day, slot] >= cfg.adx_min:
                trades.append((day, slot, int(side)))
                previous_end = horizon.exit[slot]
    return trades


def build_bootstrap(period_indices, *, trials=TRIALS, seed=SEED):
    rng = np.random.default_rng(seed)
    draws = {}
    for period, members in period_indices.items():
        if period == "full":
            continue
        count = len(members)
        if not count:
            raise ValueError("Both chronological periods require admitted sessions")
        starts = rng.integers(count, size=(trials, (count + BLOCK_SESSIONS - 1) // BLOCK_SESSIONS))
        offsets = (starts[:, :, None] + np.arange(BLOCK_SESSIONS)) % count
        draws[period] = members[offsets.reshape(trials, -1)[:, :count]]
    draws["full"] = np.concatenate([draws[name] for name in ("period_a", "period_b")], axis=1)
    return draws


def _cluster_interval(day, differences, draws, n_days):
    counts = np.bincount(day, minlength=n_days)[draws].sum(axis=1)
    totals = np.bincount(day, weights=differences, minlength=n_days)[draws].sum(axis=1)
    valid = counts > 0
    estimates = totals[valid] / counts[valid]
    return np.quantile(estimates, [.025, .975]).tolist() if len(estimates) >= 100 else None


def summarize(trades, horizon, momentum, matching, draws):
    n = len(trades)
    result = {
        "trades": n, "sample_status": "EXPLORATORY" if n >= MIN_TRADES else "INSUFFICIENT_SAMPLE",
        "mean_signed_return_bps": None, "mean_signed_dollars_per_100_shares": None, "win_rate": None,
        "mean_mfe_bps": None, "mean_mae_bps": None, "mfe_mae_ratio": None,
        "momentum_mean_bps": None, "excess_vs_momentum_bps": None, "momentum_excess_ci95_bps": None,
        "matching_status": "NO_TRADES", "min_alternative_slots": None, "median_alternative_slots": None,
        "matched_random_mean_bps": None, "excess_vs_random_bps": None, "random_excess_ci95_bps": None,
        "random_trial_mean_bps": None, "empirical_one_sided_p": None, "fdr_adjusted_p": None,
    }
    if not trades:
        return result
    day, slot, side = np.asarray(trades, dtype=np.int32).T
    data = horizon.observations
    long_bps, dollars, high, low = data[day, slot].T
    signed_bps = long_bps * side
    mfe = float(np.where(side > 0, high, low).mean())
    mae = float(np.where(side > 0, low, high).mean())
    momentum_bps = momentum[day, slot] * long_bps
    momentum_diff = signed_bps - momentum_bps
    counts = matching.alternatives[day]
    minimum = int(counts.min())
    result.update(
        mean_signed_return_bps=float(signed_bps.mean()),
        mean_signed_dollars_per_100_shares=float((dollars * side).mean()),
        win_rate=float((signed_bps > 0).mean()),
        mean_mfe_bps=mfe, mean_mae_bps=mae, mfe_mae_ratio=mfe / mae if mae else None,
        momentum_mean_bps=float(momentum_bps.mean()), excess_vs_momentum_bps=float(momentum_diff.mean()),
        min_alternative_slots=minimum, median_alternative_slots=float(np.median(counts)),
        matching_status="INSUFFICIENT_ALTERNATIVES" if minimum < MIN_ALTERNATIVES else "MATCHED",
    )
    if n < MIN_TRADES:
        return result
    result["momentum_excess_ci95_bps"] = _cluster_interval(day, momentum_diff, draws, len(data))
    if minimum < MIN_ALTERNATIVES:
        return result
    # Marginal conditional mean over every eligible replacement, excluding the source day.
    expected = np.array([
        direction * data[pool[pool != d], k, 0].mean()
        for d, k, direction in trades for pool in (matching.pools[d],)
    ])
    null = (data[matching.targets[:, day], slot, 0] * side).mean(axis=1)
    observed = float(signed_bps.mean())
    result.update(
        matched_random_mean_bps=float(expected.mean()),
        excess_vs_random_bps=float((signed_bps - expected).mean()),
        random_excess_ci95_bps=_cluster_interval(day, signed_bps - expected, draws, len(data)),
        random_trial_mean_bps=float(null.mean()),
        empirical_one_sided_p=(1 + int((null >= observed - 1e-12).sum())) / (len(null) + 1),
    )
    return result


def apply_decision_gate(rows):
    periods = [row[name] for row in rows for name in PERIODS]
    # Missing tests occupy their pre-registered slots at p=1. They are still
    # marked unavailable in the output and cannot qualify.
    pvalues = [item["empirical_one_sided_p"] if item["empirical_one_sided_p"] is not None else 1
               for item in periods]
    for item, q in zip(periods, bh_adjust(pvalues)):
        if item["empirical_one_sided_p"] is not None:
            item["fdr_adjusted_p"] = q
    for row in rows:
        row["gate"] = "PASS_TO_B13_2" if all(
            item["trades"] >= MIN_TRADES and item["min_alternative_slots"] >= MIN_ALTERNATIVES
            and item["excess_vs_random_bps"] is not None and item["excess_vs_random_bps"] > 0
            and item["fdr_adjusted_p"] is not None and item["fdr_adjusted_p"] < .10
            for item in (row["period_a"], row["period_b"])
        ) else "REASSESS_SIGNAL_FAMILY"


def run_study(sessions, prior_vix):
    days = window_days(session.day for session in sessions)
    vix = [prior_vix[day] for day in days]
    period_ids = [0 if day < SPLIT else 1 for day in days]
    strata = [(period, volatility_bucket(vol)) for period, vol in zip(period_ids, vix)]
    indices = {name: np.array([i for i, value in enumerate(period_ids) if value == p], dtype=np.int32)
               for name, p in (("period_a", 0), ("period_b", 1))}
    matching = build_matching(strata)
    draws = build_bootstrap(indices, seed=SEED + 1)
    signs, strength = signal_tape(sessions)
    rows = []
    for horizon in HORIZONS:
        data, momentum = horizon_tape(sessions, horizon)
        for family, adx, vix_limit in product(FAMILIES, ADX_LIMITS, VIX_LIMITS):
            cfg = Config(family, adx, vix_limit, horizon)
            trades = select_trades(cfg, data, signs, strength, vix)
            row = {"config": asdict(cfg)}
            for period in PERIODS:
                selected = trades if period == "full" else [
                    trade for trade in trades if period_ids[trade[0]] == (0 if period == "period_a" else 1)
                ]
                row[period] = summarize(selected, data, momentum, matching, draws[period])
            rows.append(row)
    apply_decision_gate(rows)
    counts = {name: len(members) for name, members in indices.items()}
    return rows, counts



def representatives(rows):
    """Display one configuration per family, ordered by Period A evidence only."""
    selected = []
    for family in FAMILIES:
        candidates = [row for row in rows if row["config"]["family"] == family]
        selected.append(min(candidates, key=_representative_key))
    return sorted(selected, key=_representative_key)


def _representative_key(row):
    a = row["period_a"]
    excess = a["excess_vs_random_bps"]
    return (excess is None, -(excess or 0), a["trades"] < MIN_TRADES,
            -(a["mean_signed_return_bps"] or 0), -a["trades"])


def _configuration_label(cfg):
    limit = "all" if cfg["vix_max"] is None else f"< {cfg['vix_max']}"
    horizon = "EOD" if cfg["horizon"] == "EOD" else f"{cfg['horizon']}m"
    return f"{cfg['family']} / ADX ≥ {cfg['adx_min']} / VIX {limit} / {horizon}"


def _metric(value, digits=2):
    return "—" if value is None else f"{value:.{digits}f}"


def _pair(row, name, digits=2):
    return " / ".join(_metric(row[p][name], digits) for p in ("period_a", "period_b"))


def render_markdown(report):
    rows = report["configurations"]
    cover = report["coverage"]
    lines = [
        "# B13.1 underlying SPY signal qualification", "",
        "**In-sample / exploratory design. Both periods informed earlier research and the study design.**", "",
        f"**Decision gate: {report['decision_gate']}**", "",
        f"Evaluated {cover['evaluated_minute_bars']:,} bars across {cover['evaluated_sessions']} complete sessions "
        f"from {cover['first_session']} through {cover['last_session']}.",
        f"Period A contains {report['period_sessions']['period_a']} sessions through June 30, 2025. "
        f"Period B contains {report['period_sessions']['period_b']} sessions beginning July 1, 2025.", "",
        f"SPY SHA-256: {report['spy_sha256']}",
        f"VIX SHA-256: {report['vix_sha256']}", "",
        "Signed underlying returns use the completed signal close as the reference. Subsequent one-minute highs and lows "
        "determine excursions. There is no option pricing, execution-cost deduction, or modeled order fill.",
        "Matched controls preserve exact time within the 30-minute bucket, direction, duration, VIX bucket and non-overlap by "
        "moving whole-day exposure schedules within each period. Every trade needs at least 25 alternative dates for its "
        "period's inference. Momentum uses the sign of the prior 15-minute return at the same entry time.",
        "Confidence intervals use paired five-session block bootstrap. Benjamini–Hochberg covers all 720 registered "
        "configuration-period tests, with unavailable tests counted at p=1. The gate requires positive excess, "
        "sufficient trade counts and match coverage, and q < 0.10 in A and B.", "",
        "## Family representatives selected using Period A", "",
        "| Signal / filters / horizon | Trades A / B | Signed bps A / B | MFE/MAE A / B | Excess vs random A / B | FDR q A / B |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for row in representatives(rows):
        lines.append(
            f"| {_configuration_label(row['config'])} | {_pair(row, 'trades', 0)} | {_pair(row, 'mean_signed_return_bps')} | "
            f"{_pair(row, 'mfe_mae_ratio')} | {_pair(row, 'excess_vs_random_bps')} | {_pair(row, 'fdr_adjusted_p', 3)} |"
        )
    lines += [
        "", "## All registered configurations and periods", "",
        "| Signal / filters / horizon | Period | Trades | Signed bps | $ / 100 shares | MFE / MAE bps | Ratio | "
        "Momentum bps | Random bps | Excess bps | 95% excess CI | p | FDR q | Alternatives min / median | Sample / match |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for row in rows:
        for name in PERIODS:
            item = row[name]
            ci = item["random_excess_ci95_bps"]
            interval = "—" if ci is None else f"[{ci[0]:.2f}, {ci[1]:.2f}]"
            lines.append(
                f"| {_configuration_label(row['config'])} | {name} | {item['trades']} | "
                f"{_metric(item['mean_signed_return_bps'])} | {_metric(item['mean_signed_dollars_per_100_shares'])} | "
                f"{_metric(item['mean_mfe_bps'])} / {_metric(item['mean_mae_bps'])} | {_metric(item['mfe_mae_ratio'])} | "
                f"{_metric(item['momentum_mean_bps'])} | {_metric(item['matched_random_mean_bps'])} | "
                f"{_metric(item['excess_vs_random_bps'])} | {interval} | {_metric(item['empirical_one_sided_p'], 3)} | "
                f"{_metric(item['fdr_adjusted_p'], 3)} | {_metric(item['min_alternative_slots'], 0)} / "
                f"{_metric(item['median_alternative_slots'], 1)} | {item['sample_status']} / {item['matching_status']} |"
            )
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--vix", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("research/reports"))
    args = parser.parse_args(argv)
    paths = [args.output_dir / f"b13_1_underlying_signal_summary.{ext}" for ext in ("md", "json")]
    if any(path.exists() for path in paths):
        parser.error("Use a fresh output directory to preserve existing evidence")
    # Verify both approvals before opening either evidence wrapper for parsing;
    # the reused loader also checks its own digest before parsing bytes.
    verify_inputs(args.manifest, args.vix)
    sessions, vix, coverage = load_inputs(args.manifest, args.vix)
    rows, counts = run_study(sessions, vix)
    report = {
        "schema": "lockean.offline.b13-1-underlying-signal.v1",
        "scope": "IN_SAMPLE_EXPLORATORY_REUSED_PERIODS", "holdout_accessed": False,
        "spy_sha256": SPY_SHA256, "vix_sha256": VIX_SHA256, "coverage": coverage, "period_sessions": counts,
        "settings": {
            "decision_interval_minutes": 15, "regular_session_close_et": "16:00", "eod_et": "15:45",
            "fixed_horizons_minutes": [30, 60, 120, 240], "minimum_holding_minutes": 30,
            "period_a": ["2024-01-03", "2025-06-30"], "period_b": ["2025-07-01", "2026-10-19"],
            "momentum": "Sign of preceding 15 minutes at the same entry time; ties long",
            "sma_crossover": "SMA5/20 of completed 15-minute bars",
            "rsi_reversion": "Wilder RSI14 crossing below 30 (long) or above 70 (short)",
            "breakout_pullback": "Reuse B12 directional higher-timeframe and intraday alignment and confirmation",
            "excursion_ratio": "Mean favorable / mean adverse excursion, nonnegative bps",
            "vix_bucket_upper_bounds": [18, 22, 26], "matching_time": "Exact minute within 30-minute bucket",
            "random_trials": TRIALS, "random_seed": SEED, "target_days": "Whole-day derangements within period and VIX bucket",
            "matched_alternatives_per_trade_minimum": MIN_ALTERNATIVES,
            "minimum_trades": MIN_TRADES, "block_bootstrap_sessions": BLOCK_SESSIONS,
            "bootstrap_trials": TRIALS, "fdr_method": "BH across all 240 configurations and 3 periods",
            "fdr_alpha": .10, "numpy_version": np.__version__,
        },
        "configurations": rows,
        "decision_gate": "PASS_TO_B13_2" if any(row["gate"] == "PASS_TO_B13_2" for row in rows) else "REASSESS_SIGNAL_FAMILY",
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for path, body in zip(paths, (render_markdown(report), json.dumps(report, allow_nan=False) + "\n")):
        with path.open("x", encoding="utf-8", newline="\n") as output:
            output.write(body)


if __name__ == "__main__":
    main()
