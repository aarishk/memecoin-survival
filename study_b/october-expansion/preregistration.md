# Phase 3: Ethereum expansion — pre-registration (approved by Aarish; locked before the sample was drawn)

Approved as drafted on Nov 25, 2026 (Vancouver). SHA-256 and UTC time are in `prereg_sha256.txt`; the sample is drawn only after that time.

## Sample
- **Frame:** the same 2,107 Ethereum cohort tokens used for the seed-984 sample. Exclude the 126 tokens from
  earlier diagnostics and the 100 seed-984 tokens, leaving 1,881.
- **Draw:** **400 tokens**, seed **985**, using the same procedure as the seed-984 sample (sorted IDs,
  `sample(400, random_state=985)`). Neither listing status nor outcome is used.
- **Expected yield:** about 36% eligible, so roughly 145 eligible tokens. Pooled with the seed-984 sample, the
  500 tokens give roughly 180.

## Collection (same code and checks as Phases 1–2)
- Direct Uniswap V2/WETH pair from factory `PairCreated` logs. Uniswap V3/WETH pools from `PoolCreated` logs,
  accepted only if they match the CREATE2 derivation.
- All `Swap` logs from Oct 8, 2024 to Nov 15, 2026 via `block_scan()`. Per-pool budgets: V2 1,000 calls,
  V3 300. A pool at its cap is `incomplete_history` and is reported.
- **Budgets:**
  - Etherscan: at most **10,000** standard calls in total (the original collection, capped at 1,200 calls, plus Phase 2's 740 calls means at most about 19 per token). Stop on any
    429/402/403/rate-limit response; resume another day if needed.
  - DefiLlama: at most 1,500 hourly price requests.
  - No paid tiers or credits.

## Endpoints and analyses (rules fixed now)
- **Primary for Phase 3:** token-level V2+V3 WETH. Eligibility needs at least one ≥$100 day in Oct 8–14, 2024.
  The event is the 30th consecutive day below $100, censored at day 762. Ambiguous days use the A1 bounds
  rule; any token still unresolved is reported, not imputed.
- **Reported:**
  - Phase 3 alone, and pooled with the seed-984 sample (500 tokens; both are random draws without replacement
    from the same frame).
  - V2-only for comparison.
  - The 14/30/60-day spell lengths with numbers at risk.
- **Same secondary analyses as Phase 1:** $95/$105 thresholds; the ≥2-swap rule; first return and gap time
  to the next 30-day spell; the endpoint comparison including the MemeChain-style check.
- **Gates:** draw a curve only with at least 20 eligible tokens and 5 events.
- **Not allowed:** Cox, AFT or Weibull models; chain comparisons; claims about coin lifetimes; calling any date
  death; changing a rule after seeing results.

## Still not covered
Uniswap V4, non-WETH quote pairs, other DEXes, CEXes.
