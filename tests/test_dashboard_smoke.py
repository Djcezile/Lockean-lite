from base64 import b64encode
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from html import unescape
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import streamlit as st

from streamlit.testing.v1 import AppTest

from lockean_lite.beta_session import ShareProfitState
from lockean_lite.decision_report import BetaCycleReport
from lockean_lite.forward_ledger import load_ledger
from lockean_lite.paper_portfolio_snapshot import create_paper_portfolio_snapshot


APP = Path(__file__).resolve().parents[1] / "dashboard" / "app.py"


@pytest.fixture(autouse=True)
def private_test_journal(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCKEAN_JOURNAL_PATH", str(tmp_path / "session_journal.jsonl"))
    monkeypatch.delenv("LOCKEAN_JOURNAL_DATABASE_URL", raising=False)


def widget(elements, label):
    return next(element for element in elements if element.label == label)


def demo():
    app = AppTest.from_file(str(APP), default_timeout=15).run()
    return widget(app.button, "Explore Verified Demo (No Keys)").click().run()


def test_value_hero_and_simple_default_render_before_tabs():
    app = AppTest.from_file(str(APP), default_timeout=15).run()
    assert not app.exception
    main = list(app.main)
    hero = next(element for element in app.markdown if "<h1>Lockean Lite</h1>" in element.value)
    assert not app.tabs and main.index(hero) < main.index(app.button[0])
    widget(app.button, "Explore Verified Demo (No Keys)").click().run()
    assert "hard loss cap" in hero.value and "cryptographically signed" in hero.value
    assert app.radio(key="experience_mode").value == "Simple Mode"
    assert any("Recent Authority Approvals & Rejections" in heading.value for heading in app.subheader)
    panel = widget(app.expander, "Customize Risk & Strategy Parameters")
    assert {element.label for element in panel.get("slider")} >= {
        "SH Share Position Cap", "Trailing Stop (%)",
    }
    assert "Per-Proposal Max Loss" not in {element.label for element in panel.get("slider")}
    assert "Daily Loss Halt" not in {element.label for element in panel.get("slider")}


def test_switch_to_advanced_preserves_controls_and_reveals_recorded_details():
    instant = datetime(2024, 1, 3, 15, tzinfo=timezone.utc)
    position = SimpleNamespace(symbol="SH", qty="2", asset_class="us_equity",
                               current_price="34.50", unrealized_pl="-12.50")
    account = SimpleNamespace(status="ACTIVE", equity="99875", last_equity="100000")
    snapshot = create_paper_portfolio_snapshot(account=account, positions=[position, SimpleNamespace(symbol="SPY261218P00670000", qty="1", asset_class="us_option")])
    clock = SimpleNamespace(is_open=True, next_close=instant + timedelta(hours=5))
    rejected = BetaCycleReport(
        "HOLD", "inverse_etf_exposure_conflict", "Raw explanation", authority_status="REJECTED",
        regime="Regime: Choppy (ADX 16.4) → RSI Mean Reversion", receipt_fingerprint="a" * 64,
        stop_distance_per_share="0.6800",
    )
    approved = BetaCycleReport(
        "SUBMITTED", "paper_order_submitted", "Paper submission", authority_status="AUTHORIZED",
        worst_case_principal="69.00",
    )
    app = demo()
    app.session_state["paper_connection"] = "verified"
    app.session_state["paper_telemetry"] = (snapshot, clock, [{"Status": "filled", "Symbol": "SPY261218P00670000", "Class": "mleg"}], instant)
    app.session_state["share_profit_state"] = {"SH": ShareProfitState(
        instant.date(), Decimal("34.10"), Decimal(2), Decimal("34.60"),
        Decimal("0.68"), Decimal("34.20"), Decimal("35"), active_tranches=2,
    )}
    app.session_state["live_decisions"] = [(instant, approved), (instant, rejected)]
    app.run()

    assert not app.exception
    assert any("Authority rejected" in row.value and "conflicts with this trade" in row.value for row in app.text)
    assert any("Authority approved" in row.value and "$69.00" in row.value for row in app.text)
    assert any("Day P&L" in unescape(row.value) and "$-125.00" in row.value for row in app.markdown)
    assert not any("ADX 16.4" in str(table.value) for table in app.dataframe)

    assert sum("SPY Dec 18 $670 Put" in str(table.value) for table in app.dataframe) == 2
    assert all("SPY261218P00670000" not in str(table.value) for table in app.dataframe)
    assert any("Inverse S&P 500 Fund" in str(table.value) for table in app.dataframe)
    assert any("Active Option Spreads" in row.value for row in app.markdown)
    assert "Small-Account Protection (< $25k)" in widget(app.selectbox, "Execution Style").options
    assert "Automatic Market Adaptation (Recommended)" in widget(app.selectbox, "Strategy Selector").options

    widget(app.slider, "SH Share Position Cap").set_value(300)
    widget(app.selectbox, "Strategy Selector").select("momentum_breakout").run()
    app.radio(key="experience_mode").set_value("Advanced Mode").run()
    assert not app.exception
    assert widget(app.selectbox, "Strategy Selector").value == "momentum_breakout"
    assert widget(app.slider, "SH Share Position Cap").value == 300
    assert not any(panel.label == "Customize Risk & Strategy Parameters" for panel in app.expander)
    columns = [set(table.value.columns) for table in app.dataframe]
    assert any({"Stop Floor", "Trailing Peak", "Active Tranches", "Remaining Risk Budget ($)"} <= cols
               for cols in columns)
    assert any({"Symbol", "Unrealized P&L", "Current Price"} <= cols for cols in columns)
    assert {"Status", "Symbol", "Class"} in columns
    assert sum("SPY261218P00670000" in str(table.value) for table in app.dataframe) == 2
    assert "Active Intraday Scalp" in widget(app.selectbox, "Execution Style").options
    assert "Momentum Breakout" in widget(app.selectbox, "Strategy Selector").options
    raw, = [table.value for table in app.dataframe if "receipt_fingerprint" in table.value.columns]
    assert "inverse_etf_exposure_conflict" in raw["reason"].tolist()
    assert "a" * 64 in raw["receipt_fingerprint"].tolist()
    assert any("ADX 16.4" in (value or "") for value in raw["regime"])


def test_demo_explores_verified_dates_and_decisions_in_both_modes():
    ledger = load_ledger()
    app = demo()
    assert not app.exception
    live = app.tabs[0]
    assert any("Read-Only Verified Demo Mode" in item.value for item in live.subheader)
    assert any("including losses and no-trade days" in item.value for item in live.info)
    assert not any("100,480" in row.value or "SYNTHETIC DEMO" in row.value for row in live.markdown)
    dates = app.selectbox(key="verified_date")
    assert dates.options == [day["date"] for day in ledger["days"]]
    assert len(dates.options) == 28
    examples = [row.label for row in live.expander if row.label.startswith("2026-")]
    assert len(examples) == len(ledger["events"]) == 6
    for label, event in zip(examples, ledger["events"]):
        assert label.startswith(f'{event["date"]} · {event["status"].title()} · ')
        assert "See Advanced Mode" not in label
    assert "Approved and submitted" in examples[0]
    assert any("blocked a new entry while an exit order was open" in row.label for row in live.expander)
    assert not any(event["rule"] in row.label for event in ledger["events"] for row in live.expander)
    for date, label, amount in [
        ("2026-09-28", "DAY15_RISK_ONLY", "$-23.10"),
        ("2026-09-21", "DAY10", "+$168.90"),
        ("2026-10-19", "DAY27", "$0.00"),
    ]:
        app.selectbox(key="verified_date").select(date).run()
        assert not app.exception
        rendered = " ".join(unescape(row.value) for row in app.tabs[0].markdown)
        assert label in rendered and amount in rendered
    assert "No entry submissions" in rendered
    app.selectbox(key="verified_date").select("2026-09-11").run()
    app.radio(key="experience_mode").set_value("Advanced Mode").run()
    assert not app.exception
    live = app.tabs[0]
    assert any("does not confirm a fill" in item.value for item in live.caption)
    details = " ".join(row.value for row in live.text)
    for event in ledger["events"]:
        assert event["rule"] in details and event["source_log_sha256"] in details
    day = next(day for day in ledger["days"] if day["date"] == "2026-09-11")
    assert all(digest in details for digest in day["source_log_sha256"])


def test_unverified_demo_locks_all_paper_actions_even_with_keys_typed():
    app = demo()
    for state in ("empty", "typed", "failed"):
        if state == "typed":
            app.text_input(key="paper_key").set_value("test-key")
            app.text_input(key="paper_secret").set_value("test-secret").run()
        elif state == "failed":
            app.session_state["paper_connection"] = "failed"
            app.run()
        assert not app.exception
        for label in ("Execute 1 Automated SPY Cycle (Paper)", "Start Auto-Session",
                      "Flatten Open Positions Now", "Cancel Open Orders"):
            assert widget(app.button, label).disabled
        assert app.selectbox(key="verified_date")
    app.session_state["paper_connection"] = "verified"
    app.run()
    assert not app.exception
    assert not any(item.key == "verified_date" for item in app.selectbox)
    assert not any("100,480" in row.value for row in app.markdown)


def test_landing_requires_explicit_demo_launch(monkeypatch):
    chart = Mock(wraps=st.altair_chart)
    monkeypatch.setattr(st, "altair_chart", chart)
    app = AppTest.from_file(str(APP), default_timeout=10).run()
    assert not app.exception
    assert not app.tabs
    assert [item.label for item in app.expander] == ["New Here? Open Complete Beginner's Walkthrough"]
    assert widget(app.button, "Verify & Launch Workspace").disabled
    widget(app.button, "Explore Verified Demo (No Keys)").click().run()
    assert not app.exception and len(app.tabs) == 3
    spec = chart.call_args.args[0].to_dict()
    points = spec["data"]["values"]
    assert len(points) == 28
    assert points[-1]["cumulative"] == float(sum(Decimal(d["broker_day_pnl_usd"]) for d in load_ledger()["days"]))
    assert widget(app.selectbox, "Cadence").value == 5


@pytest.mark.parametrize("history_available", [True, False])
def test_inline_verification_launches_intraday_chart_in_both_modes(monkeypatch, history_available):
    from lockean_lite import beta_session
    now = datetime(2024, 1, 3, 15, tzinfo=timezone.utc)
    client = Mock()
    client.get_account.return_value = SimpleNamespace(id="paper", status="ACTIVE", equity="99999", last_equity="100000")
    client.get_clock.return_value = SimpleNamespace(is_open=True, timestamp=now, next_close=now + timedelta(hours=6))
    client.get_all_positions.return_value = []
    client.get_orders.return_value = []
    if history_available:
        client.get_portfolio_history.return_value = SimpleNamespace(timestamp=[now.timestamp()-60], equity=[100010])
    else:
        client.get_portfolio_history.side_effect = TimeoutError()
    factory = Mock(return_value=client)
    monkeypatch.setattr("lockean_lite.alpaca_client_factory.create_paper_trading_client", factory)
    monkeypatch.setattr(beta_session, "fetch_spy_market_news", Mock(return_value=beta_session.MarketNews()))
    chart = Mock(wraps=st.altair_chart)
    monkeypatch.setattr(st, "altair_chart", chart)
    app = AppTest.from_file(str(APP), default_timeout=15).run()
    for key in ("paper_key", "paper_secret", "ai_key"):
        app.text_input(key=key).set_value("fake-" + key)
    app.run()
    app.session_state["paper_connection"] = "failed"
    app.session_state["active_auto_session"] = SimpleNamespace()
    app.session_state["queued_paper_cycle"] = now
    app.run()
    assert "active_auto_session" not in app.session_state
    assert "queued_paper_cycle" not in app.session_state
    widget(app.button, "Verify & Launch Workspace").click().run()
    assert not widget(app.button, "Start Auto-Session").disabled
    assert not app.exception
    request = client.get_portfolio_history.call_args.kwargs["history_filter"]
    assert (request.period, request.timeframe) == ("1D", "1Min")
    for mode in ("Simple Mode", "Advanced Mode"):
        app.radio(key="experience_mode").set_value(mode).run()
        assert not app.exception
        for key in ("paper_key", "paper_secret", "ai_key"):
            assert app.text_input(key=key).value == "fake-" + key
        assert not any("<h1>Lockean Lite" in row.value for row in app.markdown)
        assert widget(app.expander, "Guide & Safety Rules")
        assert widget(app.selectbox, "Instrument Mode").value == "options_with_sh"
        assert all(len(row.value.split()) <= 8 for row in app.caption)
        spec = chart.call_args.args[0].to_dict()
        assert spec["layer"][2]["mark"]["strokeDash"] == [5, 4]
        assert spec["layer"][2]["data"]["values"] == [{"baseline": 100000.0}]
        assert spec["layer"][3]["encoding"]["y"]["scale"]["zero"] is False
        assert [layer["mark"]["color"] for layer in spec["layer"][:2]] == ["#10B981", "#EF4444"]
        assert len(app.session_state["equity_ticks"]) == (2 if history_available else 1)
    client.get_account.return_value.equity = "100011"
    client.get_clock.return_value.timestamp += timedelta(seconds=10)
    widget(app.button, "Refresh Paper Telemetry").click().run()
    assert len(app.session_state["equity_ticks"]) == (3 if history_available else 2)
    client.get_portfolio_history.assert_called_once()
    widget(app.button, "Return to landing").click().run()
    assert not app.exception and "equity_ticks" not in app.session_state
    assert app.text_input(key="paper_key").value == ""


def test_slate_navy_palette():
    import tomllib
    theme = tomllib.loads((APP.parents[1] / ".streamlit/config.toml").read_text())["theme"]
    assert theme["backgroundColor"] == "#0B1220"
    assert theme["secondaryBackgroundColor"] == "#131C2E"
    assert theme["primaryColor"] == "#3B82F6" and theme["textColor"] == "#F1F5F9"


@pytest.mark.parametrize("marker,control", [
    ("options_workspace_v1", "Instrument Mode"),
    ("daily_stop_budget_v1", "Max Stop-Losses Per Day"),
])
def test_upgrade_does_not_inherit_auto_consent(monkeypatch, marker, control):
    run_cycle = Mock(side_effect=AssertionError("Old session cannot start a new cycle"))
    monkeypatch.setattr("lockean_lite.beta_session.run_single_beta_cycle", run_cycle)
    factory = Mock(side_effect=AssertionError("No broker call during migration"))
    monkeypatch.setattr("lockean_lite.alpaca_client_factory.create_paper_trading_client", factory)
    app = demo()
    assert app.session_state["adaptive_strategy_selector_v1"]
    del app.session_state[marker]
    app.session_state["active_auto_session"] = SimpleNamespace(cycles_completed=1, max_cycles=25)
    app.session_state["queued_paper_cycle"] = datetime(2024, 1, 3, 15, tzinfo=timezone.utc)
    app.session_state["paper_connection"] = "verified"
    app.run()
    assert not app.exception
    assert any(f"Review {control}" in row.value for row in app.warning)
    assert "active_auto_session" not in app.session_state
    assert "queued_paper_cycle" not in app.session_state
    assert not widget(app.button, "Start Auto-Session").disabled
    run_cycle.assert_not_called()
    factory.assert_not_called()

def test_welcome_brand_and_sidebar_logo():
    app = AppTest.from_file(str(APP), default_timeout=15).run()
    assert not app.exception
    assert not app.sidebar.text_input
    hero = next(row.value for row in app.markdown if "<h1>Lockean Lite</h1>" in row.value)
    logo = APP.parent / "assets" / "lockean_logo.png"
    source = "data:image/png;base64," + b64encode(logo.read_bytes()).decode("ascii")
    assert source in hero
    assert "Autonomous AI Trading with Hard, Cryptographic Risk Guardrails." in hero
    widget(app.button, "Explore Verified Demo (No Keys)").click().run()
    assert not app.exception and len(app.tabs) == 3
    assert any(source in row.value for row in app.sidebar.markdown)


def test_execution_style_and_pdt_counter_in_paper_workspace(monkeypatch):
    from lockean_lite import beta_session
    now = datetime(2024, 1, 3, 15, tzinfo=timezone.utc)
    client = Mock(_base_url="https://paper-api.alpaca.markets")
    client.get.return_value = []
    client.get_account.return_value = SimpleNamespace(id="paper", status="ACTIVE", equity="200", last_equity="200")
    client.get_clock.return_value = SimpleNamespace(is_open=True, timestamp=now, next_close=now + timedelta(hours=6))
    client.get_all_positions.return_value = []
    fill = SimpleNamespace(id="stop", filled_qty="3", filled_at=now, status="filled", symbol="SPY", side="sell",
                           client_order_id="lockean-sl-call-test")
    client.get_orders.side_effect = lambda *, filter: [fill] if filter.status == "all" else []
    client.get_calendar.return_value = [
        SimpleNamespace(date=now.date() - timedelta(days=offset)) for offset in (7, 6, 5, 1, 0)
    ]
    monkeypatch.setattr("lockean_lite.alpaca_client_factory.create_paper_trading_client", Mock(return_value=client))
    monkeypatch.setattr(beta_session, "fetch_spy_market_news", Mock(return_value=beta_session.MarketNews()))
    app = AppTest.from_file(str(APP), default_timeout=15).run()
    app.text_input(key="paper_key").set_value("test-key")
    app.text_input(key="paper_secret").set_value("test-secret")
    app.run()
    widget(app.button, "Verify & Launch Workspace").click().run()
    assert any("Day trades remaining: 3 of 3" in row.value for row in app.caption)
    assert widget(app.slider, "Max Stop-Losses Per Day").value == 1
    assert any("Stop-Losses Used Today: 1 / 1" in row.value for row in app.caption)
    cap = widget(app.slider, "Position Cap")
    assert (cap.value, cap.max) == (5, 25)
    assert widget(app.slider, "Target Profit (%)").value == 30
    assert widget(app.slider, "Stop-Loss (%)").value == 25
    assert not any("New Here?" in row.value for row in app.info)
    assert not any("Complete Beginner" in row.label for row in app.expander)
    widget(app.selectbox, "Execution Style").select("active_scalp").run()
    assert not app.exception
    assert any("Small-Account Protection (< $25k)" in row.value for row in app.markdown)
    client.get_account.return_value.equity = "25000"
    widget(app.button, "Refresh Paper Telemetry").click().run()
    assert not app.exception
    assert any("Active Day-Trading Mode ($25k+)" in row.value for row in app.markdown)
    assert any("Day trades remaining: no Lockean limit." in row.value for row in app.caption)
    slider = widget(app.slider, "Max Stop-Losses Per Day")
    assert (slider.value, slider.min, slider.max) == (3, 1, 5)
    assert any("Stop-Losses Used Today: 1 / 3" in row.value for row in app.caption)
    slider.set_value(4).run()
    assert not app.exception
    assert any("Stop-Losses Used Today: 1 / 4" in row.value for row in app.caption)
