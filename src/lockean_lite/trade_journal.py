"""Account-scoped paper journal, broker reconciliation, and option tuning."""

from collections import defaultdict, deque
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import median
from threading import RLock
from uuid import uuid4
from zoneinfo import ZoneInfo

from alpaca.trading.enums import QueryOrderStatus
from alpaca.trading.requests import GetOrderByIdRequest, GetOrdersRequest


from lockean_lite.backtest_runner import resolve_strategy
from lockean_lite.risk_policy import SessionEquity, positive_decimal
from lockean_lite.session_sync import file_guard, sync_parent_directory


NEW_YORK = ZoneInfo("America/New_York")
PROTECTED_START = date(2026, 10, 20)
PROTECTED_END = date(2026, 12, 31)
_LOCK = RLock()
_EXIT_REASONS = {
    "TAKE_PROFIT_EXIT": "Profit target reached",
    "TRAILING_PROFIT_EXIT": "Gain fell from its peak",
    "RISK_STOP_EXIT": "Loss limit reached",
    "EOD_FLATTENED": "Closed near the end of the day",
    "MANUAL_FLATTENED": "Close requested by the user",
}


def journal_id(value):
    return sha256(str(value).encode()).hexdigest()


def strategy_journal_key(config):
    strategy = config.strategy
    if strategy is None or strategy == resolve_strategy(config.signal_mode):
        return config.signal_mode
    return journal_id(json.dumps(asdict(strategy), sort_keys=True))


class TradeJournal:
    def __init__(self, path: Path, database_url: str = ""):
        self.path = path
        self.database_url = database_url

    @contextmanager
    def _database(self):
        import psycopg

        with psycopg.connect(self.database_url, connect_timeout=3, sslmode="verify-full", options="-c statement_timeout=3000") as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS lockean_beta_journal_v1 (
                account TEXT NOT NULL, event_id TEXT NOT NULL, payload JSONB NOT NULL,
                PRIMARY KEY (account, event_id))""")
            yield conn

    def read(self, account):
        if self.database_url:
            with self._database() as conn:
                return [row[0] for row in conn.execute(
                    "SELECT payload FROM lockean_beta_journal_v1 WHERE account = %s", (account,),
                )]
        with _LOCK, file_guard(self.path.with_suffix(self.path.suffix + ".guard")):
            return list(self._read_file(account).values())

    def _read_file(self, account):
        events = {}
        if self.path.exists():
            with self.path.open(encoding="utf-8") as stream:
                for line in stream:
                    try:
                        row = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(row, dict) and row.get("version") == 1 and row.get("account") == account:
                        events[row["event_id"]] = row
        return events

    def session_equity(self, account, market_date, *, observed_equity=None):
        """Use the first durable, verified balance for this account and trading date."""
        event_id = f"session-equity:{market_date.isoformat()}"
        rows = self.read(account)
        if not any(row["event_id"] == event_id for row in rows) and positive_decimal(observed_equity) is not None:
            self.append(account, [{
                "kind": "session_equity", "event_id": event_id,
                "at": datetime.now(timezone.utc).isoformat(), "equity": str(observed_equity),
            }])
            rows = self.read(account)
        row = next((row for row in rows if row["event_id"] == event_id and row["kind"] == "session_equity"), None)
        amount = positive_decimal(row.get("equity")) if row is not None else None
        return SessionEquity(account, market_date, amount) if amount is not None else None

    def append(self, account, events):
        rows = {event["event_id"]: {**event, "account": account, "version": 1} for event in events}
        if not rows:
            return
        if self.database_url:
            with self._database() as conn:
                conn.execute("SET LOCAL synchronous_commit = on")
                with conn.cursor() as cursor:
                    cursor.executemany(
                        "INSERT INTO lockean_beta_journal_v1 VALUES (%s, %s, %s::jsonb) ON CONFLICT DO NOTHING",
                        [(account, event_id, json.dumps(row)) for event_id, row in rows.items()],
                    )
        with _LOCK, file_guard(self.path.with_suffix(self.path.suffix + ".guard")):
            known = self._read_file(account)
            lines = [json.dumps(row, separators=(",", ":")) for key, row in rows.items() if key not in known]
            fd = os.open(self.path, os.O_APPEND | os.O_CREAT | os.O_RDWR, 0o600)
            with os.fdopen(fd, "a+b") as stream:
                if lines:
                    # A preceding crash can leave a short last line.
                    prefix = b""
                    if stream.seek(0, os.SEEK_END):
                        stream.seek(-1, os.SEEK_END)
                        if stream.read(1) != b"\n":
                            prefix = b"\n"
                    stream.write(prefix + ("\n".join(lines) + "\n").encode())
                # A retry may see bytes left by an earlier failed sync.
                stream.flush()
                os.fsync(stream.fileno())
            sync_parent_directory(self.path)


def _text(value):
    return str(getattr(value, "value", value) or "").lower()


def _instant(value):
    try:
        at = value if isinstance(value, datetime) else datetime.fromisoformat(value)
        return at if at.utcoffset() is not None else None
    except (ValueError, TypeError):
        return None


def _number(value):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return number if number.is_finite() else None


@dataclass(frozen=True)
class OptionFill:
    key: str
    long: str
    short: str
    opening: bool
    units: int
    submitted: datetime | None
    filled: datetime | None
    price: Decimal | None


def _read_fill(order):
    if _text(getattr(order, "order_class", None)) != "mleg":
        return None
    order_id = getattr(order, "id", None)
    qty = _number(getattr(order, "filled_qty", None))
    if not order_id or qty is None or qty <= 0 or qty != qty.to_integral_value():
        return None
    order_legs = getattr(order, "legs", None) or ()
    if len(order_legs) != 2:
        return None
    legs = {_text(getattr(leg, "position_intent", None)): leg for leg in order_legs}
    if set(legs) == {"buy_to_open", "sell_to_open"}:
        long, short, opening = legs["buy_to_open"], legs["sell_to_open"], True
    elif set(legs) == {"sell_to_close", "buy_to_close"}:
        long, short, opening = legs["sell_to_close"], legs["buy_to_close"], False
    else:
        return None
    symbols = [str(getattr(item, "symbol", "")) for item in (long, short)]
    if not all(len(symbol) == 18 and symbol.startswith("SPY") and symbol[3:9].isdigit()
               and symbol[9] in "CP" and symbol[10:].isdigit() for symbol in symbols):
        return None
    if symbols[0][:10] != symbols[1][:10] or symbols[0] == symbols[1]:
        return None
    if (symbols[0][10:] < symbols[1][10:]) != (symbols[0][9] == "C"):
        return None
    ratios = [_number(getattr(item, "ratio_qty", None)) for item in (long, short)]
    leg_sizes = [_number(getattr(item, "filled_qty", None)) for item in (long, short)]
    if any(ratio is not None and ratio != 1 for ratio in ratios) or any(
        size is not None and size != qty for size in leg_sizes
    ):
        return None
    price = _number(getattr(order, "filled_avg_price", None))
    # Prefer confirmed leg fills. A spread entry is a debit and a signed close price is a credit.
    prices = [_number(getattr(item, "filled_avg_price", None)) for item in (long, short)]
    if all(value is not None and value > 0 for value in prices) and all(
        _number(getattr(item, "filled_qty", None)) == qty for item in (long, short)
    ):
        price = prices[0] - prices[1]
    elif price is not None and not opening:
        price = -price if price <= 0 else None
    if opening and price is not None and price <= 0:
        price = None
    submitted = _instant(getattr(order, "submitted_at", None))
    filled = _instant(getattr(order, "filled_at", None))
    return OptionFill(journal_id(order_id), *symbols, opening, int(qty), submitted, filled, price)


def latest_broker_records(records):
    revisions = {}
    for row in records:
        if row["kind"] not in {"fill", "trade"}:
            continue
        key = row["kind"], row["trade"]
        at = _instant(row.get("reconciled_at") or row["at"])
        if at and (key not in revisions or at > revisions[key][0]):
            revisions[key] = (at, row)
    return {key: value[1] for key, value in revisions.items()}


def option_gain_observations(records, observed, order_ids, credit, instant):
    """Journal new extremes for tracked option entries using the confirmed fill basis."""
    tracked = {row["order"] for row in records if row["kind"] == "decision" and row.get("option_entry")}
    fills = latest_broker_records(records)
    rows = []
    for order_id in sorted(order_ids, key=str):
        key = journal_id(order_id)
        if key not in tracked:
            continue
        previous = observed.get(key)
        if previous is None:
            samples = [row for row in records if row["kind"] == "range" and row.get("trade") == key]
            lows = [_number(row.get("low_credit")) for row in samples]
            highs = [_number(row.get("high_credit")) for row in samples]
            previous = (min(lows), max(highs)) if samples and None not in (*lows, *highs) else None
        if previous is not None and previous[0] <= credit <= previous[1]:
            observed[key] = previous
            continue
        basis = _number(fills.get(("fill", key), {}).get("debit"))
        low, high = previous or (credit, credit)
        low, high = min(low, credit), max(high, credit)
        rows.append({"kind": "range", "event_id": f"range:{key}:{instant.isoformat()}:{credit}",
                     "trade": key, "at": instant.isoformat(), "high_credit": str(credit), "low_credit": str(credit),
                     "peak_gain": str((high - basis) * 100 / basis) if basis and basis > 0 else None,
                     "worst_dip": str((low - basis) * 100 / basis) if basis and basis > 0 else None})
        observed[key] = (low, high)
    return rows


def _broker_revisions(records, results):
    previous = latest_broker_records(records)
    seen = {(row["kind"], row["trade"]) for row in results}
    for key, row in previous.items():
        if row["kind"] == "trade" and not row.get("retracted") and key not in seen and ("fill", row["trade"]) in seen:
            # The entry is still in the current broker window, but its close is no longer provable.
            results.append({**row, "retracted": True})
    emitted = []
    now = datetime.now(timezone.utc).isoformat()
    for row in results:
        old = previous.get((row["kind"], row["trade"]), {})
        payload = {k: v for k, v in row.items() if k not in {"event_id", "version", "account", "reconciled_at"}}
        if old and all(old.get(key) == value for key, value in payload.items()) and bool(old.get("retracted")) == bool(payload.get("retracted")):
            continue
        key = journal_id(json.dumps([old.get("event_id"), payload], sort_keys=True))
        emitted.append({**payload, "reconciled_at": now, "event_id": f"{row['kind']}:{key}"})
    return emitted


def _unmatched_fill(order):
    legs = (order, *(getattr(order, "legs", None) or ()))
    if not any((_number(getattr(leg, "filled_qty", None)) or Decimal(0)) > 0 for leg in legs):
        return None
    return (
        {getattr(leg, "symbol", None) for leg in legs},
        _instant(getattr(order, "filled_at", None)),
    )


def pending_submission_ids(records):
    uncertain = {row["event_id"] for row in records
                 if row["kind"] == "decision" and row.get("status") == "SUBMISSION_UNCONFIRMED"}
    checked = {event_id for row in records if row["kind"] == "submission_reconciled"
               for event_id in row.get("submission_ids", ())}
    return uncertain - checked


def unconfirmed_submission(records):
    return bool(pending_submission_ids(records))


def csv_text(value):
    if isinstance(value, str) and (value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@"))):
        return "'" + value
    return value


def authorized_share_close_hashes(records):
    return frozenset(
        key for row in records if row["kind"] == "decision" and row.get("authority") == "AUTHORIZED"
        for key in row.get("share_close_order_hashes", ())
    )


def _session_attribution(decision):
    return {key: decision[key] for key in ("source", "session_id") if decision.get(key)}


def _sh_events(orders, decisions):
    """Link confirmed cumulative SH fills without attributing an unknown lot."""
    fills = []
    output = []
    for order in orders:
        if getattr(order, "symbol", None) != "SH" or getattr(order, "legs", None):
            continue
        side = _text(getattr(order, "side", None))
        units = _number(getattr(order, "filled_qty", None))
        if units is None or units <= 0:
            continue
        broker_id = getattr(order, "id", None)
        if not broker_id or side not in {"buy", "sell"}:
            return []
        price = _number(getattr(order, "filled_avg_price", None))
        price = price if price is not None and price > 0 else None
        filled = _instant(getattr(order, "filled_at", None))
        # Terminal partials may lack a final fill timestamp. The update is an upper bound,
        # so require non-overlapping order intervals before attributing any close.
        at = filled or _instant(getattr(order, "updated_at", None))
        submitted = _instant(getattr(order, "submitted_at", None))
        key = journal_id(broker_id)
        decision = decisions.get(key, {})
        if side == "buy" and at and decision.get("status") == "SUBMITTED":
            output.append({
                **_session_attribution(decision),
                "kind": "fill", "trade": key, "at": at.isoformat(), "shares": str(units),
                "debit": str(price) if price is not None else None, "instrument": "SH",
                "strategy": decision["strategy"], "strategy_key": decision.get("strategy_key"),
                "direction": "Bearish",
            })
        fills.append((at, submitted, side, units, price, key))

    if (any(at is None or (submitted is not None and submitted > at) for at, submitted, *_ in fills)
            or len({row[5] for row in fills}) != len(fills)):
        return output
    fills.sort(key=lambda row: row[0])
    if any(previous[0] >= current[0] or (previous[2] != current[2]
                                        and (current[1] is None or current[1] < previous[0]))
           for previous, current in zip(fills, fills[1:])):
        return output
    entries = []
    exits = []
    remaining = Decimal(0)
    for row in fills:
        at, submitted, side, units, price, key = row
        if side == "buy":
            entries.append(row)
            remaining += units
            continue
        if units > remaining or any(
            at <= buy[0] or (submitted is not None and submitted < buy[0]) for buy in entries
        ):
            entries.clear()
            exits.clear()
            remaining = Decimal(0)
            continue
        remaining -= units
        exits.append(row)
        if remaining:
            continue
        first = entries[0]
        decision = decisions.get(first[5], {})
        if decision.get("status") == "SUBMITTED" and all(
            decisions.get(buy[5], {}).get("status") == "SUBMITTED" for buy in entries
        ):
            shares = sum(buy[3] for buy in entries)
            cost = sum(buy[3] * buy[4] for buy in entries) if all(buy[4] is not None for buy in entries) else None
            credit = sum(sell[3] * sell[4] for sell in exits) if all(sell[4] is not None for sell in exits) else None
            gain = credit - cost if credit is not None and cost is not None else None
            reasons = dict.fromkeys(
                _EXIT_REASONS.get(decisions.get(sell[5], {}).get("status"), "Broker confirmed a close")
                for sell in exits
            )
            output.append({
                **_session_attribution(decision),
                "kind": "trade", "trade": first[5], "at": at.isoformat(), "closed_at": at.isoformat(),
                "entry_at": first[0].isoformat(), "shares": str(shares), "instrument": "SH",
                "entry_price": str(cost / shares) if cost is not None else None,
                "exit_price": str(credit / shares) if credit is not None else None,
                "strategy": decision["strategy"], "strategy_key": decision.get("strategy_key"),
                "direction": "Bearish", "exit_reason": ", ".join(reasons),
                "net_pnl": str(gain) if gain is not None else None,
                "exit_gain": str(gain * 100 / cost) if gain is not None else None,
            })
        entries.clear()
        exits.clear()
    return output


def degraded_protective_exit_event(at, disposition, reason, trigger, *, requested_qty=None, verified_qty=None):
    """Audit a degraded check without exception text, account IDs, or broker payloads."""
    return {
        "kind": "protective_exit_degraded", "event_id": "degraded-exit:" + uuid4().hex,
        "at": at.isoformat(), "disposition": disposition, "reason": reason,
        "exit_trigger": trigger, "requested_qty": requested_qty, "verified_qty": verified_qty,
    }


def protective_exit_intent_event(intent_id, spread, entry_order_ids, trigger, at, observed_since):
    """Record a triggered close before handing its proposal to the gateway."""
    return {
        "kind": "protective_exit_intent", "event_id": "protective-intent:" + intent_id,
        "intent_id": intent_id, "at": at.isoformat(), "exit_trigger": trigger,
        "long_symbol": spread.long_symbol, "short_symbol": spread.short_symbol,
        "entry_order_ids": sorted(entry_order_ids), "basis": str(spread.entry_debit_per_contract),
        "contracts": spread.contracts, "observed_since": observed_since.isoformat(),
    }


def pending_protective_exit_intents(records):
    claimed = {row["exit_intent_id"] for row in records
               if row["kind"] == "protective_exit" and row["phase"] == "submitted" and row.get("exit_intent_id")}
    claimed.update(row["intent_id"] for row in records if row["kind"] == "protective_exit_intent_reconciled")
    return [row for row in records if row["kind"] == "protective_exit_intent" and row["intent_id"] not in claimed]


def reconciled_protective_exit_intent_event(intent_id, at):
    return {"kind": "protective_exit_intent_reconciled", "event_id": "protective-intent-reconciled:" + intent_id,
            "intent_id": intent_id, "at": at.isoformat()}


def protective_exit_event(identity, state, phase, at, **telemetry):
    """Internal account-scoped exit checkpoint. Raw IDs are never exported."""
    order = state.pending_close
    return {
        "kind": "protective_exit", "event_id": f"protective:{journal_id(order.order_id)}:{phase}",
        "at": at.isoformat(), "phase": phase, "order_id": order.order_id,
        "original_order_id": order.original_order_id or order.order_id,
        "previous_order_id": order.previous_order_id,
        "long_symbol": order.long_symbol, "short_symbol": order.short_symbol,
        "contracts": order.contracts, "basis": str(identity[2]), "retry_count": state.retries,
        "exit_trigger": state.protective_action, "peak": str(state.peak_return_pct),
        "activated": state.activated, "exit_triggered": state.exit_triggered,
        "stale_credit": str(order.stale_credit) if order.stale_credit is not None else None,
        "quote_timestamp": None, "bid_size": None, "ask_size": None, "requested_limit_price": None,
        "broker_limit_price": None, "submit_to_fill_ms": None, "cancel_to_confirm_ms": None,
        "remaining_qty": None, "cold_restart_recovered": order.cold_restart_recovered,
        **telemetry,
    }


def pending_protective_exits(records):
    phases = {"submitted": 0, "cancel_requested": 1, "cancel_accepted": 2}
    latest, settled = {}, set()
    for row in records:
        if row["kind"] != "protective_exit":
            continue
        if row.get("previous_order_id"):
            settled.add(row["previous_order_id"])
        order_id = row["order_id"]
        phase = row["phase"]
        if phase == "settled":
            settled.add(order_id)
        elif phase in phases and (order_id not in latest or phases[phase] > phases[latest[order_id]["phase"]]):
            latest[order_id] = row
    return [row for order_id, row in latest.items() if order_id not in settled]


@dataclass(frozen=True)
class PostLossCooldowns:
    reasons: dict[str, str]
    exempt_orders: frozenset[str]


def confirmed_empty_option_close(order, pair):
    if (_text(getattr(order, "order_class", None)) != "mleg"
            or _text(getattr(order, "status", None)) not in {"canceled", "expired", "rejected"}
            or _number(getattr(order, "filled_qty", None)) != 0):
        return False
    legs = getattr(order, "legs", None) or ()
    if not legs:
        # The broker can omit nested legs for terminal orders with no execution.
        return True
    expected = dict(zip(("sell_to_close", "buy_to_close"), pair))
    return len(legs) == 2 and {
        _text(getattr(leg, "position_intent", None)): getattr(leg, "symbol", None) for leg in legs
    } == expected and all(
        getattr(leg, "filled_qty", None) is None or _number(leg.filled_qty) == 0 for leg in legs
    )


def _post_loss_close_evidence(client, records, orders, trades, now):
    """Verify all closing quantities independently of the journal's display rows."""
    allocated = defaultdict(int)
    for row in trades:
        if not row.get("retracted"):
            for key, units in row.get("close_allocations", {}).items():
                allocated[key] += units
    entries = {row["order"] for row in records if row["kind"] == "decision" and row.get("option_entry") and row.get("order")}
    tracked = {(fill.long, fill.short) for order in orders
               if (fill := _read_fill(order)) is not None and fill.opening and fill.key in entries}
    protective = {row["order_id"]: (row["long_symbol"], row["short_symbol"]) for row in records
                  if row["kind"] == "protective_exit"}
    evidence = {}
    for row in sorted((row for row in records if row["kind"] == "post_loss_evidence"),
                      key=lambda row: row["revision"]):
        evidence[row["close_key"]] = row
    emitted = []

    def record(key, pair, outcome):
        previous = evidence.get(key, {})
        if previous.get("outcome") == outcome:
            return
        direction = previous.get("direction") or ("bullish" if pair[0][9] == "C" else "bearish")
        revision = journal_id((previous.get("event_id"), key, outcome))
        event = {
            "kind": "post_loss_evidence", "event_id": "post-loss-evidence:" + revision, "close_key": key,
            "at": now.astimezone(timezone.utc).isoformat(), "direction": direction, "outcome": outcome,
            "revision": previous.get("revision", 0) + 1,
        }
        emitted.append(event)
        evidence[key] = event

    observed = set()
    for order in orders:
        raw_id = str(getattr(order, "id", ""))
        key = journal_id(raw_id)
        legs = {_text(getattr(leg, "position_intent", None)): leg for leg in (getattr(order, "legs", None) or ())}
        expected = ("sell_to_close", "buy_to_close")
        broker_pair = tuple(getattr(legs.get(intent), "symbol", None) for intent in expected)
        pair = protective.get(raw_id) or broker_pair
        if pair not in tracked and raw_id not in protective and key not in evidence:
            continue
        observed.add(raw_id)
        fill = _read_fill(order)
        qty = _number(getattr(order, "filled_qty", None))
        leg_quantities = [_number(getattr(legs.get(intent), "filled_qty", None)) for intent in expected]
        if (pair == broker_pair and fill is not None and not fill.opening and fill.price is not None
                and _text(getattr(order, "status", None)) in {"filled", "canceled", "expired", "rejected"}
                and leg_quantities == [qty, qty] and allocated[key] == fill.units):
            outcome = "filled"
        elif confirmed_empty_option_close(order, pair):
            outcome = "empty"
        else:
            outcome = "pending"
        record(key, pair, outcome)

    for raw_id, pair in protective.items():
        key = journal_id(raw_id)
        if raw_id in observed or evidence.get(key, {}).get("outcome") == "empty":
            continue
        # CLOSED can lag the direct order endpoint. Only an explicit terminal
        # zero is enough to clear the fence without FIFO fill reconciliation.
        try:
            order = client.get_order_by_id(raw_id, filter=GetOrderByIdRequest(nested=True))
            empty = str(getattr(order, "id", "")) == raw_id and confirmed_empty_option_close(order, pair)
        except Exception:
            empty = False
        record(key, pair, "empty" if empty else "pending")
    return evidence, emitted


def reconcile_post_loss_cooldowns(client, journal, account, now, minutes):
    """Reconcile real fills before applying the cooldown. Unpriced closes fence entries."""
    records = journal.read(account)
    if not any(row["kind"] == "protective_exit" or (row["kind"] == "decision" and row.get("option_entry"))
               for row in records):
        return PostLossCooldowns({}, frozenset())
    orders = client.get_orders(filter=GetOrdersRequest(status=QueryOrderStatus.CLOSED, limit=500, nested=True))
    if len(orders) >= 500:
        raise ValueError("broker_history_incomplete")
    revisions = broker_journal_events(client, records, orders=orders)
    records = [*records, *revisions]
    trades = [row for (kind, _), row in latest_broker_records(records).items()
              if kind == "trade" and row.get("contracts")]
    evidence, emitted = _post_loss_close_evidence(client, records, orders, trades, now)
    reasons = {row["direction"]: "post_loss_reconciliation_pending"
               for row in evidence.values() if row["outcome"] == "pending"}
    exempt = {key for key, row in evidence.items() if row["outcome"] == "pending"}
    existing = {row["trigger_group_id"]: row for row in records if row["kind"] == "post_loss_cooldown"}
    for row in trades:
        direction = row["direction"].lower()
        ids = row.get("close_order_keys", ())
        pnl, closed = _number(row.get("net_pnl")), _instant(row.get("closed_at"))
        if not ids and closed is not None and now - closed > timedelta(minutes=120):
            # Old pre-B9 display rows may have no closing-order linkage.
            continue
        proven = bool(ids) and all(evidence.get(key, {}).get("outcome") == "filled" for key in ids)
        if not proven or pnl is None or closed is None or closed > now or row.get("retracted"):
            exempt.update(ids)
            reasons[direction] = "post_loss_reconciliation_pending"
        elif pnl < 0:
            exempt.update(ids)
            group = row["trade"]
            event = existing.get(group)
            if event is None:
                until = (closed + timedelta(minutes=minutes)).astimezone(timezone.utc)
                event = {
                    "kind": "post_loss_cooldown", "event_id": "post-loss:" + group,
                    "at": now.isoformat(), "account_hash": account, "direction": row["direction"],
                    "cooldown_until_utc": until.isoformat(), "trigger_group_id": group,
                }
                emitted.append(event)
            until = _instant(event["cooldown_until_utc"])
            if until is None:
                reasons[direction] = "post_loss_reconciliation_pending"
            elif now < until:
                reasons.setdefault(direction, "same_direction_stop_cooldown")
    journal.append(account, [*revisions, *emitted])
    return PostLossCooldowns(reasons, frozenset(exempt))


def broker_journal_events(client, records, *, orders=None):
    """Rebuild confirmed option and SH fills for locally recorded submissions."""
    decisions = {row["order"]: row for row in records if row["kind"] == "decision" and row.get("order")}
    if not any(row["status"] == "SUBMITTED" for row in decisions.values()):
        return []
    if orders is None:
        orders = client.get_orders(filter=GetOrdersRequest(status=QueryOrderStatus.CLOSED, limit=500, nested=True))
    if len(orders) >= 500:
        raise ValueError("broker_history_incomplete")
    groups = defaultdict(dict)
    unmatched = []
    for order in orders:
        fill = _read_fill(order)
        if fill:
            groups[fill.long, fill.short][fill.key] = fill
        elif (unknown := _unmatched_fill(order)) is not None:
            unmatched.append(unknown)
    output = _sh_events(orders, decisions)
    for (long, short), by_id in groups.items():
        fills = list(by_id.values())
        for fill in fills:
            decision = decisions.get(fill.key)
            if fill.opening and fill.filled and decision and decision["status"] == "SUBMITTED":
                output.append({
                    **_session_attribution(decision),
                    "kind": "fill", "event_id": "fill:" + fill.key + (":unpriced" if fill.price is None else ""),
                    "trade": fill.key,
                    "at": fill.filled.isoformat(), "contracts": fill.units,
                    "debit": str(fill.price) if fill.price is not None else None,
                    "strategy": decision["strategy"], "strategy_key": decision.get("strategy_key"), "direction": "Bullish" if long[9] == "C" else "Bearish",
                })
        if any(fill.filled is None for fill in fills):
            continue
        fills.sort(key=lambda fill: fill.filled)
        leg_activity = [at for symbols, at in unmatched if {long, short} & symbols]
        if any(at is None for at in leg_activity):
            continue
        # After an unmatched leg trades, its open lots cannot be assigned to a spread safely.
        first_unmatched = min(leg_activity, default=None)
        if first_unmatched is not None:
            fills = [fill for fill in fills if fill.filled < first_unmatched]
        # When several entries could share the same close, never guess which lots were filled first.
        if sum(fill.opening for fill in fills) > 1 and any(
            before.filled >= (after.filled if after.units == 1 else after.submitted or before.filled)
            for before, after in zip(fills, fills[1:])
        ):
            continue
        open_entries = deque()
        for fill in fills:
            if fill.opening:
                open_entries.append([fill, fill.units, Decimal(0), [], defaultdict(int)])
                continue
            remaining = fill.units
            if sum(item[1] for item in open_entries) < remaining:
                open_entries.clear()
                continue
            while remaining:
                entry, units, credit, reasons, close_keys = open_entries[0]
                matched = min(remaining, units)
                remaining -= matched
                units -= matched
                credit = credit + fill.price * matched if credit is not None and fill.price is not None else None
                exit_decision = decisions.get(fill.key, {})
                reasons.append(_EXIT_REASONS.get(exit_decision.get("status"), "Broker confirmed a close"))
                close_keys[fill.key] += matched
                if units:
                    open_entries[0] = [entry, units, credit, reasons, close_keys]
                    continue
                open_entries.popleft()
                decision = decisions.get(entry.key)
                if decision is None or decision["status"] != "SUBMITTED":
                    continue
                cost = entry.price * entry.units if entry.price is not None else None
                gain = (credit - cost) if credit is not None and cost is not None else None
                output.append({
                    **_session_attribution(decision),
                    "kind": "trade", "event_id": "trade:" + entry.key + (":unpriced" if gain is None else ""),
                    "trade": entry.key,
                    "at": fill.filled.isoformat(), "closed_at": fill.filled.isoformat(),
                    "entry_at": entry.filled.isoformat(), "contracts": entry.units,
                    "strategy": decision["strategy"], "strategy_key": decision.get("strategy_key"), "direction": "Bullish" if long[9] == "C" else "Bearish",
                    "exit_reason": ", ".join(dict.fromkeys(reasons)), "close_order_keys": list(close_keys), "close_allocations": dict(close_keys),
                    "net_pnl": str(gain * 100) if gain is not None else None,
                    "exit_gain": str(gain * 100 / cost) if gain is not None else None,
                })
    return _broker_revisions(records, output)


def completed_trades(records):
    ranges = defaultdict(list)
    for row in records:
        if row["kind"] == "range":
            ranges[row["trade"]].append(row)
    latest = latest_broker_records(records)
    result = []
    for (kind, _), row in latest.items():
        if kind != "trade" or row.get("retracted"):
            continue
        debit = _number(latest.get(("fill", row["trade"]), {}).get("debit"))
        start, end = _instant(row["entry_at"]), _instant(row["closed_at"])
        valid = [sample for sample in ranges[row["trade"]] if start is not None and end is not None
                 and (at := _instant(sample["at"])) is not None and start <= at <= end]
        high = low = None
        if debit and valid:
            high = (max(Decimal(sample["high_credit"]) for sample in valid) - debit) * 100 / debit
            low = (min(Decimal(sample["low_credit"]) for sample in valid) - debit) * 100 / debit
        result.append({**row, "peak_gain": str(high) if high is not None else None,
                       "worst_dip": str(low) if low is not None else None})
    return sorted(result, key=lambda row: _instant(row["closed_at"]), reverse=True)


@dataclass(frozen=True)
class OptionTuning:
    contract_limit: int | None
    paused: bool
    target_profit: Decimal | None
    trailing_activation: Decimal | None

    def __post_init__(self):
        if self.contract_limit not in (None, 1, 2):
            raise ValueError("invalid_option_tuning")
        for value, lower, upper in ((self.target_profit, 8, 20), (self.trailing_activation, 5, 15)):
            if value is not None and (not isinstance(value, Decimal) or not value.is_finite()
                                      or not lower <= value <= upper):
                raise ValueError("invalid_option_tuning")


def _eligible(row, now, after):
    entry, closed = (_instant(row.get(name)) for name in ("entry_at", "closed_at"))
    return (
        entry is not None and closed is not None and entry <= closed <= now
        and now - closed <= timedelta(days=30)
        and (after is None or closed > after)
        and (closed.astimezone(NEW_YORK).date() < PROTECTED_START
             or entry.astimezone(NEW_YORK).date() > PROTECTED_END)
        and _number(row.get("net_pnl")) is not None
    )


def tune_options(trades, *, now, after=None):
    """Use confirmed results known at the time of tuning, with bounded changes."""
    recent = sorted((row for row in trades if row.get("instrument") != "SH" and _eligible(row, now, after)),
                    key=lambda row: _instant(row["closed_at"]), reverse=True)[:20]
    if len(recent) < 8:
        return {}
    result = {}
    for direction in ("Bullish", "Bearish"):
        rows = [row for row in recent if row["direction"] == direction]
        if len(rows) < 3:
            continue
        pnl = [Decimal(row["net_pnl"]) for row in rows]
        won = sum(value for value in pnl if value > 0)
        lost = -sum(value for value in pnl if value < 0)
        ratio = won / lost if lost else Decimal("Infinity")
        peaks = [value for row in rows if Decimal(row["net_pnl"]) > 0
                 and (value := _number(row.get("peak_gain"))) is not None and value > 0]
        peak = median(peaks).quantize(Decimal(1)) if peaks else None
        target = min(Decimal(20), max(Decimal(8), peak - 1)) if peak is not None else None
        activation = min(Decimal(15), max(Decimal(5), peak - 3)) if peak is not None else None
        if activation is not None:
            activation = min(activation, target - 1)
        # Below 0.85 reduce exposure; a deeper loss pauses that direction.
        fresh = now - _instant(rows[0]["closed_at"]) <= timedelta(days=7)
        cap = (1 if ratio < Decimal(".70") else 2) if fresh and ratio < Decimal(".85") else None
        result[direction] = OptionTuning(cap, fresh and ratio < Decimal(".50"), target, activation)
    return result


def trade_breakdown(trades):
    groups = defaultdict(list)
    for row in trades:
        closed = _instant(row["entry_at"])
        if closed is None or _number(row.get("net_pnl")) is None:
            continue
        for label, value in (("Strategy", row["strategy"]), ("Market direction", row["direction"]),
                             ("Opening hour (Eastern)", closed.astimezone(NEW_YORK).strftime("%I %p"))):
            groups[label, value].append(row)

    def average(values, prefix, suffix=""):
        return f"{prefix}{sum(values) / len(values):.2f}{suffix}" if values else "—"

    output = []
    for (label, value), rows in sorted(groups.items()):
        pnl = [Decimal(row["net_pnl"]) for row in rows]
        wins, losses = [p for p in pnl if p > 0], [p for p in pnl if p < 0]
        peaks = [Decimal(row["peak_gain"]) for row in rows if row.get("peak_gain") is not None]
        exits = [Decimal(row["exit_gain"]) for row in rows if row.get("exit_gain") is not None]
        output.append({"Group": label, "Result for": value, "Trades": len(rows),
                       "Win rate": f"{len(wins) / len(rows):.0%}", "Average win": average(wins, "$"),
                       "Average loss": average(losses, "$"), "Average peak gain": average(peaks, "", "%"),
                       "Average exit gain": average(exits, "", "%"), "Profit or loss": f"${sum(pnl):,.2f}"})
    return output
