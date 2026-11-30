# AI-Usage Log

Required by the project specification (Section 5). It goes in the report appendix.
Fill in the last column for every entry: what the team reviewed, changed or rejected.

| Date | Tool | What it produced | What we changed / verified |
|---|---|---|---|
| 2026-11-30 | Claude (Cowork) | Streamlit frontend redesign: top navigation, Home/HealthAssist/Demo/Contact pages, multi-step forms, processing screen, report view, CSS design system, SVG icons and logo | _to complete_ |
| 2026-11-30 | Claude (Cowork) | Phase 1: Pydantic schemas (`04_Schemas`), Input Validator Agent, initial LangGraph workflow, frontend validation view, tests | _to complete_ |
| 2026-11-30 | Claude (Cowork) | Phase 2: Patient Data Agent, Ollama client, workflow extension (2 nodes), patient summary view, tests with mocked LLM | _to complete_ |
| 2026-11-30 | Claude (Cowork) | Phase 2.5: migration to LangChain (`ChatOllama`, `ChatPromptTemplate`, few-shot prompt, LCEL chain with retry), per-node parameter configuration (R11), README requirements map, this log | _to complete_ |

## Notes

- All test data and few-shot examples are synthetic.
- AI-generated code was run and tested before each commit. Results: see `08_Tests/` (`python -m pytest 08_Tests -v`).
- Both team members must be able to explain every module during the oral defense.
