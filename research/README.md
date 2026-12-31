# Offline profitability study

Run from the repository root with the project's Python dependencies installed.

```sh
python -m research.run_study
python -m research.run_study --crossing 1 --partial-probability .40 --capital 25000 --output-dir ../profitability-stress
```

The default run generates fictional SPY sessions and option snapshots. It writes Markdown and JSON to `research/reports/`. Identical reruns give the same bytes. Use a fresh output directory when you change the settings. The generated weekdays are test fixtures and can include exchange holidays. The shipped daily dashboard sample cannot support this intraday study.

## Separately approved local inputs

Use date-sliced files from an independently approved offline source. This runner does not fetch market data, open a brokerage client, scan the repository for journals, or open the mixed `data/session_journal.jsonl`. Have the data custodian create any approved journal slices without exposing protected records to this runner. The manifest and all session and journal timestamps must be earlier than October 20, 2026 in New York. The manifest digest confirms the expected metadata bytes and does not authenticate the underlying licensing, provenance, or fills.

```sh
python -m research.run_study --manifest ../approved/study_manifest.json --manifest-sha256 <independently-approved-sha256> --output-dir ../private-study-output
```

Use a `study_manifest.json` with schema `lockean.offline.manifest.v1`, scope `pre-rnd-offline`, and a chronological `sessions` list. Each record has `date`, `file` with the name `YYYY-MM-DD.json`, and `sha256`. For a separate journal slice, include `journal` with `file` set to `YYYY-MM-DD.journal.jsonl` and its `sha256`. Journal slices use the existing event schema. Include only approved slices and keep the generated reports private.

Each session file uses schema `lockean.offline.session.v1` and contains `symbol` set to `SPY`, `date`, `open_at`, `close_at`, and `bars`. Supply the recorded regular-hours calendar, including early closes. Every bar has `start`, `end`, `available_at`, `open`, `high`, `low`, `close`, and `volume`. Supply contiguous one- to five-minute bars and timezone offsets. Availability must be at the recorded bar end. End-of-session-only or revised data cannot be represented as earlier observations.

Every bar can carry a `quotes` array with `contract`, `kind` (call or put), `expiration`, `strike`, `bid`, `ask`, signed `delta`, `size` (the smaller available quoted size on the two sides), and `available_at`. Supply a point-in-time snapshot fresh within one minute. Both legs must have a quote first available after the order was decided. The model waits for a fresh exit quote within the session. A selected contract must remain observable through the modeled holding period. If you omit all quotes, the study runs with explicitly labeled modeled options. A missing holding quote stops the study so it cannot conceal a loss.

## Reading the comparison

The existing deterministic strategies receive only completed intraday bars. Candidate variants are chosen using costed IS results before each OOS window. Use `--rolling` for fixed-size training windows or the default anchored design. The default half-width charge crosses from midpoint to the quoted bid or ask on each leg. A full-width charge adds a conservative stress. Broker, exchange, and sell-side regulatory fees are scenarios per contract per leg. The passive model posts inside in one-cent increments, uses a one-observation window, and applies a deterministic lottery after the quote qualifies. Its partial-fill probability is conditional on eligibility. The model charges passive buys when the option moves down and passive sales when it moves up, on the modeled passive quantity only. Any unfilled exit instead crosses the quoted side.

The two execution scenarios can produce different exits or numbers of trades. Use the matched-trade friction diagnostic to compare the same observations. The geometry and direction diagnostics use a fixed time horizon after entry. Peak and dip use the observed midpoint path while in the trade, so intrabar extremes can be missed. Equity and drawdown use the modeled liquidation path. Training metrics pool repeated observations in overlapping windows. OOS sessions are counted once. The SPY comparator holds from the first OOS observation through the last OOS close.

The acceptance screen reports numerical failures separately from research approval. A numerical pass carries no authority for promotion. Actual queue priority, partial fills, data availability, execution costs, and option profitability remain unverified. No experiment changes the paper app, its approval rules, or its execution path.

## Stage 1 matched-entry exits

Run `python -m research.run_study --matched-exit-study`. This mode accepts only generated synthetic fixtures and writes `matched_exit_study.md` and `matched_exit_study.json`. It never reads a manifest, journal, or broker connection. The original profitability reports stay byte-for-byte intact.

The same entry universe feeds all 12 exit policies. Each existing strategy family contributes one fixed variant. Both directions must qualify on the same entry observation, so the seed-42 control flips direction without dropping opportunities. The study uses one contract and modeled crossing for every entry, including the single-leg template. It does not reuse the previous passive-fill experiment's entry lottery. The entry and exit quote times must be strictly later than their respective decision times.

Track 1 measures every counterfactual through the same 15:55 ET comparison horizon. Track 2 accepts one open position at a time, keeps the day's realized cash, and records each concurrency or capital skip. The OOS JSON skip ranges include the start and exclude the end in the common zero-based OOS entry list. Fold reports start each portfolio with the configured capital. Pooled OOS metrics carry capital across the distinct test sessions.

The policy grid stays fixed even if traditional-run holding or passive options are passed to the CLI. ATR uses the mean true range through the 14th observation and Wilder smoothing thereafter. The ATR policies scale return thresholds by this entry-time ATR divided by vertical strike width. Single-leg thresholds use its entry bid-ask width, with a one-cent floor. No synthetic comparison authorizes paper or live promotion.


## B11 edge discovery sweep

Run the synthetic qualification with python -m research.edge_discovery_sweep. It writes b11_edge_sweep_summary.md and b11_edge_sweep_summary.json under research/reports. Repeated runs require a fresh --output-dir.

For historical exploration, supply --manifest and --manifest-sha256 using the existing pre-R&D input contract, plus --vix and --vix-sha256 from a separate approval. The approved VIX file must be named pre-rnd-vix.json, with schema lockean.offline.vix-closes.v1 and a closes array of chronological objects with date and close fields. Only a prior dated close within seven calendar days is used. The command reads no journals and makes no network requests.

SMA50/200, RSI-14 and Wilder-style ADX use completed intraday bars. VWAP resets daily. The 1, 3 and 7 calendar-day expirations are theoretical; contract listings and executable option quotes are outside this model. The sweep uses theoretical $2 spreads because a wider near-the-money spread can exceed the $150 premium cap even at one contract. The entry and exit model uses the next completed bar and charges spread crossing and fees on every closed trade. Both sizing modes share the study's two-stop and daily-loss halts. Drawdown includes intratrade liquidation marks after costs. Annualized Sharpe uses daily returns.

Treat the ranking as exploratory. Below 30 trades the report flags insufficient sample, and even positive results above that threshold require separate out-of-sample confirmation.

The historical CLI also accepts the Founder-approved flat SPY 1Min bars and VIX records wrappers by digest. The adapter interprets SPY timestamps as minute starts and uses the minute end for availability. It omits sessions with missing minutes or without a prior VIX close and exposes each exclusion in the reports. Option prices remain theoretical even with historical SPY and VIX inputs.

The flat wrapper does not attest to early-closing schedules. Only contiguous full 09:30–16:00 ET sessions are evaluated. A VIX close from this wrapper is eligible only when its date appears in the approved SPY input, even if that SPY session was incomplete.


## B12 structural edge and benchmarks

Run python -m research.b12_structural_edge_sweep --manifest <approved study_manifest.json> --vix <approved pre-rnd-vix.json>. The CLI pins the two Founder-approved digests from this assignment. It reads only those files and writes the two B12 scorecards to research/reports. To regenerate without overwriting an existing scorecard, use --output-dir with a fresh directory.

B12 evaluates 576 combinations on completed 15-minute bars made from approved one-minute inputs. A prior-session 20/50-day SMA trend, intraday SMA50/200 and VWAP alignment, ADX, prior VIX and breakout/pullback confirmation define selectivity. The signal fixes theoretical strike and expiry. A next-bar quote determines fill and affordability. Marketable/optimistic fills are assumed for all submitted model-eligible quotes. Passive midpoint orders may miss a rising quote, receive higher fill odds on adverse moves, and pay their posted limit without modeled price improvement. The scorecard distinguishes modeled quote fill rate from completed trades. Both sizing modes retain the $150 premium cap and common protection limits. TP is 35%, SL is 25%, and planned 1- or 3-session exits occur by 15:45 ET. Positions may not carry through an excluded incomplete session or across the A/B boundary.

Period A selects the best two distinct configurations per execution regime, preferring at least 30 trades and ranking by net expectancy. Period B evaluates those frozen selections. For each selected configuration and period, 999 deterministic trials sample from positions matching date, direction, exact duration, sizing eligibility and contract count within nonoverlapping windows. They rerun the original entry and exit model, and condition on fills and the observed position's available risk budget. Singleton slots retain the original trade. This is a conditional timing test. A simple one-hour momentum baseline uses the same structure, execution and protection rules, with a paired five-session block bootstrap. Adjusted Period B p-values account for both benchmark comparisons across the selected configurations. A/B start flat with separate $10,000 accounts; full-window drawdown uses their stitched chronological P&L path.


## B13.1 underlying signal qualification

Run python -m research.b13_1_underlying_signal_qualification --manifest <approved study_manifest.json> --vix <approved pre-rnd-vix.json>. It independently verifies both pinned digests before parsing and uses the same admitted full sessions as B12. Output files are b13_1_underlying_signal_summary.md and b13_1_underlying_signal_summary.json. A fresh --output-dir is required to reproduce an existing run.

All observations are in-sample exploratory evidence. They use the completed 15-minute signal close as a reference and subsequent one-minute highs, lows and closes for fixed-horizon outcomes. Regular horizons end by 16:00 ET; the EOD horizon ends at 15:45 ET and requires 30 minutes remaining. Excursions exclude the signal bar. The MFE/MAE ratio is the ratio of mean nonnegative excursions. SMA uses 5/20 completed 15-minute closes, RSI14 enters on first crossing of 30/70, and breakout/pullback reuse B12 confluence. Day schedules allow one position at a time.

The 1,000 matched-random trials derange whole schedules across distinct dates within the same period and VIX bucket. This preserves exact entry time within the requested 30-minute bucket, side, holding time and non-overlap. Every measured trade needs at least 25 alternative dates for an inferential comparison in its configuration-period. A thin stratum leaves the descriptive result visible and the matched inference unavailable. The same-clock momentum comparator uses the preceding 15-minute sign, with ties long. Five-session paired circular block bootstrap intervals use the original dates, independently within each period. The excess point estimate uses the exact marginal matched mean; the one-sided Monte Carlo p-value uses the 1,000 non-overlapping assignments. BH covers all 720 registered configuration-period comparisons, with unavailable tests at p=1. PASS requires at least 30 trades, the matching floor, positive excess and q < 0.10 in both periods. The protected future window is outside this decision.
