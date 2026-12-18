"""Preregistered Stage 1 exit rules. These policies have no execution authority."""

from dataclasses import dataclass
from decimal import Decimal as D


@dataclass(frozen=True, slots=True)
class ExitRule:
    stop_pct: D | None
    target_pct: D | None
    hold_bars: int | None
    trailing: tuple[D, D] | None = None
    atr_multiples: tuple[D, D] | None = None

    def thresholds(self, entry_atr, spread_width):
        if self.atr_multiples is None:
            return self.stop_pct, self.target_pct
        scale = D(100) * entry_atr / spread_width
        stop, target = self.atr_multiples
        return scale * stop, scale * target


@dataclass(frozen=True, slots=True)
class ExitPolicy:
    name: str
    rule: ExitRule
    trend_rule: ExitRule | None = None

    def for_regime(self, regime):
        if regime not in {"chop", "trend"}:
            raise ValueError("Stage 1 requires a frozen chop or trend regime")
        return self.trend_rule if regime == "trend" and self.trend_rule else self.rule


def _fixed(stop, target, hold, trailing=None):
    pct = lambda value: D(value) if value is not None else None
    return ExitRule(pct(stop), pct(target), hold, tuple(map(D, trailing)) if trailing else None)


POLICIES = (
    ExitPolicy("control_baseline", _fixed(25, 30, 6, (8, 4))),
    ExitPolicy("fixed_tight_15_25", _fixed(15, 25, 6)),
    ExitPolicy("fixed_balanced_20_35", _fixed(20, 35, 8)),
    ExitPolicy("fixed_wide_30_50", _fixed(30, 50, 10)),
    ExitPolicy("atr_vol_1x_2x", ExitRule(None, None, 8, atr_multiples=(D("1.0"), D("2.0")))),
    ExitPolicy("atr_vol_15x_3x", ExitRule(None, None, 10, atr_multiples=(D("1.5"), D("3.0")))),
    ExitPolicy("trail_early_5_3", _fixed(25, None, 10, (5, 3))),
    ExitPolicy("trail_trend_10_5", _fixed(25, None, 12, (10, 5))),
    ExitPolicy("time_scalp_3bar", _fixed(25, 30, 3)),
    ExitPolicy("time_swing_12bar", _fixed(25, 40, 12)),
    ExitPolicy("time_eod_hold", _fixed(25, 40, None)),
    ExitPolicy("regime_adaptive", _fixed(15, 20, 4), _fixed(25, None, 12, (8, 4))),
)
