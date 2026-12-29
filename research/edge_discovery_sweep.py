"""Offline, exploratory SPY vertical sweep using theoretical option marks."""

import argparse
from bisect import bisect_left
from collections import deque
from dataclasses import asdict, dataclass
from datetime import date, time, timedelta
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
from itertools import product
import json
from math import erf, log, sqrt
from pathlib import Path
import re

from lockean_lite.risk_policy import compute_dynamic_contract_quantity

from .audit_baseline import CUTOFF, NY
from .evaluator import _risk_metrics
from .inputs import load_approved_inputs, normalized_input_hash, synthetic_sessions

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


def _vertical_path(frames, spots, entry, direction, dte, volatility):
    # Choose the strike at the signal close. A gap into the next bar affects
    # the fill price of that same spread rather than resetting its moneyness.
    strike = round(spots[entry - 1])
    expiration = frames[entry].at.astimezone(NY).replace(hour=16, minute=0, second=0) + timedelta(days=dte)
    return tuple(_mark(spots[i], strike, (expiration - frames[i].at).total_seconds() / (365 * 86400),
                       float(volatility) / 100, direction) for i in range(entry, len(frames)))


def _simulate(session, rows, volatility, configs, equities):
    frames = session.frames
    times = [f.at.astimezone(NY).time() for f in frames]
    final = {c: max((i for i, at in enumerate(times) if at <= time.fromisoformat(c)), default=0)
             for c in {cfg.cutoff for cfg in configs}}
    spots = [float(f.bar.close) for f in frames]

    @lru_cache(maxsize=None)
    def path(entry, direction, dte):
        return _vertical_path(frames, spots, entry, direction, dte, volatility)

    @lru_cache(maxsize=None)
    def exit_trade(entry, direction, dte, target, stop, last):
        marks = path(entry, direction, dte)
        debit = marks[0]
        upper, lower = debit * (100 + target) / 100, debit * (100 - stop) / 100
        for observed in range(1, last - entry):
            value = marks[observed]
            if value >= upper or value <= lower:
                return observed + 1, debit, marks[:observed + 2], value <= lower
        return last - entry, debit, marks[:last - entry + 1], False

    for cfg, equity in zip(configs, equities):
        trades = []
        last = final[cfg.cutoff]
        if volatility >= cfg.vix_max:
            yield trades
            continue
        decision, stops, pnl = 0, 0, D(0)
        while decision + 1 < last:
            if stops >= 2 or pnl <= -750:
                break
            direction, rsi, adx = rows[decision]
            if not direction or adx < cfg.adx_min or not cfg.rsi_low <= rsi <= cfg.rsi_high:
                decision += 1
                continue
            entry = decision + 1
            debit = path(entry, direction, cfg.dte)[0]
            trusted = debit + SLIPPAGE / 200
            if not D(".65") <= trusted <= D("1.50"):
                decision += 1
                continue
            available = equity + pnl
            quantity = compute_dynamic_contract_quantity(
                trusted_net_debit=trusted, stop_loss_pct=D(cfg.stop) / 100,
                daily_loss_limit_usd=750, daily_realized_pnl_usd=pnl,
                confirmed_session_stops=stops, elevated_volatility=volatility >= 22,
            ) if cfg.sizing == "b11" else 1
            quantity = min(quantity, int(max(0, available) // (debit * 100 + SLIPPAGE + FEE)))
            if not quantity:
                decision += 1
                continue
            length, debit, marks, stopped = exit_trade(entry, direction, cfg.dte, cfg.target, cfg.stop, last)
            trade = Trade(debit, marks[-1], quantity, marks)
            trades.append(trade)
            pnl += trade.net
            stops += stopped
            decision = entry + length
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


def approved_vix(path, digest, sessions):
    if path.name != "pre-rnd-vix.json" or path.is_symlink() or not re.fullmatch("[a-f0-9]{64}", digest):
        raise ValueError("Use a separately approved pre-rnd-vix.json and SHA-256")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise ValueError("Approved VIX digest mismatch")
    payload = json.loads(raw)
    if payload["schema"] != "lockean.offline.vix-closes.v1":
        raise ValueError("Unsupported VIX close schema")
    days = [date.fromisoformat(row["date"]) for row in payload["closes"]]
    if days != sorted(set(days)) or any(day >= CUTOFF for day in days):
        raise ValueError("VIX dates must be unique, chronological, and pre-R&D")
    values = [D(str(row["close"])) for row in payload["closes"]]
    result = {}
    for session in sessions:
        index = bisect_left(days, session.day) - 1
        if index < 0 or session.day - days[index] > timedelta(days=7):
            raise ValueError("No recent previous VIX close")
        result[session.day] = values[index]
    return result


def render_markdown(report):
    columns = ("trades", "win_rate", "average_win", "average_loss", "profit_factor",
               "max_drawdown_dollars", "max_drawdown_pct", "gross_pnl", "slippage", "fees",
               "net_pnl", "sharpe", "expectancy", "sample_status")
    lines = ["# B11 offline edge discovery", "", f"**{report['scope']}**", "", report["model"], "",
             "Exploratory results use the same sample for ranking and evaluation. They do not establish an out-of-sample edge.",
             "A bar close is evaluated only when complete. Fills use the next completed bar mark. Positions close intraday.",
             "Round-trip costs are $0.04 per share of spread debit plus $0.30 per vertical contract.", "",
             "| Rank | ADX / VIX / RSI / DTE / TP / SL / ET cutoff / sizing | " + " | ".join(columns) + " |",
             "| --- | --- | " + " | ".join("---" for _ in columns) + " |"]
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
    if any((args.manifest, args.manifest_sha256, args.vix, args.vix_sha256)):
        if not all((args.manifest, args.manifest_sha256, args.vix, args.vix_sha256)):
            parser.error("Local research needs both approved manifests and both independent hashes")
        sessions, _, _, _ = load_approved_inputs(args.manifest, args.manifest_sha256,
                                                include_journal=False, model_options=False)
        vix = approved_vix(args.vix, args.vix_sha256, sessions)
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
