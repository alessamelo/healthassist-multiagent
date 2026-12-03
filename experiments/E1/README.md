# E1 - Inference parameters (ReportWriterAgent)

**Objective.** Measure how the three inference presets change the quality, consistency and
latency of the report writer, and check the production choice (`report_writer` -> `balanced`,
see `05_Services/llm_config.py`).

**Status: implemented, not executed** (no Ollama in the development environment).
Run [`E1_parameters.ipynb`](E1_parameters.ipynb) on a machine with Ollama.

## Design

| | |
|---|---|
| Node | `ReportWriterAgent.run(...)`, first attempt, no feedback (same code path as the workflow) |
| Model | `OLLAMA_MODEL_LARGE` (default `qwen2.5:7b`), structured output with the `ReportDraft` schema |
| Configurations | deterministic (T 0.1 / top-p 0.9 / top-k 20), balanced (0.6 / 0.9 / 40), creative (1.0 / 0.95 / 100), applied with the existing `preset=` mechanism; `PRESETS` unchanged |
| Cases | the 10 cases with `expected_workflow_route` RENAL or HEPATIC (TC01-TC07, TC15, TC18, TC21); TC20 is excluded because it stops at validation |
| Runs | 3 per case and preset (90 calls); seed = 1000 x run + case index |
| Fixed inputs | validation, lab analysis and MedlinePlus retrieval are computed once per case and reused |

The notebook reads back temperature, top-p and top-k from the ChatOllama object that is used
and asserts they match the table, and records `/api/show` for the model.

## Metrics (defined before running, no LLM judge)

`quality_score` = 0 if the answer could not be parsed (template fallback), otherwise the mean of
* `citation_valid` - `evidence_checker.check_report` passes,
* `coverage` - share of the expected abnormal findings of that system named in an explanation
  (denominator `min(n, 3)`: the schema allows 3 explanations),
* `precision` - share of explanations about an expected abnormal test.

Also: citation pass rate, number of explanations, consistency over the 3 runs (pairwise text
similarity, pairwise Jaccard of covered findings, std of quality), latency mean and std.
Selection rule: highest mean quality; within 0.05 the higher text similarity, then lower latency.

## Outputs

| File | Content |
|---|---|
| `results/e1_runs.csv` | one row per run: case, preset, options, seed, scores, latency |
| `results/e1_raw_runs.jsonl` | same + full report and raw model output of every call |
| `results/e1_consistency.csv` | per case and preset consistency |
| `results/e1_aggregated.csv` | per preset metrics |
| `results/e1_metadata.json` | metadata (models, options, versions, evidence per case) + aggregated |
| `results/e1_interpretation.json` | data-driven summary and selected preset |
| `plots/e1_quality.png`, `e1_consistency.png`, `e1_latency.png`, `e1_citation_rate.png` | figures |

## Findings

Not available yet - fill in from the notebook's *Interpretation* section after the run.

## Limitations

Small sample; structural quality proxy (no clinical review); retrieval fixed per case; latency
depends on hardware and on whether the model was already loaded.
