"""Stage 1 exit counterfactuals and a separate capital-constrained replay."""

from collections import Counter
from dataclasses import asdict, dataclass, replace
from datetime import datetime, time
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path

from .audit_baseline import CUTOFF, Costs, MIDPOINT, MULTIPLIER, NY, Quote, execution_cashflow
from .candidates import GRID
from .evaluator import FrozenEntry, Simulation, extract_frozen_entries, walk_forward
from .exit_policies import POLICIES
from .inputs import normalized_input_hash, synthetic_sessions

PROMOTION_REJECTED = "REJECTED — SYNTHETIC_ONLY"
RANDOM_SEED = 42
STAGE_ONE_CANDIDATES = tuple(
    next(candidate for candidate in GRID if candidate.name == name)
    for name in dict.fromkeys(candidate.name for candidate in GRID)
)


@dataclass(frozen=True, slots=True)
class ExitPath:
    times: tuple[datetime, ...]
    quotes: tuple[tuple[Quote, ...], ...]
    net: tuple[D, ...]
    later_best: tuple[D | None, ...]
    mfe: D
    mae: D


@dataclass(frozen=True, slots=True)
class ExitResult:
    entry: FrozenEntry
    path: ExitPath
    offset: int
    reason: str
    midpoint_net: D
    turnover: D

    @property
    def exit_at(self):
        return self.path.times[self.offset]

    @property
    def net(self):
        return self.path.net[self.offset]

    @property
    def premature(self):
        later = self.path.later_best[self.offset]
        return later is not None and later > self.net


@dataclass(frozen=True, slots=True)
class PortfolioResult:
    entry_ids: tuple[str, ...]
    taken: tuple[ExitResult, ...]
    skipped: tuple[tuple[str, str], ...]
    metrics: dict


@dataclass(frozen=True, slots=True)
class Comparison:
    matched: tuple[ExitResult, ...]
    matched_metrics: dict
    portfolio: PortfolioResult


def randomize_entries(entries):
    """Choose direction with an ID-keyed draw. Preserve times, quantity, and opportunity identity."""
    randomized = []
    for entry in entries:
        token = sha256(f"{RANDOM_SEED}:{entry.entry_id}".encode()).digest()
        direction = 1 if token[0] & 1 else -1
        if direction != entry.direction:
            entry = replace(entry, direction=direction, fill=entry.opposite_fill, opposite_fill=entry.fill)
        randomized.append(entry)
    return tuple(randomized)


def _sides(legs):
    return (1,) if len(legs) == 1 else (1, -1)


def _turnover(quotes, sides, qty, costs):
    return sum(max(D(0), quote.mid + side * costs.crossing * (quote.ask - quote.bid))
               for quote, side in zip(quotes, sides)) * MULTIPLIER * qty


def _exit_path(entry, frames, start, stop, costs):
    sides = tuple(-side for side in _sides(entry.fill.legs))
    contracts = tuple(q.contract for q in entry.fill.legs)
    times, snapshots, net = [], [], []
    for frame in frames[start:stop + 1]:
        quotes = frame.lookup(contracts)
        if any(q.available_at is None or not entry.signal_at < q.available_at <= frame.at for q in quotes):
            raise ValueError("An entry lacks verifiable bar-by-bar option coverage")
        times.append(frame.at)
        snapshots.append(quotes)
        net.append(execution_cashflow(quotes, sides, entry.qty, costs) - entry.fill.debit)
    if len(times) < 2 or snapshots[0] != entry.fill.legs:
        raise ValueError("Frozen entry fill or holding window does not match the session")
    best = None
    suffix = []
    for mark in reversed(net):
        suffix.append(best)
        best = mark if best is None else max(best, mark)
    return ExitPath(tuple(times), tuple(snapshots), tuple(net), tuple(reversed(suffix)),
                    max(D(0), *net), min(D(0), *net))


def _evaluate_exit(entry, path, policy, costs):
    rule = policy.for_regime(entry.regime)
    stop, target = rule.thresholds(entry.entry_atr, entry.fill.width)
    deadline = min(len(path.times) - 1, rule.hold_bars) if rule.hold_bars is not None else len(path.times) - 1
    decision = deadline - 1
    reason = "15:55 ET close" if deadline == len(path.times) - 1 else "Maximum hold"
    peak = D(0)
    for i in range(deadline):
        ret = path.net[i] * 100 / entry.fill.debit
        peak = max(peak, ret)
        if stop is not None and ret <= -stop:
            reason = "Stop loss"
        elif target is not None and ret >= target:
            reason = "Profit target"
        elif rule.trailing and peak >= rule.trailing[0] and peak - ret >= rule.trailing[1]:
            reason = "Trailing profit"
        else:
            continue
        decision = i
        break

    for offset in range(decision + 1, deadline + 1):
        quotes = path.quotes[offset]
        if all(q.available_at > path.times[decision] and q.size >= entry.qty for q in quotes):
            opens = _sides(entry.fill.legs)
            closes = tuple(-side for side in opens)
            midpoint_net = execution_cashflow(quotes, closes, entry.qty, MIDPOINT)
            midpoint_net -= entry.entry_midpoint * MULTIPLIER * entry.qty
            turnover = _turnover(entry.fill.legs, opens, entry.qty, costs)
            turnover += _turnover(quotes, closes, entry.qty, costs)
            return ExitResult(entry, path, offset, reason, midpoint_net, turnover)
    raise ValueError("An exit has no fresh, sufficiently sized quotes within the policy deadline")


def _pnl_metrics(results):
    profits = sum((row.net for row in results if row.net > 0), D(0))
    losses = -sum((row.net for row in results if row.net < 0), D(0))
    net = profits - losses
    return {
        "trades": len(results), "net_profit": float(net),
        "expectancy": float(net / len(results)) if results else None,
        "profit_factor": float(profits / losses) if losses else "Infinity" if profits else None,
    }


def _ratio(top, bottom):
    return float(top / bottom) if bottom else None


def _matched_metrics(results):
    peaks = tuple(row for row in results if row.path.mfe > 0)
    dips = tuple(row for row in results if row.path.mae < 0)
    return {
        **_pnl_metrics(results),
        "transaction_cost_drag": float(sum(row.midpoint_net - row.net for row in results)),
        "mfe_capture_ratio": _ratio(sum(row.net for row in peaks), sum(row.path.mfe for row in peaks)),
        "mae_realization_ratio": _ratio(sum(max(D(0), -row.net) for row in dips), -sum(row.path.mae for row in dips)),
        "premature_exit_rate": _ratio(sum(row.premature for row in results), len(results)),
        "by_regime": {regime: _pnl_metrics(tuple(row for row in results if row.entry.regime == regime))
                      for regime in ("chop", "trend")},
        "exit_reasons": dict(sorted(Counter(row.reason for row in results).items())),
    }


def _portfolio(results, capital):
    if not capital.is_finite() or capital <= 0:
        raise ValueError("Portfolio starting capital must be positive")
    cash, peak = capital, capital
    drawdown, dd_pct = D(0), D(0)
    last_exit = None
    taken, skipped = [], []
    for row in results:
        entry = row.entry
        if last_exit is not None and entry.timestamp <= last_exit:
            skipped.append((entry.entry_id, "concurrency"))
            continue
        if entry.fill.debit > cash:
            skipped.append((entry.entry_id, "capital"))
            continue
        for mark in row.path.net[:row.offset + 1]:
            equity = cash + mark
            peak = max(peak, equity)
            drawdown = max(drawdown, peak - equity)
            dd_pct = max(dd_pct, (peak - equity) * 100 / peak)
        cash += row.net
        last_exit = row.exit_at
        taken.append(row)
    counts = Counter(reason for _, reason in skipped)
    metrics = {
        **_pnl_metrics(taken), "turnover": float(sum(row.turnover for row in taken)),
        "skipped_entries": len(skipped), "skipped_concurrency": counts["concurrency"],
        "skipped_capital": counts["capital"],
        "max_drawdown_dollars": float(drawdown), "max_drawdown_pct": float(dd_pct),
    }
    return PortfolioResult(tuple(row.entry.entry_id for row in results), tuple(taken), tuple(skipped), metrics)


def compare_policies(entries, sessions, *, costs=Costs(), capital=D(10000)):
    """Score each immutable entry once per policy. Track 2 consumes those same outcomes."""
    by_day = {}
    for session in sessions:
        if session.day >= CUTOFF or session.day in by_day:
            raise ValueError("Stage 1 requires unique synthetic sessions before the protected period")
        frames = session.frames
        indices = {frame.at: i for i, frame in enumerate(frames)}
        if any(at.utcoffset() is None or at.astimezone(NY).date() != session.day for at in indices):
            raise ValueError("Stage 1 valuation observations must stay within their declared synthetic session")
        if tuple(indices) != tuple(sorted(set(frame.at for frame in frames))) or len(indices) != len(frames):
            raise ValueError("Stage 1 session observations must be strictly chronological")
        eod = datetime.combine(session.day, time(15, 55), NY)
        if eod not in indices:
            raise ValueError("Stage 1 sessions must include a 15:55 ET observation")
        by_day[session.day] = frames, indices, indices[eod]
    ordered = tuple(sorted(entries, key=lambda e: (e.timestamp, e.strategy, e.entry_id)))
    if len({entry.entry_id for entry in ordered}) != len(ordered):
        raise ValueError("Duplicate immutable entry ID")

    paths = {}
    setups = []
    for entry in ordered:
        frames, indices, deadline = by_day[entry.timestamp.astimezone(NY).date()]
        start = indices[entry.timestamp]
        key = entry.timestamp, entry.signal_at, entry.fill
        if key not in paths:
            paths[key] = _exit_path(entry, frames, start, deadline, costs)
        setups.append((entry, paths[key]))
    result = {}
    for policy in POLICIES:
        matched = tuple(_evaluate_exit(entry, path, policy, costs) for entry, path in setups)
        result[policy.name] = Comparison(matched, _matched_metrics(matched), _portfolio(matched, capital))
    return result


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def _skip_ranges(indexes):
    ranges = []
    for index in indexes:
        if ranges and index == ranges[-1][1]:
            ranges[-1][1] += 1
        else:
            ranges.append([index, index + 1])
    return ranges


def _period(rows, dates, capital, *, audit_skips=False):
    rows = tuple(row for row in rows if row.entry.timestamp.astimezone(NY).date() in dates)
    portfolio = _portfolio(rows, capital)
    metrics = portfolio.metrics
    if audit_skips:
        indexes = {key: index for index, key in enumerate(portfolio.entry_ids)}
        metrics = {**metrics, "skip_ranges": {
            reason: _skip_ranges(indexes[key] for key, category in portfolio.skipped if category == reason)
            for reason in ("concurrency", "capital")
        }}
    return {"matched": _matched_metrics(rows), "portfolio": metrics}


def _source_hashes():
    root = Path(__file__).resolve().parent
    names = ("matched_exit_study.py", "exit_policies.py", "evaluator.py", "audit_baseline.py",
             "candidates.py", "inputs.py", "run_study.py", "__init__.py")
    paths = [*(root / name for name in names), root.parent / "src/lockean_lite/backtest_runner.py",
             root.parent / "src/lockean_lite/market_evidence.py"]
    return {path.relative_to(root.parent).as_posix(): sha256(path.read_text(encoding="utf-8").encode()).hexdigest()
            for path in paths}


def build_study(*, session_count, train_size, test_size, embargo, anchored, costs, capital, max_debit):
    sessions = synthetic_sessions(session_count)
    folds = walk_forward([session.day for session in sessions], train_size=train_size, test_size=test_size,
                         embargo=embargo, anchored=anchored)
    cfg = Simulation(capital=capital, max_debit=max_debit)
    entries = tuple(entry for session in sessions for candidate in STAGE_ONE_CANDIDATES
                    for entry in extract_frozen_entries(candidate, session, costs, cfg))
    if not entries:
        raise ValueError("Stage 1 found no symmetrically eligible synthetic entries")
    baseline = compare_policies(entries, sessions, costs=costs, capital=capital)
    randomized = randomize_entries(entries)
    random_results = compare_policies(randomized, sessions, costs=costs, capital=capital)
    held = frozenset(day for _, test in folds for day in test)
    policies = []
    for policy in POLICIES:
        original = baseline[policy.name].matched
        random = random_results[policy.name].matched
        main_oos = _period(original, held, capital, audit_skips=True)
        random_oos = _period(random, held, capital, audit_skips=True)
        main_ev, random_ev = main_oos["matched"]["expectancy"], random_oos["matched"]["expectancy"]
        policies.append({
            "policy": asdict(policy), "promotion": PROMOTION_REJECTED,
            "out_of_sample": main_oos, "randomized_out_of_sample": random_oos,
            "matched_oos_expectancy_minus_random": main_ev - random_ev if main_ev is not None and random_ev is not None else None,
            "folds": [{
                "in_sample": _period(original, frozenset(train), capital),
                "out_of_sample": _period(original, frozenset(test), capital),
                "randomized_in_sample": _period(random, frozenset(train), capital),
                "randomized_out_of_sample": _period(random, frozenset(test), capital),
            } for train, test in folds],
        })
    held_entries = tuple(entry for entry in entries if entry.timestamp.astimezone(NY).date() in held)
    ordered_held = sorted(held_entries, key=lambda entry: (entry.timestamp, entry.strategy, entry.entry_id))
    return {
        "schema": "lockean.offline.matched_exit_stage1.v1",
        "evidence": {"type": "SYNTHETIC_ONLY", "cutoff_exclusive": CUTOFF.isoformat(),
                     "inputs_sha256": normalized_input_hash(sessions), "source_sha256": _source_hashes(),
                     "sessions": len(sessions)},
        "promotion": PROMOTION_REJECTED,
        "assumptions": {
            "entry_quantity": 1, "capital": capital, "max_opening_debit": max_debit, "costs": asdict(costs),
            "entry_strategies": [asdict(candidate) for candidate in STAGE_ONE_CANDIDATES],
            "atr": "True range mean through bar 14, then Wilder smoothing. Freeze at entry.",
            "atr_width": "Vertical strike width. Single legs use the quoted width with a one-cent floor.",
            "entry_support": "Both directions must qualify using the same later snapshot. Stage 1 crosses openings, including the single leg.",
            "close_time": "15:55 America/New_York",
            "portfolio_priority": "Entry time, strategy name, then entry ID. A same-snapshot exit cannot fund a re-entry.",
            "matched_excursions": "Common post-entry liquidation path through 15:55, including costs.",
            "premature_exit": "A strictly better modeled liquidation mark after the exit and by 15:55.",
        },
        "entry_universe": {"count": len(entries), "out_of_sample_count": len(held_entries),
                           "out_of_sample_ids": [entry.entry_id for entry in ordered_held],
                           "ids_sha256": _digest([entry.entry_id for entry in entries]),
                           "opening_records_sha256": _digest([asdict(entry) for entry in entries])},
        "randomized_direction": {
            "seed": RANDOM_SEED, "count": len(randomized),
            "ids_sha256": _digest([entry.entry_id for entry in randomized]),
            "opening_records_sha256": _digest([asdict(entry) for entry in randomized]),
            "flips": sum(a.direction != b.direction for a, b in zip(entries, randomized)),
        },
        "split": {"anchored": anchored, "embargo_sessions": embargo, "folds": [
            {"training": [str(day) for day in train], "testing": [str(day) for day in test]} for train, test in folds
        ]},
        "policies": policies,
    }


def render_markdown(report):
    def fmt(value):
        return "—" if value is None else value if isinstance(value, str) else f"{value:,.2f}"

    lines = [
        "# Stage 1 matched-entry exit study", "",
        f"**{report['promotion']}** · {report['evidence']['sessions']} generated sessions.",
        f"Frozen opportunities in the OOS sample · {report['entry_universe']['out_of_sample_count']}.", "",
        "All policies see the same opening fills and option legs in Track 1. Track 2 applies a single-open-position limit "
        "and checks cash at each opening. The direction control uses seed 42 and the same opportunities with paired "
        "synthetic contracts. These results carry no evidence of real option profitability.", "",
        "## Out-of-sample comparison", "",
        "| Policy | Matched EV ($) | Matched PF | Friction ($) | MFE capture | MAE realization | Premature exit | Random matched EV ($) | Portfolio EV ($) | Portfolio PF | Turnover ($) | Concurrency / cash skips | Portfolio drawdown ($ / %) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in report["policies"]:
        matched, sequential = (row["out_of_sample"][name] for name in ("matched", "portfolio"))
        rate = matched["premature_exit_rate"]
        cells = (
            fmt(matched["expectancy"]), fmt(matched["profit_factor"]), fmt(matched["transaction_cost_drag"]),
            fmt(matched["mfe_capture_ratio"]), fmt(matched["mae_realization_ratio"]),
            f"{fmt(100 * rate)}%" if rate is not None else "—",
            fmt(row["randomized_out_of_sample"]["matched"]["expectancy"]), fmt(sequential["expectancy"]),
            fmt(sequential["profit_factor"]), fmt(sequential["turnover"]),
            f"{sequential['skipped_concurrency']} / {sequential['skipped_capital']}",
            f"{fmt(sequential['max_drawdown_dollars'])} / {fmt(sequential['max_drawdown_pct'])}%",
        )
        lines.append(f"| {row['policy']['name']} | " + " | ".join(cells) + " |")
    lines.extend([
        "", "## Reading the results", "",
        "- Matched expectancy uses every frozen entry. Transaction cost drag compares its opening and closing fills with the same quotes at midpoint.",
        "- Maximum favorable and adverse excursion use the common liquidation path to 15:55 ET. MFE capture is signed realized P&L over available upside on entries that had upside. MAE realization is realized loss over observed downside on entries that had downside.",
        "- A premature exit means a later modeled liquidation mark was strictly higher. The classification uses hindsight and does not affect entry extraction or execution.",
        "- Portfolio drawdown appears only in Track 2 and includes open-position liquidation marks. Turnover sums executed premium across all legs before fees.",
        "- The JSON lists each chronological fold, chop and trend results, policy parameters, and input and entry hashes. The zero-based skip ranges include the start and exclude the end in the common OOS entry list.",
        "- Policies are preregistered and are never fit to OOS outcomes.", "",
    ])
    return "\n".join(lines)
