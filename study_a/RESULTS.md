# November status prediction — completed AMD run, November 24, 2026

Scope: binary prediction of **both** November 2026 trading checks from October 2024 inputs.
This is not coin-lifetime survival analysis and has not been accepted by the instructor as a
replacement for it.

Every number below is copied from a CSV in this directory. Model revision pins are in
`model_dates.md`; the exact implementation patch and source digests are in
`run_code_provenance.json` and `run_code.patch`.

## Evaluation population

| Item | Value | Source |
|---|---|---|
| Fixed test coins | 448 | `evaluation_scope.json` |
| Test positives | 20 (4.5%) | `evaluation_scope.json` |
| Positive test site groups | 20 | `evaluation_scope.json` |
| Validation coins used for selection | 300 (18 positives) | `validation_choice.json` |
| Paired site-bootstrap attempts / valid resamples | 2,000 / 2,000 | `numerical_metric_review.json` |
| Parse failures, every core model | 0 | `model_metrics.csv` |

Twenty positive sites meet the frozen minimum but not the 30-site target, so every Q1–Q3
comparison is **exploratory**. The archive and split floors define this population; AP here is
not full-cohort AP.

## Held-out performance (primary metric AP, secondary AUROC)

| Model | AP | 95% CI | AUROC | 95% CI |
|---|---|---|---|---|
| Indicators (6 October features) | **0.278** | 0.107–0.479 | **0.735** | 0.605–0.852 |
| Indicators + TF-IDF | 0.208 | 0.069–0.391 | 0.691 | 0.562–0.818 |
| FinBERT (fine-tuned) | 0.110 | 0.046–0.269 | 0.614 | 0.479–0.745 |
| Indicators + selected LM | 0.080 | 0.044–0.169 | 0.634 | 0.515–0.758 |
| TF-IDF text | 0.071 | 0.036–0.183 | 0.571 | 0.438–0.706 |
| Qwen2.5-7B ICL | 0.064 | 0.030–0.188 | 0.487 | 0.353–0.623 |
| FinGPT zero-shot | 0.048 | 0.027–0.097 | 0.472 | 0.350–0.608 |
| Qwen2.5-7B RAG | 0.044 | 0.023–0.137 | 0.387 | 0.265–0.519 |
| Qwen2.5-7B zero-shot (selected) | 0.041 | 0.026–0.073 | 0.449 | 0.338–0.567 |

Source: `model_metrics.csv`.

## Paired questions (variant minus reference, same coins and resamples)

| Question | Comparison | Metric | Difference | 95% CI |
|---|---|---|---|---|
| Q1 benchmark | indicators → indicators + TF-IDF | AP | −0.071 | −0.273 to 0.119 |
| Q1 | indicators → indicators + selected LM | AP | −0.199 | −0.383 to −0.033 |
| Q1 | indicators → indicators + selected LM | AUROC | −0.101 | −0.186 to −0.009 |
| Q2 | Qwen zero → FinGPT zero | AP | +0.007 | −0.016 to 0.044 |
| Q2 fine-tuning | Qwen zero → FinBERT | AP | +0.069 | −0.0004 to 0.226 |
| Q3 | Qwen zero → ICL | AP | +0.023 | −0.010 to 0.134 |
| Q3 | Qwen zero → RAG | AP | +0.004 | −0.022 to 0.084 |
| Q3 | Qwen zero → RAG | AUROC | −0.062 | −0.201 to 0.080 |

Source: `results.csv`.

## Controls

| Control | Comparison | Metric | Difference | 95% CI |
|---|---|---|---|---|
| Website body withheld | identity only → with body | AP | +0.006 | −0.069 to 0.079 |
| Website body withheld | identity only → with body | AUROC | +0.026 | −0.112 to 0.156 |
| Names masked | unmasked → masked | AP | +0.007 | −0.006 to 0.038 |
| Names masked | unmasked → masked | AUROC | +0.031 | −0.036 to 0.104 |

Sources: `website_body_ablation.csv`, `name_masking.csv`. Both controls retain all 448 test
coins and all 20 positive sites.

## Threshold sensitivity (no retuning)

Confirmed test positives are 25, 20 and 11 at the USD 50/500, 100/1,000 and 250/2,500
volume/liquidity thresholds. The indicator AP stays near 0.27 at all three; no text model
reaches it. Source: `fixed_horizon_sensitivity.csv`.

## What this run shows

1. The October market and deployment indicators are the only clearly informative signal in
   this population. No text model, and neither indicator-plus-text combination, beats them.
2. Combining indicators with the validation-selected Qwen score is worse on AP with a CI that
   excludes zero, and worse on AUROC. With 20 positive test sites this is exploratory, but it
   is not evidence for the text signal.
3. Finance-specific and general prompted models are statistically indistinguishable in this
   sample; the FinBERT difference only just includes zero and is likewise exploratory.
4. ICL and RAG do not improve on zero-shot Qwen.
5. Removing the target website body, or masking coin names, changes nothing detectable. The
   website text available for these coins carries little November-status information beyond
   identity cues.

## Still pending

- Instructor confirmation of the narrowed scope.
- Team-approved AI-use wording.
- A fresh independent review/sign-off (`numerical_metric_review.json` still says `pending`).
- Manual audit agreement rate. None is reported here.

The branch is `aarish/survival-labels`; no `results-v1` tag has been created.
