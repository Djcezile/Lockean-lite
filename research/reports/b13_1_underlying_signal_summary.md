# B13.1 underlying SPY signal qualification

**In-sample / exploratory design. Both periods informed earlier research and the study design.**

**Decision gate: REASSESS_SIGNAL_FAMILY**

Evaluated 271,050 bars across 695 complete sessions from 2024-01-03 through 2026-10-19.
Period A contains 370 sessions through June 30, 2025. Period B contains 325 sessions beginning July 1, 2025.

SPY SHA-256: 9e5f39bb415b7e56377caaec874a4fe02343370b49d7637279dd4e47241cf504
VIX SHA-256: 35b285feab7f982a4278d8e48279201a7ff1f45d9b27c8c51fe1e36c49467b12

Signed underlying returns use the completed signal close as the reference. Subsequent one-minute highs and lows determine excursions. There is no option pricing, execution-cost deduction, or modeled order fill.
Matched controls preserve exact time within the 30-minute bucket, direction, duration, VIX bucket and non-overlap by moving whole-day exposure schedules within each period. Every trade needs at least 25 alternative dates for its period's inference. Momentum uses the sign of the prior 15-minute return at the same entry time.
Confidence intervals use paired five-session block bootstrap. Benjamini–Hochberg covers all 720 registered configuration-period tests, with unavailable tests counted at p=1. The gate requires positive excess, sufficient trade counts and match coverage, and q < 0.10 in A and B.

## Family representatives selected using Period A

| Signal / filters / horizon | Trades A / B | Signed bps A / B | MFE/MAE A / B | Excess vs random A / B | FDR q A / B |
|---|---:|---:|---:|---:|---:|
| pullback / ADX ≥ 25 / VIX < 18 / EOD | 32 / 66 | 5.89 / -1.34 | 1.20 / 0.84 | 7.74 / -0.16 | 1.000 / 1.000 |
| breakout / ADX ≥ 25 / VIX < 22 / 120m | 34 / 58 | 5.52 / 3.44 | 1.18 / 1.04 | 5.45 / 3.73 | 1.000 / 1.000 |
| rsi_reversion / ADX ≥ 30 / VIX < 18 / 240m | 37 / 52 | 3.25 / 4.54 | 1.23 / 1.42 | 3.24 / 4.60 | 1.000 / 1.000 |
| sma_crossover / ADX ≥ 25 / VIX < 18 / 30m | 119 / 114 | 2.80 / 0.18 | 1.13 / 1.08 | 2.85 / 0.18 | 1.000 / 1.000 |

## All registered configurations and periods

| Signal / filters / horizon | Period | Trades | Signed bps | $ / 100 shares | MFE / MAE bps | Ratio | Momentum bps | Random bps | Excess bps | 95% excess CI | p | FDR q | Alternatives min / median | Sample / match |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| breakout / ADX ≥ 20 / VIX < 18 / 30m | period_a | 88 | -0.20 | -2.24 | 7.99 / 10.88 | 0.73 | -0.20 | -0.10 | -0.10 | [-3.48, 2.65] | 0.546 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 18 / 30m | period_b | 160 | -0.27 | -1.82 | 6.11 / 6.47 | 0.94 | -0.27 | -0.13 | -0.14 | [-1.48, 1.16] | 0.534 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 18 / 30m | full | 248 | -0.24 | -1.97 | 6.78 / 8.03 | 0.84 | -0.24 | -0.12 | -0.12 | [-1.50, 1.23] | 0.542 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 22 / 30m | period_a | 112 | 0.60 | 2.56 | 8.64 / 10.16 | 0.85 | 0.60 | -0.11 | 0.71 | [-1.85, 3.00] | 0.292 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 22 / 30m | period_b | 186 | 0.40 | 2.92 | 6.64 / 6.52 | 1.02 | 0.40 | -0.12 | 0.52 | [-0.86, 1.65] | 0.269 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 22 / 30m | full | 298 | 0.48 | 2.79 | 7.39 / 7.89 | 0.94 | 0.48 | -0.11 | 0.59 | [-0.64, 1.75] | 0.204 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 26 / 30m | period_a | 114 | 0.75 | 3.38 | 8.76 / 10.24 | 0.86 | 0.75 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX < 26 / 30m | period_b | 200 | 0.78 | 5.38 | 7.47 / 6.81 | 1.10 | 0.78 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX < 26 / 30m | full | 314 | 0.77 | 4.65 | 7.94 / 8.06 | 0.98 | 0.77 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX all / 30m | period_a | 125 | 0.50 | 2.22 | 11.99 / 12.72 | 0.94 | 0.50 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX all / 30m | period_b | 211 | 0.87 | 5.94 | 7.89 / 7.38 | 1.07 | 0.87 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX all / 30m | full | 336 | 0.74 | 4.55 | 9.42 / 9.36 | 1.01 | 0.74 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX < 18 / 30m | period_a | 66 | -1.19 | -8.20 | 8.02 / 11.39 | 0.70 | -1.19 | -0.10 | -1.09 | [-5.76, 2.32] | 0.748 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 25 / VIX < 18 / 30m | period_b | 114 | -0.25 | -1.43 | 6.36 / 6.53 | 0.97 | -0.25 | -0.18 | -0.08 | [-1.67, 1.38] | 0.536 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 25 / VIX < 18 / 30m | full | 180 | -0.60 | -3.91 | 6.97 / 8.31 | 0.84 | -0.60 | -0.15 | -0.45 | [-2.20, 1.17] | 0.694 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 25 / VIX < 22 / 30m | period_a | 84 | -0.14 | -2.00 | 8.65 / 10.55 | 0.82 | -0.14 | -0.10 | -0.04 | [-3.68, 2.97] | 0.500 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 25 / VIX < 22 / 30m | period_b | 136 | 0.46 | 3.64 | 6.77 / 6.58 | 1.03 | 0.46 | -0.12 | 0.59 | [-0.92, 1.92] | 0.287 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 25 / VIX < 22 / 30m | full | 220 | 0.23 | 1.48 | 7.49 / 8.10 | 0.92 | 0.23 | -0.12 | 0.35 | [-1.22, 1.77] | 0.352 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 25 / VIX < 26 / 30m | period_a | 85 | 0.09 | -0.72 | 8.87 / 10.44 | 0.85 | 0.09 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX < 26 / 30m | period_b | 146 | 0.82 | 5.93 | 7.66 / 6.96 | 1.10 | 0.82 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX < 26 / 30m | full | 231 | 0.55 | 3.48 | 8.10 / 8.24 | 0.98 | 0.55 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX all / 30m | period_a | 95 | -1.56 | -8.96 | 11.77 / 13.66 | 0.86 | -1.56 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX all / 30m | period_b | 154 | 1.02 | 7.19 | 8.12 / 7.59 | 1.07 | 1.02 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX all / 30m | full | 249 | 0.03 | 1.03 | 9.51 / 9.91 | 0.96 | 0.03 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 30 / VIX < 18 / 30m | period_a | 48 | -1.44 | -9.29 | 7.37 / 10.86 | 0.68 | -1.44 | -0.09 | -1.35 | [-5.98, 1.95] | 0.768 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 30 / VIX < 18 / 30m | period_b | 84 | -0.63 | -3.92 | 6.32 / 6.95 | 0.91 | -0.63 | -0.12 | -0.51 | [-2.54, 1.43] | 0.642 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 30 / VIX < 18 / 30m | full | 132 | -0.93 | -5.87 | 6.70 / 8.37 | 0.80 | -0.93 | -0.11 | -0.81 | [-2.79, 0.87] | 0.769 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 30 / VIX < 22 / 30m | period_a | 63 | -0.19 | -2.01 | 8.23 / 10.29 | 0.80 | -0.19 | -0.09 | -0.09 | [-3.95, 2.80] | 0.506 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 30 / VIX < 22 / 30m | period_b | 99 | -0.25 | -1.16 | 6.38 / 6.78 | 0.94 | -0.25 | -0.02 | -0.23 | [-2.14, 1.39] | 0.559 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 30 / VIX < 22 / 30m | full | 162 | -0.22 | -1.49 | 7.10 / 8.15 | 0.87 | -0.22 | -0.05 | -0.18 | [-1.90, 1.33] | 0.554 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 30 / VIX < 26 / 30m | period_a | 63 | -0.19 | -2.01 | 8.23 / 10.29 | 0.80 | -0.19 | -0.09 | -0.09 | [-3.95, 2.80] | 0.506 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 30 / VIX < 26 / 30m | period_b | 107 | 0.34 | 2.66 | 7.28 / 7.03 | 1.04 | 0.34 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 30 / VIX < 26 / 30m | full | 170 | 0.14 | 0.93 | 7.63 / 8.24 | 0.93 | 0.14 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 30 / VIX all / 30m | period_a | 71 | -3.79 | -20.55 | 8.62 / 14.51 | 0.59 | -3.79 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 30 / VIX all / 30m | period_b | 112 | 0.48 | 3.60 | 7.65 / 7.57 | 1.01 | 0.48 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 30 / VIX all / 30m | full | 183 | -1.18 | -5.77 | 8.02 / 10.26 | 0.78 | -1.18 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX < 18 / 30m | period_a | 82 | 1.53 | 8.73 | 9.24 / 8.74 | 1.06 | 1.53 | -0.10 | 1.63 | [-1.28, 4.57] | 0.130 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 18 / 30m | period_b | 142 | -0.82 | -6.24 | 6.95 / 8.52 | 0.82 | -0.82 | -0.06 | -0.76 | [-3.01, 1.02] | 0.803 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 18 / 30m | full | 224 | 0.04 | -0.76 | 7.79 / 8.60 | 0.91 | 0.04 | -0.08 | 0.12 | [-1.69, 1.67] | 0.438 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 22 / 30m | period_a | 107 | 0.59 | 3.12 | 9.48 / 9.72 | 0.97 | 0.59 | -0.05 | 0.64 | [-2.10, 3.20] | 0.307 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 22 / 30m | period_b | 157 | -0.25 | -2.24 | 7.17 / 8.17 | 0.88 | -0.25 | -0.06 | -0.19 | [-2.20, 1.42] | 0.600 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 22 / 30m | full | 264 | 0.09 | -0.07 | 8.10 / 8.80 | 0.92 | 0.09 | -0.05 | 0.14 | [-1.52, 1.51] | 0.441 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 26 / 30m | period_a | 109 | 0.75 | 4.01 | 9.77 / 9.66 | 1.01 | 0.75 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX < 26 / 30m | period_b | 172 | -0.70 | -5.19 | 7.78 / 9.48 | 0.82 | -0.70 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX < 26 / 30m | full | 281 | -0.14 | -1.62 | 8.55 / 9.55 | 0.90 | -0.14 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX all / 30m | period_a | 125 | -3.59 | -17.90 | 11.75 / 16.72 | 0.70 | -3.59 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX all / 30m | period_b | 181 | -0.48 | -3.66 | 8.23 / 9.71 | 0.85 | -0.48 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX all / 30m | full | 306 | -1.75 | -9.47 | 9.67 / 12.57 | 0.77 | -1.75 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX < 18 / 30m | period_a | 55 | 0.59 | 3.09 | 8.24 / 9.21 | 0.89 | 0.59 | -0.10 | 0.69 | [-3.31, 4.17] | 0.376 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 25 / VIX < 18 / 30m | period_b | 112 | -0.86 | -6.65 | 6.81 / 8.77 | 0.78 | -0.86 | -0.08 | -0.78 | [-3.59, 1.38] | 0.784 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 25 / VIX < 18 / 30m | full | 167 | -0.38 | -3.44 | 7.28 / 8.91 | 0.82 | -0.38 | -0.09 | -0.30 | [-2.53, 1.49] | 0.647 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 25 / VIX < 22 / 30m | period_a | 77 | -0.41 | -2.85 | 8.68 / 10.49 | 0.83 | -0.41 | 0.02 | -0.43 | [-3.99, 2.85] | 0.611 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 25 / VIX < 22 / 30m | period_b | 122 | -0.27 | -2.52 | 7.12 / 8.40 | 0.85 | -0.27 | -0.03 | -0.24 | [-2.86, 1.81] | 0.597 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 25 / VIX < 22 / 30m | full | 199 | -0.33 | -2.64 | 7.72 / 9.21 | 0.84 | -0.33 | -0.01 | -0.32 | [-2.36, 1.29] | 0.644 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 25 / VIX < 26 / 30m | period_a | 78 | -0.16 | -1.44 | 8.91 / 10.38 | 0.86 | -0.16 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX < 26 / 30m | period_b | 134 | -0.34 | -2.89 | 7.95 / 9.56 | 0.83 | -0.34 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX < 26 / 30m | full | 212 | -0.28 | -2.36 | 8.30 / 9.86 | 0.84 | -0.28 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX all / 30m | period_a | 90 | 0.79 | 3.63 | 11.57 / 13.41 | 0.86 | 0.79 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX all / 30m | period_b | 139 | -0.21 | -1.94 | 8.34 / 9.70 | 0.86 | -0.21 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX all / 30m | full | 229 | 0.19 | 0.25 | 9.61 / 11.16 | 0.86 | 0.19 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 30 / VIX < 18 / 30m | period_a | 32 | 2.84 | 15.67 | 9.63 / 7.55 | 1.28 | 2.84 | -0.21 | 3.06 | [-3.02, 8.45] | 0.103 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 30 / VIX < 18 / 30m | period_b | 79 | -0.96 | -7.39 | 7.05 / 9.30 | 0.76 | -0.96 | -0.08 | -0.89 | [-4.48, 1.90] | 0.775 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 30 / VIX < 18 / 30m | full | 111 | 0.13 | -0.74 | 7.79 / 8.80 | 0.89 | 0.13 | -0.12 | 0.25 | [-2.76, 2.74] | 0.415 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 30 / VIX < 22 / 30m | period_a | 48 | 0.77 | 3.58 | 9.86 / 10.28 | 0.96 | 0.77 | -0.07 | 0.84 | [-4.07, 5.34] | 0.364 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 30 / VIX < 22 / 30m | period_b | 84 | -0.78 | -5.99 | 7.00 / 9.04 | 0.77 | -0.78 | -0.01 | -0.77 | [-4.02, 1.84] | 0.746 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 30 / VIX < 22 / 30m | full | 132 | -0.21 | -2.51 | 8.04 / 9.49 | 0.85 | -0.21 | -0.03 | -0.18 | [-2.95, 2.09] | 0.592 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 30 / VIX < 26 / 30m | period_a | 48 | 0.77 | 3.58 | 9.86 / 10.28 | 0.96 | 0.77 | -0.07 | 0.84 | [-4.07, 5.34] | 0.364 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 30 / VIX < 26 / 30m | period_b | 93 | -1.04 | -7.59 | 7.98 / 10.45 | 0.76 | -1.04 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 30 / VIX < 26 / 30m | full | 141 | -0.42 | -3.79 | 8.62 / 10.39 | 0.83 | -0.42 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 30 / VIX all / 30m | period_a | 55 | 1.93 | 9.50 | 12.79 / 12.98 | 0.99 | 1.93 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 30 / VIX all / 30m | period_b | 96 | -0.44 | -3.65 | 8.62 / 10.24 | 0.84 | -0.44 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 30 / VIX all / 30m | full | 151 | 0.43 | 1.14 | 10.14 / 11.24 | 0.90 | 0.43 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX < 18 / 30m | period_a | 194 | 1.60 | 8.72 | 12.88 / 13.00 | 0.99 | -0.57 | -0.06 | 1.66 | [-0.75, 4.04] | 0.072 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 18 / 30m | period_b | 169 | 0.68 | 4.99 | 11.67 / 10.00 | 1.17 | -0.34 | 0.02 | 0.67 | [-1.54, 2.88] | 0.270 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 18 / 30m | full | 363 | 1.17 | 6.98 | 12.32 / 11.60 | 1.06 | -0.46 | -0.03 | 1.20 | [-0.49, 2.83] | 0.062 | 1.000 | 227 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 22 / 30m | period_a | 255 | 1.39 | 7.91 | 13.93 / 13.47 | 1.03 | 0.41 | -0.10 | 1.49 | [-0.97, 3.63] | 0.087 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 22 / 30m | period_b | 225 | 1.32 | 9.20 | 13.83 / 11.36 | 1.22 | 0.73 | 0.13 | 1.19 | [-0.88, 3.28] | 0.115 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 22 / 30m | full | 480 | 1.35 | 8.51 | 13.88 / 12.48 | 1.11 | 0.56 | 0.00 | 1.35 | [-0.23, 2.85] | 0.024 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 26 / 30m | period_a | 275 | 1.53 | 9.09 | 14.81 / 14.60 | 1.01 | 0.26 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX < 26 / 30m | period_b | 241 | 0.49 | 3.71 | 14.16 / 12.05 | 1.17 | 1.15 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX < 26 / 30m | full | 516 | 1.05 | 6.58 | 14.50 / 13.41 | 1.08 | 0.68 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX all / 30m | period_a | 290 | 1.49 | 8.74 | 15.51 / 15.45 | 1.00 | -0.42 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX all / 30m | period_b | 250 | 0.53 | 3.90 | 14.31 / 12.43 | 1.15 | 1.18 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX all / 30m | full | 540 | 1.05 | 6.50 | 14.95 / 14.05 | 1.06 | 0.32 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX < 18 / 30m | period_a | 119 | 2.80 | 15.48 | 14.05 / 12.46 | 1.13 | -0.79 | -0.05 | 2.85 | [-0.50, 6.27] | 0.035 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 18 / 30m | period_b | 114 | 0.18 | 1.85 | 11.88 / 11.00 | 1.08 | -1.10 | -0.01 | 0.18 | [-2.41, 3.05] | 0.449 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 18 / 30m | full | 233 | 1.52 | 8.81 | 12.99 / 11.75 | 1.11 | -0.94 | -0.03 | 1.54 | [-0.67, 3.78] | 0.060 | 1.000 | 227 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 22 / 30m | period_a | 151 | 1.48 | 8.58 | 13.88 / 13.24 | 1.05 | -1.63 | -0.08 | 1.55 | [-1.81, 4.84] | 0.140 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 22 / 30m | period_b | 152 | 1.31 | 9.45 | 13.62 / 11.68 | 1.17 | -0.54 | 0.12 | 1.20 | [-1.24, 3.52] | 0.194 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 22 / 30m | full | 303 | 1.40 | 9.01 | 13.75 / 12.45 | 1.10 | -1.08 | 0.02 | 1.37 | [-0.90, 3.40] | 0.071 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 26 / 30m | period_a | 160 | 1.34 | 8.36 | 14.55 / 14.19 | 1.03 | -1.32 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX < 26 / 30m | period_b | 161 | 1.10 | 7.96 | 14.04 / 12.03 | 1.17 | -0.17 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX < 26 / 30m | full | 321 | 1.22 | 8.16 | 14.30 / 13.11 | 1.09 | -0.74 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX all / 30m | period_a | 171 | 1.80 | 10.51 | 15.40 / 14.80 | 1.04 | -1.90 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX all / 30m | period_b | 166 | 1.20 | 8.58 | 14.21 / 12.33 | 1.15 | -0.01 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX all / 30m | full | 337 | 1.50 | 9.56 | 14.81 / 13.59 | 1.09 | -0.97 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX < 18 / 30m | period_a | 74 | 2.37 | 13.20 | 13.65 / 12.84 | 1.06 | 1.11 | -0.05 | 2.43 | [-2.33, 6.99] | 0.108 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 18 / 30m | period_b | 69 | 0.50 | 3.84 | 12.36 / 10.62 | 1.16 | 0.16 | 0.11 | 0.38 | [-3.14, 4.25] | 0.410 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 18 / 30m | full | 143 | 1.47 | 8.68 | 13.03 / 11.77 | 1.11 | 0.65 | 0.03 | 1.44 | [-1.61, 4.54] | 0.122 | 1.000 | 227 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 22 / 30m | period_a | 97 | 1.20 | 6.81 | 13.69 / 12.95 | 1.06 | 0.11 | -0.09 | 1.29 | [-2.94, 5.25] | 0.230 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 22 / 30m | period_b | 92 | 1.59 | 11.23 | 13.86 / 11.33 | 1.22 | -0.29 | 0.33 | 1.27 | [-1.70, 4.33] | 0.227 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 22 / 30m | full | 189 | 1.39 | 8.96 | 13.77 / 12.16 | 1.13 | -0.09 | 0.11 | 1.28 | [-1.31, 3.79] | 0.131 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 26 / 30m | period_a | 100 | 1.24 | 7.48 | 14.19 / 13.99 | 1.01 | 1.55 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX < 26 / 30m | period_b | 98 | 1.55 | 10.92 | 14.30 / 11.37 | 1.26 | -0.00 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX < 26 / 30m | full | 198 | 1.39 | 9.18 | 14.25 / 12.69 | 1.12 | 0.78 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX all / 30m | period_a | 106 | 1.36 | 7.80 | 14.81 / 14.72 | 1.01 | 0.45 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX all / 30m | period_b | 101 | 1.83 | 12.68 | 14.49 / 11.69 | 1.24 | -0.14 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX all / 30m | full | 207 | 1.59 | 10.18 | 14.66 / 13.24 | 1.11 | 0.17 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX < 18 / 30m | period_a | 181 | -0.48 | -1.90 | 12.20 / 11.65 | 1.05 | -0.63 | 0.31 | -0.79 | [-3.01, 1.61] | 0.723 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 18 / 30m | period_b | 201 | 0.77 | 5.37 | 11.10 / 10.41 | 1.07 | -0.51 | -0.00 | 0.77 | [-0.98, 2.67] | 0.252 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 18 / 30m | full | 382 | 0.18 | 1.93 | 11.62 / 11.00 | 1.06 | -0.57 | 0.14 | 0.03 | [-1.50, 1.62] | 0.498 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 22 / 30m | period_a | 240 | 0.07 | 1.22 | 13.45 / 12.41 | 1.08 | -1.32 | 0.21 | -0.15 | [-2.59, 2.37] | 0.548 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 22 / 30m | period_b | 241 | 0.98 | 6.95 | 12.04 / 10.87 | 1.11 | -0.66 | 0.02 | 0.95 | [-0.97, 2.83] | 0.204 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 22 / 30m | full | 481 | 0.52 | 4.09 | 12.74 / 11.64 | 1.09 | -0.99 | 0.12 | 0.40 | [-1.27, 1.98] | 0.324 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 26 / 30m | period_a | 248 | 0.43 | 3.09 | 14.13 / 12.93 | 1.09 | -0.88 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX < 26 / 30m | period_b | 254 | 0.96 | 6.80 | 12.59 / 11.21 | 1.12 | -0.64 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX < 26 / 30m | full | 502 | 0.70 | 4.97 | 13.35 / 12.06 | 1.11 | -0.76 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX all / 30m | period_a | 263 | 0.66 | 3.22 | 16.77 / 15.53 | 1.08 | -1.42 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX all / 30m | period_b | 260 | 0.80 | 5.73 | 12.56 / 11.44 | 1.10 | -0.49 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX all / 30m | full | 523 | 0.73 | 4.47 | 14.68 / 13.50 | 1.09 | -0.96 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX < 18 / 30m | period_a | 143 | -0.58 | -2.43 | 12.30 / 11.37 | 1.08 | -1.12 | 0.23 | -0.81 | [-3.12, 1.57] | 0.715 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 18 / 30m | period_b | 159 | 1.44 | 10.02 | 11.52 / 10.37 | 1.11 | -0.56 | 0.01 | 1.43 | [-0.68, 3.50] | 0.129 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 18 / 30m | full | 302 | 0.48 | 4.12 | 11.89 / 10.85 | 1.10 | -0.83 | 0.11 | 0.37 | [-1.15, 1.93] | 0.347 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 22 / 30m | period_a | 185 | -0.19 | -0.35 | 13.29 / 12.03 | 1.10 | -1.88 | 0.14 | -0.33 | [-3.15, 2.32] | 0.577 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 22 / 30m | period_b | 194 | 1.96 | 13.79 | 12.58 / 10.62 | 1.18 | -1.11 | 0.03 | 1.93 | [-0.13, 4.04] | 0.069 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 22 / 30m | full | 379 | 0.91 | 6.89 | 12.93 / 11.31 | 1.14 | -1.49 | 0.08 | 0.83 | [-1.00, 2.53] | 0.174 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 26 / 30m | period_a | 191 | 0.49 | 3.22 | 14.30 / 12.57 | 1.14 | -1.49 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX < 26 / 30m | period_b | 201 | 2.01 | 14.09 | 13.21 / 10.90 | 1.21 | -1.19 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX < 26 / 30m | full | 392 | 1.27 | 8.80 | 13.74 / 11.72 | 1.17 | -1.34 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX all / 30m | period_a | 204 | 1.72 | 8.25 | 17.60 / 14.88 | 1.18 | -3.09 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX all / 30m | period_b | 207 | 1.78 | 12.53 | 13.15 / 11.20 | 1.17 | -0.98 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX all / 30m | full | 411 | 1.75 | 10.41 | 15.36 / 13.03 | 1.18 | -2.03 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX < 18 / 30m | period_a | 99 | -0.83 | -4.16 | 11.90 / 10.81 | 1.10 | 0.03 | 0.09 | -0.93 | [-3.74, 1.66] | 0.708 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 18 / 30m | period_b | 109 | 2.71 | 19.13 | 12.25 / 10.01 | 1.22 | -1.44 | -0.01 | 2.72 | [0.45, 5.02] | 0.046 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 18 / 30m | full | 208 | 1.02 | 8.04 | 12.09 / 10.39 | 1.16 | -0.74 | 0.04 | 0.99 | [-0.75, 2.75] | 0.178 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 22 / 30m | period_a | 127 | -0.92 | -4.92 | 12.52 / 12.18 | 1.03 | -1.55 | 0.02 | -0.95 | [-4.42, 2.31] | 0.733 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 22 / 30m | period_b | 138 | 3.41 | 24.24 | 13.40 / 10.28 | 1.30 | -2.23 | 0.01 | 3.41 | [0.97, 6.06] | 0.008 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 22 / 30m | full | 265 | 1.34 | 10.27 | 12.97 / 11.19 | 1.16 | -1.90 | 0.02 | 1.32 | [-0.90, 3.25] | 0.110 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 26 / 30m | period_a | 130 | -0.34 | -1.84 | 13.60 / 12.43 | 1.09 | -0.60 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX < 26 / 30m | period_b | 144 | 3.44 | 24.30 | 14.23 / 10.71 | 1.33 | -2.31 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX < 26 / 30m | full | 274 | 1.65 | 11.90 | 13.93 / 11.52 | 1.21 | -1.50 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX all / 30m | period_a | 141 | 1.95 | 8.26 | 18.58 / 15.39 | 1.21 | -2.82 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX all / 30m | period_b | 149 | 3.00 | 21.36 | 14.09 / 11.13 | 1.27 | -1.90 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX all / 30m | full | 290 | 2.49 | 14.99 | 16.27 / 13.20 | 1.23 | -2.35 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX < 18 / 60m | period_a | 61 | 0.36 | 0.15 | 11.87 / 15.16 | 0.78 | 0.36 | -0.09 | 0.45 | [-4.72, 5.33] | 0.451 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 18 / 60m | period_b | 116 | 0.58 | 3.95 | 8.82 / 8.79 | 1.00 | 0.58 | -0.32 | 0.89 | [-1.00, 2.71] | 0.249 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 18 / 60m | full | 177 | 0.50 | 2.64 | 9.87 / 10.98 | 0.90 | 0.50 | -0.24 | 0.74 | [-1.44, 2.76] | 0.286 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 22 / 60m | period_a | 76 | 0.95 | 3.95 | 12.29 / 14.26 | 0.86 | 0.95 | -0.05 | 0.99 | [-3.17, 4.89] | 0.342 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 22 / 60m | period_b | 132 | 1.69 | 11.80 | 9.58 / 8.83 | 1.09 | 1.69 | -0.24 | 1.93 | [-0.11, 3.74] | 0.076 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 22 / 60m | full | 208 | 1.42 | 8.93 | 10.57 / 10.81 | 0.98 | 1.42 | -0.17 | 1.58 | [-0.37, 3.42] | 0.096 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 26 / 60m | period_a | 78 | 0.46 | 1.27 | 12.58 / 14.86 | 0.85 | 0.46 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX < 26 / 60m | period_b | 142 | 2.20 | 15.03 | 10.86 / 9.30 | 1.17 | 2.20 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX < 26 / 60m | full | 220 | 1.58 | 10.16 | 11.47 / 11.27 | 1.02 | 1.58 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX all / 60m | period_a | 86 | 0.42 | 0.96 | 18.22 / 19.25 | 0.95 | 0.42 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX all / 60m | period_b | 148 | 2.50 | 16.90 | 11.39 / 9.65 | 1.18 | 2.50 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX all / 60m | full | 234 | 1.74 | 11.04 | 13.90 / 13.18 | 1.05 | 1.74 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX < 18 / 60m | period_a | 45 | 0.62 | 0.55 | 12.79 / 15.15 | 0.84 | 0.62 | 0.00 | 0.62 | [-6.57, 7.41] | 0.459 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 25 / VIX < 18 / 60m | period_b | 83 | 1.28 | 9.08 | 9.52 / 8.73 | 1.09 | 1.28 | -0.46 | 1.74 | [-0.63, 4.05] | 0.157 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 25 / VIX < 18 / 60m | full | 128 | 1.05 | 6.08 | 10.67 / 10.99 | 0.97 | 1.05 | -0.29 | 1.34 | [-1.39, 4.14] | 0.195 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 25 / VIX < 22 / 60m | period_a | 56 | 1.39 | 5.67 | 13.33 / 14.38 | 0.93 | 1.39 | 0.05 | 1.34 | [-4.45, 6.96] | 0.320 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 25 / VIX < 22 / 60m | period_b | 96 | 2.46 | 17.50 | 10.13 / 8.81 | 1.15 | 2.46 | -0.26 | 2.72 | [0.24, 5.01] | 0.052 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 25 / VIX < 22 / 60m | full | 152 | 2.07 | 13.14 | 11.31 / 10.86 | 1.04 | 2.07 | -0.15 | 2.21 | [-0.33, 4.63] | 0.069 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 25 / VIX < 26 / 60m | period_a | 57 | 0.76 | 2.23 | 13.57 / 14.79 | 0.92 | 0.76 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX < 26 / 60m | period_b | 102 | 2.61 | 18.37 | 10.92 / 9.31 | 1.17 | 2.61 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX < 26 / 60m | full | 159 | 1.94 | 12.59 | 11.87 / 11.27 | 1.05 | 1.94 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX all / 60m | period_a | 64 | -2.81 | -16.26 | 17.68 / 20.73 | 0.85 | -2.81 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX all / 60m | period_b | 105 | 3.13 | 21.64 | 11.58 / 9.50 | 1.22 | 3.13 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX all / 60m | full | 169 | 0.88 | 7.29 | 13.89 / 13.75 | 1.01 | 0.88 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 30 / VIX < 18 / 60m | period_a | 33 | 0.22 | -0.91 | 11.59 / 14.40 | 0.81 | 0.22 | 0.05 | 0.17 | [-6.05, 5.99] | 0.518 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 30 / VIX < 18 / 60m | period_b | 62 | 0.10 | 0.86 | 9.35 / 9.59 | 0.98 | 0.10 | -0.36 | 0.46 | [-2.66, 3.29] | 0.392 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 30 / VIX < 18 / 60m | full | 95 | 0.14 | 0.25 | 10.13 / 11.26 | 0.90 | 0.14 | -0.22 | 0.36 | [-2.53, 2.98] | 0.431 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 30 / VIX < 22 / 60m | period_a | 42 | 1.05 | 4.42 | 12.40 / 14.28 | 0.87 | 1.05 | 0.14 | 0.91 | [-4.08, 5.68] | 0.409 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 30 / VIX < 22 / 60m | period_b | 72 | 0.95 | 7.10 | 9.53 / 9.53 | 1.00 | 0.95 | -0.15 | 1.10 | [-1.69, 3.56] | 0.264 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 30 / VIX < 22 / 60m | full | 114 | 0.99 | 6.11 | 10.58 / 11.28 | 0.94 | 0.99 | -0.04 | 1.03 | [-1.48, 3.24] | 0.266 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 30 / VIX < 26 / 60m | period_a | 42 | 1.05 | 4.42 | 12.40 / 14.28 | 0.87 | 1.05 | 0.14 | 0.91 | [-4.08, 5.68] | 0.409 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 30 / VIX < 26 / 60m | period_b | 78 | 1.02 | 7.48 | 10.48 / 10.07 | 1.04 | 1.02 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 30 / VIX < 26 / 60m | full | 120 | 1.03 | 6.41 | 11.15 / 11.54 | 0.97 | 1.03 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 30 / VIX all / 60m | period_a | 48 | -5.96 | -32.26 | 12.93 / 23.14 | 0.56 | -5.96 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 30 / VIX all / 60m | period_b | 80 | 1.24 | 8.89 | 10.90 / 10.25 | 1.06 | 1.24 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 30 / VIX all / 60m | full | 128 | -1.46 | -6.54 | 11.66 / 15.08 | 0.77 | -1.46 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX < 18 / 60m | period_a | 63 | 3.25 | 18.47 | 13.16 / 11.36 | 1.16 | 3.25 | -0.10 | 3.35 | [0.13, 6.91] | 0.091 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 18 / 60m | period_b | 114 | 0.59 | 3.09 | 9.30 / 10.30 | 0.90 | 0.59 | -0.27 | 0.86 | [-2.02, 3.18] | 0.247 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 18 / 60m | full | 177 | 1.54 | 8.57 | 10.67 / 10.67 | 1.00 | 1.54 | -0.21 | 1.75 | [-0.32, 3.65] | 0.076 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 22 / 60m | period_a | 83 | 1.89 | 10.46 | 12.41 / 12.65 | 0.98 | 1.89 | -0.21 | 2.10 | [-1.29, 5.31] | 0.178 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 22 / 60m | period_b | 126 | 1.51 | 9.69 | 10.07 / 9.86 | 1.02 | 1.51 | -0.22 | 1.73 | [-0.83, 4.00] | 0.114 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 22 / 60m | full | 209 | 1.66 | 9.99 | 11.00 / 10.96 | 1.00 | 1.66 | -0.21 | 1.88 | [-0.11, 3.77] | 0.060 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 26 / 60m | period_a | 84 | 1.46 | 8.07 | 12.58 / 12.95 | 0.97 | 1.46 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX < 26 / 60m | period_b | 136 | 1.22 | 7.79 | 10.80 / 11.12 | 0.97 | 1.22 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX < 26 / 60m | full | 220 | 1.31 | 7.90 | 11.48 / 11.82 | 0.97 | 1.31 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX all / 60m | period_a | 95 | -2.26 | -10.65 | 15.85 / 21.44 | 0.74 | -2.26 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX all / 60m | period_b | 144 | 1.08 | 6.92 | 11.62 / 12.24 | 0.95 | 1.08 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX all / 60m | full | 239 | -0.25 | -0.06 | 13.30 / 15.90 | 0.84 | -0.25 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX < 18 / 60m | period_a | 44 | 1.19 | 6.27 | 12.63 / 13.43 | 0.94 | 1.19 | -0.10 | 1.29 | [-3.03, 6.03] | 0.338 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 25 / VIX < 18 / 60m | period_b | 91 | 0.99 | 5.72 | 9.46 / 10.17 | 0.93 | 0.99 | -0.29 | 1.29 | [-2.14, 4.01] | 0.204 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 25 / VIX < 18 / 60m | full | 135 | 1.06 | 5.90 | 10.49 / 11.23 | 0.93 | 1.06 | -0.23 | 1.29 | [-1.10, 3.55] | 0.181 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 25 / VIX < 22 / 60m | period_a | 62 | 0.13 | 0.07 | 11.75 / 14.58 | 0.81 | 0.13 | -0.17 | 0.30 | [-3.92, 4.49] | 0.459 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 25 / VIX < 22 / 60m | period_b | 100 | 2.13 | 13.85 | 10.36 / 9.60 | 1.08 | 2.13 | -0.17 | 2.31 | [-0.87, 4.94] | 0.071 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 25 / VIX < 22 / 60m | full | 162 | 1.37 | 8.58 | 10.89 / 11.51 | 0.95 | 1.37 | -0.17 | 1.54 | [-0.87, 3.88] | 0.151 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 25 / VIX < 26 / 60m | period_a | 63 | -0.42 | -2.95 | 11.99 / 14.95 | 0.80 | -0.42 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX < 26 / 60m | period_b | 108 | 1.83 | 11.90 | 11.19 / 10.79 | 1.04 | 1.83 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX < 26 / 60m | full | 171 | 1.00 | 6.43 | 11.48 / 12.33 | 0.93 | 1.00 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX all / 60m | period_a | 71 | -0.91 | -4.91 | 16.17 / 19.12 | 0.85 | -0.91 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX all / 60m | period_b | 113 | 1.76 | 11.53 | 12.13 / 11.91 | 1.02 | 1.76 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX all / 60m | full | 184 | 0.73 | 5.18 | 13.69 / 14.69 | 0.93 | 0.73 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 30 / VIX < 18 / 60m | period_a | 26 | 5.08 | 27.65 | 15.46 / 9.97 | 1.55 | 5.08 | — | — | — | — | — | 239 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| pullback / ADX ≥ 30 / VIX < 18 / 60m | period_b | 64 | 0.75 | 4.12 | 9.65 / 10.55 | 0.91 | 0.75 | -0.26 | 1.01 | [-3.14, 4.35] | 0.294 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 30 / VIX < 18 / 60m | full | 90 | 2.00 | 10.92 | 11.33 / 10.38 | 1.09 | 2.00 | -0.22 | 2.21 | [-0.82, 5.18] | 0.109 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 30 / VIX < 22 / 60m | period_a | 38 | 2.21 | 11.20 | 13.06 / 12.85 | 1.02 | 2.21 | -0.16 | 2.37 | [-2.21, 7.30] | 0.280 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 30 / VIX < 22 / 60m | period_b | 68 | 1.26 | 7.92 | 9.87 / 10.18 | 0.97 | 1.26 | -0.17 | 1.43 | [-2.53, 4.59] | 0.229 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 30 / VIX < 22 / 60m | full | 106 | 1.60 | 9.10 | 11.01 / 11.13 | 0.99 | 1.60 | -0.17 | 1.77 | [-0.95, 4.57] | 0.165 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 30 / VIX < 26 / 60m | period_a | 38 | 2.21 | 11.20 | 13.06 / 12.85 | 1.02 | 2.21 | -0.16 | 2.37 | [-2.21, 7.30] | 0.280 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 30 / VIX < 26 / 60m | period_b | 75 | 0.56 | 3.37 | 10.82 / 11.95 | 0.91 | 0.56 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 30 / VIX < 26 / 60m | full | 113 | 1.11 | 6.00 | 11.57 / 12.25 | 0.94 | 1.11 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 30 / VIX all / 60m | period_a | 43 | 1.75 | 8.90 | 18.11 / 16.81 | 1.08 | 1.75 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 30 / VIX all / 60m | period_b | 78 | 1.56 | 9.86 | 12.02 / 11.70 | 1.03 | 1.56 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 30 / VIX all / 60m | full | 121 | 1.63 | 9.52 | 14.18 / 13.52 | 1.05 | 1.63 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX < 18 / 60m | period_a | 175 | 0.91 | 4.94 | 17.68 / 17.76 | 1.00 | 0.68 | -0.12 | 1.03 | [-2.02, 4.31] | 0.272 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 18 / 60m | period_b | 148 | 1.00 | 7.39 | 15.30 / 14.08 | 1.09 | -0.50 | -0.05 | 1.05 | [-1.92, 4.16] | 0.232 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 18 / 60m | full | 323 | 0.95 | 6.06 | 16.59 / 16.07 | 1.03 | 0.14 | -0.09 | 1.04 | [-1.09, 3.03] | 0.183 | 1.000 | 227 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 22 / 60m | period_a | 226 | -0.29 | -1.62 | 18.16 / 18.80 | 0.97 | 0.99 | -0.08 | -0.21 | [-3.51, 3.03] | 0.571 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 22 / 60m | period_b | 199 | 2.65 | 18.47 | 18.34 / 16.03 | 1.14 | 0.32 | 0.15 | 2.50 | [-0.01, 5.24] | 0.048 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 22 / 60m | full | 425 | 1.09 | 7.79 | 18.24 / 17.50 | 1.04 | 0.68 | 0.02 | 1.06 | [-0.99, 3.12] | 0.180 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 26 / 60m | period_a | 245 | 0.14 | 1.12 | 19.65 / 20.02 | 0.98 | -0.00 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX < 26 / 60m | period_b | 212 | 1.84 | 13.05 | 18.64 / 16.97 | 1.10 | 0.32 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX < 26 / 60m | full | 457 | 0.93 | 6.66 | 19.18 / 18.61 | 1.03 | 0.15 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX all / 60m | period_a | 259 | 0.39 | 2.33 | 21.07 / 21.08 | 1.00 | -1.33 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX all / 60m | period_b | 221 | 1.14 | 8.41 | 18.77 / 17.68 | 1.06 | 0.36 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX all / 60m | full | 480 | 0.73 | 5.13 | 20.01 / 19.52 | 1.03 | -0.56 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX < 18 / 60m | period_a | 106 | 1.31 | 7.74 | 18.44 / 16.98 | 1.09 | -1.17 | -0.10 | 1.41 | [-2.76, 5.75] | 0.254 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 18 / 60m | period_b | 102 | 0.21 | 2.50 | 15.47 / 15.15 | 1.02 | -2.28 | -0.08 | 0.29 | [-3.57, 4.42] | 0.448 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 18 / 60m | full | 208 | 0.77 | 5.17 | 16.98 / 16.08 | 1.06 | -1.72 | -0.09 | 0.86 | [-2.08, 3.69] | 0.279 | 1.000 | 227 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 22 / 60m | period_a | 131 | 0.70 | 4.61 | 18.21 / 17.88 | 1.02 | -1.90 | -0.06 | 0.76 | [-4.02, 5.54] | 0.347 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 22 / 60m | period_b | 138 | 3.11 | 22.39 | 18.72 / 15.87 | 1.18 | -0.54 | 0.08 | 3.02 | [-0.42, 6.68] | 0.067 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 22 / 60m | full | 269 | 1.94 | 13.73 | 18.47 / 16.85 | 1.10 | -1.20 | 0.02 | 1.92 | [-1.14, 4.73] | 0.091 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 26 / 60m | period_a | 140 | 0.58 | 4.46 | 19.18 / 19.02 | 1.01 | -2.23 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX < 26 / 60m | period_b | 146 | 2.18 | 16.17 | 19.08 / 16.69 | 1.14 | -0.79 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX < 26 / 60m | full | 286 | 1.40 | 10.44 | 19.13 / 17.83 | 1.07 | -1.49 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX all / 60m | period_a | 150 | 1.79 | 10.62 | 21.32 / 19.93 | 1.07 | -3.57 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX all / 60m | period_b | 151 | 1.15 | 9.31 | 19.14 / 17.59 | 1.09 | -0.73 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX all / 60m | full | 301 | 1.47 | 9.97 | 20.23 / 18.76 | 1.08 | -2.15 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX < 18 / 60m | period_a | 67 | 2.11 | 13.30 | 18.63 / 17.47 | 1.07 | 0.08 | -0.12 | 2.23 | [-3.29, 7.82] | 0.218 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 18 / 60m | period_b | 64 | 0.77 | 5.46 | 15.73 / 14.21 | 1.11 | -2.08 | 0.08 | 0.70 | [-3.42, 4.75] | 0.395 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 18 / 60m | full | 131 | 1.46 | 9.47 | 17.21 / 15.88 | 1.08 | -0.97 | -0.02 | 1.48 | [-1.94, 4.94] | 0.216 | 1.000 | 227 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 22 / 60m | period_a | 85 | 1.37 | 9.12 | 18.14 / 17.84 | 1.02 | -0.99 | -0.05 | 1.43 | [-4.41, 7.06] | 0.304 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 22 / 60m | period_b | 85 | 5.19 | 36.27 | 19.44 / 14.50 | 1.34 | -1.12 | 0.45 | 4.74 | [0.44, 9.37] | 0.028 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 22 / 60m | full | 170 | 3.28 | 22.69 | 18.79 / 16.17 | 1.16 | -1.05 | 0.20 | 3.09 | [-0.69, 6.28] | 0.045 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 26 / 60m | period_a | 88 | 1.75 | 11.64 | 18.74 / 18.85 | 0.99 | 0.40 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX < 26 / 60m | period_b | 90 | 4.91 | 34.32 | 19.92 / 14.69 | 1.36 | -0.62 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX < 26 / 60m | full | 178 | 3.35 | 23.11 | 19.33 / 16.74 | 1.15 | -0.11 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX all / 60m | period_a | 93 | 3.54 | 20.75 | 21.17 / 19.57 | 1.08 | -1.95 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX all / 60m | period_b | 93 | 4.26 | 30.08 | 19.99 / 15.42 | 1.30 | -1.16 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX all / 60m | full | 186 | 3.90 | 25.41 | 20.58 / 17.49 | 1.18 | -1.55 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX < 18 / 60m | period_a | 155 | -0.29 | -0.64 | 17.17 / 16.16 | 1.06 | -0.38 | 0.14 | -0.43 | [-3.92, 3.29] | 0.578 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 18 / 60m | period_b | 166 | 1.92 | 13.22 | 16.38 / 14.33 | 1.14 | -1.71 | 0.02 | 1.90 | [-0.93, 4.90] | 0.150 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 18 / 60m | full | 321 | 0.85 | 6.53 | 16.76 / 15.22 | 1.10 | -1.07 | 0.08 | 0.78 | [-1.67, 3.35] | 0.279 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 22 / 60m | period_a | 203 | -0.69 | -3.26 | 18.18 / 17.15 | 1.06 | -0.66 | 0.05 | -0.74 | [-4.24, 2.84] | 0.663 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 22 / 60m | period_b | 198 | 1.06 | 7.31 | 17.11 / 15.20 | 1.13 | -0.23 | 0.12 | 0.94 | [-2.10, 3.99] | 0.308 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 22 / 60m | full | 401 | 0.17 | 1.96 | 17.65 / 16.19 | 1.09 | -0.45 | 0.08 | 0.09 | [-2.35, 2.47] | 0.480 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 26 / 60m | period_a | 211 | 0.03 | 0.63 | 19.41 / 17.75 | 1.09 | -0.02 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX < 26 / 60m | period_b | 210 | 1.51 | 10.22 | 18.41 / 15.61 | 1.18 | -0.49 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX < 26 / 60m | full | 421 | 0.77 | 5.42 | 18.91 / 16.68 | 1.13 | -0.25 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX all / 60m | period_a | 225 | -0.64 | -3.49 | 23.15 / 20.76 | 1.11 | 0.69 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX all / 60m | period_b | 213 | 1.67 | 11.32 | 18.64 / 15.81 | 1.18 | -0.67 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX all / 60m | full | 438 | 0.48 | 3.71 | 20.96 / 18.35 | 1.14 | 0.03 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX < 18 / 60m | period_a | 123 | 0.61 | 4.19 | 17.86 / 16.10 | 1.11 | -1.17 | 0.18 | 0.43 | [-3.56, 4.94] | 0.404 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 18 / 60m | period_b | 135 | 3.09 | 21.58 | 16.82 / 14.12 | 1.19 | -1.87 | -0.07 | 3.16 | [-0.17, 6.32] | 0.050 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 18 / 60m | full | 258 | 1.91 | 13.29 | 17.31 / 15.06 | 1.15 | -1.54 | 0.05 | 1.86 | [-0.68, 4.68] | 0.081 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 22 / 60m | period_a | 158 | 0.22 | 1.67 | 18.99 / 16.96 | 1.12 | -2.01 | 0.07 | 0.15 | [-4.19, 4.61] | 0.476 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 22 / 60m | period_b | 163 | 2.76 | 19.30 | 17.73 / 14.33 | 1.24 | -0.95 | 0.07 | 2.69 | [-0.27, 5.62] | 0.076 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 22 / 60m | full | 321 | 1.51 | 10.62 | 18.35 / 15.63 | 1.17 | -1.47 | 0.07 | 1.44 | [-1.24, 4.09] | 0.150 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 26 / 60m | period_a | 164 | 1.51 | 8.81 | 20.75 / 17.51 | 1.19 | -1.56 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX < 26 / 60m | period_b | 169 | 3.59 | 24.66 | 19.32 / 14.60 | 1.32 | -1.84 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX < 26 / 60m | full | 333 | 2.57 | 16.85 | 20.02 / 16.03 | 1.25 | -1.70 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX all / 60m | period_a | 176 | 2.09 | 11.03 | 25.37 / 19.83 | 1.28 | -2.09 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX all / 60m | period_b | 172 | 3.75 | 25.76 | 19.60 / 14.86 | 1.32 | -2.04 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX all / 60m | full | 348 | 2.91 | 18.31 | 22.52 / 17.37 | 1.30 | -2.06 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX < 18 / 60m | period_a | 84 | 1.87 | 10.29 | 18.03 / 14.73 | 1.22 | 0.18 | 0.14 | 1.73 | [-2.65, 6.38] | 0.241 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 18 / 60m | period_b | 94 | 4.23 | 29.46 | 18.36 / 13.82 | 1.33 | -2.52 | -0.11 | 4.34 | [0.29, 8.44] | 0.031 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 18 / 60m | full | 178 | 3.12 | 20.42 | 18.20 / 14.25 | 1.28 | -1.25 | 0.01 | 3.11 | [0.10, 6.06] | 0.037 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 22 / 60m | period_a | 106 | 1.38 | 7.32 | 18.74 / 16.52 | 1.13 | -2.04 | 0.06 | 1.32 | [-3.99, 6.83] | 0.299 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 22 / 60m | period_b | 117 | 3.70 | 25.94 | 19.21 / 14.04 | 1.37 | -1.21 | 0.02 | 3.68 | [0.17, 7.44] | 0.051 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 22 / 60m | full | 223 | 2.60 | 17.09 | 18.98 / 15.22 | 1.25 | -1.61 | 0.04 | 2.56 | [-0.52, 5.76] | 0.076 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 26 / 60m | period_a | 109 | 2.34 | 12.72 | 20.55 / 16.85 | 1.22 | -0.44 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX < 26 / 60m | period_b | 122 | 4.86 | 33.44 | 21.39 / 14.44 | 1.48 | -2.48 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX < 26 / 60m | full | 231 | 3.67 | 23.66 | 20.99 / 15.58 | 1.35 | -1.52 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX all / 60m | period_a | 119 | 3.20 | 16.10 | 27.63 / 19.97 | 1.38 | -1.47 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX all / 60m | period_b | 125 | 5.06 | 34.74 | 21.73 / 14.81 | 1.47 | -2.73 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX all / 60m | full | 244 | 4.15 | 25.65 | 24.60 / 17.32 | 1.42 | -2.11 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX < 18 / 120m | period_a | 37 | 3.53 | 17.14 | 19.24 / 19.17 | 1.00 | 3.53 | 0.12 | 3.41 | [-4.98, 11.14] | 0.235 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 18 / 120m | period_b | 70 | 2.79 | 20.25 | 13.00 / 13.93 | 0.93 | 2.79 | -0.41 | 3.20 | [-0.60, 6.85] | 0.090 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 18 / 120m | full | 107 | 3.05 | 19.17 | 15.16 / 15.74 | 0.96 | 3.05 | -0.22 | 3.27 | [-0.52, 6.73] | 0.076 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 22 / 120m | period_a | 48 | 5.34 | 27.81 | 20.62 / 18.22 | 1.13 | 5.34 | 0.09 | 5.25 | [-2.18, 12.51] | 0.103 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 22 / 120m | period_b | 80 | 3.80 | 27.33 | 14.20 / 13.94 | 1.02 | 3.80 | -0.20 | 4.00 | [0.17, 7.48] | 0.044 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 22 / 120m | full | 128 | 4.38 | 27.51 | 16.61 / 15.54 | 1.07 | 4.38 | -0.09 | 4.47 | [0.84, 7.70] | 0.017 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 26 / 120m | period_a | 49 | 6.12 | 32.14 | 21.24 / 18.62 | 1.14 | 6.12 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX < 26 / 120m | period_b | 85 | 4.02 | 28.63 | 15.68 / 15.38 | 1.02 | 4.02 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX < 26 / 120m | full | 134 | 4.79 | 29.91 | 17.71 / 16.56 | 1.07 | 4.79 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX all / 120m | period_a | 56 | 4.95 | 25.17 | 30.23 / 27.24 | 1.11 | 4.95 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX all / 120m | period_b | 90 | 4.58 | 31.93 | 16.70 / 15.67 | 1.07 | 4.58 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX all / 120m | full | 146 | 4.72 | 29.34 | 21.89 / 20.11 | 1.09 | 4.72 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX < 18 / 120m | period_a | 26 | 3.10 | 13.37 | 17.67 / 17.35 | 1.02 | 3.10 | — | — | — | — | — | 239 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 25 / VIX < 18 / 120m | period_b | 51 | 2.79 | 20.74 | 14.06 / 14.07 | 1.00 | 2.79 | -0.49 | 3.28 | [-1.64, 7.99] | 0.123 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 25 / VIX < 18 / 120m | full | 77 | 2.90 | 18.25 | 15.28 / 15.18 | 1.01 | 2.90 | -0.31 | 3.20 | [-1.45, 7.23] | 0.134 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 25 / VIX < 22 / 120m | period_a | 34 | 5.52 | 27.73 | 19.94 / 16.85 | 1.18 | 5.52 | 0.07 | 5.45 | [-4.21, 14.90] | 0.138 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 25 / VIX < 22 / 120m | period_b | 58 | 3.44 | 25.54 | 15.00 / 14.37 | 1.04 | 3.44 | -0.30 | 3.73 | [-1.41, 8.26] | 0.091 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 25 / VIX < 22 / 120m | full | 92 | 4.21 | 26.35 | 16.83 / 15.28 | 1.10 | 4.21 | -0.16 | 4.37 | [-0.10, 8.39] | 0.048 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 25 / VIX < 26 / 120m | period_a | 35 | 5.20 | 26.05 | 20.14 / 18.16 | 1.11 | 5.20 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX < 26 / 120m | period_b | 61 | 2.79 | 21.14 | 15.59 / 16.00 | 0.97 | 2.79 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX < 26 / 120m | full | 96 | 3.67 | 22.93 | 17.25 / 16.79 | 1.03 | 3.67 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX all / 120m | period_a | 41 | -1.59 | -9.96 | 27.44 / 30.16 | 0.91 | -1.59 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX all / 120m | period_b | 63 | 2.64 | 20.01 | 16.12 / 16.19 | 1.00 | 2.64 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX all / 120m | full | 104 | 0.97 | 8.19 | 20.58 / 21.70 | 0.95 | 0.97 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 30 / VIX < 18 / 120m | period_a | 22 | 2.18 | 7.91 | 15.09 / 17.85 | 0.85 | 2.18 | — | — | — | — | — | 239 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 30 / VIX < 18 / 120m | period_b | 38 | 1.43 | 11.41 | 13.68 / 15.75 | 0.87 | 1.43 | -0.44 | 1.87 | [-5.08, 8.03] | 0.281 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 30 / VIX < 18 / 120m | full | 60 | 1.70 | 10.13 | 14.20 / 16.52 | 0.86 | 1.70 | -0.23 | 1.94 | [-3.79, 7.22] | 0.258 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 30 / VIX < 22 / 120m | period_a | 28 | 4.99 | 24.32 | 18.40 / 17.56 | 1.05 | 4.99 | — | — | — | — | — | 84 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 30 / VIX < 22 / 120m | period_b | 43 | 1.15 | 9.90 | 13.88 / 16.04 | 0.87 | 1.15 | -0.13 | 1.28 | [-5.05, 7.09] | 0.363 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 30 / VIX < 22 / 120m | full | 71 | 2.66 | 15.59 | 15.66 / 16.64 | 0.94 | 2.66 | -0.02 | 2.68 | [-2.69, 7.76] | 0.163 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 30 / VIX < 26 / 120m | period_a | 28 | 4.99 | 24.32 | 18.40 / 17.56 | 1.05 | 4.99 | — | — | — | — | — | 84 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 30 / VIX < 26 / 120m | period_b | 46 | 0.45 | 5.12 | 14.65 / 18.00 | 0.81 | 0.45 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 30 / VIX < 26 / 120m | full | 74 | 2.16 | 12.39 | 16.07 / 17.84 | 0.90 | 2.16 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 30 / VIX all / 120m | period_a | 33 | -2.98 | -17.92 | 20.52 / 32.02 | 0.64 | -2.98 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 30 / VIX all / 120m | period_b | 48 | 0.35 | 4.31 | 15.39 / 18.17 | 0.85 | 0.35 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 30 / VIX all / 120m | full | 81 | -1.00 | -4.75 | 17.48 / 23.81 | 0.73 | -1.00 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX < 18 / 120m | period_a | 40 | 4.19 | 23.85 | 21.56 / 17.32 | 1.24 | 4.19 | 0.34 | 3.85 | [-4.19, 11.21] | 0.189 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 18 / 120m | period_b | 75 | -0.69 | -7.06 | 13.11 / 16.54 | 0.79 | -0.69 | -0.37 | -0.32 | [-7.25, 5.23] | 0.568 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 18 / 120m | full | 115 | 1.00 | 3.69 | 16.05 / 16.81 | 0.95 | 1.00 | -0.13 | 1.13 | [-3.97, 5.94] | 0.300 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 22 / 120m | period_a | 51 | 2.01 | 11.07 | 20.58 / 18.58 | 1.11 | 2.01 | 0.09 | 1.91 | [-5.78, 9.05] | 0.327 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 22 / 120m | period_b | 84 | 1.47 | 8.52 | 14.48 / 15.53 | 0.93 | 1.47 | -0.14 | 1.61 | [-4.61, 6.97] | 0.253 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 22 / 120m | full | 135 | 1.67 | 9.48 | 16.78 / 16.68 | 1.01 | 1.67 | -0.05 | 1.73 | [-2.85, 6.08] | 0.199 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 26 / 120m | period_a | 52 | 1.86 | 10.26 | 20.70 / 19.43 | 1.07 | 1.86 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX < 26 / 120m | period_b | 89 | 2.14 | 12.97 | 15.25 / 16.18 | 0.94 | 2.14 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX < 26 / 120m | full | 141 | 2.04 | 11.97 | 17.26 / 17.38 | 0.99 | 2.04 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX all / 120m | period_a | 60 | -14.01 | -69.16 | 25.17 / 43.63 | 0.58 | -14.01 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX all / 120m | period_b | 95 | 2.29 | 13.93 | 16.81 / 17.43 | 0.96 | 2.29 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX all / 120m | full | 155 | -4.02 | -18.24 | 20.05 / 27.57 | 0.73 | -4.02 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX < 18 / 120m | period_a | 28 | 6.12 | 33.65 | 20.60 / 16.90 | 1.22 | 6.12 | — | — | — | — | — | 239 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| pullback / ADX ≥ 25 / VIX < 18 / 120m | period_b | 59 | 0.19 | -0.49 | 13.55 / 16.55 | 0.82 | 0.19 | -0.44 | 0.63 | [-7.80, 7.53] | 0.419 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 25 / VIX < 18 / 120m | full | 87 | 2.10 | 10.50 | 15.82 / 16.66 | 0.95 | 2.10 | -0.19 | 2.29 | [-4.18, 7.68] | 0.201 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 25 / VIX < 22 / 120m | period_a | 37 | 2.32 | 11.91 | 19.37 / 19.07 | 1.02 | 2.32 | 0.24 | 2.08 | [-6.70, 9.68] | 0.360 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 25 / VIX < 22 / 120m | period_b | 65 | 2.46 | 15.85 | 14.98 / 15.36 | 0.98 | 2.46 | -0.24 | 2.71 | [-5.42, 9.45] | 0.153 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 25 / VIX < 22 / 120m | full | 102 | 2.41 | 14.42 | 16.57 / 16.70 | 0.99 | 2.41 | -0.07 | 2.48 | [-3.37, 7.56] | 0.160 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 25 / VIX < 26 / 120m | period_a | 38 | 2.11 | 10.78 | 19.56 / 20.22 | 0.97 | 2.11 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX < 26 / 120m | period_b | 68 | 2.81 | 18.18 | 15.35 / 15.72 | 0.98 | 2.81 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX < 26 / 120m | full | 106 | 2.56 | 15.53 | 16.86 / 17.33 | 0.97 | 2.56 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX all / 120m | period_a | 44 | -0.64 | -2.96 | 25.76 / 28.40 | 0.91 | -0.64 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX all / 120m | period_b | 72 | 3.26 | 21.09 | 17.28 / 17.20 | 1.00 | 3.26 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX all / 120m | full | 116 | 1.78 | 11.97 | 20.50 / 21.45 | 0.96 | 1.78 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 30 / VIX < 18 / 120m | period_a | 17 | 13.77 | 74.22 | 25.76 / 12.23 | 2.11 | 13.77 | — | — | — | — | — | 239 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| pullback / ADX ≥ 30 / VIX < 18 / 120m | period_b | 45 | -0.85 | -7.34 | 13.70 / 17.49 | 0.78 | -0.85 | -0.49 | -0.36 | [-10.28, 7.51] | 0.563 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 30 / VIX < 18 / 120m | full | 62 | 3.16 | 15.02 | 17.01 / 16.05 | 1.06 | 3.16 | -0.24 | 3.40 | [-4.73, 10.34] | 0.122 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 30 / VIX < 22 / 120m | period_a | 24 | 5.96 | 30.30 | 22.85 / 17.73 | 1.29 | 5.96 | — | — | — | — | — | 84 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| pullback / ADX ≥ 30 / VIX < 22 / 120m | period_b | 48 | 0.34 | 1.29 | 14.19 / 16.52 | 0.86 | 0.34 | -0.31 | 0.65 | [-8.98, 8.02] | 0.430 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 30 / VIX < 22 / 120m | full | 72 | 2.21 | 10.96 | 17.08 / 16.92 | 1.01 | 2.21 | -0.12 | 2.34 | [-4.99, 8.56] | 0.216 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 30 / VIX < 26 / 120m | period_a | 24 | 5.96 | 30.30 | 22.85 / 17.73 | 1.29 | 5.96 | — | — | — | — | — | 84 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| pullback / ADX ≥ 30 / VIX < 26 / 120m | period_b | 50 | 0.83 | 4.58 | 14.62 / 17.16 | 0.85 | 0.83 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 30 / VIX < 26 / 120m | full | 74 | 2.49 | 12.92 | 17.29 / 17.35 | 1.00 | 2.49 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 30 / VIX all / 120m | period_a | 27 | 7.92 | 40.27 | 28.42 / 21.10 | 1.35 | 7.92 | — | — | — | — | — | 20 / 239.0 | INSUFFICIENT_SAMPLE / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 30 / VIX all / 120m | period_b | 52 | 2.72 | 16.84 | 16.92 / 16.64 | 1.02 | 2.72 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 30 / VIX all / 120m | full | 79 | 4.50 | 24.85 | 20.85 / 18.17 | 1.15 | 4.50 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX < 18 / 120m | period_a | 125 | -2.36 | -13.02 | 21.79 / 24.58 | 0.89 | -3.00 | -0.20 | -2.16 | [-7.66, 2.89] | 0.769 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 18 / 120m | period_b | 112 | 1.39 | 9.69 | 19.51 / 18.86 | 1.03 | -0.69 | -0.11 | 1.50 | [-2.49, 5.59] | 0.286 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 18 / 120m | full | 237 | -0.59 | -2.29 | 20.71 / 21.88 | 0.95 | -1.91 | -0.16 | -0.43 | [-3.68, 2.65] | 0.566 | 1.000 | 227 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 22 / 120m | period_a | 165 | -1.05 | -5.88 | 24.26 / 25.70 | 0.94 | -1.19 | -0.19 | -0.85 | [-5.59, 4.23] | 0.634 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 22 / 120m | period_b | 150 | -0.00 | -1.01 | 23.89 / 23.22 | 1.03 | -1.40 | 0.36 | -0.37 | [-5.15, 4.93] | 0.557 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 22 / 120m | full | 315 | -0.55 | -3.56 | 24.08 / 24.51 | 0.98 | -1.29 | 0.07 | -0.62 | [-4.05, 2.75] | 0.646 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 26 / 120m | period_a | 180 | -0.88 | -4.50 | 26.17 / 27.37 | 0.96 | -1.59 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX < 26 / 120m | period_b | 158 | 0.07 | -0.52 | 24.26 / 24.13 | 1.01 | -1.71 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX < 26 / 120m | full | 338 | -0.44 | -2.64 | 25.27 / 25.86 | 0.98 | -1.65 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX all / 120m | period_a | 189 | -0.34 | -1.86 | 28.47 / 28.58 | 1.00 | -3.92 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX all / 120m | period_b | 166 | -1.07 | -8.03 | 24.62 / 25.61 | 0.96 | -1.10 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX all / 120m | full | 355 | -0.68 | -4.75 | 26.67 / 27.19 | 0.98 | -2.60 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX < 18 / 120m | period_a | 72 | -1.46 | -7.88 | 22.53 / 23.34 | 0.97 | -5.36 | -0.01 | -1.45 | [-9.25, 5.85] | 0.646 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 18 / 120m | period_b | 79 | 0.93 | 6.99 | 19.63 / 20.20 | 0.97 | -1.21 | 0.05 | 0.88 | [-4.52, 5.83] | 0.399 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 18 / 120m | full | 151 | -0.21 | -0.10 | 21.01 / 21.70 | 0.97 | -3.19 | 0.02 | -0.23 | [-4.91, 4.26] | 0.523 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 22 / 120m | period_a | 91 | -1.77 | -9.79 | 23.79 / 23.80 | 1.00 | -6.33 | -0.00 | -1.77 | [-8.26, 4.59] | 0.702 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 22 / 120m | period_b | 105 | 1.52 | 10.48 | 24.96 / 22.61 | 1.10 | -3.64 | 0.41 | 1.11 | [-5.39, 7.34] | 0.368 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 22 / 120m | full | 196 | -0.01 | 1.07 | 24.42 / 23.16 | 1.05 | -4.89 | 0.21 | -0.22 | [-4.87, 4.03] | 0.549 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 26 / 120m | period_a | 97 | -2.81 | -14.68 | 25.32 / 25.51 | 0.99 | -6.96 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX < 26 / 120m | period_b | 110 | 1.02 | 7.11 | 24.88 / 23.56 | 1.06 | -3.63 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX < 26 / 120m | full | 207 | -0.78 | -3.10 | 25.09 / 24.48 | 1.02 | -5.19 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX all / 120m | period_a | 104 | -0.12 | -1.12 | 29.31 / 26.36 | 1.11 | -9.28 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX all / 120m | period_b | 115 | -1.13 | -7.06 | 24.74 / 25.26 | 0.98 | -3.19 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX all / 120m | full | 219 | -0.65 | -4.24 | 26.91 / 25.78 | 1.04 | -6.08 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX < 18 / 120m | period_a | 43 | 0.13 | 3.02 | 22.59 / 21.67 | 1.04 | -3.68 | 0.03 | 0.10 | [-9.11, 8.83] | 0.487 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 18 / 120m | period_b | 49 | 2.21 | 15.56 | 20.82 / 18.94 | 1.10 | 0.88 | 0.19 | 2.02 | [-4.12, 8.05] | 0.313 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 18 / 120m | full | 92 | 1.24 | 9.70 | 21.65 / 20.21 | 1.07 | -1.25 | 0.12 | 1.12 | [-4.09, 6.25] | 0.371 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 22 / 120m | period_a | 57 | 0.94 | 6.92 | 25.08 / 21.77 | 1.15 | -4.52 | -0.04 | 0.98 | [-6.32, 8.57] | 0.416 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 22 / 120m | period_b | 66 | 1.20 | 7.59 | 26.77 / 22.72 | 1.18 | -4.68 | 0.93 | 0.27 | [-9.56, 8.96] | 0.496 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 22 / 120m | full | 123 | 1.08 | 7.28 | 25.99 / 22.28 | 1.17 | -4.61 | 0.48 | 0.60 | [-5.85, 5.96] | 0.435 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 26 / 120m | period_a | 60 | -0.91 | -2.67 | 25.60 / 23.42 | 1.09 | -2.27 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX < 26 / 120m | period_b | 68 | 0.67 | 4.08 | 26.40 / 22.90 | 1.15 | -5.04 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX < 26 / 120m | full | 128 | -0.07 | 0.91 | 26.03 / 23.14 | 1.12 | -3.75 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX all / 120m | period_a | 63 | 2.58 | 14.72 | 30.94 / 24.24 | 1.28 | -8.37 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX all / 120m | period_b | 71 | -1.32 | -8.80 | 26.30 / 24.34 | 1.08 | -5.92 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX all / 120m | full | 134 | 0.52 | 2.26 | 28.48 / 24.30 | 1.17 | -7.07 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX < 18 / 120m | period_a | 121 | -0.77 | -3.54 | 23.10 / 21.54 | 1.07 | -0.56 | 0.38 | -1.15 | [-7.13, 4.70] | 0.653 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 18 / 120m | period_b | 135 | 1.32 | 8.37 | 23.08 / 19.77 | 1.17 | -0.95 | 0.27 | 1.05 | [-3.68, 6.09] | 0.369 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 18 / 120m | full | 256 | 0.34 | 2.74 | 23.09 / 20.61 | 1.12 | -0.77 | 0.33 | 0.01 | [-3.92, 3.79] | 0.516 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 22 / 120m | period_a | 155 | 0.52 | 3.10 | 25.38 / 22.60 | 1.12 | -1.41 | 0.23 | 0.29 | [-5.36, 6.20] | 0.473 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 22 / 120m | period_b | 161 | 1.07 | 6.58 | 24.10 / 21.06 | 1.14 | 0.58 | 0.35 | 0.72 | [-3.87, 5.60] | 0.405 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 22 / 120m | full | 316 | 0.80 | 4.87 | 24.73 / 21.82 | 1.13 | -0.40 | 0.29 | 0.51 | [-3.10, 4.09] | 0.409 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 26 / 120m | period_a | 163 | 2.60 | 14.48 | 27.85 / 23.76 | 1.17 | 0.49 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX < 26 / 120m | period_b | 171 | 3.04 | 19.80 | 26.37 / 21.28 | 1.24 | -1.34 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX < 26 / 120m | full | 334 | 2.83 | 17.20 | 27.09 / 22.49 | 1.20 | -0.45 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX all / 120m | period_a | 172 | 1.69 | 8.82 | 33.03 / 27.99 | 1.18 | 1.40 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX all / 120m | period_b | 173 | 3.00 | 19.60 | 26.46 / 21.63 | 1.22 | -1.32 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX all / 120m | full | 345 | 2.35 | 14.23 | 29.73 / 24.80 | 1.20 | 0.04 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX < 18 / 120m | period_a | 95 | -0.01 | 0.01 | 22.86 / 21.32 | 1.07 | -0.78 | 0.26 | -0.27 | [-5.78, 5.61] | 0.533 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 18 / 120m | period_b | 108 | 1.74 | 12.07 | 22.39 / 18.98 | 1.18 | 0.91 | 0.03 | 1.71 | [-2.56, 6.14] | 0.301 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 18 / 120m | full | 203 | 0.92 | 6.43 | 22.61 / 20.07 | 1.13 | 0.11 | 0.14 | 0.79 | [-2.76, 4.54] | 0.363 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 22 / 120m | period_a | 119 | 1.92 | 10.40 | 25.95 / 21.94 | 1.18 | -2.93 | 0.14 | 1.79 | [-4.31, 7.87] | 0.277 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 22 / 120m | period_b | 130 | 2.27 | 15.40 | 24.10 / 19.54 | 1.23 | 1.59 | 0.22 | 2.05 | [-2.33, 6.67] | 0.244 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 22 / 120m | full | 249 | 2.10 | 13.01 | 24.99 / 20.69 | 1.21 | -0.57 | 0.18 | 1.92 | [-1.89, 5.52] | 0.190 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 26 / 120m | period_a | 125 | 4.87 | 26.70 | 29.43 / 22.96 | 1.28 | -0.70 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX < 26 / 120m | period_b | 135 | 3.89 | 26.05 | 25.91 / 19.71 | 1.31 | -0.17 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX < 26 / 120m | full | 260 | 4.36 | 26.36 | 27.60 / 21.27 | 1.30 | -0.42 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX all / 120m | period_a | 133 | 6.02 | 31.58 | 35.92 / 26.04 | 1.38 | -1.89 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX all / 120m | period_b | 137 | 3.82 | 25.71 | 26.03 / 20.18 | 1.29 | -0.16 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX all / 120m | full | 270 | 4.91 | 28.60 | 30.90 / 23.07 | 1.34 | -1.01 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX < 18 / 120m | period_a | 64 | -1.88 | -10.81 | 21.84 / 21.45 | 1.02 | 3.83 | 0.21 | -2.09 | [-8.00, 4.51] | 0.693 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 18 / 120m | period_b | 76 | 2.55 | 17.02 | 24.13 / 18.81 | 1.28 | 1.55 | 0.06 | 2.49 | [-3.07, 8.85] | 0.248 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 18 / 120m | full | 140 | 0.53 | 4.30 | 23.08 / 20.02 | 1.15 | 2.59 | 0.13 | 0.40 | [-3.65, 4.83] | 0.468 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 22 / 120m | period_a | 79 | -0.11 | -1.82 | 24.84 / 23.54 | 1.06 | -0.29 | 0.18 | -0.29 | [-7.11, 7.42] | 0.528 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 22 / 120m | period_b | 94 | 3.51 | 23.55 | 26.01 / 19.34 | 1.35 | 2.11 | 0.17 | 3.34 | [-2.34, 9.29] | 0.167 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 22 / 120m | full | 173 | 1.86 | 11.96 | 25.48 / 21.25 | 1.20 | 1.01 | 0.18 | 1.68 | [-2.98, 6.32] | 0.276 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 26 / 120m | period_a | 82 | 2.85 | 14.70 | 28.53 / 24.56 | 1.16 | 4.58 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX < 26 / 120m | period_b | 98 | 5.76 | 38.37 | 28.45 / 19.65 | 1.45 | -0.37 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX < 26 / 120m | full | 180 | 4.43 | 27.59 | 28.49 / 21.89 | 1.30 | 1.89 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX all / 120m | period_a | 88 | 4.90 | 23.88 | 38.44 / 28.62 | 1.34 | 2.02 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX all / 120m | period_b | 100 | 5.63 | 37.66 | 28.57 / 20.30 | 1.41 | -0.35 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX all / 120m | full | 188 | 5.29 | 31.21 | 33.19 / 24.19 | 1.37 | 0.76 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX < 18 / 240m | period_a | 13 | 7.11 | 34.62 | 26.92 / 30.32 | 0.89 | 7.11 | — | — | — | — | — | 239 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 20 / VIX < 18 / 240m | period_b | 24 | 8.62 | 63.51 | 23.83 / 16.67 | 1.43 | 8.62 | — | — | — | — | — | 227 / 227.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 20 / VIX < 18 / 240m | full | 37 | 8.09 | 53.36 | 24.91 / 21.47 | 1.16 | 8.09 | -0.93 | 9.02 | [-0.23, 17.72] | 0.043 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 22 / 240m | period_a | 17 | 1.80 | 4.50 | 26.00 / 31.40 | 0.83 | 1.80 | — | — | — | — | — | 84 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 20 / VIX < 22 / 240m | period_b | 28 | 9.72 | 70.24 | 24.31 / 15.82 | 1.54 | 9.72 | — | — | — | — | — | 65 / 227.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 20 / VIX < 22 / 240m | full | 45 | 6.73 | 45.41 | 24.95 / 21.71 | 1.15 | 6.73 | -0.49 | 7.22 | [-1.07, 15.03] | 0.085 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 26 / 240m | period_a | 18 | 2.68 | 9.70 | 27.38 / 31.80 | 0.86 | 2.68 | — | — | — | — | — | 23 / 239.0 | INSUFFICIENT_SAMPLE / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX < 26 / 240m | period_b | 29 | 8.45 | 61.50 | 23.94 / 16.57 | 1.44 | 8.45 | — | — | — | — | — | 20 / 227.0 | INSUFFICIENT_SAMPLE / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX < 26 / 240m | full | 47 | 6.24 | 41.66 | 25.26 / 22.40 | 1.13 | 6.24 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX all / 240m | period_a | 20 | 4.81 | 21.28 | 39.80 / 37.68 | 1.06 | 4.81 | — | — | — | — | — | 20 / 239.0 | INSUFFICIENT_SAMPLE / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX all / 240m | period_b | 31 | 9.18 | 66.04 | 24.54 / 18.04 | 1.36 | 9.18 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX all / 240m | full | 51 | 7.47 | 48.48 | 30.53 / 25.74 | 1.19 | 7.47 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX < 18 / 240m | period_a | 8 | 2.96 | 7.61 | 24.48 / 33.83 | 0.72 | 2.96 | — | — | — | — | — | 239 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 25 / VIX < 18 / 240m | period_b | 15 | 3.12 | 27.49 | 20.97 / 19.24 | 1.09 | 3.12 | — | — | — | — | — | 227 / 227.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 25 / VIX < 18 / 240m | full | 23 | 3.07 | 20.57 | 22.19 / 24.32 | 0.91 | 3.07 | — | — | — | — | — | 227 / 227.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 25 / VIX < 22 / 240m | period_a | 10 | 4.07 | 16.08 | 24.34 / 30.54 | 0.80 | 4.07 | — | — | — | — | — | 84 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 25 / VIX < 22 / 240m | period_b | 17 | 3.39 | 28.64 | 20.10 / 18.81 | 1.07 | 3.39 | — | — | — | — | — | 65 / 227.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 25 / VIX < 22 / 240m | full | 27 | 3.64 | 23.99 | 21.67 / 23.15 | 0.94 | 3.64 | — | — | — | — | — | 65 / 227.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 25 / VIX < 26 / 240m | period_a | 10 | 4.07 | 16.08 | 24.34 / 30.54 | 0.80 | 4.07 | — | — | — | — | — | 84 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 25 / VIX < 26 / 240m | period_b | 17 | 3.39 | 28.64 | 20.10 / 18.81 | 1.07 | 3.39 | — | — | — | — | — | 65 / 227.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 25 / VIX < 26 / 240m | full | 27 | 3.64 | 23.99 | 21.67 / 23.15 | 0.94 | 3.64 | — | — | — | — | — | 65 / 227.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 25 / VIX all / 240m | period_a | 12 | 7.39 | 34.32 | 45.55 / 40.56 | 1.12 | 7.39 | — | — | — | — | — | 20 / 239.0 | INSUFFICIENT_SAMPLE / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX all / 240m | period_b | 18 | 3.74 | 30.57 | 20.73 / 20.84 | 0.99 | 3.74 | — | — | — | — | — | 9 / 227.0 | INSUFFICIENT_SAMPLE / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX all / 240m | full | 30 | 5.20 | 32.07 | 30.66 / 28.73 | 1.07 | 5.20 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 30 / VIX < 18 / 240m | period_a | 8 | 2.96 | 7.61 | 24.48 / 33.83 | 0.72 | 2.96 | — | — | — | — | — | 239 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 30 / VIX < 18 / 240m | period_b | 12 | 6.79 | 55.32 | 22.47 / 17.73 | 1.27 | 6.79 | — | — | — | — | — | 227 / 227.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 30 / VIX < 18 / 240m | full | 20 | 5.26 | 36.23 | 23.27 / 24.17 | 0.96 | 5.26 | — | — | — | — | — | 227 / 227.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 30 / VIX < 22 / 240m | period_a | 10 | 3.79 | 14.48 | 23.98 / 31.20 | 0.77 | 3.79 | — | — | — | — | — | 84 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 30 / VIX < 22 / 240m | period_b | 14 | 6.59 | 52.74 | 21.19 / 17.42 | 1.22 | 6.59 | — | — | — | — | — | 65 / 227.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 30 / VIX < 22 / 240m | full | 24 | 5.42 | 36.80 | 22.35 / 23.16 | 0.97 | 5.42 | — | — | — | — | — | 65 / 227.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 30 / VIX < 26 / 240m | period_a | 10 | 3.79 | 14.48 | 23.98 / 31.20 | 0.77 | 3.79 | — | — | — | — | — | 84 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 30 / VIX < 26 / 240m | period_b | 14 | 6.59 | 52.74 | 21.19 / 17.42 | 1.22 | 6.59 | — | — | — | — | — | 65 / 227.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 30 / VIX < 26 / 240m | full | 24 | 5.42 | 36.80 | 22.35 / 23.16 | 0.97 | 5.42 | — | — | — | — | — | 65 / 227.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 30 / VIX all / 240m | period_a | 11 | 2.77 | 9.71 | 27.80 / 30.86 | 0.90 | 2.77 | — | — | — | — | — | 20 / 239.0 | INSUFFICIENT_SAMPLE / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 30 / VIX all / 240m | period_b | 15 | 6.79 | 53.46 | 21.88 / 19.95 | 1.10 | 6.79 | — | — | — | — | — | 9 / 227.0 | INSUFFICIENT_SAMPLE / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 30 / VIX all / 240m | full | 26 | 5.09 | 34.95 | 24.39 / 24.57 | 0.99 | 5.09 | — | — | — | — | — | 9 / 227.0 | INSUFFICIENT_SAMPLE / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX < 18 / 240m | period_a | 16 | 4.93 | 28.58 | 25.82 / 26.16 | 0.99 | 4.93 | — | — | — | — | — | 239 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| pullback / ADX ≥ 20 / VIX < 18 / 240m | period_b | 20 | -14.49 | -107.08 | 16.59 / 35.93 | 0.46 | -14.49 | — | — | — | — | — | 227 / 227.0 | INSUFFICIENT_SAMPLE / MATCHED |
| pullback / ADX ≥ 20 / VIX < 18 / 240m | full | 36 | -5.86 | -46.78 | 20.69 / 31.59 | 0.65 | -5.86 | -0.81 | -5.04 | [-18.84, 7.28] | 0.804 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 22 / 240m | period_a | 20 | -4.68 | -26.66 | 23.32 / 31.85 | 0.73 | -4.68 | — | — | — | — | — | 84 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| pullback / ADX ≥ 20 / VIX < 22 / 240m | period_b | 23 | -12.32 | -90.96 | 16.94 / 32.90 | 0.51 | -12.32 | — | — | — | — | — | 65 / 227.0 | INSUFFICIENT_SAMPLE / MATCHED |
| pullback / ADX ≥ 20 / VIX < 22 / 240m | full | 43 | -8.77 | -61.05 | 19.91 / 32.41 | 0.61 | -8.77 | -0.32 | -8.44 | [-20.59, 3.10] | 0.917 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 26 / 240m | period_a | 20 | -4.68 | -26.66 | 23.32 / 31.85 | 0.73 | -4.68 | — | — | — | — | — | 84 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| pullback / ADX ≥ 20 / VIX < 26 / 240m | period_b | 24 | -14.19 | -102.83 | 16.80 / 35.64 | 0.47 | -14.19 | — | — | — | — | — | 20 / 227.0 | INSUFFICIENT_SAMPLE / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX < 26 / 240m | full | 44 | -9.87 | -68.21 | 19.77 / 33.92 | 0.58 | -9.87 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX all / 240m | period_a | 22 | -43.62 | -218.55 | 30.84 / 75.25 | 0.41 | -43.62 | — | — | — | — | — | 20 / 239.0 | INSUFFICIENT_SAMPLE / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX all / 240m | period_b | 27 | -18.20 | -127.06 | 18.81 / 40.71 | 0.46 | -18.20 | — | — | — | — | — | 9 / 227.0 | INSUFFICIENT_SAMPLE / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX all / 240m | full | 49 | -29.61 | -168.13 | 24.21 / 56.22 | 0.43 | -29.61 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX < 18 / 240m | period_a | 11 | 11.96 | 65.19 | 26.19 / 22.94 | 1.14 | 11.96 | — | — | — | — | — | 239 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| pullback / ADX ≥ 25 / VIX < 18 / 240m | period_b | 13 | -13.15 | -99.35 | 17.95 / 33.96 | 0.53 | -13.15 | — | — | — | — | — | 227 / 227.0 | INSUFFICIENT_SAMPLE / MATCHED |
| pullback / ADX ≥ 25 / VIX < 18 / 240m | full | 24 | -1.64 | -23.94 | 21.72 / 28.91 | 0.75 | -1.64 | — | — | — | — | — | 227 / 227.0 | INSUFFICIENT_SAMPLE / MATCHED |
| pullback / ADX ≥ 25 / VIX < 22 / 240m | period_a | 15 | -2.73 | -18.23 | 22.76 / 31.40 | 0.72 | -2.73 | — | — | — | — | — | 84 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| pullback / ADX ≥ 25 / VIX < 22 / 240m | period_b | 14 | -10.98 | -83.71 | 18.15 / 31.63 | 0.57 | -10.98 | — | — | — | — | — | 65 / 227.0 | INSUFFICIENT_SAMPLE / MATCHED |
| pullback / ADX ≥ 25 / VIX < 22 / 240m | full | 29 | -6.71 | -49.84 | 20.53 / 31.51 | 0.65 | -6.71 | — | — | — | — | — | 65 / 227.0 | INSUFFICIENT_SAMPLE / MATCHED |
| pullback / ADX ≥ 25 / VIX < 26 / 240m | period_a | 15 | -2.73 | -18.23 | 22.76 / 31.40 | 0.72 | -2.73 | — | — | — | — | — | 84 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| pullback / ADX ≥ 25 / VIX < 26 / 240m | period_b | 15 | -14.07 | -103.20 | 17.85 / 36.09 | 0.49 | -14.07 | — | — | — | — | — | 20 / 227.0 | INSUFFICIENT_SAMPLE / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX < 26 / 240m | full | 30 | -8.40 | -60.72 | 20.31 / 33.74 | 0.60 | -8.40 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX all / 240m | period_a | 16 | 1.95 | 6.14 | 33.95 / 32.36 | 1.05 | 1.95 | — | — | — | — | — | 20 / 239.0 | INSUFFICIENT_SAMPLE / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX all / 240m | period_b | 17 | -20.85 | -144.79 | 20.72 / 43.02 | 0.48 | -20.85 | — | — | — | — | — | 9 / 227.0 | INSUFFICIENT_SAMPLE / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX all / 240m | full | 33 | -9.80 | -71.61 | 27.14 / 37.85 | 0.72 | -9.80 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 30 / VIX < 18 / 240m | period_a | 8 | 12.44 | 67.25 | 26.13 / 18.97 | 1.38 | 12.44 | — | — | — | — | — | 239 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| pullback / ADX ≥ 30 / VIX < 18 / 240m | period_b | 10 | -13.79 | -105.18 | 17.43 / 34.25 | 0.51 | -13.79 | — | — | — | — | — | 227 / 227.0 | INSUFFICIENT_SAMPLE / MATCHED |
| pullback / ADX ≥ 30 / VIX < 18 / 240m | full | 18 | -2.14 | -28.54 | 21.30 / 27.46 | 0.78 | -2.14 | — | — | — | — | — | 227 / 227.0 | INSUFFICIENT_SAMPLE / MATCHED |
| pullback / ADX ≥ 30 / VIX < 22 / 240m | period_a | 10 | -2.61 | -17.50 | 22.61 / 29.78 | 0.76 | -2.61 | — | — | — | — | — | 84 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| pullback / ADX ≥ 30 / VIX < 22 / 240m | period_b | 11 | -10.97 | -84.75 | 17.73 / 31.27 | 0.57 | -10.97 | — | — | — | — | — | 65 / 227.0 | INSUFFICIENT_SAMPLE / MATCHED |
| pullback / ADX ≥ 30 / VIX < 22 / 240m | full | 21 | -6.99 | -52.73 | 20.05 / 30.56 | 0.66 | -6.99 | — | — | — | — | — | 65 / 227.0 | INSUFFICIENT_SAMPLE / MATCHED |
| pullback / ADX ≥ 30 / VIX < 26 / 240m | period_a | 10 | -2.61 | -17.50 | 22.61 / 29.78 | 0.76 | -2.61 | — | — | — | — | — | 84 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| pullback / ADX ≥ 30 / VIX < 26 / 240m | period_b | 12 | -14.83 | -109.02 | 17.39 / 36.87 | 0.47 | -14.83 | — | — | — | — | — | 20 / 227.0 | INSUFFICIENT_SAMPLE / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 30 / VIX < 26 / 240m | full | 22 | -9.27 | -67.42 | 19.76 / 33.65 | 0.59 | -9.27 | — | — | — | — | — | 20 / 227.0 | INSUFFICIENT_SAMPLE / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 30 / VIX all / 240m | period_a | 11 | 4.17 | 17.88 | 38.91 / 31.32 | 1.24 | 4.17 | — | — | — | — | — | 20 / 239.0 | INSUFFICIENT_SAMPLE / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 30 / VIX all / 240m | period_b | 13 | -12.16 | -90.56 | 22.23 / 34.53 | 0.64 | -12.16 | — | — | — | — | — | 9 / 227.0 | INSUFFICIENT_SAMPLE / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 30 / VIX all / 240m | full | 24 | -4.67 | -40.86 | 29.87 / 33.06 | 0.90 | -4.67 | — | — | — | — | — | 9 / 227.0 | INSUFFICIENT_SAMPLE / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX < 18 / 240m | period_a | 79 | -4.59 | -24.15 | 31.37 / 35.64 | 0.88 | -2.94 | -0.11 | -4.48 | [-14.30, 5.24] | 0.816 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 18 / 240m | period_b | 70 | -0.53 | -2.19 | 28.11 / 25.49 | 1.10 | -0.08 | 0.02 | -0.55 | [-9.55, 8.51] | 0.527 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 18 / 240m | full | 149 | -2.68 | -13.83 | 29.84 / 30.87 | 0.97 | -1.60 | -0.05 | -2.63 | [-9.48, 4.18] | 0.777 | 1.000 | 227 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 22 / 240m | period_a | 104 | -2.57 | -13.21 | 32.72 / 36.13 | 0.91 | -2.57 | -0.06 | -2.52 | [-11.06, 5.67] | 0.720 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 22 / 240m | period_b | 100 | -1.42 | -9.90 | 31.81 / 32.13 | 0.99 | -1.81 | 1.26 | -2.68 | [-10.16, 5.90] | 0.722 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 22 / 240m | full | 204 | -2.00 | -11.59 | 32.28 / 34.17 | 0.94 | -2.20 | 0.59 | -2.60 | [-8.58, 2.89] | 0.804 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 26 / 240m | period_a | 115 | -4.13 | -21.42 | 34.37 / 39.46 | 0.87 | -2.14 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX < 26 / 240m | period_b | 106 | -0.73 | -5.36 | 32.00 / 32.91 | 0.97 | -2.37 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX < 26 / 240m | full | 221 | -2.50 | -13.72 | 33.23 / 36.32 | 0.91 | -2.25 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX all / 240m | period_a | 120 | -3.40 | -17.69 | 38.05 / 40.44 | 0.94 | -3.35 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX all / 240m | period_b | 112 | -2.78 | -18.84 | 32.69 / 35.58 | 0.92 | -0.38 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX all / 240m | full | 232 | -3.10 | -18.24 | 35.47 / 38.09 | 0.93 | -1.92 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX < 18 / 240m | period_a | 53 | -3.61 | -18.67 | 33.09 / 34.06 | 0.97 | -4.37 | -0.07 | -3.54 | [-15.27, 8.57] | 0.724 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 18 / 240m | period_b | 51 | 0.44 | 6.33 | 27.50 / 25.67 | 1.07 | -2.48 | 0.13 | 0.32 | [-9.94, 10.59] | 0.470 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 18 / 240m | full | 104 | -1.62 | -6.41 | 30.35 / 29.95 | 1.01 | -3.44 | 0.03 | -1.65 | [-9.88, 6.35] | 0.647 | 1.000 | 227 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 22 / 240m | period_a | 66 | -3.29 | -17.10 | 32.79 / 34.20 | 0.96 | -2.98 | 0.03 | -3.32 | [-13.68, 6.62] | 0.699 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 22 / 240m | period_b | 70 | 1.17 | 9.88 | 31.56 / 28.31 | 1.11 | -4.32 | 1.14 | 0.03 | [-9.06, 9.85] | 0.487 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 22 / 240m | full | 136 | -1.00 | -3.21 | 32.15 / 31.17 | 1.03 | -3.67 | 0.60 | -1.60 | [-8.35, 5.48] | 0.664 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 26 / 240m | period_a | 70 | -7.17 | -37.92 | 32.98 / 37.42 | 0.88 | -3.60 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX < 26 / 240m | period_b | 73 | 0.55 | 5.61 | 30.59 / 29.36 | 1.04 | -4.37 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX < 26 / 240m | full | 143 | -3.23 | -15.70 | 31.76 / 33.31 | 0.95 | -3.99 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX all / 240m | period_a | 74 | -3.60 | -19.14 | 39.35 / 37.23 | 1.06 | -3.23 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX all / 240m | period_b | 78 | -2.17 | -12.48 | 31.33 / 33.11 | 0.95 | -1.10 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX all / 240m | full | 152 | -2.87 | -15.72 | 35.23 / 35.12 | 1.00 | -2.14 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX < 18 / 240m | period_a | 31 | -10.00 | -49.45 | 29.69 / 34.38 | 0.86 | -0.71 | -0.13 | -9.87 | [-24.45, 4.69] | 0.907 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 18 / 240m | period_b | 31 | 0.80 | 8.66 | 28.53 / 24.28 | 1.17 | -2.85 | 0.48 | 0.32 | [-13.04, 13.29] | 0.474 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 18 / 240m | full | 62 | -4.60 | -20.39 | 29.11 / 29.33 | 0.99 | -1.78 | 0.17 | -4.78 | [-15.17, 5.03] | 0.815 | 1.000 | 227 / 233.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 22 / 240m | period_a | 40 | -7.12 | -34.39 | 31.33 / 33.28 | 0.94 | 1.41 | -0.05 | -7.07 | [-20.58, 5.37] | 0.843 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 22 / 240m | period_b | 44 | -1.11 | -6.45 | 32.48 / 28.22 | 1.15 | -7.36 | 2.29 | -3.39 | [-16.59, 9.68] | 0.692 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 22 / 240m | full | 84 | -3.97 | -19.75 | 31.93 / 30.63 | 1.04 | -3.18 | 1.17 | -5.14 | [-14.71, 4.39] | 0.858 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 26 / 240m | period_a | 43 | -10.10 | -50.43 | 31.63 / 36.16 | 0.87 | 3.16 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX < 26 / 240m | period_b | 45 | -0.68 | -3.68 | 32.26 / 28.41 | 1.14 | -6.80 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX < 26 / 240m | full | 88 | -5.28 | -26.52 | 31.95 / 32.20 | 0.99 | -1.93 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX all / 240m | period_a | 45 | -7.18 | -35.18 | 39.94 / 36.51 | 1.09 | 0.54 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX all / 240m | period_b | 48 | -2.24 | -13.78 | 33.85 / 32.38 | 1.05 | -3.67 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX all / 240m | full | 93 | -4.63 | -24.14 | 36.80 / 34.38 | 1.07 | -1.63 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX < 18 / 240m | period_a | 80 | -1.52 | -6.91 | 32.11 / 29.52 | 1.09 | -0.49 | 0.22 | -1.75 | [-11.34, 8.00] | 0.652 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 18 / 240m | period_b | 99 | 2.79 | 18.00 | 31.07 / 24.67 | 1.26 | -0.24 | 0.20 | 2.58 | [-3.83, 9.43] | 0.288 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 18 / 240m | full | 179 | 0.86 | 6.87 | 31.53 / 26.83 | 1.18 | -0.35 | 0.21 | 0.65 | [-4.71, 5.97] | 0.436 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 22 / 240m | period_a | 105 | -4.63 | -24.39 | 33.53 / 32.83 | 1.02 | 2.33 | 0.17 | -4.79 | [-13.99, 4.23] | 0.863 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 22 / 240m | period_b | 116 | 4.12 | 27.67 | 33.86 / 26.45 | 1.28 | -0.66 | 0.52 | 3.60 | [-1.84, 10.12] | 0.201 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 22 / 240m | full | 221 | -0.04 | 2.94 | 33.70 / 29.48 | 1.14 | 0.76 | 0.35 | -0.39 | [-5.43, 4.67] | 0.589 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 26 / 240m | period_a | 111 | -0.57 | -2.08 | 39.11 / 33.39 | 1.17 | 3.41 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX < 26 / 240m | period_b | 123 | 7.93 | 52.98 | 38.08 / 26.72 | 1.43 | -4.79 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX < 26 / 240m | full | 234 | 3.90 | 26.86 | 38.57 / 29.88 | 1.29 | -0.90 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX all / 240m | period_a | 118 | 2.44 | 12.26 | 46.81 / 36.95 | 1.27 | -1.45 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX all / 240m | period_b | 125 | 7.29 | 48.90 | 38.25 / 27.48 | 1.39 | -4.20 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX all / 240m | full | 243 | 4.94 | 31.11 | 42.41 / 32.08 | 1.32 | -2.86 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX < 18 / 240m | period_a | 58 | 2.73 | 16.26 | 34.94 / 28.32 | 1.23 | -3.45 | 0.07 | 2.67 | [-7.77, 13.47] | 0.305 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 18 / 240m | period_b | 74 | 2.55 | 18.17 | 31.89 / 23.36 | 1.36 | 2.14 | -0.03 | 2.58 | [-3.81, 8.97] | 0.302 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 18 / 240m | full | 132 | 2.63 | 17.33 | 33.23 / 25.54 | 1.30 | -0.31 | 0.01 | 2.62 | [-3.09, 8.49] | 0.221 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 22 / 240m | period_a | 75 | -0.26 | -0.73 | 37.31 / 31.40 | 1.19 | -2.84 | 0.02 | -0.28 | [-11.00, 10.97] | 0.529 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 22 / 240m | period_b | 89 | 5.32 | 37.13 | 35.32 / 23.81 | 1.48 | 0.25 | 0.47 | 4.86 | [-0.79, 10.73] | 0.175 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 22 / 240m | full | 164 | 2.77 | 19.82 | 36.23 / 27.28 | 1.33 | -1.16 | 0.26 | 2.51 | [-3.57, 8.41] | 0.243 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 26 / 240m | period_a | 79 | 5.99 | 33.93 | 43.45 / 31.55 | 1.38 | -1.89 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX < 26 / 240m | period_b | 93 | 7.88 | 53.78 | 38.07 / 24.30 | 1.57 | -2.55 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX < 26 / 240m | full | 172 | 7.01 | 44.66 | 40.54 / 27.63 | 1.47 | -2.24 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX all / 240m | period_a | 85 | 9.98 | 52.78 | 53.93 / 36.29 | 1.49 | -8.49 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX all / 240m | period_b | 95 | 7.04 | 48.39 | 38.29 / 25.35 | 1.51 | -1.82 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX all / 240m | full | 180 | 8.43 | 50.47 | 45.68 / 30.52 | 1.50 | -4.97 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX < 18 / 240m | period_a | 37 | 3.25 | 17.70 | 35.26 / 28.75 | 1.23 | 0.63 | 0.01 | 3.24 | [-10.11, 15.20] | 0.313 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 18 / 240m | period_b | 52 | 4.54 | 31.44 | 34.00 / 23.99 | 1.42 | 2.64 | -0.06 | 4.60 | [-4.70, 13.96] | 0.212 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 18 / 240m | full | 89 | 4.00 | 25.73 | 34.53 / 25.97 | 1.33 | 1.80 | -0.03 | 4.04 | [-3.55, 11.42] | 0.197 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 22 / 240m | period_a | 46 | 0.68 | 3.50 | 37.14 / 32.00 | 1.16 | -2.38 | 0.19 | 0.49 | [-13.02, 12.72] | 0.483 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 22 / 240m | period_b | 65 | 7.98 | 55.06 | 38.06 / 24.49 | 1.55 | 0.06 | 0.37 | 7.61 | [-0.52, 15.90] | 0.092 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 22 / 240m | full | 111 | 4.95 | 33.69 | 37.68 / 27.60 | 1.36 | -0.95 | 0.29 | 4.66 | [-2.72, 11.75] | 0.151 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 26 / 240m | period_a | 48 | 6.45 | 35.51 | 44.04 / 31.50 | 1.40 | 3.52 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX < 26 / 240m | period_b | 68 | 10.86 | 73.71 | 41.40 / 25.00 | 1.66 | -3.19 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX < 26 / 240m | full | 116 | 9.04 | 57.90 | 42.50 / 27.69 | 1.53 | -0.41 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX all / 240m | period_a | 53 | 14.78 | 76.17 | 60.71 / 37.64 | 1.61 | -5.76 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX all / 240m | period_b | 70 | 9.64 | 65.83 | 41.61 / 26.41 | 1.58 | -2.18 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX all / 240m | full | 123 | 11.86 | 70.29 | 49.84 / 31.25 | 1.59 | -3.72 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX < 18 / EOD | period_a | 43 | 1.68 | 6.68 | 22.54 / 24.19 | 0.93 | 1.68 | -1.69 | 3.37 | [-3.32, 10.51] | 0.253 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 18 / EOD | period_b | 78 | 3.04 | 21.17 | 16.57 / 15.91 | 1.04 | 3.04 | -1.14 | 4.18 | [0.07, 8.15] | 0.050 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 18 / EOD | full | 121 | 2.56 | 16.02 | 18.69 / 18.85 | 0.99 | 2.56 | -1.34 | 3.89 | [0.33, 7.25] | 0.057 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 22 / EOD | period_a | 57 | 1.82 | 7.68 | 22.63 / 22.68 | 1.00 | 1.82 | -1.54 | 3.36 | [-2.69, 9.93] | 0.229 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 22 / EOD | period_b | 89 | 4.13 | 29.09 | 17.86 / 15.90 | 1.12 | 4.13 | -0.81 | 4.94 | [0.79, 8.89] | 0.034 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 22 / EOD | full | 146 | 3.23 | 20.73 | 19.72 / 18.55 | 1.06 | 3.23 | -1.09 | 4.32 | [0.74, 7.51] | 0.025 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 20 / VIX < 26 / EOD | period_a | 58 | 2.22 | 9.91 | 23.12 / 22.95 | 1.01 | 2.22 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX < 26 / EOD | period_b | 96 | 4.85 | 33.67 | 19.67 / 17.14 | 1.15 | 4.85 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX < 26 / EOD | full | 154 | 3.86 | 24.72 | 20.97 / 19.33 | 1.08 | 3.86 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX all / EOD | period_a | 64 | 6.31 | 30.44 | 34.77 / 30.06 | 1.16 | 6.31 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX all / EOD | period_b | 100 | 5.66 | 38.68 | 20.78 / 17.37 | 1.20 | 5.66 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 20 / VIX all / EOD | full | 164 | 5.91 | 35.47 | 26.24 / 22.32 | 1.18 | 5.91 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX < 18 / EOD | period_a | 32 | 1.12 | 2.35 | 20.99 / 24.95 | 0.84 | 1.12 | -1.75 | 2.86 | [-6.10, 11.17] | 0.340 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 25 / VIX < 18 / EOD | period_b | 61 | 2.71 | 19.57 | 16.53 / 15.68 | 1.05 | 2.71 | -1.22 | 3.93 | [-1.06, 8.65] | 0.089 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 25 / VIX < 18 / EOD | full | 93 | 2.16 | 13.65 | 18.07 / 18.87 | 0.96 | 2.16 | -1.40 | 3.56 | [-0.82, 7.91] | 0.114 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 25 / VIX < 22 / EOD | period_a | 42 | 2.82 | 12.79 | 21.58 / 22.64 | 0.95 | 2.82 | -1.57 | 4.39 | [-2.78, 11.79] | 0.207 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 25 / VIX < 22 / EOD | period_b | 69 | 3.25 | 23.89 | 17.53 / 16.03 | 1.09 | 3.25 | -0.93 | 4.18 | [-1.03, 8.95] | 0.085 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 25 / VIX < 22 / EOD | full | 111 | 3.09 | 19.69 | 19.06 / 18.53 | 1.03 | 3.09 | -1.17 | 4.25 | [0.16, 8.26] | 0.068 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 25 / VIX < 26 / EOD | period_a | 43 | 2.77 | 12.59 | 21.70 / 23.57 | 0.92 | 2.77 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX < 26 / EOD | period_b | 74 | 3.68 | 26.60 | 18.69 / 17.40 | 1.07 | 3.68 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX < 26 / EOD | full | 117 | 3.34 | 21.45 | 19.80 / 19.67 | 1.01 | 3.34 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX all / EOD | period_a | 48 | -1.24 | -8.76 | 28.35 / 33.20 | 0.85 | -1.24 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX all / EOD | period_b | 77 | 3.97 | 28.27 | 19.51 / 17.75 | 1.10 | 3.97 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 25 / VIX all / EOD | full | 125 | 1.97 | 14.05 | 22.91 / 23.69 | 0.97 | 1.97 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 30 / VIX < 18 / EOD | period_a | 26 | -2.32 | -16.17 | 18.10 / 24.50 | 0.74 | -2.32 | — | — | — | — | — | 239 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| breakout / ADX ≥ 30 / VIX < 18 / EOD | period_b | 47 | 3.53 | 25.55 | 16.65 / 16.11 | 1.03 | 3.53 | -1.13 | 4.66 | [-0.91, 10.17] | 0.092 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 30 / VIX < 18 / EOD | full | 73 | 1.44 | 10.69 | 17.17 / 19.10 | 0.90 | 1.44 | -1.39 | 2.83 | [-2.03, 7.42] | 0.195 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 30 / VIX < 22 / EOD | period_a | 34 | 1.12 | 3.99 | 19.78 / 22.07 | 0.90 | 1.12 | -1.58 | 2.70 | [-5.47, 11.19] | 0.338 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 30 / VIX < 22 / EOD | period_b | 54 | 3.91 | 28.79 | 16.78 / 15.93 | 1.05 | 3.91 | -0.77 | 4.68 | [-0.71, 10.07] | 0.089 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 30 / VIX < 22 / EOD | full | 88 | 2.84 | 19.21 | 17.94 / 18.30 | 0.98 | 2.84 | -1.08 | 3.92 | [-0.64, 8.23] | 0.116 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 30 / VIX < 26 / EOD | period_a | 34 | 1.12 | 3.99 | 19.78 / 22.07 | 0.90 | 1.12 | -1.58 | 2.70 | [-5.47, 11.19] | 0.338 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| breakout / ADX ≥ 30 / VIX < 26 / EOD | period_b | 59 | 4.22 | 30.62 | 18.12 / 17.59 | 1.03 | 4.22 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 30 / VIX < 26 / EOD | full | 93 | 3.09 | 20.88 | 18.73 / 19.22 | 0.97 | 3.09 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 30 / VIX all / EOD | period_a | 38 | -5.73 | -32.45 | 22.15 / 31.54 | 0.70 | -5.73 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 30 / VIX all / EOD | period_b | 61 | 4.23 | 30.50 | 18.71 / 18.08 | 1.03 | 4.23 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| breakout / ADX ≥ 30 / VIX all / EOD | full | 99 | 0.41 | 6.34 | 20.03 / 23.25 | 0.86 | 0.41 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX < 18 / EOD | period_a | 45 | 1.52 | 9.03 | 24.38 / 21.40 | 1.14 | 1.52 | -1.79 | 3.31 | [-4.91, 10.52] | 0.264 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 18 / EOD | period_b | 85 | -3.51 | -26.12 | 15.00 / 19.58 | 0.77 | -3.51 | -1.13 | -2.38 | [-9.14, 3.59] | 0.852 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 18 / EOD | full | 130 | -1.77 | -13.95 | 18.24 / 20.21 | 0.90 | -1.77 | -1.36 | -0.41 | [-5.45, 4.44] | 0.596 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 22 / EOD | period_a | 60 | 0.16 | 0.76 | 23.78 / 22.56 | 1.05 | 0.16 | -1.51 | 1.67 | [-6.33, 8.97] | 0.365 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 22 / EOD | period_b | 95 | -1.49 | -11.44 | 16.34 / 18.63 | 0.88 | -1.49 | -0.89 | -0.60 | [-6.40, 4.81] | 0.612 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 22 / EOD | full | 155 | -0.85 | -6.72 | 19.22 / 20.15 | 0.95 | -0.85 | -1.13 | 0.28 | [-4.51, 4.68] | 0.466 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 20 / VIX < 26 / EOD | period_a | 61 | 0.17 | 0.81 | 23.83 / 23.22 | 1.03 | 0.17 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX < 26 / EOD | period_b | 104 | -0.21 | -2.89 | 18.11 / 19.59 | 0.92 | -0.21 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX < 26 / EOD | full | 165 | -0.07 | -1.52 | 20.22 / 20.93 | 0.97 | -0.07 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX all / EOD | period_a | 69 | -16.52 | -82.58 | 28.15 / 47.80 | 0.59 | -16.52 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX all / EOD | period_b | 110 | 0.12 | -0.62 | 19.98 / 21.01 | 0.95 | 0.12 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 20 / VIX all / EOD | full | 179 | -6.29 | -32.22 | 23.13 / 31.34 | 0.74 | -6.29 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX < 18 / EOD | period_a | 32 | 5.89 | 32.49 | 24.27 / 20.19 | 1.20 | 5.89 | -1.85 | 7.74 | [-0.42, 16.01] | 0.108 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 25 / VIX < 18 / EOD | period_b | 66 | -1.34 | -11.16 | 15.73 / 18.66 | 0.84 | -1.34 | -1.17 | -0.16 | [-8.17, 6.58] | 0.522 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 25 / VIX < 18 / EOD | full | 98 | 1.02 | 3.10 | 18.52 / 19.16 | 0.97 | 1.02 | -1.40 | 2.42 | [-4.01, 7.61] | 0.199 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 25 / VIX < 22 / EOD | period_a | 45 | 2.49 | 12.86 | 23.51 / 22.55 | 1.04 | 2.49 | -1.47 | 3.95 | [-5.59, 12.58] | 0.223 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 25 / VIX < 22 / EOD | period_b | 73 | 0.62 | 3.09 | 17.19 / 17.64 | 0.97 | 0.62 | -1.00 | 1.61 | [-6.19, 7.84] | 0.301 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 25 / VIX < 22 / EOD | full | 118 | 1.33 | 6.81 | 19.60 / 19.51 | 1.00 | 1.33 | -1.17 | 2.51 | [-3.25, 7.54] | 0.189 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 25 / VIX < 26 / EOD | period_a | 46 | 2.45 | 12.66 | 23.58 / 23.42 | 1.01 | 2.45 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX < 26 / EOD | period_b | 79 | 1.27 | 7.59 | 18.25 / 18.53 | 0.98 | 1.27 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX < 26 / EOD | full | 125 | 1.70 | 9.46 | 20.21 / 20.33 | 0.99 | 1.70 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX all / EOD | period_a | 52 | -0.35 | -1.92 | 29.41 / 32.57 | 0.90 | -0.35 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX all / EOD | period_b | 83 | 1.36 | 8.19 | 20.55 / 19.97 | 1.03 | 1.36 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 25 / VIX all / EOD | full | 135 | 0.70 | 4.30 | 23.96 / 24.83 | 0.97 | 0.70 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 30 / VIX < 18 / EOD | period_a | 20 | 10.82 | 58.59 | 29.12 / 16.15 | 1.80 | 10.82 | — | — | — | — | — | 239 / 239.0 | INSUFFICIENT_SAMPLE / MATCHED |
| pullback / ADX ≥ 30 / VIX < 18 / EOD | period_b | 51 | -0.74 | -6.47 | 16.11 / 18.32 | 0.88 | -0.74 | -1.17 | 0.43 | [-7.82, 7.65] | 0.446 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 30 / VIX < 18 / EOD | full | 71 | 2.52 | 11.86 | 19.77 / 17.71 | 1.12 | 2.52 | -1.39 | 3.91 | [-3.46, 10.46] | 0.130 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 30 / VIX < 22 / EOD | period_a | 31 | 3.77 | 18.60 | 25.08 / 20.59 | 1.22 | 3.77 | -1.31 | 5.07 | [-8.17, 17.04] | 0.230 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 30 / VIX < 22 / EOD | period_b | 54 | 0.52 | 2.67 | 16.63 / 17.59 | 0.95 | 0.52 | -1.02 | 1.54 | [-6.68, 8.53] | 0.322 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 30 / VIX < 22 / EOD | full | 85 | 1.70 | 8.48 | 19.71 / 18.68 | 1.05 | 1.70 | -1.12 | 2.83 | [-3.79, 8.79] | 0.211 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 30 / VIX < 26 / EOD | period_a | 31 | 3.77 | 18.60 | 25.08 / 20.59 | 1.22 | 3.77 | -1.31 | 5.07 | [-8.17, 17.04] | 0.230 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| pullback / ADX ≥ 30 / VIX < 26 / EOD | period_b | 59 | 0.85 | 5.01 | 17.74 / 19.01 | 0.93 | 0.85 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 30 / VIX < 26 / EOD | full | 90 | 1.85 | 9.69 | 20.27 / 19.55 | 1.04 | 1.85 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 30 / VIX all / EOD | period_a | 34 | 3.00 | 14.63 | 30.90 / 23.45 | 1.32 | 3.00 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 30 / VIX all / EOD | period_b | 61 | 2.52 | 15.77 | 19.88 / 18.59 | 1.07 | 2.52 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| pullback / ADX ≥ 30 / VIX all / EOD | full | 95 | 2.69 | 15.36 | 23.82 / 20.33 | 1.17 | 2.69 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX < 18 / EOD | period_a | 138 | -4.07 | -23.57 | 29.19 / 33.19 | 0.88 | -2.11 | 0.01 | -4.08 | [-12.19, 3.61] | 0.852 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 18 / EOD | period_b | 121 | 1.33 | 10.00 | 25.10 / 23.18 | 1.08 | 0.31 | 0.03 | 1.30 | [-4.73, 7.68] | 0.352 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 18 / EOD | full | 259 | -1.55 | -7.88 | 27.28 / 28.51 | 0.96 | -0.98 | 0.02 | -1.56 | [-6.60, 3.84] | 0.720 | 1.000 | 227 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 22 / EOD | period_a | 180 | -1.43 | -8.42 | 31.89 / 33.75 | 0.94 | -1.08 | -0.14 | -1.29 | [-8.33, 5.10] | 0.648 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 22 / EOD | period_b | 158 | 0.10 | 0.45 | 29.12 / 28.32 | 1.03 | -1.61 | 0.77 | -0.67 | [-6.59, 5.25] | 0.603 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 22 / EOD | full | 338 | -0.71 | -4.28 | 30.60 / 31.21 | 0.98 | -1.33 | 0.29 | -1.00 | [-5.44, 3.43] | 0.678 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 20 / VIX < 26 / EOD | period_a | 195 | -1.75 | -10.02 | 33.87 / 36.22 | 0.94 | -1.32 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX < 26 / EOD | period_b | 170 | 1.40 | 9.02 | 30.30 / 28.69 | 1.06 | -0.41 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX < 26 / EOD | full | 365 | -0.28 | -1.15 | 32.20 / 32.71 | 0.98 | -0.90 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX all / EOD | period_a | 206 | -2.42 | -13.66 | 36.28 / 38.22 | 0.95 | -3.17 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX all / EOD | period_b | 176 | 0.42 | 2.44 | 30.95 / 30.62 | 1.01 | 1.20 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 20 / VIX all / EOD | full | 382 | -1.12 | -6.24 | 33.83 / 34.72 | 0.97 | -1.16 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX < 18 / EOD | period_a | 91 | -8.02 | -44.74 | 29.46 / 34.54 | 0.85 | -8.34 | 0.29 | -8.31 | [-18.58, 1.34] | 0.965 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 18 / EOD | period_b | 89 | 1.94 | 15.54 | 25.18 / 23.67 | 1.06 | -0.32 | 0.19 | 1.74 | [-5.00, 8.99] | 0.326 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 18 / EOD | full | 180 | -3.10 | -14.93 | 27.34 / 29.16 | 0.94 | -4.37 | 0.24 | -3.34 | [-9.61, 2.71] | 0.869 | 1.000 | 227 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 22 / EOD | period_a | 116 | -6.55 | -36.31 | 29.81 / 34.55 | 0.86 | -7.57 | 0.06 | -6.60 | [-15.96, 1.52] | 0.943 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 22 / EOD | period_b | 115 | 1.48 | 11.28 | 29.14 / 26.19 | 1.11 | -3.35 | 0.75 | 0.73 | [-5.59, 7.04] | 0.426 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 22 / EOD | full | 231 | -2.55 | -12.62 | 29.47 / 30.39 | 0.97 | -5.47 | 0.40 | -2.95 | [-8.46, 2.42] | 0.866 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 25 / VIX < 26 / EOD | period_a | 123 | -7.38 | -40.71 | 30.73 / 36.36 | 0.85 | -8.67 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX < 26 / EOD | period_b | 124 | 2.34 | 16.75 | 29.86 / 26.62 | 1.12 | -1.54 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX < 26 / EOD | full | 247 | -2.50 | -11.87 | 30.29 / 31.47 | 0.96 | -5.09 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX all / EOD | period_a | 132 | -5.75 | -32.31 | 34.62 / 37.27 | 0.93 | -8.76 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX all / EOD | period_b | 129 | 1.04 | 8.02 | 30.55 / 29.12 | 1.05 | 0.77 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 25 / VIX all / EOD | full | 261 | -2.39 | -12.37 | 32.61 / 33.24 | 0.98 | -4.05 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX < 18 / EOD | period_a | 59 | -5.86 | -27.84 | 26.86 / 30.80 | 0.87 | -1.57 | 0.23 | -6.09 | [-16.57, 2.96] | 0.865 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 18 / EOD | period_b | 58 | 4.44 | 30.85 | 25.85 / 21.49 | 1.20 | 1.89 | 0.42 | 4.02 | [-3.40, 11.40] | 0.179 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 18 / EOD | full | 117 | -0.75 | 1.25 | 26.36 / 26.18 | 1.01 | 0.15 | 0.32 | -1.08 | [-7.00, 4.96] | 0.629 | 1.000 | 227 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 22 / EOD | period_a | 77 | -3.43 | -15.51 | 28.92 / 30.91 | 0.94 | -1.43 | -0.02 | -3.41 | [-11.48, 4.70] | 0.756 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 22 / EOD | period_b | 75 | 1.94 | 12.67 | 29.90 / 25.60 | 1.17 | -4.52 | 1.41 | 0.53 | [-7.77, 8.99] | 0.463 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 22 / EOD | full | 152 | -0.78 | -1.60 | 29.40 / 28.29 | 1.04 | -2.95 | 0.68 | -1.46 | [-7.26, 4.14] | 0.679 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| sma_crossover / ADX ≥ 30 / VIX < 26 / EOD | period_a | 80 | -4.07 | -19.20 | 29.17 / 32.98 | 0.88 | -1.59 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX < 26 / EOD | period_b | 81 | 2.58 | 16.83 | 30.81 / 25.28 | 1.22 | -2.78 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX < 26 / EOD | full | 161 | -0.73 | -1.07 | 29.99 / 29.11 | 1.03 | -2.19 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX all / EOD | period_a | 84 | -2.54 | -11.57 | 33.10 / 34.02 | 0.97 | -3.96 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX all / EOD | period_b | 84 | 2.39 | 15.59 | 31.99 / 27.73 | 1.15 | -0.62 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| sma_crossover / ADX ≥ 30 / VIX all / EOD | full | 168 | -0.07 | 2.01 | 32.54 / 30.88 | 1.05 | -2.29 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX < 18 / EOD | period_a | 106 | -0.85 | -2.76 | 33.49 / 31.87 | 1.05 | 1.90 | 0.88 | -1.72 | [-10.85, 7.10] | 0.643 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 18 / EOD | period_b | 122 | 1.62 | 8.24 | 30.77 / 26.90 | 1.14 | 0.77 | 0.34 | 1.28 | [-5.41, 8.03] | 0.391 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 18 / EOD | full | 228 | 0.47 | 3.13 | 32.03 / 29.21 | 1.10 | 1.30 | 0.59 | -0.12 | [-5.47, 5.22] | 0.514 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 22 / EOD | period_a | 145 | -0.68 | -2.33 | 35.56 / 32.95 | 1.08 | 3.53 | 0.55 | -1.24 | [-9.61, 7.67] | 0.616 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 22 / EOD | period_b | 146 | 2.05 | 11.91 | 32.58 / 28.42 | 1.15 | 1.05 | 0.57 | 1.48 | [-4.14, 7.73] | 0.355 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 22 / EOD | full | 291 | 0.69 | 4.81 | 34.06 / 30.68 | 1.11 | 2.28 | 0.56 | 0.13 | [-5.05, 5.32] | 0.500 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 20 / VIX < 26 / EOD | period_a | 153 | 1.30 | 8.68 | 40.48 / 33.71 | 1.20 | 3.63 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX < 26 / EOD | period_b | 157 | 4.50 | 28.49 | 35.78 / 28.88 | 1.24 | -1.55 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX < 26 / EOD | full | 310 | 2.92 | 18.71 | 38.10 / 31.26 | 1.22 | 1.01 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX all / EOD | period_a | 161 | 0.30 | 2.63 | 46.39 / 39.16 | 1.18 | 2.04 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX all / EOD | period_b | 161 | 3.99 | 25.22 | 35.62 / 29.20 | 1.22 | -1.11 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 20 / VIX all / EOD | full | 322 | 2.14 | 13.92 | 41.01 / 34.18 | 1.20 | 0.46 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX < 18 / EOD | period_a | 87 | 1.37 | 9.61 | 32.61 / 30.38 | 1.07 | -2.29 | 0.77 | 0.60 | [-7.39, 8.96] | 0.439 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 18 / EOD | period_b | 105 | 0.85 | 4.21 | 28.07 / 25.23 | 1.11 | 3.11 | 0.09 | 0.75 | [-4.80, 6.29] | 0.438 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 18 / EOD | full | 192 | 1.08 | 6.65 | 30.13 / 27.57 | 1.09 | 0.66 | 0.40 | 0.68 | [-4.11, 5.82] | 0.413 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 22 / EOD | period_a | 114 | 2.71 | 16.62 | 35.77 / 31.55 | 1.13 | -1.85 | 0.55 | 2.16 | [-6.68, 11.90] | 0.334 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 22 / EOD | period_b | 127 | 2.32 | 14.65 | 30.44 / 25.68 | 1.19 | 2.21 | 0.46 | 1.86 | [-3.18, 7.07] | 0.318 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 22 / EOD | full | 241 | 2.51 | 15.58 | 32.96 / 28.46 | 1.16 | 0.29 | 0.50 | 2.00 | [-3.25, 7.25] | 0.268 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 25 / VIX < 26 / EOD | period_a | 120 | 5.54 | 32.47 | 41.06 / 32.14 | 1.28 | -1.88 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX < 26 / EOD | period_b | 132 | 3.92 | 25.11 | 32.53 / 25.96 | 1.25 | 0.44 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX < 26 / EOD | full | 252 | 4.69 | 28.62 | 36.59 / 28.90 | 1.27 | -0.66 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX all / EOD | period_a | 128 | 6.18 | 34.64 | 48.38 / 36.92 | 1.31 | -5.70 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX all / EOD | period_b | 136 | 3.32 | 21.34 | 32.44 / 26.43 | 1.23 | 0.91 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 25 / VIX all / EOD | full | 264 | 4.71 | 27.79 | 40.17 / 31.51 | 1.27 | -2.30 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX < 18 / EOD | period_a | 60 | 2.81 | 16.77 | 31.31 / 28.29 | 1.11 | 0.32 | 0.72 | 2.09 | [-6.89, 11.14] | 0.360 | 1.000 | 239 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 18 / EOD | period_b | 79 | 4.71 | 31.22 | 29.44 / 22.70 | 1.30 | -0.33 | 0.08 | 4.63 | [-1.98, 11.17] | 0.153 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 18 / EOD | full | 139 | 3.89 | 24.98 | 30.25 / 25.11 | 1.20 | -0.05 | 0.36 | 3.53 | [-1.84, 9.26] | 0.181 | 1.000 | 227 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 22 / EOD | period_a | 82 | 3.66 | 20.55 | 32.13 / 28.81 | 1.12 | -3.34 | 0.50 | 3.16 | [-5.90, 13.34] | 0.287 | 1.000 | 84 / 239.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 22 / EOD | period_b | 98 | 5.84 | 39.48 | 32.10 / 23.50 | 1.37 | -0.67 | 0.39 | 5.45 | [-0.18, 11.68] | 0.113 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 22 / EOD | full | 180 | 4.85 | 30.85 | 32.11 / 25.91 | 1.24 | -1.89 | 0.44 | 4.41 | [-1.09, 10.34] | 0.115 | 1.000 | 65 / 227.0 | EXPLORATORY / MATCHED |
| rsi_reversion / ADX ≥ 30 / VIX < 26 / EOD | period_a | 85 | 4.95 | 27.99 | 35.98 / 29.60 | 1.22 | -0.61 | — | — | — | — | — | 23 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX < 26 / EOD | period_b | 103 | 8.01 | 53.75 | 35.00 / 23.65 | 1.48 | -3.09 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX < 26 / EOD | full | 188 | 6.63 | 42.10 | 35.44 / 26.34 | 1.35 | -1.97 | — | — | — | — | — | 20 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX all / EOD | period_a | 93 | 7.16 | 38.27 | 46.15 / 35.12 | 1.31 | -3.20 | — | — | — | — | — | 20 / 239.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX all / EOD | period_b | 106 | 7.05 | 47.59 | 34.94 / 24.46 | 1.43 | -2.27 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
| rsi_reversion / ADX ≥ 30 / VIX all / EOD | full | 199 | 7.10 | 43.23 | 40.18 / 29.44 | 1.36 | -2.71 | — | — | — | — | — | 9 / 227.0 | EXPLORATORY / INSUFFICIENT_ALTERNATIVES |
