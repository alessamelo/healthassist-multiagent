"""
HealthAssist services.

    llm_config          model and temperature / top-p / top-k for every LLM node (R11)
    ollama_service      ChatOllama factory and LLM error handling (R10)
    laboratory_service  lab tools: units, reference ranges, eGFR (R8)
    retrieval_service   ChromaDB index and MedlinePlus search tool (R12)

Import from the repository root with importlib:
    importlib.import_module("05_Services.laboratory_service")
"""
