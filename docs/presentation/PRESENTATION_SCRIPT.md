# CMPT 983 Presentation Script & Plain-English Catch-Up Guide

**Target length:** 15 minutes total (~13.5–14 minutes speaking + 1 minute buffer)  
**Deck:** `CMPT983_Memecoin_Presentation.pptx` (11 slides)  
**Audience:** CS / ML classmates and professor (assume **no crypto background**).

---

## 0. Two-Minute Beginner Catch-Up (No Crypto Background Needed)

Read this first if you are new to the project. Every concept used in the talk is explained in plain English below:

- **Meme coin (token):** A joke- or internet-culture digital coin (like Dogecoin or Pepe) that anyone can create in minutes. Thousands exist; most lose interest quickly.
- **Blockchain (Ethereum, Solana, BSC, Base):** Think of four separate **public digital ledgers** (like four separate stock markets). Every trade on Ethereum is permanently recorded on Ethereum's ledger.
- **Automated trading pools (Uniswap & WETH):** Instead of a company like the NYSE matching buyers and sellers, meme coins mostly trade on **Uniswap**, an automated marketplace made of **pools** (like vending machines). Each pool holds a meme coin and **WETH** (Ethereum's main currency, Ether, in a standard tradeable wrapper worth $1-for-$1 the same as ETH). Uniswap V2 and V3 are simply Version 2 and Version 3 of that marketplace.
- **Swap, Daily Volume, and Liquidity:**
  - A **swap** is one trade.
  - **Daily volume** is the total dollar value traded in one day. We call a day **active** if it reaches **$100 or more**.
  - **Liquidity** is the pool of money sitting ready to trade. When liquidity is small, even a modest trade pushes the price sharply (called **slippage**).
- **DEX Screener:** A free public website (like Yahoo Finance for meme coins) that shows live snapshots of active trading pools.
- **AP (Average Precision) & AUROC (Study A scores):** Standard ways to measure how well a model ranks the rare winners above the rest.
  - **AUROC:** `0.50` is a coin flip; `1.00` is perfect.
  - **AP:** Focuses closely on the rare winners. When only `4.5%` of test coins pass, random guessing gets `0.045`, so `0.278` is roughly **6× better than guessing**.
- **Kaplan–Meier curve (Study B chart):** A standard survival-analysis staircase showing what share of coins have **not yet** hit a 30-day quiet spell by day *t*. It properly keeps the **43 coins** that were still going at the end of our 2-year window (**"right-censored"**) instead of throwing them out or guessing when they would go quiet.
- **Locking rules upfront:** Before running any Study B analysis, we wrote down our exact rules and locked the file so we could not change rules after seeing the results.

### Keep the Two Studies Strictly Separate
Both studies start from the same published list of **20,692 meme coins** from October 2024 (*MemeChain*, Mongardini & Mei 2026), followed through November 2026:
- **Study A (Prediction, 4 blockchains):** Using October 2024 market stats and verified October 2024 websites, can language models help predict which coins are still actively listed in November 2026?
- **Study B (Ethereum Duration & Comebacks):** Among Ethereum meme coins actively trading in mid-October 2024, how long before they go quiet for 30 straight days (<$100/day across Uniswap V2+V3 WETH pools)—and when they come back, is it real trading or single-trade blips?

**Wording rules for every speaker:**
- Never mix Study A and Study B numbers.
- Never call a 30-day quiet spell **"death"** and never call 259 days a **"coin lifetime"**—always say **"across Uniswap V2+V3 WETH pools"**.
- Never call single-swap days **"wash trading"** or **"one person"**—our records show trade count and size, not who traded.
- Say **"we did not find a reliable free way across all four chains"** (never "no free route exists").

---

## 1. Suggested 3-Speaker Split (~14:00 Speaking)

| Speaker | Slides | Time | Focus |
|---|---|---:|---|
| **Speaker 1 (e.g., Dhwani)** | Slides 1–4 | ~5:00 | Questions, 60-sec basics, starting dataset, and Data Challenges & Fixes |
| **Speaker 2 (e.g., Arora)** | Slides 5–6, 10 | ~3:45 | Study A (prediction + LLM website test) and Limitations / Future Work |
| **Speaker 3 (e.g., Aarish)** | Slides 7–9, 11 | ~5:15 | Study B (Ethereum duration, comebacks, blips vs. real activity) and Takeaways |

---

## 2. Slide-by-Slide Spoken Script & Context

### Slide 1 — Title & Our Two Separate Questions (`0:45`)
- **Why this slide is here:** Tells the audience up front that there are two separate studies, so nobody confuses the prediction scores with the 2-year Ethereum duration curves.
- **What to say:**
  > "Hi everyone. Today we're presenting our two-year study of October-2024 meme coins, followed through November 2026. Rather than mash everything into one messy question, we ran **two separate studies** on the same starting list of coins.
  >
  > **Study A** asks a prediction question across four blockchains: can October 2024 market numbers and archived project websites—read by language models—predict which coins are still actively listed two years later?
  >
  > **Study B** zooms in on Ethereum's public trade ledger to ask a behavior question: how long do active meme coins trade before going quiet for 30 straight days, and do they actually stay quiet afterward?"
- **Watch out:** Don't say "we predict when meme coins die."

---

### Slide 2 — Crypto & Metrics in 60 Seconds (`1:15`)
- **Why this slide is here:** Defines every single unfamiliar term right at the start so non-crypto listeners stay with us for the rest of the talk.
- **What to say:**
  > "Before we show any results, here is all the background you need in 60 seconds.
  >
  > A **blockchain** like Ethereum is simply a public digital ledger that records every trade permanently. Meme coins mostly trade on **Uniswap**, an automated marketplace where **pools** act like vending machines swapping a meme coin against Ethereum's main currency, **WETH**. One trade is a **swap**, and we call a day 'active' when a coin's pools see at least **$100 in daily volume**.
  >
  > One important rule: if a coin stays under $100 a day on Uniswap for 30 straight days, we call that a **quiet spell**—never 'death'—because as you'll see, almost all of them trade again later. Finally, we score predictions in Study A with **AP** and **AUROC**, and measure time-to-quiet-spell in Study B using **Kaplan–Meier** survival curves."

---

### Slide 3 — Starting Dataset & Two-Year Study Design (`1:00`)
- **Why this slide is here:** Introduces the *MemeChain* dataset before showing any findings and lays out both pipelines side by side.
- **What to say:**
  > "Both studies start from **MemeChain**, a published October 2024 snapshot of **20,692 meme coins** across four blockchains: Solana, BSC, Ethereum, and Base. Following them to November 2026 gives us a 25-month window—all on a **$0 budget**.
  >
  > On the left, **Study A** uses October market numbers, verified October websites, and two November 2026 listing checks across all four chains. On the right, **Study B** picks 500 Ethereum coins at random—without looking at whether they were still listed in 2026—and pulls every single trade directly from Ethereum's public ledger over 762 days."

---

### Slide 4 — Data Challenges & How We Overcame Them (`2:00`)
- **Why this slide is here:** Highlights the real-world data engineering work—catching leakage, testing shortcuts instead of trusting them blindly, and removing selection bias.
- **Chart on screen:** `02_study_b_cohort_and_ts_gate.png`
- **What to say:**
  > "Getting clean, trustworthy data on a **$0 budget** turned out to be half the project. We ran into three big problems and built strict checks to fix each one.
  >
  > **First, website date leakage in Study A.** All 6,776 HTML website files bundled with MemeChain had **November 2024** timestamps, so we couldn't prove they existed in October. Instead of risking future information leaking in, we set them aside and rebuilt **896 verified October 2024 pages** from public web archives—Common Crawl and the Wayback Machine—making sure no website appeared in both training and test.
  >
  > **Second, a tempting data shortcut failed our accuracy check in Study B.** To expand cheaply to other blockchains, we tested free daily summary tables—called 'candles'—from Trading Strategy against 94 of our complete Ethereum pools. As you can see on the right, it **failed 4 of 5 checks**: it missed 9% of trade days, dropped 127 active $100+ days, undercounted trades on 22% of days, and had errors as large as $854 versus $9. The sneaky part? Its 30-day median still happened to match on busy pools—a trap that would have fooled us if we hadn't checked daily accuracy. So we rejected it and went deep on exact Ethereum trade records instead.
  >
  > **Third, missing-data bias.** Early on, skipping our busiest pools because of download limits pulled our median down from 183 days to 259 days once we finished **498 of 500** random coins shown on the left—with all analysis rules locked before running."
- **Watch out:** Say "we did not find a reliable free way across all four chains"—not "no free route exists."

---

### Slide 5 — Study A: Two-Year Status & Market Baseline (`1:00`)
- **Why this slide is here:** Shows how rare 2-year survivors are (1.6%), establishes that basic October market stats already work well, and clearly marks the website test as exploratory.
- **What to say:**
  > "Starting with **Study A**, we checked all 20,692 coins twice on DEX Screener—about a week apart in November 2026. A coin passed if it had at least **$100 in 24-hour trading volume** and **$1,000 in pool liquidity** on both checks. Only **333 coins—1.6%**—passed both. Over 18,800 had no listed pool returned at all.
  >
  > Using just six basic October 2024 market numbers—like market size, trading volume, and coin age—a simple model already ranked the full cohort well, reaching **AUROC 0.811** and **AP 0.319**. To test whether reading websites helps, we split our 896 verified October websites into 148 train, 300 validation, and **448 test coins**. Because test has **20 passing websites**—above our minimum floor of 20, but below our target of 30—we treat the language-model results as exploratory."

---

### Slide 6 — Study A: Did LLM Website Reading Help? (`1:45`)
- **Why this slide is here:** Presents the clean negative result on LLMs and explains the exact mechanism (a 50/50 average diluted by a near-chance text score) in plain English.
- **Chart on screen:** `01_study_a_models.png`
- **What to say:**
  > "Here is the main Study A result on the 448 test coins. Every model we tested was trained before October 2024 so it couldn't already know which coins survived. We picked the best text model on validation—**Qwen2.5-7B zero-shot**—before touching the test set.
  >
  > Look at the top blue bar: the six October market numbers alone reach **AP 0.278**—about six times better than random guessing—and **AUROC 0.735**. Now look at the red bar: adding the Qwen website score **lowered AP to 0.080** and **lowered AUROC to 0.634**.
  >
  > Why did it drop? Look at the bottom bar: Qwen reading websites on its own scored **AP 0.041**—basically random guessing. Because our combined score is a 50/50 average of the market ranking and the text ranking, blending in a near-random text score dragged the market numbers down. FinGPT, few-shot examples, RAG, and our controls—hiding the website text or hiding the coin name—all showed no clear improvement over zero. This doesn't prove website text can never help; it shows it didn't help on this split."

---

### Slide 7 — Study B: How Long Before Going Quiet? (`1:45`)
- **Why this slide is here:** The centerpiece Study B chart! Explains the Kaplan–Meier curve clearly and focuses on the easy-to-remember 6-month, 1-year, and 2-year milestones.
- **Chart on screen:** `03_study_b_km_pooled.png`
- **What to say:**
  > "Now let's move to **Study B**, our two-year Ethereum study across **Uniswap V2 and V3 WETH pools**. Out of 498 complete random Ethereum coins, **198** were active—at least one $100 day—during our starting week of October 8 to 14, 2024. We followed all 198 for **762 days** through November 15, 2026.
  >
  > This Kaplan–Meier curve shows how long until a coin hits its **first 30-day quiet spell**—30 straight days below $100 a day. Because **43 coins** never hit a 30-day quiet spell before the cutoff, Kaplan–Meier keeps them in the count properly instead of dropping them.
  >
  > The typical—median—time to a first 30-day quiet spell is **259 days**, roughly 8 to 9 months. Even simpler to read are the milestone shares: **63%** still hadn't gone quiet at 6 months, **45%** at 1 year, and **22%**—43 out of 198—never went quiet over the full two years. These numbers are very stable: moving the cutoff to $95 or $105 barely changes the median, looking only at Uniswap V2 gives the exact same 259 days, and requiring at least 2 trades a day shifts it only slightly to 244 days."
- **Watch out:** Never call 259 days a "coin lifetime." Always say "first 30-day quiet spell across Uniswap V2+V3 WETH pools."

---

### Slide 8 — Study B: Quiet Is Not Permanent — Almost Every Coin Came Back (`1:15`)
- **Why this slide is here:** The plot twist! Proves why calling a quiet coin "dead" is factually wrong on this dataset.
- **Chart on screen:** `04_study_b_daily_active.png`
- **What to say:**
  > "Here was our biggest surprise: **going quiet for 30 days almost never meant trading stopped for good.** Out of **155** coins that hit a 30-day quiet spell, **152** later had another $100+ day—typically just **16.5 days** later. Then **143 of those 152** went quiet for another 30 days again, typically within 7 weeks.
  >
  > The chart shows why that matters. The blue line counts coins that traded $100+ at least once in the **past 30 days**—even at the two-year mark, **45%** look active. Yet the orange line shows how many crossed $100 on **that single day**—only **14%**. That gap shows trading comes in bursts, not steadily. It also shows why common 'dead coin' rules mislead: a 1-month inactivity check from mid-December 2024 to mid-January 2025 flagged 48 previously active coins—and **46 of those 48** traded again later."

---

### Slide 9 — Study B: Real Revivals or Single-Trade Blips? (`1:30`)
- **Why this slide is here:** Directly answers the #1 question every listener asks after Slide 8 using our locked follow-up check.
- **Chart on screen:** `05_study_b_returns_blips.png`
- **What to say:**
  > "Once we saw 152 out of 155 quiet coins come back, the obvious question was: **are those real revivals, or just one-trade blips?** We locked the rules beforehand and checked the exact swaps. The answer is **both**.
  >
  > Look at the right chart: these are **not** one-off flukes. The typical returning coin logged **16 more active $100+ days** across **4 separate comeback episodes**—only 10 coins had just a single comeback day, while 41 had 30 or more.
  >
  > **However**, look at the left chart: those comeback days are much thinner than normal trading. **38%** of first comeback days—and **31%** of all post-quiet active days—came from **literally one single trade**, and over half of first comeback days had one trade making up at least 80% of the day's volume. Compare that to just **13%** single-trade days before going quiet, and only **3%** among the 43 steady coins that never went quiet. To be careful, one trade does not prove wash trading or tell us who traded—it simply shows post-quiet trading is thin and sporadic."

---

### Slide 10 — Limitations, Trading Risks & Future Work (`1:00`)
- **Why this slide is here:** Shows honest scientific boundaries AND directly answers both of Prof. Schulte's follow-up questions (trading/backtesting and Reddit/Twitter sentiment).
- **What to say:**
  > "To be clear about what our data can and cannot say:
  >
  > First, **scope**: Study A's website holdout is exploratory with 20 passing sites, and Study B covers **Ethereum Uniswap V2 and V3 WETH pools** through November 2026—not centralized exchanges like Coinbase, not other chains, and never full coin lifetimes.
  >
  > Second, **trading and backtesting**: our Ethereum trade records store daily ETH volume rather than token prices, buy-versus-sell direction, price impact, or transaction fees—so we can't run a realistic profit backtest. Even more importantly, Slide 9 is a warning for naive strategies: when 38% of first comebacks are a single trade, slippage, fees, and sell-offs can easily wipe out paper gains.
  >
  > Third, **Reddit and Twitter sentiment**: our text data are verified October 2024 project websites. To test whether free Reddit archives could connect to our coins, we checked **13,039 posts from `r/memecoins` (Oct–Nov 2024)** via Arctic Shift: **70% were removed spam**, almost all posts were about Solana (only **17** mentioned Uniswap), and just **1 of our 500 Study B Ethereum coins** matched by address. Tracking when money is pulled from pools and adding full trade prices are strong next steps."

---

### Slide 11 — Key Takeaways & References (`0:45`)
- **Why this slide is here:** Leaves the room with three simple, memorable takeaways.
- **What to say:**
  > "To sum up, three takeaways:
  >
  > 1. **In Study A**, six simple October market numbers carried real two-year predictive signal (AP 0.278, AUROC 0.735), while blending in near-chance LLM website scores dragged performance down.
  > 2. **In Study B**, active Ethereum meme coins took a median of **259 days**—about 8 to 9 months—to hit a first 30-day quiet spell on Uniswap V2+V3 WETH pools, and **22%** never did over two years.
  > 3. **Quiet does not mean gone, and checking raw data matters:** 152 of 155 quiet coins traded $100+ again, yet nearly a third of post-quiet active days came from a single trade—and checking raw blockchain records caught big errors that free daily summaries hid.
  >
  > Thank you—we're happy to take questions!"

---

## 3. Q&A Cheat Sheet (Plain-English Answers)

1. **"Why did you use Kaplan–Meier instead of just taking an average?"**  
   *Answer:* Because 43 of our 198 active coins never hit a 30-day quiet spell before our study ended on Nov 15, 2026. Dropping them makes coins look shorter-lived, and pretending they stopped on the last day would be wrong. Kaplan–Meier keeps them in properly as still-active ("right-censored").

2. **"Could you trade on these comebacks or run a backtest?"**  
   *Answer:* Not honestly from our current files—they store daily ETH volume, not token prices, buy-vs-sell direction, slippage, or transaction fees. Plus, 38% of first comebacks are just 1 trade (and an earlier 6-pool spot check found 4 sells and 2 buys), so fees and slippage make naive backtests very risky.

3. **"What about Reddit or Twitter sentiment?"**  
   *Answer:* Our verified text source was October 2024 project websites. Historical Twitter/X APIs are paid, and we actually checked a free Reddit archive (13,039 posts from `r/memecoins`, Oct–Nov 2024 via Arctic Shift): 70% were removed spam, Uniswap appeared in only 17 posts (mostly Solana), and only **1 of our 500** Study B Ethereum coins matched by exact address—while matching by ticker symbol collides with unrelated Solana coins.

4. **"Why did adding Qwen2.5 make Study A worse? Does that prove websites are useless?"**  
   *Answer:* No—only that it didn't help *here*. Our combined score is a 50/50 average of the market ranking and the text ranking. Since Qwen2.5 on its own was near random chance on test (AP 0.041), averaging it in diluted the stronger market numbers.

5. **"Why did you reject Trading Strategy's free daily summaries if the 30-day median matched (206 vs. 206)?"**  
   *Answer:* Because of a sneaky trap: it dropped low-activity pools, missed 9% of trade days (127 active $100+ days), and undercounted trades on 22% of days. On Ethereum the 30-day median happened to match only because eligible pools are busy—we couldn't trust it on other chains where we had no ground truth.

6. **"Why only Ethereum in Study B—what about Solana, BSC, or Base?"**  
   *Answer:* We tested free options across all four chains, including Trading Strategy, and did not establish a reliable $0 route across all four. Rather than mix unverified chains, we collected exact raw trade records for 498 random Ethereum coins.

7. **"Are those single-trade comeback days wash trading or bots?"**  
   *Answer:* We can't claim that—our records don't identify wallets or trader intent. Even two trades don't prove two different people. That's why we strictly report *single-trade concentration*.

8. **"Why say 'quiet spell' instead of 'dead coin'?"**  
   *Answer:* Because 152 of 155 coins that went quiet for 30 days traded ≥$100 again, and 46 of 48 previously active coins flagged by a 1-month inactivity rule traded again. Calling inactivity "death" is misleading on this data.

---

## 4. Exact File Traceability

| Chart / Slide | Verified Source File(s) |
|---|---|
| `01_study_a_models.png` (Slide 6) | `memecoin-results/amd-review/verified-amd/outputs/model_metrics.csv`, `results.csv`, `fresh_review.json` |
| `02_study_b_cohort_and_ts_gate.png` (Slide 4) | `memecoin-results/source-validation/october-returns/returns_results.json`, `tradingstrategy-validation/validation_primary.json` |
| `03_study_b_km_pooled.png` (Slide 7) | `memecoin-results/source-validation/october-expansion/expansion_results.json`, `ethereum-handoff/median_check_output.txt` |
| `04_study_b_daily_active.png` (Slide 8) | `memecoin-results/source-validation/october-returns/daily_active_share.csv`, `returns_results.json` |
| `05_study_b_returns_blips.png` (Slide 9) | `memecoin-results/source-validation/october-returns/returns_results.json` |
