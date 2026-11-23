# Arora: prompted language models

## Deliverables

1. **Multiple-choice prompt and scoring (Mon)**
   - Build the shared prompt template in `memesurv/prompts.py` (PLAN §5): the coin's name, up to 350
     words of website text, and options A–D, answered with one letter.
   - In `memesurv/lm.py`, read the next-token probabilities for A, B, C and D (allowing for leading
     spaces and different tokenizers), normalize them, and write `p_A` to `p_D` and `score`.
   - Count parse failures.
2. **ICL and RAG (Tue)**
   - ICL: 8 fixed examples from train, 2 per category.
   - RAG: the 5 most similar training websites (all-MiniLM-L6-v2) with their categories.
   - The RAG pool is training coins only.
3. **Audit (Wed).** Check your 17 coins from the audit sheet by hand.
4. **Real runs (Thu)**
   - Qwen2.5-7B-Instruct in 4-bit: zero-shot, ICL and RAG.
   - FinGPT zero-shot: the course notebook model, with the same prompt.
   - Run on the val and test splits.
5. **Look-ahead controls (Thu–Fri; Oliver's round-2 comment, PLAN §5.1)**
   - Fill in `outputs/model_dates.md` with each model's Hugging Face revision, release date and
     stated data cutoff, including the FinGPT adapter's date.
   - Run the **name-masking ablation** on the best LLM: replace the coin name and symbol with
     `[COIN]` in the prompt and the website text, rerun on test, and report the change in C-index.
6. **Extensions (Fri)**
   - Llama-3.3-70B on the Groq free tier. It returns no probabilities, so ask for JSON probabilities
     for A–D that sum to 100, then parse and normalize them.
   - FinMA-7B zero-shot if time allows.
   - Error analysis for the best text model: 8 coins that lasted longer than predicted and 8 that
     failed sooner than predicted, with their website text.
7. **Slides:** results, error analysis and the look-ahead controls (Sat).
   - Rows 7, 11 and 14 in `docs/PROF_FEEDBACK.md`: call it RAG in Q3; add the model-to-question
     mapping; tie Shah et al. to the fine-tuned vs prompted comparison.

## Acceptance checks

- The prompt is identical across models, apart from the ICL and RAG blocks.
- No test coin appears in ICL examples or the RAG pool.
- Probabilities sum to 1, and parse failures are counted and reported per model.
- Runs are cached per coin and resume after a Colab disconnect.
- `pytest -q` and `python run.py demo` pass before each PR.

## Prompt for your coding-agent session (optional; OpenCode, Claude Code or similar)

> You are working in the repo `aarishk/memecoin-survival`. Read `AGENTS.md`, `docs/PLAN.md`
> (especially §2 questions, §4 data contracts and §5 models) and `docs/tasks/ARORA.md`. My job is
> the prompted language models: Qwen2.5-7B (zero-shot, ICL, RAG), FinGPT zero-shot, and optionally
> Llama-3.3-70B on Groq and FinMA.
>
> Work on branch `arora/prompting`. Develop against the synthetic survival data (`python run.py
> demo`) until `labels-v1` is tagged. Start by reading `memesurv/prompts.py`, `memesurv/lm.py`,
> `memesurv/retrieval.py` and `memesurv/groq_client.py`, and propose the smallest changes that add:
> - the four-option multiple-choice prompt
> - A–D letter-probability scoring that works across the Qwen, Llama-2 and LLaMA-1 tokenizers
> - ICL with 2 examples per category
> - RAG that returns each neighbour's category
> - a Groq JSON-probability parser
>
> Add unit tests with mocked models. Write predictions in the `outputs/predictions/` format. Run `pytest -q` and
> the demo before opening a PR. Don't change the data contracts or the category cut-offs; ask Aarish
> first. Never let a test coin into the ICL examples or the RAG pool, and never invent results.
