import csv
import json
import os
from html import escape
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from lockean_lite.decision_report import BetaCycleReport
from lockean_lite.trade_journal import journal_id


APP = Path(__file__).resolve().parents[1] / "dashboard" / "app.py"


@pytest.fixture(autouse=True)
def private_test_journal(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCKEAN_SESSION_ROOT", str(tmp_path))
    monkeypatch.setenv("LOCKEAN_JOURNAL_PATH", str(tmp_path / "session_journal.jsonl"))
    monkeypatch.delenv("LOCKEAN_JOURNAL_DATABASE_URL", raising=False)


def control(elements, label):
    return next(element for element in elements if element.label == label)


@pytest.fixture(autouse=True)
def stub_live_news(monkeypatch):
    from lockean_lite import beta_session

    monkeypatch.setattr(beta_session, "fetch_spy_market_news", Mock(return_value=beta_session.MarketNews()))


def open_demo():
    app = AppTest.from_file(str(APP), default_timeout=15).run()
    return control(app.button, "Explore Verified Demo (No Keys)").click().run()


CANONICAL_PRINCIPLE = "AI proposes. Lockean validates. Authority decides. Only then may software act."


def test_canonical_branding_renders_on_welcome_and_workspace():
    footer = f'<div role="contentinfo">{CANONICAL_PRINCIPLE}</div>'
    app = AppTest.from_file(str(APP), default_timeout=15).run()
    assert not app.exception
    assert footer in [item.value for item in app.markdown]

    control(app.button, "Explore Verified Demo (No Keys)").click().run()
    assert not app.exception
    assert footer in [item.value for item in app.markdown]


def test_canonical_brand_constant_and_docs_agree():
    from lockean_lite.branding import BRAND_PRINCIPLE

    assert BRAND_PRINCIPLE == CANONICAL_PRINCIPLE
    repo = APP.parents[1]
    for name in ("README.md", "BETA_RUNBOOK.md", "docs/submissions/FINAL_SUBMISSION_COPY.md"):
        assert CANONICAL_PRINCIPLE in (repo / name).read_text(encoding="utf-8")


def test_demo_dashboard_loads_and_runs_a_backtest_without_credentials(monkeypatch):
    factory = Mock(side_effect=AssertionError("Demo must never use a shared account"))
    monkeypatch.setattr("lockean_lite.alpaca_client_factory.create_paper_trading_client", factory)
    monkeypatch.setenv("ALPACA_API_KEY", "shared-key")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "shared-secret")

    chart = Mock(wraps=st.altair_chart)
    monkeypatch.setattr(st, "altair_chart", chart)
    feedback = Mock(wraps=st.link_button)
    monkeypatch.setattr(st, "link_button", feedback)
    app = open_demo()
    assert not app.exception
    label, url = feedback.call_args.args
    assert label == "Give Beta Feedback"
    parsed = urlsplit(url)
    assert parsed.scheme == "https"
    assert parsed.netloc == "github.com"
    assert parsed.path == "/Djcezile/Lockean-lite/issues/new"
    assert parse_qs(parsed.query) == {
        "title": ["[Beta Feedback] "],
        "body": [
            "**Mode Tested:** (Zero-Key Demo / Backtest Sandbox / Live Alpaca Paper)\n\n"
            "**What worked smoothly:**\n\n"
            "**Where I got stuck or saw an issue:**\n\n"
            "**Top feature or strategy request:**\n"
        ],
    }
    assert [tab.label for tab in app.tabs] == [
        "Live Control Room", "Strategy Backtest Sandbox", "Decision & Authority Log",
    ]
    assert control(app.button, "Execute 1 Automated SPY Cycle (Paper)").disabled

    control(app.button, "Run Historical Backtest").click().run()
    assert not app.exception
    assert {metric.label for metric in app.metric} == {"Total Return", "Max Drawdown", "Win Rate"}
    assert app.session_state["backtest_result"][2].trade_log
    sandbox, = [call for call in chart.call_args_list if "layer" in call.args[0].to_dict()]
    assert sandbox.kwargs["width"] == "stretch"
    equity, reference = sandbox.args[0].to_dict()["layer"]
    assert equity["encoding"]["y"]["scale"]["zero"] is False
    assert equity["encoding"]["y"]["axis"]["format"] == "$,.2f"
    assert equity["encoding"]["tooltip"][1]["format"] == "$,.2f"
    assert reference["mark"]["strokeDash"] == [4, 4]
    assert reference["data"]["values"] == [{"equity": 10000.0}]
    factory.assert_not_called()


def test_configured_session_passes_local_keys_and_slider_values_to_beta(monkeypatch):
    client = Mock()
    client.get_account.return_value = SimpleNamespace(
        id="paper-account", status="ACTIVE", equity="100200", last_equity="100000",
        cash="100200", buying_power="100200", options_buying_power="100200",
    )
    now = datetime(2024, 1, 3, 16, tzinfo=timezone.utc)
    client.get_clock.return_value = SimpleNamespace(
        is_open=True, next_close=now + timedelta(hours=3),
    )
    client.get_all_positions.return_value = []
    client.get_orders.return_value = []
    factory = Mock(return_value=client)
    cycle = Mock(return_value=BetaCycleReport(
        "HOLD", "max_loss_exceeds_limit", "The proposal exceeded its loss limit.",
        paper_order_id="private-broker-order-id",
        authority_status="REJECTED", ai_decision="TRADE", ai_rationale="Private session rationale.",
        regime="Regime: Choppy (ADX 16.4) → RSI Mean Reversion",
        regime_source="deterministic_adaptive",
        authority_rules_evaluated=("max_loss_exceeds_limit",),
    ))
    monkeypatch.setattr("lockean_lite.alpaca_client_factory.create_paper_trading_client", factory)
    monkeypatch.setattr("lockean_lite.beta_session.run_single_beta_cycle", cycle)
    monkeypatch.setenv("ALPACA_API_KEY", "shared-key")
    monkeypatch.setenv("LOCKEAN_GIT_COMMIT_SHA", "a" * 40)
    downloads = Mock(wraps=st.download_button)
    monkeypatch.setattr(st, "download_button", downloads)
    status = Mock(wraps=st.status)
    monkeypatch.setattr(st, "status", status)

    app = open_demo()
    app.text_input(key="paper_key").set_value("tester-key")
    app.text_input(key="paper_secret").set_value("tester-secret")
    control(app.slider, "Position Cap").set_value(2)
    control(app.slider, "Per-Proposal Max Loss").set_value(85)
    loss_slider = control(app.slider, "Daily Loss Halt")
    assert loss_slider.value == 750
    assert loss_slider.max == 10000
    loss_slider.set_value(10000)
    control(app.slider, "Take-Profit (%)").set_value(2.5)
    control(app.slider, "Trailing Stop (%)").set_value(0.6)
    assert all(toggle.label != "Require Profit-First Trend Pre-Filter" for toggle in app.toggle)
    app.run()
    control(app.button, "Test Paper Connection").click().run()
    assert not app.exception
    assert app.success[0].value == "Paper connection verified"
    assert factory.call_args.args == ("tester-key", "tester-secret")

    control(app.button, "Execute 1 Automated SPY Cycle (Paper)").click().run()
    assert not app.exception
    cycle.assert_called_once()
    status.assert_called_once_with("Executing automated SPY decision cycle...", expanded=True)
    config, = cycle.call_args.args
    assert (config.alpaca_key, config.alpaca_secret, config.openai_key) == (
        "tester-key", "tester-secret", "",
    )
    assert config.signal_mode == "auto_regime"
    assert config.max_position_cap == 2
    assert config.maximum_allowed_loss == Decimal("85")
    assert config.daily_loss_halt == Decimal("10000")
    assert config.take_profit_pct == Decimal("2.5")
    assert config.trailing_stop_pct == Decimal("0.6")
    assert config.require_profit_first_trend is False
    assert config.protective_account == journal_id("paper-account")
    assert config.protective_journal is not None
    assert config.post_loss_cooldown_minutes == "15"
    assert os.environ["ALPACA_API_KEY"] == "shared-key"
    assert app.session_state["live_decisions"][-1][1].authority_status == "REJECTED"
    control(app.button, "View Decision & Authority Log").click().run()
    assert not app.exception
    assert app.session_state["dashboard_tab"] == "Decision & Authority Log"
    download_data = {call.args[0]: call.args[1] for call in downloads.call_args_list}
    jsonl = download_data["Download Forensic Audit Log (JSONL)"]
    csv_content = download_data["Download CSV"]
    record = json.loads(jsonl)
    assert record["git_commit_sha"] == "a" * 40
    assert record["strategy_mode"] == "auto_regime"
    assert "RSI Mean Reversion" in record["detected_regime"]
    assert record["regime_source"] == "deterministic_adaptive"
    assert record["authority_rules_evaluated"] == ["max_loss_exceeds_limit"]
    assert record["receipt_fingerprint"] is None
    row, = csv.DictReader(csv_content.splitlines())
    assert json.loads(row["authority_rules_evaluated"]) == record["authority_rules_evaluated"]
    assert row["regime_source"] == record["regime_source"]
    for payload in (jsonl, csv_content):
        for private in ("tester-secret", "private-broker-order-id", "Private session rationale"):
            assert private not in payload

    control(app.selectbox, "Strategy Selector").select("ai_provider").run()
    assert not app.exception
    assert control(app.button, "Execute 1 Automated SPY Cycle (Paper)").disabled
    app.text_input(key="ai_key").set_value("tester-openai").run()
    assert not control(app.button, "Execute 1 Automated SPY Cycle (Paper)").disabled

    cycle.return_value = BetaCycleReport(
        "SUBMISSION_UNCONFIRMED", "paper_submission_unconfirmed",
        "Check paper orders before retrying.",
    )
    control(app.button, "Execute 1 Automated SPY Cycle (Paper)").click().run()
    assert not app.exception
    assert control(app.button, "Execute 1 Automated SPY Cycle (Paper)").disabled
    assert any("The broker did not confirm the order" in warning.value for warning in app.warning)
    config, = cycle.call_args.args
    assert (config.signal_mode, config.openai_key) == ("ai_provider", "tester-openai")

    other_session = open_demo()
    assert other_session.text_input(key="paper_key").value == ""
    assert control(other_session.button, "Execute 1 Automated SPY Cycle (Paper)").disabled

    app.text_input(key="paper_key").set_value("new-account").run()
    assert not app.exception
    assert control(app.button, "Execute 1 Automated SPY Cycle (Paper)").disabled
    assert "live_decisions" not in app.session_state


@pytest.mark.parametrize("preload", [False, True])
def test_dashboard_import_prefers_checkout_to_an_older_install(tmp_path, preload):
    import_root = APP.parents[1] / "src"
    legacy = tmp_path / "lockean_lite"
    shutil.copytree(import_root / "lockean_lite", legacy, ignore=shutil.ignore_patterns("__pycache__"))
    (legacy / "alpaca_credentials.py").write_text(
        "class AlpacaCredentials: pass\n"
        "def load_alpaca_credentials_from_environment(): pass\n",
        encoding="utf-8",
    )
    (legacy / "backtest_runner.py").write_text("class BacktestConfig: pass\n", encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": os.pathsep.join((str(tmp_path), str(import_root)))}
    preload_legacy = (
        "from lockean_lite import alpaca_credentials, backtest_runner; "
        "assert not hasattr(backtest_runner, 'STRATEGY_LABELS'); "
    ) if preload else ""

    process = subprocess.run(
        [
            sys.executable, "-c",
            preload_legacy + "import dashboard.app; "
            "from lockean_lite.backtest_runner import STRATEGY_LABELS, BacktestConfig, "
            "StrategyConfig, run_historical_backtest; "
            "assert 'baseline_rule' in STRATEGY_LABELS; "
            "from lockean_lite.alpaca_credentials import PAPER_ALPACA_URL, PaperEndpointError; "
            "assert PAPER_ALPACA_URL == 'https://paper-api.alpaca.markets'; "
            "assert issubclass(PaperEndpointError, ValueError)",
        ],
        cwd=APP.parents[1], env=env, capture_output=True, text=True, timeout=30,
    )

    assert process.returncode == 0, process.stderr

@pytest.mark.parametrize("cancel_by", ["button", "slider", "upgrade", "option_defaults_upgrade", "trend_filter_upgrade"])
def test_closed_market_queue_requires_explicit_action_and_can_be_cancelled(monkeypatch, cancel_by):
    from lockean_lite.paper_portfolio_snapshot import create_paper_portfolio_snapshot

    now = datetime.now(timezone.utc)
    clock = SimpleNamespace(is_open=False, next_open=now + timedelta(days=1))
    snapshot = create_paper_portfolio_snapshot(account=SimpleNamespace(status="ACTIVE"), positions=())
    client = Mock()
    client.get_account.return_value.id = "paper-account"
    client.get_clock.return_value = clock
    cycle = Mock()
    monkeypatch.setattr(
        "lockean_lite.alpaca_client_factory.create_paper_trading_client", Mock(return_value=client)
    )
    monkeypatch.setattr("lockean_lite.beta_session.run_single_beta_cycle", cycle)
    app = open_demo()
    app.session_state["paper_connection"] = "verified"
    app.session_state["journal_account"] = journal_id("paper-account")
    app.session_state["paper_telemetry"] = (snapshot, clock, [], now)
    app.run()
    assert any("Market is currently closed" in item.value for item in app.info)
    cycle.assert_not_called()

    control(app.button, "Queue 1 Paper Cycle for Next Open").click().run()
    assert not app.exception
    assert app.session_state["queued_paper_cycle"] == clock.next_open
    cycle.assert_not_called()

    if cancel_by == "slider":
        control(app.slider, "Position Cap").set_value(9).run()
    elif cancel_by == "upgrade":
        del app.session_state["option_trailing_policy_v1"]
        app.run()
        assert any("Scheduled actions paused after upgrade" in warning.value for warning in app.warning)
    elif cancel_by in {"option_defaults_upgrade", "trend_filter_upgrade"}:
        marker, warning_text = {
            "option_defaults_upgrade": ("option_risk_defaults_v2", "Review the new option risk defaults"),
            "trend_filter_upgrade": ("bullish_trend_filter_removed", "Review trade direction settings"),
        }[cancel_by]
        app.session_state[marker] = False
        app.run()
        assert any(warning_text in warning.value for warning in app.warning)
    else:
        control(app.button, "Cancel Queued Cycle").click().run()
    assert not app.exception
    assert "queued_paper_cycle" not in app.session_state
    cycle.assert_not_called()

@pytest.mark.parametrize("missing_fields", [
    {"signal_mode", "share_position_cap"},
    {"share_close_account", "share_close_order_hashes"},
    {"risk_sizing_mode", "risk_policy_version", "session_equity", "per_proposal_equity_pct",
     "daily_loss_equity_pct", "enable_auto_tuning"},
])
def test_dashboard_disables_paper_cycles_while_backend_is_outdated(monkeypatch, missing_fields):
    from copy import copy
    from dataclasses import fields, make_dataclass
    from lockean_lite.beta_session import BetaSessionConfig

    legacy_config = make_dataclass("LegacyBetaSessionConfig", [
        (item.name, item.type, copy(item))
        for item in fields(BetaSessionConfig)
        if item.name not in missing_fields
    ])
    cycle = Mock()
    monkeypatch.setattr("lockean_lite.beta_session.BetaSessionConfig", legacy_config)
    monkeypatch.setattr("lockean_lite.beta_session.run_single_beta_cycle", cycle)

    app = open_demo()

    assert not app.exception
    assert any("backend is updating" in notice.value for notice in app.warning)
    assert not any(button.label == "Execute 1 Automated SPY Cycle (Paper)" for button in app.button)
    cycle.assert_not_called()

@pytest.mark.parametrize(("module_name", "attribute"), [
    ("beta_session", "PendingOptionClose"), ("trade_journal", "option_gain_observations"),
])
def test_b7_dashboard_hides_trading_controls_during_backend_refresh(monkeypatch, module_name, attribute):
    import lockean_lite

    monkeypatch.delattr(getattr(lockean_lite, module_name), attribute)
    app = open_demo()

    assert not app.exception
    assert any("backend is updating" in notice.value for notice in app.warning)
    assert not {button.label for button in app.button} & {
        "Execute 1 Automated SPY Cycle (Paper)", "Flatten Open Positions Now", "Start Auto-Session",
    }


@pytest.mark.parametrize(("reason", "status", "message", "count"), [
    ("market_closed", "HOLD", "market is closed", 1),
    ("beta_share_stop_entry_halt", "HOLD", "after a paper share stop", 1),
    ("daily_loss_limit_reached", "HOLD", "Daily loss halt", 1),
    ("session_stop_loss_limit_reached", "HOLD", "confirmed stop-loss", 1),
    ("paper_submission_unconfirmed", "SUBMISSION_UNCONFIRMED", "Submission unconfirmed", 1),
    ("agent_declined_trade", "HOLD", "Maximum cycles reached", 1),
])
def test_auto_session_stops_on_circuit_breaker(monkeypatch, reason, status, message, count):
    clock = SimpleNamespace(
        is_open=True, timestamp=datetime(2024, 1, 3, 15, tzinfo=timezone.utc),
        next_close=datetime(2024, 1, 3, 21, tzinfo=timezone.utc),
    )
    client = Mock()
    client.get_account.return_value.id = "paper-account"
    client.get_clock.return_value = clock
    monkeypatch.setattr(
        "lockean_lite.alpaca_client_factory.create_paper_trading_client", Mock(return_value=client),
    )
    cycle = Mock(return_value=BetaCycleReport(status, reason, "Test report"))
    monkeypatch.setattr("lockean_lite.beta_session.run_single_beta_cycle", cycle)
    app = open_demo()
    app.session_state["paper_connection"] = "verified"
    app.session_state["journal_account"] = journal_id("paper-account")
    app.run()
    control(app.number_input, "Max Cycles").set_value(1 if reason == "agent_declined_trade" else 25).run()
    control(app.button, "Start Auto-Session").click().run()
    assert not app.exception
    assert "active_auto_session" not in app.session_state
    assert message in app.session_state["auto_session_stop"]
    app.run()
    assert cycle.call_count == count


def test_guided_builder_saves_strategy_for_shared_selector():
    app = open_demo()
    control(app.text_input, "Strategy name").set_value("My momentum")
    control(app.selectbox, "Base rule").select("momentum_breakout").run()
    control(app.slider, "Breakout lookback bars").set_value(7)
    control(app.button, "Save Strategy to My Session").click().run()
    assert not app.exception
    assert app.session_state["saved_strategies"]["custom:my momentum"].param_1 == 7
    assert "Custom · My momentum" in control(app.selectbox, "Strategy Selector").options

def test_auto_session_stops_on_fresh_closed_clock_before_submission(monkeypatch):
    now = datetime(2024, 1, 3, 15, tzinfo=timezone.utc)
    client = Mock()
    client.get_clock.side_effect = [
        SimpleNamespace(is_open=True, timestamp=now, next_close=now + timedelta(hours=5)),
        SimpleNamespace(is_open=False, timestamp=now, next_close=now + timedelta(hours=5)),
    ]
    monkeypatch.setattr(
        "lockean_lite.alpaca_client_factory.create_paper_trading_client", Mock(return_value=client),
    )
    cycle = Mock()
    monkeypatch.setattr("lockean_lite.beta_session.run_single_beta_cycle", cycle)
    app = open_demo()
    app.session_state["paper_connection"] = "verified"
    app.session_state["journal_account"] = journal_id("paper-account")
    app.run()
    control(app.button, "Start Auto-Session").click().run()
    assert not app.exception
    assert "market is closed" in app.session_state["auto_session_stop"]
    assert app.session_state["auto_session_progress"].cycles_completed == 0
    cycle.assert_not_called()

@pytest.mark.parametrize(("mode", "title", "excerpt"), [
    ("auto_regime", "Auto-Regime · Adaptive", "Uses ADX to measure trend strength"),
    ("baseline_rule", "SMA Trend Crossover", "Follows steady trends"),
    ("rsi_mean_reversion", "RSI Mean Reversion", "rubber-band stretches"),
    ("momentum_breakout", "Momentum Breakout", "Jumps on strong surges"),
    ("ai_provider", "AI Provider · OpenAI", "Uses AI to weigh recent price action"),
])
def test_strategy_guide_renders_in_live_and_sandbox(mode, title, excerpt):
    app = open_demo()
    app.radio(key="experience_mode").set_value("Advanced Mode").run()
    control(app.selectbox, "Strategy Selector").select(mode).run()
    assert not app.exception
    assert sum(f"What This Strategy Does · {title}" in item.value for item in app.markdown) == 2
    assert sum(excerpt in item.value and "Best Market" in item.value
               and "Watch Out For" in item.value for item in app.markdown) == 2

def test_auto_session_max_cycles_accepts_500_and_defaults_to_390():
    app = open_demo()
    cap = control(app.number_input, "Max Cycles")
    assert cap.value == 390
    assert cap.max == 500
    cap.set_value(500).run()
    assert not app.exception
    assert control(app.number_input, "Max Cycles").value == 500

def test_manual_flatten_and_overnight_guide(monkeypatch):
    flatten = Mock(return_value=BetaCycleReport(
        "MANUAL_FLATTENED", "paper_share_close_submitted", "Alpaca accepted an SH close order.",
    ))
    monkeypatch.setattr("lockean_lite.beta_session.flatten_beta_positions", flatten)
    monkeypatch.setattr("lockean_lite.alpaca_client_factory.create_paper_trading_client", Mock(
        return_value=Mock(get_account=Mock(return_value=SimpleNamespace(id="paper-account"))),
    ))
    app = open_demo()
    assert not app.exception
    assert any("Overnight Protection" in item.value for item in app.markdown)
    assert control(app.toggle, "Auto-Flatten Before Market Close (3:55 PM ET)").value is True
    assert control(app.button, "Flatten Open Positions Now").disabled
    app.session_state["paper_connection"] = "verified"
    app.session_state["journal_account"] = journal_id("paper-account")
    app.run()
    state = {"test-spread": "existing exit state"}
    app.session_state["option_profit_state"] = state
    control(app.button, "Flatten Open Positions Now").click().run()
    assert not app.exception
    flatten.assert_called_once()
    assert flatten.call_args.kwargs["option_profit_state"] == state
    assert app.session_state["live_decisions"][-1][1].status == "MANUAL_FLATTENED"

def test_auto_session_runs_eod_close_before_next_scheduled_cycle(monkeypatch):
    now = datetime(2024, 1, 3, 20, 29, tzinfo=timezone.utc)
    clock = SimpleNamespace(is_open=True, timestamp=now, next_close=now + timedelta(minutes=31))
    client = Mock()
    client.get_account.return_value.id = "paper-account"
    client.get_clock.return_value = clock
    cycle = Mock(side_effect=[
        BetaCycleReport("HOLD", "ai_request_failed", "OpenAI failed."),
        BetaCycleReport("EOD_FLATTENED", "paper_share_close_submitted", "Close submitted."),
    ])
    monkeypatch.setattr("lockean_lite.beta_session.run_single_beta_cycle", cycle)
    monkeypatch.setattr("lockean_lite.alpaca_client_factory.create_paper_trading_client",
                        Mock(return_value=client))
    app = open_demo()
    app.session_state["paper_connection"] = "verified"
    app.session_state["journal_account"] = journal_id("paper-account")
    app.run()
    control(app.selectbox, "Cadence").select(15).run()
    control(app.button, "Start Auto-Session").click().run()
    assert not app.exception
    assert cycle.call_count == 1
    assert "active_auto_session" in app.session_state
    poll = Mock(return_value=None)
    monkeypatch.setattr("lockean_lite.beta_session.monitor_beta_share_exits", poll)
    clock.timestamp = clock.next_close - timedelta(minutes=10)
    app.run()
    assert "active_auto_session" in app.session_state
    assert cycle.call_count == 1
    poll.assert_called_once()
    clock.timestamp = clock.next_close - timedelta(minutes=5)
    app.run()
    assert not app.exception
    assert cycle.call_count == 2
    assert cycle.call_args.kwargs == {
        "eod_only": True, "option_profit_state": app.session_state["option_profit_state"],
    }
    assert "active_auto_session" in app.session_state  # Submission is not a fill.
    assert app.session_state["live_decisions"][-1][1].status == "EOD_FLATTENED"


def test_cancel_open_orders_button_records_result(monkeypatch):
    cancel = Mock(return_value=BetaCycleReport(
        "OPEN_ORDERS_CANCELED", "paper_entry_cancellation_requested", "Cancellation requested.",
    ))
    monkeypatch.setattr("lockean_lite.beta_session.cancel_beta_open_orders", cancel)
    monkeypatch.setattr("lockean_lite.alpaca_client_factory.create_paper_trading_client", Mock(
        return_value=Mock(get_account=Mock(return_value=SimpleNamespace(id="paper-account"))),
    ))
    app = open_demo()
    assert control(app.button, "Cancel Open Orders").disabled
    app.session_state["paper_connection"] = "verified"
    app.session_state["journal_account"] = journal_id("paper-account")
    app.run()
    control(app.button, "Cancel Open Orders").click().run()

    assert not app.exception
    cancel.assert_called_once()
    assert app.session_state["live_decisions"][-1][1].status == "OPEN_ORDERS_CANCELED"


@pytest.fixture
def paper_telemetry_broker(monkeypatch):
    now = datetime(2024, 1, 3, 15, tzinfo=timezone.utc)
    client = Mock()
    client.get_clock.return_value = SimpleNamespace(
        is_open=True, timestamp=now, next_close=now + timedelta(hours=5),
    )
    client.get_account.return_value = SimpleNamespace(
        id="paper-account", status="ACTIVE", equity="100000", last_equity="100000",
    )
    client.get_all_positions.return_value = []
    client.get_orders.return_value = [SimpleNamespace(id="paper-order", status="new")]
    monkeypatch.setattr(
        "lockean_lite.alpaca_client_factory.create_paper_trading_client", Mock(return_value=client),
    )
    return client


@pytest.mark.parametrize(("button", "backend"), [
    ("Execute 1 Automated SPY Cycle (Paper)", "run_single_beta_cycle"),
    ("Flatten Open Positions Now", "flatten_beta_positions"),
    ("Cancel Open Orders", "cancel_beta_open_orders"),
])
def test_paper_action_refreshes_telemetry_even_on_hold(monkeypatch, paper_telemetry_broker, button, backend):
    client = paper_telemetry_broker

    def action(config, **kwargs):
        if backend == "run_single_beta_cycle":
            assert kwargs["profit_state"] is app.session_state["share_profit_state"]
            assert kwargs["option_profit_state"] == app.session_state["option_profit_state"]
        elif backend == "flatten_beta_positions":
            assert kwargs == {"option_profit_state": app.session_state["option_profit_state"]}
        else:
            assert not kwargs
        client.get_account.return_value.equity = "100151"
        client.get_orders.return_value[0].status = "filled"
        return BetaCycleReport("HOLD", "test_hold", "No new order.")

    perform = Mock(side_effect=action)
    monkeypatch.setattr(f"lockean_lite.beta_session.{backend}", perform)
    app = open_demo()
    app.session_state["paper_connection"] = "verified"
    app.session_state["journal_account"] = journal_id("paper-account")
    app.run()
    control(app.button, "Refresh Paper Telemetry").click().run()
    assert app.session_state["paper_telemetry"][0].equity == Decimal("100000")
    control(app.button, button).click().run()
    assert not app.exception
    perform.assert_called_once()
    assert app.session_state["paper_telemetry"][0].equity == Decimal("100151")
    assert any("$100,151.00" in item.value for item in app.markdown)
    assert any("Status" in table.value and "filled" in table.value["Status"].tolist() for table in app.dataframe)


def test_auto_session_refreshes_kpis_positions_and_orders_between_cycles(monkeypatch, paper_telemetry_broker):
    monitor = Mock(return_value=None)
    monkeypatch.setattr("lockean_lite.beta_session.monitor_beta_share_exits", monitor)
    client = paper_telemetry_broker

    def decide(config, *, monitor_share_exits, profit_state, option_profit_state):
        assert monitor_share_exits
        client.get_account.return_value.equity = "100210"
        return BetaCycleReport("HOLD", "test_hold", "No entry.")

    cycle = Mock(side_effect=decide)
    monkeypatch.setattr("lockean_lite.beta_session.run_single_beta_cycle", cycle)
    app = open_demo()
    app.session_state["paper_connection"] = "verified"
    app.session_state["journal_account"] = journal_id("paper-account")
    app.run()
    control(app.button, "Start Auto-Session").click().run()
    assert not app.exception
    assert any("$100,210.00" in item.value for item in app.markdown)

    monitor.reset_mock()
    client.get_clock.return_value.timestamp += timedelta(seconds=10)
    client.get_account.return_value.equity = "100286"
    client.get_all_positions.return_value = [SimpleNamespace(
        symbol="SH", qty="1", asset_class="us_equity", side="long", unrealized_pl="1.25",
    )]
    client.get_orders.return_value[0].status = "filled"
    app.run()

    assert not app.exception
    cycle.assert_called_once()
    monitor.assert_called_once()
    snapshot, _, orders, _ = app.session_state["paper_telemetry"]
    assert (snapshot.equity, snapshot.day_pl, snapshot.unrealized_pl) == (
        Decimal("100286"), Decimal("286"), Decimal("1.25"),
    )
    assert snapshot.positions[0].symbol == "SH"
    assert orders[0]["Status"] == "filled"
    for label, value in [("Current Equity", "$100,286.00"), ("Day P&L", "+$286.00"),
                         ("Unrealized P&L", "+$1.25")]:
        assert any(escape(label) in item.value and value in item.value for item in app.markdown)
    assert any("LOCKEAN SESSION CONTROLS" in item.value for item in app.markdown)
    assert any("Symbol" in table.value and "SH · Inverse S&P 500 Fund (profits when market drops)" in table.value["Symbol"].tolist() for table in app.dataframe)
    assert any("Status" in table.value and "filled" in table.value["Status"].tolist() for table in app.dataframe)


def test_profit_poll_crossing_eod_cutoff_still_flattens(monkeypatch, paper_telemetry_broker):
    client = paper_telemetry_broker
    clock = client.get_clock.return_value
    clock.timestamp = clock.next_close - timedelta(minutes=6)
    cycle = Mock(return_value=BetaCycleReport(
        "EOD_FLATTENED", "paper_share_close_submitted", "Close submitted.",
    ))
    poll = Mock(return_value=None)
    monkeypatch.setattr("lockean_lite.beta_session.run_single_beta_cycle", cycle)
    monkeypatch.setattr("lockean_lite.beta_session.monitor_beta_share_exits", poll)
    app = open_demo()
    app.session_state["paper_connection"] = "verified"
    app.session_state["journal_account"] = journal_id("paper-account")
    app.run()
    control(app.selectbox, "Cadence").select(15).run()
    control(app.button, "Start Auto-Session").click().run()
    cycle.assert_not_called()
    poll.return_value = BetaCycleReport("HOLD", "end_of_day_entry_cutoff", "Cutoff reached.")
    app.run()

    assert not app.exception
    cycle.assert_called_once()
    assert cycle.call_args.kwargs == {
        "eod_only": True, "option_profit_state": app.session_state["option_profit_state"],
    }
    assert "active_auto_session" in app.session_state  # Submission is not a fill.
    assert app.session_state["live_decisions"][-1][1].status == "EOD_FLATTENED"


def test_zero_key_audit_center_shows_historical_paper_ledger():
    app = open_demo()
    app.session_state["dashboard_tab"] = "Decision & Authority Log"
    app.run()

    assert not app.exception
    assert any("Real Sanitized Paper Decisions & Rejections" in heading.value for heading in app.subheader)
    assert any("Verified Pre-R&D Forward-Test Paper Ledger" in heading.value for heading in app.subheader)
    assert any("blocked a new entry while an exit order was open" in panel.label for panel in app.expander)
    ledger, = [table.value for table in app.dataframe if "Approved submissions" in table.value]
    assert len(ledger) == 28
    assert ledger["Date"].iloc[-1] == "2026-10-19"
    assert "DAY15_RISK_ONLY" in ledger["Session"].tolist()


@pytest.mark.parametrize("reason", ["daily_loss_limit_reached", "session_stop_loss_limit_reached", "cap"])
def test_breaker_preserves_exit_only_ticks_for_remaining_positions(monkeypatch, paper_telemetry_broker, reason):
    client = paper_telemetry_broker
    clock = client.get_clock.return_value
    client.get_all_positions.return_value = [
        SimpleNamespace(symbol="SPY240105P00475000", qty=2, asset_class="us_option"),
        SimpleNamespace(symbol="SPY240105P00470000", qty=-2, asset_class="us_option"),
    ]
    cycle = Mock(side_effect=[BetaCycleReport("HOLD", reason, "entry halted"),
                              BetaCycleReport("EOD_FLATTENED", "option_eod_submitted", "verify fills")])
    poll = Mock(return_value=None)
    monkeypatch.setattr("lockean_lite.beta_session.run_single_beta_cycle", cycle)
    monkeypatch.setattr("lockean_lite.beta_session.monitor_beta_share_exits", poll)
    app = open_demo()
    app.session_state["paper_connection"] = "verified"
    app.session_state["journal_account"] = journal_id("paper-account")
    app.run()
    if reason == "cap":
        control(app.number_input, "Max Cycles").set_value(1).run()
    control(app.button, "Start Auto-Session").click().run()
    assert not app.exception
    assert app.session_state["active_auto_session"].exit_only
    clock.timestamp += timedelta(minutes=6)
    app.run()
    poll.assert_called()
    cycle.assert_called_once()
    clock.timestamp = clock.next_close - timedelta(minutes=5)
    app.run()
    assert not app.exception
    assert cycle.call_count == 2
    assert cycle.call_args.kwargs == {
        "eod_only": True, "option_profit_state": app.session_state["option_profit_state"],
    }
    assert app.session_state["active_auto_session"].exit_only


def test_auto_session_keeps_running_after_stop_submission(monkeypatch, paper_telemetry_broker):
    cycle = Mock(side_effect=[
        BetaCycleReport("RISK_STOP_EXIT", "option_stop_loss_submitted", "Waiting for a fill."),
        BetaCycleReport("HOLD", "agent_declined_trade", "No entry."),
    ])
    monkeypatch.setattr("lockean_lite.beta_session.run_single_beta_cycle", cycle)
    monkeypatch.setattr("lockean_lite.beta_session.monitor_beta_share_exits", Mock(return_value=None))
    app = open_demo()
    app.session_state["paper_connection"] = "verified"
    app.session_state["journal_account"] = journal_id("paper-account")
    app.run()
    control(app.button, "Start Auto-Session").click().run()
    assert not app.exception
    assert not app.session_state["active_auto_session"].exit_only
    paper_telemetry_broker.get_clock.return_value.timestamp += timedelta(minutes=6)
    app.run()
    assert not app.exception
    assert cycle.call_count == 2
    assert not app.session_state["active_auto_session"].exit_only



def test_option_tuning_keeps_auto_session_armed_and_reaches_next_cycle(monkeypatch, paper_telemetry_broker):
    cycle = Mock(return_value=BetaCycleReport("HOLD", "test_hold", "No entry."))
    monkeypatch.setattr("lockean_lite.beta_session.run_single_beta_cycle", cycle)
    monkeypatch.setattr("lockean_lite.beta_session.monitor_beta_share_exits", Mock(return_value=None))
    app = open_demo()
    app.session_state["paper_connection"] = "verified"
    app.session_state["journal_account"] = journal_id("paper-account")
    app.run()
    assert control(app.slider, "Position Cap").value == 5
    assert control(app.slider, "Target Profit (%)").value == 30
    assert control(app.slider, "Stop-Loss (%)").value == 25
    limit = control(app.slider, "Max Active Spread Groups")
    assert (limit.min, limit.value, limit.max) == (1, 1, 3)
    assert control(app.slider, "Trailing Profit Lock Starts (%)").value == 8
    assert control(app.slider, "Gain Pullback (percentage points)").value == 4
    control(app.button, "Start Auto-Session").click().run()
    active = app.session_state["active_auto_session"]
    for label, value in (
        ("Position Cap", 4), ("Opening Cooldown (minutes)", 7),
        ("Target Profit (%)", 22), ("Stop-Loss (%)", 13),
        ("Max Stop-Losses Per Day", 4), ("Max Active Spread Groups", 2),
        ("Trailing Profit Lock Starts (%)", 9), ("Gain Pullback (percentage points)", 5),
    ):
        control(app.slider, label).set_value(value).run()
        assert not app.exception
        assert app.session_state["active_auto_session"] == active

    paper_telemetry_broker.get_clock.return_value.timestamp += timedelta(seconds=active.cadence_seconds)
    app.run()
    assert not app.exception
    assert cycle.call_count == 2
    settings = cycle.call_args.args[0]
    assert (settings.max_position_cap, settings.opening_option_cooldown_minutes) == (4, 7)
    assert (settings.option_take_profit_pct, settings.option_stop_loss_pct) == (22, 13)
    assert (settings.max_daily_stop_losses, settings.max_open_option_tranches) == (4, 2)
    assert (settings.option_trailing_activate_pct, settings.option_trailing_drawdown_pct) == (9, 5)

    control(app.selectbox, "Instrument Mode").select("options_only").run()
    assert not app.exception
    assert "active_auto_session" not in app.session_state



@pytest.mark.parametrize(("marker", "warning_text"), [
    ("option_risk_defaults_v2", "Review the new option risk defaults"),
    ("bullish_trend_filter_removed", "Review trade direction settings"),
])
def test_policy_updates_require_auto_session_rearm(monkeypatch, paper_telemetry_broker, marker, warning_text):
    cycle = Mock(return_value=BetaCycleReport("HOLD", "test_hold", "No entry."))
    monkeypatch.setattr("lockean_lite.beta_session.run_single_beta_cycle", cycle)
    monkeypatch.setattr("lockean_lite.beta_session.monitor_beta_share_exits", Mock(return_value=None))
    app = open_demo()
    app.session_state["paper_connection"] = "verified"
    app.session_state["journal_account"] = journal_id("paper-account")
    app.run()
    control(app.button, "Start Auto-Session").click().run()
    cycle.assert_called_once()

    app.session_state[marker] = False
    paper_telemetry_broker.get_clock.return_value.timestamp += timedelta(minutes=5)
    app.run()
    assert not app.exception
    assert "active_auto_session" not in app.session_state
    assert any(warning_text in warning.value for warning in app.warning)
    cycle.assert_called_once()

    control(app.button, "Start Auto-Session").click().run()
    assert not app.exception
    assert "active_auto_session" in app.session_state
    assert cycle.call_count == 2


def test_beginner_walkthrough_is_on_welcome_and_navigation_stays_in_workspace():
    label = "New Here? Open Complete Beginner's Walkthrough"
    app = AppTest.from_file(str(APP), default_timeout=15).run()
    walkthrough = control(app.expander, label)
    instructions = "\n".join(item.value for item in walkthrough.markdown)
    assert not app.exception
    for heading in (
        "Get Free Paper Trading Keys", "Connect & Stay in Simple Mode",
        "Understand Your Built-In Safety Guardrails", "Test Safely Before Auto-Running",
    ):
        assert heading in instructions
    for control_name in (
        "Verify & Launch Workspace", "Per-Proposal Max Loss", "Daily Loss Halt",
        "Daily Stop-Loss Limit", "Lockean Authority", "Execute 1 Automated SPY Cycle (Paper)",
        "Verified Paper Session Explorer",
    ):
        assert control_name in instructions
    assert "https://app.alpaca.markets/signup" in instructions

    control(app.button, "Explore Verified Demo (No Keys)").click().run()
    assert not app.exception
    assert not any(item.label == label for item in app.expander)
    assert not any("New Here? Quick Tour" in item.value for item in app.info)
    assert any("Where to Find It" in item.value for item in app.markdown)
    assert any("Review & Download Results" in item.value for item in app.markdown)


def test_private_trade_history_exports_and_resets(monkeypatch, paper_telemetry_broker, tmp_path):
    from lockean_lite.trade_journal import TradeJournal, journal_id

    client = paper_telemetry_broker
    key = journal_id(client.get_account.return_value.id)
    at = client.get_clock.return_value.timestamp.isoformat()
    store = TradeJournal(tmp_path / "session_journal.jsonl")
    store.append(key, [{"kind": "trade", "event_id": "example", "trade": "example", "at": at,
                        "entry_at": at, "closed_at": at, "net_pnl": "-6", "exit_gain": "-15",
                        "exit_reason": "Loss limit reached", "direction": "Bearish", "strategy": "Trend Following"}])
    app = open_demo()
    app.session_state["paper_connection"] = "verified"
    app.session_state["journal_account"] = journal_id("paper-account")
    app.run()
    control(app.button, "Refresh Paper Telemetry").click().run()
    assert not app.exception
    assert control(app.toggle, "Auto-Adjust Strategy Settings").value is True
    assert {"Download Trade History (CSV)", "Download Trade History (JSON)"}.issubset(
        {item.proto.label for item in app.get("download_button")}
    )
    assert any("What's Working Breakdown" in item.value for item in app.subheader)
    table = next(item.value for item in app.dataframe if "Profit or loss before fees ($)" in item.value)
    assert table["What happened"].tolist() == ["Loss limit reached"]
    assert table["Profit or loss before fees ($)"].tolist() == ["-6"]
    control(app.button, "Reset Today's Stop-Loss Counter").click().run()
    assert not app.exception
    assert app.session_state["stop_loss_reset_at"] == client.get_clock.return_value.timestamp
    control(app.button, "Reset Auto-Adjustments").click().run()
    assert not app.exception
    assert any(row["kind"] == "tuning_reset" for row in store.read(key))



@pytest.mark.parametrize(("operator_mode", "visible"), [(None, False), ("0", False), ("1", True), (" 1 ", True)])
def test_autonomous_profile_control_requires_operator_mode(monkeypatch, operator_mode, visible):
    if operator_mode is None:
        monkeypatch.delenv("LOCKEAN_ENABLE_AUTONOMOUS_PROFILE", raising=False)
    else:
        monkeypatch.setenv("LOCKEAN_ENABLE_AUTONOMOUS_PROFILE", operator_mode)
    app = open_demo()
    app.session_state["paper_connection"] = "verified"
    app.session_state["journal_account"] = journal_id("paper-account")
    app.run()
    assert not app.exception
    assert any(button.label == "Save as Autonomous Profile" for button in app.button) == visible


def test_cli_ownership_disables_live_orders_and_strategy_profile_round_trips(
    paper_telemetry_broker, tmp_path, monkeypatch,
):
    from dataclasses import replace
    from lockean_lite.session_sync import acquire_session, load_profile, save_profile
    from lockean_lite.trade_journal import journal_id

    monkeypatch.setenv("LOCKEAN_ENABLE_AUTONOMOUS_PROFILE", "1")
    account = journal_id(paper_telemetry_broker.get_account().id)
    app = open_demo()
    app.session_state["paper_connection"] = "verified"
    app.session_state["journal_account"] = account
    with acquire_session(tmp_path, account, "cli") as lease:
        lease.run_mutation(lambda: BetaCycleReport("SUBMISSION_UNCONFIRMED", "uncertain", "Unclear"))
        app.run()
        assert not app.exception
        assert any("Autonomous CLI Session Active" in alert.value for alert in app.info)
        assert not any(button.label == "I checked my paper orders" for button in app.button)
        assert control(app.button, "Start Auto-Session").disabled
        assert control(app.button, "Execute 1 Automated SPY Cycle (Paper)").disabled
        assert control(app.button, "Flatten Open Positions Now").disabled
        assert control(app.button, "Cancel Open Orders").disabled
        lease.clear_mutation(lease.mutation_token())
    app.run()
    control(app.button, "Save as Autonomous Profile").click().run()
    assert any("Saved this strategy for the autonomous paper launcher" in item.value for item in app.success)
    profile = load_profile(tmp_path, account)
    assert profile.require_profit_first_trend is False
    assert profile.strategy.base_rule_type == "auto_regime"
    assert profile.instrument_mode == "options_with_sh"
    save_profile(tmp_path, account, replace(profile, require_profit_first_trend=True))
    assert load_profile(tmp_path, account).require_profit_first_trend is True



@pytest.mark.parametrize("journal_fails", [False, True])
def test_dashboard_submitted_order_marker_waits_for_journal(
    tmp_path, monkeypatch, paper_telemetry_broker, journal_fails,
):
    from lockean_lite.session_sync import pending_mutation
    from lockean_lite.trade_journal import TradeJournal

    account = journal_id("paper-account")
    observed = []
    original_append = TradeJournal.append

    def fail_after_submission(self, account_key, rows):
        if any(row.get("status") == "SUBMITTED" for row in rows):
            observed.append(pending_mutation(tmp_path, account_key))
            if journal_fails:
                raise OSError("journal unavailable")
        return original_append(self, account_key, rows)

    monkeypatch.setattr(TradeJournal, "append", fail_after_submission)
    cycle = Mock(return_value=BetaCycleReport("SUBMITTED", "paper_order_submitted", "Accepted", "buy"))
    monkeypatch.setattr("lockean_lite.beta_session.run_single_beta_cycle", cycle)
    app = open_demo()
    app.session_state["paper_connection"] = "verified"
    app.session_state["journal_account"] = account
    app.run()
    control(app.button, "Execute 1 Automated SPY Cycle (Paper)").click().run()
    assert not app.exception
    cycle.assert_called_once()
    assert observed and observed[0]
    assert pending_mutation(tmp_path, account) == (observed[0] if journal_fails else None)
    assert control(app.button, "Execute 1 Automated SPY Cycle (Paper)").disabled == journal_fails



def test_b6_dashboard_saves_percent_profile_for_cli(monkeypatch, tmp_path):
    from lockean_lite.session_sync import load_profile

    monkeypatch.setenv("LOCKEAN_ENABLE_AUTONOMOUS_PROFILE", "1")
    app = open_demo()
    account = journal_id("paper-account")
    app.session_state["paper_connection"] = "verified"
    app.session_state["journal_account"] = account
    app.session_state["risk_equity_sample"] = (Decimal("97000"), datetime.now(timezone.utc))
    app.run()
    control(app.radio, "How to set risk").set_value("equity_pct").run()
    assert any("$970.00 max per trade" in item.value for item in app.caption)
    assert any("fast price jump" in item.value for item in app.caption)
    control(app.slider, "Daily loss limit (% of starting balance)").set_value(3.0).run()
    control(app.slider, "Position Cap").set_value(7).run()
    control(app.button, "Save as Autonomous Profile").click().run()
    assert not app.exception
    saved = load_profile(tmp_path, account)
    assert saved.risk_sizing_mode == "equity_pct"
    assert saved.per_proposal_equity_pct == Decimal("1")
    assert saved.daily_loss_equity_pct == Decimal("3")
    assert saved.max_position_cap == 7
    assert saved.config_settings()["risk_policy_version"] == 2
    assert any(item.label == "Saved auto-trading plan" for item in app.expander)



def test_b6_upgrade_requires_rearming_before_new_risk_limits(monkeypatch):
    cycle = Mock()
    monkeypatch.setattr("lockean_lite.beta_session.run_single_beta_cycle", cycle)
    app = open_demo()
    app.session_state["paper_connection"] = "verified"
    app.session_state["journal_account"] = journal_id("paper-account")
    app.session_state["risk_policy_v2_ready"] = False
    app.session_state["queued_paper_cycle"] = datetime.now(timezone.utc)
    app.run()
    assert not app.exception
    assert "queued_paper_cycle" not in app.session_state
    assert any("Review the new paper risk settings" in item.value for item in app.warning)
    cycle.assert_not_called()


def test_b10_welcome_explains_spy_and_routes_categorized_feedback(monkeypatch):
    buttons = Mock(wraps=st.link_button)
    monkeypatch.setattr(st, "link_button", buttons)
    app = AppTest.from_file(str(APP), default_timeout=15).run()
    assert not app.exception
    welcome = " ".join(item.value for item in app.markdown)
    assert "AI proposes. Lockean validates. Authority decides. Only then may software act." in welcome
    assert "SPY Paper-Trading Beta" in welcome and "liquidity benchmark" in welcome
    assert not control(app.button, "Explore Verified Demo (No Keys)").disabled
    labels = {"Bug Report / Edge Case", "UX Confusion / Onboarding Friction", "Next Requested Asset Beyond SPY"}
    links = dict(call.args for call in buttons.call_args_list if call.args[0] in labels)
    assert links.keys() == labels
    for category, url in links.items():
        parsed = urlsplit(url)
        assert (parsed.netloc, parsed.path) == ("github.com", "/Djcezile/Lockean-lite/issues/new")
        query = parse_qs(parsed.query)
        assert query["title"][0].startswith("[Beta Feedback]")
        assert category in query["body"][0]
    control(app.button, "Explore Verified Demo (No Keys)").click().run()
    assert not app.exception
    assert app.session_state["demo_open"]


ORGANIC_TAGS = {"utm_source": "commercial", "utm_medium": "organic_social", "utm_campaign": "beta_launch"}
CLOUDFLARE_TAGS = {"utm_source": "cloudflare", "utm_medium": "redirect", "utm_campaign": "beta_consolidation"}


@pytest.mark.parametrize("tags", [ORGANIC_TAGS, CLOUDFLARE_TAGS], ids=["organic", "cloudflare"])
def test_b101_launch_tags_are_exact_and_session_only(tags, tmp_path):
    app = AppTest.from_file(str(APP), default_timeout=15)
    app.query_params.update({**tags, "ref": "private-input"})
    app.run()
    assert not app.exception
    assert app.session_state["launch_attribution"] == tags
    app.query_params.update({"utm_campaign": "unrecognized"})
    control(app.button, "Explore Verified Demo (No Keys)").click().run()
    assert not app.exception
    assert app.session_state["launch_attribution"] == tags

    separate_session = AppTest.from_file(str(APP), default_timeout=15).run()
    assert not separate_session.exception
    assert separate_session.session_state["launch_attribution"] == {}
    assert not (tmp_path / "session_journal.jsonl").exists()


@pytest.mark.parametrize(("tags", "override"), [
    (ORGANIC_TAGS, {"utm_medium": "redirect"}),
    (CLOUDFLARE_TAGS, {"utm_campaign": "beta_launch"}),
    (ORGANIC_TAGS, {"utm_source": ["commercial", "commercial"]}),
    (CLOUDFLARE_TAGS, {"utm_medium": ["redirect", "other"]}),
    (ORGANIC_TAGS, {"utm_campaign": None}),
    (CLOUDFLARE_TAGS, {"utm_source": "unknown"}),
], ids=["mixed-medium", "mixed-campaign", "identical-duplicate", "different-duplicate", "missing", "unknown"])
def test_b101_launch_tags_reject_non_exact_tuples(tags, override):
    app = AppTest.from_file(str(APP), default_timeout=15)
    app.query_params.update({key: value for key, value in (tags | override).items() if value is not None})
    app.run()
    assert not app.exception
    assert app.session_state["launch_attribution"] == {}
