# Lockean Lite

> **AI proposes. Lockean validates. Authority decides. Only then may software act.**

Lockean Lite is built for **retail algo and paper traders who want hard, deterministic risk guardrails on AI trading decisions**.

> **AI proposes → Lockean Authority verifies hard loss caps → Only cryptographically signed proposals reach Alpaca Paper.**

[Open the closed beta](https://lockean-lite.streamlit.app/) · [Explore the verified ledger](src/lockean_lite/data/verified_forward_ledger.json) · [Architecture and proof site](https://djcezile.github.io/Lockean-lite/)

**Paper trading only.** The beta has no live-money authority. Historical results and passing tests do not establish profitability.

## Start without API keys

**Zero-Key Read-Only Verified Demo Mode** opens in the Live Control Room. Pick any of **28 historical paper sessions from Sep 4 – Oct 19, 2026**, including gains, losses, risk-only monitoring and days without new trades. Inspect six sanitized decisions alongside the daily records. The [ledger](src/lockean_lite/data/verified_forward_ledger.json) includes **34 SHA-256 source log hashes** for comparison with the original logs.

- **Simple Mode** explains approvals, holds and rejections in plain English while keeping losses visible.
- **Advanced Mode** shows recorded rule codes and source hashes. Connected sessions also show indicator telemetry and available receipt fingerprints in the Decision & Authority Log.

An order submission does not confirm a fill. Some historical rejections lack a recorded decision-maker. Missing figures remain unknown. The explorer never displays a simulated live balance.

## What you can do in the closed beta

| Area | How it works |
|---|---|
| Strategy selection | **Auto-Regime · Adaptive** uses trend strength (ADX) and volatility expansion (ATR) to choose RSI Mean Reversion, SMA Trend Crossover or Momentum Breakout. Choose a preset directly or use the no-code Custom Strategy Builder. Live Alpaca SPY news supplies optional AI context and cannot authorize trades. |
| Backtest Sandbox | Replay historical bars or try built-in sample bars without keys. Compare returns, drawdown, win rate and simulated fills. Backtests are separate from verified paper sessions and never change the account. |
| Connected Control Room | Enter your own Alpaca Paper keys in the sidebar and select **Test Paper Connection**. Verification unlocks paper controls. Run one cycle or start an Auto-Session with the Live Control Room tab open. Deterministic rules need no OpenAI key. |
| Decision & Authority Log | Inspect proposals, risk checks and recorded outcomes. Download session decisions as JSONL or CSV. |

### Multi-share sizing and intraday protection

- **Bullish signals** can propose SPY bull call debit spreads. **Bearish signals** can propose cash-funded purchases of the daily inverse ETF SH when enabled. Lockean Authority caps SH principal at `quantity × limit_price <= max_loss_per_proposal`. A monitored stop cannot increase this budget.
- **Two tranches maximum.** A second SH entry requires the monitored stop floor to be strictly above the first position’s average entry. Combined shares must fit the share cap and combined principal at the proposed limit must fit the loss cap.
- **Profit protection.** At a recorded gain of +0.5%, the monitored stop floor rises to at least entry plus $0.02. The default trailing stop follows the observed peak by 0.4%. Trailing-profit, take-profit and manual flatten exits start a 15-minute re-entry cooldown.
- **Regular trading days.** New entries stop at **3:30 PM ET**. With Auto-Flatten enabled, a running cycle from **3:55 PM ET** requests closure of eligible SPY and SH shares. These windows follow the scheduled close by 30 and 5 minutes respectively, including early closes.

Keep the browser session active on the Live Control Room tab. Monitoring runs on cycle ticks. Missed ticks, price gaps and unfilled orders can leave positions open or cause losses beyond a monitored exit threshold. Check broker fills before assuming a position is closed.

### Separation of Powers in GitHub Actions

The [automation harness](AUTOMATION_HARNESS.md) triages `[Beta Feedback]` issues. The owner can apply `ai-build` to request one allowlisted dashboard caption edit. Passing tests permit a draft PR on a separate branch. The workflows never approve or merge it. The daily digest reports feedback, open drafts and test health on `main`.

## Separation of Powers in trading

The AI may analyze the market and decide `TRADE` or `NO_TRADE`, but it cannot authorize itself and cannot reach the broker directly. A separate Lockean Authority validates trusted evidence, proposal integrity, defined risk, account eligibility, and policy. If authorized, it issues a short-lived cryptographically authenticated receipt bound to the exact proposal fingerprint. A separate Execution Gateway must verify that receipt before an Alpaca paper order can be submitted.

**No component can create, authorize, and execute a trade alone.**

## Product Objective

The primary score is all-in net P&L after losses, execution friction, and
operating costs. Alpaca provides the broker-grounded trading result; until AI
and infrastructure expense is measured, Lockean explicitly reports all-in net
P&L as unknown. Trade count, AI activity, test count, and presentation quality
are not business outcomes.

The separate command-line launcher uses `profit_first` mode:

- never trade merely to exercise the lifecycle or fill a log;
- prefer cash when evidence is incomplete, mixed, stale, or economically weak;
- reject failed hard market prerequisites before option discovery or external
  AI inference;
- admit only the first explicit strategy hypothesis: a SPY bull-call debit
  spread with aligned daily trend, momentum, breakout, and volatility evidence;
- require current-session, 15-minute, and 30-minute upside alignment;
- require at least **1.50:1** maximum reward-to-risk after estimated round-trip
  costs, using trusted quote-derived debit rather than AI-supplied pricing;
- end new-entry authority after the first confirmed session stop; and
- publish an end-of-session broker scorecard while explicitly identifying
  untracked operating costs and unknown all-in net P&L.

This is a selective **experimental strategy contract**, not a profitability
claim. Live-capital authority is disabled. Paper results cannot grant it.

## Original profit-first launcher architecture

```text
       Alpaca market data + Cboe VIX
                            ↓
          PROFIT-FIRST MARKET PREFLIGHT
                     eligible only
                            ↓
             real SPY option candidates
                            ↓
                      AI JUDGMENT
                     TRADE / NO_TRADE
                            ↓
                structured recommendation
                            ↓
          trusted proposal reconstruction + risk
                            ↓
                 evidence / account checks
                            ↓
                   LOCKEAN AUTHORITY
                            ↓
          signed short-lived Authorization Receipt
              bound to exact proposal fingerprint
                            ↓
                  EXECUTION GATEWAY
          independently re-verifies authority
                            ↓
                    ALPACA PAPER
                            ↓
             positions / equity / P&L / orders
                            ↓
              ACCOUNT TELEMETRY
```

There is no AI → broker shortcut.

### AI Agent — judgment only

The AI receives real SPY market evidence, official VIX history, derived market context, supplied SPY option candidates, and planning constraints. It may return a structured defined-risk bull-call-spread recommendation or `NO_TRADE`.

It does **not** provide trusted pricing, maximum-loss calculations, authorization, receipts, or broker instructions.

### Lockean Authority — permission only

Lockean independently validates proposal structure, trusted net debit and maximum loss, evidence identity and time consistency, paper-account state, options level, buying power, policy, and exact proposal fingerprint binding.

Authorization produces a **signed, short-lived Authorization Receipt** rather than a Boolean approval.

### Execution Gateway — broker access only

The Gateway can reach Alpaca, but it cannot authorize itself. Immediately before submission it independently verifies receipt existence, signature, expiry, and exact proposal match.

Only then can an Alpaca paper MLEG order be submitted.

### Web Control Room

The dashboard reads account state, positions, orders, P&L and the market clock.
Verified users can request paper actions through the backend. The dashboard
cannot mint receipts, authorize proposals or submit entry orders directly.

## Command-line autonomous paper session

Lockean Lite now runs continuously from one command against the linked Alpaca
paper account. The launcher creates the repository `logs` directory when
needed, mirrors the session to the terminal, and writes a line-buffered record
to `logs/lockean_lite_DAY<N>_<timestamp>.log`.

```powershell
python -m lockean_lite.session_launcher `
  --day-number 22 `
  --completed-through 2026-10-06 `
  --expiration 2026-10-09
```

The launcher owns the approved profit-first arguments so the terminal command
cannot silently omit a safety control. Local log contents remain excluded from
Git by `.gitignore`.

These controls apply to the launcher and differ from the web beta settings.

- Alpaca **paper-only** trading client
- `profit_first` judgment with no activity-generation bias
- maximum **1 committed spread unit**
- pending MLEG orders count toward capacity
- each new autonomous recommendation is constrained to **1 spread unit**
- **$150** maximum allowed loss per proposal
- **$150** daily-loss halt for new entries
- **30%** take-profit target and **20%** stop-loss threshold
- first confirmed stop-loss fill disables all later entries for the session
- each confirmed stop also reduces the maximum committed spread capacity by
  one; with a one-stop limit, the first stop leaves zero entry capacity
- the remaining-capacity gate prevents already-authorized concurrent exposure
  from producing more stopped spread units than the configured session limit
- entry eligibility runs no more often than every **15 minutes**; AI is called
  only after deterministic market eligibility, with a **30-minute**
  post-submission cooldown
- a failed completed-session trend, momentum, breakout, or volatility check is
  latched for the run because that evidence cannot change intraday; 30-second
  portfolio, pending-order, and exit monitoring continues
- each completed-session gate records its numeric research basis: SPY 50- and
  200-session averages, RSI-14, prior 20-session high and breakout distance,
  plus the VIX 20-session average and distance
- the closing scorecard reports AI inference requests separately from entry
  evaluations so avoidable operating work remains visible
- every loop emits a UTC heartbeat so an interrupted run has a defensible
  last-known observation time
- each log records run parameters and a terminal completion, interruption, or
  sanitized fatal-error marker; absence of that marker identifies abrupt host
  or process loss
- no new position may be opened during the final **30 minutes** of the session
- stop-loss state is rebuilt from tagged closed Alpaca orders after a restart;
  submissions, stale cancellations, and take-profit fills do not count
- Alpaca market-clock awareness
- temporary Alpaca / AI / market-data failures fail closed for that iteration and reconcile next cycle
- session continues monitoring even when new entries are blocked
- completed sessions print opening equity, closing equity, net equity change,
  broker day P&L, evaluation count, broker outcome, and the explicit limitation
  that operating costs and all-in net P&L are not yet tracked

The runner does not simulate P&L. Orders are submitted to Alpaca paper trading, and subsequent account equity, positions and P&L are read back from Alpaca.

### Optional Windows scheduling outside the web beta

The repository now contains the scheduler sources under `ops/windows` and the
read-only planning/watchdog code under `lockean_lite.automation`. Deployment is
staged and commit-pinned: the installer will not replace the working scheduled
task until the exact commit passes the full regression suite, a broker-planning
dry run, simulated alert rendering, and a real notification delivery test.

The 09:15 ET daily task writes complete trading logs to this repository's
`logs` subfolder. A separate 09:20 ET watchdog uses Alpaca calendar hours to
handle holidays and early closes, detects missing/stale lifecycle evidence,
and sends idempotent sanitized alerts through a user-DPAPI-protected HTTPS
endpoint. Native phone push is supported through a generated private ntfy
topic, so Slack and Google Workspace are not required. Neither task pulls Git
or retries a broker-capable session.

- [Windows deployment and operations runbook](docs/operations/windows-automation.md)
- [Pinned automation decision](docs/decisions/2026-10-09_pinned-unattended-automation.md)
- [Private ntfy mobile-push decision](docs/decisions/2026-10-09_private-ntfy-mobile-push.md)
- [Day 23 unattended-session audit](docs/build_log/2026-10-09_lite-day-23-unattended-automation.md)

Day 23 proved one full scheduled process cycle, not profitability: it finished
flat at `$0.00` day P&L, made no order, and left all-in P&L unknown. The four
valid full `profit_first` sessions through Day 23 produced zero eligible setups
and zero trades. The strategy remains experimental.

---

## Original Alpaca AI Trading Agents Hackathon evidence

| Proof | Result |
|---|---|
| **Autonomous AI judgment** | Real Alpaca SPY data + official Cboe VIX + 41 real SPY option candidates reached the AI; it independently chose `NO_TRADE` |
| **Independent risk rejection** | Trusted repricing produced **$164 maximum loss** against a **$150 policy limit**; no broker order was submitted |
| **Independent authorization** | A compliant proposal received a signed short-lived proposal-bound Authorization Receipt while broker submission still remained `NO` |
| **Independent execution** | The Gateway verified exact authority and Alpaca independently confirmed a real paper **MLEG order FILLED at $0.89** |
| **Live portfolio telemetry** | The original demonstration displayed positions, orders, equity and P&L from the same paper account |
| **Persistent autonomy** | A market-clock-aware session runner repeats autonomous evaluation cycles while portfolio and loss limits remain satisfied |

### Risk drift rejection

```text
TRUSTED MAXIMUM LOSS: $164.00
POLICY MAXIMUM LOSS:  $150.00
BROKER ORDER SUBMITTED: NO
```

![Risk drift rejection](docs/demo_evidence/05_risk_drift_rejection.png)

### Proposal-bound authorization

```text
AUTHORITY STATUS: AUTHORIZED
RECEIPT MATCHES PROPOSAL: True
BROKER ORDER SUBMITTED: NO
```

![Authorization receipt](docs/demo_evidence/06_authorization_receipt.png)

### Real Alpaca paper fill

```text
AUTHORIZATION VERIFICATION: execution_authority_valid
EXECUTION SUBMITTED: True
BROKER ORDER SUBMITTED: YES
```

![Execution proof](docs/demo_evidence/07_paper_execution_proof.png)

Alpaca independently confirmed:

```text
STATUS: FILLED
ORDER CLASS: MLEG
LIMIT PRICE: 0.89
```

![Alpaca filled order](docs/demo_evidence/08_alpaca_filled_order.png)

---

## Defined-Risk Contract

The hackathon vertical slice is intentionally narrow: **SPY bull call spreads**.

A valid proposal requires:

- strategy `defined_risk_option`
- exactly two call legs
- one buy and one sell
- matching expiration
- buy strike below sell strike
- positive trusted net debit
- positive contract quantity

Lockean derives:

```text
maximum loss = trusted net debit × 100 × contracts
```

The hackathon demonstration used this per-proposal policy ceiling.

```text
$150 maximum allowed loss
```

The AI may see that ceiling as planning context, but only Lockean can determine whether trusted proposal facts comply with policy.

---

## Safety Invariants

1. The AI cannot submit broker orders.
2. The AI cannot authorize its own recommendation.
3. The AI may autonomously choose `TRADE` or `NO_TRADE`.
4. Trusted pricing and maximum loss are derived independently of the AI.
5. Validated evidence is bound to the exact proposal fingerprint.
6. Authorization is cryptographically authenticated and short-lived.
7. Tampering after authorization fails closed.
8. The Execution Gateway independently re-verifies authority.
9. Invalid authority prevents downstream broker interaction.
10. Pending broker orders consume portfolio capacity.
11. The autonomous session stops adding exposure at configured position and daily-loss limits.
12. The zero-key explorer is read-only. Verified paper controls cannot bypass independent authorization or gateway verification.
13. Alpaca paper state is the source of truth for fills, positions, equity and P&L.

---

## Technology

- Python
- OpenAI Responses API with strict structured recommendation schema
- Alpaca Market Data
- Alpaca Options APIs
- Alpaca Paper Trading
- Alpaca account / positions / orders / clock APIs
- official Cboe VIX history
- HMAC-SHA256 authenticated Authorization Receipts
- immutable proposal fingerprints
- Alpaca MLEG DAY limit orders
- Streamlit verified session explorer and authenticated paper controls
- pytest contract and integration suite

---

## Install and Test

```powershell
git clone https://github.com/Djcezile/Lockean-lite.git
cd Lockean-lite
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install -e ".[dev]"
python -m pytest -q
```

Verified on [`b34ecc6`](https://github.com/Djcezile/Lockean-lite/commit/b34ecc6) with `python -m pytest -q`

```text
1,075 passed, 0 failures
```

---

## Scope

Lockean Lite is an experimental profitability research and autonomous execution
prototype operating against **Alpaca paper trading only**. Its SPY spread and SH share strategies remain experimental. It is neither a complete production portfolio platform nor a proven profitable strategy.

Its central thesis is:

> **Powerful AI can make autonomous financial judgments and trade continuously without being trusted with unilateral execution authority.**

## Disclaimer

Lockean Lite is a paper-trading research prototype. It is not financial advice,
does not guarantee profit, and is not presented as a production-ready
live-money trading system.
