# Kickoff prompt for Aarish's coding-agent session (OpenCode)

Unzip `memecoin-survival.zip` (or clone the repo once it is on GitHub), `cd memecoin-survival`, start
`opencode`, and paste the prompt below. OpenCode loads `AGENTS.md` automatically, so don't run
`/init` (it would rewrite that file).

---

You're helping me (Aarish Kapila, GitHub `aarishk`) finish our CMPT 983 group project in one build
week, Mon Nov 23 – Sun Nov 29, 2026. Final presentations are Dec 7 or 9. This folder is the project
repo.

**0. Repo setup**
- If this folder doesn't have a GitHub remote yet, create a **private** repo and push:
  `gh repo create aarishk/memecoin-survival --private --source=. --remote=origin --push`. If it
  already exists, check that `origin` points to it and that `main` is pushed.
- Ask me for Dhwani's and Arora's GitHub usernames. Add both as collaborators with push access.
- Create a milestone "Build week (Nov 23–29)". Create one issue per deliverable in
  `docs/tasks/AARISH.md`, `DHWANI.md` and `ARORA.md`, assigned to the right person, with labels
  `aarish` / `dhwani` / `arora`, plus `critical-path` on my items 2–4.

**1. Read before doing anything else:** `AGENTS.md`, `docs/PLAN.md`, `docs/PROF_FEEDBACK.md`
(both rounds of feedback), `docs/SYSTEM.md`, `docs/tasks/AARISH.md`, and the instructor's annotated
outline in `docs/outline/`. Then tell me, in
10 lines or fewer:
- the revised design
- my deliverables for today
- anything in the docs that doesn't match the code

Wait for my OK before writing code.

**2. Environment check.** Report the Python version and the results of `pip install -r
requirements.txt` (CPU only here; GPU work runs on Colab), `python -m pytest -q` and `python run.py
demo`. The real data is in the shared Google Drive folder `memecoin_survival/project_data`; ask me
for its local path (Google Drive for desktop) before any step that needs real data.

**3. Day 1, top priority: the shared scaffolding** (`docs/tasks/AARISH.md` item 2), on branch
`aarish/scaffolding`. My teammates are blocked until it is on `main` tonight.
- Keep the data contracts in `docs/PLAN.md` §4 exactly as written.
- Every new function gets a test. The C-index must match `lifelines` on toy data, and shuffled scores
  must give about 0.5.
- Open a PR, summarize the diff for me, and merge after I approve.

**4. Last active dates** (item 3), on branch `aarish/survival-labels`.
- Build the Dune and GeckoTerminal collectors, with caching and resume.
- Run the 100-coin Dune test only after I've set `DUNE_API_KEY` as an environment variable.
- **Stop after the test** and report:
  - coverage by chain and by source
  - credits used
  - extrapolated credits for 20,692 coins
  - your recommendation: the full run, or fallback (a) or (b) from PLAN §3.1
- Never spend money, or more credits than the test measured, without my explicit OK.

**5. Then work through items 4–7 in order:** labels v1 and splits, Stage 1, evaluation and
integration, freeze. Follow the checks in PLAN §6. After each item:
- run `pytest -q` and the demo
- write the check results to `outputs/checks.md`
- commit with a clear message and push
- give me a 3-line status

**Rules**
- Never invent data, counts, dates or results. If a source fails or its coverage is low, say so and
  propose the PLAN fallback.
- Model inputs only use October 2024 information. Test coins never appear in training data, ICL
  examples or the RAG pool. The category cut-offs stay at 3 and 12 months.
- Secrets come only from environment variables. Never commit them, and keep `project_data/` out of
  git.
- Ask me before spending money or trial credits, changing a data contract, force-pushing, or
  deleting anything.
- Before the Sunday freeze, have a separate subagent, or a fresh session that hasn't seen your work, independently review
  the labels, splits and metrics against PLAN §6, and report what it finds.
