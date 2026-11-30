# HealthAssist – Multi-Agent Clinical Support System

HealthAssist is a local multi-agent system designed to organize patient information, analyze laboratory results, retrieve relevant medical evidence, and generate preliminary clinical support reports. The system does not provide medical diagnoses or replace professional medical evaluation.

## Project Structure

```text
healthassist-multiagent/
│
├── 00_Dataset_inspection/
│   └── dataset.ipynb
│
├── 01_Frontend/
│   ├── app.py                  # Page config + top navigation (st.navigation)
│   ├── config.py               # Paths, orchestrator entry point, report mapping, contacts
│   ├── navigation.py           # Page registry used for cross-page links
│   ├── views/                  # One module per main section
│   │   ├── home.py
│   │   ├── healthassist.py     # Guided flow: forms -> processing -> report
│   │   ├── demo.py
│   │   └── contact.py
│   ├── components/             # Reusable UI pieces
│   │   ├── ui.py               # Icons, headers, callouts, disclaimer, footer
│   │   ├── styles.py           # Loads styles/main.css
│   │   ├── progress.py
│   │   ├── patient_form.py
│   │   ├── laboratory_form.py
│   │   ├── loading_view.py
│   │   └── report_view.py
│   ├── services/
│   │   └── workflow_client.py  # Runs the LangGraph workflow in a background thread
│   ├── styles/
│   │   └── main.css            # Design tokens and component styles
│   └── assets/                 # Logo, illustrations, icons, demo.mp4
│
├── 02_Agents/
│   ├── __init__.py
│   ├── input_validator_agent.py        # Phase 1 (implemented)
│   ├── patient_data_agent.py           # Phase 2 (implemented)
│   ├── laboratory_agent.py
│   ├── medical_retrieval_agent.py
│   ├── safety_screener.py
│   └── clinical_integration_agent.py
│
├── 03_Orchestrator/
│   ├── __init__.py
│   ├── workflow.py
│   ├── routing.py
│   └── state.py
│
├── 04_Schemas/
│   ├── __init__.py
│   ├── patient_schema.py
│   ├── laboratory_schema.py
│   ├── patient_summary_schema.py       # Phase 2
│   └── report_schema.py
│
├── 05_Services/
│   ├── __init__.py
│   ├── ollama_service.py               # Phase 2 (implemented)
│   ├── retrieval_service.py
│   └── laboratory_service.py
│
├── 06_Knowledge_Base/
│   ├── documents/
│   └── chroma_db/
│
├── 07_Dataset/
│   ├── raw/
│   └── processed/
│
├── 08_Tests/
│   ├── conftest.py
│   ├── test_schemas.py
│   ├── test_input_validator.py
│   ├── test_patient_data_agent.py
│   ├── test_ollama_service.py
│   └── test_workflow.py
│
├── .env
├── .gitignore
├── requirements.txt
└── README.md
```

## Installation and Execution

Requirements: Python 3.10+ and [Ollama](https://ollama.com/download) installed and running.
From the repository root:

```bash
pip install -r requirements.txt     # 1. Python dependencies (use a virtual environment if you prefer)
ollama pull qwen2.5:3b              # 2. small model: routing and extraction
ollama pull qwen2.5:7b              # 3. large model: explanations and reports
streamlit run 01_Frontend/app.py    # 4. open http://localhost:8501
```

Optional `.env` file in the repository root (the defaults are shown):

```env
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL_SMALL=qwen2.5:3b
OLLAMA_MODEL_LARGE=qwen2.5:7b
HEALTHASSIST_USE_LLM=1
```

The application also works when Ollama is not running. Validation and rule-based steps still
complete, and LLM steps report that the model is unavailable.

<details>
<summary>Using a virtual environment on Windows</summary>

```powershell
python -m venv .venv_agentes
.\.venv_agentes\Scripts\Activate.ps1     # CMD: .venv_agentes\Scripts\activate.bat
```
</details>

## Course Requirements Map

| ID | Requirement | Where | Status |
|---|---|---|---|
| R1 | ChatPromptTemplates (system role, variables, output format) | `02_Agents/prompts.py` | 1 of 3 (more are added with the next agents) |
| R2 | Few-shot or CoT | `SYMPTOM_EXTRACTION_PROMPT`: 4 synthetic examples | Done |
| R3 | Sequential LCEL chain | `patient_data_agent.build_symptom_extraction_chain`: prompt \| llm \| parser \| verifier | Done |
| R4 | RunnableParallel | Planned: laboratory analysis and evidence retrieval | Pending |
| R5 | Router with 3+ routes | Validation router (valid / invalid / error). Planned: urgency router | Partial |
| R6 | Memory | Planned: follow-up questions about the report | Pending |
| R7 | StateGraph: 4+ nodes, conditional edges, loop/retry | `03_Orchestrator/` (2 nodes and a conditional edge; LCEL retry on parse errors). Planned: report checker loop | Partial |
| R8 | Tool use | Planned: reference-range tool and retriever | Pending |
| R9 | Structured output | Pydantic schemas in `04_Schemas/`, JSON parser with schema validation | Done |
| R10 | Open LLM | Ollama via `langchain-ollama` (`05_Services/ollama_service.py`) | Done |
| R11 | Parameter tuning per node | `05_Services/llm_config.py` (see table below) | Done for current nodes |
| R12 | Advanced technique | Multi-agent LangGraph workflow (RAG planned) | In progress |
| R13 | User interface | Streamlit (`01_Frontend/`) | Done |

### Inference parameters per node (R11)

| Node | Model | Preset | Temperature | Top-p | Top-k | Justification |
|---|---|---|---|---|---|---|
| `symptom_extraction` | small | deterministic | 0.1 | 0.9 | 20 | Faithful copying of the patient's words; a low temperature and a narrow candidate set reduce paraphrasing and invented symptoms |

Presets for experiment E1: `deterministic` (0.1 / 0.9 / 20), `balanced` (0.6 / 0.9 / 40) and
`creative` (1.0 / 0.95 / 100). Run a node with another preset using
`PatientDataAgent(preset="balanced")` or `get_chat_model(node, preset=...)`.

## Implementation Status

**Phase 1 (implemented):** Pydantic schemas (`04_Schemas`), Input Validator Agent
(`02_Agents/input_validator_agent.py`) and a minimal LangGraph workflow:

```text
START -> input_validator -> conditional routing -> END
           (valid | invalid/incomplete | error)
```

The validator checks structure, types and values, and confirms that the required information
(age, sex, and a symptom description or at least one laboratory result) is present. It returns
one of three statuses: `valid`, `incomplete` or `invalid`. It performs no clinical interpretation.
Reference intervals are optional. When one is not provided, it is reported as recommended
information. The other agents, ChromaDB and report generation are not implemented yet.

**Phase 2 (implemented):** Patient Data Agent (`02_Agents/patient_data_agent.py`):

```text
START -> input_validator --valid--> patient_data_agent -> END
                         --invalid / incomplete / error--> END
```

The agent organizes validated data into a `PatientSummary`. It covers demographics, symptoms,
medical history, medications, data gaps, and a summary text built only from reported values.
Every value is tagged with its provenance:

- `reported`: entered by the user, preserved as written.
- `extracted`: taken from the user's own text, with the exact supporting excerpt.
- `inferred`: derived by a documented rule (for example, the age group).

Ollama is used only to structure the free-text symptom description. This runs as an LCEL chain:
`SYMPTOM_EXTRACTION_PROMPT` (few-shot) | `ChatOllama` | `JsonOutputParser` | verifier.
Each LLM item must quote an excerpt that is present in the text, or it is discarded. If Ollama is not running, the agent still
completes and the description is kept verbatim. Set `HEALTHASSIST_USE_LLM=0` to disable LLM use.
The tests always run with mocked LLM responses.

Numbered folders cannot be imported with the `import` statement. Use `importlib` from the
repository root instead:

```python
import importlib
workflow = importlib.import_module("03_Orchestrator.workflow")
response = workflow.run_workflow(payload)   # WorkflowResponse (Pydantic)
```

## Frontend and Orchestrator Integration

The frontend sends the patient payload below to the workflow defined in
`03_Orchestrator/workflow.py`:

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

`workflow.py` must expose one of the following (searched in this order, see `01_Frontend/config.py`):

1. `graph` / `app` / `workflow`: a compiled LangGraph graph (preferred). It is invoked with `{"patient_data": payload}`.
2. `build_workflow()` / `build_graph()` / `create_workflow()`: a factory that returns the graph.
3. `run_workflow(patient_data)`: a function that returns the result.

In Phase 1, the final state contains `response` (a `WorkflowResponse`), which the frontend
displays as a validation result.

When a compiled graph is used, the processing screen lists the graph nodes and marks each
one as completed when LangGraph actually reports it while streaming. No simulated progress
is shown. If the orchestrator is missing or raises an error, the error is displayed with a
retry option. No mock results are ever generated.

The report maps keys of the returned state to report sections. Examples are
`laboratory_analysis`, `retrieved_evidence`, `safety_screening`, `clinical_integration` and
`recommendations`. A nested `final_report` dictionary is also supported. Adjust
`REPORT_SECTIONS` in `config.py` to match `04_Schemas/report_schema.py`. Keys that do not
match any section are displayed under "Additional Workflow Output", and the complete response
is always available as JSON.

The demo video is read from `01_Frontend/assets/demo.mp4`.

## Running Tests

To execute the project tests:

```bash
python -m pytest 08_Tests/ -v
```

## Technologies

- **Python:** Main programming language.
- **Streamlit:** Frontend interface.
- **LangGraph:** Multi-agent workflow orchestration.
- **LangChain (langchain-core, langchain-ollama):** Prompt templates, LCEL chains, output parsers.
- **Ollama:** Local LLM inference with open-weight models (Qwen2.5).
- **ChromaDB:** Vector database for medical knowledge retrieval.
- **Pydantic:** Data validation and structured schemas.

## Disclaimer

HealthAssist is an experimental clinical support system intended for preliminary information organization and evidence retrieval. Its outputs are not medical diagnoses, prescriptions, or substitutes for professional healthcare evaluation.