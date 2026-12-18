# Offline profitability audit

Evidence scope **SYNTHETIC_ONLY** · 2026-01-05 to 2026-03-03 · 42 sessions

The figures below measure an offline execution model. Executable option profitability and provider fill viability are unknown. Every strategy is rejected for live or paper promotion.

Normalized input SHA-256 b77054b7dac6830d66f1002373c8d9e0b1d2d9b817a33f127c6100f4ba046c21

## Walk-forward comparison

SPY buy-and-hold over the OOS period returned 0.42% (42.09 USD at the study capital).

### Estimated crossing, fees and adverse selection

| Rank | Strategy | OOS net ($) | Profit factor | EV / trade ($) | Max drawdown ($ / %) | Sharpe | Sortino | Trades (per day) | OOS / IS EV (%) | vs. SPY ($) | vs. Auto-Regime ($) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | VWAP / Opening-Range Breakout | -141.40 | 0.00 | -14.14 | 141.40 / 1.41% | -11.75 | -9.44 | 10 (0.42) | — | -183.49 | 2,381.00 |
| 2 | Passive Single-Leg Spread Capture | -541.25 | 0.00 | -11.52 | 550.25 / 5.50% | -16.88 | -11.56 | 47 (1.96) | — | -583.34 | 1,981.15 |
| 3 | VWAP Standard-Deviation Reversion | -867.34 | 0.00 | -17.01 | 867.34 / 8.67% | -26.33 | -13.60 | 51 (2.12) | — | -909.43 | 1,655.06 |
| 4 | Momentum | -1,954.10 | 0.00 | -16.99 | 1,963.10 / 19.63% | -22.88 | -13.04 | 115 (4.79) | — | -1,996.19 | 568.30 |
| 5 | RSI | -2,138.16 | 0.00 | -17.24 | 2,138.16 / 21.38% | -43.93 | -14.93 | 124 (5.17) | — | -2,180.25 | 384.24 |
| 6 | Auto-Regime | -2,522.40 | 0.00 | -15.77 | 2,531.40 / 25.31% | -18.69 | -12.10 | 160 (6.67) | — | -2,564.49 | 0.00 |
| 7 | SMA | -4,257.00 | 0.00 | -17.03 | 4,266.00 / 42.66% | -18.71 | -12.10 | 250 (10.42) | — | -4,299.09 | -1,734.60 |

### Zero-friction midpoint

| Rank | Strategy | OOS net ($) | Profit factor | EV / trade ($) | Max drawdown ($ / %) | Sharpe | Sortino | Trades (per day) | OOS / IS EV (%) | vs. SPY ($) | vs. Auto-Regime ($) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | Passive Single-Leg Spread Capture | 306.00 | 31.60 | 6.51 | 10.00 / 0.10% | 17.79 | 352.57 | 47 (1.96) | 88.25 | 263.91 | 202.00 |
| 2 | RSI | 133.00 | 2.27 | 2.02 | 20.00 / 0.20% | 6.41 | 10.88 | 66 (2.75) | 112.93 | 90.91 | 29.00 |
| 3 | Auto-Regime | 104.00 | 1.63 | 0.78 | 26.00 / 0.26% | 6.67 | 10.85 | 134 (5.58) | 84.44 | 61.91 | 0.00 |
| 4 | VWAP / Opening-Range Breakout | 28.00 | 3.33 | 2.80 | 6.00 / 0.06% | 5.70 | 17.48 | 10 (0.42) | 73.44 | -14.09 | -76.00 |
| 5 | VWAP Standard-Deviation Reversion | -40.00 | 0.58 | -1.18 | 45.00 / 0.45% | -4.40 | -5.07 | 34 (1.42) | — | -82.09 | -144.00 |
| 6 | SMA | -40.00 | 0.87 | -0.24 | 85.00 / 0.85% | -1.29 | -1.70 | 168 (7.00) | — | -82.09 | -144.00 |
| 7 | Momentum | -155.00 | 0.39 | -1.52 | 170.00 / 1.70% | -7.19 | -7.17 | 102 (4.25) | — | -197.09 | -259.00 |

## Root-cause diagnostics

Direction is measured over a fixed horizon from the entry observation. Crossing and fees compare each costed trade with the midpoint on its own timestamps. Exit geometry compares that trade's midpoint exit with its fixed-horizon midpoint. These conditional comparisons overlap and should not be added as independent causes.

| Strategy | Direction correct (%) | Crossing and fees ($) | Adverse selection ($) | Exit vs. time-only ($) | Peak gain / worst dip (%) | Chop / trend net ($) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| VWAP / Opening-Range Breakout | 60.00 | 163.40 | 0.00 | -4.00 | 4.51 / 0.00 | -110.72 / -30.68 |
| Passive Single-Leg Spread Capture | 93.62 | 628.88 | 218.37 | 73.00 | 7.52 / -0.24 | -126.70 / -414.56 |
| VWAP Standard-Deviation Reversion | 49.02 | 834.34 | 0.00 | 17.50 | 2.33 / -2.89 | -465.18 / -402.16 |
| Momentum | 15.65 | 1,881.10 | 0.00 | 323.00 | 2.01 / -3.49 | -430.54 / -1,523.56 |
| RSI | 37.10 | 2,027.16 | 0.00 | 42.00 | 0.39 / -3.07 | -228.76 / -1,909.40 |
| Auto-Regime | 27.50 | 2,614.40 | 0.00 | 250.00 | 1.28 / -0.70 | -1,405.92 / -1,116.48 |
| SMA | 28.00 | 4,089.00 | 0.00 | 326.00 | 1.49 / -2.98 | -2,489.04 / -1,767.96 |

## Journal reconciliation

NO_APPROVED_JOURNAL_INPUT. Priced closed trades in approved slices · 0. Reported profit and loss before fees · —. Journal fills alone do not establish the option bid-ask cost.

## Promotion screen

A numerical pass requires positive OOS profit, profit factor ≥ 1.30, drawdown ≤ 8%, at least 30 OOS trades, and at least 60% IS expectancy retention. Missing or nonpositive IS expectancy fails the retention check.

- **VWAP / Opening-Range Breakout** · REJECTED FOR LIVE/PAPER PROMOTION · OOS net profit must be positive. OOS profit factor is below 1.30 or unavailable. Fewer than 30 OOS trades. OOS/IS expectancy retention is below 60% or unavailable.
- **Passive Single-Leg Spread Capture** · REJECTED FOR LIVE/PAPER PROMOTION · OOS net profit must be positive. OOS profit factor is below 1.30 or unavailable. OOS/IS expectancy retention is below 60% or unavailable.
- **VWAP Standard-Deviation Reversion** · REJECTED FOR LIVE/PAPER PROMOTION · OOS net profit must be positive. OOS profit factor is below 1.30 or unavailable. OOS drawdown is above 8%. OOS/IS expectancy retention is below 60% or unavailable.
- **Momentum** · REJECTED FOR LIVE/PAPER PROMOTION · OOS net profit must be positive. OOS profit factor is below 1.30 or unavailable. OOS drawdown is above 8%. OOS/IS expectancy retention is below 60% or unavailable.
- **RSI** · REJECTED FOR LIVE/PAPER PROMOTION · OOS net profit must be positive. OOS profit factor is below 1.30 or unavailable. OOS drawdown is above 8%. OOS/IS expectancy retention is below 60% or unavailable.
- **Auto-Regime** · REJECTED FOR LIVE/PAPER PROMOTION · OOS net profit must be positive. OOS profit factor is below 1.30 or unavailable. OOS drawdown is above 8%. OOS/IS expectancy retention is below 60% or unavailable.
- **SMA** · REJECTED FOR LIVE/PAPER PROMOTION · OOS net profit must be positive. OOS profit factor is below 1.30 or unavailable. OOS drawdown is above 8%. OOS/IS expectancy retention is below 60% or unavailable.

## Colossian passive spread-capture experiment

**VIABILITY UNKNOWN**. Modeled OOS net -541.25 USD. Adverse-selection charge 218.37 USD.

Of 1205 modeled entry orders, 30 filled partially and 17 filled in full. 47 exits crossed to clear remaining contracts.

Alpaca Paper does not model queue position and its eligibility and partial-fill rules differ from this experiment. Top-of-book snapshots cannot establish a resting order's actual fill probability. [Alpaca Paper fill assumptions](https://docs.alpaca.markets/us/docs/paper-trading)

## 30-Day Profitability Research Roadmap

- **Week 1 · Inventory pre-cutoff data and rights**. Assign a reviewer to confirm intraday SPY and synchronized option quote coverage, exchange session dates, usage rights, retention, and a separate approved input manifest.
- **Week 2 · Audit fills and cost assumptions**. Reconcile approved journal slices, audit both sides of every spread, and stress fees, half- and full-width crossing, and quote gaps. Preserve timestamps and source digests.
- **Week 3 · Freeze and run the walk-forward design**. Freeze candidate grids, cutoffs, and the primary cost scenario before viewing a fresh approved test set. Compare directional accuracy, exit timing, market regimes, and passive-fill sensitivity.
- **Week 4 · Review the evidence and decide**. Have an independent reviewer reproduce the run, assess adverse selection and missed fills, and document each rejection. Any separate paper-only validation requires Founder approval and its own protocol.

The JSON report includes scenario assumptions, variant selections, split dates, diagnostics, and source hashes.
