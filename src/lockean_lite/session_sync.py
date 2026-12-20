"""Same-host paper session leases and account-scoped autonomous profiles."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from decimal import Decimal
import errno
import json
import logging
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Event, Lock, Thread
from time import monotonic, sleep
from uuid import uuid4

from lockean_lite.backtest_runner import StrategyConfig
from lockean_lite.risk_policy import (
    EXECUTION_MODES, MAX_DAILY_LOSS, MAX_PROPOSAL_LOSS, RISK_MODES, positive_decimal,
)


_LOG = logging.getLogger(__name__)
_WRITER_ACCOUNT = ContextVar("paper_writer_account", default=None)
_MODES = {"cli", "streamlit"}


class SessionBusy(ValueError):
    def __init__(self):
        super().__init__("concurrent_session_active")


class ReconciliationRequired(SessionBusy):
    def __init__(self):
        ValueError.__init__(self, "previous_paper_submission_unconfirmed")


def runtime_root(checkout):
    return Path(os.environ.get("LOCKEAN_SESSION_ROOT") or checkout).resolve()


def _account_key(account):
    if not isinstance(account, str) or len(account) != 64 or any(c not in "0123456789abcdef" for c in account):
        raise ValueError("account_identity_unavailable")
    return account


def _instant():
    return datetime.now(timezone.utc).isoformat()


def sync_parent_directory(path):
    if os.name != "nt":
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)


def _atomic_json(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(data, stream, allow_nan=False, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, path)
        sync_parent_directory(path)
    finally:
        temporary.unlink(missing_ok=True)


def _open_guard(path, *, wait=0):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    stream = os.fdopen(os.open(path, os.O_RDWR | os.O_CREAT, 0o600), "r+b", buffering=0)
    deadline = monotonic() + wait
    try:
        while True:
            try:
                stream.seek(0)
                if os.name == "nt":
                    import msvcrt
                    # The locked byte can extend past EOF. The guard inode is never replaced.
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                return stream
            except OSError as error:
                if error.errno not in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                    raise
                if monotonic() >= deadline:
                    raise SessionBusy() from error
                sleep(.025)
    except BaseException:
        stream.close()
        raise


@contextmanager
def file_guard(path, *, wait=5):
    with _open_guard(path, wait=wait):
        yield


def process_alive(pid):
    if type(pid) is not int or pid <= 0:
        return False
    if os.name == "nt":
        # os.kill(pid, 0) does not implement a safe liveness check on Windows.
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = kernel.OpenProcess(0x00100000, False, pid)
        if not handle:
            return ctypes.get_last_error() != 87
        try:
            return kernel.WaitForSingleObject(handle, 0) != 0
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def session_metadata_path(root, account):
    return root / "logs" / f".active_session.{_account_key(account)}.lock"


def _mutation_token(path):
    try:
        token = json.loads(path.read_text(encoding="utf-8"))["token"]
    except FileNotFoundError:
        return None
    except (ValueError, TypeError, KeyError) as error:
        raise ReconciliationRequired() from error
    if not isinstance(token, str) or len(token) != 32 or any(c not in "0123456789abcdef" for c in token):
        raise ReconciliationRequired()
    return token


def pending_mutation(root, account):
    return _mutation_token(session_metadata_path(root, account).with_suffix(".pending"))


def _metadata(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if isinstance(value, dict) and type(value.get("pid")) is int and value.get("mode") in _MODES:
        return value
    return None


class SessionLease:
    def __init__(self, path, account, mode, stream):
        self.path, self.account, self.stream = path, account, stream
        self.operation = Lock()
        self.metadata_guard = Lock()
        self.metadata = {"pid": os.getpid(), "mode": mode, "started_at": _instant()}
        self.heartbeat()

    def heartbeat(self):
        with self.metadata_guard:
            if self.stream.closed:
                raise SessionBusy()
            self.metadata["heartbeat"] = _instant()
            _atomic_json(self.path, self.metadata)

    @contextmanager
    def bound(self):
        if not self.operation.acquire(blocking=False):
            raise SessionBusy()
        try:
            if self.stream.closed:
                raise SessionBusy()
            token = _WRITER_ACCOUNT.set(self.account)
            try:
                yield
            finally:
                _WRITER_ACCOUNT.reset(token)
        finally:
            self.operation.release()

    @contextmanager
    def keep_heartbeat(self):
        stop = Event()

        def tick():
            while not stop.wait(10):
                try:
                    self.heartbeat()
                except OSError:
                    _LOG.warning("session_heartbeat_unavailable")

        thread = Thread(target=tick, daemon=True)
        thread.start()
        try:
            yield
        finally:
            stop.set()
            thread.join()

    def mutation_token(self):
        return _mutation_token(self.path.with_suffix(".pending"))

    def clear_mutation(self, token):
        if self.stream.closed or token is None or self.mutation_token() != token:
            raise ReconciliationRequired()
        self.path.with_suffix(".pending").unlink()

    def run_mutation(self, action, *, persist=None):
        """Keep recovery intent until any accepted broker action is journaled."""

        if self.stream.closed or self.mutation_token() is not None:
            raise ReconciliationRequired()
        token = uuid4().hex
        _atomic_json(self.path.with_suffix(".pending"), {"token": token, "started_at": _instant()})
        result = action()
        status = getattr(result, "status", None)
        journaled = persist(result) is not False if persist is not None else False
        requires_journal = status is not None and status != "HOLD"
        if (
            status != "SUBMISSION_UNCONFIRMED"
            and (not requires_journal or journaled)
            and (type(result) is not int or result == 0)
        ):
            self.clear_mutation(token)
        return result

    def close(self):
        with self.operation, self.metadata_guard:
            if not self.stream.closed:
                try:
                    self.path.unlink(missing_ok=True)
                except OSError:
                    _LOG.warning("session_lock_metadata_cleanup_failed")
                finally:
                    self.stream.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def bound_account():
    return _WRITER_ACCOUNT.get()


def acquire_session(root, account, mode):
    if mode not in _MODES:
        raise ValueError("invalid_session_mode")
    path = session_metadata_path(root, account)
    stream = _open_guard(path.with_suffix(".guard"))
    try:
        previous = _metadata(path)
        if previous and not process_alive(previous["pid"]):
            _LOG.warning("stale_session_lock_recovered pid=%s", previous["pid"])
        # Native ownership is authoritative after crashes and PID reuse.
        return SessionLease(path, account, mode, stream)
    except BaseException:
        stream.close()
        raise


def inspect_session_state(root, account):
    path = session_metadata_path(root, account)
    try:
        with file_guard(path.with_suffix(".guard"), wait=0):
            try:
                return None, _mutation_token(path.with_suffix(".pending"))
            except ReconciliationRequired:
                return None, "unavailable"
    except SessionBusy:
        return _metadata(path) or {"pid": None, "mode": "unknown"}, None


def inspect_session(root, account):
    return inspect_session_state(root, account)[0]


class ProfileValidationError(ValueError):
    def __init__(self, reason="invalid_autonomous_profile"):
        super().__init__(reason)


PROFILE_SCHEMA_VERSION = 2

_PROFILE_INTS = {
    "max_position_cap": (1, 25), "share_position_cap": (1, 1000), "max_open_option_tranches": (1, 3),
    "max_tranches": (1, 2), "opening_option_cooldown_minutes": (0, 10),
    "max_daily_stop_losses": (1, 5),
}
_PROFILE_RATES = {
    "per_proposal_max_loss": (Decimal(".01"), MAX_PROPOSAL_LOSS), "daily_loss_halt": (Decimal(".01"), MAX_DAILY_LOSS),
    "per_proposal_equity_pct": (Decimal(".01"), 100), "daily_loss_equity_pct": (Decimal(".01"), 100),
    "option_take_profit_pct": (Decimal(".01"), 100), "option_stop_loss_pct": (Decimal(".01"), 100),
    "option_trailing_activate_pct": (Decimal(".01"), 100), "option_trailing_drawdown_pct": (Decimal(".01"), 100),
    "take_profit_pct": (Decimal(".5"), 5), "trailing_stop_pct": (Decimal(".2"), 2),
}
_PROFILE_FLAGS = ("allow_short", "auto_flatten_eod", "require_profit_first_trend", "enable_auto_tuning")


@dataclass(frozen=True)
class StrategyProfile:
    strategy: StrategyConfig
    instrument_mode: str
    allow_short: bool
    execution_style: str
    risk_sizing_mode: str
    per_proposal_max_loss: Decimal
    daily_loss_halt: Decimal
    per_proposal_equity_pct: Decimal
    daily_loss_equity_pct: Decimal
    max_position_cap: int
    share_position_cap: int
    max_open_option_tranches: int
    max_tranches: int
    take_profit_pct: Decimal
    trailing_stop_pct: Decimal
    option_take_profit_pct: Decimal
    option_stop_loss_pct: Decimal
    option_trailing_activate_pct: Decimal
    option_trailing_drawdown_pct: Decimal
    max_daily_stop_losses: int | None
    opening_option_cooldown_minutes: int
    auto_flatten_eod: bool
    require_profit_first_trend: bool
    enable_auto_tuning: bool

    def __post_init__(self):
        if (
            not isinstance(self.strategy, StrategyConfig)
            or self.instrument_mode not in ("options_only", "options_with_sh", "shares_only")
            or self.execution_style not in EXECUTION_MODES or self.risk_sizing_mode not in RISK_MODES
            or any(type(getattr(self, name)) is not bool for name in _PROFILE_FLAGS)
            or type(self.strategy.allow_short) is not bool
            or type(self.strategy.exit_threshold) is not int
            or not 0 < self.strategy.exit_threshold < 100
            or (self.strategy.param_2 is not None and type(self.strategy.param_2) is not int)
        ):
            raise ProfileValidationError()
        for name, (minimum, maximum) in _PROFILE_INTS.items():
            value = getattr(self, name)
            if name == "max_daily_stop_losses" and value is None:
                continue  # Explicit account-tier default.
            if type(value) is not int or not minimum <= value <= maximum:
                raise ProfileValidationError()
        for name, (minimum, maximum) in _PROFILE_RATES.items():
            value = positive_decimal(getattr(self, name))
            if value is None or not minimum <= value <= maximum:
                raise ProfileValidationError()
            object.__setattr__(self, name, value)

    @classmethod
    def from_config(cls, strategy, config):
        values = {
            name: getattr(config, name)
            for name in cls.__dataclass_fields__ if name not in {"strategy", "per_proposal_max_loss"}
        }
        return cls(strategy=strategy, per_proposal_max_loss=config.maximum_allowed_loss, **values)

    def config_settings(self):
        values = {name: getattr(self, name) for name in self.__dataclass_fields__ if name != "per_proposal_max_loss"}
        return {**values, "maximum_allowed_loss": self.per_proposal_max_loss,
                "signal_mode": self.strategy.base_rule_type, "risk_policy_version": PROFILE_SCHEMA_VERSION}

    def effective_settings(self, budgets):
        settings = {
            **self.sanitized_settings(), "execution_style": budgets.execution_style,
            "per_proposal_max_loss": str(budgets.per_proposal_max_loss), "daily_loss_halt": str(budgets.daily_loss_halt),
        }
        active = budgets.execution_style == "active_scalp"
        if self.max_daily_stop_losses is None:
            settings["max_daily_stop_losses"] = 3 if active else 1
        overrides = list(budgets.active_overrides)
        if active:
            settings.update(take_profit_pct="0.50", trailing_stop_pct="0.15")
            overrides.append("active_share_exit_defaults")
        return settings, overrides

    def sanitized_settings(self):
        payload = _encode_profile(self)
        payload["strategy"] = {key: value for key, value in payload["strategy"].items()
                               if key not in {"strategy_name", "custom_ai_instructions"}}
        payload["strategy"]["ai_thesis_configured"] = bool(self.strategy.custom_ai_instructions)
        return payload


def _encode_profile(profile):
    return {name: str(value) if isinstance(value, Decimal) else value for name, value in asdict(profile).items()}


def _decode_profile(row):
    try:
        if not isinstance(row, dict) or set(row) != set(StrategyProfile.__dataclass_fields__):
            raise ProfileValidationError("autonomous_profile_incomplete")
        strategy = row["strategy"]
        if not isinstance(strategy, dict) or set(strategy) != set(StrategyConfig.__dataclass_fields__):
            raise ProfileValidationError("autonomous_profile_incomplete")
        return StrategyProfile(**{**row, "strategy": StrategyConfig(**strategy)})
    except ProfileValidationError:
        raise
    except (TypeError, ValueError, AttributeError) as error:
        raise ProfileValidationError() from error


def _profile_object(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ProfileValidationError()
    return data


def _read_profile_file(path):
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError as error:
        raise ProfileValidationError() from error
    try:
        data = json.loads(raw, object_pairs_hook=_profile_object)
        if (not isinstance(data, dict) or set(data) != {"version", "accounts"}
                or type(data["version"]) is not int or data["version"] not in (1, PROFILE_SCHEMA_VERSION)
                or not isinstance(data["accounts"], dict)):
            raise ProfileValidationError()
        for key in data["accounts"]:
            _account_key(key)
        return data
    except (ValueError, TypeError) as error:
        raise ProfileValidationError() from error


def load_profile(root, account):
    try:
        account = _account_key(account)
    except ValueError as error:
        raise ProfileValidationError("autonomous_profile_account_mismatch") from error
    data = _read_profile_file(root / "config" / "active_strategy.json")
    if data is None:
        raise ProfileValidationError("autonomous_profile_missing")
    if data["version"] != PROFILE_SCHEMA_VERSION:
        raise ProfileValidationError("autonomous_profile_upgrade_required")
    if account not in data["accounts"]:
        raise ProfileValidationError("autonomous_profile_account_mismatch")
    return _decode_profile(data["accounts"][account])


def save_profile(root, account, profile):
    if not isinstance(profile, StrategyProfile):
        raise ProfileValidationError()
    account = _account_key(account)
    path = root / "config" / "active_strategy.json"
    with file_guard(path.with_suffix(".guard")):
        data = _read_profile_file(path)
        profiles = {} if data is None else data["accounts"]
        if data is not None and data["version"] == 1:
            # An explicit operator save starts v2. Keep the prior file private and intact for other operators.
            _atomic_json(root / "logs" / f".active_strategy_v1.{uuid4().hex}.json", data)
            profiles = {}
        profiles[account] = _encode_profile(profile)
        _atomic_json(path, {"version": PROFILE_SCHEMA_VERSION, "accounts": profiles})
