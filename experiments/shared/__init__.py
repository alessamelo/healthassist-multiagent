"""Shared utilities for the HealthAssist experiments (E1-E3).

    common   paths, test-set loader/validator, Ollama checks, LLM-call counter,
             run metadata, result saving, plotting style
    e1       inference-parameter experiment (ReportWriterAgent)
    e2       prompting-strategy experiment (TriageRouterAgent)
    e3       reflection/retry experiment (LangGraph workflow)

The notebooks in experiments/E1, E2 and E3 import these modules, so the logic
can be unit-tested and reused, and the notebooks stay readable.
"""
