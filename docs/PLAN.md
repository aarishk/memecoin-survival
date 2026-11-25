# Project plan: survival analysis of meme coins (build week Nov 23–29, 2026)

## Current execution plan — November 24

**Primary task:** can October 2024 website text improve prediction of meeting both November
2026 trading checks, beyond six October market/deployment predictors? This is binary status
prediction, not coin-lifetime estimation. The separate selected-pool duration study is descriptive.
The original lifetime design below is retained as history; its A–D contracts, Cox models and
C-index are not the current real-data deliverables. Current methods: [`FIXED_HORIZON.md`](FIXED_HORIZON.md).

| Step | Required verification |
|---|---|
| Preserve the private handoff in a separate run root | Original archive SHA-256, all 44 bundled checksums, and unchanged text, labels, splits and precomputed predictions |
| Prepare Python 3.12 and AMD runtime | Compatible pinned packages, actual ROCm/NF4 kernel, both pinned 7B models and representative prompt lengths; ask before unloading any running Ollama model |
| Correct RAG before the prompted run | Five distinct training site groups per query; keep the highest-similarity coin per site, with deterministic ties; no held-out rows in the index |
| Run the four prompted settings on one backend | Qwen zero/ICL/RAG and FinGPT zero; keep the frozen indicator, TF-IDF and FinBERT files; reject reuse after prompt/scoring code changes |
| Lock choices using validation AP, then run controls | No test-based selection; Q1 body-withheld/name-ticker control and prompted name masking, with separate coverage |
| Evaluate and independently review | AP primary, AUROC secondary, prevalence, common denominator, all 20 positive test sites, 2,000 paired site-bootstrap attempts and actual valid resamples |
| Freeze only after review | Passing tests and offline demo, `outputs/checks.md`, traceable tables/slides; no invented manual agreement or premature `results-v1` tag |

The frozen split is train 148 (20 positives), validation 300 (18), test 448 (20), with 20/13/20
positive site groups respectively. Twenty positive test sites meet the minimum but not the
30-site target: all Q1–Q3 comparisons are exploratory. Do not redraw splits or add model trials.

**Status (Nov 24, 17:45):** the AMD run is complete. All four prompted settings and the two
selected controls were scored with the pinned pre-October checkpoints; validation AP chose
`qwen_zero`; test evaluation and an independent numerical replay passed with 2,000/2,000 valid
paired site-bootstrap resamples, 448/448 test coins and all 20 positive test sites. Indicators
are the only clearly informative signal (AP 0.278, AUROC 0.735); no text model or combination
beats them, and indicators + selected LM is worse (AP difference −0.199, CI −0.383 to −0.033).
Tables and caveats: `outputs/RESULTS.md` in the run root. Still outstanding before any
`results-v1` tag: instructor scope confirmation, team AI-use wording, fresh independent review
and a manual audit. No test metric informed selection.

**Model decision:** retain the pinned pre-October-15 checkpoints. The installed
`qwen36-coder:iq3_xxs` identified Qwen3.6-35B-A3B; the subsequently resident
`qwen38-coder:iq3_xxs` identifies Qwen3.8-27B. Both are 2026 checkpoints and are not eligible
for this backtest. Greater current capability cannot resolve look-ahead leakage.

**Reporting and human decisions:** state the narrowed task in the title, questions, methods
and conclusions, not only limitations. Archive recovery and split class floors affect the
evaluation population; its AP is not full-cohort AP. Two checks do not establish continuous
survival or permanent cessation. Finance/general contrasts do not isolate finance pretraining,
and masking is a dependence check, not proof of leakage. Do not generalize the selected-pool
curve to coin lifetimes. Aarish should confirm the revised scope with the instructor; no approval,
email, completed manual audit, or team AI-use agreement is assumed.

## Historical lifetime proposal (not the current real-data protocol)

## 1. What changed and why

The outline (Nov 16) predicted a fixed-horizon label: is a coin still trading about 25 months after
October 2024? The instructor asked for real survival analysis, meaning *how long* each coin keeps
trading (see `docs/PROF_FEEDBACK.md`). He also suggested a simple first step: put survival times
into a few categories ("short, average, long").

Where things stand on Nov 22:

| Item | Status | Counts |
|---|---|---|
| MemeChain loaded | done | 34,988 coins; cohort of 20,692 active in October 2024 (Solana 10,468; BSC 7,497; Ethereum 2,107; Base 620); 4,548 with saved HTML |
| Pilot | done | 100 random coins: 8 still listed on DEX Screener, 2 still met the trading thresholds |
| DEX Screener snapshot A | done (Nov 15) | 20,692 coins queried; 1,455 coin–pool rows; 691 API calls |
| DEX Screener snapshot B | **to do, first thing on Day 1** | |
| Code fixes from Nov 15 | in this repo | Column aliases, non-study chains excluded, test set = half of the website coins, "survivors in top 20%" metric |

## 2. Questions and the comparison that answers each

Every comparison uses the same test coins and the same bootstrap resamples (paired).

| Question | Comparison | Notes |
|---|---|---|
| Q1: Does website text add anything beyond simple indicators? | Indicator baseline (Cox) vs **Indicators + text** | Indicators + text averages the rank of the Cox score and the best text model's score (best chosen on validation C-index) |
| Q2: Do finance-specific models beat a general-purpose 7B model? | FinGPT zero-shot vs Qwen2.5 zero-shot (same size, both prompted the same way); FinBERT and FinGPT-LoRA (fine-tuned) vs the best Qwen2.5 setting | The first pair isolates the effect of training on finance text; the second compares fine-tuning with prompting, which is where Shah et al. (2025) belongs |
| Q3: Do in-context examples or RAG help? | Qwen2.5 zero-shot vs ICL (8 examples) vs RAG (5 retrieved sites) | Same prompt template otherwise |

## 3. Outcome definition

- **Entry:** t0 = 2024-10-15. Every cohort coin is trading at entry.
- **End of follow-up:** t_end = the date of snapshot A (2026-11-15), about 25 months after entry.
- **Still trading at the end:** both DEX Screener snapshots (A and B) show at least one pool with at
  least USD 100 of 24-hour volume and USD 1,000 of liquidity. These coins have event = 0 (censored)
  and time = t_end − t0.
- **Stopped trading:** event = 1, and time = last active day − t0. The last active day is the last
  day with at least USD 100 of DEX volume summed over all of the coin's pools, using the same
  threshold as the snapshot rule.
- **Stopped, but date unknown:** the snapshots say the coin is dead, but no trade history was found.
  These coins are interval-censored in (0, t_end]. Keep them in Stage 1 descriptive counts and the
  2-year AUROC. Exclude them from the C-index and the category metrics, and report how many there are
  by chain.
- **Categories (fixed in advance; do not tune):**

  | Category | Rule |
  |---|---|
  | A | stopped within 3 months (time < 91 days) |
  | B | stopped after 3–12 months (91 ≤ time < 365) |
  | C | stopped after more than 12 months but before t_end |
  | D | still trading at t_end (censored) |

### 3.1 Sources for the last active day (Aarish, Days 1–3)

Test each source on 100 coins before scaling up, and record coverage and cost.

1. **Dune (main source for all coins).** Use `dex.trades`, which covers the EVM chains including
   Ethereum, BNB Chain and Base, and `dex_solana.trades`, which covers Solana.
   - Query daily USD volume per token from 2024-10-01 to t_end, and take the last day with at least
     USD 100 of volume.
   - Pass coin addresses in chunks, either inline `VALUES` lists or an uploaded table if the plan
     allows it.
   - **Budget:** a new account gets a trial of Plus features with 2,500 credits for about 7 days.
     After that, free access is view-only. Run the 100-coin test, note the credits it used,
     extrapolate to 20,692 coins, and **ask Aarish before running the full query.**
   - Check the column names (`token_bought_address`, `token_sold_address`, `amount_usd`,
     `block_time`, and the Solana `*_mint_address` versions) in the Dune docs before writing the
     query.
2. **GeckoTerminal public API (free, cross-check).** Daily OHLCV per pool is free for the **last 6
   months only**; older data needs a paid plan.
   - Use it for coins whose pools appear in the DEX Screener snapshots, to check Dune's last active
     day when it falls within the last 6 months.
   - The rate limit is roughly 30 calls per minute (check the current docs), so cache every response
     and make the collector resumable.
3. **The MemeChain authors (ask on Day 1).** The paper says they collected transaction timestamps up
   to mid-January 2025, but the Zenodo release does not include them. Mid-January 2025 is exactly the
   3-month cut-off, so this data alone would settle category A. Email them to ask for it; it doesn't
   matter if they don't reply.

**Fallbacks if Dune is not viable** (decide by the Day 3 checkpoint):
- **(a)** Use exact dates where GeckoTerminal or the authors' data provide them. Treat every other
  coin as interval-censored, and present the time-to-event analysis on the coins with known dates,
  stating the coverage clearly.
- **(b)** If coverage is too low, keep the 2-year label as the main result and present it honestly as
  the first step towards survival analysis. Report Kaplan–Meier curves only where dates are known.

Never guess dates.

## 4. Data contracts

Everyone codes against these. Paths are relative to `cfg.root`, i.e. `project_data/` on Drive.

**`cache/survival.csv`** (one row per cohort coin; owner Aarish)

| Column | Meaning |
|---|---|
| `token_id` | `<chain>:<address>`, as in the master table |
| `chain` | solana, bsc, ethereum or base |
| `entry_date` | 2024-10-15 |
| `end_date` | the date of snapshot A |
| `last_active_date` | the last day with at least USD 100 of volume; empty if unknown |
| `event` | 1 = stopped trading, 0 = still trading at end_date |
| `time_days` | last_active_date − entry_date if event = 1; end_date − entry_date if event = 0; empty if the date is unknown |
| `date_known` | True or False |
| `date_source` | dune, geckoterminal, authors, snapshot or none |
| `category` | A, B, C or D; empty if the date is unknown |
| `alive_snapshots` | True if both snapshots meet the trading thresholds |

**`cache/splits.csv`** (existing file, same columns): `token_id`, `site_group`, `split` (train, val or test). Coins sharing a website stay
in one group. Stratify by `category`. The test set is half of the coins with readable website text,
the validation set is 300 coins, and the rest is training data. Coins with an unknown date are left
out of Stage 2.

**`outputs/predictions/<model>.csv`** (one file per model and setting, for the val and test coins)

| Column | Meaning |
|---|---|
| `token_id` | as above |
| `split` | val or test |
| `p_A`, `p_B`, `p_C`, `p_D` | probabilities that sum to 1 |
| `score` | expected category index = 0·p_A + 1·p_B + 2·p_C + 3·p_D (higher = predicted to last longer) |
| `model`, `setting` | e.g. `qwen2.5-7b`, `rag` |
| `parse_ok` | False if the model's answer couldn't be read; keep these rows and count them |

The Cox baseline writes the same file. Its `score` is minus the partial hazard, and `p_*` can be
derived from the predicted survival function at 91 days, 365 days and t_end.

**Synthetic data:** `memesurv/demo.py` must generate a fake `survival.csv` with all four categories,
so everyone can build and test before `labels-v1` exists.

## 5. Models (Stage 2)

All language models get the same prompt: the coin's name, up to 350 words of website text, and a
multiple-choice question with four options:
- A) stops trading within 3 months
- B) after 3–12 months
- C) after more than 12 months but before November 2026
- D) still trading in November 2026

The answer is one letter. Read the next-token probabilities of A, B, C and D and normalize them.

| Model | Setup | Owner |
|---|---|---|
| Indicator baseline | Cox proportional hazards model on the 17 indicators, trained on the train split (`lifelines`) | Aarish |
| FinBERT | Fine-tuned 4-class head, with class-weighted cross-entropy and early stopping on validation C-index. Built from the course FinBERT notebook | Dhwani |
| FinGPT, zero-shot | Llama-2-7B with the course notebook's FinGPT LoRA adapter (`FinGPT/fingpt-mt_llama2-7b_lora`), 4-bit | Arora |
| **FinGPT, LoRA fine-tuned** (instructor's suggestion) | QLoRA in 4-bit on a T4. Continue training the FinGPT adapter on the train split with the same prompt, with the loss on the answer letter only. Time it on 50 examples first, with sequence length ≤ 768 | Dhwani |
| Qwen2.5-7B-Instruct | 4-bit, in three settings: zero-shot; ICL with 8 fixed training examples (2 per category); RAG with the 5 most similar training websites (all-MiniLM-L6-v2) and their categories | Arora |
| Indicators + text | Rank-average of the Cox score and the best text model's score | Aarish |
| Extensions, if time allows | FinMA-7B zero-shot (Colab). Llama-3.3-70B on the Groq free tier, which returns no probabilities, so ask for JSON probabilities for A–D that sum to 100 and parse them | Arora |

### 5.1 Look-ahead leakage controls (round-2 feedback)

Oliver: "If you ask a model trained in 2026 about memecoins from 2026, it may know whether the coin
survived or not. Perhaps you can date the models you use."

**Rule:** only use models whose training data ends before the follow-up starts (2024-10-15). Never
use newer models (e.g. Qwen3, Llama 4, or any current chat assistant) as predictors.

| Model | Release / data cutoff (from model cards) | Overlap with follow-up (Oct 15, 2024 – Nov 2026) |
|---|---|---|
| FinBERT (Araci, 2019) | 2019 | none |
| FinGPT (Llama-2-7B base + FinGPT adapter) | Llama 2 pretraining data ends Sep 2022, tuning data Jul 2023; check the adapter's release date on its model card | none expected; record the adapter date |
| FinMA-7B (LLaMA-1 base; PIXIU, 2023) | 2023 | none |
| Qwen2.5-7B-Instruct | released Sep 19, 2024 (before t0) | none: it was released before follow-up began |
| Llama-3.3-70B (Groq, extension) | pretraining data ends Dec 2023; released Dec 6, 2024 | possible at most for Oct 15 – Dec 6, 2024 during post-training; flag it in the report |
| all-MiniLM-L6-v2 (RAG embeddings) | 2021 | none |

Checks:
- Record each model's exact Hugging Face revision, release date and stated data cutoff in
  `outputs/model_dates.md`.
- Run the name-masking ablation on the best LLM: the coin name and symbol are replaced by `[COIN]`
  (`docs/SYSTEM.md`). It measures how much the model relies on prior knowledge of the coin name, the
  "distraction effect" in Glasserman and Lin (2023).
- Inputs are fixed at October 2024: the MemeChain market snapshot and saved websites.
- Labels from 2025–26 reach models only through training coins (fine-tuning, ICL, RAG). Test coins
  never do.

### 5.2 System diagram and toy example

See `docs/SYSTEM.md`. It goes into the slides (Oliver asked for it).

## 6. Evaluation and checks

**Metrics**
- **Primary:** Harrell's C-index on `time_days` and `event`, with 95% bootstrap CIs (2,000
  resamples). Report paired differences against the baseline (Q1) and between the Q2 and Q3 pairs.
- **Secondary:**
  - category accuracy, macro-F1 and a confusion matrix
  - the 2-year AUROC (D vs not D), for continuity with the outline
  - the share of category-D coins that land in each model's top 20% by score
- **Stage 1:** Kaplan–Meier curves by chain and launch cohort (log-rank tests). Cox model with
  five-fold CV C-index, hazard ratios with CIs, and a proportional-hazards check
  (`CoxPHFitter.check_assumptions`).

**Checks.** Each one must pass and be written down in `outputs/checks.md`.

| Area | Check |
|---|---|
| Cohort | 20,692 coins; the chain counts above; inputs come only from the Oct 2024 data |
| Labels | Every cohort coin has `alive_snapshots`. If event = 0, then `alive_snapshots` = True. entry_date < last_active_date ≤ end_date. Date coverage reported by chain and source |
| Audit | 50 random coins (seed 42), split 17 / 17 / 16 across the team. Look each up by hand on DEX Screener or GeckoTerminal and record whether it agrees with our label and date. Report the agreement rate |
| Sensitivity | Thresholds USD 50 / 500 and USD 250 / 2,500: report how the category counts and the main C-index change |
| Splits | No website group in two splits; categories stratified; test ≈ 50% of website coins; val = 300; cut-offs never changed after seeing the test set |
| Models | Identical prompts across models. Probabilities sum to 1. Parse failures counted. Seeds fixed. No test coin in ICL examples, the RAG pool or training data. Fine-tuning uses train only, with early stopping on val. Every model's release date and data cutoff recorded in `outputs/model_dates.md`; none after 2024-10-15 except Llama-3.3, which is flagged. Name-masking ablation run on the best LLM |
| Metrics | The C-index function matches `lifelines.utils.concordance_index` on toy data. Shuffled scores give C ≈ 0.5. Bootstraps are paired. The results table is regenerated from `outputs/predictions/` files only |
| Reproducibility | `pytest -q` passes; `python run.py demo` runs end-to-end; notebooks run top to bottom |
| Reporting | Every number on a slide traces to `outputs/results.csv`, `outputs/stage1/*` or `outputs/checks.md` |

## 7. Week plan (Mon Nov 23 – Sun Nov 29)

Aarish takes the hardest part: the survival-time pipeline (finding when each coin stopped trading,
building the survival labels and splits, the survival analysis, and integrating everyone's results).

| Day | Aarish (survival pipeline, integration) | Dhwani (fine-tuned models, presentation fixes) | Arora (prompted LLMs) |
|---|---|---|---|
| **Mon 23** | Run snapshot B. Send the replies to Oliver and ask for a meeting. Email the MemeChain authors. Merge the **shared scaffolding** by evening: data contracts, synthetic survival data in `demo.py`, `memesurv/survival.py` (C-index, bootstrap, Kaplan–Meier, Cox wrappers) and tests | Run the demo. Set up FinBERT as a 4-class model on synthetic data. Run the QLoRA smoke test on 20 examples on a T4 and time it | Run the demo. Build the multiple-choice prompt and the A–D letter-probability scoring in `prompts.py` / `lm.py`; test Qwen zero-shot on 50 synthetic coins |
| **Tue 24** | Dune test on 100 coins: coverage and credits. **Decision point:** run the full query, or move to a fallback. GeckoTerminal collector with caching and resume | FinBERT training loop with early stopping on val C-index. FinGPT-LoRA training script | ICL example selection (2 per category, from train); RAG retrieval of the 5 nearest training websites |
| **Wed 25** | Build `survival.csv`. Run the coverage report, the audit sheet and the website text extraction, and make the category-stratified splits. **Tag `labels-v1`.** Team checkpoint (30 min) | Audit 17 coins. Prepare the dataset excerpt (cell in `docs/tasks/DHWANI.md`) | Audit 17 coins. Dry run of every setting on 50 real coins once `labels-v1` exists |
| **Thu 26** | Stage 1: Kaplan–Meier by chain and cohort, log-rank tests, the Cox model with CV C-index and the proportional-hazards check. Cox baseline predictions for Stage 2 | Real runs: FinBERT (train → val/test), FinGPT-LoRA training | Real runs: Qwen zero-shot, ICL and RAG, and FinGPT zero-shot on val and test. Fill in `outputs/model_dates.md` (§5.1) |
| **Fri 27** | Evaluation module: C-index with paired bootstraps, category metrics, 2-year AUROC, Indicators + text, sensitivity analysis. Audit 16 coins | FinGPT-LoRA predictions on val and test. Slides: add the instructor's presentation fixes (`PROF_FEEDBACK.md` rows 1–4, 6, 9, 12), plus the system diagram and toy example from `docs/SYSTEM.md` | **Name-masking ablation** on the best LLM (§5.1). Groq Llama-3.3-70B, plus FinMA if time allows. Error analysis: 8 coins each of "lasted longer than predicted" and "failed sooner than predicted" for the best model |
| **Sat 28** | Integration: merge all files in `outputs/predictions/`, run `03_results`, make figures and tables, write `outputs/checks.md` | Review the integration results; draft the slides for methods and data | Review the integration results; draft the slides for results and error analysis |
| **Sun 29** | **Freeze.** Full checks from a clean run. Independent review pass. Tag `results-v1`. | Final check of the slides against `results.csv` | Final check of the slides against `results.csv` |

Dec 1–6 is for slides, rehearsal and buffer. Presentations are on Dec 7 or Dec 9.

## 8. Risks and fallbacks

| Risk | Sign | Fallback |
|---|---|---|
| Dune is too expensive or doesn't cover some DEXs | The 100-coin test uses too many credits, or coverage is below 80% | §3.1 fallbacks (a) and (b), decided at the Wed checkpoint |
| Category D is tiny (about 2% in the pilot) | Fewer than 30 D coins in the test set | Report the C-index (D isn't needed for it) and widen the CIs; never merge categories after seeing the test set |
| QLoRA doesn't fit or is too slow on a T4 | The smoke test runs out of memory, or more than 3 hours per epoch | Shorter sequences (512), LoRA r=8, half the training data; if it still fails, report FinGPT zero-shot only and say why |
| Colab session limits | Runs get cut off | Every runner caches per coin and resumes, as the current code already does |
| Groq rate limits | 429 errors | Skip it; Llama is an extension |

## 9. Setup for the team

- **Shared data:** Aarish shares the Drive folder `memecoin_survival/project_data` with the team.
  Each person adds a shortcut to their own Drive, which avoids repeating the 710 MB download and the
  snapshots.
- **Code on Colab:** clone the repo into `/content/memecoin-survival` using a fine-grained GitHub
  token stored in Colab Secrets as `GH_TOKEN` (read access to this repo only). Point
  `P.setup(root=...)` at the shared `project_data` folder. Updating the notebooks' first cell to do
  this is a Day 1 task for Aarish.
- **Secrets:** `GROQ_API_KEY`, `DUNE_API_KEY` and `GH_TOKEN` go in Colab Secrets or the local
  environment, never in the repo.

## 10. Literature to add for the final presentation (round-2 feedback: Related Literature 9/15)

Oliver: "I think you misunderstood what survival analysis is." Ground the methods in the standard
survival-analysis references and in prior work on crypto "dead coins". Verify every entry before
citing it.

| Topic | Reference |
|---|---|
| Survival analysis | Kaplan, E. L., and Meier, P. (1958). Nonparametric estimation from incomplete observations. *JASA*, 53(282). |
| Survival analysis | Cox, D. R. (1972). Regression models and life-tables. *JRSS Series B*, 34(2). |
| Survival analysis | Harrell, F. E., et al. (1982). Evaluating the yield of medical tests. *JAMA*, 247(18). This is the C-index. |
| Crypto lifetimes | Gatabazi, P., Kabera, G., Mba, J. C., Pindza, E., and Melesse, S. F. (2022). Cryptocurrencies and tokens lifetime analysis from 2009 to 2021. *Economies*, 10(3), 60. Uses Kaplan–Meier and Cox models on coin lifetimes; the closest prior survival analysis. |
| Crypto lifetimes | Fantazzini, D. (2022). Crypto coins and credit risk: Modelling and forecasting their probability of death. *Journal of Risk and Financial Management*, 15(7), 304. Compares definitions of a "dead coin". |
| Crypto lifetimes | Feder, A., et al. (2018). The rise and fall of cryptocurrencies. *WEIS 2018*. The first formal definition of a dead coin. |
| Look-ahead bias | Glasserman, P., and Lin, C. (2023). Assessing look-ahead bias in stock return predictions generated by GPT sentiment analysis. arXiv:2309.17322. Covers look-ahead bias, the distraction effect, and anonymization, which is the basis for our name masking. |
| Look-ahead bias | Sarkar and Vafa (2024), on lookahead bias in pretrained language models, and the ChronoBERT / ChronoGPT paper (arXiv:2502.21206), which trains chronologically consistent LLMs. Related work on dating models; confirm the full citations. |
