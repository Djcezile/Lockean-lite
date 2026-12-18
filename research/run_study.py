"""Run the offline profitability audit and save reproducible reports."""

import argparse
from dataclasses import asdict
from decimal import Context, Decimal, localcontext
from hashlib import sha256
import json
from pathlib import Path

from . import audit_baseline, candidates, evaluator, inputs
from .audit_baseline import CUTOFF, Costs, summarize_journal
from .evaluator import Simulation, evaluate

D = Decimal
HERE = Path(__file__).resolve().parent
ALPACA = "https://docs.alpaca.markets/us/docs/paper-trading"

ROADMAP = (
    ("Week 1", "Inventory pre-cutoff data and rights", "Assign a reviewer to confirm intraday SPY and synchronized option quote coverage, exchange session dates, usage rights, retention, and a separate approved input manifest."),
    ("Week 2", "Audit fills and cost assumptions", "Reconcile approved journal slices, audit both sides of every spread, and stress fees, half- and full-width crossing, and quote gaps. Preserve timestamps and source digests."),
    ("Week 3", "Freeze and run the walk-forward design", "Freeze candidate grids, cutoffs, and the primary cost scenario before viewing a fresh approved test set. Compare directional accuracy, exit timing, market regimes, and passive-fill sensitivity."),
    ("Week 4", "Review the evidence and decide", "Have an independent reviewer reproduce the run, assess adverse selection and missed fills, and document each rejection. Any separate paper-only validation requires Founder approval and its own protocol."),
)


def _sources():
    inherited = HERE.parent / "src" / "lockean_lite"
    paths = [HERE / "__init__.py", HERE / "run_study.py",
             *(Path(module.__file__) for module in (audit_baseline, candidates, evaluator, inputs)),
             *(inherited / name for name in ("backtest_runner.py", "market_evidence.py", "trade_journal.py"))]
    return {path.relative_to(HERE.parent).as_posix(): sha256(path.read_text(encoding="utf-8").encode()).hexdigest() for path in paths}


def build_report(args):
    if args.manifest:
        sessions, journal, evidence, manifest_digest = inputs.load_approved_inputs(args.manifest, args.manifest_sha256)
    else:
        sessions, journal = inputs.synthetic_sessions(args.sessions), ()
        evidence, manifest_digest = "SYNTHETIC_ONLY", None
    costs = Costs(args.crossing, args.broker_fee, args.exchange_fee, args.regulatory_sell_fee)
    cfg = Simulation(capital=args.capital, max_debit=args.max_debit, hold_bars=args.hold_bars,
                     partial_probability=args.partial_probability,
                     miss_probability=args.miss_probability, adverse_multiplier=args.adverse_multiplier, seed=args.seed)
    rows, benchmark = evaluate(sessions, train_size=args.train_size, test_size=args.test_size, embargo=args.embargo,
                               anchored=not args.rolling, costs=costs, config=cfg)
    passive = next(row for row in rows if row["strategy"] == "Passive Single-Leg Spread Capture")
    trial = passive["costed"]["diagnostics"]
    return {
        "schema": "lockean.offline.profitability.v1",
        "evidence": {
            "type": evidence, "manifest_sha256": manifest_digest, "normalized_inputs_sha256": inputs.normalized_input_hash(sessions),
            "source_sha256": _sources(), "cutoff_exclusive": CUTOFF.isoformat(),
            "first_session": str(sessions[0].day), "last_session": str(sessions[-1].day), "sessions": len(sessions),
            "options_profitability": "UNKNOWN", "provider_fill_viability": "UNKNOWN",
        },
        "assumptions": {
            "execution": "Decisions use completed observations. Each leg must have a quote available strictly after the order decision.",
            "benchmark": "SPY buy-and-hold from the first OOS observation to the last OOS close, with no dividends or costs.",
            "midpoint": "No crossing, fees or adverse-selection charge. The passive order eligibility and lottery still apply.",
            "costed": "Cross the chosen fraction of the quoted width from the midpoint per leg. Fees are assumptions, not fee schedules.",
            "path": "Fixed position sizing, one position at a time. Drawdown includes observed open-position marks.",
            "ratios": "Annualized daily Sharpe and Sortino at 252 sessions, zero risk-free rate. Undefined ratios are blank.",
            "training": "Select variants on IS costed net profit only. Pooled IS metrics reuse overlapping training sessions.",
            "geometry": "Baseline spread exits use 25% stop, 30% target, 8% trailing activation and a 4-point pullback or a time limit. Diagnostic horizons do not affect selection within a day.",
            "observations": "Routing uses the existing deterministic intraday signal implementation. VWAP uses volume-weighted typical prices.",
            "passive": "Pending inside-quote orders can fill only after a qualifying later snapshot and a deterministic lottery. Exits cross any remaining size. The adverse-selection charge applies only to modeled passive fills, using opposite price-move signs for buys and sales.",
            "cost_model": {key: str(value) for key, value in asdict(costs).items()},
            "simulation": {key: str(value) if isinstance(value, Decimal) else value for key, value in asdict(cfg).items()},
            "split": {"anchored": not args.rolling, "train_size": args.train_size, "test_size": args.test_size,
                      "embargo_sessions": args.embargo},
        },
        "journal": summarize_journal(journal),
        "spy_buy_and_hold": benchmark,
        "strategies": rows,
        "colossian": {
            "status": "VIABILITY UNKNOWN", "modeled_orders": trial["order_simulation"],
            "modeled_adverse_selection_charge": trial["adverse_selection_charge"],
            "modeled_net_profit": passive["costed"]["out_of_sample"]["net_profit"],
            "limitation": "Alpaca Paper does not model queue position and its eligibility and partial-fill rules differ from this experiment. Top-of-book snapshots cannot establish a resting order's actual fill probability.",
            "source": ALPACA,
        },
        "roadmap": [{"week": week, "milestone": title, "assignment": assignment} for week, title, assignment in ROADMAP],
    }


def _format(value, places=2):
    if value is None:
        return "—"
    if isinstance(value, str):
        return value
    return f"{value:,.{places}f}"


def render_markdown(report):
    evidence, colossian = report["evidence"], report["colossian"]
    lines = [
        "# Offline profitability audit",
        "",
        f"Evidence scope **{evidence['type']}** · {evidence['first_session']} to {evidence['last_session']} · {evidence['sessions']} sessions",
        "",
        "The figures below measure an offline execution model. Executable option profitability and provider fill viability are unknown. Every strategy is rejected for live or paper promotion.",
        "",
        f"Normalized input SHA-256 {evidence['normalized_inputs_sha256']}",
        "",
        "## Walk-forward comparison",
        "",
        f"SPY buy-and-hold over the OOS period returned {_format(report['spy_buy_and_hold']['return_pct'])}% "
        f"({_format(report['spy_buy_and_hold']['net_profit'])} USD at the study capital).",
    ]
    for scenario, heading in (("costed", "Estimated crossing, fees and adverse selection"), ("midpoint", "Zero-friction midpoint")):
        lines.extend([
            "", f"### {heading}", "",
            "| Rank | Strategy | OOS net ($) | Profit factor | EV / trade ($) | Max drawdown ($ / %) | Sharpe | Sortino | Trades (per day) | OOS / IS EV (%) | vs. SPY ($) | vs. Auto-Regime ($) |",
            "| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ])
        ranked = sorted(report["strategies"], key=lambda row: row[scenario]["out_of_sample"]["net_profit"], reverse=True)
        for rank, row in enumerate(ranked, start=1):
            block = row[scenario]
            oos = block["out_of_sample"]
            retention = block["retention"]
            cells = [_format(oos[key]) for key in ("net_profit", "profit_factor", "expectancy")]
            cells.append(f"{_format(oos['max_drawdown_dollars'])} / {_format(oos['max_drawdown_pct'])}%")
            cells.extend(_format(oos[key]) for key in ("sharpe", "sortino"))
            cells.append(f"{oos['trades']} ({_format(oos['trades_per_day'])})")
            cells.extend((_format(100 * retention if retention is not None else None),
                          _format(oos["vs_spy_dollars"]), _format(oos["vs_auto_regime_dollars"])))
            lines.append(f"| {rank} | {row['strategy']} | " + " | ".join(cells) + " |")
    lines.extend([
        "", "## Root-cause diagnostics", "",
        "Direction is measured over a fixed horizon from the entry observation. Crossing and fees compare each costed trade with the midpoint on its own timestamps. Exit geometry compares that trade's midpoint exit with its fixed-horizon midpoint. These conditional comparisons overlap and should not be added as independent causes.",
        "",
        "| Strategy | Direction correct (%) | Crossing and fees ($) | Adverse selection ($) | Exit vs. time-only ($) | Peak gain / worst dip (%) | Chop / trend net ($) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for row in report["strategies"]:
        diag = row["costed"]["diagnostics"]
        p = diag["directional_accuracy"]
        chop, trend = (diag["by_regime"].get(key, {}).get("net") for key in ("chop", "trend"))
        values = (_format(p * 100 if p is not None else None), _format(diag["implementation_shortfall"]),
                  _format(diag["adverse_selection_charge"]), _format(diag["actual_exit_minus_fixed_horizon_midpoint"]),
                  f"{_format(diag['average_mfe_pct'])} / {_format(diag['average_mae_pct'])}",
                  f"{_format(chop)} / {_format(trend)}")
        lines.append(f"| {row['strategy']} | " + " | ".join(values) + " |")
    journal = report["journal"]
    lines.extend([
        "", "## Journal reconciliation", "",
        f"{journal['status']}. Priced closed trades in approved slices · {journal['confirmed_priced_trades']}. "
        f"Reported profit and loss before fees · {_format(journal['pnl_before_fees'])}. Journal fills alone do not establish the option bid-ask cost.",
        "", "## Promotion screen", "",
        "A numerical pass requires positive OOS profit, profit factor ≥ 1.30, drawdown ≤ 8%, at least 30 OOS trades, and at least 60% IS expectancy retention. Missing or nonpositive IS expectancy fails the retention check.",
        "",
    ])
    for row in report["strategies"]:
        gate = row["gate"]
        outcome = ". ".join(gate["failures"]) or "Numerical screen passed. Execution evidence remains unqualified"
        lines.append(f"- **{row['strategy']}** · {gate['status']} · {outcome}.")
    lines.extend([
        "", "## Colossian passive spread-capture experiment", "",
        f"**{colossian['status']}**. Modeled OOS net {_format(colossian['modeled_net_profit'])} USD. "
        f"Adverse-selection charge {_format(colossian['modeled_adverse_selection_charge'])} USD.",
        "",
        f"Of {colossian['modeled_orders'].get('passive_entry_posted', 0)} modeled entry orders, "
        f"{colossian['modeled_orders'].get('passive_entry_partial', 0)} filled partially and "
        f"{colossian['modeled_orders'].get('passive_entry_full', 0)} filled in full. "
        f"{colossian['modeled_orders'].get('passive_exit_crossed_remainder', 0)} exits crossed to clear remaining contracts.",
        "",
        colossian["limitation"] + f" [Alpaca Paper fill assumptions]({colossian['source']})",
        "",
        "## 30-Day Profitability Research Roadmap", "",
    ])
    lines.extend(f"- **{item['week']} · {item['milestone']}**. {item['assignment']}" for item in report["roadmap"])
    lines.extend(["", "The JSON report includes scenario assumptions, variant selections, split dates, diagnostics, and source hashes.", ""])
    return "\n".join(lines)


def _matches_published_audit(report, destination):
    """Verify the original release without rewriting its provenance after additive Stage 1 changes."""
    if destination.resolve() != (HERE / "reports").resolve():
        return False
    expected = {
        "profitability_audit_summary.json": "be1526ffd0538c1f643c81894d47335db6dd1d7bac8925604435b7caa87ae8fa",
        "profitability_audit_summary.md": "2dcc09aadfc362d863a004b233a41e735b6d9d7771bbb893f0f88013c514dcb7",
    }
    original = {}
    for name, digest in expected.items():
        path = destination / name
        if path.is_symlink() or not path.is_file():
            return False
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != digest:
            return False
        original[name] = raw
    published = json.loads(original["profitability_audit_summary.json"])
    comparison = {**report, "evidence": dict(report["evidence"])}
    source = dict(comparison["evidence"]["source_sha256"])
    old_sources = published["evidence"]["source_sha256"]
    for name in ("research/evaluator.py", "research/run_study.py"):
        source[name] = old_sources[name]
    comparison["evidence"]["source_sha256"] = source
    return comparison == published and render_markdown(report).encode() == original["profitability_audit_summary.md"]


def _write_reports(report, destination, *, stem="profitability_audit_summary", renderer=render_markdown):
    outputs = {
        destination / f"{stem}.json":
            (json.dumps(report, indent=2, sort_keys=True, allow_nan=False, default=str) + "\n").encode(),
        destination / f"{stem}.md": renderer(report).encode(),
    }
    for path, data in outputs.items():
        if path.is_symlink():
            raise ValueError("Output files may not be symbolic links")
        if path.exists() and path.read_bytes() != data:
            raise ValueError("Reports already exist with different contents. Choose a fresh output directory.")
    destination.mkdir(parents=True, exist_ok=True)
    for path, data in outputs.items():
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(data)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matched-exit-study", action="store_true", help="Run the synthetic-only Stage 1 exit study")
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--manifest-sha256")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--sessions", type=int, default=42, help="Number of generated sessions without a manifest")
    parser.add_argument("--train-size", type=int, default=12)
    parser.add_argument("--test-size", type=int, default=6)
    parser.add_argument("--embargo", type=int, default=1)
    parser.add_argument("--rolling", action="store_true")
    parser.add_argument("--crossing", type=D, default=D(".5"))
    parser.add_argument("--broker-fee", type=D, default=D(".05"))
    parser.add_argument("--exchange-fee", type=D, default=D(".02"))
    parser.add_argument("--regulatory-sell-fee", type=D, default=D(".03"))
    parser.add_argument("--capital", type=D, default=D("10000"))
    parser.add_argument("--max-debit", type=D, default=D("150"))
    parser.add_argument("--hold-bars", type=int, default=6)
    parser.add_argument("--partial-probability", type=D, default=D(".45"))
    parser.add_argument("--miss-probability", type=D, default=D(".25"))
    parser.add_argument("--adverse-multiplier", type=D, default=D(".35"))
    parser.add_argument("--seed", type=int, default=27)
    args = parser.parse_args(argv)
    if args.matched_exit_study and (args.manifest is not None or args.manifest_sha256 is not None):
        parser.error("Stage 1 accepts generated synthetic fixtures only.")
    if bool(args.manifest) != bool(args.manifest_sha256):
        parser.error("Provide the local manifest and its independently approved SHA-256 together.")
    if args.manifest and (args.output_dir is None or args.output_dir.resolve().is_relative_to(HERE.parent)):
        parser.error("Keep reports with approved local data in a private output directory outside this checkout.")
    with localcontext(Context(prec=28)):
        try:
            destination = args.output_dir or HERE / "reports"
            if args.matched_exit_study:
                from .matched_exit_study import build_study, render_markdown as render_matched

                costs = Costs(args.crossing, args.broker_fee, args.exchange_fee, args.regulatory_sell_fee)
                report = build_study(session_count=args.sessions, train_size=args.train_size, test_size=args.test_size,
                                     embargo=args.embargo, anchored=not args.rolling, costs=costs,
                                     capital=args.capital, max_debit=args.max_debit)
                _write_reports(report, destination, stem="matched_exit_study", renderer=render_matched)
            else:
                report = build_report(args)
                if not _matches_published_audit(report, destination):
                    _write_reports(report, destination)
        except (ValueError, ArithmeticError, KeyError, OSError, TypeError) as error:
            # Do not echo private input values or filenames.
            known_errors = {"Reports already exist with different contents. Choose a fresh output directory.",
                            "Too few sessions for a complete out-of-sample window"}
            parser.error(str(error) if str(error) in known_errors else "Study input, coverage, or output failed validation.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
