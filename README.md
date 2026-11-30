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
│   ├── app.py
│   ├── components/
│   │   ├── patient_form.py
│   │   ├── laboratory_form.py
│   │   └── report_view.py
│   └── assets/
│
├── 02_Agents/
│   ├── __init__.py
│   ├── patient_data_agent.py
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
│   └── report_schema.py
│
├── 05_Services/
│   ├── __init__.py
│   ├── ollama_service.py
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
│   ├── test_patient_agent.py
│   ├── test_laboratory_agent.py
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