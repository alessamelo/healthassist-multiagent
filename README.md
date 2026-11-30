Stepst To run the code

create an environment
python -m venv .venv_agentes


activarlo 
.venv_agentes\Scripts\activate.bat

instalar dependencias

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