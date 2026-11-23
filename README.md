# Predicting meme coin survival with financial LLMs

> **Status (Nov 22, 2026):** the design changed after instructor feedback: the project now does survival analysis (how long each coin keeps trading). Start with `CLAUDE.md` and `docs/PLAN.md`. Some sections below still describe the original 2-year yes/no label and are updated during the build week.

Course project code. Question: of the meme coins trading in October 2024, which are still
alive in November 2026, and can language models reading each coin's website predict that
better than simple warning signs?

- **Inputs (October 2024):** the MemeChain dataset (Mongardini & Mei, 2026), Zenodo record 18246856.
- **Answer (November 2026):** whether each coin still trades, checked on DexScreener's free API.

## Status: what has and has not been run

| Part | Status |
|---|---|
| Whole pipeline on synthetic data (`DEMO = True`) | Runs end to end; 11 offline tests pass |
| All three notebooks in demo mode | Execute without errors |
| MemeChain download and real column names | **Not yet run.** Loader follows the dataset's README; step 1.1 prints counts to compare with the paper |
| Live DexScreener calls | **Not yet run.** Client follows the public API docs and is tested against a mock with the same response shape |
| Real FinBERT / FinGPT / FinMA / Qwen / Groq runs | **Not yet run.** Same code path tested with tiny local models |

There are no real results yet. Anything in `outputs_demo/` is synthetic and watermarked.

## Quick start (Google Colab)

1. Unzip this folder into Google Drive as `MyDrive/memecoin_survival/`.
2. Open `notebooks/01_data_labels_baseline.ipynb` in Colab. Set `DEMO = True`, run all cells
   (about two minutes), and confirm it finishes. Then set `DEMO = False` and run it for real.
3. A few days later, run the snapshot B cell and re-run the label cell.
4. Open `notebooks/02_text_models.ipynb` on a T4 GPU and run the models.
5. Open `notebooks/03_results.ipynb` for the table and charts.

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
| `warning_signs` | Logistic regression on chain, age, market cap, volume, logo, socials, domain details, name theme |
| `finbert` | FinBERT fine-tuned on website text |
| `fingpt_zero` | FinGPT (Llama-2-7B + LoRA), zero-shot |
| `qwen_zero`, `qwen_icl`, `qwen_rag` | Qwen2.5-7B-Instruct: zero-shot, with 8 fixed examples, with 5 retrieved similar sites |
| `finma_zero` (optional) | FinMA-7B-full, zero-shot |
| `llama70b_zero` (optional) | Llama-3.3-70B on Groq, zero-shot |
| `ensemble` | Warning signs + the text model with the best validation AUROC |

Language models are scored by comparing the probability of "Yes" with "No" as the first answer
token, which gives a continuous score for AUROC. Groq returns no token probabilities, so that
model states a 0 to 100 number instead.

## Method notes worth knowing

- **Survival label.** Alive = at least one pool with 24h volume >= $100 and liquidity >= $1,000.
  Survive = alive in both DexScreener checks. Change the cut-offs in `memesurv/config.py`.
- **Pair cap.** A batch call returns at most about 30 pools, so coins from full responses are
  re-checked one by one. Otherwise live coins could be missed.
- **Splits.** Coins sharing a website (same domain or identical text) stay in one split, so no
  model sees a test site in training or as a RAG neighbour. The split is created once and kept.
- **Readable sites only.** Parked domains, error pages and JavaScript-only pages are filtered out.
  Whether a site was saved at all is a feature of the warning-sign model instead.
- **Fair comparison.** Every model is scored on the same test coins; thresholds for macro-F1 are
  chosen on the validation set; confidence intervals come from 2,000 bootstrap resamples.

## Troubleshooting

- **Counts in step 1.1 are far from the paper's.** A column or `platform` value differs from what
  the loader expects. The error names it; fix the mapping in `memesurv/data.py` or `CHAIN_ALIASES`.
- **DexScreener returns HTTP 429.** The client backs off and retries. If it persists, lower
  `requests_per_minute` in `DexScreenerClient`.
- **Few readable websites or few survivors in the test set.** Raise `cfg.test_size` and run
  `P.split(cfg, force=True)` before any text model. If readable sites are very scarce, lower
  `cfg.min_words`.
- **FinGPT.** Use the model ids from the course notebook if they differ:
  `cfg.models["fingpt"].update(model_id="...", adapter_id="...")`.
- **FinMA runs out of memory or its tokenizer fails.** The repository ships full-precision
  weights (tens of GB; the sibling FinMA-7B-NLP repository is 27 GB). Use a fresh GPU session, or try a safetensors revision if the repository
  offers one: `cfg.models["finma"]["revision"] = "..."`. The tokenizer falls back to
  `TheFinAI/finma-7b-nlp` automatically. If it still fails, report FinMA as not runnable on
  free hardware.
- **Groq stops early.** That is the daily free limit. Run the cell again the next day.
- **A model "is not following the answer format".** It puts little probability on Yes/No.
  Its ranking may still be usable, but mention it in the limitations.

## Layout

```
memesurv/        config, data, labels, features, webtext, splits, baseline,
                 finbert, lm, prompts, retrieval, groq_client, evaluate, pipeline, demo
notebooks/       01_data_labels_baseline, 02_text_models, 03_results
tests/           offline tests:  python -m pytest -q tests
run.py           command line:   python run.py demo
```

Free API tiers may log prompts. Only public data is sent (coin names and public website text).
