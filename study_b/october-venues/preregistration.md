# Phase 2: completing V2 histories and adding Uniswap V3 WETH venues (registered before collection)

**Registered** before any Phase 2 request was sent. The SHA-256 and UTC time are in `prereg_sha256.txt`.
The primary V2 result and the Phase 1 analyses (`../october-persistence/`) are unchanged. Everything here is
a new, separately labelled analysis.

## Sample and window
The same frozen seed-984 sample of 100 Ethereum tokens (`../october-duration/design.json`) and the same
block bounds (`../october-duration/bounds.json`): swaps from Oct 8, 2024 00:00 UTC through Nov 15, 2026.
Entry week Oct 8–14, 2024; follow-up day 1 = Oct 15, 2024 to day 762 = Nov 15, 2026.

## Collection (free standard Etherscan allocation only)
- **B1, V2 completion.** Rescan the 2 capped direct V2/WETH pairs, and scan the 1 V2 pair created after the
  landmark (needed for token-level totals only). Same `block_scan()` validation as the primary, with a
  per-pool budget of 1,000 calls. A pool still at its cap stays `incomplete_history`.
- **B2, V3 discovery.** For each token, find Uniswap V3 factory
  (`0x1f98431c8ad98523631ae4a59f267346ea31f984`) `PoolCreated` logs with the token and WETH as the sorted
  token0/token1 pair, any fee tier, created at or before the cutoff block. Accept a pool only if its address
  matches the CREATE2 derivation from the factory, the token pair, the fee and the V3 pool init-code hash.
- **B2, V3 swaps.** For each accepted V3 pool, collect `Swap` logs with the same `block_scan()` checks
  (contiguous block ranges, unique tx-hash/log-index, split on full pages). Per-pool budget is 300 calls; a
  pool at its cap is `incomplete_history`. The WETH amount is the absolute signed WETH leg.
- **Budgets.** At most 5,000 Etherscan calls for the whole phase. Stop on any 429/402/403/rate-limit
  response. At most 300 new DefiLlama hourly ETH price requests, cached in this folder. The frozen
  `../october-duration/` folder is read, never written.

## Token-level endpoint (V2 + V3 WETH venues)
- A token's daily volume is the sum of the WETH legs of all swaps across its direct V2/WETH pair and its
  V3/WETH pools, valued exactly as in the primary (`price_day()`: daily ETH price, hourly refinement in the
  $90–$110 band, ambiguous days null).
- A token is **complete** if every venue it had by the cutoff was fully collected. Incomplete tokens are
  reported, not analysed.
- **Eligibility:** at least one qualifying day in Oct 8–14, 2024 summed across venues. **Event:** the 30th
  consecutive non-qualifying day. Censored at day 762.
- **Ambiguous days:** the Phase 1 A1 rule. Score with nulls counted as qualifying and as not qualifying; a token
  is resolved if both agree. Report the original-exclusion count as well.

## Reported
1. How many tokens have at least one V3 WETH pool by the cutoff, and how many before the landmark.
2. Per complete token with any swap: V3 share of total WETH swap volume over the window (median, IQR, and
   the count where V3 > 50%).
3. Token-level KM (eligible, events, censored, median with inverted log(−log) Greenwood CI) on the resolved set.
   This is compared with the V2-only resolved set from Phase 1 (plus any B1-completed pool). For tokens eligible
   under both, report paired differences in duration (how many are later, the same or earlier).
4. Tokens that become eligible only because of V3, and tokens whose V2 pool was quiet while V3 traded.

## Not covered, and not claimed
Uniswap V4 (singleton PoolManager, live from early 2025), non-WETH quote pairs, other DEXes, CEXes and
bridges. The token-level result is "across Uniswap V2+V3 WETH venues", not a coin lifetime. No last
observed date is called death. No Cox, AFT or Weibull model.
