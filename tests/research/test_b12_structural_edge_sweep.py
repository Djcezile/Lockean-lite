from datetime import date
from decimal import Decimal
from hashlib import sha256

import pytest

from research.b12_structural_edge_sweep import (
    Regime, matched_trials, partition_sessions, passive_fill, verify_digest,
)


def test_digest_rejects_tamper(tmp_path):
    fixture = tmp_path / "study_manifest.json"
    fixture.write_bytes(b"approved bytes")
    digest = sha256(fixture.read_bytes()).hexdigest()
    verify_digest(fixture, digest)
    fixture.write_bytes(b"different bytes")
    with pytest.raises(ValueError, match="digest"):
        verify_digest(fixture, digest)


def test_split_and_holdout_checks():
    sessions = (date(2024, 1, 3), date(2025, 6, 30), date(2025, 7, 1), date(2026, 10, 19))
    a, b = partition_sessions(sessions)
    assert a == sessions[:2] and b == sessions[2:]
    with pytest.raises(ValueError, match="window"):
        partition_sessions((*sessions, date(2026, 10, 20)))
    with pytest.raises(ValueError, match="window"):
        partition_sessions((date(2024, 1, 2), *sessions))


def test_passive_misses_runaway_and_pays_posted_limit_on_adverse_fill():
    posted = Decimal("1")
    assert passive_fill(posted, Decimal("1.01"), .01) is None
    assert passive_fill(posted, posted, .60) is None
    assert passive_fill(posted, Decimal(".94"), .60) == posted
    assert Regime.PASSIVE.cost == Decimal("1.80")
    assert Regime.CROSS.cost == Decimal("4.30")
    assert Regime.OPTIMISTIC.cost == Decimal("1.30")


def test_random_control_seed_and_quantities_are_deterministic():
    slots = ((100, 200), (-40, -20, 0))
    first = matched_trials(slots, seed=42, trials=100)
    assert first == matched_trials(slots, seed=42, trials=100)
    assert first != matched_trials(slots, seed=43, trials=100)
    assert set(first) <= {30, 40, 50, 80, 90, 100}
    assert len(first) == 100
    with pytest.raises(ValueError):
        matched_trials(slots, seed=42, trials=99)



def test_multi_day_exit_is_bounded_by_split_and_unavailable_session():
    from dataclasses import replace
    from datetime import datetime, time, timedelta

    from lockean_lite.market_evidence import MarketBar
    from research.audit_baseline import Frame, NY, Session
    from research.b12_structural_edge_sweep import Tape

    def session(day):
        opening = datetime.combine(day, time(9, 30), NY)
        frames = [
            Frame(opening + timedelta(minutes=i), MarketBar(
                opening + timedelta(minutes=i + 1), *([Decimal(500)] * 4), 100,
            ), ()) for i in range(390)
        ]
        return Session(day, tuple(frames))

    days = (date(2025, 6, 30), date(2025, 7, 1), date(2025, 7, 3))
    tape = Tape(tuple(map(session, days)), dict.fromkeys(days, Decimal(19)), [date(2025, 7, 2)])
    assert tape.entry_window(2, 3, 14, tape.bounds(days[:1])[1]) == (3, 24)
    assert tape.entry_window(28, 3, 14, tape.bounds(days[1:])[1]) == (29, 50)
    assert tape.entry_window(24, 3, 14, tape.bounds(days)[1]) is None


def test_duration_matching_replays_rules_and_keeps_exact_exposure():
    from types import SimpleNamespace
    from research.b12_structural_edge_sweep import Config, Contract, Outcome, Trade, _matched_slots, _net

    when = date(2024, 1, 3)
    contract = Contract(500, 5, 1, date(2024, 1, 8), 0)
    original = Outcome(contract, 0, 1, 4, 70, 90, 0, False)
    eligible = Outcome(contract, 1, 2, 5, 70, 88, 0, False)
    wrong_duration = Outcome(contract, 2, 3, 7, 70, 95, 0, False)
    unaffordable = Outcome(contract, 3, 4, 7, 95, 115, 0, False)
    outcomes = dict(enumerate((original, eligible, wrong_duration, unaffordable)))
    tape = SimpleNamespace(
        starts={when: 0}, vix={when: Decimal(19)}, epochs=tuple(range(0, 9000, 900)),
        day=lambda _: when, outcome=lambda signal, *_: outcomes.get(signal),
    )
    cfg = Config(5, 5, 1, 25, 22, "breakout", Regime.CROSS, "b11")
    trade = Trade(original, 2, _net(original, 2, cfg.regime), 1_000_000, 0, 0)
    assert _matched_slots(tape, cfg, (0, 9), [trade]) == (
        (trade.net, _net(eligible, 2, cfg.regime)),
    )


def test_price_model_depends_on_spot_time_and_volatility():
    from research.b12_structural_edge_sweep import _vertical_cents

    start = _vertical_cents(500, 510, 10, 1, 10 / 365, .20)
    assert _vertical_cents(503, 510, 10, 1, 10 / 365, .20) > start
    assert _vertical_cents(500, 510, 10, 1, 5 / 365, .20) < start
    assert _vertical_cents(500, 510, 10, 1, 10 / 365, .24) > start
