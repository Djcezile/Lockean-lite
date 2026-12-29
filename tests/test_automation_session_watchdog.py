from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from lockean_lite.automation.notification import AlertEvent
from lockean_lite.automation.session_watchdog import (
    AlertLedger,
    SessionEvidence,
    dispatch_new_alerts,
    evaluate_session_health,
)


EASTERN = ZoneInfo("America/New_York")
MARKET_DATE = date(2026, 10, 12)
MARKET_OPEN = datetime(2026, 10, 12, 9, 30, tzinfo=EASTERN)
MARKET_CLOSE = datetime(2026, 10, 12, 16, 0, tzinfo=EASTERN)


def _evaluate(*, now, evidence, timeout_seconds=180):
    return evaluate_session_health(
        now=now,
        market_date=MARKET_DATE,
        market_open=MARKET_OPEN,
        market_close=MARKET_CLOSE,
        evidence=evidence,
        heartbeat_timeout=timedelta(seconds=timeout_seconds),
        completion_grace=timedelta(minutes=15),
    )


def test_watchdog_alerts_when_task_never_starts():
    alerts = _evaluate(
        now=datetime(2026, 10, 12, 9, 26, tzinfo=EASTERN),
        evidence=SessionEvidence(),
    )
    assert [alert.code for alert in alerts] == ["task_not_started"]


def test_watchdog_classifies_planner_and_startup_failures():
    alerts = _evaluate(
        now=datetime(2026, 10, 12, 9, 26, tzinfo=EASTERN),
        evidence=SessionEvidence(
            scheduler_audit=(
                "PLANNER FAILURE: reason=broker_or_planner_unavailable\n"
                "BLOCKED: broker_planning | inspect local logs\n"
            ),
        ),
    )
    assert {alert.code for alert in alerts} == {
        "planner_failure",
        "startup_blocked",
        "task_not_started",
    }


def test_watchdog_detects_stale_heartbeat_without_parsing_account_values():
    evidence = SessionEvidence(
        started=True,
        session_log=(
            "SESSION HEARTBEAT: iteration=1 | "
            "observed_at=2026-10-12T13:30:00+00:00\n"
        ),
    )

    alerts = _evaluate(
        now=datetime(2026, 10, 12, 9, 34, tzinfo=EASTERN),
        evidence=evidence,
    )
    assert [alert.code for alert in alerts] == ["heartbeat_stale"]


def test_watchdog_reports_nonzero_runner_and_unexpected_terminal():
    evidence = SessionEvidence(
        started=True,
        scheduler_audit="RUNNER_EXIT_CODE: 1\n",
        session_log="SESSION RUN RESULT: ABORTED | RuntimeError | unexpected_error\n",
    )

    alerts = _evaluate(
        now=datetime(2026, 10, 12, 11, 0, tzinfo=EASTERN),
        evidence=evidence,
    )
    assert {alert.code for alert in alerts} == {
        "runner_nonzero",
        "unexpected_terminal",
    }


def test_watchdog_alerts_on_source_revision_mismatch():
    alerts = _evaluate(
        now=datetime(2026, 10, 12, 9, 26, tzinfo=EASTERN),
        evidence=SessionEvidence(
            started=True,
            scheduler_audit="WATCHDOG SOURCE MISMATCH\n",
            session_log=(
                "SESSION HEARTBEAT: iteration=1 | "
                "observed_at=2026-10-12T13:25:30+00:00\n"
            ),
        ),
    )
    assert [alert.code for alert in alerts] == [
        "source_revision_mismatch"
    ]


def test_watchdog_requires_canonical_completion_record_after_early_close():
    early_close = datetime(2026, 11, 27, 13, 0, tzinfo=EASTERN)
    alerts = evaluate_session_health(
        now=datetime(2026, 11, 27, 13, 16, tzinfo=EASTERN),
        market_date=date(2026, 11, 27),
        market_open=datetime(2026, 11, 27, 9, 30, tzinfo=EASTERN),
        market_close=early_close,
        evidence=SessionEvidence(
            started=True,
            session_log=(
                "MARKET CLOSED: autonomous session complete\n"
                "SESSION RUN RESULT: COMPLETE | exit_code=0\n"
            ),
            completed_record=False,
        ),
        heartbeat_timeout=timedelta(minutes=3),
        completion_grace=timedelta(minutes=15),
    )

    assert [alert.code for alert in alerts] == ["completion_record_missing"]


def test_watchdog_is_quiet_for_complete_reconciled_session():
    alerts = _evaluate(
        now=datetime(2026, 10, 12, 16, 16, tzinfo=EASTERN),
        evidence=SessionEvidence(
            started=True,
            scheduler_audit="RUNNER_EXIT_CODE: 0\n",
            session_log=(
                "MARKET CLOSED: autonomous session complete\n"
                "SESSION RUN RESULT: COMPLETE | exit_code=0\n"
            ),
            completed_record=True,
        ),
    )
    assert alerts == ()


def test_alert_delivery_is_idempotent_and_failed_delivery_is_retried(tmp_path):
    ledger = AlertLedger(tmp_path / "alert-ledger.json")
    alert = AlertEvent("heartbeat_stale", "Heartbeat stopped.")
    calls = []

    dispatch_new_alerts(
        (alert,),
        market_date=MARKET_DATE,
        ledger=ledger,
        sender=lambda event, market_date: calls.append((event.code, market_date)),
    )
    dispatch_new_alerts(
        (alert,),
        market_date=MARKET_DATE,
        ledger=ledger,
        sender=lambda event, market_date: calls.append((event.code, market_date)),
    )

    assert calls == [("heartbeat_stale", MARKET_DATE)]

    failed = AlertEvent("runner_nonzero", "Runner failed.")

    def fail(_event, _market_date):
        raise RuntimeError("delivery unavailable")

    try:
        dispatch_new_alerts(
            (failed,),
            market_date=MARKET_DATE,
            ledger=ledger,
            sender=fail,
        )
    except RuntimeError:
        pass

    retry_calls = []
    dispatch_new_alerts(
        (failed,),
        market_date=MARKET_DATE,
        ledger=ledger,
        sender=lambda event, _: retry_calls.append(event.code),
    )
    assert retry_calls == ["runner_nonzero"]

def test_watchdog_audits_without_notification_transport(monkeypatch, tmp_path):
    import sys
    from importlib.util import module_from_spec, spec_from_file_location
    from lockean_lite.automation import session_watchdog

    monkeypatch.setitem(sys.modules, "lockean_lite.automation.notification", None)
    monkeypatch.delenv("LOCKEAN_NOTIFICATION_WEBHOOK", raising=False)
    spec = spec_from_file_location("isolated_watchdog", session_watchdog.__file__)
    watchdog = module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, watchdog)
    spec.loader.exec_module(watchdog)
    now = datetime.now(EASTERN)
    monkeypatch.setattr(watchdog, "retry_broker_market_session", lambda _: {
        "status": "OPEN",
        "market_open": (now - timedelta(hours=1)).isoformat(),
        "market_close": (now + timedelta(hours=1)).isoformat(),
    })
    assert watchdog.main([
        "--once", "--repo-root", str(tmp_path), "--automation-root", str(tmp_path)
    ]) == 0
    audit = next((tmp_path / "logs").glob("watchdog_*.log")).read_text()
    assert "ALERT DETECTED: task_not_started" in audit
    assert "ALERT DELIVERY FAILED" not in audit

@pytest.mark.parametrize("complete", [False, True], ids=["healthy-heartbeat", "successful-exit"])
def test_watchdog_delivers_unresolved_protective_alert_independently_of_lifecycle(tmp_path, complete):
    from lockean_lite.automation.notification import build_notification_payload

    now = MARKET_CLOSE + timedelta(minutes=16) if complete else MARKET_OPEN + timedelta(minutes=10)
    secret = "synthetic-secret-never-include-in-alert"
    log = (
        f"SESSION HEARTBEAT: iteration=4 | observed_at={now.isoformat()}\n"
        "PROFILE CYCLE: HOLD | spread_exit_escalation_required\n"
        f"{secret}\n"
        "PROFILE CYCLE: HOLD | spread_close_pending\n"
    )
    if complete:
        log += "MARKET CLOSED: autonomous session complete\nSESSION RUN RESULT: COMPLETE | exit_code=0\n"
    evidence = SessionEvidence(started=True, session_log=log, completed_record=complete)
    alerts = _evaluate(now=now, evidence=evidence)
    expected = "protective_exit_unresolved_at_completion" if complete else "protective_exit_unresolved"
    assert [alert.code for alert in alerts] == [expected]
    assert ("ended" in alerts[0].message.lower()) is complete
    delivered = []
    for _ in range(2):
        dispatch_new_alerts(
            alerts, market_date=MARKET_DATE, ledger=AlertLedger(tmp_path / "ledger.json"),
            sender=lambda event, day: delivered.append(build_notification_payload(event, market_date=day.isoformat())),
        )
    assert len(delivered) == 1
    assert secret not in repr(delivered)
    assert "Alpaca Paper" in repr(delivered)


def test_watchdog_resolution_is_explicit_and_ordered():
    now = MARKET_OPEN + timedelta(minutes=10)
    heartbeat = f"SESSION HEARTBEAT: iteration=4 | observed_at={now.isoformat()}\n"
    escalation = "PROFILE CYCLE: HOLD | spread_exit_escalation_required\n"
    resolution = "PROFILE PROTECTIVE EXIT: RECONCILED FLAT\n"
    assert _evaluate(now=now, evidence=SessionEvidence(started=True, session_log=heartbeat + escalation + resolution)) == ()
    repeated = heartbeat + escalation + resolution + escalation
    assert [event.code for event in _evaluate(now=now, evidence=SessionEvidence(started=True, session_log=repeated))] == [
        "protective_exit_unresolved",
    ]

@pytest.mark.parametrize("flat_verified", [False, True])
def test_profile_launcher_logs_resolution_only_after_broker_flat_verification(monkeypatch, tmp_path, capsys, flat_verified):
    from types import SimpleNamespace
    from unittest.mock import Mock

    from lockean_lite import session_launcher
    from lockean_lite.beta_session import BetaSessionConfig
    from lockean_lite.backtest_runner import resolve_strategy
    from lockean_lite.decision_report import BetaCycleReport
    from lockean_lite.session_sync import StrategyProfile
    from lockean_lite.trade_journal import TradeJournal, journal_id

    client = Mock()
    client.get_orders.return_value = []
    client.get_account.return_value.equity = "100000"
    client.get_clock.side_effect = [
        SimpleNamespace(is_open=True, timestamp=MARKET_CLOSE-timedelta(minutes=5), next_close=MARKET_CLOSE),
        SimpleNamespace(is_open=True, timestamp=MARKET_CLOSE-timedelta(minutes=4), next_close=MARKET_CLOSE),
        SimpleNamespace(is_open=False, timestamp=MARKET_CLOSE, next_close=MARKET_CLOSE),
    ]
    monkeypatch.setattr(session_launcher, "sleep", Mock())
    checks = []

    def cycle(config, **_kwargs):
        checks.append(config.protective_flat_observer)
        if len(checks) == 1:
            return BetaCycleReport("HOLD", "spread_exit_escalation_required", "Synthetic outage")
        if flat_verified:
            config.protective_flat_observer()
        return BetaCycleReport("HOLD", "test_followup", "Synthetic follow-up")

    monkeypatch.setattr(session_launcher, "run_single_beta_cycle", cycle)
    profile = StrategyProfile.from_config(resolve_strategy("auto_regime"), BetaSessionConfig())
    journal = TradeJournal(tmp_path / "journal.jsonl")
    credentials = SimpleNamespace(api_key="fake-paper-key", secret_key="fake-paper-secret")
    assert session_launcher.run_adaptive_session(
        client, credentials, profile, journal, journal_id("fake-paper"), MARKET_DATE, None,
    ) == 0
    log = capsys.readouterr().out
    assert len(checks) == 2 and all(callable(check) for check in checks)
    assert ("PROFILE PROTECTIVE EXIT: RECONCILED FLAT" in log) is flat_verified
    assert "fake-paper-secret" not in log



def test_watchdog_preserves_unresolved_alert_across_runner_restart(tmp_path):
    from lockean_lite.automation.session_watchdog import discover_session_evidence

    logs = tmp_path / "logs"
    logs.mkdir()
    state = tmp_path / "state"
    state.mkdir()
    for marker in ("started", "completed"):
        (state / f"{marker}_{MARKET_DATE.isoformat()}.json").write_text("{}")
    # Day numbers sort differently as strings. Use launch timestamps.
    (logs / "lockean_lite_DAY9_20261012_094000.log").write_text(
        "PROFILE CYCLE: HOLD | spread_exit_escalation_required\n"
    )
    latest = logs / "lockean_lite_DAY10_20261012_110000.log"
    done = "MARKET CLOSED: autonomous session complete\nSESSION RUN RESULT: COMPLETE | exit_code=0\n"
    latest.write_text("PROFILE CYCLE: HOLD | spread_close_pending\n" + done)
    now = MARKET_CLOSE + timedelta(minutes=16)

    def events():
        return _evaluate(now=now, evidence=discover_session_evidence(
            repo_root=tmp_path, automation_root=tmp_path, market_date=MARKET_DATE,
        ))

    assert [alert.code for alert in events()] == ["protective_exit_unresolved_at_completion"]
    latest.write_text("PROFILE PROTECTIVE EXIT: RECONCILED FLAT\n" + done)
    assert events() == ()


def test_watchdog_delivers_distinct_completion_warning_after_intraday_delivery(tmp_path):
    now = MARKET_OPEN + timedelta(minutes=10)
    close = MARKET_CLOSE + timedelta(minutes=16)
    log = (f"SESSION HEARTBEAT: iteration=4 | observed_at={now.isoformat()}\n"
           "PROFILE CYCLE: HOLD | spread_exit_escalation_required\n")
    done = "MARKET CLOSED: autonomous session complete\nSESSION RUN RESULT: COMPLETE | exit_code=0\n"
    delivered = []
    for _ in range(2):
        for at, evidence in (
            (now, SessionEvidence(started=True, session_log=log)),
            (close, SessionEvidence(started=True, session_log=log + done, completed_record=True)),
        ):
            dispatch_new_alerts(
                _evaluate(now=at, evidence=evidence), market_date=MARKET_DATE,
                ledger=AlertLedger(tmp_path / "ledger.json"),
                sender=lambda alert, _: delivered.append(alert),
            )
    assert [alert.code for alert in delivered] == [
        "protective_exit_unresolved", "protective_exit_unresolved_at_completion",
    ]
    assert "ended" in delivered[1].message



@pytest.mark.parametrize("terminal", ["COMPLETE | exit_code=0", "FAILED | exit_code=1"])
def test_completion_exposure_marker_is_independent_of_lifecycle(tmp_path, terminal):
    from lockean_lite.automation.notification import build_notification_payload

    now = MARKET_CLOSE + timedelta(minutes=1)
    session_log = (
        "MARKET CLOSED: autonomous session complete\n"
        "PROFILE PROTECTIVE EXIT AT COMPLETION: UNRESOLVED\n"
        "exception payload: synthetic-token-not-for-notification\n"
        f"SESSION RUN RESULT: {terminal}\n"
    )
    delivered = []
    for _ in range(2):
        dispatch_new_alerts(
            _evaluate(now=now, evidence=SessionEvidence(
                started=True, session_log=session_log, completed_record=True,
            )),
            market_date=MARKET_DATE, ledger=AlertLedger(tmp_path / "alert-ledger.json"),
            sender=lambda alert, day: delivered.append(
                (alert.code, build_notification_payload(alert, market_date=day.isoformat()))
            ),
        )
    expected = ["protective_exit_unresolved_at_completion"]
    if terminal.startswith("FAILED"):
        expected.append("unexpected_terminal")
    assert [code for code, _ in delivered] == expected
    assert "Alpaca Paper" in repr(delivered)
    assert "synthetic-token-not-for-notification" not in repr(delivered)


def test_completion_flat_marker_overrides_older_unresolved_evidence():
    log = (
        "PROFILE CYCLE: HOLD | spread_exit_escalation_required\n"
        "MARKET CLOSED: autonomous session complete\n"
        "PROFILE PROTECTIVE EXIT AT COMPLETION: RECONCILED FLAT\n"
        "SESSION RUN RESULT: COMPLETE | exit_code=0\n"
    )
    assert _evaluate(
        now=MARKET_CLOSE + timedelta(minutes=16),
        evidence=SessionEvidence(started=True, session_log=log, completed_record=True),
    ) == ()



def test_watchdog_deduplicates_completion_after_a_new_launcher_log(tmp_path):
    from lockean_lite.automation.session_watchdog import discover_session_evidence

    logs = tmp_path / "logs"
    logs.mkdir()
    state = tmp_path / "state"
    state.mkdir()
    (state / f"started_{MARKET_DATE.isoformat()}.json").write_text("{}")
    (logs / "lockean_lite_DAY1_20261012_093000.log").write_text(
        "MARKET CLOSED: autonomous session complete\n"
        "PROFILE PROTECTIVE EXIT AT COMPLETION: UNRESOLVED\n"
        "SESSION RUN RESULT: COMPLETE | exit_code=0\n"
    )
    now = MARKET_CLOSE + timedelta(minutes=1)
    delivered = []

    def poll():
        dispatch_new_alerts(
            _evaluate(now=now, evidence=discover_session_evidence(
                repo_root=tmp_path, automation_root=tmp_path, market_date=MARKET_DATE,
            )),
            market_date=MARKET_DATE, ledger=AlertLedger(tmp_path / "delivery.json"),
            sender=lambda event, _: delivered.append(event.code),
        )

    poll()
    (logs / "lockean_lite_DAY1_20261012_160030.log").write_text(
        f"SESSION HEARTBEAT: iteration=1 | observed_at={now.isoformat()}\n"
        "PROFILE CYCLE: HOLD | spread_close_pending\n"
    )
    poll()
    assert delivered == ["protective_exit_unresolved_at_completion"]
