# Phase 3: Ethereum expansion (400 tokens, seed 985), alone and pooled with seed 984

The rules were locked before the sample was drawn (`preregistration.md`; SHA-256 and UTC 2026-11-26T05:50:42Z in
`prereg_sha256.txt`). Every number below is from `expansion_results.json`, `collect_stdout.log` and
`analysis_stdout.log`. The unit is the **token across its Uniswap V2+V3 WETH pools**, not the coin. "Quiet" means
below $100/day on those venues only.

## Collection and checks
- The frame rebuild reproduced the frozen seed-984 sample exactly before the 400 tokens were drawn from the
  1,881 unused ones.
- **9,251 Etherscan calls** (budget 10,000), with no rate-limit, billing or API errors. 414 new DefiLlama hourly
  prices (budget 1,500).
- **398/400 tokens are complete.** The other 2 each have a V3 pool at its 300-call cap. They are reported, not
  analysed.
- Run on the seed-984 subset, the same pipeline reproduced Phase 2 exactly (37 eligible, 31 events,
  median 207 days; V2-only 36/30/206). No token was left unresolved by the A1 bounds rule.

## Time to first confirmed quiet spell

| Sample | Spell | Eligible | Events | Censored | Median days (95% CI) | No spell at day 762 |
|---|---:|---:|---:|---:|---|---:|
| Phase 3 alone (398) | 30 | 161 | 124 | 37 | 337 (192–428) | 23.0% |
| **Pooled (498)** | **30** | **198** | **155** | **43** | **259 (193–392)** | **21.7%** |
| Pooled | 14 | 197 | 170 | 27 | 160 (125–179) | 13.7% |
| Pooled | 60 | 197 | 134 | 63 | 468 (415–514) | 32.0% |

- Pooled 30-day numbers at risk on days 0/90/180/365/540/762: **198/167/125/90/55/43**.
- **Read the median with care.** The pooled 30-day curve stays close to 50% from about day 200 to day 350
  (figure). That is why the median varies between samples (seed 984: 207; seed 985: 337) while the curves
  overlap and every CI overlaps. The numbers at risk are the more stable summary: about 63% of eligible tokens
  had no confirmed spell by day 180, and about 45% by day 365.

## Secondary analyses (pooled; ambiguous days by the bounds rule)
- **Thresholds:** the median is 270 days at $95, 259 at $100 and 262 at $105, and the CIs nearly coincide.
- **At least 2 swaps:** 183 eligible tokens. 30-day median 244 (184–383); 14-day 150; 60-day 415.
  Single-swap days matter modestly.
- **V2 only vs V2+V3:**
  - 193 eligible with V2 only; median 259 (193–383).
  - Adding V3 made 5 more tokens eligible and gave 4 tokens a later first spell. 189 were identical.
  - 124/498 tokens have a V3 WETH pool, but V3 carries none of the volume for 327 of the 397 tokens with
    swaps, and over half for only 12.
- **Recurrence:**
  - Of 155 tokens with a first spell, **152 later had a ≥$100 day**, a median of **16.5 days** after
    confirmation (IQR about 6–44).
  - Of those 152, **143 confirmed another 30-day spell** before the cutoff, a median of **49–50 days** after the
    first return (95% CI about 40–59). Lower and upper bounds agree.
  - The Phase 1 pattern holds at scale: returns are common and usually brief, though not universal.
- **State at cutoff:** 108/198 (55%) had been quiet for at least the last 30 days. Phase 1's 19/24 was a
  small-sample high.
- **Endpoint comparison:** the last swap of any size came a median of **26 days** after the last ≥$100 day
  (range 0–666). The two dates coincided for 39 tokens.
- **MemeChain-style check** (no swap from Dec 16, 2024 to Jan 15, 2025):
  - Among the 198 eligible tokens, 6 were flagged; all 6 traded again and 5 later had a ≥$100 day.
  - Among all 498 tokens, 207 were flagged.
  - Of the **48 flagged tokens that had traded before the window**, **46 traded again** and **27 later had a
    ≥$100 day**. This prior-activity split was not registered in Phase 1 and is kept for continuity.

## What this supports
- Among October-2024 Ethereum tokens that traded ≥$100 on at least one day in the entry week, measured across
  Uniswap V2+V3 WETH venues:
  - the median time to a first confirmed 30-day spell below $100/day is about **8–9 months** (259 days, 95% CI
    193–392);
  - about **1 in 5** never had one by Nov 15, 2026;
  - after a first spell, most tokens trade again within weeks, and most of those go quiet again within about
    two months.
- An inactivity flag from the last month of a three-month window misclassifies most tokens it flags that
  had traded before: 46 of 48 traded again.
- **Not supported:** coin lifetimes; any statement about Uniswap V4, non-WETH quote pairs, other DEXes or other
  chains; trader identity or intent; anything beyond day 762.
