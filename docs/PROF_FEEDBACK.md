# Instructor feedback on the project outline (Oliver Schulte, Nov 21, 2026)

Source: `docs/outline/Project_Outline_with_instructor_comments.pdf`. The comments are summarized
below with the text each one refers to, the reply to send, and what we change. The **Owner** column
in the action list says who makes the change.

## Two main comments

**1. Presentation.** "Try to avoid using a concept before you clarify/define it. If you really want
to do that, post a signpost (e.g. 'our trading thresholds (see below)')." He says it is otherwise
good.
- Action: in the slides (and the revised outline, if we send one), define every term at first use,
  or add a signpost.

**2. Content: real survival analysis.** In statistics, survival analysis estimates *how long* a coin
survives, not whether it survives a fixed period such as two years. He says that is more informative
and also fixes our problem that so few coins survive. He offered to discuss how to get an LLM to
output an estimated time, and suggested a crude version: discretize survival times into categories
such as "short, average, long".
- Action: the redesign in `docs/PLAN.md`, covering last-trade dates, censoring, categories A–D,
  Kaplan–Meier, Cox and the C-index.

## Replies to send (Aarish sends these on Day 1)

> **Main content comment.** Thank you, agreed: what we described is fixed-horizon classification
> rather than survival analysis. We are switching to a time-to-event outcome. MemeChain has no
> trading history after October 2024, so we are collecting each coin's last trading date from
> on-chain DEX trade records. With those dates:
> - Stage 1 becomes Kaplan–Meier curves by blockchain and launch period, plus a Cox proportional
>   hazards model on the October 2024 indicators.
> - In Stage 2, following your suggestion, we discretize survival time into four categories: under
>   3 months, 3–12 months, more than 12 months, and still trading in November 2026. Each model picks
>   a category, and we read the probabilities it gives the answer options, so each model gives a
>   predicted distribution over survival times.
> - We evaluate with the concordance index (C-index), which extends AUROC to survival data and
>   handles coins that are still trading.
>
> We would welcome a short meeting to discuss how best to get an LLM to estimate a time.

> **"Can I share this with Prof. Chow-White?"** [Team decision. If everyone agrees:] Yes, please
> feel free to share it.

## Every comment and what we do about it

| # | Page | Comment (text it refers to) | Our answer / action | Owner |
|---|---|---|---|---|
| 1 | 1 | "Should explain this term" (*wash trading*) | Define it at first use: one trader, or wallets working together, buying and selling to each other to fake trading activity. | Dhwani (slides) |
| 2 | 1 | "Why October 2024?" He adds: "I think the answer is because of MemeChain, that comes only below." | It is MemeChain's collection date, the only date with market data and saved websites for every coin. Introduce MemeChain before the research question. | Dhwani |
| 3 | 1 | "Two years?" | October 2024 to November 2026 is about 25 months, the gap between the dataset and our status check. In the redesign it is the follow-up window, not the definition of survival. | Dhwani |
| 4 | 1 | "Survive within the 2-year frame?" (*how likely they are to survive*) | Reword to "how long each coin keeps trading during the follow-up". | Dhwani |
| 5 | 1 | "Good idea to do a pilot" | No reply needed. | – |
| 6 | 1 | "What are the trading thresholds?" / "defined below" | Define them at first use: at least USD 100 of 24-hour volume and USD 1,000 of liquidity, in two checks a few days apart. | Dhwani |
| 7 | 1 | "Do you mean RAG?" (*retrieved similar websites*) | Yes. Q3 becomes: "Do in-context examples or retrieval-augmented generation (RAG) help compared with zero-shot prompting?" | Arora |
| 8 | 2 | "Good idea" (manual check of 50 coins) | No reply needed. The audit is split three ways (see PLAN §6). | All |
| 9 | 2 | "How long does the CV take? What exactly are the input features? Only which blockchain and which launch period?" He adds: "the input features are below in Table 2" and "giving an excerpt of the dataset is a good idea". | Five-fold CV of the logistic regression on 20,692 coins takes about 5 seconds on a CPU (timed on synthetic data of the same size). The inputs are 17 indicators: blockchain, age, log market cap, log volume, turnover, days to domain expiry, number of social links, flags for logo, website, saved HTML, Twitter, Telegram and Discord, two missing-value flags, registrar group and name theme. Blockchain and launch period are only used to break down survival rates. Add a three-row dataset excerpt to the slides. | Dhwani (excerpt), Aarish (Stage 1) |
| 10 | 2 | "FinGPT would be better to fine-tune if you can" | Yes. Fine-tune FinGPT with LoRA in 4-bit (QLoRA, fits a T4), and keep the zero-shot version for a clean Q2 comparison. | Dhwani |
| 11 | 2 | "Are you applying all models to all three questions? The final paragraph sounds different." | No. Each question has its own comparison (PLAN §2). Add a "Question" column to the models table, and fix the evaluation text so it doesn't read as if every model is only compared with the baseline. | Arora (slides) |
| 12 | 3 | "This is probably too detailed, we don't have that much relevant material" (course material table) | Condense it to one paragraph: the FinLLM overview (Weeks 8–9), prompting, RAG and ICL (Week 11), the FinBERT and FinGPT notebooks, and one line on money and stablecoins as background. | Dhwani |
| 13 | 3 | "I don't think this is what they mean, see below" (MemeChain suggests survival analysis, *which is what we do*) | Agreed: they mean time-to-event models, which the redesign now does. | – |
| 14 | 4 | "I don't really see the connection" (Shah et al. motivating Q2) | Agreed. Shah et al. compare fine-tuning with prompting, not finance-specific with general models. Cite it instead for fine-tuned (FinBERT, FinGPT-LoRA) vs prompted models, or drop it. | Arora |
| 15 | 4 | "Interesting point" (applying Xu and Cohen's idea to survival) | No reply needed. | – |
| 16 | 1 | "Can I share this with Prof. Chow-White?" | Team decision (see above). | Aarish |

## Round 2: graded rubric (received Nov 22, 2026)

| Criterion | Score | What he said | What we do | Owner |
|---|---|---|---|---|
| Project goal | 20 / 20 | Clear predictive task and baselines; "some terms get defined only later" | Already covered by round-1 row 1 and the presentation fixes | Dhwani |
| Approach | 34 / 40 | (1) Discuss the **backtesting / information leakage** problem: a model trained in 2026 may already know whether a coin survived, so date the models. (2) Make clear how **ICL and RAG** let the model use the training data. (3) Add a **schematic diagram and/or toy example** of the whole system | (1) PLAN §5.1: every model's training data ends before Oct 15, 2024 (table of dates), plus a name-masking ablation. (2) and (3): `docs/SYSTEM.md` has a diagram and a toy example showing zero-shot, ICL and RAG prompts, the output probabilities and the C-index; put both in the slides | Arora (§5.1 runs), Dhwani (slides) |
| Related course material | 20 / 20 | "Didn't need to compare so many things"; **"is section 4 AI-generated?"** | Condense it (round-1 row 12). Answer the AI question honestly (reply below), and add an AI-use statement to the final slides | Aarish (reply), all |
| Related literature | 9 / 15 | "I think you misunderstood what survival analysis is. In any case, predicting time to survive is the more interesting problem" | The redesign (PLAN §3) plus survival-analysis and crypto dead-coin references (PLAN §10) | Aarish |

### Reply to "Is section 4 AI-generated?"

The team must agree on this and make sure it matches exactly what happened. Draft:

> Yes. We used an AI assistant (Claude) to help draft and edit parts of the outline, including
> Section 4, and to help write code for the project. We gave it the course schedule and slides, and
> then checked each row against them ourselves. The project design and decisions are ours. We should
> have said this in the outline. For the final project we will include a short statement of how we
> used AI tools, and we're happy to follow any limits you'd like us to observe.
