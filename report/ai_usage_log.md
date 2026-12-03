# AI-Usage Log

Required by the project specification (Section 5). A summary of this log is Appendix A of the
report (Table VIII).

Two tools were used. **ChatGPT** was used only to improve the prompts that we then gave to
Claude. **Claude** (Claude Code and Claude Cowork) was used to analyze the requirements and
propose an architecture, to generate and improve code, to explain the architecture and propose
changes, to build the evaluation, to improve the writing of the paper, and to analyze and
summarize the bibliographic sources. The authors made every design decision and are responsible
for every line submitted.

| Date | Tool | What it produced | What we changed / verified |
|---|---|---|---|
| Proposal stage | ChatGPT | Clearer versions of our prompts to Claude for analyzing the course requirements (R1–R13), comparing design options and proposing an architecture | We wrote the first prompts and reviewed the improved versions before using them |
| Proposal stage | Claude | Analysis of the requirements and candidate architectures (agents, routes, models, LangGraph state) from those prompts | We chose the final architecture (agents, routes, models) |
| 2026-11-30 | Claude (Cowork) | Streamlit frontend redesign: top navigation, Home/HealthAssist/Demo/Contact pages, multi-step forms, processing screen, report view, CSS design system, SVG icons and logo | We reviewed every page in the browser; this design was kept as final and the backend was later adapted to it (state keys match `REPORT_SECTIONS`) |
| 2026-11-30 | Claude (Cowork) | Phase 1: Pydantic schemas (`04_Schemas`), Input Validator Agent, initial LangGraph workflow, frontend validation view, tests | We ran the tests and checked the validation view with valid and invalid inputs |
| 2026-11-30 | Claude (Cowork) | Phase 2: Patient Data Agent, Ollama client, workflow extension (2 nodes), patient summary view, tests with mocked LLM | We ran the tests and the agent with the local Ollama model |
| 2026-11-30 | Claude (Cowork) | Phase 2.5: migration to LangChain (`ChatOllama`, `ChatPromptTemplate`, few-shot prompt, LCEL chain with retry), per-node parameter configuration (R11), README requirements map, this log | We ran the tests after the migration and kept one parameter preset per node |
| 2026-12-01 | Claude Code | Revised proposal (`proposal/Proposal_v2.md`) after the instructor's feedback: scope reduced to renal + hepatic, single synthetic dataset, lab interpretation and urgency triage instead of diagnosis, 4 named routes | We chose the two organ systems (renal and hepatic), the dataset (Synthea) and the four routes, following the instructor's conditions |
| 2026-12-01 | Claude Code | Phase 3 backend: lab tools and rule table, MedlinePlus download + ChromaDB RAG, laboratory agent (RunnableParallel), safety screener, triage router (4 routes, 3 prompting strategies), report writer, evidence checker (retry loop), follow-up agent (memory), new 10-node LangGraph workflow, CLI, tests, README | We asked for simple, commented code and kept every safety decision (lab interpretation, urgency, emergencies) in deterministic rules, with the LLMs only for text tasks. We ran the tests and the full graph with the real models on cases of all four routes |
| 2026-12-01 | Claude Code | Explanations of the architecture and the code, module by module (including a Spanish explainer PDF), and proposals of changes | We used them to study the code for the oral defense and confirmed each proposed change before it was applied |
| 2026-12-02 | Claude (Cowork) | Follow-up chat in the Streamlit report view reusing `FollowUpAgent` and its `InMemorySaver` (session `thread_id`, report context stored once, error handling, stricter follow-up prompt), tests, README section | We tried the chat in the app with and without Ollama running and ran all tests |
| 2026-12-02 | Claude (Cowork) | Report page redesign (overview, tabs, readable tables and source cards, print of all tabs), chat always visible below the tabs, recognition of test names with an abbreviation in parentheses and eGFR in mL/min, tests, `CHANGES.md` | We tried each change in the app, added tests for the two fixes and checked that all earlier tests still passed |
| 2026-12-02 | Claude | Evaluation: shared test set of 21 synthetic cases derived from Synthea (`experiments/test_cases.json`), E1–E3 notebooks, shared code, retry switch for E3 (`max_report_attempts`), metrics, plots, `failure_case.md` | We ran the notebooks in smoke mode (`HA_SMOKE=1`) on a laptop CPU, from a fresh clone, and then in full on an RTX 4060 PC (results in commit 33fdef2). The repository then had 177 passing tests |
| 2026-12-02 / 03 | Claude Code | Wording and editing of the IEEE paper (structure from the course outline, LaTeX tables, workflow diagram) | We provided the content, results and decisions; asked for each technical term to be explained on first use; checked every claim about the system against the code and every number against `experiments/E*/results/`; found that the test set has 12 base + 9 challenge cases (not 11 + 10) |
| 2026-12-02 / 03 | Claude | Search and analysis of related work, a summary of each source for our reading, BibTeX entries | We read the summaries before citing each source; authors, journal, volume, pages, year and DOI of every journal and conference entry were checked against Crossref (2026-12-03) |

## Notes

- All test data and few-shot examples are synthetic.
- AI-generated code was run and tested before each commit. Results: see `08_Tests/` (`python -m pytest 08_Tests -v`).
- Both team members must be able to explain every module during the oral defense.
