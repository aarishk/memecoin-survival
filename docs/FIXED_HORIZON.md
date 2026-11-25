# November status and shorter pool-duration study

These are separate outcomes. The snapshot analysis uses the October 2024 market-file cohort and
tests which coins met **both** November volume and liquidity checks. Section 4 of `PLAN.md` still
describes the original exact-date experiment; no unobserved stop dates or A–D labels are filled in.
The results here use a separate data root so neither experiment overwrites the existing caches.

This is the primary real-data project, not a completed coin-lifetime model. State that scope in
the title, research questions and conclusions, not only limitations. The instructor requested
time-to-event analysis; acceptance of this narrower scope must be confirmed separately.

Why narrower: the two snapshots are observations taken roughly eight days apart, not dates
of cessation. No usable Dune credits were available; the free
[GeckoTerminal pool history](https://docs.coingecko.com/reference/pool-ohlcv-contract-address)
does not cover the full follow-up, and the [MemeChain candle archive](https://zenodo.org/records/17830944)
focuses on high-performing coins rather than all coins at risk. In the reconstruction, only
1,519 of 20,359 coins not confirmed at both checks even had a pool in either snapshot; that is
coverage of this discovery method, not a bound on all possible archives. Neither a missing
pool nor a below-threshold day establishes when a coin stopped.

## Validate, prepare and evaluate on CPU

Run from the repository using an environment with `requirements.txt` installed:

```bash
python -m memesurv.fixed_horizon prepare --root "$RUN_ROOT" \
  --source-cache "$ORIGINAL_PROJECT_DATA/cache" --snapshot-b "$ORIGINAL_B_JOURNAL"
python -m memesurv.fixed_horizon check-html --root "$RUN_ROOT" --html-archive "$HTML_ARCHIVE"
python -m memesurv.fixed_horizon october-baseline --root "$RUN_ROOT"
```

Inputs are the original A/B request logs, the A pool table, the October master table and saved
website text. The preparation step checks request coverage before replaying each log. Empty
successful listings do not show that a coin permanently ceased trading; the journals also do
not retain a separate HTTP status for every request. Coins created after the nominal Oct 15
reference are retained as members of the October market-file cohort, but their Oct 15 age is
marked missing rather than clipped to zero. There is no claim that every cohort coin had
qualifying volume on October 15.

**Website provenance gate:** the released HTML archive has 6,776 HTML members, all with ZIP
modification timestamps on Nov 19–21, 2024. File modification time is not proof of when the
website was fetched, but there is no independently dated October capture for these copies.
Do not run or report Q1–Q3 with this archive as an October-only study. Earlier exploratory
text scores and the all-indicator CV are not results for the October-only design.

### Recover and freeze verified October inputs

```bash
python -m memesurv.october_archive --root "$VERIFIED_ROOT" --previous "$RUN_ROOT" \
  --source-cache "$ORIGINAL_PROJECT_DATA/cache" --positive-gate
# If there are at least 50 distinct positive site groups, finish the same candidate frame:
python -m memesurv.october_archive --root "$VERIFIED_ROOT" --previous "$RUN_ROOT" \
  --source-cache "$ORIGINAL_PROJECT_DATA/cache"
python -m memesurv.october_archive --root "$VERIFIED_ROOT" --previous "$RUN_ROOT" \
  --source-cache "$ORIGINAL_PROJECT_DATA/cache" --common-crawl
python -m memesurv.october_archive --root "$VERIFIED_ROOT" --previous "$RUN_ROOT" \
  --source-cache "$ORIGINAL_PROJECT_DATA/cache" --stage
python -m memesurv.fixed_horizon baseline --root "$VERIFIED_ROOT"
```

The first command checks the positive class because it sets the feasibility bound. The full
collection uses the same rules regardless of outcome for every website candidate, not a
case-control sample. Archive availability is an extra eligibility criterion; compare coverage
by chain and label before generalizing and do not extrapolate AP to the full cohort. The journal
is append-only and resumes by URL. A transport error is not evidence a page is missing;
`--retry-errors` retries transient failures. On a Wayback rate limit, the process stops
and reports `Retry-After` if present; after cooldown, `--wayback-gap 4` resumes more slowly.
Only October UTC replay metadata, same project host,
readable archived text, and a project name or ticker match are accepted. The capture manifest
retains source URL, actual replay URL and date, and both hashes. No project website is opened live.

The optional `--common-crawl` pass (install `surt` and `warcio`) tries unresolved URLs after
the matching Wayback pass. It uses byte ranges from the October 3–16 Common Crawl, checks
the exact archive response URL and WARC timestamp, and uses the same text criteria. To reduce
run time, a separate `--prefetch` invocation can warm that cache while the main Wayback job
runs; the final `--common-crawl` pass still prefers validated Wayback text uniformly.

If a broad Wayback pass cannot finish, use completed Common Crawl coverage for the full
candidate frame and an initial, fully checked Wayback tranche. Choose the tranche length
from completed request progress, before any model runs. Record the seed-ordered URL list
and policy hash. Do not let extra URLs from the positive-only pilot count as Wayback checks
outside the tranche: this would give one outcome class more chances to supply usable text.

```bash
python -m memesurv.october_archive --root "$VERIFIED_ROOT" --previous "$RUN_ROOT" \
  --source-cache "$ORIGINAL_PROJECT_DATA/cache" --finish-common-crawl
python -m memesurv.october_archive --root "$VERIFIED_ROOT" --previous "$RUN_ROOT" \
  --source-cache "$ORIGINAL_PROJECT_DATA/cache" --bounded-wayback 1500
```

Continue with `--stage` only after the merge passes the usual positive-site coverage floor.

Before models score any coins, staging freezes positive-site floors of 20 train, 10 validation,
and 20 test, with a 300-coin validation set and about half of the verified coins in test. A result
below 30 positive test sites remains exploratory. The archived, unverified split is never
reused as a model input. The October rule is month-level, not a claim that all input existed on
October 15.

The October-only baseline uses chain, deployment age and its missingness flag, market cap,
volume and turnover. It excludes HTML, logo, link, social and WHOIS indicators. Grouped
cross-validation is a separate full-cohort description; groups use website domain as split
metadata, never as a predictor. Scores do not feed any Q1–Q3 model.

If October capture provenance is established and a verified text cache is prepared in a new
run root, the Stage 2 split is grouped by site, with 300 validation coins and approximately half
the eligible coins in test. Every text command requires `$RUN_ROOT/outputs/html_provenance.json`
with `capture_evidence` (a reference to independently dated capture records) and
`text_cache_sha256` (the SHA-256 hash of the verified prepared `cache/website_text.parquet`).
`check-html` writes `html_archive_audit.json` and never grants clearance on its own.
The baseline and TF-IDF models fit on train only. The indicators + TF-IDF benchmark is reported
separately from the language-model Q1 test. Evaluation uses average precision (rare positives)
and AUROC, with 2,000
paired test-set site-group bootstrap attempts. Report the actual number of valid resamples,
prediction failure counts and the common test denominator. Sensitivity re-scores the same
predictions with USD 50/500 and 250/2,500 thresholds; it does not retune any model.

## Free observed-pool duration study

```bash
python -m memesurv.pool_duration --root "$RUN_ROOT"
```

The sample is fixed at seed 42: 15 distinct pools on each chain drawn from the union of pools
observed in snapshots A and B. Rates and curves describe this selected sample; pool discovery
near the end can overrepresent persistent pools. We require every UTC day June 1–November 15
and at least one day of USD 100 or more volume in June 1–7. Time begins June 7. An event is the
**confirmation day** of the first 30 consecutive days below USD 100 (not the first day of the
spell or permanent cessation). Entries with no confirmed spell are right-censored November 15.
Missing days are not zeroes. The public GeckoTerminal API is keyless; retrieved response
caches stay in the local run data and allow resume.

Minimum descriptive reporting: publish exclusions by chain; show a Kaplan–Meier curve only
with at least 20 eligible pools and five observed events; quote a median only if the curve
reaches 50%. Do not generalize this pool endpoint to all coins, launch-to-stop lifetimes, or
exchange-wide activity.

Observed: 36 of 60 pools qualified. Five reached the 30-day endpoint and 31 were still
without a confirmed spell after 161 days (86% of the eligible sample). The median was not
reached. The five events and selection of pools from November listings make this a
descriptive result, not a chain comparison.

`python -m memesurv.pool_duration --root "$RUN_ROOT" --cached-sensitivity` replays the same
36 eligible pools from cached responses, preserving the original result. The 14-/30-/60-day
definitions yielded 11/5/0 events, respectively. Four of five 30-day events had a later day
at or above $100 before the study ended; only two had 30 days of follow-up after confirmation.
These are descriptive counts, not an estimated population recovery rate.

As a separate selection-bias check, `python -m memesurv.early_pool_pilot --root "$RUN_ROOT"
--master "$ORIGINAL_PROJECT_DATA/cache/master.parquet"` uses a fixed 100-token Ethereum
sample drawn from the October market file and derives each possible Uniswap V2 WETH pool
address from [the factory's CREATE2 formula](https://github.com/Uniswap/v2-periphery/blob/master/contracts/libraries/UniswapV2Library.sol).
It requires `pycryptodome` for Ethereum Keccak. Neither pool membership nor sampling relies
on November listings. Derived addresses do not prove a deployed pool; only provider
observations can establish June-week activity and complete daily history. An absent result
is not a zero-volume history. Report a separate curve only with at least 20 eligible pools
and five events, and do not pool this one-exchange sample with the original four-chain study.

## Language model comparisons

Run `qwen_zero`, `qwen_icl`, `qwen_rag`, and `fingpt_zero` from
`python -m memesurv.fixed_horizon_models MODEL --root "$RUN_ROOT"`. On Apple Silicon, install
`mlx-lm==0.32.2` in the project environment and pass `--backend mlx` for all four settings. It
uses 4-bit affine quantization of the pinned base weights (FinGPT's existing adapter is merged
first). The optional CUDA path uses bitsandbytes NF4; do not mix backend predictions in one run.
For a staged October run, `python -m memesurv.fixed_horizon_models suite --root "$VERIFIED_ROOT"
--backend mlx` runs the baselines, core models, validation-only selection, paired controls,
and final evaluation in that order. The runner checks row alignment before skipping a completed
file; interrupted prompted runs reuse the same per-coin journal.
`finbert` also runs on CPU. The prompt asks about the two November checks. ICL and RAG draw only
from training websites; invalid scores stay in the output. RAG ranks all training coin texts,
keeps the best-matching coin from each site group, and takes five distinct groups. Similarity
ties follow token-ID order, without using labels to choose a representative. The prompt/scorer/
retrieval code hash isolates changed journals and prevents reuse of completed prompted files
from a different implementation. The runner pins pre-Oct-15 revisions:

| Component | Pinned Hugging Face revision | Timing evidence |
|---|---|---|
| [FinBERT](https://huggingface.co/ProsusAI/finbert/tree/4556d13015211d73dccd3fdd39d39232506f3e43) | `4556d13015211d73dccd3fdd39d39232506f3e43` | May 2023 repo revision; the model is described in the 2019 FinBERT paper. Exact corpus cutoff is not stated. |
| [FinGPT](https://huggingface.co/FinGPT/fingpt-mt_llama2-7b_lora/tree/0e3fe7fc386a4c3ae2b45f36885c58d928f97300) | `0e3fe7fc386a4c3ae2b45f36885c58d928f97300` | Adapter revision Nov 2023; exact adapter corpus cutoff is not stated. Uses the matching Llama-2 **base** model, not the chat variant. |
| [Llama-2-7B base](https://huggingface.co/NousResearch/Llama-2-7b-hf/tree/8efe6c9b93655b934e27bd9981e3ec13e55aee9d) | `8efe6c9b93655b934e27bd9981e3ec13e55aee9d` | June 2024 mirror revision; Meta states Sept 2022 pretraining cutoff. |
| [Qwen2.5-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct/tree/bb46c15ee4bb56c5b63245ef50fd7637234d6f75) | `bb46c15ee4bb56c5b63245ef50fd7637234d6f75` | Sept 2024 published checkpoint; the exact training cutoff is not stated there. |
| [MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/ea78891063587eb050ed4166b20062eaf978037c) | `ea78891063587eb050ed4166b20062eaf978037c` | Oct 10, 2024 revision; dataset sources appear in the model card. |

The primary Q2 contrast is FinGPT versus Qwen with the same zero-shot wording. It is not a
causal test of financial pretraining: these are different base models. The FinBERT comparison
uses the best Qwen setting on validation and is reported separately. The model code supports a
name-masked prompted rerun in a separate output directory. For Q1 the selected text model is
also compared to its name/ticker-only setting: prompted runs omit the target website text;
RAG also searches by name and ticker only, against the same training text index. FinBERT's
identity-only version retrains from the same checkpoint using names/tickers in every split.
`website_body_ablation.csv` compares both against the identical indicator score. Do not present
optional LoRA, ablation, or manual audit results unless actually completed.

## Completed run (November 24, 2026)

The full suite finished on one AMD ROCm backend with the pinned revisions above. `qwen_rag` and
the two selected controls were run in separate fresh processes after a cross-model ROCm OOM; the
prompt/scoring code hash, data and revisions were unchanged, and the retained prediction files
were re-verified for row alignment. Timings: `control_run_log.jsonl`, `model_run_log.jsonl`.

Validation AP (300 coins, 18 positives) chose `qwen_zero` as best text, prompted and Qwen model;
selection was written to `validation_choice.json` before any test metric. On 448 test coins with
20 positives and 20 positive site groups, all 2,000 paired site-bootstrap attempts were valid.
The October indicators are the only clearly informative signal: AP 0.278 (95% CI 0.107–0.479),
AUROC 0.735 (0.605–0.852). Every text model scores lower, and indicators plus the selected LM is
worse (AP difference −0.199, CI −0.383 to −0.033; AUROC −0.101, −0.186 to −0.009). Withholding
the target website body and masking names both produce intervals spanning zero. The run remains
exploratory at 20 positive sites, and its AP is not full-cohort AP.

Full tables and file references: `outputs/RESULTS.md` in the run root, with the underlying
`model_metrics.csv`, `results.csv`, `website_body_ablation.csv`, `name_masking.csv`,
`fixed_horizon_sensitivity.csv` and `numerical_metric_review.json`. No `results-v1` tag exists;
instructor confirmation, team AI-use wording, a fresh independent review and a manual audit are
still outstanding.
