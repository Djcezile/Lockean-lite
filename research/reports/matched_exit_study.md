# Stage 1 matched-entry exit study

**REJECTED — SYNTHETIC_ONLY** · 42 generated sessions.
Frozen opportunities in the OOS sample · 3479.

All policies see the same opening fills and option legs in Track 1. Track 2 applies a single-open-position limit and checks cash at each opening. The direction control uses seed 42 and the same opportunities with paired synthetic contracts. These results carry no evidence of real option profitability.

## Out-of-sample comparison

| Policy | Matched EV ($) | Matched PF | Friction ($) | MFE capture | MAE realization | Premature exit | Random matched EV ($) | Portfolio EV ($) | Portfolio PF | Turnover ($) | Concurrency / cash skips | Portfolio drawdown ($ / %) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| control_baseline | -12.86 | 0.00 | 46,891.24 | -0.26 | 0.71 | 79.79% | -13.04 | -11.82 | 0.00 | 106,224.00 | 3159 / 0 | 3,790.64 / 37.91% |
| fixed_tight_15_25 | -13.34 | 0.00 | 46,893.24 | -0.31 | 0.73 | 81.35% | -13.31 | -12.29 | 0.00 | 120,980.00 | 3125 / 0 | 4,357.82 / 43.58% |
| fixed_balanced_20_35 | -12.94 | 0.01 | 46,896.24 | -0.23 | 0.71 | 80.31% | -13.00 | -12.34 | 0.01 | 88,522.00 | 3209 / 0 | 3,341.70 / 33.42% |
| fixed_wide_30_50 | -12.94 | 0.01 | 46,891.24 | -0.12 | 0.72 | 81.58% | -13.22 | -10.62 | 0.03 | 43,442.00 | 3329 / 0 | 1,601.19 / 16.01% |
| atr_vol_1x_2x | -12.97 | 0.01 | 46,893.24 | -0.22 | 0.71 | 80.83% | -13.35 | -12.37 | 0.01 | 87,437.00 | 3215 / 0 | 3,275.00 / 32.75% |
| atr_vol_15x_3x | -12.33 | 0.01 | 46,893.24 | -0.14 | 0.68 | 79.28% | -13.00 | -11.58 | 0.02 | 73,742.00 | 3257 / 0 | 2,579.63 / 25.79% |
| trail_early_5_3 | -12.22 | 0.01 | 46,892.24 | -0.13 | 0.68 | 78.70% | -12.73 | -11.38 | 0.03 | 74,980.00 | 3251 / 0 | 2,611.82 / 26.11% |
| trail_trend_10_5 | -11.69 | 0.02 | 46,895.24 | -0.07 | 0.66 | 76.75% | -12.52 | -12.19 | 0.02 | 86,138.00 | 3245 / 0 | 2,870.45 / 28.70% |
| time_scalp_3bar | -13.17 | 0.00 | 46,894.24 | -0.37 | 0.72 | 81.09% | -13.31 | -12.32 | 0.00 | 146,353.00 | 3026 / 0 | 5,586.43 / 55.86% |
| time_swing_12bar | -11.69 | 0.02 | 46,895.24 | -0.07 | 0.66 | 76.75% | -12.52 | -12.19 | 0.02 | 86,138.00 | 3245 / 0 | 2,870.45 / 28.70% |
| time_eod_hold | -7.15 | 0.37 | 46,911.24 | 0.91 | 0.62 | 39.01% | -10.02 | 10.83 | 3.47 | 4,338.00 | 3453 / 0 | 35.51 / 0.35% |
| regime_adaptive | -12.24 | 0.01 | 46,878.24 | -0.18 | 0.68 | 80.22% | -12.78 | -11.83 | 0.01 | 104,259.00 | 3155 / 0 | 3,839.30 / 38.39% |

## Reading the results

- Matched expectancy uses every frozen entry. Transaction cost drag compares its opening and closing fills with the same quotes at midpoint.
- Maximum favorable and adverse excursion use the common liquidation path to 15:55 ET. MFE capture is signed realized P&L over available upside on entries that had upside. MAE realization is realized loss over observed downside on entries that had downside.
- A premature exit means a later modeled liquidation mark was strictly higher. The classification uses hindsight and does not affect entry extraction or execution.
- Portfolio drawdown appears only in Track 2 and includes open-position liquidation marks. Turnover sums executed premium across all legs before fees.
- The JSON lists each chronological fold, chop and trend results, policy parameters, and input and entry hashes. The zero-based skip ranges include the start and exclude the end in the common OOS entry list.
- Policies are preregistered and are never fit to OOS outcomes.
