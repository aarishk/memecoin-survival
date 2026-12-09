# Phase 4: Post-spell return activity, daily active share, and non-eligible summary

Rules were locked before computation (`preregistration.md`; SHA-256 and UTC `2026-11-26T19:43:45Z` in
`prereg_sha256.txt`). Every number below is from `returns_results.json` and `daily_active_share.csv`,
computed completely offline (`price_chart` disabled, `HOURLY_BUDGET = 0`) from the frozen Run 1 and
Phases 2–3 swap logs and price caches.

- **Unit and venues:** Token across its direct Ethereum Uniswap V2/WETH and V3/WETH pools (498 complete
  tokens; the 2 V3-capped Phase 3 tokens remain excluded). Results are never coin lifetimes, and a quiet
  spell is never called "death".
- **Reproducibility gate:** Passed before Phase 4 outputs were written (198 eligible, 155 events, 43
  censored, median 259.0 days, 0 unresolved on the primary 30-day spell).
- **Ambiguous days (A1 bounds):** Every metric was computed under both lower (`ambiguous -> False`) and
  upper (`ambiguous -> True`) bounds. Bounds agree closely throughout; both are reported where they differ.

## R1. Daily active share (days 1–762; n = 198 eligible tokens)

| Day | Date (UTC) | Active 30-day state (lower–upper) | Qualifying (≥$100) on that single day (lower–upper) |
|---:|---|---:|---:|
| 30 | 2024-11-13 | 97.5% (193/198) | 63.6% (126/198) |
| 90 | 2025-01-12 | 92.4% (183/198) | 46.0% (91/198) |
| 180 | 2025-04-12 | 71.7% (142/198) | 31.3%–31.8% (62–63/198) |
| 270 | 2025-07-11 | 71.7% (142/198) | 34.8% (69/198) |
| 365 | 2025-10-14 | 67.2% (133/198) | 26.8% (53/198) |
| 540 | 2026-04-07 | 48.0% (95/198) | 15.2% (30/198) |
| 730 | 2026-10-14 | 51.5%–52.0% (102–103/198) | 15.2% (30/198) |
| 762 | 2026-11-15 | 45.5% (90/198) | 14.1% (28/198) |

At the two-year cutoff (day 762), **45.5%** (90/198) of eligible tokens had traded ≥$100 at least once in
the prior 30 days, while **14.1%** (28/198) reached ≥$100 on day 762 itself. Figure: `daily_active_share.png`.

## R2. Post-first-spell return persistence (n = 155 events; n = 152 returning)

Among the 155 tokens that confirmed a first 30-day quiet spell, **3** never had another ≥$100 day before
cutoff and **152** did (identical under lower and upper bounds):

- **Post-confirmation qualifying days (`c+1 .. 762`):** median **16** days (IQR **6–32**, range **1–230**).
  - Exactly 1 qualifying day: **10** tokens (6.6% of returning).
  - 2–5 qualifying days: **21** tokens (13.8%).
  - 6–29 qualifying days: **80** tokens (52.6%).
  - ≥30 qualifying days: **41** tokens (27.0%).
- **Sparsity vs. rolling active window:** Returning tokens reached ≥$100 on a median of just **3.4%–3.5%**
  of their post-confirmation days (IQR **1.2%–8.0%**), even though the 30-day rolling active window classified
  them as active on a median of **45.9%–46.3%** of post-confirmation days (IQR **23.1%–71.2%**; **45.7%–45.8%**
  across all 155 event tokens).
- **Return episodes:** Across the 152 returning tokens there were **573–574** return episodes in total, a
  median of **4** episodes per token (IQR **2–5**, max **9**): **29** tokens had 1 episode, **14** had 2,
  and **109** had 3 or more.
  - Median qualifying days per episode: **2** across all episodes (IQR **1–6**; **36.3%–36.6%** of all
    episodes had only 1 qualifying day before going quiet for 30 days again) and **3–3.5** in the first
    return episode (IQR **1–9**; **28.3%–28.9%** had only 1 qualifying day).

## R3. Single-trade concentration on return qualifying days vs. within-sample benchmarks

Using nonzero-WETH swaps across Uniswap V2+V3 WETH venues per UTC day (pooled across qualifying days;
lower–upper bounds):

| Qualifying-day group | Days | Tokens | Exactly 1 swap | ≤2 swaps | Median swaps (IQR) | Median top-swap share (IQR) | Top swap ≥80% of daily WETH |
|---|---:|---:|---:|---:|---|---|---:|
| **First return day `R`** | 152 | 152 | **38.2%** | **59.2%** | 2 (1–3) | **89.9%** (50%–100%) | **54.6%** |
| **All post-spell qualifying days (`d > c`)** | 3,625–3,640 | 152 | **30.8%–31.0%** | **50.2%–50.3%** | 2 (1–6) | **72.3%–72.5%** (40%–100%) | **45.8%–46.0%** |
| Benchmark: pre-spell (`1 ≤ d < c`, event tokens) | 15,049–15,079 | 150 | 13.4%–13.5% | 27.9%–28.0% | 5 (2–12) | 50.0% (27%–84%) | 27.2% |
| Benchmark: no-spell (43 censored tokens) | 25,640–25,651 | 43 | 2.8% | 7.1% | 17 (7–59) | 29.5% (14%–53%) | 11.0% |
| Benchmark: combined pre-spell + censored | 40,689–40,730 | 193 | 6.7% | 14.8%–14.9% | 10 (4–38) | 36.3% (17%–64%) | 17.0% |

Per-token averages show the same pattern: across the 152 returning tokens, the median token had **32.7%–33.0%**
of its post-spell qualifying days from a single swap (IQR **18.4%–50.0%**) and a mean top-swap share of
**71.1%** (IQR **63.0%–81.1%**), versus **19.9%** single-swap days pre-spell (event tokens) and **1.2%**
among tokens that never had a 30-day spell. Figure: `return_blips_summary.png`.

## R4. What entry eligibility selected (n = 300 non-eligible complete tokens)

Mutually exclusive partition of the 300 complete tokens without a ≥$100 day in Oct 8–14, 2024:
- **No V2 or V3 WETH pool discovered by cutoff:** **13** (4.3%)
- **Pool discovered, 0 swaps in Oct 8, 2024 – Nov 15, 2026:** **88** (29.3%)
- **≥1 swap in window, 0 qualifying (≥$100) follow-up days:** **73–74** (24.3%–24.7%)
- **≥1 qualifying (≥$100) follow-up day:** **125–126** (41.7%–42.0%), with a median of **7** qualifying
  days across the 762-day follow-up (IQR **2.25–14** upper / **3–14** lower; max **87**).

## What this supports, and what it does not

- **Supported:** Post-spell comebacks across Uniswap V2+V3 WETH venues are recurring rather than isolated
  one-day events (median 16 post-spell ≥$100 days across 4 episodes per returning token), **but** they are
  sparse (median 3.4%–3.5% of post-confirmation days) and heavily concentrated in single trades: **38.2%**
  of first return days and **30.8%–31.0%** of all post-spell qualifying days consist of a single swap,
  versus **13.4%–13.5%** pre-spell and **2.8%** in tokens that never confirmed a 30-day spell. Likewise,
  lacking an entry-week ≥$100 day does not imply zero later activity (41.7%–42.0% of the 300 non-eligible
  tokens later had a ≥$100 day, though sparsely).
- **Not supported:** Single-trade concentration does **not** establish trader identity, unique wallet counts,
  bot activity, or wash trading. Results cover Uniswap V2+V3 WETH venues only through Nov 15, 2026, not
  coin lifetimes or other exchanges/chains.
