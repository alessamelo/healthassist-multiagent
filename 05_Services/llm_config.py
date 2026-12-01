"""
Per-node LLM configuration (course requirement R11: parameter tuning).

Every LLM-backed node declares which model it uses and its inference
parameters (temperature, top-p, top-k), with a written justification.
The three presets match the configurations used in experiment E1.

Model names are read from the environment (or .env):
    OLLAMA_MODEL_SMALL  model for routing / extraction   (default: qwen2.5:3b)
    OLLAMA_MODEL_LARGE  model for explanations / reports (default: qwen2.5:7b)
    OLLAMA_MODEL        fallback for both, if set
"""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from typing import Dict, Optional

DEFAULT_SMALL_MODEL = "qwen2.5:3b"
DEFAULT_LARGE_MODEL = "qwen2.5:7b"


@dataclass(frozen=True)
class InferenceParams:
    temperature: float
    top_p: float
    top_k: int
    num_predict: int = 1024       # max tokens generated
    seed: Optional[int] = None    # None: runs may differ (needed to measure consistency)


# Presets used in experiment E1 (Section 4 of the project specification).
PRESETS: Dict[str, InferenceParams] = {
    # Routing, extraction, classification: faithful and repeatable output.
    "deterministic": InferenceParams(temperature=0.1, top_p=0.9, top_k=20),
    # Explanations and summaries: fluent but still controlled.
    "balanced": InferenceParams(temperature=0.6, top_p=0.9, top_k=40),
    # Varied wording; not used for clinical content (comparison only).
    "creative": InferenceParams(temperature=1.0, top_p=0.95, top_k=100),
}


@dataclass(frozen=True)
class NodeLLMConfig:
    node: str
    model_role: str               # "small" or "large"
    preset: str
    params: InferenceParams
    justification: str


NODE_CONFIGS: Dict[str, NodeLLMConfig] = {
    "symptom_extraction": NodeLLMConfig(
        node="symptom_extraction",
        model_role="small",
        preset="deterministic",
        params=PRESETS["deterministic"],
        justification=(
            "Extraction must copy the patient's own words, not rephrase them. A low "
            "temperature (0.1) and a narrow candidate set (top-k 20, top-p 0.9) reduce "
            "paraphrasing and invented symptoms, which the verifier would otherwise "
            "discard. A small model is sufficient for this constrained task and keeps "
            "latency low on a laptop."
        ),
    ),
    "triage_router": NodeLLMConfig(
        node="triage_router",
        model_role="small",
        preset="deterministic",
        params=PRESETS["deterministic"],
        justification=(
            "Routing is a classification with four fixed labels. The same case must "
            "always get the same route, so randomness is kept minimal (temperature "
            "0.1, top-k 20). A small model is fast enough for a one-word decision."
        ),
    ),
    "report_writer": NodeLLMConfig(
        node="report_writer",
        model_role="large",
        preset="balanced",
        params=PRESETS["balanced"],
        justification=(
            "The report must read naturally for a patient, so a moderate temperature "
            "(0.6) gives fluent wording, while top-p 0.9 and top-k 40 keep the text "
            "close to the retrieved sources. The larger model writes clearer "
            "explanations and follows the citation rules more reliably."
        ),
    ),
    "follow_up": NodeLLMConfig(
        node="follow_up",
        model_role="small",
        preset="balanced",
        params=PRESETS["balanced"],
        justification=(
            "Follow-up answers are short conversational replies grounded in the "
            "stored report. Balanced settings keep them natural but on-topic; the "
            "small model answers quickly in a chat."
        ),
    ),
}


def model_name(role: str) -> str:
    fallback = os.getenv("OLLAMA_MODEL")
    if role == "small":
        return os.getenv("OLLAMA_MODEL_SMALL") or fallback or DEFAULT_SMALL_MODEL
    if role == "large":
        return os.getenv("OLLAMA_MODEL_LARGE") or fallback or DEFAULT_LARGE_MODEL
    raise ValueError(f"Unknown model role: {role!r}")


def get_node_config(node: str, preset: Optional[str] = None) -> NodeLLMConfig:
    """Configuration of `node`, optionally with another preset (experiments)."""
    if node not in NODE_CONFIGS:
        raise KeyError(f"No LLM configuration for node {node!r}")
    config = NODE_CONFIGS[node]
    if preset is not None:
        if preset not in PRESETS:
            raise KeyError(f"Unknown preset {preset!r}; choose from {sorted(PRESETS)}")
        config = replace(config, preset=preset, params=PRESETS[preset])
    return config
