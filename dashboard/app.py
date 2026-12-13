from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
src_path = str(SRC_DIR)
if src_path in sys.path:
    sys.path.remove(src_path)
sys.path.insert(0, src_path)

# A Streamlit rerun can reuse modules from an older installed wheel.
# Preserve checkout modules so their classes and process-wide locks stay shared.
for module_name, module in tuple(sys.modules.copy().items()):
    if module_name != "lockean_lite" and not module_name.startswith("lockean_lite."):
        continue
    module_file = getattr(module, "__file__", None)
    if module_file and Path(module_file).resolve().is_relative_to(SRC_DIR):
        continue
    if module_name in sys.modules and sys.modules[module_name] is module:
        del sys.modules[module_name]
        parent_name, _, child_name = module_name.rpartition(".")
        parent = sys.modules.get(parent_name)
        if parent is not None and vars(parent).get(child_name) is module:
            delattr(parent, child_name)

import csv
import json
import os
import re
import subprocess
from contextlib import contextmanager, nullcontext
from dataclasses import asdict, dataclass, fields, replace
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from functools import lru_cache
from html import escape
from io import StringIO
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import altair as alt
import streamlit as st

from alpaca.data.historical import StockHistoricalDataClient
from alpaca.trading.enums import QueryOrderStatus
from alpaca.trading.requests import GetOrdersRequest
from requests.exceptions import Timeout

from lockean_lite.alpaca_client_factory import create_paper_trading_client
from lockean_lite.backtest_runner import (
    STRATEGY_LABELS, BacktestConfig, StrategyConfig, run_historical_backtest,
)
from lockean_lite import beta_session
from lockean_lite.autonomous_session import DEFAULT_EOD_ENTRY_CUTOFF_MINUTES
from lockean_lite.beta_session import (
    BetaSessionConfig,
    configure_beta_alpaca_timeouts,
    run_single_beta_cycle,
)
from lockean_lite.decision_report import BetaCycleReport
from lockean_lite.forward_ledger import load_ledger
from lockean_lite.paper_portfolio_snapshot import read_live_paper_portfolio_snapshot


NEW_YORK = ZoneInfo("America/New_York")
SAMPLE_BARS = Path(__file__).with_name("sample_spy_bars.csv")
SAMPLE_START = date(2024, 1, 2)
SAMPLE_END = date(2024, 6, 28)
PROTECTED_START = date(2026, 10, 20)
PROTECTED_END = date(2026, 12, 31)
DECISION_LOG_TAB = "Decision & Authority Log"
LIVE_TAB = "Live Control Room"


st.set_page_config(
    page_title="Lockean Lite | Alpaca Paper Control Room",
    page_icon="🔐",
    layout="wide",
    initial_sidebar_state="expanded",
)

INK = "#f4f8fb"
MUTED = "#91a6b8"
PANEL = "#0f1b27"
PANEL_2 = "#122434"
LINE = "#23445b"
BLUE = "#78b9ff"
CYAN = "#69e1dc"
GREEN = "#74e0a4"
RED = "#ff7b7b"
AMBER = "#ffd36f"
BG = "#071018"

st.markdown(
    f"""
    <style>
      .stApp {{ background: {BG}; color: {INK}; }}
      .block-container {{ max-width: 1280px; padding-top: 2.5rem; padding-bottom: 3rem; }}
      #MainMenu, footer {{ visibility: hidden; }}
      .hero {{
        border: 1px solid {LINE}; border-radius: 16px; padding: 22px 24px;
        background: linear-gradient(135deg, {PANEL_2}, {PANEL}); margin-bottom: 14px;
      }}
      .eyebrow {{ color: {CYAN}; font-size: .72rem; letter-spacing: .12em;
        text-transform: uppercase; font-weight: 700; }}
      .hero h1 {{ margin: .25rem 0 .15rem; font-size: 2rem; line-height: 1.1; color: {INK}; }}
      .hero p {{ margin: .25rem 0 0; color: {MUTED}; font-size: .95rem; }}
      .pill {{ display:inline-flex; align-items:center; gap:7px; border:1px solid {LINE};
        border-radius:999px; padding:5px 11px; font-size:.78rem; font-weight:700; }}
      .dot {{ width:8px; height:8px; border-radius:50%; display:inline-block; }}
      .card {{ background:{PANEL}; border:1px solid {LINE}; border-radius:12px;
        padding:14px 16px; min-height:102px; }}
      .label {{ color:{MUTED}; font-size:.7rem; letter-spacing:.08em; text-transform:uppercase; }}
      .value {{ color:{INK}; font-size:1.7rem; font-weight:700; margin-top:5px; line-height:1.1; }}
      .sub {{ color:{MUTED}; font-size:.76rem; margin-top:6px; }}
      .section {{ color:{MUTED}; font-size:.72rem; letter-spacing:.12em; text-transform:uppercase;
        font-weight:700; margin:22px 0 8px; }}
      .proof {{ background:{PANEL}; border:1px solid {LINE}; border-radius:12px; padding:13px 15px; }}
      .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
      div[data-testid="stDataFrame"] {{ border:1px solid {LINE}; border-radius:10px; overflow:hidden; }}
    </style>
    """,
    unsafe_allow_html=True,
)


def money(value: Decimal, *, signed: bool = False) -> str:
    amount = Decimal(value)
    sign = "+" if signed and amount > 0 else ""
    return f"{sign}${amount:,.2f}"


def pct(value: Decimal) -> str:
    amount = Decimal(value) * Decimal("100")
    sign = "+" if amount > 0 else ""
    return f"{sign}{amount:.2f}%"


def pnl_colour(value: Decimal) -> str:
    if value > 0:
        return GREEN
    if value < 0:
        return RED
    return INK


def tile(label: str, value: str, sub: str = "", colour: str = INK) -> str:
    return (
        '<div class="card">'
        f'<div class="label">{escape(label)}</div>'
        f'<div class="value" style="color:{colour}">{escape(value)}</div>'
        f'<div class="sub">{escape(sub)}</div>'
        "</div>"
    )


def order_rows(client) -> list[dict[str, str]]:
    try:
        request = GetOrdersRequest(
            status=QueryOrderStatus.ALL,
            limit=20,
            nested=True,
        )
        orders = client.get_orders(filter=request)
    except Exception:
        return []

    rows: list[dict[str, str]] = []
    for order in orders:
        created = getattr(order, "created_at", None)
        created_text = (
            created.astimezone(NEW_YORK).strftime("%Y-%m-%d %H:%M:%S")
            if created is not None
            else "—"
        )
        status = getattr(order, "status", "")
        status_text = getattr(status, "value", str(status))
        order_class = getattr(order, "order_class", "")
        class_text = getattr(order_class, "value", str(order_class))
        filled_avg = getattr(order, "filled_avg_price", None)
        limit_price = getattr(order, "limit_price", None)
        order_id = str(getattr(order, "id", ""))

        rows.append(
            {
                "Time": created_text,
                "Order": order_id[:8] if order_id else "—",
                "Class": class_text or "—",
                "Status": status_text or "—",
                "Qty": str(getattr(order, "qty", "—")),
                "Limit": str(limit_price) if limit_price is not None else "—",
                "Filled Avg": str(filled_avg) if filled_avg is not None else "—",
            }
        )

    return rows


def advanced_mode() -> bool:
    return st.session_state.get("experience_mode") == "Advanced Mode"


def value_hero() -> None:
    st.markdown(
        """
        <div class="hero">
          <h1>Lockean Lite</h1>
          <p>Paper trading with fixed risk guardrails for retail traders who use algorithms or AI.</p>
          <p><strong>AI proposes the trade. Independent Lockean Authority checks the hard loss cap.
          Only proposals with a cryptographically signed approval can reach Alpaca Paper.</strong></p>
        </div>
        """,
        unsafe_allow_html=True,
    )


PLAIN_DECISIONS = {
    "inverse_etf_exposure_conflict": "An existing position or open order conflicts with this trade.",
    "pyramid_breakeven_not_confirmed": "The first position’s monitored exit threshold has not moved above its entry price.",
    "pyramid_first_tranche_unverified": "The broker records did not verify the first entry.",
    "pyramid_tranche_limit": "The session has already used its permitted add-on.",
    "pyramid_share_cap_exceeded": "The combined position would exceed the share limit.",
    "stale_order_canceled": "An entry order sat unfilled and was canceled.",
    "paper_entry_cancellation_requested": "Paper order cancellation requested. Check the broker’s order status.",
    "paper_order_submitted": "The paper broker accepted the order. A fill is still separate.",
    "paper_share_close_submitted": "The paper broker accepted an exit request. Check the order for a fill.",
    "authorization_granted": "Lockean Authority approved the proposal.",
    "autonomous_contract_quantity_must_be_one": "The proposal exceeded the allowed contract count.",
    "entry_conflicts_with_pending_exit_order": "The system blocked a new entry while an exit order was open.",
    "agent_declined_trade": "The strategy found no trade worth proposing.",
    "baseline_no_trade": "The strategy found no eligible entry.",
    "risk_management_only": "New entries were disabled while the system monitored risk.",
    "profit_first_trend_not_confirmed": "The strategy did not find a clear enough trend to enter.",
    "max_loss_exceeds_limit": "The proposal exceeded the loss cap.",
    "daily_loss_limit_reached": "The account reached its daily loss limit.",
    "session_stop_loss_limit_reached": "A stop-loss fill halted further entries for this session.",
    "beta_share_stop_entry_halt": "A loss-protection exit paused new entries.",
    "post_exit_cooldown": "New entries are temporarily paused after a recent exit.",
    "new_entry_cutoff": "The entry window has closed. Exit monitoring can continue.",
    "end_of_day_entry_cutoff": "The market is too close to its scheduled close for a new entry.",
    "paper_submission_unconfirmed": "The broker did not confirm the order. Check broker orders before retrying.",
    "cycle_interrupted": "The cycle was interrupted. Check broker orders before retrying.",
    "ai_request_failed": "The AI service could not complete this request.",
    "provider_timeout": "A provider took too long to respond.",
    "market_closed": "The market is closed.",
}


def plain_decision(reason: str, fallback: str = "See Advanced Mode for the recorded reason.") -> str:
    return PLAIN_DECISIONS.get(reason, fallback)


def plain_report(report: BetaCycleReport) -> str:
    actions = {
        "RISK_STOP_EXIT": "The broker accepted a loss-protection exit. Check the order for its fill.",
        "TAKE_PROFIT_EXIT": "The broker accepted an exit after the position reached its profit target.",
        "TRAILING_PROFIT_EXIT": "The broker accepted an exit after the price fell back to the monitored threshold.",
        "EOD_FLATTENED": "The broker accepted a close request before the end of the session.",
        "MANUAL_FLATTENED": "The broker accepted your request to close the position.",
        "SIGNAL_FLIP_EXIT": "The broker accepted an exit before a later trade can enter in the other direction.",
        "STALE_ORDER_CANCELED": "An entry order sat unfilled. Check the broker for its cancellation status.",
    }
    return actions.get(report.status) or plain_decision(report.reason)


def authority_summary() -> None:
    with st.container(border=True):
        st.subheader("Recent Authority Approvals & Rejections")
        records = [
            (at, report) for at, report in st.session_state.get("live_decisions", ())
            if report.authority_status in {"AUTHORIZED", "REJECTED"}
        ]
        if records:
            for at, report in reversed(records[-3:]):
                outcome = "Authority approved" if report.authority_status == "AUTHORIZED" else "Authority rejected"
                principal = getattr(report, "worst_case_principal", None)
                detail = f" Combined principal recorded at ${principal}." if principal is not None else ""
                st.text(f"{at:%H:%M %Z} · {outcome}. {plain_report(report)}{detail}")
            return
        st.caption("No Authority decisions recorded in this browser session yet.")
        try:
            days = load_ledger()["days"]
        except (OSError, ValueError):
            return
        submitted = sum(day["approved_submissions"] for day in days)
        rejected = sum(day["rejected"] for day in days)
        losing_days = sum(
            Decimal(day["broker_day_pnl_usd"]) < 0 for day in days if day["broker_day_pnl_usd"] is not None
        )
        st.write(f"Historical paper logs record {submitted} entry submissions, {rejected} rejected cycles, "
                 f"and {losing_days} days with a recorded loss.")
        st.caption("Historical rejection codes do not always identify which check blocked the proposal. "
                   "See the Decision & Authority Log for details.")


def verified_session_explorer() -> None:
    st.subheader("Read-Only Verified Demo Mode (Historical Paper Sessions: Sep 4 – Oct 19, 2026)")
    st.info(
        "Exploring verified historical paper sessions (Sep 4 – Oct 19, 2026, including losses and no-trade days). "
        "Connect free Alpaca Paper API keys in the left sidebar to unlock live paper execution."
    )
    try:
        ledger = load_ledger()
    except (OSError, ValueError):
        st.warning("The historical paper ledger is unavailable.")
        return

    days = {day["date"]: day for day in ledger["days"]}
    with st.container(border=True):
        selected = st.selectbox("Verified paper session", list(days), key="verified_date")
        day = days[selected]
        status = {
            "no_completed_entry_cycles_recorded": "No entry checks completed.",
            "no_entry_submissions_recorded": "No entry submissions were recorded.",
            "paper_entries_submitted": "The system submitted paper entries.",
            "risk_only": "Risk monitoring only. New entries were disabled.",
        }[day["status"]]
        st.markdown(f'**{day["session_label"]}** · {status}')
        pnl = day["broker_day_pnl_usd"]
        basis = {"last_logged_snapshot": "Last logged snapshot", "session_summary": "Session summary"}
        cards = [
            tile("Broker day P&L", money(Decimal(pnl), signed=True) if pnl is not None else "Unknown",
                 basis.get(day["broker_day_pnl_basis"], "Not recorded"),
                 pnl_colour(Decimal(pnl)) if pnl is not None else INK),
            tile("Approved & submitted", str(day["approved_submissions"]), "Paper entries"),
            tile("Held", str(day["held"]), "No entry submitted"),
            tile("Rejected", str(day["rejected"]), "Blocked cycles"),
        ]
        for column, card in zip(st.columns(len(cards)), cards):
            column.markdown(card, unsafe_allow_html=True)
        st.caption(
            f'{day["cycle_attempts"]} attempts · {day["evaluated_cycles"]} evaluated · '
            f'{day["waiting"]} waiting · {day["errors"]} errors. '
            "A submission does not confirm a fill. Broker day P&L can include earlier positions."
        )
        if advanced_mode():
            with st.expander("Session source logs · SHA-256"):
                for digest in day["source_log_sha256"]:
                    st.text(digest)

    st.markdown("**Explore six recorded decisions across all dates**")
    render_historical_events(ledger["events"])


def live_control_room(config: BetaSessionConfig) -> None:
    if st.session_state.get("paper_connection") != "verified":
        reset_cycle_scheduling()
        verified_session_explorer()
        with st.expander("Live paper controls · locked until connection verified"):
            render_strategy_guide(config)
            render_cycle_action(config, None)
        return

    render_strategy_guide(config)
    telemetry = st.session_state.get("paper_telemetry")
    snapshot, clock = telemetry[:2] if telemetry else (None, None)
    market_colour, market_text = paper_market_badge(clock)
    account_status = escape(snapshot.status) if snapshot else "UNAVAILABLE"
    st.markdown(
        f"""
        <div class="hero">
          <div class="eyebrow">ALPACA PAPER • ACCOUNT TELEMETRY</div>
          <h1>Lockean Lite Control Room</h1>
          <p>View your paper account and trigger a single SPY decision.</p>
          <div style="margin-top:12px; display:flex; gap:8px; flex-wrap:wrap;">
            <span class="pill"><span class="dot" style="background:{market_colour}"></span>{market_text}</span>
            <span class="pill"><span class="dot" style="background:{GREEN}"></span>ACCOUNT {account_status}</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if clock and not clock.is_open:
        st.info(
            "Market is currently closed—you can still run historical backtests anytime, "
            "or queue a paper decision cycle for next market open."
        )
    render_cycle_action(config, clock)
    if st.session_state.get("active_auto_session") is not None:
        monitor_auto_session(config)
    else:
        render_paper_telemetry(config)

    st.markdown('<div class="section">SEPARATION OF POWERS</div>', unsafe_allow_html=True)
    st.markdown(
        f"""
        <div class="proof">
          <span style="color:{BLUE};font-weight:700;">AI Agent</span> — judgment only &nbsp;→&nbsp;
          <span style="color:{GREEN};font-weight:700;">Lockean Authority</span> — authorization only &nbsp;→&nbsp;
          <span style="color:{CYAN};font-weight:700;">Execution Gateway</span> — broker access only &nbsp;→&nbsp;
          <span style="color:#c79cff;font-weight:700;">Alpaca Paper</span>
          <div style="color:{MUTED};font-size:.78rem;margin-top:8px;">
            The dashboard starts a cycle. Authority approves eligible proposals and the gateway submits paper orders.
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_market_news(config: BetaSessionConfig) -> None:
    if st.session_state.get("paper_connection") != "verified":
        return
    fetch = getattr(beta_session, "fetch_spy_market_news", None)
    if fetch is None:
        return
    now = datetime.now(NEW_YORK)
    cached = st.session_state.get("paper_market_news")
    if cached is None or now - cached[0] >= timedelta(minutes=1):
        cached = (now, fetch(config))
        st.session_state.paper_market_news = cached
    news = cached[1]
    with st.container(border=True):
        st.subheader("Live Market News & Catalyst")
        if not news.headlines:
            st.caption("No recent SPY headlines available from Alpaca.")
            return
        if news.macro_catalyst:
            st.warning("Potential high-impact macro catalyst detected in recent headlines.")
        else:
            st.caption("No macro catalyst keywords detected in recent headlines.")
        for headline in news.headlines[:3]:
            st.text(headline)


def paper_market_badge(clock) -> tuple[str, str]:
    if clock is None:
        return AMBER, "CLOCK UNAVAILABLE"
    return (GREEN, "MARKET OPEN") if clock.is_open else (AMBER, "MARKET CLOSED")


def render_paper_telemetry(config: BetaSessionConfig) -> None:
    telemetry = st.session_state.get("paper_telemetry")
    if telemetry is None:
        st.warning("Account telemetry is unavailable. Refresh paper telemetry to try again.")
        return
    snapshot, clock, rows, refreshed = telemetry
    market_colour, market_text = paper_market_badge(clock)
    render_market_news(config)
    protection = st.session_state.get("share_profit_state", {})
    open_symbols = {position.symbol for position in snapshot.positions}
    if advanced_mode() and protection.keys() & open_symbols:
        st.markdown("**Intraday Profit Protection**")
        current_prices = {position.symbol: position.current_price for position in snapshot.positions}
        protection_rows = []
        for symbol, state in protection.items():
            if symbol not in open_symbols:
                continue
            row = {"Symbol": symbol, "Stop Floor": money(state.stop_floor),
                   "Trailing Peak": money(state.peak_price), "Take-Profit Target": money(state.target_price)}
            if symbol == "SH":
                row["Active Tranches"] = f"{getattr(state, 'active_tranches', 1)}/{getattr(config, 'max_tranches', 2)}"
                estimate = state.quantity * max(current_prices[symbol], state.entry)
                row["Remaining Risk Budget ($)"] = money(max(Decimal(0), config.maximum_allowed_loss - estimate))
            protection_rows.append(row)
        st.dataframe(protection_rows, hide_index=True, width="stretch")
        st.caption("SH budget uses the last observed price. Authority checks the combined position at the order limit.")

    if not advanced_mode() and protection.keys() & open_symbols:
        for symbol, state in protection.items():
            if symbol in open_symbols:
                name = "Fund that targets market declines" if symbol == "SH" else symbol
                st.caption(f"{name} · Monitored exit threshold {money(state.stop_floor)} · "
                           f"Profit target {money(state.target_price)}. Orders can fill beyond these levels.")

    cols = st.columns(4)
    cards = [
        (
            "Current Equity",
            money(snapshot.equity),
            f"Reference equity {money(snapshot.starting_equity)}",
            INK,
        ),
        (
            "Total P&L",
            money(snapshot.total_pl, signed=True),
            "Compared with reference equity",
            pnl_colour(snapshot.total_pl),
        ),
        (
            "Day P&L",
            money(snapshot.day_pl, signed=True),
            f"vs. previous equity {money(snapshot.last_equity)}",
            pnl_colour(snapshot.day_pl),
        ),
        (
            "Unrealized P&L",
            money(snapshot.unrealized_pl, signed=True),
            "Sum of open positions",
            pnl_colour(snapshot.unrealized_pl),
        ),
    ]
    for col, card in zip(cols, cards):
        with col:
            st.markdown(tile(*card), unsafe_allow_html=True)

    cols = st.columns(4)
    cards = [
        ("Cash", money(snapshot.cash), "Paper account cash", INK),
        ("Buying Power", money(snapshot.buying_power), "Paper account buying power", INK),
        (
            "Options Buying Power",
            money(snapshot.options_buying_power),
            "Available for options",
            INK,
        ),
        (
            "Managed Spreads",
            f"{snapshot.managed_spreads} / {config.max_position_cap}",
            f"{len(snapshot.positions)} open option legs",
            BLUE,
        ),
    ]
    for col, card in zip(cols, cards):
        with col:
            st.markdown(tile(*card), unsafe_allow_html=True)

    st.markdown('<div class="section">OPEN ALPACA POSITIONS</div>', unsafe_allow_html=True)
    if snapshot.positions:
        position_rows = []
        for position in snapshot.positions:
            position_rows.append(
                {
                    "Symbol": position.symbol if advanced_mode() or position.symbol != "SH" else "Fund for market declines",
                    "Qty": str(position.qty),
                    "Market Value": money(position.market_value),
                    "Cost Basis": money(position.cost_basis),
                    "Current Price": money(position.current_price),
                    "Unrealized P&L": money(position.unrealized_pl, signed=True),
                    "Return": pct(position.unrealized_plpc),
                }
            )
        st.dataframe(
            position_rows,
            width="stretch",
            hide_index=True,
        )
    else:
        st.info("No open paper positions.")

    st.markdown('<div class="section">RECENT ALPACA BROKER ORDERS</div>', unsafe_allow_html=True)
    if rows:
        st.dataframe(rows, width="stretch", hide_index=True)
    else:
        st.caption("No recent paper orders.")

    st.markdown('<div class="section">LOCKEAN SESSION CONTROLS</div>', unsafe_allow_html=True)
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.markdown(
            tile(
                "Position Cap",
                f"{config.max_position_cap} spreads",
                f"Up to {getattr(config, 'share_position_cap', 250)} SH shares",
                BLUE,
            ),
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            tile(
                "Per-Proposal Max Loss",
                money(config.maximum_allowed_loss),
                "Enforced by Lockean Authority",
                GREEN,
            ),
            unsafe_allow_html=True,
        )
    with c3:
        st.markdown(
            tile(
                "Daily Loss Halt",
                "-" + money(config.daily_loss_halt),
                "Blocks additional entries",
                RED,
            ),
            unsafe_allow_html=True,
        )
    with c4:
        next_event = "Connect a paper account for market hours"
        if clock:
            if clock.is_open:
                next_event = f"Closes {clock.next_close.astimezone(NEW_YORK):%H:%M %Z}"
            else:
                next_event = f"Opens {clock.next_open.astimezone(NEW_YORK):%m/%d %H:%M %Z}"
        st.markdown(
            tile(
                "Alpaca Clock",
                market_text,
                next_event,
                market_colour,
            ),
            unsafe_allow_html=True,
        )

    if refreshed:
        st.caption(f"Paper telemetry as of {refreshed:%Y-%m-%d %H:%M:%S %Z}")


@contextmanager
def paper_client(config: BetaSessionConfig):
    client = create_paper_trading_client(config.alpaca_key, config.alpaca_secret)
    try:
        configure_beta_alpaca_timeouts(client)
        yield client
    finally:
        client._session.close()


def cancel_queued_cycle() -> None:
    st.session_state.pop("queued_paper_cycle", None)


def stop_auto_session(reason: str = "Stopped because session settings changed.") -> None:
    if st.session_state.pop("active_auto_session", None) is not None:
        st.session_state.auto_session_stop = reason


def reset_cycle_scheduling() -> None:
    cancel_queued_cycle()
    stop_auto_session()


def clear_paper_session() -> None:
    reset_cycle_scheduling()
    for name in ("paper_connection", "paper_telemetry", "paper_market_news", "share_profit_state", "live_decisions", "backtest_result"):
        st.session_state.pop(name, None)


def refresh_paper_connection(config: BetaSessionConfig, *, clock=None) -> None:
    st.session_state.pop("paper_telemetry", None)
    st.session_state.paper_connection = "checking"
    try:
        with paper_client(config) as client:
            if client.get_account().id is None:
                raise ValueError("missing paper account id")
            st.session_state.paper_connection = "verified"
            snapshot = read_live_paper_portfolio_snapshot(trading_client=client)
            protection = st.session_state.get("share_profit_state", {})
            open_quantities = {position.symbol: position.qty for position in snapshot.positions}
            for symbol in tuple(protection):
                quantity = open_quantities.get(symbol)
                state = protection[symbol]
                if quantity is None or (quantity != state.quantity and not getattr(state, 'accepts_add_fill', lambda _: False)(quantity)):
                    del protection[symbol]
            if clock is None:
                clock = client.get_clock()
            st.session_state.paper_telemetry = (
                snapshot, clock, order_rows(client), datetime.now(NEW_YORK),
            )
    except Exception:
        if st.session_state.get("paper_connection") != "verified":
            st.session_state.paper_connection = "failed"


def sidebar_controls() -> BetaSessionConfig:
    with st.sidebar:
        st.header("Paper Account")
        key = st.text_input(
            "Alpaca Paper API Key", type="password", key="paper_key",
            on_change=clear_paper_session,
        )
        secret = st.text_input(
            "Alpaca Paper Secret Key", type="password", key="paper_secret",
            on_change=clear_paper_session,
        )
        openai_key = st.text_input("OpenAI API Key (optional)", type="password", key="ai_key", on_change=reset_cycle_scheduling)
        st.subheader("Risk Limits")
        if not st.session_state.get("share_pyramid_v1"):
            reset_cycle_scheduling()
            st.session_state.share_pyramid_v1 = True
        if not st.session_state.get("daily_loss_slider_v2"):
            reset_cycle_scheduling()
            st.session_state.daily_loss_slider_v2 = True
        proposal_loss = st.slider(
            "Per-Proposal Max Loss", 25, 5000, 150, step=5, format="$%d", on_change=reset_cycle_scheduling,
            help="Caps the full cost of an SH entry. Option spreads retain their $150 ceiling.",
        )
        daily_loss = st.slider("Daily Loss Halt", 50, 10000, 750, step=50, format="$%d", on_change=reset_cycle_scheduling)
        if not st.session_state.get("share_profit_controls_v1"):
            reset_cycle_scheduling()
            st.session_state.share_profit_controls_v1 = True
        take_profit = st.slider("Take-Profit (%)", 0.5, 5.0, 1.5, step=0.1, on_change=reset_cycle_scheduling)
        allow_short = st.toggle(
            "Allow Short Selling (Long + Short)",
            value=True, on_change=reset_cycle_scheduling,
            help="In live paper mode, bearish signals route to bounded-risk inverse ETF SH (ProShares Short S&P 500) to preserve capped-loss safety.",
        )
        auto_flatten = st.toggle(
            "Auto-Flatten Before Market Close (3:55 PM ET)",
            value=True, on_change=reset_cycle_scheduling,
            help="SH targets the inverse of one day’s market move. Its results can differ over multiple days. "
                 "This requests an exit five minutes before the scheduled close when Auto-Session is active.",
        )
        risk_panel = nullcontext() if advanced_mode() else st.expander("Customize Risk & Strategy Parameters")
        with risk_panel:
            position_cap = st.slider(
                "Position Cap", 1, 5, 5, on_change=reset_cycle_scheduling, help="Maximum managed option spreads.",
            )
            share_cap = st.slider("SH Share Position Cap", 1, 1000, 250, on_change=reset_cycle_scheduling)
            trailing_stop = st.slider(
                "Trailing Stop (%)", 0.2, 2.0, 0.4, step=0.1, on_change=reset_cycle_scheduling,
                help="Activates at a 0.5% observed gain. The stop floor then follows the highest observed price.",
            )
            require_trend = st.toggle(
                "Require Profit-First Trend Pre-Filter",
                value=False,
                help="Restrict paper entries to confirmed trend regimes using the full Profit-First market check.",
                on_change=reset_cycle_scheduling,
            )
        config = BetaSessionConfig(
            alpaca_key=key.strip(),
            alpaca_secret=secret.strip(),
            openai_key=openai_key.strip(),
            max_position_cap=position_cap,
            maximum_allowed_loss=Decimal(proposal_loss),
            daily_loss_halt=Decimal(daily_loss),
        )
        if hasattr(config, "take_profit_pct") and hasattr(config, "trailing_stop_pct"):
            config = replace(
                config, take_profit_pct=Decimal(str(take_profit)), trailing_stop_pct=Decimal(str(trailing_stop)),
            )
        if hasattr(config, "share_position_cap"):
            config = replace(config, share_position_cap=share_cap)
        if hasattr(config, "auto_flatten_eod"):
            config = replace(config, auto_flatten_eod=auto_flatten)
        if hasattr(config, "allow_short"):
            config = replace(config, allow_short=allow_short)
        if hasattr(config, "require_profit_first_trend"):
            config = replace(config, require_profit_first_trend=require_trend)
        if st.button("Test Paper Connection", disabled=not (key.strip() and secret.strip())):
            with st.spinner("Checking Alpaca Paper…"):
                refresh_paper_connection(config)

        connection = st.session_state.get("paper_connection")
        if connection == "verified":
            st.success("Paper connection verified")
        elif connection == "failed":
            st.error("Paper connection failed. Check your paper keys and try again.")
        elif key or secret:
            st.info("Enter both paper keys and test the connection.")
        else:
            st.info("Demo mode · no keys needed")
    return config


def welcome() -> None:
    with st.expander(
        "Welcome & 2-Minute Setup Guide",
        expanded=st.session_state.get("paper_connection") != "verified",
    ):
        demo, paper = st.columns(2)
        with demo:
            st.markdown("**Option A · Instant Test Drive**")
            st.write("Explore verified historical paper sessions or run an SMA backtest on built-in synthetic SPY bars. No keys required.")
        with paper:
            st.markdown("**Option B · Full Paper Trading**")
            st.markdown(
                "1. [Create a free Alpaca account](https://app.alpaca.markets/signup) "
                "and switch to **Paper Trading**. Your paper account uses free virtual money.\n"
                "2. Open **API Keys**, choose **Generate New Key**, and copy the Key ID and Secret. "
                "(Note: Alpaca only shows your Secret Key once at creation—click Regenerate "
                "if you only see a Key ID).\n"
                "3. Paste both into the sidebar and select **Test Paper Connection**. "
                "[Add an OpenAI key](https://platform.openai.com/api-keys) for AI backtests "
                "or AI paper decisions. The SMA paper mode works with Alpaca keys alone. "
                "OpenAI usage may incur charges."
            )
    feedback_query = urlencode({
        "title": "[Beta Feedback] ",
        "body": (
            "**Mode Tested:** (Zero-Key Demo / Backtest Sandbox / Live Alpaca Paper)\n\n"
            "**What worked smoothly:**\n\n"
            "**Where I got stuck or saw an issue:**\n\n"
            "**Top feature or strategy request:**\n"
        ),
    })
    st.link_button(
        "Give Beta Feedback",
        f"https://github.com/Djcezile/Lockean-lite/issues/new?{feedback_query}",
        type="primary",
    )


def run_and_record_paper_cycle(config: BetaSessionConfig, *, rerun: bool = True, eod_only: bool = False) -> BetaCycleReport:
    cancel_queued_cycle()
    with st.status("Executing automated SPY decision cycle...", expanded=True):
        st.caption("The cycle follows these stages in order and can stop early at a safety check.")
        st.text("1. Fetching live market evidence & paper account state")
        st.text("2. Generating signal proposal")
        st.text("3. Verifying Lockean Authority & risk caps")
        st.text("4. Routing to Alpaca Paper Execution Gateway")
        try:
            if eod_only:
                report = run_single_beta_cycle(config, eod_only=True)
            elif not rerun:
                report = run_single_beta_cycle(
                    config, monitor_share_exits=True,
                    profit_state=st.session_state.setdefault("share_profit_state", {}),
                )
            else:
                report = run_single_beta_cycle(config)
        except Exception:
            report = BetaCycleReport(
                "SUBMISSION_UNCONFIRMED", "cycle_interrupted",
                "The cycle was interrupted. Check Alpaca paper orders before retrying.",
            )
    record_paper_report(config, report)
    if rerun:
        st.rerun()
    return report


@lru_cache(maxsize=1)
def audit_checkout_sha() -> str | None:
    revision = os.getenv("LOCKEAN_GIT_COMMIT_SHA", "").strip()
    if not revision and (ROOT_DIR / ".git").exists():
        try:
            revision = subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT_DIR, text=True,
                stderr=subprocess.DEVNULL, timeout=2,
            ).strip()
        except (OSError, subprocess.SubprocessError):
            return None
    return revision.lower() if re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", revision) else None


def record_paper_report(config: BetaSessionConfig, report: BetaCycleReport) -> None:
    records = st.session_state.get("live_decisions", ())
    metadata = {item.name for item in fields(report)}
    if {"git_commit_sha", "strategy_mode"}.issubset(metadata):
        report = replace(
            report, git_commit_sha=audit_checkout_sha(),
            strategy_mode="custom" if getattr(config, "strategy", None) else getattr(config, "signal_mode", None),
        )
    st.session_state.live_decisions = (*records[-19:], (datetime.now(NEW_YORK), report))
    if report.status == "SUBMISSION_UNCONFIRMED":
        st.session_state.paper_reconciliation_required = True
    if st.session_state.get("paper_connection") == "verified":
        refresh_paper_connection(config)


@st.fragment(run_every=30)
def monitor_queued_paper_cycle(config: BetaSessionConfig) -> None:
    opening = st.session_state.get("queued_paper_cycle")
    if opening is None:
        return
    if (
        st.session_state.get("paper_connection") != "verified"
        or st.session_state.get("paper_reconciliation_required")
    ):
        cancel_queued_cycle()
        st.rerun()

    now = datetime.now(NEW_YORK)
    if now >= opening + timedelta(minutes=15):
        cancel_queued_cycle()
        st.session_state.paper_queue_expired = True
        st.rerun()
    if now >= opening:
        run_and_record_paper_cycle(config)


STRATEGY_PLAYBOOK = {
    "auto_regime": (
        "Uses ADX to measure trend strength and ATR to measure how much price is moving. "
        "It switches between RSI Mean Reversion in choppy markets, SMA Trend Crossover in steady trends, "
        "and Momentum Breakout when a trend accelerates.",
        "Changing conditions where no single rule fits every market.",
        "The route uses completed bars. With an OpenAI key, live Alpaca headlines can inform an optional "
        "second opinion on the routed signal. Historical replay uses bars only.",
    ),
    "baseline_rule": (
        "Follows steady trends by buying when the short-term average price rises above the longer-term average.",
        "Steady upward or downward trending days.",
        "Choppy, sideways markets where price bounces back and forth (whipsaws).",
    ),
    "rsi_mean_reversion": (
        "Looks for rubber-band stretches: buys when a stock drops too fast and looks oversold, then sells in replay when it bounces back.",
        "Sideways, range-bound, or choppy markets.",
        "Strong market crashes where 'oversold' keeps dropping.",
    ),
    "momentum_breakout": (
        "Jumps on strong surges when price breaks above its recent high.",
        "High-energy news days or strong morning breakouts. This rule evaluates completed bars.",
        "False breakouts that quickly reverse back into the range.",
    ),
    "ai_provider": (
        "Uses AI to weigh recent price action and any custom thesis you provide before proposing a trade.",
        "Mixed conditions where context matters.",
        "Uses OpenAI API credits whenever it requests a recommendation. A backtest can make multiple requests.",
    ),
}


PLAIN_STRATEGIES = {
    "auto_regime": "Adapt to market conditions",
    "baseline_rule": "Follow the trend",
    "rsi_mean_reversion": "Watch for a rebound or reversal",
    "momentum_breakout": "Follow a breakout",
    "ai_provider": "Use an AI recommendation",
}

PLAIN_ADAPTIVE_GUIDE = (
    "Checks whether prices are trending, moving sideways, or moving more sharply than usual. "
    "It then chooses a rule suited to those conditions.",
    "Changing conditions where no single rule fits every market.",
    "Uses completed price bars. Live news can inform a second opinion when an AI key is connected.",
)


def render_strategy_guide(config: BetaSessionConfig) -> None:
    strategy = getattr(config, "strategy", None)
    mode = strategy.base_rule_type if strategy else getattr(config, "signal_mode", "baseline_rule")
    summary, market, caution = (
        PLAIN_ADAPTIVE_GUIDE if mode == "auto_regime" and not advanced_mode() else STRATEGY_PLAYBOOK[mode]
    )
    title = STRATEGY_LABELS[mode] if advanced_mode() else PLAIN_STRATEGIES[mode]
    with st.container(border=True):
        st.markdown(f"**What This Strategy Does · {title}**")
        st.markdown(f"{summary}\n\n**Best Market:** {market}  \n**Watch Out For:** {caution}")
        short_enabled = getattr(config, "allow_short", False) and (strategy is None or strategy.allow_short)
        if short_enabled and not advanced_mode():
            st.caption("The strategy can respond to rising or falling prices. In paper trading, a downward "
                       "signal uses a fund designed to rise when the market falls. It can still lose value.")
        elif short_enabled:
            st.caption("Historical replay can go long on upward signals and short on downward signals. "
                       "In live paper mode, bearish signals route to bounded-risk inverse ETF SH "
                       "(ProShares Short S&P 500) to preserve capped-loss safety.")
        else:
            st.caption("Long-only mode. The strategy can enter longs or stay flat.")
        if strategy:
            st.text(f"Custom strategy: {strategy.strategy_name}")
        if strategy and advanced_mode():
            if mode == "baseline_rule":
                st.caption(f"Fast SMA: {strategy.param_1} bars · Slow SMA: {strategy.param_2} bars")
            elif mode == "rsi_mean_reversion":
                st.caption(
                    f"RSI period: {strategy.param_1} bars · Entry threshold: {strategy.param_2} "
                    f"· Exit threshold: {strategy.exit_threshold}"
                )
            else:
                st.caption(f"Breakout lookback: {strategy.param_1} bars")
            if strategy.custom_ai_instructions.strip():
                st.caption("Your AI thesis")
                st.text(strategy.custom_ai_instructions)


def select_strategy(config: BetaSessionConfig) -> BetaSessionConfig:
    if not st.session_state.get("adaptive_strategy_selector_v1"):
        reset_cycle_scheduling()
        st.session_state.adaptive_strategy_selector_v1 = True
    saved = st.session_state.setdefault("saved_strategies", {})
    labels = {**STRATEGY_LABELS, **{key: f"Custom · {item.strategy_name}" for key, item in saved.items()}}
    selector, builder = st.columns([3, 2])
    mode = selector.selectbox(
        "Strategy Selector", tuple(labels), format_func=labels.__getitem__,
        on_change=reset_cycle_scheduling,
        help="This selection applies to the live paper cycle and the historical sandbox.",
    )
    with builder.expander("Create Custom Strategy (Guided Builder)"):
        with st.expander("Beginner Cheat Sheet: Which Template Should I Pick?"):
            st.markdown(
                "- **SMA Trend Crossover:** Ride a steady trend, like staying on a moving walkway.\n"
                "- **RSI Mean Reversion:** Look for a price that may snap back like a stretched rubber band.\n"
                "- **Momentum Breakout:** Wait for price to break out of its recent range, then follow the move."
            )
        st.write("Start with a built-in rule, adjust its parameters, then save it for this browser session.")
        name = st.text_input("Strategy name", max_chars=60)
        rule = st.selectbox("Base rule", ("baseline_rule", "rsi_mean_reversion", "momentum_breakout"), format_func=STRATEGY_LABELS.__getitem__)
        second = None
        exit_rsi = 55
        if rule == "baseline_rule":
            st.caption("A short average reacts faster. Enter when it is above the long average and exit when it falls back.")
            first = st.slider("Fast SMA bars", 1, 199, 5)
            st.caption("Left reacts faster to recent moves. Right smooths more of the noise.")
            second = st.slider("Slow SMA bars", 2, 200, 20)
            st.caption("Left makes the comparison follow price more closely. Right uses a longer, steadier trend.")
        elif rule == "rsi_mean_reversion":
            st.caption("RSI compares recent gains with losses on a 0–100 scale. A low reading can trigger entry and a higher reading can trigger exit.")
            first = st.slider("RSI period", 1, 200, 14)
            st.caption("Left makes RSI react faster. Right averages more price moves and changes more slowly.")
            second = st.slider("Oversold entry threshold", 1, 49, 30)
            st.caption("Left waits for a deeper drop. Right can signal entry sooner.")
            exit_rsi = st.slider("Exit threshold", 51, 99, 55)
            st.caption("Left takes a smaller bounce as an exit signal. Right waits for a stronger bounce in replay.")
        else:
            st.caption("Enter above the highest price of the prior bars. The historical rule exits below their lowest price.")
            first = st.slider("Breakout lookback bars", 1, 200, 10)
            st.caption("Left compares price with a shorter, easier-to-break range. Right requires a break beyond more history.")
        thesis = st.text_area(
            "Optional AI thesis", max_chars=600,
            help="With an OpenAI key, the AI reviews eligible entry signals using this thesis. Risk gates still apply. Keep credentials out of this field.",
        )
        if st.button("Save Strategy to My Session"):
            try:
                strategy = StrategyConfig(name.strip(), rule, first, second, thesis, exit_rsi)
                saved[f"custom:{name.strip().casefold()}"] = strategy
                reset_cycle_scheduling()
                st.rerun()
            except ValueError as error:
                st.error(str(error))
    if not {"signal_mode", "strategy"}.issubset(item.name for item in fields(config) if item.init):
        return config
    selected = saved.get(mode)
    return replace(config, signal_mode=selected.base_rule_type if selected else mode, strategy=selected)


@dataclass(frozen=True)
class AutoSession:
    cadence_seconds: int
    max_cycles: int
    market_date: date
    cycles_completed: int = 0
    last_run: datetime | None = None


def auto_session_breaker(
    session: AutoSession, *, market_open: bool, report: BetaCycleReport | None = None,
) -> str | None:
    if report is not None:
        if report.status == "SUBMISSION_UNCONFIRMED":
            return "Submission unconfirmed. Review paper orders before continuing."
        if report.status == "RISK_STOP_EXIT":
            return "Paper share risk-stop order submitted. Check broker orders for fills."
        alerts = {
            "beta_share_stop_entry_halt": "Session entry halted after a paper share stop.",
            "session_stop_loss_limit_reached": "Session entry halted after confirmed stop-loss.",
            "daily_loss_limit_reached": "Daily loss halt reached.",
            "market_closed": "Alpaca reports the market is closed.",
            "end_of_day_entry_cutoff": "The end-of-day entry cutoff was reached.",
            "provider_timeout": "A provider timed out.",
            "ai_invalid_response": "OpenAI returned an unusable response.",
            "cycle_unavailable": "The paper cycle could not verify provider state.",
        }
        if report.reason in alerts:
            return alerts[report.reason]
    if not market_open:
        return "Alpaca reports the market is closed."
    if session.cycles_completed >= session.max_cycles:
        return "Maximum cycles reached."
    return None


def read_auto_clock(config: BetaSessionConfig):
    with paper_client(config) as client:
        clock = client.get_clock()
    if clock.timestamp.utcoffset() is None or clock.next_close.utcoffset() is None:
        raise ValueError("Invalid Alpaca clock.")
    return clock


@st.fragment(run_every=10)
def monitor_auto_session(config: BetaSessionConfig) -> None:
    session = st.session_state.get("active_auto_session")
    if session is None:
        return
    if (
        st.session_state.get("dashboard_tab", LIVE_TAB) != LIVE_TAB
        or st.session_state.get("paper_connection") != "verified"
        or st.session_state.get("paper_reconciliation_required")
    ):
        stop_auto_session("The live tab or verified paper connection is no longer active.")
        st.rerun()

    try:
        clock = read_auto_clock(config)
        now = clock.timestamp.astimezone(NEW_YORK)
    except Exception:
        stop_auto_session("Could not verify the Alpaca market clock.")
        st.rerun()

    reason = auto_session_breaker(session, market_open=clock.is_open)
    if reason or now.date() != session.market_date or now >= clock.next_close:
        stop_auto_session(reason or "The current market session ended.")
        st.rerun()

    cutoff = clock.next_close - now <= timedelta(minutes=DEFAULT_EOD_ENTRY_CUTOFF_MINUTES)
    if cutoff and not config.auto_flatten_eod:
        stop_auto_session("The end-of-day entry cutoff was reached.")
        st.rerun()

    entries_closed = clock.next_close - now <= timedelta(minutes=config.new_entry_cutoff_minutes)
    due = session.last_run is None or now >= session.last_run + timedelta(seconds=session.cadence_seconds)
    if cutoff or (due and not entries_closed):
        session = replace(session, cycles_completed=session.cycles_completed + 1, last_run=now)
        st.session_state.active_auto_session = session
        st.session_state.auto_session_progress = session
        report = run_and_record_paper_cycle(config, rerun=False, eod_only=cutoff)
        if not cutoff and config.auto_flatten_eod and report.reason == "end_of_day_entry_cutoff":
            cutoff = True
            report = run_and_record_paper_cycle(config, rerun=False, eod_only=True)
        reason = auto_session_breaker(session, market_open=True, report=report)
        if reason or cutoff:
            stop_auto_session(reason or report.message)
        st.rerun()

    protection = st.session_state.setdefault("share_profit_state", {})
    # Poll exits on the fragment's 10-second cadence, independently of entry cycles.
    report = beta_session.monitor_beta_share_exits(config, protection)
    if report is not None:
        if config.auto_flatten_eod and report.reason == "end_of_day_entry_cutoff":
            report = run_and_record_paper_cycle(config, rerun=False, eod_only=True)
            stop_auto_session(report.message)
            st.rerun()
        reason = auto_session_breaker(session, market_open=True, report=report)
        if report.status != "HOLD" or reason:
            record_paper_report(config, report)
        if reason:
            stop_auto_session(reason)
            st.rerun()
        if report.status in {"TRAILING_PROFIT_EXIT", "TAKE_PROFIT_EXIT"}:
            st.success(f"{report.status} · {report.message}" if advanced_mode() else plain_report(report))
    if report is None or report.status == "HOLD":
        refresh_paper_connection(config, clock=clock)
    if st.session_state.get("paper_connection") != "verified":
        stop_auto_session("Could not verify the paper connection while refreshing telemetry.")
        st.rerun()
    st.success(f"RUNNING · Cycle {session.cycles_completed}/{session.max_cycles}")
    if entries_closed:
        st.caption("New entries are closed. Auto-Session is monitoring exits.")
    if session.last_run:
        st.caption(f"Last run {session.last_run:%b %d %H:%M:%S %Z}")
    render_paper_telemetry(config)


def render_auto_session(config: BetaSessionConfig, *, blocked: bool) -> None:
    with st.container(border=True):
        st.subheader("Continuous Auto-Session (Active Tab)")
        st.caption(
            "Keep this browser tab open and remain on Live Control Room—switching tabs stops the active loop."
            " This means tabs within the dashboard. A connected browser tab can still run in the background."
        )
        running = st.session_state.get("active_auto_session") is not None
        cadence = st.selectbox("Cadence", (1, 5, 15), format_func=lambda value: (
            "Every 1 min" if value == 1 else f"Every {value} mins"
        ), disabled=running)
        cap = st.number_input("Max Cycles", min_value=1, max_value=500, value=390, disabled=running)
        if running:
            if st.button("Stop Auto-Session"):
                stop_auto_session("Stopped by tester.")
                st.rerun()
        else:
            can_start = not blocked and not st.session_state.get("queued_paper_cycle")
            if st.button("Start Auto-Session", disabled=not can_start) and can_start:
                try:
                    clock = read_auto_clock(config)
                    if not clock.is_open or clock.timestamp >= clock.next_close:
                        st.info("Alpaca reports the market is closed.")
                    else:
                        session = AutoSession(
                            cadence * 60, cap, clock.timestamp.astimezone(NEW_YORK).date(),
                        )
                        st.session_state.active_auto_session = session
                        st.session_state.auto_session_progress = session
                        st.session_state.pop("auto_session_stop", None)
                        st.rerun()
                except Exception:
                    st.error("Could not verify the Alpaca market clock.")
            reason = st.session_state.get("auto_session_stop")
            if reason:
                session = st.session_state.auto_session_progress
                st.info(f"STOPPED · Cycle {session.cycles_completed}/{session.max_cycles} · {reason}")
                if session.last_run:
                    st.caption(f"Last run {session.last_run:%b %d %H:%M:%S %Z}")


def open_decision_log() -> None:
    st.session_state.dashboard_tab = DECISION_LOG_TAB


def position_lifecycle_guide() -> None:
    with st.expander("How Positions Open, Flip & Close (Overnight Protection)"):
        if not advanced_mode():
            st.write(
                "The app checks loss and profit thresholds while Auto-Session runs. It stops new entries "
                "30 minutes before the scheduled close and can request an exit five minutes before close. "
                "An open order can delay a close. Prices can move beyond a monitored threshold before an order fills."
            )
            return
        st.markdown(
            "1. **Bullish signal → SPY upside exposure.** The beta uses a defined-risk SPY call spread "
            "for eligible bullish signals.\n"
            "2. **Bearish signal → Buy SH shares.** SH targets the inverse of the S&P 500’s daily move. "
            "A cash-funded buy caps the investment loss at its purchase cost. Auto-Session can add one "
            "SH tranche when the original stop floor is above its entry and the combined buy fits the "
            "share and principal caps. Its initial order reserves part of that capacity.\n"
            "3. **Signal flip → Close the opposite shares first.** The app requests a close and waits "
            "for the broker to clear the position and order before a later cycle can enter the other side.\n"
            "4. **Intraday exits.** Auto-Session monitors the ATR loss stop and your take-profit target. "
            "After a 0.5% observed gain, the floor rises to at least two cents above entry and follows "
            "the observed peak. Prices can move past these levels before a tick or fill.\n"
            "5. **End-of-day or manual exit.** New entries stop 30 minutes before the scheduled close, "
            "usually 3:30 PM ET. With Auto-Session active, the app checks for SPY and SH "
            "shares five minutes before the scheduled close, usually 3:55 PM ET. You can also click "
            "**Flatten Open Positions Now** during market hours. Conflicting pending orders can block "
            "a close. Check Recent Broker Orders for fills before assuming you’re flat."
        )


def render_cycle_action(config: BetaSessionConfig, clock) -> None:
    # A Cloud source refresh can briefly leave an older backend in memory.
    if not {"signal_mode", "strategy", "require_profit_first_trend", "allow_short", "auto_flatten_eod", "stale_entry_cancel_seconds", "share_position_cap", "take_profit_pct", "trailing_stop_pct", "new_entry_cutoff_minutes", "post_exit_cooldown_seconds", "max_tranches"}.issubset(item.name for item in fields(config) if item.init):
        reset_cycle_scheduling()
        st.warning("The paper cycle backend is updating. Refresh after the app restarts.")
        return
    connected = st.session_state.get("paper_connection") == "verified"
    if st.session_state.get("paper_reconciliation_required"):
        st.warning("The previous order outcome is unconfirmed. Check your Alpaca paper orders before continuing.")
        if st.button("I checked my paper orders"):
            st.session_state.paper_reconciliation_required = False
            st.rerun()

    needs_openai = config.signal_mode == "ai_provider" and not config.openai_key
    blocked = not connected or needs_openai or st.session_state.get("paper_reconciliation_required", False)
    cycle_disabled = blocked or st.session_state.get("active_auto_session") is not None
    st.caption(
        "Runs one complete autonomous loop: Live SPY Market Data → Signal Proposal → "
        "Lockean Authority & Risk Check → Alpaca Paper Order Submission (if approved)."
    )
    execute, flatten, cancel = st.columns(3)
    if execute.button("Execute 1 Automated SPY Cycle (Paper)", type="primary", disabled=cycle_disabled) and not cycle_disabled:
        run_and_record_paper_cycle(config)
    exit_locked = not connected or st.session_state.get("paper_reconciliation_required", False)
    if flatten.button(
        "Flatten Open Positions Now",
        disabled=exit_locked,
    ) and not exit_locked:
        reset_cycle_scheduling()
        with st.spinner("Requesting paper share closes…"):
            report = beta_session.flatten_beta_positions(config)
        record_paper_report(config, report)
        st.rerun()

    if cancel.button(
        "Cancel Open Orders",
        help="Requests cancellation of unfilled SPY and SH paper entries. Exit orders are left in place.",
        disabled=exit_locked,
    ) and not exit_locked:
        reset_cycle_scheduling()
        with st.spinner("Requesting paper order cancellations…"):
            report = beta_session.cancel_beta_open_orders(config)
        record_paper_report(config, report)
        st.rerun()

    position_lifecycle_guide()
    render_auto_session(config, blocked=blocked)
    blocked = blocked or st.session_state.get("active_auto_session") is not None

    if st.session_state.get("live_decisions"):
        _, last = st.session_state.live_decisions[-1]
        text = f"{last.message} ({last.reason})"
        if not advanced_mode():
            if last.status == "SUBMISSION_UNCONFIRMED":
                st.warning(plain_decision(last.reason, "The order result is unclear. Check broker orders."))
            elif last.authority_status == "REJECTED":
                st.warning("Authority rejected this proposal. " + plain_decision(last.reason))
            else:
                st.info(plain_report(last))
        elif last.status == "SUBMITTED":
            st.success(f"EXECUTED · {text} Fill status is in Recent Broker Orders.")
        elif last.status in ("EOD_FLATTENED", "SIGNAL_FLIP_EXIT", "MANUAL_FLATTENED",
                         "STALE_ORDER_CANCELED", "OPEN_ORDERS_CANCELED", "RISK_STOP_EXIT", "TAKE_PROFIT_EXIT", "TRAILING_PROFIT_EXIT"):
            st.success(f"{last.status} · {text}")
        elif last.status == "SUBMISSION_UNCONFIRMED":
            st.warning(f"SUBMISSION_UNCONFIRMED · {text}")
        else:
            st.info(f"HOLD · {text}")
        st.button("View Decision & Authority Log", on_click=open_decision_log)
    if connected and needs_openai:
        st.caption("Add an OpenAI API key or choose a deterministic strategy to run a paper cycle.")

    opening = st.session_state.get("queued_paper_cycle")
    if opening is not None:
        st.info(f"One paper cycle queued for {opening:%a %b %d at %H:%M %Z}. Keep this session open.")
        if st.button("Cancel Queued Cycle"):
            cancel_queued_cycle()
            st.rerun()
        monitor_queued_paper_cycle(config)
    elif connected and clock and not clock.is_open:
        if st.button("Queue 1 Paper Cycle for Next Open", disabled=blocked):
            with st.spinner("Checking the next market open…"):
                try:
                    with paper_client(config) as client:
                        latest_clock = client.get_clock()
                    next_open = latest_clock.next_open
                    if latest_clock.is_open or next_open <= datetime.now(NEW_YORK):
                        st.info("The market clock changed. Refresh paper telemetry before queuing.")
                    else:
                        st.session_state.queued_paper_cycle = next_open.astimezone(NEW_YORK)
                        st.rerun()
                except Exception:
                    st.error("Could not verify the next market open. Try refreshing paper telemetry.")
        st.caption("The queue runs once while this browser session stays connected, or expires 15 minutes after the open.")
    if st.session_state.pop("paper_queue_expired", False):
        st.warning("The queued cycle expired. Run a new cycle manually.")
    if connected and st.button("Refresh Paper Telemetry"):
        refresh_paper_connection(config)
        st.rerun()


def backtest_sandbox(config: BetaSessionConfig) -> None:
    st.caption("Simulated historical replay only — does not modify your live Alpaca Paper account balance.")
    connected = st.session_state.get("paper_connection") == "verified"
    source_options = ["Built-in SPY sample"]
    if connected:
        source_options.append("Alpaca IEX")
    source = st.radio("Data Source", source_options, horizontal=True)
    sample = source == "Built-in SPY sample"
    today = datetime.now(NEW_YORK).date()
    latest = today - timedelta(days=1)
    ticker = st.text_input("Ticker", value="SPY", disabled=sample, key=f"ticker_{sample}")
    dates = st.columns(2)
    start = dates[0].date_input(
        "Start Date", SAMPLE_START, max_value=SAMPLE_END if sample else latest,
        min_value=SAMPLE_START if sample else date(2016, 1, 1), key=f"start_{sample}",
    )
    end = dates[1].date_input(
        "End Date", SAMPLE_END, max_value=SAMPLE_END if sample else latest,
        min_value=SAMPLE_START if sample else date(2016, 1, 1), key=f"end_{sample}",
    )
    cash, slippage, fees = st.columns(3)
    initial = cash.number_input("Initial Cash ($)", min_value=100.0, value=10000.0, step=100.0)
    slip = slippage.number_input("Slippage (bps)", min_value=0.0, max_value=999.0, value=5.0)
    fee = fees.number_input("Fee per Order ($)", min_value=0.0, value=0.0, step=0.25)
    mode = getattr(config, "signal_mode", "baseline_rule")
    if mode == "ai_provider" and not config.openai_key:
        st.caption("Add an OpenAI API key in the sidebar to run AI backtests.")

    if st.button(
        "Run Historical Backtest", type="primary",
        disabled=mode == "ai_provider" and not config.openai_key,
    ):
        st.session_state.pop("backtest_result", None)
        if start > end:
            st.error("Start Date must be on or before End Date.")
            return
        if not sample and start <= PROTECTED_END and end >= PROTECTED_START:
            st.error("Choose dates outside the protected research window from Oct 20 to Dec 31, 2026.")
            return
        run_config = BacktestConfig(
            initial_cash=Decimal(str(initial)),
            slippage_bps=Decimal(str(slip)),
            fee_per_order=Decimal(str(fee)),
            allow_short=getattr(config, "allow_short", False),
        )
        args = {
            "start": datetime.combine(start, time.min, tzinfo=NEW_YORK),
            "end": datetime.combine(end, time.max, tzinfo=NEW_YORK),
            "signal_mode": mode,
            "strategy": getattr(config, "strategy", None),
            "config": run_config,
            "openai_api_key": config.openai_key or None,
        }
        try:
            with st.spinner("Replaying completed bars…"):
                if sample:
                    result = run_historical_backtest("SPY", sample_csv=SAMPLE_BARS, **args)
                else:
                    data = StockHistoricalDataClient(config.alpaca_key, config.alpaca_secret)
                    try:
                        configure_beta_alpaca_timeouts(data)
                        result = run_historical_backtest(ticker.strip().upper(), client=data, **args)
                    finally:
                        data._session.close()
        except (Timeout, TimeoutError):
            st.error("The data provider timed out. Try a shorter date range.")
            return
        except Exception:
            st.error("The backtest could not complete. Check the ticker, dates, and provider credentials.")
            return
        if not result.equity_curve:
            st.warning("No bars were available for this ticker and date range.")
            return
        st.session_state.backtest_result = (source, "SPY" if sample else ticker.strip().upper(), result)
        st.rerun()

    backtest = st.session_state.get("backtest_result")
    if backtest:
        label, symbol, result = backtest
        st.caption(f"{symbol} · {label} · {result.strategy_name}")
        metrics = st.columns(3)
        metrics[0].metric("Total Return", f"{result.total_return_pct:.2f}%")
        metrics[1].metric("Max Drawdown", f"{result.max_drawdown_pct:.2f}%")
        win_rate = "—" if result.win_rate_pct is None else f"{result.win_rate_pct:.2f}%"
        metrics[2].metric("Win Rate", win_rate)
        summary = result.to_dict()
        equity_line = alt.Chart(alt.Data(values=summary["equity_curve"])).mark_line(
            color=CYAN,
        ).encode(
            x=alt.X("timestamp:T", title="Date"),
            y=alt.Y("equity:Q", title="Portfolio Equity", scale=alt.Scale(zero=False),
                    axis=alt.Axis(format="$,.2f")),
            tooltip=[
                alt.Tooltip("timestamp:T", title="Date", format="%b %d, %Y"),
                alt.Tooltip("equity:Q", title="Equity", format="$,.2f"),
            ],
        )
        initial_cash_line = alt.Chart(
            alt.Data(values=[{"equity": summary["initial_cash"]}]),
        ).mark_rule(color=MUTED, strokeDash=[4, 4], opacity=0.65).encode(
            y=alt.Y("equity:Q", scale=alt.Scale(zero=False)),
        )
        st.altair_chart(equity_line + initial_cash_line, width="stretch")
        st.subheader("Simulated Trade Fills")
        if summary["trade_log"]:
            st.dataframe(summary["trade_log"], hide_index=True)
        else:
            st.caption("No simulated orders filled in this run.")


def paper_audit_exports(records) -> tuple[str, str]:
    # Export structured decision provenance. Free text and broker order IDs stay in the session view.
    rows = [{
        "time": at.isoformat(),
        "git_commit_sha": getattr(report, "git_commit_sha", None),
        "strategy_mode": getattr(report, "strategy_mode", None),
        "detected_regime": report.regime,
        "status": report.status,
        "reason": report.reason,
        "authority_status": report.authority_status,
        "authority_rules_evaluated": list(getattr(report, "authority_rules_evaluated", ())),
        "receipt_fingerprint": getattr(report, "receipt_fingerprint", None),
    } for at, report in records]
    jsonl = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    if not rows:
        return jsonl, ""
    output = StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=list(rows[0]))
    writer.writeheader()
    for row in rows:
        cells = {key: json.dumps(value) if isinstance(value, list) else str(value or "")
                 for key, value in row.items()}
        writer.writerow({
            key: "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value
            for key, value in cells.items()
        })
    return jsonl, output.getvalue()


def render_historical_events(events) -> None:
    st.caption(
        "Examples from historical beta logs. The logs record cycle outcomes and rule codes "
        "but do not identify LockeanAuthority as the source of each rejection."
    )
    for event in events:
        reason = event["rule"]
        if not advanced_mode():
            if reason == "paper_order_submitted":
                reason = "Approved and submitted. The log does not specify why it passed or confirm a fill."
            elif reason == "autonomous_contract_quantity_must_be_one":
                reason = "The proposal did not meet the one-contract rule."
            else:
                reason = plain_decision(reason)
        with st.expander(f'{event["date"]} · {event["status"].title()} · {reason}'):
            if advanced_mode():
                st.text(f'Logged rule: {event["rule"]}')
                st.text(f'Source log SHA-256: {event["source_log_sha256"]}')
                st.caption(f'Log line {event["source_line"]}')
            else:
                st.write(reason)


def render_forward_ledger() -> None:
    try:
        ledger = load_ledger()
    except (OSError, ValueError):
        st.warning("The historical paper ledger is unavailable.")
        return

    st.subheader("Real Sanitized Paper Decisions & Rejections")
    render_historical_events(ledger["events"])

    st.subheader("Verified Pre-R&D Forward-Test Paper Ledger (Sep 4–Oct 19, 2026)")
    st.caption(
        "Historical paper-session records, separate from simulated backtests. The ledger covers dates "
        "with supplied logs. SHA-256 hashes link rows to source files. A submitted order does not "
        "confirm a fill. Blank values mean the source did not establish the figure."
    )
    st.dataframe([{
        "Date": day["date"],
        "Session": day["session_label"],
        "Status": day["status"].replace("_", " "),
        "Attempts": day["cycle_attempts"],
        "Evaluated": day["evaluated_cycles"],
        "Approved submissions": day["approved_submissions"],
        "Held": day["held"],
        "Rejected": day["rejected"],
        "Waiting": day["waiting"],
        "Errors": day["errors"],
        "Broker day P&L ($)": day["broker_day_pnl_usd"],
        "Broker P&L source": (day["broker_day_pnl_basis"] or "").replace("_", " "),
        "Net equity change ($)": day["net_equity_change_usd"],
        "All-in net P&L ($)": day["all_in_net_pnl_usd"],
    } for day in ledger["days"]], hide_index=True, width="stretch")


def decision_log() -> None:
    st.subheader("Paper Decisions")
    recent = st.session_state.get("live_decisions", ())
    if recent:
        if advanced_mode():
            st.dataframe(
                [{"time": at.isoformat(), **asdict(report)} for at, report in reversed(recent)],
                hide_index=True,
            )
            st.caption("Receipt fingerprints identify the signed proposal when available. Rule details reflect recorded Authority outcomes.")
        else:
            st.dataframe([{
                "Time": at.isoformat(),
                "Decision": plain_report(report),
                "Authority": {"AUTHORIZED": "Approved", "REJECTED": "Rejected"}.get(
                    report.authority_status, "No Authority decision",
                ),
            } for at, report in reversed(recent)], hide_index=True)
        jsonl, csv_content = paper_audit_exports(recent)
        st.download_button(
            "Download Forensic Audit Log (JSONL)", jsonl, "paper-audit.jsonl", "application/x-ndjson",
        )
        st.download_button("Download CSV", csv_content, "paper-audit.csv", "text/csv")
    else:
        st.caption("Run a paper cycle to see its decision and authority outcome here.")
        render_forward_ledger()
    st.subheader("Backtest Decisions")
    backtest = st.session_state.get("backtest_result")
    if backtest:
        _, symbol, result = backtest
        st.caption(f"{symbol} · {result.strategy_name}")
        rows = result.to_dict()["decisions"]
        for row in rows:
            row["authority"] = (
                ("AUTHORIZED" if row["status"] == "FILLED" else "REJECTED")
                if row.pop("authority_reached") else "NOT_REACHED"
            )
        if not advanced_mode():
            rows = [{"Time": row["as_of"], "Action": row["signal"].title(), "Outcome": row["status"].replace("_", " ").title(),
                     "Authority": row["authority"].replace("_", " ").title(),
                     "Explanation": plain_decision(row["reason"])} for row in rows]
        st.dataframe(list(reversed(rows)), hide_index=True)
    else:
        st.caption("Run a backtest to inspect the signals and simulated authority outcomes.")


value_hero()
st.radio("Experience Mode", ("Simple Mode", "Advanced Mode"), horizontal=True, key="experience_mode")
config = sidebar_controls()
if not advanced_mode():
    authority_summary()
welcome()
config = select_strategy(config)
live, sandbox, log = st.tabs(
    [LIVE_TAB, "Strategy Backtest Sandbox", DECISION_LOG_TAB],
    key="dashboard_tab", on_change="rerun",
)
if st.session_state.get("dashboard_tab", LIVE_TAB) != LIVE_TAB:
    stop_auto_session("Stopped because the Live Control Room tab was left.")
with live:
    live_control_room(config)
with sandbox:
    render_strategy_guide(config)
    backtest_sandbox(config)
with log:
    decision_log()
