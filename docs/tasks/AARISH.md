# Aarish: survival-time pipeline and integration (the critical path)

This is the hardest and riskiest part of the project. Everyone else's real runs wait for
`labels-v1`, so the shared scaffolding goes out on **Day 1** and the labels by the **Wed 25
checkpoint**.

## Deliverables

1. **Day 1 admin**
   - Run DEX Screener snapshot B (notebook 01, the second-check cell).
   - Send the replies in `docs/PROF_FEEDBACK.md` to Oliver (rounds 1 and 2, including the honest
     answer about AI use, once the team agrees on its wording) and ask for a short meeting.
   - Email the MemeChain authors asking for their transaction timestamps (October 2024 – January
     2025).
   - Share the `project_data` Drive folder with the team.
2. **Shared scaffolding (merge by Mon evening)**
   - The data contracts in `docs/PLAN.md` §4.
   - Synthetic survival labels in `memesurv/demo.py`, covering all four categories.
   - New `memesurv/survival.py` containing:
     - Harrell's C-index
     - a paired bootstrap
     - Kaplan–Meier and log-rank helpers
     - Cox wrappers using `lifelines`
     - converting a Cox survival function into p_A to p_D
   - Splits stratified by category, and evaluation switched to the C-index as the primary metric.
   - Tests for all of the above, and `lifelines` added to `requirements.txt`.
   - The notebooks' first cell updated to the git-clone plus shared-Drive setup (PLAN §9).
3. **Last active dates (Tue–Wed).** Follow PLAN §3.1.
   - Build a Dune query builder and runner (reads `DUNE_API_KEY`, caches, resumes, reports credits).
   - Build a GeckoTerminal collector (rate-limited, cached, resumable).
   - Write code that reconciles the sources with the snapshots.
   - Test on 100 coins, then **stop and decide** with the coverage and credit numbers before the full
     run.
4. **`cache/survival.csv` and splits; tag `labels-v1`.**
   - Coverage report by chain and source.
   - Audit sheet: 50 random coins (seed 42) split into three CSVs (17 / 17 / 16).
   - Sensitivity labels at USD 50 / 500 and USD 250 / 2,500.
5. **Stage 1 (Thu)**
   - Kaplan–Meier by chain and launch cohort, with log-rank tests.
   - Cox model on the 17 indicators: five-fold CV C-index, hazard ratios and the proportional-hazards
     check.
   - Cox baseline predictions in the `outputs/predictions/` format.
6. **Evaluation and integration (Fri–Sat)**
   - C-index with paired bootstraps for Q1–Q3.
   - Category metrics, the 2-year AUROC and Indicators + text.
   - Results table and figures, plus `outputs/checks.md`.
7. **Freeze (Sun)**
   - Make sure the final slides include the survival-analysis references in PLAN §10 and an AI-use
     statement.
   - A clean run of all checks.
   - An independent review pass.
   - Tag `results-v1`.

## Acceptance checks

These are the rows of PLAN §6 for cohort, labels, audit, sensitivity, splits, metrics and
reproducibility. All of them must pass and be recorded in `outputs/checks.md`.

## Prompt for your coding-agent session

See `docs/CLI_PROMPT.md`.
