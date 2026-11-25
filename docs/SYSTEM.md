# How the whole system works: diagram and toy example

## Current November-status system

```mermaid
flowchart LR
  OCT["October 2024 market inputs"] --> IND["Six-predictor indicator baseline"]
  ARCH["Verified October archive text"] --> SPLIT["Frozen site-grouped train / validation / test"]
  SPLIT --> TRAIN["Training coins only"]
  TRAIN --> FB["Binary FinBERT fine-tuning"]
  TRAIN --> ICL["8 fixed labelled examples"]
  TRAIN --> RAG["5 distinct retrieved training sites"]
  SPLIT --> PROMPT["Held-out name, ticker and website text"]
  ICL --> PROMPT
  RAG --> PROMPT
  PROMPT --> LLM["Pinned Qwen / FinGPT: Yes-No scores"]
  IND --> EVAL["Validation AP selection; then paired test AP / AUROC"]
  FB --> EVAL
  LLM --> EVAL
  NOV["Two November volume / liquidity checks"] --> LABEL["Binary both-check label"]
  LABEL --> EVAL
  LABEL -->|"training labels only"| TRAIN
  POOL["Separate selected pools: complete June-November daily histories"] --> DUR["Descriptive time to confirmed 30-day low-volume spell"]
```

Training examples and retrieval may expose training outcomes, never held-out outcomes.
Website-body withholding also removes the target body from a RAG query. Name masking and
body withholding are dependence checks, not definitive leakage tests. Test results remain
exploratory (20 positive sites); neither branch establishes permanent coin-wide cessation.
See [`FIXED_HORIZON.md`](FIXED_HORIZON.md) for the exact outcomes and comparisons.

## Historical lifetime system (not the current real-data pipeline)

Oliver asked for this (round-2 feedback): "It would help to make a schematic diagram and/or toy
example of how you see the whole system working." Use it for the slides. GitHub renders the diagram
below, and you can export it as a PNG at mermaid.live.

## Diagram

```mermaid
flowchart LR
  subgraph IN["Model inputs: information as of Oct 15, 2024"]
    MC["MemeChain snapshot<br/>20,692 active coins"] --> IND["17 indicators<br/>(chain, age, market cap, ...)"]
    MC --> WEB["Saved website HTML"] --> TXT["Visible website text<br/>(up to 350 words)"]
  end
  subgraph LAB["Labels: Oct 2024 to Nov 2026 (never model inputs)"]
    DUNE["Dune DEX trades"] --> LAD["Last active day<br/>(at least USD 100 volume)"]
    GT["GeckoTerminal daily OHLCV"] --> LAD
    DS["DEX Screener snapshots A and B"] --> CEN["Still trading at the end?<br/>yes = censored"]
    LAD --> SURV["time_days, event,<br/>category A / B / C / D"]
    CEN --> SURV
  end
  SURV --> SPLIT["Site-grouped splits<br/>train / val / test"]
  IND --> COX["Cox model<br/>(indicator baseline)"]
  TXT --> FB["FinBERT<br/>fine-tuned"]
  TXT --> FGL["FinGPT<br/>LoRA fine-tuned"]
  TXT --> PR["Multiple-choice prompt"]
  SPLIT -->|"training coins and their categories"| ICL["ICL: 8 labelled examples"]
  SPLIT -->|"training coins and their categories"| RAG["RAG: 5 most similar<br/>training websites"]
  ICL --> PR
  RAG --> PR
  PR --> LLM["FinGPT and Qwen2.5:<br/>zero-shot / ICL / RAG"]
  COX --> P["P(A), P(B), P(C), P(D)<br/>score = expected category"]
  FB --> P
  FGL --> P
  LLM --> P
  P --> EV["C-index with paired bootstrap,<br/>category metrics, Kaplan-Meier"]
  SURV --> EV
```

The left block is everything a model may see, and all of it dates from October 2024 or earlier. The
label block uses later data only to score the predictions. Training coins reach the language models
in three ways:
- fine-tuning (FinBERT, FinGPT-LoRA)
- in-context examples (ICL)
- retrieved similar websites (RAG)

## Toy example (a made-up coin with illustrative numbers)

**Input.** Coin: *Rocket Pup (RPUP)*. Website text saved in October 2024:
"Rocket Pup is the most loyal dog on Solana. 1B supply, 0% tax, liquidity locked for one year. Join
our Telegram and ride the pup to the moon."

**Zero-shot prompt.** This is a sketch; Arora finalizes the exact wording in `memesurv/prompts.py`.

```text
You are assessing meme coins as of October 15, 2024. Using only the information below,
how long will this coin keep trading?
Coin: Rocket Pup (RPUP)
Website text: Rocket Pup is the most loyal dog on Solana. 1B supply, 0% tax, ...
A) It stops trading within 3 months
B) It stops trading after 3 to 12 months
C) It stops trading after more than 12 months, but before November 2026
D) It is still trading in November 2026
Answer with one letter.
Answer:
```

**The other two settings**
- **ICL:** the same prompt, with 8 solved examples from training coins (2 per category) placed
  before it. Each example has the coin's text and its correct letter.
- **RAG:** the same prompt, plus the 5 training coins whose website text is most similar (cosine
  similarity of all-MiniLM-L6-v2 embeddings), each with its category, e.g. "Similar coin: 'Pup on
  Base, 0% tax...' → A".

**Output.** Read the model's next-token probabilities for A, B, C and D and normalize them, e.g.
P(A) = 0.48, P(B) = 0.27, P(C) = 0.15, P(D) = 0.10. The score is the expected category:
0×0.48 + 1×0.27 + 2×0.15 + 3×0.10 = 0.87. A higher score means the coin is predicted to last longer.

**Evaluation (C-index).** Take three test coins:

| Coin | What happened | Model score |
|---|---|---|
| X | stopped after 40 days | 0.87 |
| Y | stopped after 200 days | 1.40 |
| Z | still trading at 761 days (censored) | 2.10 |

There are three comparable pairs: X before Y, X before Z, and Y before Z. The model ranks all three
correctly, so C = 1.0. If X and Y swapped scores, two of the three pairs would be right, so
C = 0.67. A random model scores about 0.5. Censored coins still count, because a coin that stopped
trading is known to have stopped before any coin still trading at the end.

**Name-masking check (look-ahead and distraction).** Rerun the best model with "Rocket Pup" and
"RPUP" replaced by "[COIN]" in both the prompt and the website text. If the C-index drops a lot, the
model is relying on what it already knows about the coin's name rather than on the website. This
follows Glasserman and Lin (2023).
