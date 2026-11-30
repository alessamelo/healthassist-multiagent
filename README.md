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

### 1. Clone the repository

```bash
git clone <repository-url>
cd healthassist-multiagent
```

### 2. Create a virtual environment

```bash
python -m venv .venv_agentes
```

### 3. Activate the virtual environment

**Windows – CMD:**

```cmd
.venv_agentes\Scripts\activate.bat
```

**Windows – PowerShell:**

```powershell
.\.venv_agentes\Scripts\Activate.ps1
```

### 4. Install dependencies

Upgrade pip:

```bash
python -m pip install --upgrade pip
```

Install the required packages:

```bash
pip install -r requirements.txt
```

### 5. Configure environment variables

Create a `.env` file in the project root directory and configure the required variables.

Example:

```env
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=your_model_name
```

Replace the model name with the Ollama model configured for the project.

### 6. Configure Ollama

Install Ollama and download the model required by the agents.

For example:

```bash
ollama pull llama3.2
```

Start the Ollama service and verify that it is running:

```bash
ollama list
```

Ensure that the model specified in `.env` matches the downloaded model.

### 7. Run the application

From the project root directory, execute:

```bash
streamlit run 01_Frontend/app.py
```

The application will be available at:

```text
http://localhost:8501
```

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

Ollama is used only to structure the free-text symptom description. Each LLM item must quote an
excerpt that is present in the text, or it is discarded. If Ollama is not running, the agent still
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
- **Ollama:** Local LLM inference.
- **ChromaDB:** Vector database for medical knowledge retrieval.
- **Pydantic:** Data validation and structured schemas.

## Disclaimer

HealthAssist is an experimental clinical support system intended for preliminary information organization and evidence retrieval. Its outputs are not medical diagnoses, prescriptions, or substitutes for professional healthcare evaluation.