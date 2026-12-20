from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest


NOW = datetime(2024, 1, 3, 16, tzinfo=timezone.utc)


@pytest.mark.parametrize(("equity", "proposal", "style"), [
    ("97000.99", "970.00", "active_scalp"),
    ("24999.99", "249.99", "pdt_swing"),
    ("600000", "5000.00", "active_scalp"),
])
def test_percent_budgets_use_distinct_equity_references(equity, proposal, style):
    from lockean_lite.risk_policy import resolve_risk_budgets

    result = resolve_risk_budgets(
        risk_sizing_mode="equity_pct", per_proposal_max_loss=Decimal(150), daily_loss_halt=Decimal(750),
        per_proposal_equity_pct=Decimal(1), daily_loss_equity_pct=Decimal("2.5"),
        current_equity=equity, equity_as_of=NOW, now=NOW,
        session_start_equity=Decimal("97000.19"), execution_style="active_scalp",
    )
    assert result.per_proposal_max_loss == Decimal(proposal)
    assert result.daily_loss_halt == Decimal("2425.00")
    assert result.execution_style == style
    assert (("active_day_trading_ineligible" in result.active_overrides) == (style == "pdt_swing"))


@pytest.mark.parametrize(("equity", "age"), [(None, 0), ("NaN", 0), ("Infinity", 0), ("0", 0), ("-1", 0), ("97000", 31)])
def test_percent_budget_rejects_invalid_or_stale_current_equity(equity, age):
    from lockean_lite.risk_policy import resolve_risk_budgets

    with pytest.raises(ValueError, match="^invalid_or_unavailable_equity$"):
        resolve_risk_budgets(
            risk_sizing_mode="equity_pct", per_proposal_max_loss=150, daily_loss_halt=750,
            per_proposal_equity_pct=1, daily_loss_equity_pct=2, current_equity=equity,
            equity_as_of=NOW - timedelta(seconds=age), now=NOW, session_start_equity=97000, execution_style="auto",
        )


def test_fixed_dollars_preserve_cents_and_allow_missing_equity():
    from lockean_lite.risk_policy import resolve_risk_budgets

    result = resolve_risk_budgets(
        risk_sizing_mode="fixed_dollars", per_proposal_max_loss="275.059", daily_loss_halt="900.019",
        per_proposal_equity_pct=1, daily_loss_equity_pct=2, current_equity=None,
        equity_as_of=None, now=NOW, session_start_equity=None, execution_style="auto",
    )
    assert result.per_proposal_max_loss == Decimal("275.05")
    assert result.daily_loss_halt == Decimal("900.01")



def test_account_day_balance_is_not_reset_by_new_process(tmp_path):
    from lockean_lite.trade_journal import TradeJournal, journal_id

    first = TradeJournal(tmp_path / "journal.jsonl")
    account = journal_id("paper-account")
    day = NOW.date()
    assert first.session_equity(account, day, observed_equity=Decimal("97000")).equity == 97000
    second = TradeJournal(first.path)
    assert second.session_equity(account, day, observed_equity=Decimal("92000")).equity == 97000
    assert second.session_equity(journal_id("other"), day) is None
    assert second.session_equity(account, day + timedelta(days=1)) is None


@pytest.mark.parametrize("field", ["daily_loss_halt", "unknown", "max_position_cap"])
def test_profile_v2_rejects_incomplete_unknown_or_out_of_bounds(tmp_path, field):
    from json import dumps, loads
    from lockean_lite.backtest_runner import resolve_strategy
    from lockean_lite.beta_session import BetaSessionConfig
    from lockean_lite.session_sync import ProfileValidationError, StrategyProfile, load_profile, save_profile
    from lockean_lite.trade_journal import journal_id

    account = journal_id("paper-account")
    profile = StrategyProfile.from_config(resolve_strategy("auto_regime"), BetaSessionConfig())
    save_profile(tmp_path, account, profile)
    path = tmp_path / "config" / "active_strategy.json"
    payload = loads(path.read_text(encoding="utf-8"))
    assert payload["version"] == 2
    if field == "daily_loss_halt":
        del payload["accounts"][account][field]
    else:
        payload["accounts"][account][field] = 200
    path.write_text(dumps(payload), encoding="utf-8")
    with pytest.raises(ProfileValidationError):
        load_profile(tmp_path, account)
