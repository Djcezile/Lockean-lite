from datetime import datetime, timedelta, timezone
from decimal import Decimal
from html import unescape
from pathlib import Path
from types import SimpleNamespace

from streamlit.testing.v1 import AppTest

from lockean_lite.beta_session import ShareProfitState
from lockean_lite.decision_report import BetaCycleReport
from lockean_lite.forward_ledger import load_ledger
from lockean_lite.paper_portfolio_snapshot import create_paper_portfolio_snapshot


APP = Path(__file__).resolve().parents[1] / "dashboard" / "app.py"


def widget(elements, label):
    return next(element for element in elements if element.label == label)


def test_value_hero_and_simple_default_render_before_tabs():
    app = AppTest.from_file(str(APP), default_timeout=10).run()
    assert not app.exception
    main = list(app.main)
    hero = next(element for element in app.markdown if "<h1>Lockean Lite</h1>" in element.value)
    assert main.index(hero) < main.index(app.tabs[0])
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
    snapshot = create_paper_portfolio_snapshot(account=account, positions=[position])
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
    app = AppTest.from_file(str(APP), default_timeout=10).run()
    app.session_state["paper_connection"] = "verified"
    app.session_state["paper_telemetry"] = (snapshot, clock, [{"Status": "filled"}], instant)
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
    assert {"Status"} in columns
    raw, = [table.value for table in app.dataframe if "receipt_fingerprint" in table.value.columns]
    assert "inverse_etf_exposure_conflict" in raw["reason"].tolist()
    assert "a" * 64 in raw["receipt_fingerprint"].tolist()
    assert any("ADX 16.4" in (value or "") for value in raw["regime"])


def test_demo_explores_verified_dates_and_decisions_in_both_modes():
    ledger = load_ledger()
    app = AppTest.from_file(str(APP), default_timeout=10).run()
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
    app = AppTest.from_file(str(APP), default_timeout=10).run()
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
