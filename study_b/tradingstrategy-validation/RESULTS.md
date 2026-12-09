# Trading Strategy daily candles vs our Ethereum swap logs: **NO-GO** (registered test)

The rules were locked before any data was downloaded (`preregistration.md`; SHA-256 and UTC 2026-11-26T06:35:44Z in
`prereg_sha256.txt`). The data were downloaded with Aarish's free key: `pair_universe` (49.3 MB, 393,240 pairs)
and `candles_1d` (2.67 GB, 32.8M candles). Byte counts match the listing, and SHA-256 hashes are in
`downloads.jsonl`. The gate numbers come from `validation_primary.json`; the diagnostic paragraph is marked
**not registered**.

## Primary set: 94 seed-984 direct V2/WETH pools with complete swap logs

| Check | Rule | Result | Pass |
|---|---|---|---|
| S1 UTC days | every candle at 00:00 UTC | all | ✅ |
| S2 History | entry-week candles for the 40 pools with entry swaps; data through Nov 15, 2026 | 0 missing; latest candle Nov 26, 2026 | ✅ |
| S3 Volume basis | median theirs/ours in [0.95, 1.05] on days ≥$500 | 1.002 (4,958 days) | ✅ |
| G1 Coverage | no eligible pool missing; ≥95% of pools with any ≥$100 day present | 0/36 eligible missing; **56/59 = 94.9%** | ❌ |
| G2 Missing candles | ≤1% of our swap days; none of our ≥$100 days | **9.1%** of 11,410; **127** of 7,090 ≥$100 days | ❌ |
| G3 Side of $100 | ≥99% agree, and every disagreement within ±5% of $100 | 99.75% of 10,351, but **26 disagreements**, many far from $100 (e.g. ours $486 vs theirs $5) | ❌ |
| G4 Swap counts | buys + sells = our count on ≥95% of days | **77.7%** of 10,368 | ❌ |
| G5 Endpoint | ≥90% of eligible pools identical; KM median within 14 days | 34/36 identical; median 206 (156–360) in both | ✅ |

- **Coverage depends on activity, as feared:** 76/94 pools are in the pair list, and 60 have candles in the
  window. Only 4 of the 35 pools that never had a ≥$100 day are present. A missing pair cannot be read as zero.
- **Uniswap V3 (informational):** 13 of our 27 V3 WETH pools are in the pair list.
- **Replication set:** not run. The registered rule needs a pass on the primary set first.

## Why it fails (diagnostic, not registered)
The gaps are not one outage:
- Missing candles fall across 38 of the 60 matched pools and across the whole window. More of them fall in
  Oct 2024 and Apr–May 2026.
- Their swap counts are never higher than ours, and are lower on 22% of days. The volume ratio is close to 1
  on most days (5th–95th percentile 0.96–1.03), but under 0.9 on 2.5% of days.

So the candles drop individual swaps and some whole days, beyond the activity-based pair selection.

## Conclusion
- **NO-GO** under the locked rules. Trading Strategy candles cannot replace on-chain swap logs for a
  day-level ≥$100 endpoint, and BSC stays "documented, not verified".
- On Ethereum the 30-day endpoint happened to come out the same: the gaps rarely change a 30-day spell for pools
  that were active. That is one chain's result. It does not show the data are adequate elsewhere, where we have
  no ground truth.
- If the BSC question is reopened, the documented route is still on-chain logs from free indexers (e.g. HyperSync
  plus SQD) under the review's go/no-go rule. That needs its own approval.
