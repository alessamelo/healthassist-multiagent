# HealthAssist – Multi-Agent Laboratory Interpretation and Urgency Triage

HealthAssist is a local multi-agent system that interprets **renal and hepatic laboratory
results**, combines them with the symptoms the user reports, assigns an **urgency level**
(emergency / prompt / routine) and explains every abnormal value with **citations from
MedlinePlus**. It does not diagnose and does not replace a health professional.
All test data is synthetic.

## Installation and Execution

Requirements: Python 3.10+ and [Ollama](https://ollama.com/download) installed and running.
From the repository root:

```bash
pip install -r requirements.txt                                            # 1. dependencies
for m in qwen2.5:3b qwen2.5:7b nomic-embed-text; do ollama pull $m; done   # 2. models (bash)
streamlit run 01_Frontend/app.py                                           # 3. open http://localhost:8501
```

On Windows PowerShell, step 2 is
`"qwen2.5:3b","qwen2.5:7b","nomic-embed-text" | % { ollama pull $_ }`.

The MedlinePlus pages are already in `06_Knowledge_Base/documents/`. The ChromaDB index is
built automatically on the first search, which takes about 10 seconds.

Other ways to run it:

```bash
python -m 03_Orchestrator.cli                 # terminal demo + follow-up chat (memory)
python -m 05_Services.retrieval_service       # rebuild the vector index
python 06_Knowledge_Base/download_medlineplus.py   # download the MedlinePlus pages again
python -m pytest 08_Tests -q                  # tests (no Ollama needed, LLMs are mocked)
```

Optional `.env` file in the repository root (the defaults are shown):

```env
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL_SMALL=qwen2.5:3b
OLLAMA_MODEL_LARGE=qwen2.5:7b
OLLAMA_EMBED_MODEL=nomic-embed-text
HEALTHASSIST_USE_LLM=1
```

The workflow still completes when Ollama is not running or `HEALTHASSIST_USE_LLM=0`.
In that case the router uses its rules and the report uses a simple template.

## Project Structure

```text
healthassist-multiagent/
├── 00_Dataset_inspection/      dataset exploration notebook
├── 01_Frontend/                Streamlit interface (R13)
├── 02_Agents/                  one file per agent, in workflow order
│   ├── input_validator_agent.py    checks the submitted data (no LLM)
│   ├── patient_data_agent.py       organizes patient data; LLM extracts symptoms
│   ├── laboratory_agent.py         RunnableParallel: renal + hepatic tools + red flags
│   ├── safety_screener.py          warning-symptom rules with negation
│   ├── triage_router_agent.py      4 routes: EMERGENCY / RENAL / HEPATIC / NEEDS_INFO
│   ├── medical_retrieval_agent.py  RAG over MedlinePlus
│   ├── report_writer_agent.py      LLM report + rule-based emergency / needs-info reports
│   ├── evidence_checker.py         citation check of the retry loop
│   ├── follow_up_agent.py          follow-up questions with memory
│   └── prompts.py                  every ChatPromptTemplate
├── 03_Orchestrator/
│   ├── state.py                typed shared state
│   ├── routing.py              node names, conditional edges, final response
│   ├── workflow.py             the LangGraph StateGraph
│   └── cli.py                  terminal demo
├── 04_Schemas/                 Pydantic models (input, outputs of every agent)
├── 05_Services/
│   ├── llm_config.py           model + temperature / top-p / top-k per node
│   ├── ollama_service.py       ChatOllama factory, LLM error handling
│   ├── laboratory_service.py   tools: units, reference ranges, eGFR
│   └── retrieval_service.py    ChromaDB index + search tool
├── 06_Knowledge_Base/
│   ├── lab_reference.json      ranges, units, critical values, red-flag terms
│   ├── download_medlineplus.py downloads the knowledge base
│   ├── documents/              21 MedlinePlus pages (renal and hepatic)
│   └── chroma_db/              vector index (generated, not committed)
├── 08_Tests/                   pytest suite (LLMs mocked)
└── report/ai_usage_log.md      AI-usage log (report appendix)
```

## Workflow

```text
START -> input_validator --invalid--> END
             | valid
         patient_data_agent -> laboratory_agent -> triage_router
                                                       |
     +----------------+------------------+-------------+---------------+
     | EMERGENCY      | RENAL            | HEPATIC                     | NEEDS_INFO
 emergency_report  renal_retrieval   hepatic_retrieval          needs_info_report
     |                +---------+--------+                             |
    END                    report_writer <-----+                      END
                                |              | retry once if a citation is wrong
                          evidence_checker ----+
                                | done
                               END
```

| Node | What it does | LLM |
|---|---|---|
| `input_validator` | Checks types, values and required data | – |
| `patient_data_agent` | Organizes the data; extracts symptoms from the free text | 3B |
| `laboratory_agent` | 4 parallel branches: renal tools, hepatic tools, red-flag symptoms, out-of-scope tests. Combines them into findings + urgency | – |
| `triage_router` | Rules first (red flag → EMERGENCY). Otherwise the LLM picks the route, and it is accepted only if it matches the findings | 3B |
| `renal_retrieval` / `hepatic_retrieval` | Searches MedlinePlus in ChromaDB, filtered by system | embeddings |
| `report_writer` | Writes the report using only the retrieved sources, with citations | 7B |
| `evidence_checker` | Every explanation must cite an existing source; if not, retry once, then drop the unsupported text | – |
| `emergency_report` / `needs_info_report` | Fixed reports, no LLM | – |

After the report is ready, `FollowUpAgent` answers questions about it and remembers
the conversation of each session (`thread_id`).

## Course Requirements Map

| ID | Requirement | Where |
|---|---|---|
| R1 | ChatPromptTemplates (system role, variables, output format) | `02_Agents/prompts.py`: symptom extraction, triage (×3), report writer, follow-up |
| R2 | Few-shot or CoT | Symptom extraction (4 examples); triage few-shot (4 examples) and CoT |
| R3 | Sequential LCEL chain | `prompt \| llm \| parser \| verifier/Pydantic` in the patient data, triage and report agents |
| R4 | RunnableParallel (≥ 2 branches, combined) | `laboratory_agent.build_lab_analysis_chain`: 4 branches → `combine_results` |
| R5 | Router with ≥ 3 routes | LangGraph conditional edge after `triage_router`: EMERGENCY, RENAL, HEPATIC, NEEDS_INFO |
| R6 | Memory | `follow_up_agent.py`: LangGraph checkpointer (`InMemorySaver`), one history per `thread_id` |
| R7 | StateGraph, typed state, ≥ 4 nodes, conditional edges, loop | `03_Orchestrator/`: 10 nodes, 3 conditional edges, `evidence_checker → report_writer` retry loop |
| R8 | Tool use | `laboratory_service.py`: `check_reference_range`, `convert_units`, `calculate_egfr`; `retrieval_service.search_medlineplus` |
| R9 | Structured output | Pydantic models in `04_Schemas/`; Ollama JSON-schema output + `JsonOutputParser` |
| R10 | Open LLM | Qwen2.5 3B / 7B and nomic-embed-text via Ollama |
| R11 | Parameter tuning per node | `05_Services/llm_config.py` (table below) |
| R12 | Advanced technique | RAG over MedlinePlus (ChromaDB) |
| R13 | User interface | Streamlit (`01_Frontend/`) and CLI (`03_Orchestrator/cli.py`) |

### Inference parameters per node (R11)

| Node | Model | Preset | Temperature | Top-p | Top-k | Justification |
|---|---|---|---|---|---|---|
| `symptom_extraction` | 3B | deterministic | 0.1 | 0.9 | 20 | Must copy the patient's words, not paraphrase |
| `triage_router` | 3B | deterministic | 0.1 | 0.9 | 20 | Classification with 4 labels; the same case must always get the same route |
| `report_writer` | 7B | balanced | 0.6 | 0.9 | 40 | Fluent text for a patient, but close to the sources |
| `follow_up` | 3B | balanced | 0.6 | 0.9 | 40 | Short natural replies in a chat |

Presets for experiment E1: `deterministic` (0.1 / 0.9 / 20), `balanced` (0.6 / 0.9 / 40),
`creative` (1.0 / 0.95 / 100). Every LLM agent accepts `preset=...`, and the triage router
accepts `strategy="zero_shot" | "few_shot" | "cot"` (experiment E2).

## Frontend and Orchestrator Integration

The frontend calls the compiled `graph` from `03_Orchestrator/workflow.py` with
`{"patient_data": payload}`. The payload has this format:

```json
{
  "demographics": {"age": 54, "sex": "Female"},
  "symptoms": {"description": "...", "duration": "...", "additional_context": "..."},
  "medical_history": ["..."],
  "medications": ["..."],
  "laboratory_results": [{"test": "Creatinine", "value": 1.2, "unit": "mg/dL", "date": "2026-11-20",
                          "reference_interval": {"lower": 0.6, "upper": 1.2}}]
}
```

- **Validation fails or a node errors:** the state contains `response` (a `WorkflowResponse`),
  and the frontend shows the validation screen.
- **The report is produced:** the state keys match the report sections. These are
  `patient_summary`, `laboratory_analysis`, `retrieved_evidence`, `safety_screening`, and
  `final_report` → `clinical_integration`, `explanations`, `recommendations`. The triage
  decision appears under "Additional Workflow Output".

## Disclaimer

HealthAssist is an educational project. Its outputs are not medical diagnoses, prescriptions,
or substitutes for professional healthcare evaluation.
