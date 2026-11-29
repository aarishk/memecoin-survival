# Phase 2: completed V2 histories and Uniswap V3 WETH venues

Rules were registered before collection (`preregistration.md`; SHA-256 and UTC 2026-11-26T05:25:58Z in
`prereg_sha256.txt`). Every number below is from `venues_results.json` and `collect_stdout.log`. The
primary V2 result (24 pools, median 183 days) and the Phase 1 results are unchanged.

## Collection
- **740 standard Etherscan calls** (budget 5,000), with no rate-limit, billing or API errors. 31 new DefiLlama
  hourly price requests (budget 300). Nothing in `../october-duration/` was written.
- **B1:** all three remaining direct V2/WETH pairs are now complete: 12,272, 25,523 and **159,910** swaps.
  The largest needed about 470 calls; the old 65-call per-pool limit was the only reason it was missing.
- **B2:** V3 discovery gave a definite answer for 100/100 tokens. **27 V3 WETH pools on 18 tokens** (16 of the
  18 tokens had a V3 pool before Oct 15, 2024). Every pool address matched the CREATE2 derivation. All 27 swap
  histories are complete; 13 pools had no swaps in the window.
- **All 100 tokens are complete** across their direct V2/WETH and V3/WETH venues.

## Results
- **V3 carries almost no volume in this sample.** 72 tokens had swaps; for 61 of them V3's share of WETH volume
  was zero (median 0, IQR 0–0). V3 had over half the volume for 2 tokens: one with no V2 pair, and one whose
  V2 pair was essentially unused.
- **Completing the capped V2 pools.** One confirmed a 30-day spell at day 360. The busiest (159,910 swaps)
  never did; it was censored at day 762. This again shows the exclusions were removing long-lived pools.

| Set (A1 bounds rule; no ambiguous token left unresolved) | Eligible | Events | Censored | Median days (95% CI) | No spell at day 762 |
|---|---:|---:|---:|---|---:|
| Primary V2 (reference) | 24 | 22 | 2 | 183 (98–223) | 8.3% |
| V2 only, all complete pools | 36 | 30 | 6 | **206 (156–360)** | 16.7% |
| V2 + V3 WETH, token level | 37 | 31 | 6 | 207 (167–420) | 16.2% |

- **Paired comparison:** all 36 tokens eligible under both rules have **identical** durations. One token became
  eligible only through V3 (event at day 634). No token's first slowdown moved because of V3 activity.
- At risk, V2+V3 (days 0/90/180/365/540/762): 37/31/23/13/8/6.

## What this supports
- For this sample, a direct V2/WETH pair captures essentially all Uniswap WETH activity. Adding V3 changes
  one token and no durations, so the pool-level finding is not driven by liquidity migrating to V3.
- The best current estimate for October-cohort Ethereum tokens active in the entry week is a median of
  about **206–207 days** to a first confirmed 30-day slowdown across Uniswap V2+V3 WETH venues. About 1 in 6
  had no such slowdown by Nov 15, 2026. This is a registered secondary estimate on 36–37 tokens; the primary
  stays as reported.
- **Still not covered:** Uniswap V4 (live since early 2025), non-WETH quote pairs, other DEXes, CEXes.
  Results are "across Uniswap V2+V3 WETH venues", not coin lifetimes.
