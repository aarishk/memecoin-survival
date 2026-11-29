# Study B — Phase 4: Post-spell return activity, daily active share, and non-eligible summary (registered before computation)

Approved by Aarish on Nov 26, 2026. Locked before any Phase 4 script or computation was run; SHA-256 and UTC timestamp are recorded in `prereg_sha256.txt` and precede every output file in this folder.

## Scope and frozen inputs (read-only)
- **Unit and venues:** Token across its direct Ethereum Uniswap V2/WETH and V3/WETH pools. Results are never coin lifetimes, and a quiet spell is never called "death".
- **Inputs (read-only; no network calls):**
  - `../october-duration/{design.json, duration_rows.json, noon_prices.json, logs/, hourly/}`
  - `../october-venues/{v2_logs/, v3_discovery/, v3_logs/, hourly/}`
  - `../october-expansion/{design.json, tokens/, hourly/}`
- **Output folder:** `../october-returns/` (new folder only; scripts refuse to overwrite existing files).
- **Population:** The 498 complete pooled Ethereum tokens (100 seed-984 + 398 seed-985). The 2 incomplete seed-985 tokens remain excluded and reported.
- **Ambiguous days (A1 bounds):** Every metric on the 198 primary eligible tokens (30-day spell, pooled) and the 300 non-eligible complete tokens is computed twice: **lower** (`ambiguous -> False`) and **upper** (`ambiguous -> True`). Both bounds are reported; nothing is imputed.
- **Reproducibility gate:** Before writing any Phase 4 output, the analysis script disables `price_chart`, sets `HOURLY_BUDGET = 0`, and asserts exact reproduction of the pooled Phase 3 primary 30-day summary (198 eligible, 155 events, 43 censored, median 259.0).

## Analyses (fixed rules)

### R1. Daily active share (days 1–762; n = 198 eligible tokens)
- Follow-up day `d` runs from day 1 (`2024-10-15` UTC) through day 762 (`2026-11-15` UTC).
- On day `d`, a token is in an **active 30-day state** if it had at least one qualifying day (≥$100 summed across Uniswap V2+V3 WETH venues) in `[max(1, d - 29), d]`.
- For every day `d = 1..762`, compute (under both lower and upper bounds):
  1. Share of the 198 eligible tokens in the active 30-day state.
  2. Share of the 198 eligible tokens with a qualifying day on day `d` itself (prevents the 30-day rolling window from exaggerating sparse returns).
- Report exact milestone values at days `30, 90, 180, 270, 365, 540, 730, 762` and save a figure (`daily_active_share.png`).

### R2. Post-first-spell return persistence (n = 155 with first spell; n = 152 returning)
For each eligible token with a first confirmed 30-day spell on day `c` and post-confirmation follow-up days `c+1 .. 762` (length `L = 762 - c`):
- **Post-confirmation qualifying days:** count of qualifying days in `c+1 .. 762`, and share `count / L`. Report median, IQR, min, max across the returning tokens (and bucket counts: `= 1`, `2–5`, `6–29`, `≥ 30` qualifying days).
- **Return episodes:** walking days `c+1 .. 762` starting in state `quiet`:
  - A qualifying day while in `quiet` starts a new episode (`ep_start = d`, `ep_qual_days = 1`, `streak = 0`).
  - While in an episode, each qualifying day resets `streak = 0` and increments `ep_qual_days`; each non-qualifying day increments `streak`.
  - When `streak == 30`, the episode ends as confirmed-quiet (active span before the 30-day quiet run = `d - 30 - ep_start + 1`, with `ep_qual_days` qualifying days) and state returns to `quiet`.
  - Any episode still open at day 762 ends as right-censored at cutoff (span `762 - ep_start + 1`, with `ep_qual_days`).
  - Report episode-count buckets (`1`, `2`, `3+`), median/IQR of qualifying days per episode (first episode and all episodes), and share of episodes with only 1 qualifying day.
- **Post-confirmation active-30-day share:** fraction of days in `c+1 .. 762` spent in the active 30-day state (median and IQR across returning tokens and across all 155 event tokens).

### R3. Single-trade concentration on return qualifying days (n = 152 returning tokens)
Using saved swap rows `(block, timestamp, tx, logIndex, wei)` with `int(wei) > 0` across Uniswap V2+V3 WETH venues per UTC day:
- For each qualifying day `d`, compute:
  - `n_swaps`: number of nonzero-WETH swaps on day `d`.
  - `top_swap_share`: `max(wei) / sum(wei)` on day `d`.
- Report pooled day-level summaries and per-token summaries (per-token mean, then median/IQR across tokens) under lower and upper bounds for:
  1. All post-confirmation qualifying days (`d > c`) among returning tokens.
  2. First return day `R` (one day per returning token).
  3. Within-sample benchmark: pre-spell qualifying days (`1 <= d < c`) among the 155 event tokens, and all follow-up qualifying days (`1 <= d <= 762`) among the 43 censored tokens (reported both combined and split).
- Metrics per group: share of days with `n_swaps == 1`, share with `n_swaps <= 2`, median/IQR of `n_swaps`, median/IQR of `top_swap_share`, and share of days with `top_swap_share >= 0.80`.
- Save a comparison figure (`return_blips_summary.png`).
- **Wording rule:** Report these as single-trade concentration; never claim trader identity, unique wallets, or wash trading.

### R4. What entry eligibility selected (n = 300 non-eligible complete tokens)
Partition the `498 - 198 = 300` complete tokens without a qualifying day in Oct 8–14, 2024 into four mutually exclusive categories (reporting lower and upper bounds for categories 3–4):
1. No V2 or V3 WETH pool discovered by cutoff.
2. At least one V2 or V3 WETH pool, but 0 swaps across Oct 8, 2024 – Nov 15, 2026.
3. At least one swap in window, but 0 qualifying (≥$100) follow-up days (days 1–762).
4. At least one qualifying (≥$100) follow-up day (also report median, IQR, and max qualifying-day count).

## Not allowed under this registration
- No Cox, AFT, Weibull, or predictive models; no reading Study A `features.parquet` or `labels.parquet`; no coin-lifetime claims; no calling quiet spells "death"; no new network calls; no changing rules after seeing results.
