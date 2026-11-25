# Meme coin survival with financial language models (CMPT 983, Fall 2026)

**Current scope (Nov 24):** follow `docs/FIXED_HORIZON.md` and the current-run checklist at the
top of `docs/PLAN.md`. The lifetime/A–D/C-index design below is historical, not the real-data
experiment. Predict both November trading checks from verified October inputs; keep the
selected-pool duration analysis separate. Do not infer cessation dates or use post-cutoff models.
The instructor's acceptance of this narrower scope is not yet recorded.

Team: Aarish Kapila (repo owner, integration, survival pipeline), Dhwani Patel (fine-tuned models),
[first name] Arora (prompted LLMs). Build week: Mon Nov 23 – Sun Nov 29, 2026.
Final presentations: Dec 7 or Dec 9, 2026.

Read these before changing anything:
- `docs/PLAN.md`: revised study design, data contracts, week plan, checks, fallbacks
- `docs/PROF_FEEDBACK.md`: every instructor comment and what we do about it
- `docs/tasks/<NAME>.md`: each person's scope and acceptance checks
- `docs/SYSTEM.md`: diagram and toy example of the whole system (for the slides)

## The study (revised after instructor feedback on Nov 21)

The instructor (Oliver Schulte) asked for real survival analysis: estimate **how long** each coin
keeps trading, not only whether it is alive after a fixed two years.

- **Cohort.** There are 20,692 meme coins that were active in MemeChain's mid-October 2024 snapshot:
  Solana 10,468, BSC 7,497, Ethereum 2,107 and Base 620. Of these, 4,548 have saved website HTML.
- **Entry date.** t0 = 2024-10-15 (`SNAPSHOT_DATE` in `memesurv/config.py`).
- **End of follow-up.** The date of DEX Screener snapshot A (Nov 15, 2026). Snapshot B, a few days
  later, confirms survival.
- **Event.** The coin stops trading. The event date is its last day with at least USD 100 of DEX volume.
- **Still trading at the end.** At least USD 100 of 24-hour volume and USD 1,000 of liquidity in both
  snapshots. These coins are right-censored at the end date.
- **Survival-time categories.** These are fixed in advance and follow the instructor's "short / average
  / long" suggestion:
  - A: under 3 months
  - B: 3–12 months
  - C: over 12 months, but stopped before the end
  - D: still trading at the end (censored)
- **Stage 1 (all 20,692 coins).**
  - Kaplan–Meier curves by blockchain and launch cohort, with log-rank tests.
  - A Cox proportional hazards model on the 17 October 2024 indicators.
  - Five-fold cross-validated C-index.
- **Stage 2 (coins with readable website text).**
  - Each model outputs P(A), P(B), P(C) and P(D).
  - Score = expected category index (higher = predicted to last longer).
  - Primary metric: Harrell's C-index, with paired bootstrap 95% CIs from 2,000 resamples.
- **Questions.**
  - Q1: indicator baseline vs indicators + text.
  - Q2: finance-specific models (FinBERT, FinGPT) vs a general model (Qwen2.5-7B).
  - Q3: Qwen zero-shot vs in-context learning (ICL) vs retrieval-augmented generation (RAG).

## Hard rules

- Model inputs use only information available in October 2024. Anything after that date is used only
  to build labels.
- Test-set coins never appear in training data, ICL examples or the RAG pool. Coins that share a
  website always stay in the same split.
- The category cut-offs (3 and 12 months) are fixed. Never tune anything on the test set.
- **Date every model.** Only use predictors whose training data ends before 2024-10-15 (PLAN §5.1).
  Never use newer models (e.g. Qwen3, Llama 4, current chat assistants) to make predictions. Record
  each model's revision, release date and data cutoff in `outputs/model_dates.md`.
- **The coding agent is not a data source.** It runs on a recent model that may know how coins
  fared after 2024. Never ask it whether a specific coin survived, and never let it fill in labels,
  dates or audit answers. Labels come only from the APIs and from manual checks on DEX Screener or
  GeckoTerminal.
- Never invent data, counts or results. If a source fails or returns less than expected, report it and
  stop. Don't fill the gap.
- The budget is zero, so use free tiers only: Colab T4, DEX Screener, the GeckoTerminal public API, the
  Groq free tier and one Dune trial. Ask before anything that costs money or uses up a one-time trial.
- Secrets (Groq, Dune and GitHub tokens) come from environment variables or Colab Secrets. Never
  commit them.
- Data stays out of git (`project_data/` is gitignored). The shared copy lives in Aarish's Google Drive
  folder `memecoin_survival/project_data`.

## Code map

| File | What it does |
|---|---|
| `memesurv/config.py` | Settings and paths |
| `memesurv/data.py` | MemeChain loader |
| `memesurv/labels.py` | DEX Screener snapshots and labels |
| `memesurv/features.py` | The 17 indicators |
| `memesurv/webtext.py` | Website text extraction |
| `memesurv/splits.py` | Site-grouped splits |
| `memesurv/baseline.py` | Indicator models |
| `memesurv/prompts.py` | Prompts |
| `memesurv/lm.py` | Hugging Face models (FinGPT, FinMA, Qwen) |
| `memesurv/finbert.py` | FinBERT fine-tuning |
| `memesurv/retrieval.py` | RAG retrieval |
| `memesurv/groq_client.py` | Llama-3.3-70B on Groq |
| `memesurv/evaluate.py` | Metrics and figures |
| `memesurv/demo.py` | Synthetic data |
| `memesurv/pipeline.py` | Notebook API |
| `run.py` | Command-line entry point |

## Commands

```bash
python -m pytest -q          # unit tests (must pass before every PR)
python run.py demo           # end-to-end run on synthetic data: no network, no GPU
```

Notebooks: `notebooks/01_data_labels_baseline.ipynb` (CPU), `02_text_models.ipynb` (T4 GPU),
`03_results.ipynb`.

## Workflow

- Use one branch per person (`aarish/...`, `dhwani/...`, `arora/...`). Open a PR into `main`, and
  Aarish reviews it.
- Code against the data contracts in `docs/PLAN.md` §4, and develop on synthetic data (`python run.py
  demo`) until the real labels are tagged `labels-v1`.
- Every number on a slide must trace back to a file in `outputs/`.
