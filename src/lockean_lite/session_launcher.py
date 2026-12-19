import argparse
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
import os
import re
import subprocess
import sys
from time import sleep
from typing import Callable, TextIO
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from lockean_lite import autonomous_session
from lockean_lite.alpaca_client_factory import create_paper_trading_client
from lockean_lite.alpaca_credentials import load_alpaca_credentials_from_environment
from lockean_lite.beta_session import (
    BetaSessionConfig, configure_beta_alpaca_timeouts, monitor_beta_share_exits, run_single_beta_cycle,
)
from lockean_lite.session_sync import SessionBusy, acquire_session, load_profile, runtime_root
from lockean_lite.trade_journal import (
    TradeJournal, authorized_share_close_hashes, broker_journal_events, completed_trades, journal_id, unconfirmed_submission,
)
from lockean_lite.safe_error_reporting import safe_exception_reason


_GIT_COMMIT_PATTERN = re.compile(r"^[0-9a-f]{40}$")


@dataclass(frozen=True)
class SourceState:
    git_commit: str
    worktree: str


def read_source_state(repo_root: Path) -> SourceState:
    """Read source provenance without ever rendering Git error output."""
    try:
        commit_result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=repo_root,
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
        commit = commit_result.stdout.strip().lower()
        if _GIT_COMMIT_PATTERN.fullmatch(commit) is None:
            raise ValueError("git_commit_invalid")

        status_result = subprocess.run(
            [
                "git",
                "status",
                "--porcelain",
            ],
            cwd=repo_root,
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
        worktree = "dirty" if status_result.stdout.strip() else "clean"
        return SourceState(git_commit=commit, worktree=worktree)
    except Exception:
        return SourceState(git_commit="unavailable", worktree="unavailable")


class _TeeTextIO:
    def __init__(self, *streams: TextIO):
        self._streams = streams

    def write(self, text: str) -> int:
        for stream in self._streams:
            stream.write(text)
        return len(text)

    def flush(self) -> None:
        for stream in self._streams:
            stream.flush()


def build_session_log_path(
    *,
    repo_root: Path,
    day_number: int,
    now: datetime,
) -> Path:
    if day_number <= 0:
        raise ValueError("day_number_must_be_positive")

    timestamp = now.strftime("%Y%m%d_%H%M%S")
    return (
        Path(repo_root)
        / "logs"
        / f"lockean_lite_DAY{day_number}_{timestamp}.log"
    )


def build_approved_session_arguments(
    *,
    completed_through: date,
    expiration: date,
) -> list[str]:
    return [
        "--completed-through",
        completed_through.isoformat(),
        "--expiration",
        expiration.isoformat(),
        "--interval-seconds",
        "900",
        "--risk-check-interval-seconds",
        "30",
        "--entry-cooldown-seconds",
        "1800",
        "--maximum-open-spreads",
        "1",
        "--maximum-same-structure-units",
        "1",
        "--maximum-allowed-loss",
        "150",
        "--maximum-daily-loss",
        "150",
        "--take-profit-percent",
        "30",
        "--stop-loss-percent",
        "20",
        "--take-profit-price-concession",
        "0.02",
        "--exit-order-timeout-seconds",
        "240",
        "--entry-order-timeout-seconds",
        "240",
        "--eod-entry-cutoff-minutes",
        "30",
        "--loss-loop-direction-cooldown-seconds",
        "3600",
        "--maximum-session-stop-loss-fills",
        "1",
        "--activity-mode",
        "profit_first",
    ]


def _profile_event(config, report, now, session_id, git_commit):
    order_id = report.paper_order_id
    close_hashes = (
        [journal_id(value.strip()) for value in order_id.split(",") if value.strip()]
        if order_id and report.reason == "paper_share_close_submitted" and report.authority_status == "AUTHORIZED"
        else []
    )
    return {
        "kind": "decision", "event_id": uuid4().hex, "at": now.isoformat(),
        "source": "cli", "session_id": session_id, "git_commit": git_commit,
        "strategy": config.strategy.strategy_name if config.strategy else config.signal_mode,
        "strategy_key": None, "status": report.status, "reason": report.reason,
        "order": journal_id(order_id) if order_id else None, "option_entry": report.status == "SUBMITTED" and not report.share_symbol,
        "share_symbol": report.share_symbol, "share_quantity": report.share_quantity,
        "share_close_order_hashes": close_hashes, "authority": report.authority_status,
        "authority_rules": list(report.authority_rules_evaluated),
        "receipt_fingerprint": report.receipt_fingerprint, "regime": report.regime,
        "proposal": getattr(report, "proposal", None), "decision": report.ai_decision, "explanation": report.message,
    }


def _sync_profile_journal(journal, client, account, pending):
    try:
        journal.append(account, pending)
        pending.clear()
        records = journal.read(account)
        revisions = broker_journal_events(client, records)
        journal.append(account, revisions)
        return [*records, *revisions]
    except Exception as error:
        print(f"PROFILE JOURNAL: entries paused | {safe_exception_reason(error)}")
        return None


def run_profile_tick(config, client, journal, account, now, *, cycle=None, session_id=None, git_commit=None,
                     pending=None, **cycle_args):
    if cycle is None:
        cycle = run_single_beta_cycle
    report = cycle(config, **cycle_args)
    event = _profile_event(config, report, now, session_id, git_commit)
    if pending is None:
        journal.append(account, [event])
        journal.append(account, broker_journal_events(client, journal.read(account)))
    else:
        pending.append(event)
    return report


def run_adaptive_session(client, creds, profile, journal, account, completed_through, git_commit, *, lease=None):
    """Use the beta entry and protection paths under the launcher writer lease."""
    config = BetaSessionConfig(
        alpaca_key=creds.api_key, alpaca_secret=creds.secret_key,
        openai_key=os.environ.get("OPENAI_API_KEY", ""),
        strategy=profile.strategy, signal_mode=profile.strategy.base_rule_type,
        instrument_mode=profile.instrument_mode, allow_short=profile.allow_short,
        max_position_cap=1, max_open_option_tranches=1, share_position_cap=1, max_tranches=1,
        maximum_allowed_loss=Decimal(150), daily_loss_halt=Decimal(150),
        max_daily_stop_losses=1, execution_style="pdt_swing",
        option_take_profit_pct=Decimal(30), option_stop_loss_pct=Decimal(20),
        post_exit_cooldown_seconds=1800, stale_entry_cancel_seconds=240,
    )
    session_id = uuid4().hex
    share_state, option_state = {}, {}
    next_cycle = None
    session_date = None
    outcomes = {}
    pending = []
    market_timezone = ZoneInfo("America/New_York")

    def evaluate(cfg, **kwargs):
        if lease is None:
            return run_single_beta_cycle(cfg, **kwargs)
        return lease.run_mutation(lambda: run_single_beta_cycle(cfg, **kwargs))

    while True:
        try:
            clock = client.get_clock()
            now = clock.timestamp.astimezone(market_timezone) if clock.timestamp.utcoffset() is not None else None
            if now is None or clock.next_close.utcoffset() is None:
                raise ValueError("invalid_market_clock")
        except Exception as error:
            print(f"PROFILE CLOCK: entries paused | {safe_exception_reason(error)}")
            sleep(30)
            continue
        if not clock.is_open:
            if session_date is not None:
                print("MARKET CLOSED: autonomous session complete")
                break
            next_open = getattr(clock, "next_open", None)
            if not isinstance(next_open, datetime) or next_open.utcoffset() is None or next_open.astimezone(market_timezone).date() != now.date():
                print("SESSION START BLOCKED: market_closed")
                return 2
            sleep(30)
            continue
        if session_date is not None and now.date() != session_date:
            print("SESSION RUN RESULT: ABORTED | market_date_changed")
            return 1
        session_date = now.date()
        records = _sync_profile_journal(journal, client, account, pending)
        if records is not None:
            if unconfirmed_submission(records):
                print("SESSION PAUSED: reconcile the previous unconfirmed paper submission before restarting.")
                return 2
            config = replace(config, share_close_account=account,
                             share_close_order_hashes=authorized_share_close_hashes(records))
        remaining = clock.next_close - now
        common = dict(profit_state=share_state, option_profit_state=option_state)
        if remaining <= timedelta(minutes=5):
            report = run_profile_tick(config, client, journal, account, now, eod_only=True, cycle=evaluate,
                                      session_id=session_id, git_commit=git_commit, pending=pending, **common)
        elif records is not None and remaining > timedelta(minutes=30) and (next_cycle is None or now >= next_cycle):
            report = run_profile_tick(config, client, journal, account, now, completed_through=completed_through,
                                      monitor_share_exits=True, cycle=evaluate, session_id=session_id, git_commit=git_commit,
                                      pending=pending, **common)
            interval = 1800 if report.status == "SUBMITTED" else 900
            next_cycle = now + timedelta(seconds=interval)
        else:
            def monitor():
                return monitor_beta_share_exits(config, share_state, option_profit_state=option_state)
            report = lease.run_mutation(monitor) if lease is not None else monitor()
            if report:
                pending.append(_profile_event(config, report, now, session_id, git_commit))
        if report:
            outcomes[report.status] = outcomes.get(report.status, 0) + 1
            print(f"PROFILE CYCLE: {report.status} | {report.reason}")
            if report.status == "SUBMISSION_UNCONFIRMED":
                _sync_profile_journal(journal, client, account, pending)
                print("SESSION PAUSED: reconcile the previous unconfirmed paper submission before restarting.")
                return 2
        if pending:
            _sync_profile_journal(journal, client, account, pending)
        sleep(30)
    records = _sync_profile_journal(journal, client, account, pending)
    if records is None:
        return 1
    trades = [row for row in completed_trades(records) if row.get("session_id") == session_id]
    pnl = sum((Decimal(row["net_pnl"]) for row in trades if row.get("net_pnl") is not None), Decimal(0))
    journal.append(account, [{
        "kind": "session", "event_id": session_id, "at": now.isoformat(), "source": "cli",
        "session_id": session_id, "strategy": profile.strategy.strategy_name, "outcomes": outcomes,
        "net_pnl": str(pnl), "confirmed_closed_trades": len(trades), "git_commit": git_commit,
    }])
    print(f"PROFILE SCORECARD: {len(trades)} confirmed closed trades | realized P&L before fees {pnl}")
    return 0


def _run_account_session(repo_root, arguments, mode, completed_through, source_state):
    creds = load_alpaca_credentials_from_environment()
    root = runtime_root(repo_root)
    client = create_paper_trading_client(creds.api_key, creds.secret_key, base_url=creds.base_url)
    try:
        configure_beta_alpaca_timeouts(client)
        account_id = client.get_account().id
        if not isinstance(account_id, (str, UUID)) or not account_id:
            raise ValueError("account_identity_unavailable")
        account = journal_id(account_id)
        try:
            lease = acquire_session(root, account, "cli")
        except SessionBusy:
            print("SESSION START BLOCKED: concurrent_session_active")
            return 2
        with lease, lease.bound(), lease.keep_heartbeat():
            journal = TradeJournal(Path(os.environ.get("LOCKEAN_JOURNAL_PATH") or root / "data" / "session_journal.jsonl"),
                                   os.environ.get("LOCKEAN_JOURNAL_DATABASE_URL", ""))
            if lease.mutation_token() is not None or unconfirmed_submission(journal.read(account)):
                print("SESSION START BLOCKED: previous_paper_submission_unconfirmed")
                return 2
            if mode == "profit_first":
                return lease.run_mutation(lambda: autonomous_session.main(arguments))
            try:
                profile = load_profile(root, account)
            except ValueError:
                print("SESSION START BLOCKED: invalid_autonomous_profile")
                return 2
            if profile is None:
                if mode == "profile":
                    print("SESSION START BLOCKED: autonomous_profile_missing")
                    return 2
                return lease.run_mutation(lambda: autonomous_session.main(arguments))
            return run_adaptive_session(
                client, creds, profile, journal, account, completed_through, source_state.git_commit, lease=lease,
            )
    finally:
        client._session.close()


def run_logged_session(
    *,
    repo_root: Path,
    day_number: int,
    completed_through: date,
    expiration: date,
    now: datetime,
    session_main: Callable[[list[str]], int] | None = None,
    mode: str | None = None,
    console: TextIO | None = None,
    approved_commit: str | None = None,
    source_state_provider: Callable[[Path], SourceState] = read_source_state,
) -> tuple[int, Path]:
    if console is None:
        console = sys.stdout

    log_path = build_session_log_path(
        repo_root=repo_root,
        day_number=day_number,
        now=now,
    )
    log_path.parent.mkdir(parents=True, exist_ok=True)
    arguments = build_approved_session_arguments(
        completed_through=completed_through,
        expiration=expiration,
    )
    source_state = source_state_provider(Path(repo_root))

    with log_path.open("w", encoding="utf-8", buffering=1) as log_file:
        tee = _TeeTextIO(console, log_file)
        print(f"SESSION LOG FILE: {log_path}", file=tee)
        print(f"SESSION RUN STARTED AT: {now.isoformat()}", file=tee)
        print(
            "SESSION RUN PARAMETERS: "
            f"day={day_number} | "
            f"completed_through={completed_through.isoformat()} | "
            f"expiration={expiration.isoformat()}",
            file=tee,
        )
        print(
            "SESSION SOURCE: "
            f"git_commit={source_state.git_commit} | "
            f"worktree={source_state.worktree}",
            file=tee,
        )
        if approved_commit is not None and (
            _GIT_COMMIT_PATTERN.fullmatch(approved_commit) is None
            or source_state.git_commit != approved_commit
            or source_state.worktree != "clean"
        ):
            print(
                "SESSION RUN RESULT: BLOCKED | "
                "reason=source_revision_unapproved",
                file=tee,
            )
            return 2, log_path
        with redirect_stdout(tee), redirect_stderr(tee):
            try:
                exit_code = (session_main(arguments) if session_main is not None else
                             _run_account_session(Path(repo_root), arguments, mode, completed_through, source_state))
            except KeyboardInterrupt:
                print(
                    "SESSION RUN RESULT: INTERRUPTED | "
                    "KeyboardInterrupt | operator_interrupt"
                )
                exit_code = 130
            except Exception as error:
                print(
                    "SESSION RUN RESULT: ABORTED | "
                    f"{type(error).__name__} | "
                    f"{safe_exception_reason(error)}"
                )
                exit_code = 1
            else:
                result = "COMPLETE" if exit_code == 0 else "FAILED"
                print(
                    f"SESSION RUN RESULT: {result} | exit_code={exit_code}"
                )

    return exit_code, log_path


def _positive_day_number(value: str) -> int:
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("day number must be positive")
    return number


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Run the approved Lockean Lite paper session and store a complete "
            "terminal log under the repository logs directory."
        )
    )
    parser.add_argument("--day-number", required=True, type=_positive_day_number)
    parser.add_argument(
        "--completed-through",
        required=True,
        type=date.fromisoformat,
    )
    parser.add_argument(
        "--approved-commit",
        default=None,
        help=(
            "Exact reviewed Git commit required by unattended automation. "
            "A mismatch or tracked worktree change fails closed."
        ),
    )
    parser.add_argument(
        "--expiration",
        required=True,
        type=date.fromisoformat,
    )
    parser.add_argument("--mode", choices=("profit_first", "profile"), default=None,
                        help="Use the fixed profit-first policy or require a saved autonomous profile.")
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parents[2]
    exit_code, _ = run_logged_session(
        repo_root=repo_root,
        day_number=args.day_number,
        completed_through=args.completed_through,
        expiration=args.expiration,
        now=datetime.now().astimezone(),
        approved_commit=args.approved_commit,
        mode=args.mode,
    )
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
