"""Offline, exploratory SPY vertical sweep using theoretical option marks."""

import argparse
from bisect import bisect_left
from collections import deque
from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
from itertools import groupby, product
import json
from math import erf, log, sqrt
from pathlib import Path
import re

from lockean_lite.risk_policy import compute_dynamic_contract_quantity

from .audit_baseline import CUTOFF, NY
from .evaluator import _risk_metrics
from .inputs import SCHEMA, _session, load_approved_inputs, normalized_input_hash, synthetic_sessions

D = Decimal
SLIPPAGE = D(".04") * 100
FEE = D(".30")
CENT = D(".01")
CAPITAL = D(10000)
MODEL = "ATM $2 vertical, European lognormal model, zero rates/dividends, latest supplied prior VIX close as flat volatility"


@dataclass(frozen=True, order=True)
class Config:
    adx_min: int
    vix_max: int
    rsi_low: int
    rsi_high: int
    dte: int
    target: int
    stop: int
    cutoff: str
    sizing: str


@dataclass(frozen=True)
class Trade:
    debit: Decimal
    credit: Decimal
    qty: int
    marks: tuple = ()

    @property
    def gross(self):
        return (self.credit - self.debit) * 100 * self.qty

    @property
    def net(self):
        return self.gross - (SLIPPAGE + FEE) * self.qty


def parameter_grid():
    return tuple(Config(adx, vix, *band, dte, tp, sl, cutoff, sizing)
                 for adx, vix, band, dte, tp, sl, cutoff, sizing in product(
                     (20, 25, 30), (18, 22, 28), ((45, 70), (55, 80)), (1, 3, 7),
                     (25, 35, 50), (15, 20, 25), ("15:30", "15:55"), ("b11", "static"),
                 ))


def _indicator_rows(sessions):
    previous = None
    closes = deque(maxlen=200)
    plus = minus = tr = gain = loss = adx = 0.0
    samples = 0
    for session in sessions:
        weighted = volume = 0.0
        rows = []
        for frame in session.frames:
            bar = frame.bar
            close, high, low = map(float, (bar.close, bar.high, bar.low))
            weighted += (high + low + close) / 3 * bar.volume
            volume += bar.volume
            closes.append(close)
            if previous:
                pclose, phigh, plow = previous
                up, down, delta = high - phigh, plow - low, close - pclose
                tr += (max(high - low, abs(high - pclose), abs(low - pclose)) - tr) / 14
                plus += ((up if up > max(0, down) else 0) - plus) / 14
                minus += ((down if down > max(0, up) else 0) - minus) / 14
                gain += (max(0, delta) - gain) / 14
                loss += (max(0, -delta) - loss) / 14
                strength = 100 * abs(plus / tr - minus / tr) / ((plus + minus) / tr) if tr and plus + minus else 0
                samples += 1
                if samples >= 14:
                    adx += (strength - adx) / 14
            previous = close, high, low
            direction = 0
            if len(closes) == 200 and samples >= 28:
                average = sum(closes) / 200
                fast = sum(list(closes)[-50:]) / 50
                if fast > average and close > weighted / volume:
                    direction = 1
                elif fast < average and close < weighted / volume:
                    direction = -1
            momentum = 100 * gain / (gain + loss) if gain + loss else 50
            rows.append((direction, momentum if direction > 0 else 100 - momentum, adx))
        yield tuple(rows)


def _mark(spot, strike, years, vol, direction):
    def premium(k):
        spread = vol * sqrt(years)
        d1 = log(spot / k) / spread + spread / 2
        d2 = d1 - spread
        n1 = (1 + erf(direction * d1 / sqrt(2))) / 2
        n2 = (1 + erf(direction * d2 / sqrt(2))) / 2
        return direction * (spot * n1 - k * n2)

    price = premium(strike) - premium(strike + 2 * direction)
    return D(str(min(2, max(0, price)))).quantize(CENT)


def _signal_strike(spots, entry):
    # Fix moneyness at the signal close. The next bar can reprice this spread.
    return round(spots[entry - 1])


def _vertical_marks(frames, spots, strike, direction, dte, volatility):
    expiration = frames[0].at.astimezone(NY).replace(hour=16, minute=0, second=0) + timedelta(days=dte)
    return tuple(_mark(spot, strike, (expiration - frame.at).total_seconds() / (365 * 86400),
                       float(volatility) / 100, direction) for spot, frame in zip(spots, frames))


def _simulate(session, rows, volatility, configs, equities):
    frames = session.frames
    times = [f.at.astimezone(NY).time() for f in frames]
    final = {c: max((i for i, at in enumerate(times) if at <= time.fromisoformat(c)), default=0)
             for c in {cfg.cutoff for cfg in configs}}
    spots = [float(f.bar.close) for f in frames]

    @lru_cache(maxsize=None)
    def marks_for(strike, direction, dte):
        return _vertical_marks(frames, spots, strike, direction, dte, volatility)

    def path(entry, direction, dte):
        return marks_for(_signal_strike(spots, entry), direction, dte)

    @lru_cache(maxsize=None)
    def signals(adx_min, low, high):
        return tuple(i for i, (direction, rsi, adx) in enumerate(rows)
                     if direction and adx >= adx_min and low <= rsi <= high)

    @lru_cache(maxsize=None)
    def exit_trade(entry, direction, dte, target, stop, last):
        marks = path(entry, direction, dte)
        debit = marks[entry]
        upper, lower = debit * (100 + target) / 100, debit * (100 - stop) / 100
        for observed in range(entry + 1, last):
            value = marks[observed]
            if value >= upper or value <= lower:
                return observed + 1, debit, marks[entry:observed + 2], value <= lower
        return last, debit, marks[entry:last + 1], False

    for cfg, equity in zip(configs, equities):
        trades = []
        last = final[cfg.cutoff]
        if volatility >= cfg.vix_max:
            yield trades
            continue
        resume, stops, pnl = 0, 0, D(0)
        for decision in signals(cfg.adx_min, cfg.rsi_low, cfg.rsi_high):
            if decision + 1 >= last or stops >= 2 or pnl <= -750:
                break
            if decision < resume:
                continue
            direction = rows[decision][0]
            entry = decision + 1
            debit = path(entry, direction, cfg.dte)[entry]
            trusted = debit + SLIPPAGE / 200
            if not D(".65") <= trusted <= D("1.50"):
                continue
            available = equity + pnl
            quantity = compute_dynamic_contract_quantity(
                trusted_net_debit=trusted, stop_loss_pct=D(cfg.stop) / 100,
                daily_loss_limit_usd=750, daily_realized_pnl_usd=pnl,
                confirmed_session_stops=stops, elevated_volatility=volatility >= 22,
            ) if cfg.sizing == "b11" else 1
            quantity = min(quantity, int(max(0, available) // (debit * 100 + SLIPPAGE + FEE)))
            if not quantity:
                continue
            resume, debit, marks, stopped = exit_trade(entry, direction, cfg.dte, cfg.target, cfg.stop, last)
            trade = Trade(debit, marks[-1], quantity, marks)
            trades.append(trade)
            pnl += trade.net
            stops += stopped
        yield trades


def score(days, capital=CAPITAL):
    trades = [trade for day in days for trade in day]
    gross = sum((trade.gross for trade in trades), D(0))
    contracts = sum(trade.qty for trade in trades)
    wins = [trade.net for trade in trades if trade.net > 0]
    losses = [-trade.net for trade in trades if trade.net < 0]
    net = sum(wins, D(0)) - sum(losses, D(0))
    equity = capital
    daily, path = [capital], [capital]
    for day in days:
        for trade in day:
            path.extend(equity + ((mark - trade.debit) * 100 - SLIPPAGE - FEE) * trade.qty
                        for mark in trade.marks)
            equity += trade.net
            path.append(equity)
        daily.append(equity)
    risk = _risk_metrics(daily, path)
    return {
        "trades": len(trades), "win_rate": len(wins) / len(trades) if trades else None,
        "average_win": float(sum(wins) / len(wins)) if wins else None,
        "average_loss": float(sum(losses) / len(losses)) if losses else None,
        "profit_factor": float(sum(wins) / sum(losses)) if losses else "Infinity" if wins else None,
        "gross_pnl": float(gross), "slippage": float(SLIPPAGE * contracts), "fees": float(FEE * contracts),
        "net_pnl": float(net), "expectancy": float(net / len(trades)) if trades else None,
        "sharpe": risk["sharpe"], "max_drawdown_dollars": risk["max_drawdown_dollars"],
        "max_drawdown_pct": risk["max_drawdown_pct"],
        "sample_status": "INSUFFICIENT_SAMPLE" if len(trades) < 30 else "EXPLORATORY",
    }


def synthetic_vix(sessions):
    return {session.day: D(16 + i % 5 * 3) for i, session in enumerate(sessions)}


def sweep(sessions, vix_by_session, configs=None):
    sessions = tuple(sessions)
    days = [session.day for session in sessions]
    if not days or days != sorted(set(days)) or any(day >= CUTOFF for day in days):
        raise ValueError("Use chronological pre-R&D trading sessions")
    if any(day not in vix_by_session or not D(0) < vix_by_session[day] <= 200 for day in days):
        raise ValueError("Each session needs a valid prior VIX close")
    configs = sorted(set(parameter_grid() if configs is None else configs))
    results = [[] for _ in configs]
    equities = [CAPITAL for _ in configs]
    for session, features in zip(sessions, _indicator_rows(sessions)):
        for index, trades in enumerate(_simulate(session, features, vix_by_session[session.day], configs, equities)):
            results[index].append(trades)
            equities[index] += sum((trade.net for trade in trades), D(0))
    rows = [{"config": asdict(cfg), **score(days)} for cfg, days in zip(configs, results)]
    return sorted(rows, key=lambda row: (
        row["sample_status"] != "EXPLORATORY", row["expectancy"] is None,
        -(row["expectancy"] or 0), -row["net_pnl"],
    ))


def _approved_json(path, digest, filename):
    if path.name != filename or path.is_symlink() or not re.fullmatch("[a-f0-9]{64}", digest):
        raise ValueError(f"Use a separately approved {filename} and SHA-256")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise ValueError(f"Approved {filename} digest mismatch")
    return json.loads(raw)


def load_historical_spy(path, digest):
    payload = _approved_json(path, digest, "study_manifest.json")
    if "sessions" in payload:
        sessions, _, _, _ = load_approved_inputs(path, digest, include_journal=False, model_options=False)
        return sessions, {"input_bars": sum(len(day.frames) for day in sessions), "input_sessions": len(sessions),
                          "incomplete_sessions_excluded": []}
    bars = payload["bars"]
    if (payload["symbol"] != "SPY" or payload["timeframe"] != "1Min" or payload["bar_count"] != len(bars)
            or not bars):
        raise ValueError("Invalid approved SPY wrapper")
    timestamps = [datetime.fromisoformat(row["timestamp"]).astimezone(NY)
                  if datetime.fromisoformat(row["timestamp"]).utcoffset() is not None else None for row in bars]
    if (any(t is None or not date(2024, 1, 1) <= t.date() < CUTOFF
            or not time(9, 30) <= t.time() < time(16) or t.second or t.microsecond for t in timestamps)
            or any(a >= b for a, b in zip(timestamps, timestamps[1:]))):
        raise ValueError("SPY timestamps must be ordered, unique, regular hours and pre-R&D")
    sessions, excluded = [], []
    minute = timedelta(minutes=1)
    for day, items in groupby(zip(timestamps, bars), key=lambda pair: pair[0].date()):
        records = list(items)
        opening = datetime.combine(day, time(9, 30), NY)
        close = records[-1][0] + minute
        if (close.time() != time(16)
                or any(t != opening + i * minute for i, (t, _) in enumerate(records))):
            excluded.append(day.isoformat())
            continue
        rows = []
        for at, bar in records:
            end = (at + minute).isoformat()
            rows.append({**bar, "start": at.isoformat(), "end": end, "available_at": end})
        sliced = {"schema": SCHEMA, "symbol": "SPY", "date": day.isoformat(),
                  "open_at": opening.isoformat(), "close_at": close.isoformat(), "bars": rows}
        sessions.append(_session(day, json.dumps(sliced)))
    return tuple(sessions), {"input_bars": len(bars), "input_sessions": len(sessions) + len(excluded),
                             "input_first_start": timestamps[0].isoformat(),
                             "input_last_start": timestamps[-1].isoformat(),
                             "incomplete_sessions_excluded": excluded,
                             "_observed_spy_days": {timestamp.date() for timestamp in timestamps}}


def approved_vix(path, digest, sessions, *, allow_initial_missing=False, evidence=None, observed_spy_days=None):
    payload = _approved_json(path, digest, "pre-rnd-vix.json")
    if payload.get("schema") == "lockean.offline.vix-closes.v1":
        records = payload["closes"]
    elif payload.get("symbol") == "VIX" and payload["row_count"] == len(payload["records"]):
        records = payload["records"]
    else:
        raise ValueError("Unsupported VIX close schema")
    days = [date.fromisoformat(row["date"]) for row in records]
    if days != sorted(set(days)) or any(day >= CUTOFF for day in days):
        raise ValueError("VIX dates must be unique, chronological, and pre-R&D")
    values = [D(str(row["close"])) for row in records]
    if not days or any(not value.is_finite() or not 0 < value <= 200 for value in values):
        raise ValueError("Invalid VIX close")
    if evidence is not None:
        evidence.update(vix_rows=len(days), vix_first_date=str(days[0]), vix_last_date=str(days[-1]))
    if observed_spy_days is not None:
        paired = [(day, value) for day, value in zip(days, values) if day in observed_spy_days]
        if evidence is not None:
            evidence["vix_dates_without_spy_excluded"] = sorted(str(day) for day in set(days) - observed_spy_days)
        days = [day for day, _ in paired]
        values = [value for _, value in paired]
    result = {}
    for session in sessions:
        index = bisect_left(days, session.day) - 1
        if index < 0 and allow_initial_missing:
            continue
        if index < 0 or session.day - days[index] > timedelta(days=7):
            raise ValueError("No recent previous VIX close")
        result[session.day] = values[index]
    return result


def render_markdown(report):
    columns = ("trades", "win_rate", "average_win", "average_loss", "profit_factor",
               "max_drawdown_dollars", "max_drawdown_pct", "gross_pnl", "slippage", "fees",
               "net_pnl", "sharpe", "expectancy", "sample_status")
    lines = ["# B11 offline edge discovery", "", f"**{report['scope']}**", "", report["model"], "",
             f"Evaluated {report['bars']:,} bars in {report['sessions']:,} sessions from {report['first_session']} through {report['last_session']}.",
             f"Approved SPY SHA-256: {report['approved_manifest_sha256'] or 'Synthetic'}",
             f"Approved VIX SHA-256: {report['approved_vix_sha256'] or 'Synthetic'}", "",
             "Exploratory results use the same sample for ranking and evaluation. They do not establish an out-of-sample edge.",
             "A bar close is evaluated only when complete. Fills use the next completed bar mark. Positions close intraday.",
             "Round-trip costs are $0.04 per share of spread debit plus $0.30 per vertical contract.", "",
             ]
    coverage = report.get("input_coverage", {})
    if coverage:
        lines.extend([
            f"Input coverage: {coverage['input_bars']:,} SPY bars across {coverage['input_sessions']:,} sessions, "
            f"and {coverage['vix_rows']:,} VIX closes.",
            "Incomplete SPY sessions omitted: " + (", ".join(coverage["incomplete_sessions_excluded"]) or "none") + ".",
            "Sessions without a prior VIX close omitted: " + (", ".join(coverage["missing_prior_vix_excluded"]) or "none") + ".",
            f"VIX rows without a corresponding SPY date omitted: {len(coverage.get('vix_dates_without_spy_excluded', []))}.",
            "",
        ])
    lines.extend([
        "| Rank | ADX / VIX / RSI / DTE / TP / SL / ET cutoff / sizing | " + " | ".join(columns) + " |",
        "| --- | --- | " + " | ".join("---" for _ in columns) + " |",
    ])
    for index, row in enumerate(report["configurations"], 1):
        cfg = row["config"]
        group = (cfg["adx_min"], cfg["vix_max"], f"{cfg['rsi_low']}-{cfg['rsi_high']}", cfg["dte"],
                 cfg["target"], cfg["stop"], cfg["cutoff"], cfg["sizing"])
        values = [row[key] for key in columns]
        display = ["—" if val is None else f"{val:.4f}" if isinstance(val, float) else str(val) for val in values]
        lines.append(f"| {index} | " + " / ".join(map(str, group)) + " | " + " | ".join(display) + " |")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--manifest-sha256")
    parser.add_argument("--vix", type=Path)
    parser.add_argument("--vix-sha256")
    parser.add_argument("--synthetic-sessions", type=int, default=40)
    parser.add_argument("--output-dir", type=Path, default=Path("research/reports"))
    args = parser.parse_args(argv)
    evidence = {}
    if any((args.manifest, args.manifest_sha256, args.vix, args.vix_sha256)):
        if not all((args.manifest, args.manifest_sha256, args.vix, args.vix_sha256)):
            parser.error("Local research needs both approved manifests and both independent hashes")
        sessions, evidence = load_historical_spy(args.manifest, args.manifest_sha256)
        vix = approved_vix(args.vix, args.vix_sha256, sessions, allow_initial_missing=True, evidence=evidence,
                           observed_spy_days=evidence.pop("_observed_spy_days", None))
        evidence["missing_prior_vix_excluded"] = [str(session.day) for session in sessions if session.day not in vix]
        sessions = tuple(session for session in sessions if session.day in vix)
        if not sessions:
            parser.error("No complete sessions with a prior VIX close")
        scope = "APPROVED LOCAL SPY AND PRIOR VIX / THEORETICAL OPTIONS"
    else:
        sessions = synthetic_sessions(args.synthetic_sessions)
        vix = synthetic_vix(sessions)
        scope = "SYNTHETIC QUALIFICATION ONLY / NO HISTORICAL EDGE CLAIM"
    report = {
        "schema": "lockean.offline.edge-sweep.v1", "scope": scope, "model": MODEL,
        "input_sha256": normalized_input_hash(sessions), "approved_manifest_sha256": args.manifest_sha256,
        "approved_vix_sha256": args.vix_sha256, "sessions": len(sessions),
        "first_session": sessions[0].day.isoformat(), "last_session": sessions[-1].day.isoformat(),
        "bars": sum(len(session.frames) for session in sessions),
        "first_bar_start": sessions[0].frames[0].start.isoformat(),
        "last_bar_end": sessions[-1].frames[-1].at.isoformat(),
        "input_coverage": evidence,
        "round_trip_slippage_per_contract": float(SLIPPAGE), "round_trip_fee_per_contract": float(FEE),
        "configurations": sweep(sessions, vix),
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    if any((args.output_dir / f"b11_edge_sweep_summary.{suffix}").exists() for suffix in ("md", "json")):
        parser.error("Use a fresh output directory to preserve previous evidence")
    for suffix, contents in (("md", render_markdown(report)), ("json", json.dumps(report, allow_nan=False) + "\n")):
        with (args.output_dir / f"b11_edge_sweep_summary.{suffix}").open("x", encoding="utf-8", newline="\n") as output:
            output.write(contents)


if __name__ == "__main__":
    main()
