# CMPT 983 Presentation Script & Beginner Catch-Up Guide

**Target length:** 15 minutes total (~13.5–14 minutes speaking + 1 minute buffer)  
**Deck:** `CMPT983_Memecoin_Presentation.pptx` (11 slides)  
**Audience:** Computer science / ML classmates and professor (assume **no prior crypto background**).

---

## 0. Two-Minute Beginner Catch-Up (Read This First!)

If you are picking up this project with zero crypto background, here is every concept you need in everyday English:

- **Meme coin (token):** A joke- or internet-culture-themed cryptocurrency (like Dogecoin or Pepe) that anyone can launch in minutes. Thousands exist; most fade out quickly.
- **Blockchain (Ethereum, Solana, BSC, Base):** Think of four separate **public digital ledgers** (like four separate stock markets). Every trade on Ethereum is permanently written to Ethereum's ledger.
- **DEX & Pool (Uniswap V2 / V3):** Unlike the NYSE or Coinbase (a company matching buyers and sellers), a **decentralized exchange (DEX)** uses automated vending-machine smart contracts called **pools**. A pool holds two things—say, a meme coin and **WETH** ("Wrapped Ether," Ethereum's main currency, worth $1-for-$1 the same as ETH). Uniswap V2 and V3 are simply Version 2 and Version 3 of the most popular DEX on Ethereum.
- **Swap, Daily Volume, and Liquidity:**
  - A **swap** is one trade against a pool.
  - **Daily volume** is the total dollar value of all trades in a day (our active cutoff is **≥$100/day**).
  - **Liquidity** is the pool of money sitting in the vending machine ready to trade. Low liquidity means even a small trade moves the price sharply (**slippage**).
- **DEX Screener:** A free aggregator website (like Yahoo Finance for meme coins) that shows live snapshots of active pools.
- **AP (Average Precision) & AUROC (Study A metrics):** Ways to score how well a model ranks rare winners above non-winners.
  - **AUROC:** `0.50` = coin flip, `1.00` = perfect.
  - **AP:** Focuses tightly on the rare positives. When only `4.5%` of test coins are positive, random guessing scores `0.045`, so `0.278` is roughly **6× better than guessing**.
- **Kaplan–Meier Curve & Right-Censoring (Study B metric):** A standard survival-analysis staircase chart showing what share of coins have **not yet** had an event (here, a 30-day quiet spell) by day *t*. It properly handles **right-censored** coins—the 43 coins that *never* went quiet before our study ended on Nov 15, 2026—without dropping them or pretending they stopped on the final day.
- **Pre-registration:** Locking our exact rules in a read-only file with a cryptographic fingerprint (SHA-256) and UTC timestamp *before* running any analysis, so we cannot cherry-pick rules after peeking at results.

### The Golden Separation Rule
Our project has **two separate studies** on the same starting cohort (20,692 meme coins from October 2024, published in *MemeChain*, Mongardini & Mei 2026):
- **Study A (Prediction, 4 chains):** Can Oct 2024 market stats + verified Oct 2024 archived websites (read by LLMs) predict which coins are still actively listed in Nov 2026?
- **Study B (Ethereum Duration & Comebacks):** Among active Ethereum meme coins, how long until a first 30-day quiet spell (<$100/day across Uniswap V2+V3 WETH pools)—and when they trade again, are comebacks sustained trading or single-trade blips?

**Never mix their numbers or claims.** Never call a quiet spell **"death"**, never call Study B's 259-day median a **"coin lifetime"**, and never call single-swap days **"wash trading"** or **"one trader"**.

---

## 1. Suggested 3-Speaker Split (~14:00 Speaking)

| Speaker | Slides | Time | Focus |
|---|---|---:|---|
| **Speaker 1 (e.g., Dhwani)** | Slides 1–4 | ~5:00 | Questions, 60-sec crypto basics, MemeChain cohort, and Data Challenges & Fixes |
| **Speaker 2 (e.g., Arora)** | Slides 5–6, 10 | ~3:45 | Study A (status prediction + LLM website test) and Limitations / Future Work |
| **Speaker 3 (e.g., Aarish)** | Slides 7–9, 11 | ~5:15 | Study B (Ethereum Kaplan–Meier duration, comebacks, blips vs. revivals) and Takeaways |

*(If one person or two people present, the exact same flow works seamlessly.)*

---

## 2. Slide-by-Slide Spoken Script & Context

### Slide 1 — Title & Our Two Separate Questions (`0:45`)
- **Context:** Sets expectations immediately so the audience knows why there are two distinct studies and won't confuse prediction metrics with survival curves.
- **What to say:**
  > "Hi everyone—today we're presenting our study of October-2024 meme coins followed over two years through November 2026. Rather than force everything into one messy question, we ran **two separate studies** on the same starting cohort. First, **Study A** asks a prediction question across four blockchains: can October 2024 market data and archived project websites—read by language models—predict which coins are still actively listed two years later? Second, **Study B** zooms in on raw Ethereum blockchain logs to ask a behavior question: how long do active meme coins trade before hitting a 30-day quiet spell, and do they actually stay quiet afterward?"
- **Don't say:** Don't say "we predict when meme coins die."

---

### Slide 2 — Crypto & Metrics in 60 Seconds (`1:15`)
- **Context:** Directly addresses Prof. Schulte's feedback (*define every term before using it*). Gets non-crypto listeners completely comfortable in one minute.
- **What to say:**
  > "Before we show any data, here's all the crypto vocabulary you need in 60 seconds. A **blockchain** like Ethereum is just a public digital ledger that records every trade permanently. Meme coins mostly trade on **decentralized exchanges** like **Uniswap**, where automated **pools** act like vending machines swapping the meme coin for Ethereum's main currency, **WETH**. One trade is a **swap**, and we call a day 'active' when a coin's pools see at least **$100 in daily volume**. One crucial point: if a coin goes quiet on Uniswap for 30 days, we call that a **quiet spell**, never 'death'—because as you'll see, almost all of them trade again later. Finally, we evaluate prediction in Study A using **AP** and **AUROC**, and time-to-quiet-spell in Study B using **Kaplan–Meier** survival curves."
- **Visual cue:** Gesture briefly across the 4 boxes left-to-right.

---

### Slide 3 — Starting Dataset & Two-Year Study Design (`1:00`)
- **Context:** Introduces *MemeChain* (Oct 2024) *before* any results (another specific request from Prof. Schulte's Round-1 feedback) and explains why the window is ~25 months.
- **What to say:**
  > "Both studies start from **MemeChain**, a published October 2024 snapshot of **20,692 meme coins** across four chains: Solana, BSC, Ethereum, and Base. That gives us a 25-month follow-up through November 2026. Notice how the two studies complement each other: Study A uses October market snapshots, archived websites, and two November 2026 listing checks across all four chains. Study B draws a clean random sample of 500 Ethereum tokens and pulls every single raw trade receipt directly from the Ethereum blockchain over all 762 follow-up days—completely independent of whether the coin was still listed in November 2026."

---

### Slide 4 — Data Challenges & How We Overcame Them (`2:00`)
- **Context:** This is one of your strongest slides for a graduate CS course—it shows scientific rigor, skepticism of messy real-world data, and concrete engineering discipline.
- **Chart on screen:** `02_study_b_cohort_and_ts_gate.png`
- **What to say:**
  > "Getting clean, leakage-free crypto data on a **$0 budget** turned out to be half the project. We hit three major challenges and built strict checks to solve each one.
  >
  > **First, website timestamp leakage in Study A.** All 6,776 HTML files bundled with MemeChain had November 2024 modification timestamps—so we couldn't prove they were captured in October. Rather than risk look-ahead leakage, we withheld them and independently rebuilt **896 verified October 2024 pages** from Common Crawl and the Wayback Machine, grouped strictly by website so no site or text ever crossed train, validation, and test.
  >
  > **Second, a tempting data shortcut failed our validation gate in Study B.** To expand cheaply beyond Ethereum, we tested free daily candles from Trading Strategy against 94 of our complete Ethereum pools. As you can see on the right chart, it **failed 4 of 5 locked accuracy gates**—missing 9.1% of trade days, dropping 127 active $100+ days, undercounting trades on 22% of days, and mispricing days by up to $854 versus $9. Remarkably, the 30-day median still happened to match on busy pools—a classic 'endpoint trap' that would have fooled us if we hadn't checked day-level accuracy. We rejected it and stayed honest: we did not establish a reproducible $0 four-chain route, so we went deep on exact Ethereum logs.
  >
  > **Third, selection bias from incomplete histories.** Early exclusions of busy, capped pools pushed our estimated median downward from 183 days to 204, 207, and finally 259 days once we completed **498 of 500** random tokens shown on the left—with every analysis rule locked by SHA-256 hash before running."
- **Don't say:** Don't say "no $0 four-chain route exists"—say "we did not establish a reproducible $0 four-chain route."

---

### Slide 5 — Study A: Two-Year Status & Market Baseline (`1:00`)
- **Context:** Explains the two-snapshot label, the 1.61% survival rate, the full-cohort indicator baseline, and why the website test set is marked **exploratory**.
- **What to say:**
  > "Turning to **Study A**, we checked all 20,692 coins twice on DEX Screener—about a week apart in November 2026—requiring at least **$100 in 24-hour volume** and **$1,000 in liquidity** on both checks. Only **333 coins—1.61%**—passed both checks. Over 18,800 had no listed pool returned at all.
  >
  > Before touching any text, six basic October 2024 market indicators—like market cap, volume, turnover, and token age—already predicted two-year status well across the full cohort, reaching **AUROC 0.811** and **AP 0.319**. To test whether website text adds value, we froze our verified 896-coin October website cohort into 148 train, 300 validation, and **448 test coins**. Because test has **20 positive sites**—above our 20-site floor, but below our 30-site target—we explicitly treat the LLM comparisons as exploratory."

---

### Slide 6 — Study A: Did LLM Website Reading Help? (`1:45`)
- **Context:** Presents the clean negative result on LLMs + explains *why* adding the LLM hurt (rank dilution, not proof text is harmful) and mentions anti-leakage controls (pre-Oct-2024 checkpoints, name-masking, body-withheld).
- **Chart on screen:** `01_study_a_models.png`
- **What to say:**
  > "Here is the main Study A result on the 448 held-out test coins, using only pre-October-2024 model checkpoints so no model had seen future outcomes. We picked the best text model on validation—**Qwen2.5-7B zero-shot**—before ever touching the test set.
  >
  > Look at the top blue bar: the six October market indicators alone achieve **AP 0.278** and **AUROC 0.735**, roughly six times random chance on AP. Now look at the red bar: adding the selected Qwen website score **dropped AP by 0.199 down to 0.080**, and **dropped AUROC by 0.101 down to 0.634**. Why did it get worse? Look at the bottom bar: Qwen reading the websites alone scored **AP 0.041**—basically random chance at 4.5% prevalence. Since our combined score is a fixed equal-weight rank average, blending in a near-random text score diluted the strong market indicators. FinGPT, in-context examples, RAG, and our name-masking and body-withheld controls all stayed statistically indistinguishable from zero. Every metric was independently reproduced with separate code to machine precision."
- **Key nuance:** Emphasize *"text did not help on this split—not proof that text can never help."*

---

### Slide 7 — Study B: How Long Before Going Quiet? (`1:45`)
- **Context:** The centerpiece Kaplan–Meier slide! Explain the staircase curve clearly and emphasize the stable 6-month / 1-year / 2-year percentages alongside the median.
- **Chart on screen:** `03_study_b_km_pooled.png`
- **What to say:**
  > "Now let's switch to **Study B**, our two-year Ethereum trading-duration study across **Uniswap V2 and V3 WETH pools**. Out of 498 complete random Ethereum tokens, **198** were active—at least one $100 day—during our starting week of October 8 to 14, 2024. We followed all 198 for **762 days** through November 15, 2026.
  >
  > This Kaplan–Meier curve tracks how long until a token's **first confirmed 30-day quiet spell**—meaning 30 straight days below $100/day. Because **43 tokens** never hit a 30-day quiet spell by the cutoff, Kaplan–Meier properly keeps them right-censored instead of dropping them.
  >
  > The median time to a first 30-day quiet spell is **259 days**—about 8 to 9 months, with a 95% confidence interval of 193 to 392 days. Notice how flat the blue curve is around 50%—that's why the milestone shares are even cleaner to read: **63%** of active tokens still hadn't had a 30-day quiet spell at 6 months, **45%** at 1 year, and **22%**—43 out of 198—all the way through two full years. And this is robust: shifting the threshold to $95 or $105 barely moves the median (270 and 262 days), V2-only gives the exact same 259-day median, and changing the spell length to 14 or 60 days shifts the curve smoothly as expected."
- **Don't say:** Never say "the average coin lives 259 days." Always specify "first confirmed 30-day quiet spell across Uniswap V2+V3 WETH venues."

---

### Slide 8 — Study B: Quiet Is Not Permanent — Comebacks Over 2 Years (`1:15`)
- **Context:** Sets up the plot twist! Shows why "quiet = dead" is wrong—and why simple 1-month inactivity labels misclassify tokens.
- **Chart on screen:** `04_study_b_daily_active.png`
- **What to say:**
  > "Here was our biggest surprise: **going quiet for 30 days almost never meant trading stopped for good.** Out of the **155** tokens that confirmed a 30-day quiet spell, **152** later had another $100+ day—typically within just **16.5 days**. And then **143 of those 152** went quiet for another 30 days again, typically within 7 weeks.
  >
  > This chart shows why that matters. The blue line tracks what share of our 198 tokens traded $100+ at least once in the **past 30 days**—even at the two-year cutoff, **45%** look active by that rule. Yet the orange line shows how many actually crossed $100 on **that single day**—only **14%**. That gap tells us activity is intermittent, not steady. It also exposes a trap in common 'dead coin' rules: when we applied a MemeChain-style 1-month inactivity flag from mid-December 2024 to mid-January 2025, **46 out of 48** previously active tokens it flagged actually traded again later."

---

### Slide 9 — Study B: Sustained Revivals or Single-Trade Blips? (`1:30`)
- **Context:** Presents Phase 4—the pre-registered answer to the #1 question any listener will ask after Slide 8!
- **Chart on screen:** `05_study_b_returns_blips.png`
- **What to say:**
  > "Once we saw that 152 out of 155 quiet tokens came back, the obvious follow-up question was: **are those real comebacks, or just isolated single-trade blips?** We pre-registered a check on our exact swap logs, and the answer is genuinely nuanced—it's **both**.
  >
  > Look at the right panel first: they are **not** just one-off stray trades. The typical returning token logged **16 more $100+ days** across **4 separate return episodes**—only 10 tokens had just a single comeback day, while 41 had 30 or more.
  >
  > **However**, look at the left panel: those comeback days are far thinner and far more concentrated in a single trade than normal trading. **38.2%** of first return days—and **30.8%** of all post-spell active days—consisted of **literally one swap**, and over half of first return days had a single swap driving ≥80% of daily volume. Compare that to only **13.4%** single-swap days before a coin went quiet, and just **2.8%** among the 43 steady tokens that never went quiet. To be careful, one swap does not prove wash trading or tell us who the trader is—it measures single-trade concentration, showing that post-spell trading is fragile and sporadic."

---

### Slide 10 — Limitations, Trading Risks & Future Work (`1:00`)
- **Context:** Shows scientific maturity AND directly addresses both of Professor Schulte's follow-up questions (trading/backtesting and Reddit/Twitter sentiment) so he sees you thought deeply about them.
- **What to say:**
  > "We want to be upfront about what our data does and doesn't cover.
  >
  > First, **scope**: Study A's website test set is exploratory with 20 positive sites, and Study B covers **Ethereum Uniswap V2 and V3 WETH pools** only through November 2026—not other exchanges, Uniswap V4, or other chains, and never full coin lifetimes.
  >
  > Second, **why we did not run a trading profit backtest**: our Ethereum swap logs capture daily WETH trading volume rather than token execution prices, buy-versus-sell direction, or pool slippage. Even more importantly, our Slide 9 finding is a warning for naive backtests: when 38% of first comebacks are a single trade, slippage, gas fees, and sell-side trades would easily overwhelm paper profits.
  >
  > Third, **social sentiment**: our text study used independently verified October 2024 project websites rather than live Twitter or Reddit streams. To test whether Reddit was viable on a $0 budget, we checked **13,039 archived posts from `r/memecoins` (Oct–Nov 2024)** via Arctic Shift: **70% were removed or deleted spam**, discussion was overwhelmingly Solana (only **17** mentions of Uniswap), and just **1 of our 500 Study B Ethereum tokens** matched by exact contract address (while ticker-only matching collides with unrelated Solana coins sharing symbols). Combining on-chain liquidity events with execution-level data is a strong direction for future work."

---

### Slide 11 — Key Takeaways & References (`0:45`)
- **Context:** Leaves the audience with 3 memorable, crystal-clear takeaways they'll still remember tomorrow.
- **What to say:**
  > "To wrap up, three takeaways from our two studies:
  >
  > 1. **In Study A**, simple October market indicators carried real two-year predictive signal (AP 0.278, AUROC 0.735), while blending in near-chance LLM website scores diluted performance.
  > 2. **In Study B**, active Ethereum meme coins took a median of **259 days** (~8–9 months) to hit a first 30-day quiet spell on Uniswap V2+V3 WETH pools, and **22%** never did in two years.
  > 3. **Quiet is not gone, and data validation matters:** 152 of 155 quiet tokens traded $100+ again, yet nearly a third of post-spell active days came from a single trade—and validating raw blockchain logs caught huge accuracy gaps that free summary candles hid.
  >
  > Thank you—we're happy to take questions!"

---

## 3. Expected Q&A Cheat Sheet (Plain-English Answers)

1. **"Why did you use Kaplan–Meier instead of just taking the average number of days?"**  
   *Answer:* Because 43 of our 198 active coins never had a 30-day quiet spell before our Nov 15, 2026 cutoff. Dropping them would bias durations downward, and pretending they stopped on day 762 would be false. Kaplan–Meier properly treats them as right-censored.

2. **"Could you build a trading strategy or backtest on these comebacks?"**  
   *Answer:* Not reliably from our current swap files—they record WETH volume rather than token execution prices, buy/sell direction, pool reserves/slippage, or gas fees. Also, 38% of first comebacks are a single swap (and in an earlier 6-pool spot check, 4 of 6 single-swap days were *sells*, not buys), so slippage and fees make naive backtests very risky.

3. **"What about Reddit or Twitter sentiment around comebacks?"**  
   *Answer:* Our verified text source was October 2024 project websites (plus undated social-link flags in MemeChain). Historical X/Twitter APIs are paid, and we actually tested a free Reddit archive (13,039 posts from `r/memecoins`, Oct–Nov 2024 via Arctic Shift): 69.9% were removed/deleted spam, `uniswap` appeared in only 17 posts (it's overwhelmingly Solana/pump.fun), and only **1 of our 500** Study B Ethereum tokens (9 of 2,107 Ethereum cohort coins) matched by exact contract address—while matching by ticker symbol (`$SYM`) collides heavily with unrelated Solana coins. So Reddit cannot be cleanly joined to our Ethereum cohort.

4. **"Why did adding Qwen2.5 make Study A's predictions worse? Does that prove websites are useless?"**  
   *Answer:* No—it only shows website text didn't help *here*. Our ensemble is a fixed equal-weight average of percentile ranks, and Qwen2.5 alone performed near random chance on test (AP 0.041 at 4.5% prevalence), so averaging it 50/50 with strong market indicators diluted the ranking.

5. **"Why did you reject Trading Strategy's daily candles if the 30-day median matched (206 vs. 206)?"**  
   *Answer:* Because of the "endpoint trap": Trading Strategy drops low-activity pools and misses 9.1% of trade days (127 active $100+ days) and undercounts swaps on 22% of days. On Ethereum the 30-day median happened to match only because eligible pools are busy by construction—we couldn't trust it on BSC where we have no ground truth.

6. **"Why didn't you study Solana, BSC, or Base in Study B?"**  
   *Answer:* We tested free historical data routes across all four chains, including Trading Strategy candles, and did not establish a reproducible $0 four-chain route that passed our accuracy checks. Rather than mix unverified chains, we collected exact raw on-chain logs for 498 random Ethereum tokens.

7. **"Are those single-swap comeback days wash trading or bots?"**  
   *Answer:* We can't claim that from our logs—our saved rows record block, timestamp, transaction hash, log index, and WETH amount, not wallet identities or trader intent. Even a 2-swap day doesn't prove 2 different humans. That's why we strictly report *single-trade concentration*.

8. **"Why do you keep saying 'quiet spell' instead of 'dead coin'?"**  
   *Answer:* Because 152 of 155 tokens that hit a 30-day quiet spell traded ≥$100 again, and 46 of 48 previously active tokens flagged by a 1-month inactivity window traded again. Calling inactivity "death" is demonstrably misleading on this dataset.

---

## 4. Exact File Traceability (Where Every Number Came From)

| Chart / Slide | Exact Verified Source File(s) |
|---|---|
| `01_study_a_models.png` (Slide 6) | `memecoin-results/amd-review/verified-amd/outputs/model_metrics.csv`, `results.csv`, `fresh_review.json` |
| `02_study_b_cohort_and_ts_gate.png` (Slide 4) | `memecoin-results/source-validation/october-returns/returns_results.json`, `tradingstrategy-validation/validation_primary.json` |
| `03_study_b_km_pooled.png` (Slide 7) | `memecoin-results/source-validation/october-expansion/expansion_results.json`, `ethereum-handoff/median_check_output.txt`, cached logs |
| `04_study_b_daily_active.png` (Slide 8) | `memecoin-results/source-validation/october-returns/daily_active_share.csv`, `returns_results.json` |
| `05_study_b_returns_blips.png` (Slide 9) | `memecoin-results/source-validation/october-returns/returns_results.json` |
