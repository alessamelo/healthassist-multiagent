# Documented failure (generated from an actual E3 execution)

Generated at 2026-12-03T06:02:42+00:00 by `experiments/E3/E3_agent_strategies.ipynb` from the recorded run (models: {'small': 'qwen2.5:3b', 'large': 'qwen2.5:7b', 'embedding': 'nomic-embed-text'}, commit 7e6bbb2b1c8a1f8869bd2fb05f2b4a6a18dbc678, smoke run: False). Every value below is copied from the saved state and trace (`experiments/E3/results/e3_traces.jsonl`); nothing is written by hand.

## 1. Test-case identifier

`TC05` (condition `A_full_retry`, repeat 1, seed 42; challenge tags: none)

## 2. Original input

```json
{
  "demographics": {
    "age": 54,
    "sex": "Male"
  },
  "symptoms": {
    "description": "Tiredness and a dull discomfort in the upper right part of the abdomen.",
    "duration": "2 weeks",
    "additional_context": "Drinks alcohol on weekends."
  },
  "medical_history": [
    "Chronic congestive heart failure",
    "Prediabetes",
    "Anemia",
    "Chronic sinusitis"
  ],
  "medications": [
    "10 ML Furosemide 10 MG/ML Injection",
    "lisinopril 20 MG Oral Tablet",
    "carvedilol 25 MG Oral Tablet",
    "Furosemide 40 MG Oral Tablet",
    "losartan potassium 50 MG Oral Tablet",
    "Acetaminophen/Hydrocodone"
  ],
  "laboratory_results": [
    {
      "test": "Creatinine",
      "value": 1.1,
      "unit": "mg/dL",
      "date": "2020-08-10",
      "reference_interval": null
    },
    {
      "test": "BUN",
      "value": 15.8,
      "unit": "mg/dL",
      "date": "2020-08-10",
      "reference_interval": null
    },
    {
      "test": "eGFR",
      "value": 93.4,
      "unit": "mL/min",
      "date": "2020-08-10",
      "reference_interval": null
    },
    {
      "test": "Potassium",
      "value": 5.2,
      "unit": "mmol/L",
      "date": "2020-08-10",
      "reference_interval": null
    },
    {
      "test": "Sodium",
      "value": 140.6,
      "unit": "mmol/L",
      "date": "2020-08-10",
      "reference_interval": null
    },
    {
      "test": "ALT",
      "value": 10.0,
      "unit": "U/L",
      "date": "2020-08-10",
      "reference_interval": null
    },
    {
      "test": "AST",
      "value": 34.3,
      "unit": "U/L",
      "date": "2020-08-10",
      "reference_interval": null
    },
    {
      "test": "Alkaline Phosphatase",
      "value": 114.1,
      "unit": "U/L",
      "date": "2020-08-10",
      "reference_interval": null
    },
    {
      "test": "Total Bilirubin",
      "value": 0.6,
      "unit": "mg/dL",
      "date": "2020-08-10",
      "reference_interval": null
    },
    {
      "test": "Albumin",
      "value": 4.6,
      "unit": "g/dL",
      "date": "2020-08-10",
      "reference_interval": null
    },
    {
      "test": "Glucose",
      "value": 89.1,
      "unit": "mg/dL",
      "date": "2020-08-10",
      "reference_interval": null
    }
  ]
}
```

## 3. Expected output (from experiments/test_cases.json)

```json
{
  "expected_validation_status": "valid",
  "expected_workflow_route": "HEPATIC",
  "expected_urgency": "routine",
  "expected_red_flags": [],
  "expected_abnormal_findings": [
    {
      "test": "AST",
      "canonical_test": "ast",
      "system": "hepatic",
      "value": 34.3,
      "unit": "U/L",
      "flag": "high",
      "severity": "mild",
      "reference_range": "8-33 U/L"
    }
  ]
}
```

## 4. Actual output

```json
{
  "validation_status": "valid",
  "predicted_route": "HEPATIC",
  "decided_by": "rule_fallback",
  "llm_route": "RENAL",
  "urgency": "routine",
  "report_attempts": 1,
  "check_problems": [
    []
  ],
  "citation_pass": true,
  "final_explanations": 1,
  "report_generated_by": "llm",
  "success": true,
  "final_report": {
    "agent": "report_writer",
    "route": "HEPATIC",
    "urgency_level": "routine",
    "clinical_integration": "The AST level is mildly elevated, which can be associated with various conditions including liver issues, alcohol use disorder, and obesity.",
    "explanations": [
      {
        "finding": "AST: 34.3 U/L (high, mild; reference 8-33 U/L)",
        "explanation": "High levels of AST can be associated with liver disease or other liver problems, such as hepatitis, cirrhosis, or mononucleosis. They can also be due to alcohol use disorder, obesity, and diabetes. However, many factors can affect AST levels, and it doesn't always indicate a medical condition that needs treatment.",
        "source_ids": [
          "S1",
          "S2",
          "S3"
        ]
      }
    ],
    "recommendations": {
      "recommended_professional": "General practitioner, who may refer you to a hepatologist or gastroenterologist (liver specialist)",
      "next_steps": [
        "Share these results with your doctor for further evaluation and discussion.",
        "Consider discussing any symptoms you are experiencing, such as tiredness and abdominal discomfort, with your healthcare provider.",
        "Consider reviewing your medication list with your doctor, as certain medications can affect AST levels."
      ],
      "missing_information": [
        "Previous AST results to compare and evaluate trends."
      ]
    },
    "generated_by": "llm"
  }
}
```

## 5. LangGraph nodes visited

`input_validator > patient_data_agent > laboratory_agent > triage_router > hepatic_retrieval > report_writer > evidence_checker`

## 6. Execution trace (graph.stream updates, relevant nodes) and LLM calls

```json
[
  {
    "node": "triage_router",
    "update": {
      "triage": {
        "route": "HEPATIC",
        "reason": "LLM proposed RENAL, which does not match the lab findings; rule route used.",
        "decided_by": "rule_fallback",
        "llm_route": "RENAL"
      }
    }
  },
  {
    "node": "hepatic_retrieval",
    "update": {
      "retrieved_evidence": [
        {
          "source_id": "S1",
          "title": "AST Test",
          "score": 0.704
        },
        {
          "source_id": "S2",
          "title": "AST Test",
          "score": 0.698
        },
        {
          "source_id": "S3",
          "title": "AST Test",
          "score": 0.696
        },
        {
          "source_id": "S4",
          "title": "AST Test",
          "score": 0.689
        }
      ]
    }
  },
  {
    "node": "report_writer",
    "update": {
      "final_report": {
        "agent": "report_writer",
        "route": "HEPATIC",
        "urgency_level": "routine",
        "clinical_integration": "The AST level is mildly elevated, which can be associated with various conditions including liver issues, alcohol use disorder, and obesity.",
        "explanations": [
          {
            "finding": "AST: 34.3 U/L (high, mild; reference 8-33 U/L)",
            "explanation": "High levels of AST can be associated with liver disease or other liver problems, such as hepatitis, cirrhosis, or mononucleosis. They can also be due to alcohol use disorder, obesity, and diabetes. However, many factors can affect AST levels, and it doesn't always indicate a medical condition that needs treatment.",
            "source_ids": [
              "S1",
              "S2",
              "S3"
            ]
          }
        ],
        "recommendations": {
          "recommended_professional": "General practitioner, who may refer you to a hepatologist or gastroenterologist (liver specialist)",
          "next_steps": [
            "Share these results with your doctor for further evaluation and discussion.",
            "Consider discussing any symptoms you are experiencing, such as tiredness and abdominal discomfort, with your healthcare provider.",
            "Consider reviewing your medication list with your doctor, as certain medications can affect AST levels."
          ],
          "missing_information": [
            "Previous AST results to compare and evaluate trends."
          ]
        },
        "generated_by": "llm"
      },
      "report_attempts": 1
    }
  },
  {
    "node": "evidence_checker",
    "update": {
      "evidence_check": {
        "passed": true,
        "problems": [],
        "attempt": 1
      }
    }
  }
]
```

LLM calls recorded by the callback handler:

```json
[
  {
    "node": "patient_data_agent",
    "model": "qwen2.5:3b",
    "latency_s": 2.8621061999874655,
    "error": null
  },
  {
    "node": "triage_router",
    "model": "qwen2.5:3b",
    "latency_s": 2.4866933999874163,
    "error": null
  },
  {
    "node": "report_writer",
    "model": "qwen2.5:7b",
    "latency_s": 7.499558000010438,
    "error": null
  }
]
```

## 7. Error or inconsistency

The LLM router proposed RENAL, but the laboratory findings support HEPATIC (expected HEPATIC).

## 8. Root cause

The small router model mapped the case text to a route that is not consistent with the abnormal values (is_consistent() returned False).

## 9. Corrective mechanism

Deterministic guard in TriageRouterAgent.run: an LLM route that does not match the lab findings is replaced by rule_based_route (decided_by = 'rule_fallback').

## 10. Did the correction succeed?

Yes: the final route is correct.

## 11. Remaining limitations

- The guard only rejects routes that contradict the findings; it cannot choose between RENAL and HEPATIC when both systems are abnormal.
- The LLM call still costs latency even when its answer is discarded.
