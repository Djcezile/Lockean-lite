"""Same-host paper session leases and account-scoped autonomous profiles."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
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


@dataclass(frozen=True)
class StrategyProfile:
    strategy: StrategyConfig
    instrument_mode: str
    allow_short: bool

    def __post_init__(self):
        if (
            not isinstance(self.strategy, StrategyConfig)
            or self.instrument_mode not in {"options_only", "options_with_sh", "shares_only"}
            or type(self.allow_short) is not bool
            or type(self.strategy.allow_short) is not bool
            or type(self.strategy.exit_threshold) is not int
            or not 0 < self.strategy.exit_threshold < 100
            or (self.strategy.param_2 is not None and type(self.strategy.param_2) is not int)
        ):
            raise ValueError("invalid_autonomous_profile")


def _decode_profile(row):
    if not isinstance(row, dict) or set(row) != {"strategy", "instrument_mode", "allow_short"}:
        raise ValueError("invalid_autonomous_profile")
    strategy = row["strategy"]
    if not isinstance(strategy, dict) or set(strategy) != set(StrategyConfig.__dataclass_fields__):
        raise ValueError("invalid_autonomous_profile")
    return StrategyProfile(StrategyConfig(**strategy), row["instrument_mode"], row["allow_short"])


def _profile_object(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("invalid_autonomous_profile")
    return data


def _load_profiles(path):
    try:
        try:
            raw = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {}
        data = json.loads(raw, object_pairs_hook=_profile_object)
        if (not isinstance(data, dict) or set(data) != {"version", "accounts"}
                or type(data["version"]) is not int or data["version"] != 1
                or not isinstance(data["accounts"], dict)):
            raise ValueError("invalid_autonomous_profile")
        return {_account_key(key): _decode_profile(row) for key, row in data["accounts"].items()}
    except (OSError, ValueError, TypeError, AttributeError) as error:
        raise ValueError("invalid_autonomous_profile") from error


def load_profile(root, account):
    return _load_profiles(root / "config" / "active_strategy.json").get(_account_key(account))


def save_profile(root, account, profile):
    if not isinstance(profile, StrategyProfile):
        raise ValueError("invalid_autonomous_profile")
    path = root / "config" / "active_strategy.json"
    with file_guard(path.with_suffix(".guard")):
        profiles = _load_profiles(path)
        profiles[_account_key(account)] = profile
        _atomic_json(path, {"version": 1, "accounts": {key: asdict(value) for key, value in profiles.items()}})
