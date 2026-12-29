"""Local input contract and reproducible synthetic qualification data."""

from dataclasses import asdict, replace
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re

from lockean_lite.market_evidence import MarketBar

from .audit_baseline import CUTOFF, NY, Frame, Quote, Session

D = Decimal
SCHEMA = "lockean.offline.session.v1"
MANIFEST = "lockean.offline.manifest.v1"


def _digest(raw):
    return sha256(raw).hexdigest()


def _expected(value):
    return isinstance(value, str) and re.fullmatch("[a-f0-9]{64}", value)


def _time(value):
    at = datetime.fromisoformat(value)
    if at.utcoffset() is None:
        raise ValueError("Timestamps require an explicit zone offset")
    return at


def _row_day(at):
    return at.astimezone(NY).date()


def _quotes(row, end, day):
    result = []
    for q in row.get("quotes", []):
        available = _time(q["available_at"])
        if _row_day(available) != day or not timedelta(0) <= end - available <= timedelta(seconds=60):
            raise ValueError("Option snapshot is stale, future, or from a different session")
        expires = date.fromisoformat(q["expiration"])
        if expires < day:
            raise ValueError("An option quote is already expired")
        result.append(Quote(q["contract"], q["kind"], expires, D(str(q["strike"])), D(str(q["bid"])),
                            D(str(q["ask"])), D(str(q["delta"])), q["size"], available))
    if len(result) != len({quote.contract for quote in result}):
        raise ValueError("Duplicate option quote for one observation")
    return tuple(result)


def _session(day, raw):
    item = json.loads(raw)
    if item["schema"] != SCHEMA or item["date"] != day.isoformat() or item["symbol"] != "SPY":
        raise ValueError("Session schema, declared date, or underlying mismatch")
    opening, closing = _time(item["open_at"]), _time(item["close_at"])
    if (_row_day(opening) != day or _row_day(closing) != day or opening.astimezone(NY).time() != time(9, 30)
            or closing.astimezone(NY).time() not in {time(13), time(16)}):
        raise ValueError("A recorded regular-hours schedule is required")
    frames = []
    prior, interval = opening, None
    contracts = {}
    for row in item["bars"]:
        start, end, available = map(_time, (row["start"], row["end"], row["available_at"]))
        interval = interval or end - start
        if (start != prior or end - start != interval or not timedelta(minutes=1) <= interval <= timedelta(minutes=5)
                or end > closing or available != end):
            raise ValueError("Bars must cover a contiguous session and be available at each recorded end")
        o, h, low, c = (D(str(row[key])) for key in ("open", "high", "low", "close"))
        volume = row["volume"]
        if (not all(p.is_finite() for p in (o, h, low, c)) or not 0 < low <= min(o, c) <= max(o, c) <= h
                or type(volume) is not int or volume <= 0):
            raise ValueError("Invalid OHLCV")
        quotes = _quotes(row, end, day)
        for q in quotes:
            identity = q.kind, q.expiration, q.strike
            if contracts.setdefault(q.contract, identity) != identity:
                raise ValueError("Contract terms changed within a session")
        frames.append(Frame(start, MarketBar(end, o, h, low, c, volume), quotes))
        prior = end
    if not frames or prior != closing:
        raise ValueError("Session stops before the declared close")
    return Session(day, tuple(frames))


def _verified_file(root, filename, expected):
    path = root / filename
    if path.is_symlink() or path.resolve().parent != root:
        raise ValueError("Input must be a regular file in the manifest directory")
    raw = path.read_bytes()
    if _digest(raw) != expected:
        raise ValueError("Input does not match the preapproved digest")
    return raw


def load_approved_inputs(path: Path, expected_manifest: str, *, include_journal=True, model_options=True):
    """Open only slices listed in a separately trusted, pre-cutoff manifest."""
    if not _expected(expected_manifest):
        raise ValueError("An externally approved manifest SHA-256 is required")
    if path.name != "study_manifest.json" or path.is_symlink():
        raise ValueError("Use a dedicated study_manifest.json")
    path = path.resolve()
    manifest = json.loads(_verified_file(path.parent, path.name, expected_manifest))
    if manifest["schema"] != MANIFEST or manifest["scope"] != "pre-rnd-offline":
        raise ValueError("Manifest scope or schema is unsupported")
    records = []
    previous = None
    # Validate the complete metadata index before opening the first data file.
    for record in manifest["sessions"]:
        day = date.fromisoformat(record["date"])
        stem = day.isoformat()
        if (day >= CUTOFF or (previous is not None and day <= previous) or record["file"] != f"{stem}.json"
                or not _expected(record["sha256"])):
            raise ValueError("Session is outside scope or has an invalid dated filename")
        journal = record.get("journal")
        if journal and (journal["file"] != f"{stem}.journal.jsonl" or not _expected(journal["sha256"])):
            raise ValueError("Only separately approved date-sliced journals are supported")
        records.append((day, record))
        previous = day
    if not records:
        raise ValueError("No approved sessions")
    sessions = []
    journal_rows = {}
    for day, record in records:
        sessions.append(_session(day, _verified_file(path.parent, record["file"], record["sha256"])))
        if include_journal and (journal := record.get("journal")):
            raw = _verified_file(path.parent, journal["file"], journal["sha256"])
            for line in raw.splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                if _row_day(_time(row["at"])) != day or any(
                    _row_day(_time(row[field])) >= CUTOFF
                    for field in ("entry_at", "closed_at", "reconciled_at") if row.get(field)
                ):
                    raise ValueError("Journal timestamps violate the approved slice")
                key = row["event_id"]
                if journal_rows.setdefault(key, row) != row:
                    raise ValueError("Conflicting journal events")
    historical_quotes = any(frame.quotes for session in sessions for frame in session.frames)
    if historical_quotes and not all(frame.quotes for session in sessions for frame in session.frames):
        raise ValueError("Do not mix source and modeled option snapshots inside a study")
    scope = "LOCAL_QUOTES_UNVERIFIED" if historical_quotes else "LOCAL_SPY_WITH_MODELED_OPTIONS"
    if model_options and not historical_quotes:
        sessions = [with_modeled_options(session) for session in sessions]
    return tuple(sessions), tuple(journal_rows.values()), scope, expected_manifest


def with_modeled_options(session):
    opens = session.frames[0].bar.open
    strike = opens.quantize(D(1))
    expiration = session.day + timedelta(days=7)

    def snapshot(frame):
        move = frame.bar.close - opens
        quotes = []
        for kind, sign in (("call", 1), ("put", -1)):
            debit = min(D(".92"), max(D(".15"), D(".52") + sign * move * D(".21")))
            shared = max(D(".30"), D(".90") + sign * move * D(".14"))
            premium = max(D(".22"), D(".68") + sign * move * D(".17"))
            for i, (k, mid, delta, half) in enumerate((
                (strike, shared + debit, D(".53"), D(".045")),
                (strike + sign, shared, D(".44"), D(".035")),
                (strike + sign * 5, premium, D(".22"), D(".045")),
            )):
                quotes.append(Quote(f"{kind}-{i}", kind, expiration, k,
                                    (mid - half).quantize(D(".01")), (mid + half).quantize(D(".01")),
                                    sign * delta, 10, frame.at))
        return replace(frame, quotes=tuple(quotes))

    return replace(session, frames=tuple(snapshot(frame) for frame in session.frames))


def synthetic_sessions(count):
    if not 1 <= count <= 120:
        raise ValueError("Use between 1 and 120 synthetic sessions")
    result = []
    day = date(2026, 1, 5)
    for index in range(count):
        while day.weekday() >= 5:
            day += timedelta(days=1)
        tick = datetime.combine(day, time(9, 30), NY)
        previous = D("500") + D(index % 7) / 4
        start = previous
        frames = []
        for i in range(78):
            drift = (D(".043") if index % 4 == 0 else D("-.043") if index % 4 == 1 else D(0))
            wave = D((i + index * 3) % 18 - 9) * D(".027")
            shock = D(0)
            if i == 7:
                shock = D(".36") if index % 2 == 0 else D("-.36")
            close = (start + drift * i + wave + shock).quantize(D(".01"))
            radius = D(".025") + abs(close - previous) * D(".23")
            end = tick + timedelta(minutes=5)
            bar = MarketBar(end, previous, max(previous, close) + radius, min(previous, close) - radius, close,
                            600_000 if i == 7 else 160_000 + (((i + 3) * (index + 17)) % 110) * 1000)
            frames.append(Frame(tick, bar, ()))
            previous, tick = close, end
        result.append(with_modeled_options(Session(day, tuple(frames))))
        day += timedelta(days=1)
    return tuple(result)


def normalized_input_hash(sessions):
    return _digest(json.dumps([asdict(session) for session in sessions], sort_keys=True, default=str).encode())
