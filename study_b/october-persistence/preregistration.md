# October Ethereum pool persistence — secondary analyses, registered before computation

**Registered:** November 25, 2026, before any of the analyses below was computed. The SHA-256 of
this file and `analysis_plan.json` is recorded in `prereg_sha256.txt` with a UTC time stamp that
precedes every output file in this folder.

**Primary result (unchanged, not re-estimated here):** `../october-duration/duration_summary.json`.
24 eligible direct Ethereum Uniswap V2/WETH pools, 22 confirmed 30-day slowdowns, 2 censored at
day 762, median 183 days. Everything below is **secondary**. None of it replaces the primary result,
and no rule below was chosen after seeing any of these secondary outcomes.

## Inputs (read-only)

`../october-duration/{design.json, duration_rows.json, valued_swap_days.json.gz, logs/}`: the frozen
seed-984 sample of 100 tokens; 91 pools with complete swap queries. Day *d* is a UTC day from
Oct 8, 2024 to Nov 15, 2026 inclusive. Entry week: Oct 8–14, 2024. Follow-up: day 1 = Oct 15, 2024 to
day 762 = Nov 15, 2026. A day's stored value is `(usd, qualifies)`, with `qualifies` ∈ {true, false,
null}; null means the original rule could not place the day on either side of $100. Days without
swaps are `(0, false)`. Code reuses `duration()` from `analyze_october_duration.py`.

Unit and wording: **eligible pools**, never coins. "Quiet" means below $100/day on this venue only;
it does not mean the coin stopped trading.

## A1. Bounds for ambiguous days (no imputation)

For every covered pool, run the original endpoint twice: once with every null day set to qualifying
("upper") and once with every null day set to not qualifying ("lower"). A pool is **resolved** if both
runs return identical output (status, duration, event, later ≥$100 day). Report:
- how many of the 10 `unresolved_followup` pools are resolved, and their outcomes;
- KM median (95% CI by inverting the pointwise log(−log) Greenwood band, as for the primary) for
  (i) primary 24, (ii) primary 24 + resolved pools, (iii) all pools eligible under "lower",
  (iv) all pools eligible under "upper".

## A2. Threshold sensitivity at $95 and $105

Classify each swap day as qualifying if its stored point estimate `usd` ≥ T, for T ∈ {95, 100, 105}.
No new prices. The $100 point-estimate run is a consistency check only (it differs from the primary
only on the null days). Report eligible pools, events, censored, median and CI for each T, plus the
number of swap days in eligible pools whose estimate lies within ±2% of T. Days outside the original
$90–$110 refinement band were priced with daily ETH prices; this limits precision at $105.

## A3. At least two swaps

A day qualifies only if it qualified in the original classification **and** has ≥2 `Swap` logs with a
nonzero WETH amount in that pool that day. Applied to both the entry week and follow-up; null days keep
the original rule (any null in follow-up → unresolved), so A3 is comparable with the primary. Report
eligible pools, events, median and CI, at 14/30/60-day spell lengths. Two swaps do not establish two
independent traders.

## A4. Return and recurrence after the first slowdown

Among the primary 24, for each pool with a confirmed first slowdown on day *c*:
- **First return** *R*: the first qualifying day after *c*. Report the distribution of *R* − *c*.
- **Gap time** *G*: counting from the day after *R*, the number of days until 30 consecutive
  non-qualifying days are confirmed (the 30th day). Censored at day 762 if not confirmed.
  KM median and CI only if ≥5 events (same gate as the primary).
- A swimmer plot of daily qualifying / non-qualifying states for all 24 pools, with confirmation
  days marked. This is descriptive and adds no new threshold or recovery rule.

## A5. Comparing endpoint definitions (tests whether "last trade" lifetimes are fragile)

For each of the primary 24 pools, report: the last day with any swap; the last qualifying day;
the first confirmation day; whether the last 30 days before the cutoff were all non-qualifying
("quiet at cutoff"); and the gap between the last swap and the last qualifying day.

**MemeChain-style check.** MemeChain followed transactions to mid-January 2025. Our analogue: a pool is
flagged *apparently inactive* if it has no swap from Dec 16, 2024 to Jan 15, 2025 UTC inclusive. For
flagged pools, report how many later had any swap, and how many had a qualifying day, after Jan 15,
2025. This is computed for the 24 eligible pools and, separately, for all 91 covered pools (for the 91,
null days are counted separately and not treated as qualifying). It uses swaps only, on one venue, so it
approximates MemeChain's transaction-based rule rather than reproducing it.

Descriptive only: no KM curve for any "last" date, and no last date is called death.

## A6. Reporting rules

- Report the primary and A3 at 14/30/60 side by side, with numbers at risk at days 0, 90, 180, 365,
  540 and 762.
- Curves are drawn only with ≥20 eligible pools and ≥5 events; otherwise only counts are reported.
- No Cox, AFT, Weibull or cross-chain models. No headline about the tail beyond day 762.
- If any result here disagrees with the primary, report both. Do not drop or merge results.
