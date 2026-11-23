# Dhwani: fine-tuned models and presentation fixes

## Deliverables

1. **FinBERT, 4-class (Mon–Thu)**
   - Start from the course FinBERT notebook (as in Assignment 2, option 2).
   - Use a 4-class head (A–D), class-weighted cross-entropy, and early stopping on the validation
     C-index.
   - Train on the train split only.
   - Write val and test predictions in the `outputs/predictions/` format (PLAN §4) with `score` = expected
     category index.
2. **FinGPT, LoRA fine-tuned (the instructor's suggestion; Mon–Fri)**
   - QLoRA in 4-bit on a Colab T4. Continue training the FinGPT adapter
     (`FinGPT/fingpt-mt_llama2-7b_lora` on Llama-2-7B) on the train split.
   - Use the shared multiple-choice prompt (Arora owns `prompts.py`), and compute the loss on the
     answer letter only.
   - **Mon:** smoke test on 20 examples. Record memory use and time per step.
   - Keep sequence length ≤ 768. If it runs out of memory, use 512, LoRA r=8, or half the training
     data (PLAN §8).
   - Predictions use the same letter-probability scoring as the zero-shot models.
3. **Audit (Wed).** Check your 17 coins from the audit sheet by hand on DEX Screener or
   GeckoTerminal. Record whether you agree with the label and date.
4. **Dataset excerpt (Wed).** Run the cell below after notebook 01, step 1.1. Add the category
   column once `labels-v1` exists.
5. **Presentation fixes (Fri–Sat).** Rows 1–4, 6, 9 and 12 in `docs/PROF_FEEDBACK.md`:
   - define wash trading and the trading thresholds at first use
   - explain why October 2024
   - present the 25-month follow-up window
   - list the CV timing and the 17 features
   - show the dataset excerpt
   - condense the course material to one paragraph
6. **System diagram and toy example (Fri–Sat).** Turn `docs/SYSTEM.md` into one slide for the
   diagram and one for the toy example, showing the zero-shot, ICL and RAG prompts and the C-index.
   Oliver asked for this in round 2.
7. **Slides:** methods and data (Sat).

```python
# Dataset excerpt: three random coins from the cohort, with the baseline's inputs.
import pandas as pd
from memesurv import data, features as F
m = data.load_master(cfg)
f = F.build_features(m)
ex = (m.loc[m["active_2024"], ["token_id", "name", "symbol", "chain", "market_cap", "volume"]]
        .merge(f[["token_id", "age_days", "n_socials", "has_logo", "registrar_group", "name_theme"]], on="token_id"))
ex = ex.sample(3, random_state=7).drop(columns="token_id")
ex["market_cap"] = ex["market_cap"].map(lambda v: f"${v:,.0f}" if pd.notna(v) else "n/a")
ex["volume"] = ex["volume"].map(lambda v: f"${v:,.0f}" if pd.notna(v) else "n/a")
ex["age_days"] = ex["age_days"].round(0).astype("Int64")
ex
```

## Acceptance checks

- Training uses train coins only, with early stopping on val. No test coin is seen before the final
  prediction.
- Probabilities sum to 1, and parse failures are counted.
- Seeds are fixed. GPU type, run time and peak memory are recorded in `outputs/run_log.md`.
- `pytest -q` and `python run.py demo` pass before each PR.

## Prompt for your coding-agent session (optional; OpenCode, Claude Code or similar)

> You are working in the repo `aarishk/memecoin-survival`. Read `AGENTS.md`, `docs/PLAN.md`
> (especially §4 data contracts and §5 models) and `docs/tasks/DHWANI.md`. My job is the fine-tuned
> models:
> 1. FinBERT with a 4-class head (A–D)
> 2. FinGPT fine-tuned with QLoRA on a free Colab T4
>
> Work on branch `dhwani/finetune`. Develop against the synthetic survival data (`python run.py
> demo`) until `labels-v1` is tagged. Start by reading `memesurv/finbert.py`, `memesurv/lm.py` and
> `memesurv/prompts.py`, and propose the smallest changes that add:
> - a 4-class FinBERT with class weights and early stopping on the validation C-index
> - a `finetune_fingpt_lora()` function that continues training the FinGPT adapter in 4-bit, with
>   the loss on the answer letter only, caching checkpoints so it can resume after a Colab
>   disconnect
>
> Add tests that run on CPU with tiny models or mocks. Write predictions in the `outputs/predictions/` format. Run
> `pytest -q` and the demo before opening a PR. Don't change the data contracts, the prompt
> template or the category cut-offs; ask Aarish or Arora first. Never touch test coins during
> training, and never invent results.
