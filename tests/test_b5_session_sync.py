from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from lockean_lite.backtest_runner import resolve_strategy
from lockean_lite.decision_report import BetaCycleReport
from lockean_lite.trade_journal import TradeJournal, completed_trades, journal_id


ACCOUNT = journal_id("paper-account")
NOW = datetime(2024, 1, 3, 16, tzinfo=timezone.utc)


@pytest.mark.parametrize(("owner", "blocked"), [("cli", "streamlit"), ("streamlit", "cli")])
def test_writer_lock_excludes_other_runtime(tmp_path, owner, blocked):
    from lockean_lite.session_sync import SessionBusy, acquire_session, inspect_session

    with acquire_session(tmp_path, ACCOUNT, owner):
        assert inspect_session(tmp_path, ACCOUNT)["mode"] == owner
        with pytest.raises(SessionBusy, match="concurrent_session_active"):
            acquire_session(tmp_path, ACCOUNT, blocked)
        with acquire_session(tmp_path, journal_id("other"), blocked):
            pass
    assert inspect_session(tmp_path, ACCOUNT) is None


def test_stale_pid_is_recovered(tmp_path, monkeypatch, caplog):
    import json
    from lockean_lite import session_sync

    path = session_sync.session_metadata_path(tmp_path, ACCOUNT)
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"pid": 10042, "mode": "cli"}))
    monkeypatch.setattr(session_sync, "process_alive", lambda pid: False)
    with session_sync.acquire_session(tmp_path, ACCOUNT, "streamlit"):
        assert session_sync.inspect_session(tmp_path, ACCOUNT)["mode"] == "streamlit"
    assert "stale_session_lock_recovered" in caplog.text


def _profile(**changes):
    from lockean_lite.beta_session import BetaSessionConfig
    from lockean_lite.session_sync import StrategyProfile

    return StrategyProfile.from_config(resolve_strategy("auto_regime"), BetaSessionConfig(**changes))


def test_strategy_profile_round_trip_and_corruption(tmp_path):
    from lockean_lite.session_sync import StrategyProfile, load_profile, save_profile

    profile = _profile()
    save_profile(tmp_path, ACCOUNT, profile)
    assert load_profile(tmp_path, ACCOUNT) == profile
    from lockean_lite.session_sync import ProfileValidationError
    with pytest.raises(ProfileValidationError, match="autonomous_profile_account_mismatch"):
        load_profile(tmp_path, journal_id("other"))
    (tmp_path / "config" / "active_strategy.json").write_text("{invalid")
    with pytest.raises(ValueError, match="invalid_autonomous_profile"):
        load_profile(tmp_path, ACCOUNT)
    (tmp_path / "config" / "active_strategy.json").write_text('{"version":1,"version":1,"accounts":{}}')
    with pytest.raises(ValueError, match="invalid_autonomous_profile"):
        load_profile(tmp_path, ACCOUNT)


def test_profile_cycle_records_regime_authority_and_confirmed_sh_pnl(tmp_path):
    from lockean_lite.session_launcher import run_profile_tick
    from lockean_lite.beta_session import BetaSessionConfig

    journal = TradeJournal(tmp_path / "journal.jsonl")
    client = Mock()
    buy = SimpleNamespace(id="buy", symbol="SH", side="buy", filled_qty="2", filled_avg_price="34",
                          filled_at=NOW, submitted_at=NOW)
    close = SimpleNamespace(id="close", symbol="SH", side="sell", filled_qty="2", filled_avg_price="35",
                            filled_at=NOW.replace(minute=10), submitted_at=NOW.replace(minute=9))
    cycle = Mock(return_value=BetaCycleReport(
        "SUBMITTED", "paper_order_submitted", "Accepted", "buy", authority_status="AUTHORIZED",
        share_symbol="SH", regime="Trend ADX 29 ATR 2", receipt_fingerprint="confirmed-receipt",
    ))
    client.get_orders.return_value = []
    cfg = BetaSessionConfig(signal_mode="auto_regime")
    run_profile_tick(cfg, client, journal, ACCOUNT, NOW, cycle=cycle)
    rows = journal.read(ACCOUNT)
    assert [row["kind"] for row in rows] == ["decision"]
    assert (rows[0]["regime"], rows[0]["receipt_fingerprint"]) == ("Trend ADX 29 ATR 2", "confirmed-receipt")
    client.get_orders.return_value = [close, buy]
    cycle.return_value = BetaCycleReport("HOLD", "no_signal", "No trade")
    run_profile_tick(cfg, client, journal, ACCOUNT, NOW.replace(minute=15), cycle=cycle)
    rows = journal.read(ACCOUNT)
    assert len([row for row in rows if row["kind"] == "fill"]) == 1
    assert completed_trades(rows)[0]["net_pnl"] == "2"



def test_cli_live_streamlit_owner_blocks_legacy_and_profile_modes(tmp_path, monkeypatch, capsys):
    from lockean_lite import session_launcher
    from lockean_lite.session_sync import acquire_session

    client = Mock()
    client.get_account.return_value.id = "paper-account"
    monkeypatch.setattr(session_launcher, "create_paper_trading_client", Mock(return_value=client))
    monkeypatch.setattr(session_launcher, "configure_beta_alpaca_timeouts", Mock())
    monkeypatch.setattr(session_launcher, "load_alpaca_credentials_from_environment", lambda: SimpleNamespace(
        api_key="paper-test-key", secret_key="paper-test-secret", base_url="https://paper-api.alpaca.markets",
    ))
    legacy = Mock()
    profile_runner = Mock()
    monkeypatch.setattr(session_launcher.autonomous_session, "main", legacy)
    monkeypatch.setattr(session_launcher, "run_adaptive_session", profile_runner)
    with acquire_session(tmp_path, ACCOUNT, "streamlit"):
        for mode in ("profit_first", "profile", None):
            assert session_launcher._run_account_session(
                tmp_path, [], mode, NOW.date(), session_launcher.SourceState("a" * 40, "clean"),
            ) == 2
    assert "concurrent_session_active" in capsys.readouterr().out
    legacy.assert_not_called()
    profile_runner.assert_not_called()


@pytest.mark.parametrize("submitted", [False, True])
def test_native_lock_recovers_a_terminated_process(tmp_path, submitted):
    from pathlib import Path
    import os
    import subprocess
    import sys
    import time
    from lockean_lite.session_sync import ReconciliationRequired, SessionBusy, acquire_session, inspect_session, pending_mutation

    env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1] / "src"))
    trigger = tmp_path / "end-process"
    program = """
import os, sys, time
from pathlib import Path
from lockean_lite.decision_report import BetaCycleReport
from lockean_lite.session_sync import acquire_session
root = Path(sys.argv[1])
lease = acquire_session(root, sys.argv[2], "cli")
if sys.argv[3] == "1":
    lease.run_mutation(lambda: BetaCycleReport("SUBMITTED", "paper_order_submitted", "Accepted", "buy"))
(root / "ready").touch()
deadline = time.monotonic() + 20
while not (root / "end-process").exists() and time.monotonic() < deadline:
    time.sleep(.025)
os._exit(0)
"""
    with subprocess.Popen([sys.executable, "-c", program, str(tmp_path), ACCOUNT, str(int(submitted))], env=env) as child:
        try:
            deadline = time.monotonic() + 10
            while not (tmp_path / "ready").exists():
                assert child.poll() is None and time.monotonic() < deadline
                time.sleep(.025)
            with pytest.raises(SessionBusy):
                acquire_session(tmp_path, ACCOUNT, "streamlit")
        finally:
            trigger.touch()
            child.wait(timeout=25)
    with acquire_session(tmp_path, ACCOUNT, "streamlit") as lease:
        assert inspect_session(tmp_path, ACCOUNT)["mode"] == "streamlit"
        if submitted:
            assert pending_mutation(tmp_path, ACCOUNT)
            with pytest.raises(ReconciliationRequired):
                lease.run_mutation(lambda: pytest.fail("must reconcile before trading"))
        else:
            assert pending_mutation(tmp_path, ACCOUNT) is None


def test_cli_profile_mode_uses_beta_and_publishes_completed_session(tmp_path, monkeypatch):
    from lockean_lite import session_launcher
    from lockean_lite.session_sync import StrategyProfile, pending_mutation, save_profile

    monkeypatch.delenv("LOCKEAN_SESSION_ROOT", raising=False)
    profile = _profile(max_position_cap=6, share_position_cap=71, max_open_option_tranches=2,
                       maximum_allowed_loss=275, daily_loss_halt=630, execution_style="pdt_swing",
                       option_stop_loss_pct=31, enable_auto_tuning=False)
    save_profile(tmp_path, ACCOUNT, profile)
    client = Mock()
    client.get_account.return_value = SimpleNamespace(id="paper-account", equity="21000")
    client.get_clock.side_effect = [
        SimpleNamespace(is_open=True, timestamp=NOW, next_close=NOW.replace(hour=21)),
        SimpleNamespace(is_open=False, timestamp=NOW.replace(hour=21), next_close=NOW.replace(hour=21)),
    ]
    client.get_orders.return_value = []
    monkeypatch.setattr(session_launcher, "create_paper_trading_client", Mock(return_value=client))
    monkeypatch.setattr(session_launcher, "configure_beta_alpaca_timeouts", Mock())
    monkeypatch.setattr(session_launcher, "load_alpaca_credentials_from_environment", lambda: SimpleNamespace(
        api_key="paper-test-key", secret_key="paper-test-secret", base_url="https://paper-api.alpaca.markets",
    ))
    monkeypatch.delenv("LOCKEAN_JOURNAL_PATH", raising=False)
    monkeypatch.delenv("LOCKEAN_JOURNAL_DATABASE_URL", raising=False)
    monkeypatch.setattr(session_launcher, "sleep", Mock())
    beta = Mock(return_value=BetaCycleReport("HOLD", "no_trade", "No trade", regime="ADX 20 ATR 2"))
    monkeypatch.setattr(session_launcher, "run_single_beta_cycle", beta)
    source = session_launcher.SourceState("a" * 40, "clean")
    expiration = NOW.date().replace(day=5)
    assert session_launcher._run_account_session(tmp_path, [], None, NOW.date(), source, expiration=expiration) == 0
    assert beta.call_args.kwargs["expiration"] == expiration
    assert pending_mutation(tmp_path, ACCOUNT) is None
    cfg = beta.call_args.args[0]
    assert cfg.strategy == profile.strategy and cfg.instrument_mode == profile.instrument_mode
    assert cfg.share_position_cap == 71 and cfg.max_position_cap == 6
    assert cfg.max_open_option_tranches == 2 and cfg.option_stop_loss_pct == 31
    assert cfg.maximum_allowed_loss == 275 and cfg.daily_loss_halt == 630
    assert cfg.risk_policy_version == 2 and not cfg.enable_auto_tuning
    assert beta.call_args.kwargs["monitor_share_exits"]
    rows = TradeJournal(tmp_path / "data" / "session_journal.jsonl").read(ACCOUNT)
    assert [row["kind"] for row in rows] == ["session_equity", "session_effective_config", "decision", "session"]
    effective, decision = rows[1:3]
    assert decision["regime"] == "ADX 20 ATR 2"
    assert effective["session_id"] == decision["session_id"] == rows[3]["session_id"]
    assert effective["reference_equity"] == {"current": "21000", "session_start": "21000"}
    assert effective["effective_settings"]["per_proposal_max_loss"] == "275.00"
    assert "paper-test-key" not in str(effective) and "paper-test-secret" not in str(effective)



def test_cli_uncertain_submission_stops_later_paper_mutations(tmp_path, monkeypatch):
    from lockean_lite import session_launcher
    from lockean_lite.session_sync import StrategyProfile
    from lockean_lite.trade_journal import unconfirmed_submission

    client = Mock()
    client.get_orders.return_value = []
    client.get_clock.side_effect = [
        SimpleNamespace(is_open=True, timestamp=NOW, next_close=NOW.replace(hour=21)),
        SimpleNamespace(is_open=True, timestamp=NOW.replace(hour=20, minute=58), next_close=NOW.replace(hour=21)),
        SimpleNamespace(is_open=False, timestamp=NOW.replace(hour=21), next_close=NOW.replace(hour=21)),
    ]
    creds = SimpleNamespace(api_key="paper-key", secret_key="paper-secret")
    profile = _profile()
    beta = Mock(return_value=BetaCycleReport("SUBMISSION_UNCONFIRMED", "paper_submission_unconfirmed", "Ambiguous"))
    monitor = Mock(return_value=None)
    monkeypatch.setattr(session_launcher, "run_single_beta_cycle", beta)
    monkeypatch.setattr(session_launcher, "monitor_beta_share_exits", monitor)
    monkeypatch.setattr(session_launcher, "sleep", Mock())
    journal = TradeJournal(tmp_path / "journal.jsonl")
    assert session_launcher.run_adaptive_session(client, creds, profile, journal, ACCOUNT, NOW.date(), None) == 2
    beta.assert_called_once()
    monitor.assert_not_called()
    row = next(row for row in journal.read(ACCOUNT) if row["kind"] == "decision")
    assert row["status"] == "SUBMISSION_UNCONFIRMED"
    assert unconfirmed_submission(journal.read(ACCOUNT))
    submission_id = row["event_id"]
    journal.append(ACCOUNT, [{"kind": "submission_reconciled", "event_id": "manual-check",
                              "at": NOW.replace(minute=1).isoformat(), "submission_ids": [submission_id]}])
    assert not unconfirmed_submission(journal.read(ACCOUNT))



@pytest.mark.parametrize("value", ["=1+1", " +SUM(A1)", "@value", "\tplain", "-formula"])
def test_csv_text_neutralizes_custom_strategy_formula_cells(value):
    from lockean_lite.trade_journal import csv_text

    assert csv_text(value) == "'" + value
    assert csv_text("Morning momentum") == "Morning momentum"



def test_failed_mutation_leaves_a_durable_account_marker_even_without_journal(tmp_path):
    from lockean_lite.session_sync import ReconciliationRequired, acquire_session, pending_mutation

    with acquire_session(tmp_path, ACCOUNT, "cli") as lease:
        with pytest.raises(RuntimeError, match="journal unreachable"):
            lease.run_mutation(Mock(side_effect=RuntimeError("journal unreachable")))
        marker = pending_mutation(tmp_path, ACCOUNT)
        assert marker
    with acquire_session(tmp_path, ACCOUNT, "streamlit") as lease:
        action = Mock()
        with pytest.raises(ReconciliationRequired):
            lease.run_mutation(action)
        action.assert_not_called()
        with pytest.raises(ReconciliationRequired):
            lease.clear_mutation("different")
        lease.clear_mutation(marker)
        lease.run_mutation(action)
        action.assert_called_once()


def test_reconciliation_acknowledges_exact_report_ids():
    from lockean_lite.trade_journal import unconfirmed_submission

    first = {"kind": "decision", "event_id": "first", "status": "SUBMISSION_UNCONFIRMED", "at": NOW.isoformat()}
    second = {**first, "event_id": "second"}
    checked = {"kind": "submission_reconciled", "event_id": "ack", "at": NOW.replace(minute=1).isoformat(),
               "submission_ids": ["first"]}
    assert not unconfirmed_submission([first, checked])
    assert unconfirmed_submission([first, second, checked])



def test_cli_submitted_order_retains_marker_when_journal_append_fails(tmp_path, monkeypatch):
    from lockean_lite import session_launcher
    from lockean_lite.session_sync import ReconciliationRequired, StrategyProfile, acquire_session, pending_mutation, save_profile

    save_profile(tmp_path, ACCOUNT, _profile())
    client = Mock()
    client.get_orders.return_value = []
    monkeypatch.setattr(session_launcher, "create_paper_trading_client", lambda *args, **kwargs: client)
    monkeypatch.setattr(session_launcher, "configure_beta_alpaca_timeouts", Mock())
    monkeypatch.setattr(session_launcher, "load_alpaca_credentials_from_environment", lambda: SimpleNamespace(
        api_key="paper-key", secret_key="paper-secret", base_url="https://paper-api.alpaca.markets",
    ))
    client.get_account.return_value.id = "paper-account"
    client.get_clock.side_effect = [
        SimpleNamespace(is_open=True, timestamp=NOW, next_close=NOW.replace(hour=21)),
        SimpleNamespace(is_open=False, timestamp=NOW.replace(hour=21), next_close=NOW.replace(hour=21)),
    ]
    monkeypatch.delenv("LOCKEAN_SESSION_ROOT", raising=False)
    monkeypatch.delenv("LOCKEAN_JOURNAL_PATH", raising=False)
    monkeypatch.delenv("LOCKEAN_JOURNAL_DATABASE_URL", raising=False)
    monkeypatch.setattr(session_launcher, "sleep", Mock())
    cycle = Mock(return_value=BetaCycleReport("SUBMITTED", "paper_order_submitted", "Accepted", "buy"))
    monkeypatch.setattr(session_launcher, "run_single_beta_cycle", cycle)
    checks = []

    def interrupted_append(self, account, events):
        if any(event.get("status") == "SUBMITTED" for event in events):
            checks.append(bool(pending_mutation(tmp_path, account)))
            raise OSError("journal unavailable")
        return original_append(self, account, events)

    original_append = TradeJournal.append
    monkeypatch.setattr(TradeJournal, "append", interrupted_append)
    code, _ = session_launcher.run_logged_session(
        repo_root=tmp_path, day_number=1, completed_through=NOW.date(), expiration=NOW.date(),
        now=NOW, mode="profile",
    )
    assert code != 0
    cycle.assert_called_once()
    assert checks and all(checks)
    assert pending_mutation(tmp_path, ACCOUNT)
    with acquire_session(tmp_path, ACCOUNT, "streamlit") as lease:
        with pytest.raises(ReconciliationRequired):
            lease.run_mutation(lambda: pytest.fail("must reconcile before trading"))


@pytest.mark.parametrize("mode", [None, "profile", "profit_first"])
@pytest.mark.parametrize("profile_state", ["missing", "corrupt", "other_account"])
def test_launcher_requires_account_profile_unless_profit_first_is_explicit(tmp_path, monkeypatch, mode, profile_state):
    from lockean_lite import session_launcher
    from lockean_lite.session_sync import StrategyProfile, save_profile

    if profile_state == "corrupt":
        path = tmp_path / "config" / "active_strategy.json"
        path.parent.mkdir()
        path.write_text("{bad", encoding="utf-8")
    elif profile_state == "other_account":
        save_profile(tmp_path, journal_id("other"), _profile())
    monkeypatch.delenv("LOCKEAN_SESSION_ROOT", raising=False)
    monkeypatch.delenv("LOCKEAN_JOURNAL_PATH", raising=False)
    monkeypatch.delenv("LOCKEAN_JOURNAL_DATABASE_URL", raising=False)
    client = Mock()
    client.get_account.return_value.id = "paper-account"
    monkeypatch.setattr(session_launcher, "create_paper_trading_client", lambda *args, **kwargs: client)
    monkeypatch.setattr(session_launcher, "configure_beta_alpaca_timeouts", Mock())
    monkeypatch.setattr(session_launcher, "load_alpaca_credentials_from_environment", lambda: SimpleNamespace(
        api_key="paper-key", secret_key="paper-secret", base_url="https://paper-api.alpaca.markets",
    ))
    legacy = Mock(return_value=0)
    adaptive = Mock(return_value=0)
    monkeypatch.setattr(session_launcher.autonomous_session, "main", legacy)
    monkeypatch.setattr(session_launcher, "run_adaptive_session", adaptive)
    source = session_launcher.SourceState("a" * 40, "clean")
    assert session_launcher._run_account_session(tmp_path, [], mode, NOW.date(), source) == (0 if mode == "profit_first" else 2)
    assert legacy.call_count == int(mode == "profit_first")
    adaptive.assert_not_called()


def test_windows_wrapper_requires_profile_mode():
    from pathlib import Path

    wrapper = Path(__file__).resolve().parents[1] / "ops" / "windows" / "Run-LockeanLite.ps1"
    launcher = wrapper.read_text(encoding="utf-8").split("& $python -m lockean_lite.session_launcher", 1)[1]
    assert "--mode profile" in launcher.split("$runExit", 1)[0]



def test_journal_retry_syncs_existing_event_after_prior_sync_failure(tmp_path, monkeypatch):
    from lockean_lite import trade_journal

    journal = TradeJournal(tmp_path / "journal.jsonl")
    event = {"event_id": "accepted", "kind": "decision", "status": "SUBMITTED"}
    fsync = Mock(side_effect=[OSError("sync failed"), None, None])
    monkeypatch.setattr(trade_journal.os, "fsync", fsync)
    with pytest.raises(OSError, match="sync failed"):
        journal.append(ACCOUNT, [event])
    assert journal.read(ACCOUNT)[0]["event_id"] == "accepted"
    journal.append(ACCOUNT, [event])
    assert fsync.call_count >= 2



def test_b6_profile_rejects_legacy_without_substituting_settings(tmp_path):
    from lockean_lite import session_sync

    path = tmp_path / "config" / "active_strategy.json"
    path.parent.mkdir()
    path.write_text('{"version":1,"accounts":{}}', encoding="utf-8")
    assert hasattr(session_sync, "ProfileValidationError")
    with pytest.raises(session_sync.ProfileValidationError, match="^autonomous_profile_upgrade_required$"):
        session_sync.load_profile(tmp_path, ACCOUNT)



def test_b6_cli_keeps_protective_monitoring_when_eod_auto_flatten_is_off(tmp_path, monkeypatch):
    from lockean_lite import session_launcher

    client = Mock()
    client.get_account.return_value.equity = "97000"
    client.get_orders.return_value = []
    actual_close = NOW.replace(hour=21)
    client.get_clock.side_effect = [
        SimpleNamespace(is_open=True, timestamp=actual_close.replace(hour=20, minute=58), next_close=actual_close),
        SimpleNamespace(is_open=False, timestamp=actual_close, next_close=actual_close),
    ]
    cycle = Mock(return_value=BetaCycleReport("HOLD", "auto_flatten_disabled", "Exit disabled"))
    monitor = Mock(return_value=None)
    monkeypatch.setattr(session_launcher, "run_single_beta_cycle", cycle)
    monkeypatch.setattr(session_launcher, "monitor_beta_share_exits", monitor)
    monkeypatch.setattr(session_launcher, "sleep", Mock())
    creds = SimpleNamespace(api_key="paper-key", secret_key="paper-secret")
    assert session_launcher.run_adaptive_session(
        client, creds, _profile(auto_flatten_eod=False), TradeJournal(tmp_path / "journal.jsonl"),
        ACCOUNT, NOW.date(), None,
    ) == 0
    cycle.assert_not_called()
    monitor.assert_called_once()


def test_b7_cli_persists_price_range_and_tuning_only_on_change(tmp_path, monkeypatch):
    from decimal import Decimal
    from lockean_lite import session_launcher
    from lockean_lite.trade_journal import OptionTuning

    journal = TradeJournal(tmp_path / "journal.jsonl")
    entry = journal_id("managed-entry")
    at = NOW.isoformat()
    journal.append(ACCOUNT, [
        {"kind": "decision", "event_id": "entry", "at": at, "order": entry, "option_entry": True},
        {"kind": "fill", "event_id": "basis", "at": at, "trade": entry, "debit": "1.00"},
    ])
    client = Mock()
    client.get_orders.return_value = []
    client.get_account.return_value.equity = "97000"
    close = NOW.replace(hour=21)
    client.get_clock.side_effect = [
        SimpleNamespace(is_open=True, timestamp=NOW, next_close=close),
        SimpleNamespace(is_open=True, timestamp=NOW.replace(minute=1), next_close=close),
        SimpleNamespace(is_open=False, timestamp=close, next_close=close),
    ]
    monkeypatch.setattr(session_launcher, "broker_journal_events", Mock(return_value=[]))
    monkeypatch.setattr(session_launcher, "sleep", Mock())
    monkeypatch.setattr(session_launcher, "tune_options", Mock(return_value={
        "Bullish": OptionTuning(2, False, Decimal("12"), Decimal("8")),
    }))

    def entry_tick(config, **kwargs):
        if config.option_observer:
            config.option_observer(frozenset({"managed-entry"}), Decimal("1.10"), NOW)
        return BetaCycleReport("HOLD", "no_signal", "No trade")

    def monitor(config, **kwargs):
        if config.option_observer:
            config.option_observer(frozenset({"managed-entry"}), Decimal(".93"), NOW.replace(minute=1))

    monkeypatch.setattr(session_launcher, "run_single_beta_cycle", entry_tick)
    monkeypatch.setattr(session_launcher, "monitor_beta_share_exits", monitor)
    creds = SimpleNamespace(api_key="private-key", secret_key="private-secret")
    assert session_launcher.run_adaptive_session(
        client, creds, _profile(enable_auto_tuning=True), journal, ACCOUNT, NOW.date(), None,
    ) == 0
    rows = journal.read(ACCOUNT)
    ranges = [row for row in rows if row["kind"] == "range"]
    assert [Decimal(row["peak_gain"]) for row in ranges] == [Decimal(10), Decimal(10)]
    assert [Decimal(row["worst_dip"]) for row in ranges] == [Decimal(10), Decimal(-7)]
    [adjustment] = [row for row in rows if row["kind"] == "auto_tuning_adjustment"]
    assert adjustment["settings"]["Bullish"]["contract_limit"] == 2
    assert "private-key" not in repr(rows) and "private-secret" not in repr(rows)


def test_b9_cli_working_exit_uses_fast_protective_polls_without_entry(monkeypatch, tmp_path):
    from lockean_lite import session_launcher
    from datetime import timedelta

    client = Mock()
    client.get_account.return_value.equity = "100000"
    clock = SimpleNamespace(is_open=True, timestamp=NOW, next_close=NOW+timedelta(hours=4))
    working = SimpleNamespace(id="exit", order_class="mleg", type="limit", status="partially_filled",
                              client_order_id="lockean-sl-call-working")
    client.get_clock.side_effect = [clock, SimpleNamespace(is_open=False, timestamp=clock.next_close,
                                                          next_close=clock.next_close)]
    client.get_orders.return_value = [working]
    delay, entry, monitor = Mock(), Mock(), Mock(return_value=None)
    monkeypatch.setattr(session_launcher, "sleep", delay)
    monkeypatch.setattr(session_launcher, "run_single_beta_cycle", entry)
    monkeypatch.setattr(session_launcher, "monitor_beta_share_exits", monitor)
    creds = SimpleNamespace(api_key="mock-key", secret_key="mock-secret")
    assert session_launcher.run_adaptive_session(
        client, creds, _profile(), TradeJournal(tmp_path/"journal.jsonl"), ACCOUNT, NOW.date(), None,
    ) == 0
    delay.assert_called_once_with(5)
    monitor.assert_called_once()
    entry.assert_not_called()
