# E3 - Contribution of the reflection/retry loop

**Objective.** Measure what the evidence-checker retry loop adds to the LangGraph workflow
(reliability vs. extra LLM calls and latency). This is not a single- vs. multi-agent
comparison: both conditions run the same multi-agent graph.

**Status: implemented, not executed** (no Ollama in the development environment).
Run [`E3_agent_strategies.ipynb`](E3_agent_strategies.ipynb) on a machine with Ollama.

## Design

| | A - full workflow | B - retry disabled |
|---|---|---|
| Graph | `build_workflow(**agents)` | `build_workflow(**agents, max_report_attempts=1)` |
| Report-writer attempts | up to 2 (production) | 1 |
| After the last failed check | `remove_unsupported` | `remove_unsupported` |

Same agent objects in both graphs (production models and presets, default `few_shot` router,
MedlinePlus retriever), same inputs (all 21 cases), seed 42 on every LLM node, so the first draft
is identical in A and B and only the retry differs. `max_report_attempts` is a new
backward-compatible argument of `build_workflow` (`None` = production); the workflow is not
duplicated (`03_Orchestrator/workflow.py`, `03_Orchestrator/routing.py`).

Each run uses `graph.stream(..., stream_mode=["updates", "values"])` for the trace and an
`LLMCallCounter` LangChain callback, which counts every real chat-model request (including
parser retries) by graph node.

## Success definition

| Criterion | Rule | Not applicable when |
|---|---|---|
| validation | status == `expected_validation_status` | - |
| route | triage route == `expected_workflow_route` | null (TC20): the run must stop at validation |
| urgency | urgency == `expected_urgency` | the workflow stopped at validation |
| citations | last evidence check passed | the report writer did not run |

The citation criterion is the system's own evidence-checker rule (the test set defines no
expected citations). Success = all applicable criteria met and no node error.

## Metrics

Success rate, correct route rate, correct urgency rate, citation pass rate (final and first
attempt), mean LLM calls (all and report cases), mean latency, retry frequency, recovery rate.

## Outputs

| File | Content |
|---|---|
| `results/e3_case_results.json` | one record per case and condition |
| `results/e3_detailed.csv` | same as CSV (nodes visited, attempts, check problems, calls by node, latency) |
| `results/e3_traces.jsonl` | full `graph.stream` updates and LLM call log per run |
| `results/e3_metrics.json` | metadata + aggregated metrics per condition |
| `results/e3_interpretation.json` | data-driven summary |
| `plots/e3_success_rate.png`, `e3_routing_accuracy.png`, `e3_citation_rate.png`, `e3_llm_calls.png`, `e3_latency.png`, `e3_retry_recovery.png` | figures |
| `../failure_case.md` | documented failure taken from the traces |

## Findings

Not available yet - fill in from the notebook's *Interpretation* section after the run.
If no first draft fails the evidence check, the loop has nothing to correct on this test set;
the notebook reports that case explicitly.

## Limitations

10 report cases; the checker validates citation ids, not whether the passage supports the
claim; embedding requests are not counted as LLM calls; results depend on local hardware and
model builds.
