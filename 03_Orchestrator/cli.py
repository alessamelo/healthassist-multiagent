"""
Command-line demo: run one case through the workflow, print the report and
then chat with the follow-up agent (memory, R6).

From the repository root:
    python -m 03_Orchestrator.cli                 # built-in synthetic renal case
    python -m 03_Orchestrator.cli my_case.json    # any case with the frontend payload format
Type an empty line to exit the chat.
"""

from __future__ import annotations

import importlib
import json
import sys
import uuid

workflow = importlib.import_module("03_Orchestrator.workflow")
_follow_up = importlib.import_module("02_Agents.follow_up_agent")
FollowUpAgent = _follow_up.FollowUpAgent

EXAMPLE_CASE = {   # synthetic
    "demographics": {"age": 58, "sex": "Male"},
    "symptoms": {"description": "I feel tired and my ankles are swollen in the evening.",
                 "duration": "2 weeks"},
    "medical_history": ["Type 2 diabetes"],
    "medications": ["Metformin 850 mg"],
    "laboratory_results": [
        {"test": "Creatinine", "value": 2.1, "unit": "mg/dL"},
        {"test": "Potassium", "value": 5.6, "unit": "mmol/L"},
    ],
}


def main() -> None:
    case = json.load(open(sys.argv[1], encoding="utf-8")) if len(sys.argv) > 1 else EXAMPLE_CASE

    print("Running the workflow...")
    for mode, chunk in workflow.graph.stream({"patient_data": case},
                                             stream_mode=["updates", "values"]):
        if mode == "updates":
            print("  done:", ", ".join(chunk))      # trace of the visited nodes
        else:
            state = chunk

    response = workflow.r.build_response(state)
    print(f"\nStatus: {response.status.value} - {response.message}")
    if response.final_report is None:
        return
    report = response.final_report.model_dump(mode="json")
    print(f"Route: {response.triage.route.value} ({response.triage.reason})")
    print(json.dumps(report, indent=2, ensure_ascii=False))

    agent, session = FollowUpAgent(), uuid.uuid4().hex
    context = _follow_up.build_report_context(state)
    print("\nAsk a question about the report (empty line to exit).")
    while question := input("> ").strip():
        try:
            # The report context is stored with the first question of the session.
            print(agent.ask(session, question,
                            None if agent.has_context(session) else context))
        except _follow_up.FollowUpError as exc:
            print(f"[{exc.kind}] {exc.message}")


if __name__ == "__main__":
    main()
