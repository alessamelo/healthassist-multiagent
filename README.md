# HealthAssist

**A local multi-agent assistant that explains kidney and liver blood tests, with cited sources
and an urgency level.**

You enter a patient's age, sex, symptoms and laboratory results. HealthAssist then:

1. finds which kidney and liver values are outside the normal range;
2. decides how soon the patient should see a doctor: **emergency**, **prompt** or **routine**;
3. explains each abnormal value in plain language, citing the
   [MedlinePlus](https://medlineplus.gov) page it used;
4. answers follow-up questions about the report.

Everything runs on your own computer with open models (Qwen2.5 through
[Ollama](https://ollama.com)), so no patient data leaves the machine.

> **Important:** HealthAssist is a university project (Intelligent Agents, Yachay Tech, by
> Alessa Melo and Daniel Troya). It does not diagnose and does not replace a health
> professional. All the data in this repository is synthetic.

## Demo Video

[![HealthAssist demo video (3:37)](report/demo_thumbnail.jpg)](video_example.mp4)

Click the image to open the video ([`video_example.mp4`](video_example.mp4)). If GitHub does
not play it in the page, use **View raw** or the download button.

The video runs three synthetic patients from the test set (`experiments/test_cases.json`)
through the web app:

| Case | Laboratory results | Route | Urgency |
|---|---|---|---|
| TC01 | Creatinine slightly high (1.4 mg/dL) | RENAL | routine |
| TC02 | eGFR mildly low (51 mL/min/1.73 m², calculated from creatinine) | RENAL | routine |
| TC08 | No kidney or liver value outside its range | NEEDS_INFO | routine |

For each case it shows the patient form, the agents working step by step, the report with its
MedlinePlus sources, the JSON download and the follow-up chat.

## Contents

- [Quick Start](#quick-start)
- [How to Use the App](#how-to-use-the-app)
- [How It Works](#how-it-works)
- [Follow-up Questions (Conversation Memory)](#follow-up-questions-conversation-memory)
- [Course Requirements Map](#course-requirements-map)
- [Experimental Evaluation (E1-E3)](#experimental-evaluation-e1-e3)
- [Project Structure](#project-structure)
- [Frontend and Orchestrator Integration](#frontend-and-orchestrator-integration)

## Quick Start

You need **Python 3.10+** and **[Ollama](https://ollama.com/download)** installed and
running. From the repository root:

```bash
pip install -r requirements.txt                                            # 1. dependencies
for m in qwen2.5:3b qwen2.5:7b nomic-embed-text; do ollama pull $m; done   # 2. models (bash)
streamlit run 01_Frontend/app.py                                           # 3. open http://localhost:8501
```

On Windows PowerShell, step 2 is
`"qwen2.5:3b","qwen2.5:7b","nomic-embed-text" | % { ollama pull $_ }`.

The models are downloaded only once (about 7 GB in total). The MedlinePlus pages are already
in `06_Knowledge_Base/documents/`, and the search index (ChromaDB) is built automatically on
the first search, which takes about 10 seconds.

## How to Use the App

1. Open **HealthAssist** in the top navigation bar.
2. **Patient information:** age, sex, the symptoms in the patient's own words, previous
   conditions and medications.
3. **Laboratory results:** one row per test (name, value, unit and date). The reference range
   of the patient's laboratory is optional.
4. **Review** the data and click **Run HealthAssist analysis**. The screen shows each agent as
   it finishes.
5. **Read the report.** The *At a glance* box gives the urgency level and the recommended
   professional; the tabs show the explanations with their sources, the table of values,
   the retrieved passages, the patient data and how the report was made.
6. **Ask a follow-up question** below the report, for example "What does a high creatinine
   value mean?".

HealthAssist interprets ten tests: creatinine, BUN, eGFR, potassium and sodium (kidney), and
ALT, AST, alkaline phosphatase, total bilirubin and albumin (liver). Other tests, such as
glucose, are listed as not interpreted.

### Other Ways to Run It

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

## How It Works

HealthAssist is a LangGraph graph of ten steps (nodes) that share one typed state. Rules and
Python tools take every safety decision (lab interpretation, urgency, emergencies); the
language models only extract the symptoms, propose a route and write the explanations.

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
the conversation of each session (`thread_id`). See
[Follow-up Questions (Conversation Memory)](#follow-up-questions-conversation-memory).

## Follow-up Questions (Conversation Memory)

Below every generated report (after the tabs, above the medical disclaimer), the Streamlit
app shows **Ask a Follow-up Question**; the overview at the top links to it.
The user can ask several questions in a row (for example "What does a high creatinine
value mean?" and then "And what should I do next?"); the assistant answers using the
report and the previous turns of the same conversation. The CLI offers the same chat.

How it works:

- **One agent, one checkpointer.** The frontend reuses the existing `FollowUpAgent`
  (`02_Agents/follow_up_agent.py`) and its LangGraph `InMemorySaver`. A single instance
  is created per Streamlit process with `st.cache_resource`; no new memory is created per
  question or rerun.
- **One conversation per session and report.** `01_Frontend/services/follow_up_client.py`
  stores a random `thread_id` in `st.session_state`. It survives Streamlit reruns, a new
  assessment or resubmission starts a new conversation, and different browser sessions
  never share a `thread_id`, so their histories are isolated.
- **Report context stored once.** The first question sends a compact context built only
  from the workflow output (final report, laboratory findings, urgency and red flags,
  route, titles and URLs of the cited sources). The graph state keeps it for the
  following turns, so it is not repeated in every message.
- **History from the checkpointer.** The chat is redrawn from the stored messages on
  every rerun, in chronological order and without duplicates.
- **Errors.** Empty questions, Ollama not running, `HEALTHASSIST_USE_LLM=0`, and empty or
  unusable answers are shown as a message under the chat; a failed turn is removed from
  the conversation so no question is left without an answer.
- **Safety.** The follow-up prompt only allows the report and the conversation as sources,
  forbids diagnoses and prescriptions, and does not allow lowering the urgency level or
  contradicting the safety warnings.

Limitations:

- `InMemorySaver` keeps conversations in RAM. They are lost when the Streamlit app (or
  the CLI) restarts, and they are not shared between processes. A persistent
  checkpointer (e.g. SQLite) would be needed to keep them.
- Conversations are never deleted while the app runs, so memory use grows with the
  number of sessions. This is acceptable for a local, single-user prototype.
- Answers can only be as complete as the report: questions about information that is
  not in the report are answered by saying so and suggesting a health professional.

## Course Requirements Map

| ID | Requirement | Where |
|---|---|---|
| R1 | ChatPromptTemplates (system role, variables, output format) | `02_Agents/prompts.py`: symptom extraction, triage (×3), report writer, follow-up |
| R2 | Few-shot or CoT | Symptom extraction (4 examples); triage few-shot (4 examples) and CoT |
| R3 | Sequential LCEL chain | `prompt \| llm \| parser \| verifier/Pydantic` in the patient data, triage and report agents |
| R4 | RunnableParallel (≥ 2 branches, combined) | `laboratory_agent.build_lab_analysis_chain`: 4 branches → `combine_results` |
| R5 | Router with ≥ 3 routes | LangGraph conditional edge after `triage_router`: EMERGENCY, RENAL, HEPATIC, NEEDS_INFO |
| R6 | Memory | `follow_up_agent.py`: LangGraph checkpointer (`InMemorySaver`), one history per `thread_id`; used by the Streamlit follow-up chat and the CLI |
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

## Experimental Evaluation (E1-E3)

The experiments that justify these choices are in [`experiments/`](experiments/README.md),
all on the shared test set `experiments/test_cases.json` (21 cases, all four routes):

| Exp. | Question | Notebook |
|---|---|---|
| E1 | Inference presets of the report writer: quality, consistency, latency | [`experiments/E1/E1_parameters.ipynb`](experiments/E1/E1_parameters.ipynb) |
| E2 | Zero-shot vs few-shot vs CoT prompts of the triage router | [`experiments/E2/E2_prompting.ipynb`](experiments/E2/E2_prompting.ipynb) |
| E3 | Workflow with vs without the evidence-checker retry loop | [`experiments/E3/E3_agent_strategies.ipynb`](experiments/E3/E3_agent_strategies.ipynb) |

`build_workflow(max_report_attempts=1)` disables the retry loop for E3; the default keeps the
production behaviour. A documented failure from the executed traces is in
[`experiments/failure_case.md`](experiments/failure_case.md).

## Project Structure

```text
healthassist-multiagent/
├── 00_Dataset_inspection/      dataset exploration notebook
├── 01_Frontend/                Streamlit interface (R13)
│   ├── components/report_view.py      report page: overview, tabs, chat
│   ├── components/report_sections.py  plain-language HTML of each report part
│   ├── components/follow_up_chat.py   follow-up chat below the report
│   └── services/follow_up_client.py   bridge to FollowUpAgent (thread_id, errors)
├── 02_Agents/                  one file per agent, in workflow order
│   ├── input_validator_agent.py    checks the submitted data (no LLM)
│   ├── patient_data_agent.py       organizes patient data; LLM extracts symptoms
│   ├── laboratory_agent.py         RunnableParallel: renal + hepatic tools + red flags
│   ├── safety_screener.py          warning-symptom rules with negation
│   ├── triage_router_agent.py      4 routes: EMERGENCY / RENAL / HEPATIC / NEEDS_INFO
│   ├── medical_retrieval_agent.py  RAG over MedlinePlus
│   ├── report_writer_agent.py      LLM report + rule-based emergency / needs-info reports
│   ├── evidence_checker.py         citation check of the retry loop
│   ├── follow_up_agent.py          follow-up questions with memory (UI chat + CLI)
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
├── experiments/                E1-E3 notebooks, shared test set, results (see experiments/README.md)
├── report/
│   ├── ai_usage_log.md         AI-usage log (report appendix)
│   └── demo_thumbnail.jpg      cover image of the demo video
└── video_example.mp4           demo video (3:37)
```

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
- **The report is produced:** the report page reads `final_report`, `laboratory_analysis`,
  `safety_screening`, `triage`, `retrieved_evidence`, `patient_summary`, `validation` and
  `evidence_check` from the final state and shows them as described below.

### Report page

1. **At a glance** (always visible): urgency level with its meaning (emergency: seek care
   now; prompt: see a doctor within a few days; routine: discuss at the next appointment),
   assessment area, number of values outside the range, recommended professional,
   warning signs and the summary.
2. **Tabs**, one topic each:
   - *Results and recommendations*: each explanation with links to its MedlinePlus sources,
     next steps and missing information;
   - *Laboratory values*: table with value, reference range, High/Low/Normal and how far
     outside the range; tests that are not interpreted are listed separately;
   - *Medical sources*: the retrieved passages, which explanation cites each one, and the
     passage text on demand;
   - *Patient information*: submitted data and the symptoms identified in the description;
   - *How this report was made*: validation, route and who decided it, retrieval, report
     generation, citation check, and the complete JSON.
3. **Ask a Follow-up Question**: the chat, always visible below the tabs (see above).

"Print report" prints every tab one after the other (the chat input is left out).
Outputs without a `final_report` fall back to the generic section layout
(`config.REPORT_SECTIONS`).

## Disclaimer

HealthAssist is an educational project. Its outputs are not medical diagnoses, prescriptions,
or substitutes for professional healthcare evaluation.
