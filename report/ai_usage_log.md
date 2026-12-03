# AI-Usage Log

Required by the project specification (Section 5). It goes in the report appendix.
Fill in the last column for every entry: what the team reviewed, changed or rejected.

| Date | Tool | What it produced | What we changed / verified |
|---|---|---|---|
| 2026-11-30 | Claude (Cowork) | Streamlit frontend redesign: top navigation, Home/HealthAssist/Demo/Contact pages, multi-step forms, processing screen, report view, CSS design system, SVG icons and logo | _to complete_ |
| 2026-11-30 | Claude (Cowork) | Phase 1: Pydantic schemas (`04_Schemas`), Input Validator Agent, initial LangGraph workflow, frontend validation view, tests | _to complete_ |
| 2026-11-30 | Claude (Cowork) | Phase 2: Patient Data Agent, Ollama client, workflow extension (2 nodes), patient summary view, tests with mocked LLM | _to complete_ |
| 2026-11-30 | Claude (Cowork) | Phase 2.5: migration to LangChain (`ChatOllama`, `ChatPromptTemplate`, few-shot prompt, LCEL chain with retry), per-node parameter configuration (R11), README requirements map, this log | _to complete_ |

| 2026-12-01 | Claude Code | Revised proposal (`proposal/Proposal_v2.md`) after the instructor's feedback: scope reduced to renal + hepatic, single synthetic dataset, lab interpretation and urgency triage instead of diagnosis, 4 named routes | _to complete_ |
| 2026-12-01 | Claude Code | Phase 3 backend: lab tools and rule table, MedlinePlus download + ChromaDB RAG, laboratory agent (RunnableParallel), safety screener, triage router (4 routes, 3 prompting strategies), report writer, evidence checker (retry loop), follow-up agent (memory), new 10-node LangGraph workflow, CLI, tests, README | _to complete_ |
| 2026-12-02 | Claude (Cowork) | Follow-up chat in the Streamlit report view reusing `FollowUpAgent` and its `InMemorySaver` (session `thread_id`, report context stored once, error handling, stricter follow-up prompt), tests, README section | _to complete_ |
| 2026-12-02 | Claude (Cowork) | Report page redesign (overview, tabs, readable tables and source cards, print of all tabs), chat always visible below the tabs, recognition of test names with an abbreviation in parentheses and eGFR in mL/min, tests, `CHANGES.md` | _to complete_ |

## Notes

- All test data and few-shot examples are synthetic.
- AI-generated code was run and tested before each commit. Results: see `08_Tests/` (`python -m pytest 08_Tests -v`).
- Both team members must be able to explain every module during the oral defense.
