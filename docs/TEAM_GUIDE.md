# CMPT 983 Meme-Coin Project — Team Catch-Up & Reference Guide

*Last updated: Nov 27, 2026. Plain-English guide for teammates preparing the presentation and final report.*

---

## 1. Quick Glossary (Define Every Term Before Using It on Slides)

- **Meme coin (token):** A joke- or internet-culture digital coin that anyone can launch on a blockchain.
- **Blockchain (Ethereum, Solana, BSC, Base):** A public digital ledger recording every trade permanently.
- **DEX & Pool (e.g., Uniswap V2/V3):** Instead of a company matching buyers and sellers, users trade against automated liquidity **pools** (like vending machines holding a meme coin and **WETH**, Wrapped Ether—Ethereum's main currency).
- **Swap & Daily Volume:** One trade is a **swap**. Daily volume is total USD traded in a UTC day. We call a day **active/qualifying** if volume is **≥$100/day**.
- **Liquidity:** Money sitting in a pool available to trade. Low liquidity causes large price swings (slippage).
- **AP (Average Precision) & AUROC:** Ranking metrics for binary prediction. AUROC = 0.50 is a coin flip, 1.00 is perfect. AP focuses on how well a model ranks the rare positives (here, random guessing scores ~0.045 on the 4.5% test set).
- **Kaplan–Meier curve:** A standard survival-analysis staircase showing the share of coins that have **not yet** had an event by day *t*, properly handling **right-censored** coins (coins that never had the event before our study ended).

---

## 2. The Big Picture: Two Separate Studies

We started from **MemeChain** (Mongardini & Mei, 2026), a published October 2024 snapshot of **20,692 meme coins** (10,468 Solana, 7,497 BSC, 2,107 Ethereum, 620 Base), and tracked what happened through **November 2026** (~25 months).

Because of real-world data constraints (explained below), we split the project into **two strictly separate studies**—never merge their samples or claims:

| | **Study A: Two-Year Status Prediction** | **Study B: Ethereum Trading Duration & Comebacks** |
|---|---|---|
| **Question** | Using Oct 2024 market stats + verified Oct 2024 websites, can we predict who passes two Nov 2026 DEX Screener checks—and do LLMs help? | Among Ethereum meme coins active in Oct 8–14, 2024, how long until a first 30-day quiet spell (<$100/day)—and are comebacks sustained or single-trade blips? |
| **Scope** | 20,692 coins (4 chains); 896-coin verified website cohort (448 test) | 500 random Ethereum tokens (498 complete; 198 entry-active), Uniswap V2+V3 WETH venues |
| **Data** | Oct 2024 MemeChain features, Wayback + Common Crawl HTML, two Nov 2026 DEX Screener snapshots | Two full years of raw on-chain Etherscan V2 `Swap` logs (Oct 8, 2024 – Nov 15, 2026) + DefiLlama ETH prices |
| **Status** | Complete on AMD ROCm; independently verified | Phases 1–4 complete & independently verified (all rules pre-registered before running) |

---

## 3. Data Challenges We Solved (Great Material for the Methods Slide)

1. **Website timestamp leakage (Study A):** All 6,776 HTML files released with MemeChain had **November 2024** archive modification dates, so October capture wasn't proven. We withheld them and independently rebuilt **896 verified October 2024 UTC-month pages** from Common Crawl (all 2,903 candidate URLs) + bounded Wayback Machine checks (first 1,500 URLs in seeded order), grouped strictly by website so no site or text crossed train/val/test.
2. **Pre-packaged candle shortcut failed (Study B):** To test expanding cheaply to BSC, we ran a pre-registered validation of **Trading Strategy's** free daily candles against 94 complete Ethereum V2/WETH pools → **NO-GO** (failed 4 of 5 gates: missed 9.1% of swap days and 127 ≥$100 days, undercounted swaps on 22% of days, and had 26 large volume mismatches up to $854 vs $9.41—even though the 30-day median happened to match on busy pools). We did not establish a reproducible $0 four-chain route, so Study B went deep on Ethereum raw logs instead.
3. **Selection & censoring discipline (Study B):** Earlier exclusions of capped/ambiguous pools biased durations downward (183 → 204 → 207 → 259 days). Completing full histories on a random sample drawn independently of Nov 2026 listings removed that bias.

---

## 4. Study A Results: Status Prediction (Exploratory)

- **Two-check November 2026 outcome (all 20,692 coins):** Passed a check if any listed pool had **≥$100 24h volume** and **≥$1,000 liquidity** on both Check A (Nov 15/16 UTC) and Check B (Nov 23). Only **333 (1.61%)** passed both (405 at $50/$500; 259 at $250/$2,500; 18,840 had no pool returned).
- **Full-cohort market baseline (separate from Q1):** Six October market/deployment indicators (5 site-grouped folds, no website features) reached **AP 0.319** and **AUROC 0.811**.
- **Website holdout (Q1–Q3, exploratory — 148 train / 300 val / 448 test; 20 positive test sites = 4.46%):**
  Validation AP selected `qwen_zero` before test evaluation (all models pre-date Oct 15, 2024 to prevent look-ahead leakage; 2,000 paired site-group bootstrap draws):

| Model | Test AP (95% CI) | Test AUROC (95% CI) |
|---|---:|---:|
| **Indicators (6 Oct market features)** | **0.278** (0.107–0.479) | **0.735** (0.605–0.852) |
| Indicators + TF-IDF | 0.208 (0.069–0.391) | 0.691 (0.562–0.818) |
| FinBERT (fine-tuned) | 0.110 (0.046–0.269) | 0.614 (0.479–0.745) |
| Indicators + selected LM (`qwen_zero`) | 0.080 (0.044–0.169) | 0.634 (0.515–0.758) |
| Qwen2.5-7B zero-shot alone | 0.041 (0.026–0.073) | 0.449 (0.338–0.567) |

- **Key paired differences:** Adding `qwen_zero` to indicators **lowered** AP by **−0.199** (−0.383 to −0.033) and AUROC by **−0.101** (−0.186 to −0.009). FinGPT vs Qwen, FinBERT vs Qwen, ICL, RAG, body-withheld, and name-masking intervals all spanned zero.
- **Plain-English takeaway:** Simple October market numbers carry real predictive signal. Blending in the selected LLM score hurt performance because the score was near random chance on test (AP 0.041) and diluted the indicators in the equal-weight rank average. This shows text did not help *on this split*—not that text can never help.

---

## 5. Study B Results: Ethereum Duration & Comebacks (Uniswap V2+V3 WETH)

- **Sample:** 500 random Ethereum tokens from the 2,107-coin frame (excluding 126 early-probe tokens). **498 complete** (2 excluded at V3's 300-call cap). **198** had ≥1 qualifying (≥$100) day in the entry week (Oct 8–14, 2024) and were followed **762 days** (Oct 15, 2024 – Nov 15, 2026).
- **Time to first confirmed 30-day quiet spell (n = 198; 155 events, 43 right-censored at day 762):**
  - **Median:** **259 days** (~8–9 months; 95% CI **193–392**, lifelines convention; R midpoint 260.5).
  - **Still without a 30-day quiet spell (exact proportions, Wilson 95% CIs):** **63.1%** (125/198) at 6 months, **45.5%** (90/198) at 1 year, and **21.7%** (43/198) at the 2-year cutoff.
  - **Robustness:** 14-day median **160**, 60-day **468**; $95/$105 thresholds **270** / **262**; V2-only **259** (n=193; V3 carried 0 volume for 327/397 active tokens); ≥2 swaps/day **244** (n=183).
- **Comebacks happen almost every time—then fade again:**
  - **152 of 155** tokens that hit a 30-day quiet spell later had another ≥$100 day (median **16.5 days** after confirmation).
  - **143 of those 152** confirmed another 30-day quiet spell (median **49–50 days** after returning).
- **Are comebacks sustained trading or blips? (Phase 4, pre-registered):**
  - **Recurring, not one-off flukes:** Returning tokens logged a median of **16** post-spell ≥$100 days (IQR 6–32; only 10/152 had just 1 day) across a median of **4** return episodes.
  - **Yet sparse:** Only **3.4%–3.5%** of post-spell days actually reached ≥$100 (at day 762, **45.5%** had a ≥$100 day in the prior 30 days, while **14.1%** qualified on day 762 itself).
  - **Heavily single-trade concentrated:** **38.2%** of first return days and **30.8%–31.0%** of all post-spell ≥$100 days came from **just 1 swap** (top swap ≥80% of daily WETH on **54.6%** / **45.8%–46.0%** of days)—vs. **13.4%–13.5%** pre-spell and **2.8%** among the 43 tokens that never went quiet.
- **Why short inactivity flags mislead:** A MemeChain-style 1-month inactivity check (Dec 16, 2024 – Jan 15, 2025) flagged 48 previously active tokens across the 498 sample—and **46 of 48** traded again (27 later ≥$100/day). Likewise, **42%** (125–126/300) of entry-week non-eligible tokens still had ≥1 later ≥$100 day (median 7 days).

---

## 6. Strict Wording Rules for Slides & Write-Up

1. **Keep Study A and Study B separate**—never mix their numbers or claims.
2. **Never call a quiet spell "death"**, and **never call 259 days a "coin lifetime"**—always say **"across Uniswap V2+V3 WETH venues"**.
3. **Never call single-swap days "wash trading" or "one trader"**—our logs do not identify wallets or intent; say **"single-trade concentration"**.
4. **Say "we did not establish a reproducible $0 four-chain route"** (never "no $0 route exists").
5. **Trading / backtesting & social sentiment:** Our swap logs record WETH volume rather than token execution prices, buy/sell direction, or slippage (so no simulated PnL backtest), and our text data are verified Oct 2024 websites rather than Reddit/Twitter streams. Both belong under **Limitations / Future Work**.

---

## 7. Where We Stand & Remaining Checklist

- **Done:** Study A AMD run + independent replay; Study B Phases 1–4 + Trading Strategy NO-GO + independent offline audit; PR #23 updated; professor confirmed Kaplan–Meier + comebacks framing.
- **Remaining:**
  - Build the 15-minute presentation slides & charts from this guide (Dhwani, Arora, Aarish).
  - Agree team AI-use disclosure wording and decide on the 50-row Study A manual audit.
  - Rerun Study A repo tests + offline demo cleanly at `6d12072` before any `results-v1` tag; back up Study B artifacts (stored outside git on Aarish's Mac; raw logs/keys never go to GitHub).

## Key References
- Mongardini & Mei (2026), *MemeChain*: https://arxiv.org/abs/2601.22185
- Kaplan & Meier (1958), *Nonparametric Estimation from Incomplete Observations*: https://doi.org/10.1080/01621459.1958.10501452
- Gatabazi & Kabera (2022), *Cryptocurrencies and Tokens Lifetime Analysis from 2009 to 2021*: https://doi.org/10.3390/economies10030060
