# Do Meme Coins Last? Two Years, Two Studies

**CMPT 419/983x - Fintech & AI (Simon Fraser University)**
Team: Aarish Kapila, Dhwani Patel, Arora · Instructor: Prof. Oliver Schulte

This repository tracks October 2024 meme coins for ~25 months through November 2026 using **two strictly separate studies** built on free, verifiable public data. Both studies start from the same published October 2024 cohort of **20,692 meme coins** ([MemeChain](https://arxiv.org/abs/2601.22185), Mongardini & Mei, 2026) and never mix samples, metrics, or claims.

---

## Study A - Predicting November 2026 Trading Status (`memesurv/`, `study_a/`)

**Question:** Can October 2024 market indicators and verified October 2024 project websites predict which meme coins are still actively trading two years later?

* **Cohort:** 20,692 October 2024 coins across four blockchains (Solana 10,468 · BSC 7,497 · Ethereum 2,107 · Base 620).
* **Outcome (Nov 2026):** Checked **twice** on DEX Screener. A coin counts as still trading if it clears ≥$100 24-hour volume **and** ≥$1,000 liquidity on both checks → **333 / 20,692 (1.61%)**.
* **Leakage fix:** The original dataset's 6,776 HTML files were captured in November 2024 (after the October cutoff). We discarded them and rebuilt **896 verified October 2024 websites** from Common Crawl and the Wayback Machine.
* **Exploratory website split:** Site-grouped **148 train / 300 validation / 448 test** (**20 positive test sites = 4.46%**; exploratory due to small positive count).

### Verified Test Results (`n = 448` test sites, 2,000 paired site-grouped bootstraps)

| Model | Test AP (95% CI) | Test AUROC (95% CI) |
|---|---:|---:|
| **Indicators only (6 Oct features)** | **0.278** (0.107–0.479) | **0.735** (0.605–0.852) |
| Indicators + TF-IDF text | 0.208 (0.069–0.391) | 0.691 (0.562–0.818) |
| FinBERT (fine-tuned text) | 0.110 (0.046–0.269) | 0.614 (0.479–0.745) |
| Indicators + Qwen2.5 (val-selected LM) | 0.080 (0.044–0.169) | 0.634 (0.515–0.758) |
| Qwen2.5 zero-shot (text alone) | 0.041 (0.026–0.073) | 0.449 (0.338–0.567) |
| *Random baseline* | *0.045* | *0.500* |

* **Key finding:** Adding the validation-selected LLM website score to October market indicators **reduced Test AP by −0.199** (`0.278 → 0.080`) and **Test AUROC by −0.101** (`0.735 → 0.634`) due to rank dilution by a near-chance text score. Independently reproduced to ≤`2.3e-16` ([`study_a/fresh_review/fresh_review.json`](study_a/fresh_review/fresh_review.json)).
* *(Separate full-cohort 6-indicator baseline across all 20,692 coins: AP 0.319, AUROC 0.811.)*

---

## Study B - Ethereum Daily Trading Duration & Comebacks (`study_b/`)

**Question:** How long do active Ethereum meme coins trade across Uniswap V2+V3 WETH pools before their first 30-day quiet spell, and what do comebacks look like?

* **Sample:** Random sample of **500** October 2024 Ethereum tokens (seeds 984 + 985; **498** complete, 2 excluded at the V3 300-call cap). **198** tokens were active in week 1 (≥$100 on ≥1 day during Oct 8–14, 2024) and followed day by day for **762 days** (Oct 15, 2024 – Nov 15, 2026).
* **Data & source gate:** Raw Ethereum `Swap` logs via Etherscan + historical ETH/USD prices via DefiLlama. We tested free daily candles from Trading Strategy against 94 complete V2/WETH pools under a pre-registered 5-gate check; it **failed 4 of 5 gates (NO-GO)** - including 127 missed ≥$100 days and mismatches up to $854 vs. $9 - so we rejected it and used exact on-chain swap logs.
* **Pre-registration:** All five Study B phases (`october-persistence`, `october-venues`, `october-expansion`, `october-returns`, and `tradingstrategy-validation`) were pre-registered and SHA-256 locked prior to running analysis.

### Verified Headline Results (`n = 198` active Ethereum tokens, Uniswap V2+V3 WETH pools)

| Metric | Verified Result |
|---|---|
| First 30-day quiet spell (30 consecutive days <$100/day) | **155 events**, **43 right-censored** at day 762 |
| Kaplan–Meier median time to first 30-day quiet spell | **259 days** (95% CI: 193–392; R midpoint 260.5) |
| Tokens with no 30-day quiet spell at 6 mo / 1 yr / 2 yr | **63.1%** (d180) · **45.5%** (d365) · **21.7%** (43/198 at d762) |
| Sensitivity: 14-day / 60-day quiet-spell medians | **160 days** (14-day) · **468 days** (60-day) |
| Post-spell comebacks (≥$100/day after first quiet spell) | **152 / 155 returned** (median gap **16.5 days**; 143/152 had a 2nd spell) |
| Intermittent activity at day 762 (30-day rolling vs. single day) | **45.5%** (90/198) in final month vs. **14.1%** (28/198) on day 762 |
| Single-trade concentration (exactly 1 swap on qualifying day) | **38.2%** of first comeback days · **30.8%** of all post-spell active days *(vs. 13.4% pre-spell and 2.8% in never-quiet tokens)* |
| Post-spell persistence | Median **16** active days across **4** episodes; only **3.5%** of post-spell days qualify |

---

## Scope & Limitations

* **Quiet spell ≠ death:** Study B measures time to a confirmed 30-day quiet spell across **Uniswap V2+V3 WETH pools only**, not permanent coin death or off-venue trading.
* **Single-trade concentration ≠ wash trading:** On-chain `Swap` counts show trade concentration, not trader identity or self-trading intent.
* **No trading backtest:** Raw swap volume without execution prices, slippage, pool reserves, and gas/DEX fees cannot support a realistic profitability backtest.
* **Study A website scope:** The 896-site comparison has 20 positive test sites and is explicitly exploratory.
* **Social-data feasibility check:** An offline review of Arctic Shift `r/memecoins` posts (13,039 posts, Oct–Nov 2024) found 69.9% removed/deleted, heavy Solana focus, and only **1 of 500** Study B tokens matched by contract address.
* **Data excluded from Git:** Raw blockchain swap logs, price caches, frozen dataset tables, the 7.7 GB website archive, the 2.5 GB Trading Strategy download, and API keys are intentionally kept outside version control.

---

## Repository Layout

```text
memesurv/                  Study A Python package (data, labels, features, models, evaluation)
study_a/                   Study A verified summary results, ablations, and independent fresh_review/
study_b/                   Study B scripts, pytest tests, locked pre-registrations, and RESULTS.md write-ups
  october-duration/        Phase 0 diagnostic summary
  october-persistence/     Phase 1 pre-registration & persistence/comeback results
  october-venues/          Phase 2 Uniswap V2+V3 venue expansion (seed 984)
  october-expansion/       Phase 3 pooled 500-token random sample (seeds 984 + 985)
  october-returns/         Phase 4 comeback thinness & single-trade concentration
  tradingstrategy-validation/  Pre-registered 5-gate validation (NO-GO)
docs/
  TEAM_GUIDE.md            Plain-English guide to both studies and verified numbers
  FIXED_HORIZON.md         Study A locked design specification
  PLAN.md                  Original survival-analysis plan
  SYSTEM.md                Prompting, ICL, and RAG system schematic
  PROF_FEEDBACK.md         Instructor feedback log and responses
  presentation/            Publication charts (01–05) and chart generation script
notebooks/                 Study A Colab / exploration notebooks
tests/                     Study A offline unit tests
tools/                     ROCm environment & run scripts
run.py                     CLI entry point (including offline demo)
```

---

## Running Offline Tests

```bash
# Study A offline smoke tests
python -m pip install -r requirements.txt
python -m pytest -q tests
python run.py demo

# Study B offline unit tests (no network calls)
python -m pytest -q study_b/test_october_*.py
```

---

## References

* Mongardini, A., & Mei, A. (2026). *MemeChain: A Dataset of Meme Coins*. arXiv:2601.22185 (Zenodo 18246856).
* Kaplan, E. L., & Meier, P. (1958). Nonparametric estimation from incomplete observations. *Journal of the American Statistical Association*, 53(282), 457–481.
* Gatabazi, P., & Kabera, G. (2022). Survival analysis of cryptocurrencies.
