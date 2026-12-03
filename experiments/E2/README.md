# E2 - Prompting strategies (TriageRouterAgent)

**Objective.** Compare the existing zero-shot, few-shot and chain-of-thought prompts of the
triage router on the same cases, model and parameters.

**Status: implemented, not executed** (no Ollama in the development environment).
Run [`E2_prompting.ipynb`](E2_prompting.ipynb) on a machine with Ollama.

## Design

| | |
|---|---|
| Call | `TriageRouterAgent(strategy=s).classify(case_text)` (prompt / LLM / JSON parser / Pydantic, one parser retry), `s` in `zero_shot`, `few_shot`, `cot` |
| Model and parameters | `OLLAMA_MODEL_SMALL` (default `qwen2.5:3b`), production triage preset `deterministic` (T 0.1, top-p 0.9, top-k 20), seed 42 |
| Input | `triage_case_text` of all 21 cases (checked against the live `build_case_text` output) |
| Target | `expected_route` (RENAL 5, HEPATIC 6, EMERGENCY 4, NEEDS_INFO 6) |

Two predictions are scored: **LLM alone** (the prompting comparison) and **with the production
guard** (red flag -> EMERGENCY before the LLM; LLM routes inconsistent with the lab findings
replaced by the rule route).

## Metrics

Accuracy; precision, recall and F1 per route; macro-F1; confusion matrices (unparsable answers
in an `INVALID` column); invalid-output rate after the parser retry and on the first try (more
than one real model call, counted with a LangChain callback); latency mean and std.

## Outputs

| File | Content |
|---|---|
| `results/e2_predictions.csv` | case, strategy, expected, LLM route, guarded route, correctness, latency |
| `results/e2_detailed.csv` | all fields incl. reason, CoT reasoning, errors, options |
| `results/e2_raw_predictions.jsonl` | same + raw model outputs |
| `results/e2_per_route_metrics.csv` | precision / recall / F1 per route, strategy and prediction type |
| `results/e2_metrics.json` | metadata + all aggregated metrics and confusion matrices |
| `results/e2_interpretation.json` | data-driven summary incl. cases fixed / broken vs zero-shot |
| `plots/e2_accuracy.png`, `e2_macro_f1.png`, `e2_invalid_json.png`, `e2_latency.png`, `e2_confusion_<strategy>.png` | figures |

## Findings

Not available yet - fill in from the notebook's *Interpretation* section after the run.

## Limitations

21 cases (1 case = 4.8 accuracy points); one fixed-seed run per strategy; `expected_route` is the
system's rule route, which differs from the clinical label for some cases (see `ambiguity_notes`).
