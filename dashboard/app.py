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

from base64 import b64encode
import csv
import json
import math
import os
import re
import subprocess
from contextlib import contextmanager, nullcontext
from dataclasses import asdict, dataclass, fields, replace
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from functools import lru_cache
from html import escape
from io import StringIO
from urllib.parse import urlencode
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import altair as alt
import streamlit as st

from alpaca.data.historical import StockHistoricalDataClient
from alpaca.trading.enums import QueryOrderStatus
from alpaca.trading.requests import GetOrdersRequest, GetPortfolioHistoryRequest
from requests.exceptions import Timeout

from lockean_lite.alpaca_client_factory import create_paper_trading_client
from lockean_lite.backtest_runner import (
    STRATEGY_LABELS, BacktestConfig, StrategyConfig, resolve_strategy, run_historical_backtest,
)
from lockean_lite import beta_session, trade_journal
from lockean_lite.autonomous_session import DEFAULT_EOD_ENTRY_CUTOFF_MINUTES
from lockean_lite.beta_session import (
    BetaSessionConfig,
    configure_beta_alpaca_timeouts,
    run_single_beta_cycle,
)
from lockean_lite.branding import BRAND_PRINCIPLE
from lockean_lite.decision_report import BetaCycleReport
from lockean_lite.forward_ledger import load_ledger
from lockean_lite.risk_policy import fresh_equity, positive_decimal, resolve_config_budgets
from lockean_lite.session_sync import (
    PROFILE_SCHEMA_VERSION, ProfileValidationError, ReconciliationRequired, SessionBusy, StrategyProfile,
    acquire_session, inspect_session_state, load_profile, runtime_root, save_profile,
)
from lockean_lite.trade_journal import (
    TradeJournal, authorized_share_close_hashes, broker_journal_events, completed_trades, csv_text,
    journal_id, latest_broker_records, pending_submission_ids, strategy_journal_key, trade_breakdown, tune_options, unconfirmed_submission,
)
from lockean_lite.paper_portfolio_snapshot import read_live_paper_portfolio_snapshot


NEW_YORK = ZoneInfo("America/New_York")
SAMPLE_BARS = Path(__file__).with_name("sample_spy_bars.csv")
SAMPLE_START = date(2024, 1, 2)
SAMPLE_END = date(2024, 6, 28)
PROTECTED_START = date(2026, 10, 20)
PROTECTED_END = date(2026, 12, 31)
DECISION_LOG_TAB = "Decision & Authority Log"
LIVE_TAB = "Live Control Room"


def on_welcome():
    return st.session_state.get("paper_connection") != "verified" and not st.session_state.get("demo_open")


st.set_page_config(
    page_title="Lockean Lite | Alpaca Paper Control Room",
    page_icon="🔐",
    layout="wide",
    initial_sidebar_state="collapsed" if on_welcome() else "expanded",
)

INK = "#F1F5F9"
MUTED = "#94A3B8"
PANEL = "#131C2E"
PANEL_2 = "#172641"
LINE = "#24324D"
BLUE = "#3B82F6"
CYAN = "#3B82F6"
GREEN = "#10B981"
RED = "#EF4444"
AMBER = "#F59E0B"
BG = "#0B1220"
UI_FONT = "Inter, system-ui, sans-serif"
NUMERIC_FONT = "'JetBrains Mono', ui-monospace, monospace"

st.markdown(
    f"""
    <style>
      :root {{ --canvas:{BG}; --card:{PANEL}; --border:{LINE}; --accent:{BLUE};
              --positive:{GREEN}; --caution:{AMBER}; --negative:{RED};
              --ink:{INK}; --muted:{MUTED}; --loss-tint:rgba(239,68,68,0.12); }}
      .stApp {{ background:var(--canvas); color:var(--ink); font-variant-numeric:tabular-nums; }}
      .card .value, .mono, [data-testid="stMetricValue"], [data-testid="stMetricDelta"],
      #vg-tooltip-element td.value {{
        font-family:{NUMERIC_FONT}; font-variant-numeric:tabular-nums;
      }}
      div[data-testid="stVerticalBlockBorderWrapper"] {{ border-color:var(--border); }}
      .card.loss {{ background:var(--loss-tint); }}
      .flow {{ display:flex; flex-wrap:wrap; gap:12px; margin-top:16px; font-weight:600; }}
      .flow span {{ padding:8px 12px; background:var(--canvas); border-radius:8px; }}
      .st-key-welcome_page {{ max-width:960px; margin-inline:auto; }}
      .st-key-welcome_page .hero {{ text-align:center; background:var(--card);
        border-top:2px solid rgba(59,130,246,.65); padding:clamp(20px,5vw,44px); }}
      .st-key-welcome_page .flow {{ justify-content:center; align-items:center; }}
      .lockean-logo {{ display:block; object-fit:contain; }}
      .hero .lockean-logo {{ margin:0 auto 12px; }}
      .workspace-brand {{ display:flex; align-items:center; gap:10px; font-weight:700; }}
      .welcome-trust {{ display:grid; grid-template-columns:repeat(3,1fr); gap:1px;
        background:var(--border); border:1px solid var(--border); border-radius:12px;
        overflow:hidden; text-align:center; }}
      .welcome-trust span {{ padding:14px 8px; background:var(--card); font-size:.85rem; }}
      .welcome-links a {{ color:var(--muted); }}
      @media (max-width:560px) {{
        .welcome-trust {{ grid-template-columns:1fr; }}
        .st-key-welcome_page .flow .arrow {{ display:none; }}
      }}
      .flow b {{ color:var(--accent); }}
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
      .card {{ background:var(--card); border:1px solid var(--border); border-radius:12px;
        padding:14px 16px; min-height:102px; }}
      .label {{ color:{MUTED}; font-size:.7rem; letter-spacing:.08em; text-transform:uppercase; }}
      .card .value {{ color:{INK}; font-size:1.7rem; font-weight:700; margin-top:5px; line-height:1.1; }}
      .sub {{ color:{MUTED}; font-size:.76rem; margin-top:6px; }}
      .section {{ color:{MUTED}; font-size:.72rem; letter-spacing:.12em; text-transform:uppercase;
        font-weight:700; margin:22px 0 8px; }}
      .proof {{ background:var(--card); border:1px solid var(--border); border-radius:12px; padding:13px 15px; }}
      div[data-testid="stDataFrame"] {{ border:1px solid {LINE}; border-radius:10px; overflow:hidden; }}
    </style>
    """,
    unsafe_allow_html=True,
)


def chart_typography(chart):
    return chart.configure_axis(labelFont=NUMERIC_FONT, titleFont=UI_FONT)


def numeric_columns(*names):
    return {name: st.column_config.TextColumn(alignment="right") for name in names}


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
        f'<div class="card{" loss" if colour == RED else ""}">'
        f'<div class="label">{escape(label)}</div>'
        f'<div class="value" style="color:{colour}">{escape(value)}</div>'
        f'<div class="sub">{escape(sub)}</div>'
        "</div>"
    )


SIMPLE_SH = "SH · Inverse S&P 500 Fund (profits when market drops)"
_SIMPLE_INSTRUMENT = re.compile(r"\b(?:([A-Z][A-Z0-9]{0,5})(\d{6})([CP])(\d{8})|SH)\b")


def instrument_text(value: str) -> str:
    if advanced_mode():
        return value

    def humanize(match):
        if match.group() == "SH":
            return SIMPLE_SH
        root, expiry, kind, strike = match.groups()
        try:
            expires = datetime.strptime("20" + expiry, "%Y%m%d")
        except ValueError:
            return match.group()
        price = Decimal(strike) / 1000
        amount = format(price, ",.3f").rstrip("0").rstrip(".")
        return f"{root} {expires:%b} {expires.day} ${amount} {'Call' if kind == 'C' else 'Put'}"

    return _SIMPLE_INSTRUMENT.sub(humanize, value)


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
                "Symbol": " / ".join(
                    leg.symbol for leg in (getattr(order, "legs", None) or ()) if getattr(leg, "symbol", None)
                ) or getattr(order, "symbol", None) or "—",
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


def brand_logo(size: int, *, decorative: bool = False) -> str:
    assets = Path(__file__).with_name("assets")
    for filename, media_type in (("lockean_logo.png", "image/png"), ("lockean_logo.jpg", "image/jpeg")):
        try:
            encoded = b64encode((assets / filename).read_bytes()).decode("ascii")
        except OSError:
            continue
        alt = "" if decorative else "Lockean geometric L monogram"
        return (f'<img class="lockean-logo" width="{size}" height="{size}" '
                f'alt="{alt}" src="data:{media_type};base64,{encoded}">')
    return ""


def value_hero() -> None:
    st.markdown(
        f"""
        <div class="hero">
          {brand_logo(88)}
          <h1>Lockean Lite</h1>
          <p><strong>{escape(BRAND_PRINCIPLE)}</strong></p>
          <h2>SPY Paper-Trading Beta</h2>
          <p>SPY serves as an institutional-grade liquidity benchmark. The beta uses SPY option spreads
          to evaluate fills and risk controls in paper trading before any expansion to other assets or live execution.</p>
          <p><strong>Autonomous AI Trading with Hard, Cryptographic Risk Guardrails.</strong></p>
          <p>Test AI trading ideas with a hard loss cap on every proposed entry.
          Only cryptographically signed approvals can reach Alpaca Paper.</p>
          <div class="flow"><span><b>1.</b> AI Proposes</span><i class="arrow" aria-hidden="true">→</i>
          <span><b>2.</b> Lockean Authority Verifies</span><i class="arrow" aria-hidden="true">→</i>
          <span><b>3.</b> Alpaca Paper Executes</span></div>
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
    "paper_cancellation_requested": "Paper entry or exit cancellation requested.",
    "paper_entry_cancellation_requested": "Paper order cancellation requested. Check the broker’s order status.",
    "paper_order_submitted": "The paper broker accepted the order. A fill is still separate.",
    "paper_share_close_submitted": "The paper broker accepted an exit request. Check the order for a fill.",
    "authorization_granted": "Lockean Authority approved the proposal.",
    "autonomous_contract_quantity_must_be_one": "The proposal exceeded the allowed contract count.",
    "entry_conflicts_with_pending_exit_order": "The system blocked a new entry while an exit order was open.",
    "agent_declined_trade": "The strategy found no trade worth proposing.",
    "baseline_no_trade": "The strategy found no eligible entry.",
    "risk_management_only": "New entries were disabled while the system monitored risk.",
    "post_loss_reconciliation_pending": "Waiting for the broker to confirm the closing fills before trading in this direction again.",
    "post_loss_history_unavailable": "New trades are paused until the broker fill history can be verified.",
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
    "stop_loss_exit_pending": "New entries pause while a stop-loss order is open.",
    "pdt_day_trade_limit_reached": "Lockean’s day-trade budget is exhausted. A same-day close can remain open overnight.",
    "pdt_history_unavailable": "Alpaca order history did not establish the remaining day-trade budget.",
    "invalid_or_unavailable_equity": "We could not verify your paper balance. New trades are paused. Existing trades can still be closed.",
    "equity_risk_budget_decreased": "Your balance went down and lowered the amount available for this trade. We’ll check again next cycle.",
    "opening_option_entry_cooldown": "New option spreads pause during the opening cooldown.",
    "bullish_intraday_put_block": "Bear put blocked because SPY is above its session average and its short-term trend is rising.",
    "intraday_put_guard_unavailable": "Bear put held because current SPY trend data is unavailable.",
    "small_account_spread_width": "Swing mode requires a $1–$2 wide spread.",
    "small_account_cash_limit": "The spread exceeds the available swing cash budget.",
    "option_quote_invalid": "Fresh two-sided option quotes are required.",
    "spread_exit_escalation_required": "The close needs attention. Verify positions and working orders in Alpaca Paper.",
    "spread_inventory_unavailable": "The broker holdings could not be verified. No new order was sent.",
    "spread_quote_unavailable": "No executable close credit. Check outstanding options in Alpaca.",
    "automatic_setup_pause": "Recent trades in this direction lost money, so new option trades are on pause.",
    "option_tranche_limit_reached": "The account already holds the allowed number of open option entries.",
    "spread_close_pending": "An order is already open on a spread leg. Check broker fills.",
    "spread_inventory_unreconciled": "Open options could not be matched to fills. Check Alpaca.",
    "pending_open_order": "An order is still open. Further entries are paused.",
    "no_shares_to_flatten": "No managed positions were found.",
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
        "STALE_EXIT_CANCELED": "Alpaca accepted a stale option exit cancellation. The next tick reassesses the spread.",
        "STALE_ORDER_CANCELED": "An entry order sat unfilled. Check the broker for its cancellation status.",
    }
    message = actions.get(report.status) or plain_decision(report.reason)
    symbol = getattr(report, "share_symbol", None)
    return instrument_text(f"{message} {symbol}" if symbol == "SH" and not advanced_mode() else message)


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
        st.caption("No Authority decisions this session.")
        if st.session_state.get("paper_connection") == "verified":
            return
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

    total = Decimal(0)
    points = []
    for day in ledger["days"]:
        if day["broker_day_pnl_usd"] is not None:
            total += Decimal(day["broker_day_pnl_usd"])
            points.append({"date": day["date"], "cumulative": float(total)})
    st.markdown("**Cumulative forward P&L · historical paper sessions**")
    st.caption("Sum of recorded broker days, before operating costs.")
    curve = alt.Chart(alt.Data(values=points)).mark_line(color=BLUE, point=True).encode(
        x=alt.X("date:O", title=None, axis=alt.Axis(labelAngle=-45, labelOverlap=True)),
        y=alt.Y("cumulative:Q", title=None, axis=alt.Axis(format="$,.2f")),
        tooltip=["date:O", alt.Tooltip("cumulative:Q", format="$,.2f", title="Recorded sum")],
    )
    st.altair_chart(chart_typography(curve.properties(height=190)), width="stretch")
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


def beta_navigation_guide() -> None:
    defaults = BetaSessionConfig()
    with st.expander("Guide & Safety Rules"):
        st.markdown(
            "**What It Does · How to Use It · Where to Find It**\n\n"
            "**1. Pick Your Strategy · Top of the workspace.** Choose Automatic Market Adaptation "
            "(Auto-Regime · Adaptive) to switch between rules for trending and quiet markets. "
            "Open Create Custom Strategy to save your own rule.\n\n"
            "**2. Set Your Safety Limits · Left sidebar (use the arrow to open it).** "
            "The app can trade paired SPY options, with an inverse fund as a backup for eligible bets on a fall. "
            "Keep Max Active Spread Groups at 1 to avoid piling into the same move. The Opening Cooldown "
            "waits 5 minutes after 9:30 a.m. Eastern before new option trades. The default Target Profit "
            f"is {defaults.option_take_profit_pct:.0f}%. The Trailing Profit Lock starts watching at an 8% gain "
            "and requests a close if that gain falls 4 points from its peak. "
            f"The default Stop-Loss is {defaults.option_stop_loss_pct:.0f}%. Prices can move before a close fills. "
            "The daily stop count pauses new trades after enough confirmed stop exits. Use Reset Today’s "
            "Stop-Loss Counter for a fresh count. Daily Loss Halt still covers the full day. "
            "**Overnight Protection.** While Auto-Session is active, the app requests closes five minutes before the scheduled bell "
            "(usually 3:55 p.m. Eastern). Check Alpaca for fills before leaving. "
            "Auto-Adjust Strategy Settings uses eligible completed trades to make bounded changes to trade size and profit targets.\n\n"
            "**3. Start & Watch Live · Live Control Room.** Connect Alpaca Paper and click Start Auto-Session. "
            "RUNNING can look for trades, EXIT ONLY watches existing positions, and STOPPED takes no scheduled actions. "
            "Watch your paper balance, gain or loss, and open orders here.\n\n"
            "**4. Test Ideas Risk-Free · Strategy Backtest Sandbox.** Replay past market days with simulated money "
            "before trying a rule in your paper account.\n\n"
            "**5. Review & Download Results · Decision & Authority Log.** See why a trade was taken or skipped, "
            "review what is working, and download your trade history."
        )


def live_control_room(config: BetaSessionConfig) -> None:
    beta_navigation_guide()
    if st.session_state.get("paper_connection") != "verified":
        reset_cycle_scheduling()
        verified_session_explorer()
        with st.expander("Live paper controls · locked until connection verified"):
            render_strategy_guide(config)
            position_lifecycle_guide()
            render_cycle_action(config, None)
        return

    telemetry = st.session_state.get("paper_telemetry")
    clock = telemetry[1] if telemetry else None
    with st.expander("About my selected strategy"):
        render_strategy_guide(config)
    if clock and not clock.is_open:
        st.info(
            "Market is currently closed—you can still run historical backtests anytime, "
            "or queue a paper decision cycle for next market open."
        )
    render_cycle_action(config, clock)
    watch_paper_writer()
    if st.session_state.get("active_auto_session") is not None:
        monitor_auto_session(config)
    else:
        render_paper_telemetry(config)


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
            st.caption("No macro catalysts detected.")
        for headline in news.headlines[:3]:
            st.text(headline)


def paper_market_badge(clock) -> tuple[str, str]:
    if clock is None:
        return AMBER, "CLOCK UNAVAILABLE"
    return (GREEN, "MARKET OPEN") if clock.is_open else (AMBER, "MARKET CLOSED")


def record_equity(client, snapshot, instant):
    day = instant.astimezone(NEW_YORK).date()
    state = st.session_state
    if state.get("equity_day") != day:
        state.equity_day = day
        state.equity_ticks = {}
        state.pop("history_checked", None)
    checked = state.get("history_checked")
    if checked is None or instant - checked >= timedelta(minutes=1):
        state.history_checked = instant
        try:
            history = client.get_portfolio_history(
                history_filter=GetPortfolioHistoryRequest(period="1D", timeframe="1Min")
            )
            for stamp, value in zip(history.timestamp, history.equity):
                at = datetime.fromtimestamp(stamp, NEW_YORK)
                if at.date() == day and at <= instant and value is not None and math.isfinite(float(value)):
                    state.equity_ticks.setdefault(at, float(value))
        except Exception:
            # Optional history must never invalidate the current broker snapshot.
            pass
    state.equity_ticks[instant] = float(snapshot.equity)


def intraday_chart(snapshot, refreshed):
    ticks = st.session_state.get("equity_ticks", {})
    if not ticks and refreshed:
        ticks = {refreshed: float(snapshot.equity)}
    if not ticks:
        return
    baseline = float(snapshot.last_equity)
    rows = [{"at": at.strftime("%H:%M:%S"), "equity": value, "day": value - baseline,
             "gain": max(value, baseline), "loss": min(value, baseline), "baseline": baseline}
            for at, value in sorted(ticks.items())]
    data = alt.Data(values=rows)
    axis = alt.Axis(format="$,.2f")
    base = alt.Chart(data).encode(x=alt.X("at:O", title="Time (ET)", sort=None,
                                         axis=alt.Axis(labelOverlap=True, labelAngle=0, ticks=False)))

    def price(field):
        return alt.Y(field + ":Q", title=None, scale=alt.Scale(zero=False), axis=axis)

    def area(field, color):
        return base.mark_area(opacity=0.24, color=color).encode(y=price(field), y2="baseline:Q")

    reference = alt.Chart(alt.Data(values=[{"baseline": baseline}])).mark_rule(
        color=MUTED, strokeDash=[5, 4],
    ).encode(y=price("baseline"))
    line = base.mark_line(color=BLUE).encode(y=price("equity"))
    hover = alt.selection_point(fields=["at"], nearest=True, on="pointerover", empty=False)
    dots = base.mark_point(filled=True).encode(
        y=price("equity"), color=alt.condition("datum.day >= 0", alt.value(GREEN), alt.value(RED)),
        opacity=alt.condition(hover, alt.value(1), alt.value(1 if len(rows) == 1 else 0.02)),
        tooltip=[alt.Tooltip("at:O", title="ET"), alt.Tooltip("equity:Q", title="Equity", format="$,.2f"),
                 alt.Tooltip("day:Q", title="Day P&L", format="$,.2f")],
    ).add_params(hover)
    st.markdown("**Intraday Equity & Day P&L**")
    st.caption("Dashed line marks prior equity (last_equity).")
    chart = (area("gain", GREEN) + area("loss", RED) + reference + line + dots).properties(height=220)
    st.altair_chart(chart_typography(chart), width="stretch")


SIMPLE_EXECUTION_STYLES = {
    "auto": "Auto-Detect by Account Equity",
    "pdt_swing": "Small-Account Protection (< $25k)",
    "active_scalp": "Active Day-Trading Mode ($25k+)",
}


def render_execution_profile(config, snapshot):
    with st.container(border=True):
        st.markdown("**Account Tier / PDT Status**" if advanced_mode() else "**Account Tier**")
        try:
            profile = beta_session.execution_profile(config, snapshot.equity)
        except (AttributeError, ValueError, ArithmeticError):
            st.write("Account tier unavailable.")
        else:
            if profile.pdt_limited:
                tier = "PDT-Safe Mode (< $25k)" if snapshot.equity < beta_session.PDT_EQUITY_THRESHOLD else "PDT-Safe Swing (selected)"
                if not advanced_mode():
                    tier = (SIMPLE_EXECUTION_STYLES["pdt_swing"] if snapshot.equity < beta_session.PDT_EQUITY_THRESHOLD
                            else "Small-Account Protection (selected)")
                st.write(tier)
                status = st.session_state.get("paper_day_trade_status")
                st.caption("Day trades remaining: unknown" if status is None else
                           f"Day trades remaining: {status.remaining} of 3")
                st.caption("Lockean policy across five exchange sessions.")
            else:
                st.write("Active Intraday Scalp ($25k+)" if advanced_mode() else SIMPLE_EXECUTION_STYLES["active_scalp"])
                st.caption("Day trades remaining: no Lockean limit.")
            if hasattr(profile, "max_daily_stop_losses"):
                count = st.session_state.get("paper_daily_stop_losses")
                used = "Unknown" if count is None else str(count)
                st.caption(f"Stop-Losses Used Today: {used} / {profile.max_daily_stop_losses}")
            st.caption(f"Options +{profile.option_take:g}% / −{profile.option_stop:g}% · Cooldown {profile.cooldown_seconds // 60}m")


def render_paper_telemetry(config: BetaSessionConfig) -> None:
    telemetry = st.session_state.get("paper_telemetry")
    if telemetry is None:
        st.warning("Account telemetry is unavailable. Refresh paper telemetry to try again.")
        return
    snapshot, clock, rows, refreshed = telemetry
    market_colour, market_text = paper_market_badge(clock)
    if hasattr(beta_session, "execution_profile"):
        render_execution_profile(config, snapshot)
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
        st.dataframe(
            protection_rows, hide_index=True, width="stretch",
            column_config=numeric_columns("Stop Floor", "Trailing Peak", "Take-Profit Target",
                                          "Active Tranches", "Remaining Risk Budget ($)"),
        )
        st.caption("Authority checks combined principal at the limit.")

    if not advanced_mode() and protection.keys() & open_symbols:
        for symbol, state in protection.items():
            if symbol in open_symbols:
                st.caption(f"{instrument_text(symbol)} floor {money(state.stop_floor)} · Target {money(state.target_price)}")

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

    shares = [f"{pos.qty} {instrument_text(pos.symbol)}" for pos in snapshot.positions if pos.symbol in ("SPY", "SH")]
    units = st.session_state.get("managed_units", 0 if not snapshot.managed_spreads else None)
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
            "Managed Spreads" if advanced_mode() else "Active Option Spreads",
            f"{units} / {config.max_position_cap}" if units is not None else "Unverified",
            "SPY spread units" + (" · Shares: " + ", ".join(shares) if shares else ""),
            BLUE,
        ),
    ]
    for col, card in zip(cols, cards):
        with col:
            st.markdown(tile(*card), unsafe_allow_html=True)

    intraday_chart(snapshot, refreshed)
    st.markdown('<div class="section">OPEN ALPACA POSITIONS</div>', unsafe_allow_html=True)
    if snapshot.positions:
        position_rows = []
        for position in snapshot.positions:
            position_rows.append(
                {
                    "Symbol": instrument_text(position.symbol),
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
            column_config=numeric_columns("Qty", "Market Value", "Cost Basis", "Current Price",
                                          "Unrealized P&L", "Return"),
        )
    else:
        st.info("No open paper positions.")

    st.markdown('<div class="section">RECENT ALPACA BROKER ORDERS</div>', unsafe_allow_html=True)
    if rows:
        if not advanced_mode():
            rows = [
                {key: instrument_text(value) if key == "Symbol" else
                 {"mleg": "Multi-leg option order", "oco": "Linked orders", "oto": "Conditional order"}.get(value, value)
                 if key == "Class" else value for key, value in row.items()}
                for row in rows
            ]
        st.dataframe(rows, width="stretch", hide_index=True,
                     column_config=numeric_columns("Time", "Qty", "Limit", "Filled Avg"))
    else:
        st.caption("No recent paper orders.")

    st.markdown('<div class="section">LOCKEAN SESSION CONTROLS</div>', unsafe_allow_html=True)
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.markdown(
            tile(
                "Position Cap",
                f"{config.max_position_cap} spreads",
                f"Up to {getattr(config, 'share_position_cap', 250)} ETF shares",
                BLUE,
            ),
            unsafe_allow_html=True,
        )
    proposal_amount = money(config.maximum_allowed_loss)
    daily_amount = "-" + money(config.daily_loss_halt)
    if getattr(config, "risk_sizing_mode", "fixed_dollars") == "equity_pct":
        try:
            budgets = _risk_preview(config)
            proposal_amount, daily_amount = money(budgets.per_proposal_max_loss), "-" + money(budgets.daily_loss_halt)
        except ValueError:
            proposal_amount = daily_amount = "Balance needed"
    with c2:
        st.markdown(
            tile(
                "Per-Proposal Max Loss",
                proposal_amount,
                "Enforced by Lockean Authority",
                GREEN,
            ),
            unsafe_allow_html=True,
        )
    with c3:
        st.markdown(
            tile(
                "Daily Loss Halt",
                daily_amount,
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


def _paper_writer_account(config):
    account = st.session_state.get("journal_account")
    if account:
        return account
    with paper_client(config) as client:
        account_id = client.get_account().id
        if not isinstance(account_id, (str, UUID)) or not account_id:
            raise ValueError("account_identity_unavailable")
        return journal_id(account_id)


def _require_reconciled_writer(lease):
    try:
        needs_review = lease.mutation_token() is not None or unconfirmed_submission(session_journal().read(lease.account))
    except Exception as error:
        raise SessionBusy() from error
    if needs_review:
        st.session_state.paper_reconciliation_required = True
        raise ReconciliationRequired()


def _ensure_auto_writer(config):
    account = _paper_writer_account(config)
    lease = st.session_state.get("auto_writer_lease")
    if lease is None or lease.account != account or lease.stream.closed:
        if lease is not None:
            lease.close()
        lease = acquire_session(runtime_root(ROOT_DIR), account, "streamlit")
        try:
            _require_reconciled_writer(lease)
        except BaseException:
            lease.close()
            raise
        st.session_state.auto_writer_lease = lease
    lease.heartbeat()
    return lease


@contextmanager
def _paper_writer(config):
    lease = st.session_state.get("auto_writer_lease")
    if lease is not None:
        if lease.account != _paper_writer_account(config):
            raise SessionBusy()
        with lease.bound():
            yield lease
        return
    try:
        one_shot = acquire_session(runtime_root(ROOT_DIR), _paper_writer_account(config), "streamlit")
    except (OSError, ValueError) as error:
        if isinstance(error, SessionBusy):
            raise
        raise SessionBusy() from error
    with one_shot, one_shot.bound():
        _require_reconciled_writer(one_shot)
        yield one_shot


def _journal_paper_action(config, action, *, should_record=None):
    def persist(report):
        if report is not None and (should_record is None or should_record(report)):
            return record_paper_report(config, report)

    with _paper_writer(config) as lease:
        report = lease.run_mutation(action, persist=persist)
        if lease.mutation_token() is not None:
            st.session_state.paper_reconciliation_required = True
    return report


def _refresh_paper_after_action(config):
    if st.session_state.get("paper_connection") == "verified":
        refresh_paper_connection(config)


def _locked_paper_report():
    return BetaCycleReport("HOLD", "concurrent_session_active", "Another paper session controls this account.")


def stop_auto_session(reason: str = "Stopped because session settings changed.") -> None:
    lease = st.session_state.pop("auto_writer_lease", None)
    if lease is not None:
        lease.close()
    if st.session_state.pop("active_auto_session", None) is not None:
        st.session_state.auto_session_stop = reason


def reset_cycle_scheduling() -> None:
    cancel_queued_cycle()
    stop_auto_session()


def clear_paper_session() -> None:
    reset_cycle_scheduling()
    for name in ("history_checked", "equity_ticks", "equity_day", "managed_units", "paper_day_trade_status", "paper_daily_stop_losses", "paper_connection", "paper_telemetry", "paper_market_news", "share_profit_state", "option_profit_state", "live_decisions", "backtest_result",
                 "journal_account", "journal_rows", "journal_checked_at", "journal_warning", "journal_ranges", "journal_pending",
                 "stop_loss_reset_at", "paper_reconciliation_required", "paper_reconciliation_snapshot",
                 "risk_equity_sample", "risk_session_equity"):
        st.session_state.pop(name, None)


def refresh_paper_connection(config: BetaSessionConfig, *, clock=None) -> None:
    st.session_state.pop("paper_telemetry", None)
    st.session_state.pop("risk_equity_sample", None)
    st.session_state.pop("paper_day_trade_status", None)
    st.session_state.pop("paper_daily_stop_losses", None)
    st.session_state.paper_connection = "checking"
    try:
        with paper_client(config) as client:
            observed_at = datetime.now(timezone.utc)
            account = client.get_account()
            if not isinstance(account.id, (str, UUID)) or not account.id:
                raise ValueError("missing paper account id")
            account_key = journal_id(account.id)
            old_account = st.session_state.get("journal_account")
            if old_account and old_account != account_key:
                clear_paper_session()
            st.session_state.journal_account = account_key
            st.session_state.paper_connection = "verified"
            snapshot = read_live_paper_portfolio_snapshot(trading_client=client)
            protection = st.session_state.get("share_profit_state", {})
            open_quantities = {position.symbol: position.qty for position in snapshot.positions}
            for symbol in tuple(protection):
                quantity = open_quantities.get(symbol)
                state = protection[symbol]
                if getattr(state, "pending_order_id", None):
                    continue
                if quantity is None or (quantity != state.quantity and not getattr(state, 'accepts_add_fill', lambda _: False)(quantity)):
                    del protection[symbol]
            if clock is None:
                clock = beta_session.retry_clock(client.get_clock)
            instant = getattr(clock, "timestamp", None)
            if not isinstance(instant, datetime) or instant.utcoffset() is None:
                instant = datetime.now(NEW_YORK)
            instant = instant.astimezone(NEW_YORK)
            observed = fresh_equity(getattr(account, "equity", None), observed_at, datetime.now(timezone.utc))
            st.session_state.risk_equity_sample = (observed, observed_at)
            reference = st.session_state.get("risk_session_equity")
            if clock.is_open and (reference is None or reference.market_date != instant.date()):
                try:
                    st.session_state.risk_session_equity = session_journal().session_equity(
                        account_key, instant.date(), observed_equity=observed,
                    )
                except Exception:
                    st.session_state.pop("risk_session_equity", None)
            record_equity(client, snapshot, instant)
            try:
                st.session_state.paper_daily_stop_losses = beta_session.read_daily_stop_loss_status(
                    client, instant, reset_at=st.session_state.get("stop_loss_reset_at"),
                ).used
            except Exception:
                # Keep the counter unknown if broker history is incomplete.
                pass
            try:
                if beta_session.execution_profile(config, snapshot.equity).pdt_limited:
                    st.session_state.paper_day_trade_status = beta_session.read_day_trade_status(client, account, instant)
            except Exception:
                # A history failure leaves the counter unknown without dropping telemetry.
                pass
            try:
                spreads = beta_session.managed_spy_spreads(client, snapshot)
                units = sum(item.contracts for item in spreads)
                st.session_state.managed_units = units if units or not snapshot.managed_spreads else None
            except Exception:
                st.session_state.managed_units = None
            st.session_state.paper_telemetry = (
                snapshot, clock, order_rows(client), instant,
            )
            refresh_trade_journal(client)
    except Exception:
        if st.session_state.get("paper_connection") != "verified":
            st.session_state.paper_connection = "failed"
            reset_cycle_scheduling()


def execution_style_changed() -> None:
    reset_cycle_scheduling()
    st.session_state.execution_style_changed = True


def set_daily_stop_limit(widget_key):
    st.session_state.daily_stop_limit_override = st.session_state[widget_key]
    cancel_queued_cycle()


B6_RISK_FIELDS = {
    "risk_policy_version", "risk_sizing_mode", "per_proposal_equity_pct", "daily_loss_equity_pct",
    "session_equity", "enable_auto_tuning",
}
RISK_BUDGET_DISCLOSURE = (
    "These are target limits. A fast price jump or a fill at a worse price can make losses larger."
)
_SIMPLE_RISK_OVERRIDES = {
    "per_proposal_ceiling_clamped": "The per-trade amount was reduced to the app’s safety limit.",
    "daily_loss_ceiling_clamped": "The daily loss amount was reduced to the app’s safety limit.",
    "active_day_trading_ineligible": "Small-account protection applies until your verified balance is at least $25,000.",
    "invalid_or_unavailable_equity": "Refresh your paper account. New trades need a current balance and a recorded session balance.",
    "active_share_exit_defaults": "Active day trading uses its existing quicker exit settings for fund shares.",
    "risk_budget_below_cent": "The calculated amount is below one cent. Increase the amount before opening a trade.",
}


def _risk_preview(config, *, projection=False):
    equity, observed_at = st.session_state.get("risk_equity_sample", (None, None))
    reference = st.session_state.get("risk_session_equity")
    if reference and (reference.account != st.session_state.get("journal_account")
                      or reference.market_date != datetime.now(NEW_YORK).date()):
        reference = None
    start = reference.equity if reference else (equity if projection else None)
    return resolve_config_budgets(config, equity, observed_at, datetime.now(timezone.utc), start)


def render_risk_preview(config):
    if config.risk_sizing_mode != "equity_pct":
        return
    try:
        budgets = _risk_preview(config)
        projection = False
    except ValueError:
        try:
            budgets = _risk_preview(config, projection=True)
            projection = True
        except ValueError as error:
            code = str(error)
            st.caption(code if advanced_mode() else _SIMPLE_RISK_OVERRIDES.get(code, "Verify your paper balance to preview the dollar amounts."))
            st.caption(RISK_BUDGET_DISCLOSURE)
            return
    equity = budgets.current_equity
    requested = equity * config.per_proposal_equity_pct / 100
    prefix = f"{config.per_proposal_equity_pct}% of your {money(equity)} balance"
    if "per_proposal_ceiling_clamped" in budgets.active_overrides:
        st.caption(f"{prefix} is {money(requested)}. The max per trade is capped at {money(budgets.per_proposal_max_loss)}.")
    else:
        st.caption(f"{prefix} = {money(budgets.per_proposal_max_loss)} max per trade.")
    if projection:
        st.caption("The daily amount will appear after the first verified balance is recorded during the session.")
    else:
        st.caption(f"Daily loss limit is {money(budgets.daily_loss_halt)} using your {money(budgets.session_start_equity)} session-start balance.")
    for code in budgets.active_overrides:
        if not projection or code != "daily_loss_ceiling_clamped":
            st.caption(code if advanced_mode() else _SIMPLE_RISK_OVERRIDES[code])
    st.caption(RISK_BUDGET_DISCLOSURE)


def sidebar_controls() -> BetaSessionConfig:
    with st.sidebar:
        st.markdown(f'<div class="workspace-brand">{brand_logo(32, decorative=True)}Lockean Lite</div>',
                    unsafe_allow_html=True)
        st.header("Paper Account")
        key, secret, openai_key = credential_inputs()
        labels = {"options_with_sh": "Options Spreads (with SH ETF Fallback)",
                  "options_only": "Options Spreads Only", "shares_only": "ETF Shares Only (SPY / SH)"}
        if not advanced_mode():
            labels["options_with_sh"] = "Option Spreads with Inverse Fund Fallback"
            labels["shares_only"] = "Fund Shares Only (SPY or SH)"
        instrument = st.selectbox("Instrument Mode", tuple(labels), format_func=labels.__getitem__, key="instrument_mode_selector",
                                  on_change=reset_cycle_scheduling)
        styles = getattr(beta_session, "EXECUTION_STYLES", None)
        style = "auto"
        if styles:
            style = st.selectbox(
                "Execution Style", tuple(styles), format_func=(styles if advanced_mode() else SIMPLE_EXECUTION_STYLES).__getitem__,
                key="execution_style_selector", on_change=execution_style_changed,
                help="Equity below $25,000 always uses Lockean’s five-session day-trade limit.",
            )
        st.subheader("Risk Limits")
        if not st.session_state.get("risk_policy_v2_ready"):
            was_armed = st.session_state.get("active_auto_session") or st.session_state.get("queued_paper_cycle")
            reset_cycle_scheduling()
            st.session_state.risk_policy_v2_ready = True
            if was_armed:
                st.warning("Review the new paper risk settings before starting or queuing another cycle.")
        if not st.session_state.get("share_pyramid_v1"):
            reset_cycle_scheduling()
            st.session_state.share_pyramid_v1 = True
        if not st.session_state.get("daily_loss_slider_v2"):
            reset_cycle_scheduling()
            st.session_state.daily_loss_slider_v2 = True
        risk_modes = {"fixed_dollars": "Set Risk in Dollars ($)", "equity_pct": "Set Risk as % of Account"}
        risk_mode = "fixed_dollars"
        supports_risk_policy = B6_RISK_FIELDS.issubset(BetaSessionConfig.__dataclass_fields__)
        if supports_risk_policy:
            risk_mode = st.radio("How to set risk" if not advanced_mode() else "Risk sizing mode",
                                 tuple(risk_modes), format_func=risk_modes.__getitem__, on_change=reset_cycle_scheduling)
        proposal_pct, daily_pct = 1.0, 2.0
        if risk_mode == "equity_pct":
            proposal_pct = st.slider("Max per trade (% of balance)", 0.01, 100.0, 1.0, step=0.01,
                                     on_change=cancel_queued_cycle)
            daily_pct = st.slider("Daily loss limit (% of starting balance)", 0.01, 100.0, 2.0, step=0.01,
                                  on_change=cancel_queued_cycle)
        proposal_loss = st.slider(
            "Per-Proposal Max Loss", 25, 5000, 150, step=5, format="$%d", on_change=cancel_queued_cycle,
            disabled=risk_mode == "equity_pct",
            help="Caps total debit for a spread or principal for a share entry.",
        )
        daily_loss = st.slider("Daily Loss Halt", 50, 10000, 750, step=50, format="$%d", on_change=cancel_queued_cycle,
                               disabled=risk_mode == "equity_pct")
        if not st.session_state.get("share_profit_controls_v1"):
            reset_cycle_scheduling()
            st.session_state.share_profit_controls_v1 = True
        take_profit = st.slider("Take-Profit (%)", 0.5, 5.0, 1.5, step=0.1, on_change=cancel_queued_cycle)
        allow_short = st.toggle(
            "Allow Short Selling (Long + Short)",
            value=True, on_change=reset_cycle_scheduling,
            help="Bearish signals use a SPY bear put spread or cash-funded SH shares, depending on Instrument Mode.",
        )
        auto_flatten = st.toggle(
            "Auto-Flatten Before Market Close (3:55 PM ET)",
            value=True, on_change=reset_cycle_scheduling,
            help="SH targets the inverse of one day’s market move. Its results can differ over multiple days. "
                 "This requests an exit five minutes before the scheduled close when Auto-Session is active.",
        )
        risk_panel = nullcontext() if advanced_mode() else st.expander("Customize Risk & Strategy Parameters")
        with risk_panel:
            defaults = BetaSessionConfig()
            telemetry = st.session_state.get("paper_telemetry")
            default_stops = 1
            if telemetry and hasattr(beta_session, "execution_profile") and hasattr(defaults, "max_daily_stop_losses"):
                profile = beta_session.execution_profile(
                    replace(defaults, execution_style=style), positive_decimal(telemetry[0].equity) or Decimal(0),
                )
                default_stops = profile.max_daily_stop_losses
            override = st.session_state.get("daily_stop_limit_override")
            stop_key = f"daily_stop_limit_{default_stops}"
            desired = default_stops if override is None else override
            if st.session_state.get(stop_key) != desired:
                st.session_state[stop_key] = desired
            st.slider(
                "Max Stop-Losses Per Day", 1, 5,
                key=stop_key, on_change=set_daily_stop_limit, args=(stop_key,),
                help="Counts confirmed stop exits. Daily Loss Halt still applies independently.",
            )
            opening_cooldown = st.slider(
                "Opening Cooldown (minutes)", 0, 10, 5, on_change=cancel_queued_cycle,
                help="New option spreads pause after 9:30 a.m. ET. Zero skips the pause. "
                     "Before 9:45 a.m. ET, new entries use a total spread cap of one contract.",
            )
            option_take = st.slider(
                "Target Profit (%)", 1, 100, int(defaults.option_take_profit_pct), on_change=cancel_queued_cycle,
            )
            option_stop = st.slider(
                "Stop-Loss (%)", 1, 100, int(defaults.option_stop_loss_pct), on_change=cancel_queued_cycle,
            )
            option_tranches = st.slider(
                "Max Active Spread Groups", 1, 3, 1, on_change=cancel_queued_cycle,
                help="Each filled options order opens one group. A group can include several contracts.",
            )
            option_activate = st.slider(
                "Trailing Profit Lock Starts (%)", 1, 100, 8, on_change=cancel_queued_cycle,
                help="Starts tracking the profit lock once the spread reaches this observed gain.",
            )
            option_drawdown = st.slider(
                "Gain Pullback (percentage points)", 1, 100, 4, on_change=cancel_queued_cycle,
                help="Requests a close when the gain falls this many percentage points from its peak. "
                     "The fill price can differ from the observed exit threshold.",
            )
            spread_cap = getattr(beta_session, "MAX_BETA_CONTRACTS", 5)
            position_cap = st.slider(
                "Position Cap", 1, spread_cap, min(defaults.max_position_cap, spread_cap),
                on_change=cancel_queued_cycle, help="Maximum total option spread contracts.",
            )
            share_cap = st.slider("SH Share Position Cap", 1, 1000, 250, on_change=cancel_queued_cycle)
            trailing_stop = st.slider(
                "Trailing Stop (%)", 0.2, 2.0, 0.4, step=0.1, on_change=cancel_queued_cycle,
                help="Activates at a 0.5% observed gain. The stop floor then follows the highest observed price.",
            )
        config = BetaSessionConfig(
            alpaca_key=key.strip(),
            alpaca_secret=secret.strip(),
            openai_key=openai_key.strip(),
            max_position_cap=position_cap,
            maximum_allowed_loss=Decimal(proposal_loss),
            daily_loss_halt=Decimal(daily_loss),
        )
        if hasattr(config, "instrument_mode"):
            config = replace(config, instrument_mode=instrument, option_take_profit_pct=Decimal(option_take),
                             option_stop_loss_pct=Decimal(option_stop))
        if hasattr(config, "max_open_option_tranches"):
            config = replace(
                config, max_open_option_tranches=option_tranches,
                option_trailing_activate_pct=Decimal(option_activate),
                option_trailing_drawdown_pct=Decimal(option_drawdown),
            )
        if hasattr(config, "execution_style"):
            config = replace(config, execution_style=style)
        if hasattr(config, "opening_option_cooldown_minutes"):
            config = replace(config, opening_option_cooldown_minutes=opening_cooldown)
        if hasattr(config, "max_daily_stop_losses"):
            config = replace(config, max_daily_stop_losses=override)
        if hasattr(config, "stop_loss_reset_at"):
            config = replace(config, stop_loss_reset_at=st.session_state.get("stop_loss_reset_at"),
                             stop_loss_reset_account=st.session_state.get("journal_account"))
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
            config = replace(config, require_profit_first_trend=False)
        auto_tuning = st.toggle(
            "Auto-Adjust Strategy Settings", value=True, key="enable_strategy_tuning",
            on_change=cancel_queued_cycle,
            help="Uses at least eight eligible completed trades to adjust option settings. Your safety limits still apply.",
        )
        if supports_risk_policy:
            config = replace(config, risk_policy_version=2, risk_sizing_mode=risk_mode,
                             per_proposal_equity_pct=Decimal(str(proposal_pct)),
                             daily_loss_equity_pct=Decimal(str(daily_pct)),
                             session_equity=st.session_state.get("risk_session_equity"),
                             enable_auto_tuning=auto_tuning)
            render_risk_preview(config)
        verified = bool(st.session_state.get("paper_connection") == "verified" and st.session_state.get("journal_account"))
        if st.button("Reset Auto-Adjustments", disabled=not verified):
            cancel_queued_cycle()
            if append_journal_rows([{"kind": "tuning_reset", "event_id": uuid4().hex,
                                     "at": datetime.now(NEW_YORK).isoformat(),
                                     "explanation": "Auto-adjustments reset. New completed trades start a fresh review."}]):
                st.success("Auto-adjustments reset. Your settings are back in use.")
            else:
                st.warning("The reset could not be saved. Try again before relying on it.")
        if st.button("Reset Today's Stop-Loss Counter", disabled=not verified):
            try:
                clock = read_auto_clock(config)
            except Exception:
                st.warning("Could not check Alpaca's clock. The stop counter stayed as it was.")
            else:
                cancel_queued_cycle()
                st.session_state.stop_loss_reset_at = clock.timestamp
                if hasattr(config, "stop_loss_reset_at"):
                    config = replace(config, stop_loss_reset_at=clock.timestamp,
                                     stop_loss_reset_account=st.session_state.journal_account)
                flush_journal_rows({"kind": "stop_reset", "event_id": uuid4().hex, "at": clock.timestamp.isoformat(),
                                    "explanation": "Today's stop count was reset. Daily Loss Halt still covers the whole day."})
                refresh_paper_connection(config, clock=clock)
                st.success("Today's stop count has a fresh start. Daily Loss Halt still covers the whole day.")
                active = st.session_state.get("active_auto_session")
                if active and active.exit_only:
                    st.info("Exit Only is still active. Stop and restart Auto-Session when you want it to look for new trades.")
        if st.button("Test Paper Connection", disabled=not (key.strip() and secret.strip())):
            with st.spinner("Checking Alpaca Paper…"):
                refresh_paper_connection(config)

        if st.session_state.pop("execution_style_changed", False) and st.session_state.get("paper_connection") == "verified":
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


def credential_inputs():
    key = st.text_input(
        "Alpaca Paper API Key", type="password", key="paper_key",
        on_change=clear_paper_session,
    )
    secret = st.text_input(
        "Alpaca Paper Secret Key", type="password", key="paper_secret",
        on_change=clear_paper_session,
    )
    openai_key = st.text_input("OpenAI API Key (optional)", type="password", key="ai_key", on_change=reset_cycle_scheduling)
    return key, secret, openai_key


def welcome_walkthrough() -> None:
    with st.expander("New Here? Open Complete Beginner's Walkthrough"):
        st.markdown(
            "#### 1. Get Free Paper Trading Keys\n"
            "[Create a free Alpaca account](https://app.alpaca.markets/signup) and open **Paper Trading**. "
            "In **API Keys**, generate a key and copy the **Key ID** and **Secret Key**. Save the secret somewhere "
            "private when it appears. Paper trading uses virtual money, so your practice orders risk no real money. "
            "[Alpaca’s paper trading guide](https://docs.alpaca.markets/us/docs/paper-trading)"
        )
        st.markdown(
            "#### 2. Connect & Stay in Simple Mode\n"
            "Paste both keys into **Connect Alpaca Paper** below and click **Verify & Launch Workspace**. "
            "You can update the keys under **Paper Account** in the left sidebar. Leave **Simple Mode** selected "
            "to see plain-English names for option contracts and explanations of what each safety check did."
        )
        st.markdown(
            "#### 3. Understand Your Built-In Safety Guardrails\n"
            "- **Per-Proposal Max Loss** caps how much one new paper trade can put at risk.\n"
            "- **Daily Loss Halt** blocks new trades when the paper account hits your dollar loss limit for the day.\n"
            "- **Daily Stop-Loss Limit** is the number of confirmed stop-loss exits allowed before new trades pause. "
            "Find it under **Max Stop-Losses Per Day** in the sidebar.\n"
            "- **Lockean Authority** independently checks each proposed trade against the risk rules. "
            "Only signed approvals can go to Alpaca Paper."
        )
        st.markdown(
            "#### 4. Test Safely Before Auto-Running\n"
            "In the **Live Control Room**, choose **Execute 1 Automated SPY Cycle (Paper)** to try one full pass "
            "with your connected account. It can send a paper order if approved. Without keys, choose "
            "**Explore Verified Demo (No Keys)** to open the **Verified Paper Session Explorer** and see past "
            "decisions, including losses and days with no trades. When you’re ready, return to the Live Control Room "
            "and choose **Start Auto-Session**."
        )


LAUNCH_ATTRIBUTION_TAGS = (
    {"utm_source": "commercial", "utm_medium": "organic_social", "utm_campaign": "beta_launch"},
    {"utm_source": "cloudflare", "utm_medium": "redirect", "utm_campaign": "beta_consolidation"},
)


def capture_launch_attribution() -> None:
    if "launch_attribution" not in st.session_state:
        st.session_state.launch_attribution = next(
            (dict(tags) for tags in LAUNCH_ATTRIBUTION_TAGS
             if all(st.query_params.get_all(name) == [value] for name, value in tags.items())),
            {},
        )


def brand_footer() -> None:
    st.markdown(
        f'<div role="contentinfo">{escape(BRAND_PRINCIPLE)}</div>',
        unsafe_allow_html=True,
    )


def landing():
    with st.container(key="welcome_page"):
        value_hero()
        welcome_walkthrough()
        connect, explore = st.columns(2)
        with connect.container(border=True):
            st.subheader("Connect Alpaca Paper")
            key, secret, ai = credential_inputs()
            if st.button("Verify & Launch Workspace", type="primary", width="stretch",
                         disabled=not (key.strip() and secret.strip())):
                config = BetaSessionConfig(alpaca_key=key.strip(), alpaca_secret=secret.strip(), openai_key=ai.strip())
                refresh_paper_connection(config)
                if st.session_state.get("paper_connection") == "verified":
                    st.rerun()
            if st.session_state.get("paper_connection") == "failed":
                st.error("Verification failed. Check your paper keys.")
            st.markdown("[Create paper keys](https://app.alpaca.markets/signup) · "
                        "[Optional OpenAI key](https://platform.openai.com/api-keys)")
        with explore.container(border=True):
            st.subheader("Explore Verified Demo")
            st.write("28 historical paper sessions · Sep 4 – Oct 19, 2026")
            st.write("Inspect decisions, losses and days without trades. Try a historical strategy without connecting an account.")
            if st.button("Explore Verified Demo (No Keys)", width="stretch"):
                st.session_state.demo_open = True
                st.rerun()
            st.caption("Read-only records. No live orders.")

        st.markdown(
            """<div class="welcome-trust"><span>Hard Principal &amp; Spread Loss Caps</span>
            <span>HMAC-SHA256 Signed Receipts</span><span>Zero Live-Money Risk</span></div>""",
            unsafe_allow_html=True,
        )
        st.markdown(
            f'<p class="welcome-links" style="text-align:center">'
            '<a href="https://github.com/Djcezile/Lockean-lite">GitHub</a> · '
            '<a href="https://djcezile.github.io/Lockean-lite/">Proof Site</a></p>',
            unsafe_allow_html=True,
        )
        st.subheader("Give Beta Feedback")
        st.write("Choose a category to open a prefilled GitHub issue. GitHub requires sign-in to submit. "
                 "Leave out API keys and account details.")
        for category, prompt in DISCOVERY_FEEDBACK.items():
            st.link_button(category, feedback_url(category, prompt))
        brand_footer()


DISCOVERY_FEEDBACK = {
    "Bug Report / Edge Case": "What did you expect, what happened, and how can we reproduce it?",
    "UX Confusion / Onboarding Friction": "Where did you get stuck, and what did you expect to see next?",
    "Next Requested Asset Beyond SPY": "Which ticker or asset would you try next, and what would you use it for?",
}


def feedback_url(category=None, prompt=None):
    if category is not None:
        query = urlencode({
            "title": f"[Beta Feedback] {category}: ",
            "body": f"**Category:** {category}\n\n**Mode tested:**\n\n{prompt}\n",
        })
        return f"https://github.com/Djcezile/Lockean-lite/issues/new?{query}"

    feedback_query = urlencode({
        "title": "[Beta Feedback] ",
        "body": (
            "**Mode Tested:** (Zero-Key Demo / Backtest Sandbox / Live Alpaca Paper)\n\n"
            "**What worked smoothly:**\n\n"
            "**Where I got stuck or saw an issue:**\n\n"
            "**Top feature or strategy request:**\n"
        ),
    })
    return f"https://github.com/Djcezile/Lockean-lite/issues/new?{feedback_query}"


def feedback_link():
    st.link_button("Give Beta Feedback", feedback_url(), type="primary")


def paper_backend_ready() -> bool:
    return (
        hasattr(beta_session, "PendingOptionClose")
        and hasattr(beta_session, "PROTECTIVE_POLL_SECONDS")
        and callable(getattr(trade_journal, "option_gain_observations", None))
        and callable(getattr(trade_journal, "reconcile_post_loss_cooldowns", None))
    )


def run_and_record_paper_cycle(config: BetaSessionConfig, *, rerun: bool = True, eod_only: bool = False) -> BetaCycleReport:
    if not paper_backend_ready():
        reset_cycle_scheduling()
        message = "The paper cycle backend is updating. Refresh after the app restarts."
        st.warning(message)
        return BetaCycleReport("HOLD", "paper_backend_updating", message)
    cancel_queued_cycle()
    config = with_journal_settings(config)
    with st.status("Executing automated SPY decision cycle...", expanded=True):
        st.caption("Safety checks can stop the cycle early.")
        st.text("1. Fetching live market evidence & paper account state")
        st.text("2. Generating signal proposal")
        st.text("3. Verifying Lockean Authority & risk caps")
        st.text("4. Routing to Alpaca Paper Execution Gateway")
        def execute():
            option_state = st.session_state.setdefault("option_profit_state", {})
            if eod_only:
                return run_single_beta_cycle(config, eod_only=True, option_profit_state=option_state)
            profit_state = st.session_state.setdefault("share_profit_state", {})
            if rerun:
                return run_single_beta_cycle(config, profit_state=profit_state, option_profit_state=option_state)
            return run_single_beta_cycle(
                config, monitor_share_exits=True, profit_state=profit_state,
                option_profit_state=option_state,
            )

        try:
            report = _journal_paper_action(config, execute)
        except SessionBusy:
            report = _locked_paper_report()
            record_paper_report(config, report)
        except Exception:
            report = BetaCycleReport(
                "SUBMISSION_UNCONFIRMED", "cycle_interrupted",
                "The cycle was interrupted. Check Alpaca paper orders before retrying.",
            )
            record_paper_report(config, report)
    _refresh_paper_after_action(config)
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


def session_journal() -> TradeJournal:
    path = os.environ.get("LOCKEAN_JOURNAL_PATH", "").strip()
    return TradeJournal(Path(path) if path else runtime_root(ROOT_DIR) / "data" / "session_journal.jsonl",
                        os.environ.get("LOCKEAN_JOURNAL_DATABASE_URL", "").strip())


def append_journal_rows(rows) -> bool:
    account = st.session_state.get("journal_account")
    if st.session_state.get("paper_connection") != "verified" or not account:
        return False
    try:
        store = session_journal()
        store.append(account, rows)
        records = store.read(account)
        if not {row["event_id"] for row in rows} <= {row["event_id"] for row in records}:
            raise ValueError("paper_journal_write_unverified")
        st.session_state.journal_rows = records
        return True
    except Exception:
        st.session_state.journal_warning = "Trade history could not be saved or loaded. Paper safety checks are still active."
        return False


def refresh_trade_journal(client) -> None:
    now = datetime.now(NEW_YORK)
    previous = st.session_state.get("journal_checked_at")
    if previous is not None and now - previous < timedelta(minutes=1):
        return
    st.session_state.journal_checked_at = now
    try:
        account = st.session_state.journal_account
        store = session_journal()
        records = store.read(account)
        st.session_state.journal_rows = records
        if unconfirmed_submission(records):
            st.session_state.paper_reconciliation_required = True
        events = broker_journal_events(client, records)
        if events:
            store.append(account, events)
            st.session_state.journal_rows = store.read(account)
        st.session_state.pop("journal_warning", None)
    except Exception:
        st.session_state.journal_warning = "Alpaca trade history could not be checked. Showing the history already saved."


def strategy_history_key(config):
    return strategy_journal_key(config)


def public_strategy_label(config):
    if getattr(config, "strategy", None):
        return f"Custom strategy {strategy_history_key(config)[:6]}"
    return PLAIN_STRATEGIES.get(config.signal_mode, "Selected strategy")


def observe_option_gain(order_ids, credit, instant):
    rows = trade_journal.option_gain_observations(
        st.session_state.get("journal_rows", []), st.session_state.setdefault("journal_ranges", {}),
        order_ids, credit, instant,
    )
    if rows:
        st.session_state.setdefault("journal_pending", []).extend(rows)


def flush_journal_rows(*rows):
    pending = st.session_state.pop("journal_pending", [])
    if not (pending or rows) or append_journal_rows([*pending, *rows]):
        return True
    if st.session_state.get("journal_account"):
        # Keep unsaved events in this browser session while the store is unavailable.
        st.session_state.journal_pending = [*pending, *rows]
    return False


def tuner_explanations(tuning):
    messages = []
    for direction, setting in tuning.items():
        side = "Trades that expect a rise" if direction == "Bullish" else "Trades that expect a fall"
        if setting.paused:
            messages.append(f"{side} are paused because recent losses outweighed gains.")
        elif setting.contract_limit is not None:
            messages.append(f"{side} can use up to {setting.contract_limit} contracts while recent results are weak.")
        if setting.target_profit is not None:
            messages.append(f"{side} use a {setting.target_profit}% profit target and start watching for a pullback "
                            f"at {setting.trailing_activation}% gain, based on recent winning trades.")
    return messages


def with_journal_settings(config):
    if not all(hasattr(config, field) for field in (
        "option_tuning", "option_observer", "stop_loss_reset_at", "stop_loss_reset_account",
        "share_close_account", "share_close_order_hashes",
    )):
        return config
    if st.session_state.get("paper_connection") != "verified" or not st.session_state.get("journal_account"):
        return config
    records = st.session_state.get("journal_rows", [])
    now = datetime.now(NEW_YORK)
    tuning = {}
    if getattr(config, "enable_auto_tuning", st.session_state.get("enable_strategy_tuning", True)) and not st.session_state.get("journal_warning"):
        strategy = strategy_history_key(config)
        reset = max((row["at"] for row in records if row["kind"] == "tuning_reset"), default=None)
        trades = [row for row in completed_trades(records) if row.get("strategy_key") == strategy]
        tuning = tune_options(trades, now=now, after=datetime.fromisoformat(reset) if reset else None)
        messages = tuner_explanations(tuning)
        prior = max((row for row in records if row["kind"] == "adjustment" and row.get("strategy_key") == strategy
                     and (reset is None or row["at"] > reset)), key=lambda row: row["at"], default=None)
        if messages != (prior["notes"] if prior else []):
            st.session_state.setdefault("journal_pending", []).append({
                "kind": "adjustment", "event_id": uuid4().hex, "strategy_key": strategy, "notes": messages,
                "at": now.isoformat(), "explanation": " ".join(messages) or "Automatic adjustments ended. Your settings are in use.",
            })
    close_hashes = authorized_share_close_hashes(records)
    config = replace(config, option_tuning=tuning, option_observer=observe_option_gain,
                     share_close_account=st.session_state.journal_account, share_close_order_hashes=close_hashes,
                     stop_loss_reset_at=st.session_state.get("stop_loss_reset_at"),
                     stop_loss_reset_account=st.session_state.journal_account)
    if hasattr(config, "protective_journal"):
        config = replace(config, protective_journal=session_journal(), protective_account=st.session_state.journal_account,
                         post_loss_cooldown_minutes=os.environ.get("LOCKEAN_EXPERIMENTAL_POST_LOSS_MINUTES", "15"))
    return config


def journal_decision_text(report):
    message = plain_report(report)
    if message != plain_decision("unlisted_reason"):
        return message
    return {
        "SUBMITTED": "Alpaca accepted the paper order. A fill has not been confirmed.",
        "SUBMISSION_UNCONFIRMED": "Alpaca did not confirm the order. Check your paper orders before trying again.",
        "OPEN_ORDERS_CANCELED": "The app asked Alpaca to cancel the open orders.",
    }.get(report.status, "No new trade was sent because a required check did not pass.")


def record_paper_report(config: BetaSessionConfig, report: BetaCycleReport) -> bool:
    records = st.session_state.get("live_decisions", ())
    metadata = {item.name for item in fields(report)}
    if {"git_commit_sha", "strategy_mode"}.issubset(metadata):
        report = replace(
            report, git_commit_sha=audit_checkout_sha(),
            strategy_mode="custom" if getattr(config, "strategy", None) else getattr(config, "signal_mode", None),
        )
    now = datetime.now(NEW_YORK)
    st.session_state.live_decisions = (*records[-19:], (now, report))
    order_id = report.paper_order_id
    close_hashes = []
    if order_id and report.reason == "paper_share_close_submitted" and report.authority_status == "AUTHORIZED":
        close_hashes = [journal_id(value.strip()) for value in order_id.split(",") if value.strip()]
    persisted = flush_journal_rows({
        "kind": "decision", "event_id": uuid4().hex, "at": now.isoformat(),
        "strategy": public_strategy_label(config), "strategy_key": strategy_history_key(config),
        "order": journal_id(order_id) if order_id else None, "status": report.status,
        "option_entry": report.status == "SUBMITTED" and not report.share_symbol,
        "share_close_order_hashes": close_hashes,
        "explanation": journal_decision_text(report), "authority": report.authority_status,
        "regime": report.regime, "regime_source": getattr(report, "regime_source", None),
    })
    if report.status == "SUBMISSION_UNCONFIRMED":
        st.session_state.paper_reconciliation_required = True
    return persisted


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
        "ADX and ATR routing runs locally on completed bars and requires zero OpenAI tokens. "
        "An optional OpenAI key enables a second opinion with live Alpaca news. "
        "If that request fails, the local signal is used. Historical replay uses bars only.",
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
    "auto_regime": "Automatic Market Adaptation (Recommended)",
    "baseline_rule": "Trend Following",
    "rsi_mean_reversion": "Bounce & Pullback Reversal",
    "momentum_breakout": "Breakout Momentum",
    "ai_provider": "Use an AI recommendation",
}

def displayed_strategy_name(name):
    if advanced_mode():
        return name
    return next((PLAIN_STRATEGIES[key] for key, label in STRATEGY_LABELS.items() if label == name), name)


PLAIN_ADAPTIVE_GUIDE = (
    "Checks whether prices are trending, moving sideways, or moving more sharply than usual. "
    "It then chooses a rule suited to those conditions.",
    "Changing conditions where no single rule fits every market.",
    "Runs on its own with no OpenAI key or credits needed. Add a key if you want a second opinion. "
    "If that request fails, the local rule still runs.",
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
        short_enabled = (getattr(config, "allow_short", False) and (strategy is None or strategy.allow_short)
                         and not getattr(config, "require_profit_first_trend", False))
        if short_enabled:
            st.caption("Bearish signals use puts or SH." if advanced_mode() else "Bearish signals use puts or inverse funds.")
        else:
            st.caption("Long-only signals enabled.")
        if strategy:
            st.text(f"Custom strategy: {strategy.strategy_name}")
        if strategy and advanced_mode():
            if mode == "baseline_rule":
                st.caption(f"Fast SMA {strategy.param_1} · Slow SMA {strategy.param_2}")
            elif mode == "rsi_mean_reversion":
                st.caption(
                    f"RSI {strategy.param_1} · Entry {strategy.param_2} "
                    f"· Exit {strategy.exit_threshold}"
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
    preset_labels = STRATEGY_LABELS if advanced_mode() else PLAIN_STRATEGIES
    labels = {**preset_labels, **{key: f"Custom · {item.strategy_name}" for key, item in saved.items()}}
    selector, builder = st.columns([3, 2])
    mode = selector.selectbox(
        "Strategy Selector", tuple(labels), format_func=labels.__getitem__, key="strategy_selector",
        on_change=reset_cycle_scheduling,
        help="This selection applies to the live paper cycle and the historical sandbox.",
    )
    with builder.expander("Create Custom Strategy (Guided Builder)"):
        with st.expander("Beginner Cheat Sheet: Which Template Should I Pick?"):
            st.markdown(
                f"- **{preset_labels['baseline_rule']}:** Ride a steady trend, like staying on a moving walkway.\n"
                f"- **{preset_labels['rsi_mean_reversion']}:** Look for a price that may snap back like a stretched rubber band.\n"
                f"- **{preset_labels['momentum_breakout']}:** Wait for price to break out of its recent range, then follow the move."
            )
        st.write("Start with a built-in rule, adjust its parameters, then save it for this browser session.")
        name = st.text_input("Strategy name", max_chars=60)
        rule = st.selectbox("Base rule", ("baseline_rule", "rsi_mean_reversion", "momentum_breakout"), format_func=preset_labels.__getitem__, key="custom_base_rule")
        second = None
        exit_rsi = 55
        if rule == "baseline_rule":
            st.caption("A shorter average reacts faster to changes.")
            first = st.slider("Fast SMA bars" if advanced_mode() else "Short average window", 1, 199, 5, key="fast_average_window")
            st.caption("Left reacts faster. Right smooths more noise.")
            second = st.slider("Slow SMA bars" if advanced_mode() else "Long average window", 2, 200, 20, key="slow_average_window")
            st.caption("Left tracks price. Right follows longer trends.")
        elif rule == "rsi_mean_reversion":
            st.caption("Compares recent gains with losses.")
            first = st.slider("RSI period" if advanced_mode() else "Gain and loss lookback", 1, 200, 14, key="rebound_lookback")
            st.caption("Left responds faster. Right averages more moves.")
            second = st.slider("Oversold entry threshold", 1, 49, 30)
            st.caption("Left requires deeper drops. Right enters sooner.")
            exit_rsi = st.slider("Exit threshold", 51, 99, 55)
            st.caption("Left exits earlier. Right requires stronger rebounds.")
        else:
            st.caption("Breakouts cross a recent high or low.")
            first = st.slider("Breakout lookback bars", 1, 200, 10)
            st.caption("Left tracks shorter ranges. Right looks further.")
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
    if not {"instrument_mode", "option_take_profit_pct", "option_stop_loss_pct", "signal_mode", "strategy"}.issubset(item.name for item in fields(config) if item.init):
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
    eod_poll: datetime | None = None
    exit_only: str = ""


def auto_session_breaker(
    session: AutoSession, *, market_open: bool, report: BetaCycleReport | None = None,
) -> str | None:
    if report is not None:
        if report.status == "SUBMISSION_UNCONFIRMED":
            return "Submission unconfirmed. Review paper orders before continuing."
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
    if not session.exit_only and session.cycles_completed >= session.max_cycles:
        return "Maximum cycles reached."
    return None


def apply_breaker(session, report, reason):
    # Keep risk-reducing checks armed for existing inventory, never for unknown submissions.
    telemetry = st.session_state.get("paper_telemetry")
    snapshot = telemetry[0] if telemetry else None
    exposed = snapshot and (snapshot.managed_spreads or snapshot.pending_spread_units or
                            any(position.symbol in ("SPY", "SH") for position in snapshot.positions))
    if (st.session_state.get("paper_connection") == "verified"
            and report.status != "SUBMISSION_UNCONFIRMED" and report.reason != "market_closed"
            and (exposed or report.status == "SUBMITTED")):
        st.session_state.active_auto_session = replace(session, exit_only=reason)
    else:
        stop_auto_session(reason)


def read_auto_clock(config: BetaSessionConfig):
    def fetch():
        with paper_client(config) as client:
            return client.get_clock()

    clock = beta_session.retry_clock(fetch)
    if clock.timestamp.utcoffset() is None or clock.next_close.utcoffset() is None:
        raise ValueError("Invalid Alpaca clock.")
    return clock


@st.fragment(run_every=10)
def monitor_auto_session(config: BetaSessionConfig) -> None:
    session = st.session_state.get("active_auto_session")
    if session is None:
        return
    if not paper_backend_ready():
        stop_auto_session("The paper cycle backend is updating. Refresh after the app restarts.")
        st.rerun()
    if (
        st.session_state.get("dashboard_tab", LIVE_TAB) != LIVE_TAB
        or st.session_state.get("paper_connection") != "verified"
        or st.session_state.get("paper_reconciliation_required")
    ):
        stop_auto_session("The live tab or verified paper connection is no longer active.")
        st.rerun()

    try:
        _ensure_auto_writer(config)
        clock = read_auto_clock(config)
        now = clock.timestamp.astimezone(NEW_YORK)
    except SessionBusy:
        stop_auto_session("Another paper session controls this account.")
        st.rerun()
    except Exception:
        stop_auto_session("Could not verify session ownership or the Alpaca market clock.")
        st.rerun()

    reason = auto_session_breaker(session, market_open=clock.is_open)
    if reason or now.date() != session.market_date or now >= clock.next_close:
        stop_auto_session(reason or "The current market session ended.")
        st.rerun()

    cutoff = session.eod_poll is not None or clock.next_close - now <= timedelta(minutes=DEFAULT_EOD_ENTRY_CUTOFF_MINUTES)
    cutoff = cutoff and config.auto_flatten_eod

    entries_closed = bool(session.exit_only) or clock.next_close - now <= timedelta(minutes=config.new_entry_cutoff_minutes)
    due = session.last_run is None or now >= session.last_run + timedelta(seconds=session.cadence_seconds)
    # Re-read the broker after close requests until flat. Polls are not new decisions.
    if cutoff and (session.eod_poll is None or now >= session.eod_poll + timedelta(seconds=10)):
        session = replace(session, eod_poll=now)
        st.session_state.active_auto_session = session
        report = run_and_record_paper_cycle(config, rerun=False, eod_only=True)
        reason = auto_session_breaker(session, market_open=True, report=report)
        if reason or report.reason == "no_shares_to_flatten":
            stop_auto_session(reason or "No remaining managed positions detected.")
        st.rerun()
    if due and not entries_closed and not cutoff:
        session = replace(session, cycles_completed=session.cycles_completed + 1, last_run=now)
        st.session_state.active_auto_session = session
        st.session_state.auto_session_progress = session
        report = run_and_record_paper_cycle(config, rerun=False)
        if config.auto_flatten_eod and report.reason == "end_of_day_entry_cutoff":
            st.session_state.active_auto_session = replace(session, eod_poll=now)
            report = run_and_record_paper_cycle(config, rerun=False, eod_only=True)
        reason = auto_session_breaker(session, market_open=True, report=report)
        if reason:
            apply_breaker(session, report, reason)
        st.rerun()

    protection = st.session_state.setdefault("share_profit_state", {})
    # Poll exits on the fragment's 10-second cadence, independently of entry cycles.
    report = None
    if not cutoff:
        try:
            report = _journal_paper_action(
                config, lambda: beta_session.monitor_beta_share_exits(
                    with_journal_settings(config), protection,
                    option_profit_state=st.session_state.setdefault("option_profit_state", {}),
                ),
                should_record=lambda report: report.status != "HOLD"
                or bool(auto_session_breaker(session, market_open=True, report=report)),
            )
        except (SessionBusy, OSError):
            stop_auto_session("Paper ownership or the last order could not be verified.")
            st.rerun()
    if report is not None:
        if config.auto_flatten_eod and report.reason == "end_of_day_entry_cutoff":
            st.session_state.active_auto_session = replace(session, eod_poll=now)
            report = run_and_record_paper_cycle(config, rerun=False, eod_only=True)
            if report.status == "SUBMISSION_UNCONFIRMED" or report.reason == "no_shares_to_flatten":
                stop_auto_session(report.message)
            st.rerun()
        reason = auto_session_breaker(session, market_open=True, report=report)
        if report.reason.startswith(("spread_", "pdt_")):
            st.warning(instrument_text(report.message))
        if report.status != "HOLD" or reason:
            _refresh_paper_after_action(config)
        if reason:
            apply_breaker(session, report, reason)
            if not session.exit_only or "active_auto_session" not in st.session_state:
                st.rerun()
        if report.status in {"TRAILING_PROFIT_EXIT", "TAKE_PROFIT_EXIT", "RISK_STOP_EXIT", "STALE_EXIT_CANCELED"}:
            st.success(f"{report.status} · {report.message}" if advanced_mode() else plain_report(report))
    if report is None or report.status == "HOLD":
        flush_journal_rows()
        refresh_paper_connection(config, clock=clock)
    if st.session_state.get("paper_connection") != "verified":
        stop_auto_session("Could not verify the paper connection while refreshing telemetry.")
        st.rerun()
    if session.exit_only:
        st.warning(f"EXIT ONLY · {session.exit_only}")
    else:
        st.success(f"RUNNING · Cycle {session.cycles_completed}/{session.max_cycles}")
    if entries_closed:
        st.caption("Entries closed. Monitoring exits.")
    if session.last_run:
        st.caption(f"Last run {session.last_run:%b %d %H:%M:%S %Z}")
    render_paper_telemetry(config)


def render_auto_session(config: BetaSessionConfig, *, blocked: bool) -> None:
    with st.container(border=True):
        st.subheader("Continuous Auto-Session (Active Tab)")
        st.caption("Keep Live Control Room open. Switching tabs stops.")
        st.caption("Managed options and shares can close automatically.")
        running = st.session_state.get("active_auto_session") is not None
        cadence = st.selectbox("Cadence", (1, 5, 15), index=1, format_func=lambda value: (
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
                        _ensure_auto_writer(config)
                        session = AutoSession(
                            cadence * 60, cap, clock.timestamp.astimezone(NEW_YORK).date(),
                        )
                        st.session_state.active_auto_session = session
                        st.session_state.auto_session_progress = session
                        st.session_state.pop("auto_session_stop", None)
                        st.rerun()
                except SessionBusy:
                    st.warning("Another paper session controls this account.")
                except Exception:
                    st.error("Could not verify session ownership or the Alpaca market clock.")
            reason = st.session_state.get("auto_session_stop")
            if reason and "auto_session_progress" in st.session_state:
                session = st.session_state.auto_session_progress
                st.info(f"STOPPED · Cycle {session.cycles_completed}/{session.max_cycles} · {reason}")
                if session.last_run:
                    st.caption(f"Last run {session.last_run:%b %d %H:%M:%S %Z}")


def open_decision_log() -> None:
    st.session_state.dashboard_tab = DECISION_LOG_TAB


def position_lifecycle_guide() -> None:
    with st.container():
        st.markdown("**How Positions Open, Flip & Close (Overnight Protection)**")
        if not advanced_mode():
            st.write(
                "The app checks loss and profit thresholds while Auto-Session runs. It stops new entries "
                "30 minutes before the scheduled close and can request an exit five minutes before close. "
                "An open order can delay a close. Prices can move beyond a monitored threshold before an order fills."
            )
            return
        st.markdown(
            "1. **Bullish signal → SPY upside exposure.** The beta uses a defined-risk SPY call spread "
            "or cash-funded SPY shares in shares-only mode.\n"
            "2. **Bearish signal → Bear put spread or SH.** SH targets the inverse of the S&P 500’s daily move. "
            "A cash-funded buy caps the investment loss at its purchase cost. Auto-Session can add one "
            "SH tranche when the original stop floor is above its entry and the combined buy fits the "
            "share and principal caps. Its initial order reserves part of that capacity.\n"
            "3. **Signal flip → Close the opposite shares first.** The app requests a close and waits "
            "for the broker to clear the position and order before a later cycle can enter the other side.\n"
            "4. **Intraday exits.** Auto-Session monitors the ATR loss stop and your take-profit target. "
            "After a 0.5% observed gain, the floor rises to at least two cents above entry and follows "
            "the observed peak on share positions. For option spreads, the trailing lock watches the "
            "executable spread credit and requests a close after the gain pulls back from its peak. "
            "Prices can move past these levels before a tick or fill.\n"
            "5. **End-of-day or manual exit.** New entries stop 30 minutes before the scheduled close, "
            "usually 3:30 PM ET. With Auto-Session active, the app checks for SPY and SH "
            "shares and managed debit spreads five minutes before the scheduled close, usually 3:55 PM ET. You can also click "
            "**Flatten Open Positions Now** during market hours. Conflicting pending orders can block "
            "a close. Check Recent Broker Orders for fills before assuming you’re flat."
        )


def _visible_paper_writer():
    account = st.session_state.get("journal_account")
    if st.session_state.get("paper_connection") != "verified" or not account or st.session_state.get("auto_writer_lease"):
        return None, None
    try:
        return inspect_session_state(runtime_root(ROOT_DIR), account)
    except (OSError, ValueError):
        return {"pid": None, "mode": "unavailable"}, None


def _writer_signature(owner, marker):
    return (owner["mode"], owner["pid"], marker) if owner else (None, None, marker)


@st.fragment(run_every=10)
def watch_paper_writer():
    owner, marker = _visible_paper_writer()
    previous = st.session_state.get("visible_paper_writer")
    signature = _writer_signature(owner, marker)
    if signature != previous:
        st.rerun()


def render_cycle_action(config: BetaSessionConfig, clock) -> None:
    # A Cloud source refresh can briefly leave an older backend in memory.
    required_fields = B6_RISK_FIELDS | {
        "instrument_mode", "execution_style", "opening_option_cooldown_minutes", "max_daily_stop_losses",
        "option_take_profit_pct", "option_stop_loss_pct", "max_open_option_tranches",
        "option_trailing_activate_pct", "option_trailing_drawdown_pct",
        "stop_loss_reset_at", "stop_loss_reset_account", "option_tuning", "option_observer",
        "share_close_account", "share_close_order_hashes",
        "signal_mode", "strategy", "require_profit_first_trend", "allow_short", "auto_flatten_eod",
        "stale_entry_cancel_seconds", "share_position_cap", "take_profit_pct", "trailing_stop_pct",
        "new_entry_cutoff_minutes", "post_exit_cooldown_seconds", "max_tranches",
    }
    if (not paper_backend_ready()
            or not required_fields.issubset(item.name for item in fields(config) if item.init)):
        reset_cycle_scheduling()
        st.warning("The paper cycle backend is updating. Refresh after the app restarts.")
        return
    connected = st.session_state.get("paper_connection") == "verified"
    account = st.session_state.get("journal_account")
    root = runtime_root(ROOT_DIR)
    if st.session_state.get("paper_reconciliation_required"):
        stop_auto_session("Check the previous paper order before continuing.")
    owner, marker = _visible_paper_writer()
    if marker:
        st.session_state.paper_reconciliation_required = True
    if st.session_state.get("paper_reconciliation_required") and owner is None:
        st.warning("The previous order outcome is unconfirmed. Check your Alpaca paper orders before continuing.")
        records = st.session_state.get("journal_rows", [])
        current = (account, marker, tuple(sorted(pending_submission_ids(records))))
        previous = st.session_state.get("paper_reconciliation_snapshot")
        st.session_state.paper_reconciliation_snapshot = current
        if st.button("I checked my paper orders", disabled=not account or marker == "unavailable"):
            try:
                if previous != current:
                    raise ReconciliationRequired()
                with acquire_session(root, account, "streamlit") as lease:
                    journal = session_journal()
                    if not flush_journal_rows():
                        raise ReconciliationRequired()
                    actual = tuple(sorted(pending_submission_ids(journal.read(account))))
                    if lease.mutation_token() != marker or actual != current[2]:
                        raise ReconciliationRequired()
                    journal.append(account, [{"kind": "submission_reconciled", "event_id": uuid4().hex,
                                               "at": datetime.now(NEW_YORK).isoformat(), "submission_ids": list(actual),
                                               "recovery_marker": marker}])
                    if marker is not None:
                        lease.clear_mutation(marker)
                    st.session_state.journal_rows = journal.read(account)
                    st.session_state.paper_reconciliation_required = False
                st.rerun()
            except Exception:
                st.warning("The order record changed or could not be saved. Refresh paper telemetry and review it again.")
    st.session_state.visible_paper_writer = _writer_signature(owner, marker)
    writer_busy = owner is not None
    if owner:
        if owner["mode"] == "cli":
            st.info(f"Autonomous CLI Session Active (PID {owner['pid']}) — Trading controls locked to telemetry mode")
        elif owner["mode"] == "unavailable":
            st.warning("Could not verify paper session ownership. Trading controls are paused.")
        else:
            st.info("Another paper session controls this account. Trading controls are locked to telemetry mode.")
    needs_openai = config.signal_mode == "ai_provider" and not config.openai_key
    blocked = writer_busy or not connected or needs_openai or st.session_state.get("paper_reconciliation_required", False)
    cycle_disabled = blocked or st.session_state.get("active_auto_session") is not None
    st.caption("Signal → Authority review → approved paper submission")
    execute, flatten, cancel = st.columns(3)
    if execute.button("Execute 1 Automated SPY Cycle (Paper)", type="primary", disabled=cycle_disabled) and not cycle_disabled:
        run_and_record_paper_cycle(config)
    exit_locked = writer_busy or not connected or st.session_state.get("paper_reconciliation_required", False)
    if flatten.button(
        "Flatten Open Positions Now",
        disabled=exit_locked,
    ) and not exit_locked:
        reset_cycle_scheduling()
        with st.spinner("Requesting paper share closes…"):
            try:
                option_state = st.session_state.setdefault("option_profit_state", {})
                _journal_paper_action(config, lambda: beta_session.flatten_beta_positions(
                    with_journal_settings(config), option_profit_state=option_state,
                ))
            except (SessionBusy, OSError):
                record_paper_report(config, _locked_paper_report())
        _refresh_paper_after_action(config)
        st.rerun()

    if cancel.button(
        "Cancel Open Orders",
        help="Stops Auto-Session and requests cancellation of open SPY, SH and SPY option entry and exit orders.",
        disabled=exit_locked,
    ) and not exit_locked:
        reset_cycle_scheduling()
        with st.spinner("Requesting paper order cancellations…"):
            try:
                _journal_paper_action(config, lambda: beta_session.cancel_beta_open_orders(config))
            except (SessionBusy, OSError):
                record_paper_report(config, _locked_paper_report())
        _refresh_paper_after_action(config)
        st.rerun()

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
                         "STALE_ORDER_CANCELED", "STALE_EXIT_CANCELED", "OPEN_ORDERS_CANCELED", "RISK_STOP_EXIT", "TAKE_PROFIT_EXIT", "TRAILING_PROFIT_EXIT"):
            st.success(f"{last.status} · {text}")
        elif last.status == "SUBMISSION_UNCONFIRMED":
            st.warning(f"SUBMISSION_UNCONFIRMED · {text}")
        else:
            st.info(f"HOLD · {text}")
        st.button("View Decision & Authority Log", on_click=open_decision_log)
    if connected and needs_openai:
        st.caption("Add OpenAI credentials or select deterministic rules.")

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
        st.caption("Stay connected. Expires 15 minutes after open.")
    if st.session_state.pop("paper_queue_expired", False):
        st.warning("The queued cycle expired. Run a new cycle manually.")
    if connected and st.button("Refresh Paper Telemetry"):
        refresh_paper_connection(config)
        st.rerun()


def backtest_sandbox(config: BetaSessionConfig) -> None:
    st.caption("Simulation only. No paper account changes.")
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
        st.caption("Add an OpenAI key for AI backtests.")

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
        st.caption(f"{symbol} · {label} · {displayed_strategy_name(result.strategy_name)}")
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
        st.altair_chart(chart_typography(equity_line + initial_cash_line), width="stretch")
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
        "regime_source": getattr(report, "regime_source", None),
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
    st.write(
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
    st.write(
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


def render_autonomous_profile(config):
    root, account = runtime_root(ROOT_DIR), st.session_state.journal_account
    saved = None
    try:
        saved = load_profile(root, account)
    except ProfileValidationError as error:
        code = str(error)
        if code != "autonomous_profile_missing":
            st.info(
                code if advanced_mode() else
                "Choose your current settings and save the plan again for this paper account. "
                "If the profile file is damaged, restore it before saving."
            )
    if st.button("Save as Autonomous Profile", disabled=config.signal_mode == "ai_provider" and config.strategy is None):
        try:
            strategy = config.strategy or resolve_strategy(config.signal_mode)
            saved = StrategyProfile.from_config(strategy, config)
            save_profile(root, account, saved)
            st.success("Saved this strategy for the autonomous paper launcher on this host.")
        except (OSError, ValueError, AttributeError) as error:
            code = str(error) if isinstance(error, ProfileValidationError) else "autonomous_profile_save_failed"
            saved = None
            st.error(code if advanced_mode() else "Could not save the plan. Check that the local profile file is valid and writable.")
    if saved is None:
        return
    try:
        budgets = _risk_preview(BetaSessionConfig(**saved.config_settings()))
    except ValueError as error:
        budgets, effective_settings, overrides = None, None, [str(error)]
    else:
        effective_settings, overrides = saved.effective_settings(budgets)
    if advanced_mode():
        with st.expander("Saved vs. Effective Runtime Settings"):
            st.json({
                "profile_schema_version": PROFILE_SCHEMA_VERSION, "saved_settings": saved.sanitized_settings(),
                "reference_equity": {
                    "current": str(budgets.current_equity) if budgets and budgets.current_equity is not None else None,
                    "session_start": str(budgets.session_start_equity) if budgets and budgets.session_start_equity is not None else None,
                },
                "effective_settings": effective_settings, "active_overrides": list(overrides),
            })
    else:
        with st.expander("Saved auto-trading plan"):
            label = PLAIN_STRATEGIES.get(saved.strategy.base_rule_type, "Your selected strategy")
            st.write(f"Strategy: {label}. The launcher uses the saved plan for this paper account.")
            if budgets:
                style = "active day trading" if budgets.execution_style == "active_scalp" else "small-account protection"
                st.write(f"Up to {money(budgets.per_proposal_max_loss)} per trade and {money(budgets.daily_loss_halt)} in daily losses. Uses {style}.")
            for code in overrides:
                st.caption(_SIMPLE_RISK_OVERRIDES.get(code, "Check the paper account and save the plan again."))
            st.caption(RISK_BUDGET_DISCLOSURE)


def render_trade_journal() -> None:
    st.subheader("Trade History")
    if st.session_state.get("paper_connection") != "verified":
        st.write("Connect your Alpaca Paper account to see your private trade history.")
        return
    if not session_journal().database_url:
        st.write("This app saves history locally. Streamlit Cloud can clear local files during a restart.")
    if warning := st.session_state.get("journal_warning"):
        st.warning(warning)
    records = st.session_state.get("journal_rows", [])
    trades = completed_trades(records)
    effective = max((row for row in records if row["kind"] == "session_effective_config"),
                    key=lambda row: row["at"], default=None)
    if effective and advanced_mode():
        with st.expander("Last Autonomous Session · Saved vs. Effective Runtime Settings"):
            st.json({key: effective[key] for key in ("profile_schema_version", "saved_settings",
                     "effective_settings", "reference_equity", "active_overrides")})
    cli_sessions = [row for row in records if row["kind"] == "session" and row.get("source") == "cli"]
    cli_decisions = [row for row in records if row["kind"] == "decision" and row.get("source") == "cli"]
    if cli_decisions:
        with st.expander("Autonomous CLI Sessions · Verified Session Explorer"):
            if cli_sessions:
                totals = []
                for row in cli_sessions:
                    closed = [trade for trade in trades if trade.get("session_id") == row["session_id"]]
                    pnl = sum((Decimal(trade["net_pnl"]) for trade in closed if trade.get("net_pnl") is not None),
                              Decimal(0))
                    totals.append({"Time": row["at"], "Strategy": row["strategy"],
                                   "Confirmed closed trades": len(closed), "Realized P&L before fees ($)": str(pnl)})
                st.dataframe(totals, hide_index=True, width="stretch")
            st.dataframe([{"Time": row["at"], "Strategy": row["strategy"], "Market regime": row.get("regime"),
                           "Result": row["status"], "Authority": row.get("authority"),
                           "Receipt fingerprint": row.get("receipt_fingerprint")} for row in cli_decisions[-30:]],
                         hide_index=True, width="stretch")
    events = [row for row in records
              if row["kind"] in {"decision", "adjustment", "auto_tuning_adjustment", "tuning_reset", "stop_reset"}]
    latest = latest_broker_records(records)
    events.extend(row for (kind, _), row in latest.items() if kind == "fill")
    events.extend(
        {"kind": "retracted", "at": row["reconciled_at"], "strategy": row.get("strategy"),
         "explanation": "An earlier result was removed because the broker fills could not be matched."}
        for row in latest.values() if row.get("retracted")
    )
    exports = []
    event_names = {"decision": "Decision", "fill": "Opening fill", "trade": "Completed trade",
                   "adjustment": "Automatic adjustment", "auto_tuning_adjustment": "Automatic adjustment",
                   "tuning_reset": "Auto-adjustments reset", "stop_reset": "Stop count reset",
                   "retracted": "Result withdrawn"}
    for row in sorted([*events, *trades], key=lambda item: item["at"], reverse=True):
        exports.append({
            "Time": row["at"], "Event": event_names[row["kind"]], "Strategy": row.get("strategy"),
            "Session source": "CLI" if row.get("source") == "cli" else "Streamlit",
            "Market regime": row.get("regime"), "Regime source": row.get("regime_source"),
            "Receipt fingerprint": row.get("receipt_fingerprint"),
            "Market direction": row.get("direction"), "What happened": row.get("explanation") or row.get("exit_reason"),
            "Safety review": {"AUTHORIZED": "Approved", "REJECTED": "Rejected"}.get(row.get("authority")),
            "Contracts": row.get("contracts"), "Shares": row.get("shares"),
            "Opening price": row.get("entry_price", row.get("debit")), "Exit price": row.get("exit_price"),
            "Peak gain (%)": row.get("peak_gain"), "Worst dip (%)": row.get("worst_dip"),
            "Exit gain (%)": row.get("exit_gain"), "Profit or loss before fees ($)": row.get("net_pnl"),
        })
    if exports:
        csv_output = StringIO()
        writer = csv.DictWriter(csv_output, fieldnames=list(exports[0]))
        writer.writeheader()
        text_columns = {"Strategy", "What happened", "Market regime"}
        writer.writerows({key: csv_text(value) if key in text_columns else value for key, value in row.items()}
                         for row in exports)
        csv_panel, json_panel = st.columns(2)
        csv_panel.download_button("Download Trade History (CSV)", csv_output.getvalue(), "trade-history.csv", "text/csv")
        json_panel.download_button("Download Trade History (JSON)", json.dumps(exports, indent=2),
                                   "trade-history.json", "application/json")
        st.dataframe(exports[:30], hide_index=True, width="stretch")
    else:
        st.write("New decisions and broker-confirmed option fills will appear here.")
    st.subheader("What's Working Breakdown")
    results = trade_breakdown(trades)
    if results:
        st.dataframe(results, hide_index=True, width="stretch")
        st.write("Profit or loss is before fees. Peak gain and worst dip come from prices observed while the app was watching.")
    else:
        st.write("This table needs option trades with confirmed opening and closing prices.")


def decision_log() -> None:
    render_trade_journal()
    st.subheader("Paper Decisions")
    recent = st.session_state.get("live_decisions", ())
    if recent:
        if advanced_mode():
            st.dataframe(
                [{"time": at.isoformat(), **asdict(report)} for at, report in reversed(recent)],
                hide_index=True,
            )
            st.caption("Fingerprints identify signed proposals. Rules show outcomes.")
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
        st.caption("Run a cycle to inspect Authority decisions.")
        render_forward_ledger()
    st.subheader("Backtest Decisions")
    backtest = st.session_state.get("backtest_result")
    if backtest:
        _, symbol, result = backtest
        st.caption(f"{symbol} · {displayed_strategy_name(result.strategy_name)}")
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
        st.caption("Run a backtest to inspect simulated decisions.")


# A pre-upgrade AutoSession did not authorize the new instrument choices.
if not st.session_state.get("options_workspace_v1"):
    if st.session_state.get("active_auto_session") or st.session_state.get("queued_paper_cycle"):
        st.warning("Scheduled actions paused after upgrade. Review Instrument Mode before restarting.")
    reset_cycle_scheduling()
    st.session_state.options_workspace_v1 = True

# Require an explicit restart under the new execution thresholds and limits.
if not st.session_state.get("execution_style_v1"):
    if st.session_state.get("active_auto_session") or st.session_state.get("queued_paper_cycle"):
        st.warning("Scheduled actions paused after upgrade. Review Execution Style before restarting.")
    reset_cycle_scheduling()
    st.session_state.execution_style_v1 = True

if not st.session_state.get("daily_stop_budget_v1"):
    if st.session_state.get("active_auto_session") or st.session_state.get("queued_paper_cycle"):
        st.warning("Scheduled actions paused after upgrade. Review Max Stop-Losses Per Day before restarting.")
    reset_cycle_scheduling()
    st.session_state.daily_stop_budget_v1 = True

# Existing schedules were armed before the option exit policy changed.
if not st.session_state.get("option_trailing_policy_v1"):
    if st.session_state.get("active_auto_session") or st.session_state.get("queued_paper_cycle"):
        st.warning("Scheduled actions paused after upgrade. Review option tranche and exit settings before restarting.")
    reset_cycle_scheduling()
    st.session_state.option_trailing_policy_v1 = True

# Ask testers to rearm any schedules created under the previous option defaults.
if not st.session_state.get("option_risk_defaults_v2"):
    if st.session_state.get("active_auto_session") or st.session_state.get("queued_paper_cycle"):
        st.warning("Scheduled actions paused after upgrade. Review the new option risk defaults and any open orders before restarting.")
        reset_cycle_scheduling()
    st.session_state.option_risk_defaults_v2 = True

# An armed session may have been started with the former bullish-only filter.
if not st.session_state.get("bullish_trend_filter_removed"):
    if st.session_state.get("active_auto_session") or st.session_state.get("queued_paper_cycle"):
        st.warning("Scheduled actions paused after upgrade. Review trade direction settings before restarting.")
        reset_cycle_scheduling()
    st.session_state.bullish_trend_filter_removed = True

capture_launch_attribution()

if on_welcome():
    reset_cycle_scheduling()
    landing()
    st.stop()

with st.sidebar:
    st.radio("Experience Mode", ("Simple Mode", "Advanced Mode"), horizontal=True, key="experience_mode")
config = sidebar_controls()
with st.sidebar:
    feedback_link()
    if st.button("Return to landing"):
        clear_paper_session()
        st.session_state.pop("demo_open", None)
        for name in ("paper_key", "paper_secret", "ai_key"):
            st.session_state.pop(name, None)
        st.rerun()
config = select_strategy(config)
if (
    os.getenv("LOCKEAN_ENABLE_AUTONOMOUS_PROFILE", "").strip() == "1"
    and B6_RISK_FIELDS.issubset(BetaSessionConfig.__dataclass_fields__)
    and st.session_state.get("paper_connection") == "verified"
    and st.session_state.get("journal_account")
):
    render_autonomous_profile(config)
live, sandbox, log = st.tabs(
    [LIVE_TAB, "Strategy Backtest Sandbox", DECISION_LOG_TAB],
    key="dashboard_tab", on_change="rerun",
)
if st.session_state.get("dashboard_tab", LIVE_TAB) != LIVE_TAB:
    stop_auto_session("Stopped because the Live Control Room tab was left.")
with live:
    live_control_room(config)
    if not advanced_mode():
        authority_summary()
with sandbox:
    if st.session_state.get("paper_connection") != "verified":
        render_strategy_guide(config)
    backtest_sandbox(config)
with log:
    decision_log()

brand_footer()
