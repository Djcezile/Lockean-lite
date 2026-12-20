from datetime import date
from types import SimpleNamespace

import pytest

from lockean_lite.automation.session_plan import (
    BrokerUnavailable,
    PlanError,
    completed_days,
    following_friday,
    make_plan,
    market_session_from_calendar,
    next_day_number,
    retry_broker_plan,
)


def _add_log(directory, day, *, closed=True, complete=True, stamp="20261006"):
    text = "SESSION RUN PARAMETERS: day=x\n"
    if closed:
        text += "MARKET CLOSED: autonomous session complete\n"
    if complete:
        text += "SESSION RUN RESULT: COMPLETE | exit_code=0\n"
    else:
        text += "SESSION RUN RESULT: ABORTED | exception\n"
    (directory / f"lockean_lite_DAY{day}_{stamp}_090000.log").write_text(
        text,
        encoding="utf-8",
    )


def test_completed_days_requires_close_and_success_and_exact_filename(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    _add_log(logs, 21)
    _add_log(logs, 22, closed=False, stamp="20261007")
    _add_log(logs, 23, complete=False, stamp="20261008")
    (logs / "lockean_lite_DAY99_20261009_090000(1).log").write_text(
        "MARKET CLOSED: autonomous session complete\n"
        "SESSION RUN RESULT: COMPLETE | exit_code=0\n",
        encoding="utf-8",
    )

    assert completed_days(logs) == {21}
    assert next_day_number(logs) == 22


def test_friday_expiration_is_strictly_future():
    assert following_friday(date(2026, 10, 8)) == date(2026, 10, 9)
    assert following_friday(date(2026, 10, 9)) == date(2026, 10, 16)


def _ordinary_week(start, end):
    return [SimpleNamespace(date=day, open="09:30", close="16:00")
            for day in (date(2026, 10, 14), date(2026, 10, 16), date(2026, 10, 19)) if start <= day <= end]


def test_make_plan_uses_previous_market_date_and_verified_expiration(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    _add_log(logs, 23, stamp="20261009")

    plan = make_plan(
        date(2026, 10, 12),
        {date(2026, 10, 9), date(2026, 10, 12)},
        {date(2026, 10, 16)},
        logs,
        read_calendar=_ordinary_week,
        market_open="2026-10-12T09:30:00-04:00",
        market_close="2026-10-12T16:00:00-04:00",
    )

    assert plan == {
        "status": "READY",
        "market_date": "2026-10-12",
        "market_open": "2026-10-12T09:30:00-04:00",
        "market_close": "2026-10-12T16:00:00-04:00",
        "day_number": 24,
        "completed_through": "2026-10-09",
        "expiration": "2026-10-16",
        "paper_only": True,
    }


def test_make_plan_skips_non_market_day_without_needing_logs(tmp_path):
    logs = tmp_path / "missing"
    assert make_plan(date(2026, 12, 25), set(), set(), logs) == {
        "status": "SKIP",
        "reason": "market_closed",
        "market_date": "2026-12-25",
    }


def test_make_plan_fails_closed_for_unverified_contract(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    _add_log(logs, 23)

    with pytest.raises(PlanError, match="spy_target_expiration_unverified"):
        make_plan(
            date(2026, 10, 12),
            {date(2026, 10, 9), date(2026, 10, 12)},
            set(),
            logs,
            read_calendar=_ordinary_week,
        )


def test_read_only_broker_planning_retries_are_bounded_and_sanitized(tmp_path):
    calls = []
    sleeps = []

    def runner(today, logs):
        calls.append((today, logs))
        raise RuntimeError("secret broker response")

    with pytest.raises(BrokerUnavailable, match="broker_or_planner_unavailable") as error:
        retry_broker_plan(
            date(2026, 10, 12),
            tmp_path,
            max_attempts=3,
            delay_seconds=2,
            broker_runner=runner,
            sleep_fn=sleeps.append,
        )

    assert error.value.attempts == 3
    assert "secret" not in str(error.value)
    assert len(calls) == 3
    assert sleeps == [2, 2]


def test_read_only_broker_planning_can_recover_without_retrying_session(tmp_path):
    calls = []
    sleeps = []

    def runner(today, logs):
        calls.append((today, logs))
        if len(calls) < 3:
            raise ConnectionError("temporary startup network failure")
        return {"status": "READY", "paper_only": True, "day_number": 24}

    result = retry_broker_plan(
        date(2026, 10, 12),
        tmp_path,
        max_attempts=7,
        delay_seconds=30,
        broker_runner=runner,
        sleep_fn=sleeps.append,
    )

    assert result["planning_attempts"] == 3
    assert result["day_number"] == 24
    assert sleeps == [30, 30]


def test_deterministic_plan_error_is_never_retried(tmp_path):
    calls = []

    def runner(today, logs):
        calls.append(today)
        raise PlanError("no_verified_completed_session")

    with pytest.raises(PlanError, match="no_verified_completed_session"):
        retry_broker_plan(
            date(2026, 10, 12),
            tmp_path,
            broker_runner=runner,
            sleep_fn=lambda _: None,
        )

    assert calls == [date(2026, 10, 12)]


def test_market_session_preserves_broker_early_close():
    from datetime import datetime
    from types import SimpleNamespace
    from zoneinfo import ZoneInfo

    eastern = ZoneInfo("America/New_York")
    session = market_session_from_calendar(
        date(2026, 11, 27),
        (
            SimpleNamespace(
                date=date(2026, 11, 27),
                open=datetime(2026, 11, 27, 9, 30, tzinfo=eastern),
                close=datetime(2026, 11, 27, 13, 0, tzinfo=eastern),
            ),
        ),
    )

    assert session == {
        "status": "OPEN",
        "market_date": "2026-11-27",
        "market_open": "2026-11-27T09:30:00-05:00",
        "market_close": "2026-11-27T13:00:00-05:00",
    }


def test_market_session_classifies_holiday_without_guessing_hours():
    assert market_session_from_calendar(date(2026, 12, 25), ()) == {
        "status": "CLOSED",
        "market_date": "2026-12-25",
    }



def test_b1_ordinary_week_resolves_verified_friday_without_affecting_the_scheduler():
    from types import SimpleNamespace
    from lockean_lite.automation.session_plan import resolve_beta_expiration

    target = date(2026, 12, 18)
    rows = [SimpleNamespace(date=day, open="09:30", close="16:00")
            for day in (date(2026, 12, 17), target, date(2026, 12, 21))]
    assert resolve_beta_expiration(date(2026, 12, 16), None, lambda start, end: rows).expiration == target
    assert following_friday(date(2026, 12, 18)) == date(2026, 12, 25)



@pytest.mark.parametrize(("missing_weekdays", "expected"), [
    ((4,), date(2027, 3, 25)),
    ((3, 4), date(2027, 3, 24)),
])
def test_b11_resolves_generic_friday_closure(missing_weekdays, expected):
    from types import SimpleNamespace
    from lockean_lite.automation.session_plan import resolve_beta_expiration

    rows = [
        SimpleNamespace(date=date(2027, 3, day), open="09:30", close="16:00")
        for day in (23, 24, 25, 26, 29, 30)
        if date(2027, 3, day).weekday() not in missing_weekdays
    ]
    result = resolve_beta_expiration(
        date(2027, 3, 22), None, lambda start, end: [row for row in rows if start <= row.date <= end],
    )
    assert result.expiration == expected


@pytest.mark.parametrize("coverage", ["truncated_head", "truncated_tail", "disagreement", "duplicate", "close_disagreement"])
def test_b11_closed_friday_requires_corroborated_coverage(coverage):
    from types import SimpleNamespace
    from lockean_lite.automation.session_plan import PlanError, resolve_beta_expiration

    rows = [SimpleNamespace(date=date(2027, 3, day), open="09:30", close="16:00") for day in (23, 24, 25, 29)]
    requests = []

    def calendar(start, end):
        requests.append((start, end))
        window = [row for row in rows if start <= row.date <= end]
        if coverage == "truncated_head":
            return [row for row in window if row.date.day >= 25]
        if coverage == "truncated_tail":
            return [row for row in window if row.date.day <= 25]
        if len(requests) == 2:
            if coverage == "duplicate":
                return [*window, window[-1]]
            if coverage == "disagreement":
                return [*window, SimpleNamespace(date=date(2027, 3, 26), open="09:30", close="16:00")]
            return [SimpleNamespace(date=row.date, open=row.open, close="13:00") if row.date.day == 25
                    else row for row in window]
        return window

    with pytest.raises(PlanError, match="^option_calendar_unverified$"):
        resolve_beta_expiration(date(2027, 3, 22), None, calendar)
    if coverage in {"disagreement", "duplicate", "close_disagreement"}:
        assert len(requests) == 2



@pytest.mark.parametrize(("today", "previous", "expiry", "monday_after"), [
    (date(2026, 12, 21), date(2026, 12, 18), date(2026, 12, 24), date(2026, 12, 28)),
    (date(2026, 12, 28), date(2026, 12, 24), date(2026, 12, 31), date(2027, 1, 4)),
])
@pytest.mark.parametrize("through_broker", [False, True])
def test_scheduled_planner_uses_verified_holiday_expiration(tmp_path, monkeypatch, today, previous, expiry,
                                                           monday_after, through_broker):
    from datetime import datetime, time, timedelta
    from types import SimpleNamespace
    from unittest.mock import Mock
    from lockean_lite.automation.session_plan import broker_plan

    rows = [SimpleNamespace(date=day, open=datetime.combine(day, time(9, 30)),
                            close=datetime.combine(day, time(13 if day == date(2026, 12, 24) else 16)))
            for day in (previous, today, expiry - timedelta(days=1), expiry, monday_after)]

    def read_calendar(start, end):
        return [row for row in rows if start <= row.date <= end]

    _add_log(tmp_path, 23)
    if through_broker:
        broker = Mock()
        broker.get_calendar.side_effect = lambda request: read_calendar(request.start, request.end)
        broker.get_option_contracts.return_value = SimpleNamespace(option_contracts=[
            SimpleNamespace(expiration_date=expiry, underlying_symbol="SPY", type="call", strike_price="470",
                            symbol=f"SPY{expiry:%y%m%d}C00470000", tradable=True),
        ])
        monkeypatch.setattr("lockean_lite.alpaca_client_factory.create_paper_trading_client_from_environment", lambda: broker)
        result = broker_plan(today, tmp_path)
        assert broker.get_option_contracts.call_args.args[0].expiration_date == expiry
        broker.submit_order.assert_not_called()
    else:
        result = make_plan(today, {today, previous}, {expiry}, tmp_path, read_calendar=read_calendar)
    assert result["expiration"] == expiry.isoformat()
    assert result["completed_through"] == previous.isoformat()
    assert result["paper_only"] is True



@pytest.mark.parametrize(("later_days", "expected"), [
    ([date(2026, 12, 28)], "swing_same_day_expiration_blocked"),
    ([], "option_calendar_unverified"),
])
def test_scheduled_planner_does_not_query_contracts_on_same_day_or_unverified_calendar(tmp_path, later_days, expected):
    from unittest.mock import Mock

    today = date(2026, 12, 24)
    previous = date(2026, 12, 23)
    rows = [SimpleNamespace(date=day, open="09:30", close="13:00" if day == today else "16:00")
            for day in [previous, today, *later_days]]
    listed = Mock()
    with pytest.raises(PlanError, match=f"^{expected}$"):
        make_plan(today, {today, previous}, listed, tmp_path,
                  read_calendar=lambda start, end: [row for row in rows if start <= row.date <= end])
    listed.assert_not_called()



@pytest.mark.parametrize("bad_fields", [
    {"underlying_symbol": "QQQ"},
    {"type": "put"},
    {"symbol": "SPY261225C00470000"},
    {"strike_price": "471"},
])
def test_broker_planner_rejects_incompatible_contract_identity(tmp_path, monkeypatch, bad_fields):
    from datetime import datetime, time
    from unittest.mock import Mock
    from lockean_lite.automation.session_plan import broker_plan

    today, expiry = date(2026, 12, 21), date(2026, 12, 24)
    days = (date(2026, 12, 18), today, date(2026, 12, 23), expiry, date(2026, 12, 28))
    rows = [SimpleNamespace(date=day, open=datetime.combine(day, time(9, 30)),
                            close=datetime.combine(day, time(16))) for day in days]
    broker = Mock()
    broker.get_calendar.side_effect = lambda request: [row for row in rows if request.start <= row.date <= request.end]
    identity = dict(expiration_date=expiry, underlying_symbol="SPY", type="call", strike_price="470",
                    symbol="SPY261224C00470000", tradable=True)
    broker.get_option_contracts.return_value = SimpleNamespace(option_contracts=[SimpleNamespace(**(identity | bad_fields))])
    monkeypatch.setattr("lockean_lite.alpaca_client_factory.create_paper_trading_client_from_environment", lambda: broker)
    _add_log(tmp_path, 23)
    with pytest.raises(PlanError, match="option_contract_metadata_invalid"):
        broker_plan(today, tmp_path)
    broker.submit_order.assert_not_called()
