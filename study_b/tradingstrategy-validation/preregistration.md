# Trading Strategy daily candles vs our Ethereum swap logs — go/no-go test (locked before download)

Approved by Aarish on Nov 25, 2026 (Vancouver), after signing up for the free key. Locked before any Trading
Strategy data was downloaded; SHA-256 and UTC time are in `prereg_sha256.txt`.

## Question
Can Trading Strategy's free daily candles (`candles_1d`) and pair list (`pair_universe`) stand in for
on-chain swap logs when measuring the ≥$100/day endpoint? If they pass here, a separate BSC PancakeSwap
V2/WBNB study would need its own pre-registration and a small independent on-chain spot check, because their
activity thresholds differ by chain.

## Gold standard
- **Primary set:** the seed-984 sample's direct Uniswap V2/WETH pools with complete swap logs (91 from the
  original collection plus 3 completed in Phase 2), and their USD day classifications from the frozen valuation.
- **Replication set:** the seed-985 (Phase 3) V2/WETH pools, run after the primary result is recorded.
- **Informational only:** the 27 Uniswap V3 WETH pools.

## What is known from their documentation (not yet verified on data)
- Candles are sparse: no candle means no trades for a tracked pair. A pair absent from the pair list is
  **unknown**, not zero.
- Pairs are included only above undisclosed per-chain activity thresholds.
- Volume is in USD, using their own ETH reference (the ETH/USDC Uniswap V2 pool). Our reference is DefiLlama
  daily and hourly prices, so small disagreements near $100 are expected.
- The daily-candle time zone, the start of history, and whether inactive pairs are pruned are not documented.
  The test checks them.

## Structural checks (all must pass, or the test stops with NO-GO)
- **S1.** Every daily candle for a matched pair is timestamped at 00:00 UTC (timestamp mod 86,400 = 0).
- **S2.** Matched pools with swaps in Oct 8–14, 2024 have candles in that week, and the dataset has candles
  dated Nov 15, 2026 or later.
- **S3.** Volume is on the same basis as ours. On days where our value is ≥$500, the median of their `volume`
  divided by our USD value is between 0.95 and 1.05.

## Go/no-go gates (all must pass on the primary set, then on the replication set)
- **G1 Coverage of the pools that matter.** No eligible pool is missing from the pair list or its candles.
  At least 95% of pools with any ≥$100 day in Oct 8, 2024–Nov 15, 2026 are present.
  Coverage of quiet pools is reported but not gated.
- **G2 Missing candles.** Among matched pools:
  - at most 1% of pool-days with our swaps lack a candle;
  - **none** of our determined ≥$100 days lacks a candle.
- **G3 Side of $100.** On pool-days where our classification is determined and a candle exists, at least 99%
  agree on which side of $100 the day falls. Every disagreement has our USD value within ±5% of $100.
- **G4 Swap counts.** `buys + sells` equals our count of swaps with a nonzero WETH leg on at least 95% of
  matched pool-days.
- **G5 Endpoint.** Recompute the 30-day endpoint from their candles, with no candle counted as $0 and the same
  eligibility and event rules. Eligibility, event and duration must be identical for at least 90% of
  gold-standard eligible pools, and the KM median must be within 14 days of ours.

**GO** only if S1–S3 and G1–G5 pass on both sets. Otherwise **NO-GO**: report every metric, and BSC stays
"documented, not verified".

## Handling
- Downloads, one time only: `pair_universe` (47 MB) and `candles_1d` (2.5 GB), kept locally under this
  folder, outside git.
- The API key is read from a local file and never printed or logged.
- No paid tier and no trial. No terms page was found, so Aarish confirms use is acceptable before downloading.
- The test uses only pairs matched to our gold-standard pool addresses (and chain); no other pairs are analysed.
