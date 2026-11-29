# October Ethereum pool persistence: registered secondary analyses (A1–A6)

Rules were registered before computation (`preregistration.md`, `analysis_plan.json`; SHA-256 in
`prereg_sha256.txt`, UTC 2026-11-26T05:20:51Z). Every number below is from `persistence_results.json`,
except the one line marked **not registered**. The unit is the **eligible direct Ethereum Uniswap V2/WETH
pool**, not the coin. "Quiet" means below $100/day on this one venue; it does not mean the coin stopped
trading. The primary result (`../october-duration/duration_summary.json`) is unchanged and still
reproduces: 24 eligible pools, 22 events, median 183 days (95% CI 98–223).

Checks: `test_october_persistence.py` (6 tests) and the 5 original tests pass, and
`audit_october_duration.py` still passes. The generalised endpoint equals the original `duration()` for all 91 pools.

## A1. Ambiguous days: all 10 excluded pools are resolved without imputation

Each pool was scored twice, with every ambiguous day counted as qualifying and then as not qualifying.
All **10** `unresolved_followup` pools gave identical outcomes both ways, so their ambiguous days never
affected the endpoint. Three of the ten had no confirmed spell by day 762.

| Set | Eligible | Events | Censored | Median days (95% CI) | No spell at day 762 |
|---|---:|---:|---:|---|---:|
| Primary | 24 | 22 | 2 | 183 (98–223) | 8.3% |
| Primary + 10 resolved (both bounds identical) | 34 | 29 | 5 | **204 (126–344)** | 14.7% |

The exclusion rule biased durations **downward**. The excluded pools were busier (median 2,216 swaps
vs 587) and longer-lived. The two capped histories are still missing (Phase 2, B1).

## A2. Thresholds of $95, $100 and $105 give the same answer

Classifying days by their stored point estimates gives 34 eligible pools, 29 events and a median of 204
days at all three thresholds. The CI is 126–344, except 124–344 at $105. Swap days within ±2% of the
threshold in eligible pools: 45 ($95), 73 ($100), 46 ($105).

## A3 and A6. Single-swap days matter for short spells, not for the 30-day median

| Rule | Spell | Eligible | Events | Median days (95% CI) | At risk d0/90/180/365/540/762 |
|---|---:|---:|---:|---|---|
| Primary | 14 | 24 | 23 | 114 (54–174) | 24/16/6/2/2/1 |
| Primary | 30 | 24 | 22 | 183 (98–223) | 24/19/13/5/2/2 |
| Primary | 60 | 24 | 22 | 274 (205–441) | 24/24/18/10/3/2 |
| ≥2 swaps | 14 | 22 | 21 | 69 (27–123) | 22/9/4/2/2/1 |
| ≥2 swaps | 30 | 22 | 20 | 183 (62–210) | 22/14/12/4/2/2 |
| ≥2 swaps | 60 | 22 | 20 | 240 (145–364) | 22/19/16/6/2/2 |

Two pools qualified in the entry week only on single-swap days. Two swaps do not establish two traders.
Figure: `km_spells_primary_vs_two_swaps.png`.

## A4. Returns are real but brief

All 22 pools with a first slowdown later had a ≥$100 day: median **16 days** after confirmation (IQR
7.75–46.5; range 2–350). **All 22** then confirmed another 30-day spell before the cutoff. The median gap
from the first return to that confirmation was **47 days (95% CI 32–61)**. Confirmation takes 30 quiet
days, so the next quiet run began a median of about 18 days after the return. At the cutoff, **19/24**
pools had been quiet for at least the last 30 days. Figure: `swimmer_daily_states.png`.

## A5. "Last trade" dates run past meaningful activity

- In the 24 eligible pools, the last swap of any size came a median of **67 days** after the last ≥$100
  day (range 0–444). The two dates coincided in only 3 pools.
- **MemeChain-style check** (no swap from Dec 16, 2024 to Jan 15, 2025; swaps only, one venue):
  - Among the 24 eligible pools, 1 was flagged, and it later had a ≥$100 day.
  - Among all 91 covered pools, 43 were flagged. Of these, 20 later had a swap and 10 later had a
    ≥$100 day (1 more had only an ambiguous day).
  - **Not registered** (split by prior activity): 33 of the 43 had no swaps at all from Oct 8 to Jan 15. Of the
    **10 flagged pools that had traded before Dec 16**, all 10 traded again later and **7** later had a
    ≥$100 day.

## What this supports, and what it does not

- **Supported:** among actively traded direct V2/WETH pools, quiet spells are common. Activity often
  returns, but briefly: every return was followed by another confirmed 30-day spell. An inactivity flag
  based on the last month of a three-month window misclassified pools that later traded again.
- **Revised:** the best estimate of the median time to a first confirmed 30-day spell is **204 days
  (126–344)** with the 10 resolved pools, versus 183 days (98–223) in the primary 24. The primary stays as
  reported; the larger set is a registered secondary analysis that removes a known downward bias.
- **Not supported:** coin lifetimes; any statement about other venues (V3, V4, other quote assets);
  "quiet is almost never permanent"; anything about the tail beyond day 762; and trader identity or intent.
