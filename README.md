# Predicting November memecoin trading status from October inputs

> **Build-week analysis:** see [`docs/FIXED_HORIZON.md`](docs/FIXED_HORIZON.md) for the two-snapshot
> November-status experiment and the separate, shorter pool-duration study. The full-cohort
> exact-date design in `docs/PLAN.md` remains separate. Website comparisons use verified October
> captures from Wayback and Common Crawl, not the released HTML copies with uncertain dates.

Course project question: does verified October 2024 website text improve prediction of both
November 2026 trading checks beyond October market indicators? This is an exploratory status
prediction study, not coin-lifetime estimation. Instructor acceptance of the revised scope
has not yet been recorded.

- **Inputs (October 2024):** the MemeChain dataset (Mongardini & Mei, 2026), Zenodo record 18246856.
- **Current outcomes:** meeting both November DEX Screener checks for the prediction questions;
  time until a confirmed 30-day spell below $100/day in an eligible observed pool for duration.
  Neither is an exact date of permanent, coin-wide cessation.

## Local CPU smoke test

```bash
python -m pip install -r requirements.txt
python -m pytest -q
python run.py demo
```

The demo uses fake DEX responses, A–D survival labels, a Cox baseline, mock text predictions
and C-index evaluation. It needs no data download, API key or GPU. It writes to `cache_demo/`
and `outputs_demo/` under the chosen root; these are not real labels or results. If an older
binary demo used that root, pass `--root` with a fresh directory rather than reusing its caches.

## Quick start (Google Colab)

This section describes the historical lifetime scaffold, not the current AMD experiment.
Use [`docs/PC_HANDOFF.md`](docs/PC_HANDOFF.md) for the frozen study.

1. Add a Drive shortcut so the shared data is available at `MyDrive/memecoin_survival/project_data`.
   If your shortcut differs, set `MEMESURV_DATA_ROOT` to its absolute path.
2. Store a fine-grained read-only GitHub token for this repo in Colab Secrets as `GH_TOKEN`.
   The first notebook cell clones code to `/content/memecoin-survival` without putting the
   token in the remote URL. Use a fresh runtime or update that checkout to pick up new commits.
3. For the offline smoke test, use `python run.py demo`. For real work, use the notebook for
   your role and wait for `labels-v1` before Stage 2. Do not run the legacy binary model cells
   against the shared data or outputs.

Everything is saved under `project_data/` on Drive, and every long step resumes where it stopped.

## Who runs what

| Notebook | Runtime | Owner | Time (rough) |
|---|---|---|---|
| 01 Data, labels, baseline | CPU | Data and labels | 30 to 60 min, mostly waiting |
| 02 Text models | T4 GPU | Finance models; general LLMs | 2 to 4 GPU hours in total |
| 03 Results | CPU | Evaluation | minutes |

## The models

| Name in `predictions/` | What it is |
|---|---|
| `indicators` | Logistic regression on six October market/deployment predictors |
| `tfidf_text` | Training-only TF-IDF/logistic regression text benchmark |
| `finbert` | FinBERT fine-tuned on website text |
| `fingpt_zero` | FinGPT (Llama-2-7B + LoRA), zero-shot |
| `qwen_zero`, `qwen_icl`, `qwen_rag` | Qwen2.5-7B-Instruct: zero-shot, with 8 fixed examples, with 5 retrieved similar sites |
| `indicators_plus_lm` | Rank average of indicators and the text model selected on validation AP |

Prompted scores are the normalized next-token Yes/No share, not calibrated probabilities.
Higher scores predict meeting both checks. No optional newer-model trials enter this backtest.

## Method notes worth knowing

- **Still trading.** At least one pool meets 24h volume >= $100 and liquidity >= $1,000 in
  both snapshots. The two checks alone do not establish an exact stop date.
- **Pair cap.** A batch call returns at most about 30 pools, so coins from full responses are
  re-checked one by one. Otherwise live coins could be missed.
- **Splits.** Coins sharing a website (same domain or identical text) stay in one split, so no
  model sees a test site in training or as a RAG neighbour. The split is created once and kept.
- **Readable verified sites only.** Archive recovery selects a nonrepresentative subset.
  The frozen test has 448 coins and 20 positive sites; results remain exploratory.
- **Fair comparison.** AP is primary and AUROC secondary, using paired site-group
  bootstraps (2,000 attempts). Missing predictions, valid resamples and control coverage are reported.

## Troubleshooting

- **Counts in step 1.1 are far from the paper's.** A column or `platform` value differs from what
  the loader expects. The error names it; fix the mapping in `memesurv/data.py` or `CHAIN_ALIASES`.
- **DexScreener returns HTTP 429.** The client backs off and retries. If it persists, lower
  `requests_per_minute` in `DexScreenerClient`.
- **Few readable websites or few category-D coins.** Report the observed counts and uncertainty;
  don't redraw the split or change the A–D cutoffs based on held-out results.
- **FinGPT.** Use the model ids from the course notebook if they differ:
  `cfg.models["fingpt"].update(model_id="...", adapter_id="...")`.
- **FinMA runs out of memory or its tokenizer fails.** The repository ships full-precision
  weights (tens of GB; the sibling FinMA-7B-NLP repository is 27 GB). Use a fresh GPU session, or try a safetensors revision if the repository
  offers one: `cfg.models["finma"]["revision"] = "..."`. The tokenizer falls back to
  `TheFinAI/finma-7b-nlp` automatically. If it still fails, report FinMA as not runnable on
  free hardware.
- **Groq stops early.** That is the daily free limit. Run the cell again the next day.
- **A model fails to return A–D probabilities.** Retain the row, mark `parse_ok=False`, and
  report the number of failures.

## Layout

```
memesurv/        config, data, labels, features, webtext, splits, baseline,
                  survival, finbert, lm, prompts, retrieval, groq_client, evaluate, pipeline, demo
notebooks/       01_data_labels_baseline, 02_text_models, 03_results
tests/           offline tests:  python -m pytest -q tests
run.py           command line:   python run.py demo
```

Free API tiers may log prompts. Only public data is sent (coin names and public website text).
