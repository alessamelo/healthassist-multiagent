# HealthAssist - Experimental evaluation (E1-E3)

Three experiments that justify the main LLM and architecture choices of HealthAssist, run with
the real agents, the real LangGraph workflow and local Ollama models.

| Exp. | Question | Node / component | Notebook |
|---|---|---|---|
| **E1** | Which inference preset (deterministic / balanced / creative) gives the best balance of quality, consistency and latency? | `ReportWriterAgent` | [`E1/E1_parameters.ipynb`](E1/E1_parameters.ipynb) |
| **E2** | Do few-shot or chain-of-thought prompts route better than zero-shot? | `TriageRouterAgent` | [`E2/E2_prompting.ipynb`](E2/E2_prompting.ipynb) |
| **E3** | Does the evidence-checker reflection/retry loop improve reliability, and is its cost justified? | LangGraph workflow, with vs. without retry | [`E3/E3_agent_strategies.ipynb`](E3/E3_agent_strategies.ipynb) |

Debugging evidence: [`failure_case.md`](failure_case.md), written by the E3 notebook from a
failure that actually happened in the recorded traces.

## Execution status

| | Status |
|---|---|
| Implementation (notebooks, shared code, retry toggle, tests) | **Implemented** |
| Test-set validation and deterministic checks (no LLM) | **Executed successfully** - all 21 `expected_route` and `triage_case_text` values are reproduced by the current code |
| Notebook code paths (with a mock LLM, outputs discarded) | **Executed successfully** in the development environment |
| E1, E2, E3 with Ollama models | **Not executed yet** - the development environment had no Ollama server or model weights. `results/` and `plots/` are empty until the notebooks are run on a machine with Ollama. |

No number in this folder comes from a mock: result files only appear after a real run.

## Dataset

All experiments use the existing shared test set **`experiments/test_cases.json`**
(read-only; its SHA-256 is recorded in every results file).

* 21 cases from Synthea synthetic patients (11 base + 10 challenge cases).
* `expected_route`: RENAL 5, HEPATIC 6, EMERGENCY 4, NEEDS_INFO 6 - all four routes covered.
* `expected_workflow_route`: RENAL 4, HEPATIC 6, EMERGENCY 4, NEEDS_INFO 6, null 1 (TC20 stops
  at input validation: no age/sex).
* Ground-truth fields: `expected_validation_status`, `expected_route`,
  `expected_workflow_route`, `expected_urgency`, `expected_red_flags`,
  `expected_abnormal_findings`, `expected_out_of_scope_tests`, `expected_clinical_routes`,
  `triage_case_text`, plus `rationale` and `ambiguity_notes`.
* Ambiguous cases are documented in the file itself (`ambiguity_notes`): for TC16 and TC20 the
  clinical label differs from the system route; TC18 has competing renal/hepatic findings.
* The file has no expected-citation field. E1/E3 use the evidence checker's own rule
  (every explanation cites an existing source id) and say so explicitly.

Note on the file name: the task description refers to `experiments/test-cases.json`; the
repository file is `experiments/test_cases.json` (underscore). It is the same shared test set
(its metadata names it "HealthAssist shared evaluation test set (E1-E3)"); it was used as is and
not renamed or copied. `00_Dataset_inspection/test_cases.json` is a different, older file and is
not used.

## How to run (on a machine with Ollama)

```bash
# from the repository root, with the project's virtual environment active
pip install -r requirements.txt -r experiments/requirements.txt
ollama pull qwen2.5:3b && ollama pull qwen2.5:7b && ollama pull nomic-embed-text
ollama serve                                   # if it is not already running

# quick check that each notebook works (tiny subset, written to results/smoke/)
HA_SMOKE=1 jupyter nbconvert --to notebook --execute --inplace experiments/E2/E2_prompting.ipynb

# full experiments (results/ and plots/ of each experiment)
jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=-1 experiments/E1/E1_parameters.ipynb
jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=-1 experiments/E2/E2_prompting.ipynb
jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=-1 experiments/E3/E3_agent_strategies.ipynb
```

On Windows PowerShell use `$env:HA_SMOKE="1"` instead of `HA_SMOKE=1`, or open the notebooks
in Jupyter/VS Code and set `SMOKE = True` in the first code cell. Models are taken from `.env`
(`OLLAMA_MODEL_SMALL`, `OLLAMA_MODEL_LARGE`, `OLLAMA_EMBED_MODEL`) exactly as in the app.
If Ollama or a model is missing, the notebook stops at the environment cell with
`EXPERIMENT NOT EXECUTED: ...` and writes no results.

Approximate size of a full run: E1 = 90 report-writer calls (7B), E2 = 63 router calls (3B),
E3 = 42 workflow runs.

## Layout

```text
experiments/
├── test_cases.json            existing shared test set (unchanged)
├── data_preparation/          existing EDA outputs used to build the test set (unchanged)
├── shared/                    code used by the notebooks
│   ├── common.py              loader/validator, Ollama checks, LLMCallCounter, saving, plots
│   ├── e1.py  e2.py  e3.py    runner, scoring and aggregation of each experiment
├── E1/ E2/ E3/                notebook, README, results/, plots/
├── failure_case.md            documented failure (generated by the E3 notebook)
└── requirements.txt           extra packages to execute the notebooks
```

## Reproducibility

* Every notebook records timestamps, model names, the options really sent to Ollama (read back
  from the ChatOllama object), `/api/show` model details, package versions, git commit and the
  test-set hash, together with per-call latency and the raw model output.
* Seeds: E1 uses seed = 1000 x run + case index (independent but reproducible runs), E2 and E3
  use seed 42 on every LLM node. Production presets keep `seed=None`; seeds are set only on
  copies of the models inside the experiments.
* Production code is unchanged except one backward-compatible argument:
  `build_workflow(max_report_attempts=None)` (default = production retry). It is covered by
  `08_Tests/test_retry_toggle.py`.

## Findings

To be written from the executed notebooks (each notebook prints a data-driven summary in its
*Interpretation* section and saves it to `results/*_interpretation.json`). See the per-experiment
READMEs.

## Limitations

* Small test set (21 cases, 10 of them reach the report writer): no significance tests.
* Quality and citation metrics are structural checks, not a clinical review.
* Results depend on the local hardware, the Ollama version and the model builds.
