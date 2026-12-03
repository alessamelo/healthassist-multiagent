"""Common experiment utilities: paths, test set, Ollama, LLM-call counting, saving.

Nothing here changes production behaviour: agents and presets are imported from
the project and used as they are. Experiment-specific overrides (preset, seed,
retry limit) are passed through the existing constructor arguments.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import os
import platform
import subprocess
import sys
import threading
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.callbacks import BaseCallbackHandler

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[2]
EXPERIMENTS_DIR = REPO_ROOT / "experiments"
# The shared test set as it exists in the repository (underscore in the name).
TEST_SET_PATH = EXPERIMENTS_DIR / "test_cases.json"

ROUTES = ["RENAL", "HEPATIC", "EMERGENCY", "NEEDS_INFO"]
GLOBAL_SEED = 42


def setup_path() -> Path:
    """Make the numbered project packages (02_Agents, 03_Orchestrator, ...) importable."""
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    return REPO_ROOT


setup_path()


def smoke_mode(default: bool = False) -> bool:
    """HA_SMOKE=1 runs a tiny subset (notebook check, not an experiment)."""
    value = os.getenv("HA_SMOKE")
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def output_dirs(experiment: str, smoke: bool) -> Tuple[Path, Path]:
    """results/ and plots/ of an experiment. Smoke runs go to a separate
    `smoke/` subfolder so they never overwrite the full results."""
    base = EXPERIMENTS_DIR / experiment
    results, plots = base / "results", base / "plots"
    if smoke:
        results, plots = results / "smoke", plots / "smoke"
    results.mkdir(parents=True, exist_ok=True)
    plots.mkdir(parents=True, exist_ok=True)
    return results, plots


# ---------------------------------------------------------------------------
# Test set
# ---------------------------------------------------------------------------
REQUIRED_CASE_FIELDS = ["case_id", "patient_input", "laboratory_input", "expected_route",
                        "expected_workflow_route", "expected_validation_status",
                        "expected_urgency", "expected_abnormal_findings", "triage_case_text"]


def file_sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_test_set(path: Path = TEST_SET_PATH) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Read the existing test set (read-only). Returns (metadata, cases)."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(
            f"Shared test set not found at {path}. The experiments reuse the existing "
            "file and never generate a replacement.")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "cases" not in data:
        raise ValueError(f"{path} does not have the expected {{'metadata', 'cases'}} structure.")
    return data.get("metadata", {}), data["cases"]


def validate_test_set(cases: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Check the cases without changing them. Reports problems instead of fixing them."""
    ids = [c.get("case_id") for c in cases]
    missing = {c.get("case_id", f"#{i}"): [f for f in REQUIRED_CASE_FIELDS if f not in c]
               for i, c in enumerate(cases)}
    missing = {k: v for k, v in missing.items() if v}
    per_route = Counter(c.get("expected_route") for c in cases)
    per_workflow_route = Counter(str(c.get("expected_workflow_route")) for c in cases)
    unknown_routes = sorted({str(r) for r in per_route if r not in ROUTES})
    report = {
        "n_cases": len(cases),
        "duplicate_ids": sorted({i for i in ids if ids.count(i) > 1}),
        "missing_fields": missing,
        "cases_per_expected_route": {r: per_route.get(r, 0) for r in ROUTES},
        "cases_per_expected_workflow_route": dict(per_workflow_route),
        "unknown_routes": unknown_routes,
        "all_routes_covered": all(per_route.get(r, 0) > 0 for r in ROUTES),
        "at_least_15_cases": len(cases) >= 15,
        "cases_with_ambiguity_notes": [c["case_id"] for c in cases if c.get("ambiguity_notes")],
        "cases_without_workflow_route": [c["case_id"] for c in cases
                                         if c.get("expected_workflow_route") is None],
        "clinical_label_differs_from_system": [
            c["case_id"] for c in cases
            if c.get("expected_clinical_routes")
            and c.get("expected_route") not in c["expected_clinical_routes"]],
    }
    report["valid"] = (not report["duplicate_ids"] and not missing and not unknown_routes
                       and report["all_routes_covered"])
    return report


def case_payload(case: Dict[str, Any]) -> Dict[str, Any]:
    """Frontend payload, exactly as described in the test-set metadata (payload_recipe)."""
    return {**case["patient_input"], "laboratory_results": case["laboratory_input"]}


@dataclass
class PreparedCase:
    """Deterministic (non-LLM) preprocessing of one case, done with the real agents."""
    case: Dict[str, Any]
    validation: Any
    validated_data: Optional[Dict[str, Any]]
    analysis: Any = None
    safety: Any = None
    rule_route: Optional[str] = None
    case_text: Optional[str] = None


def prepare_case(case: Dict[str, Any]) -> PreparedCase:
    """Input validation + laboratory analysis + rule route (all rule-based, no LLM)."""
    validator = importlib.import_module("02_Agents.input_validator_agent").InputValidatorAgent()
    lab = importlib.import_module("02_Agents.laboratory_agent").LaboratoryAgent()
    triage = importlib.import_module("02_Agents.triage_router_agent")
    validation = validator.run(case_payload(case))
    data = validation.validated_data if validation.is_valid else None
    analysis, safety = lab.run(data if data is not None else case_payload(case))
    return PreparedCase(case=case, validation=validation, validated_data=data,
                        analysis=analysis, safety=safety,
                        rule_route=triage.rule_based_route(analysis, safety).value,
                        case_text=triage.build_case_text(analysis, safety))


# ---------------------------------------------------------------------------
# Ollama
# ---------------------------------------------------------------------------
def ollama_base_url() -> str:
    return importlib.import_module("05_Services.ollama_service").base_url()


def configured_models() -> Dict[str, str]:
    cfg = importlib.import_module("05_Services.llm_config")
    importlib.import_module("05_Services.ollama_service").load_env_file()
    return {"small": cfg.model_name("small"), "large": cfg.model_name("large"),
            "embedding": os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")}


def ollama_status(timeout: float = 5.0) -> Dict[str, Any]:
    """Is the Ollama server reachable, and which models are installed?"""
    import httpx
    url = ollama_base_url()
    try:
        response = httpx.get(f"{url}/api/tags", timeout=timeout)
        response.raise_for_status()
        names = [m["name"] for m in response.json().get("models", [])]
        return {"available": True, "base_url": url, "installed_models": names, "error": None}
    except Exception as exc:  # noqa: BLE001 - reported, never hidden
        return {"available": False, "base_url": url, "installed_models": [],
                "error": f"{type(exc).__name__}: {exc}"}


def _installed(name: str, installed: List[str]) -> bool:
    return name in installed or f"{name}:latest" in installed


def require_ollama(models: List[str]) -> Dict[str, Any]:
    """Stop with a clear message if Ollama or a required model is missing."""
    status = ollama_status()
    if not status["available"]:
        raise RuntimeError(
            f"Ollama is not reachable at {status['base_url']} ({status['error']}). "
            "Start it with `ollama serve` and re-run. No results were produced.")
    missing = [m for m in models if not _installed(m, status["installed_models"])]
    if missing:
        raise RuntimeError(f"Ollama is running but these models are not installed: {missing}. "
                           f"Install them with `ollama pull <model>`. No results were produced.")
    return status


def model_info(name: str) -> Dict[str, Any]:
    """Model details from Ollama (/api/show): family, size, quantization and the
    Modelfile default parameters. Used to document which model was really used."""
    import httpx
    try:
        response = httpx.post(f"{ollama_base_url()}/api/show", json={"model": name}, timeout=10)
        response.raise_for_status()
        data = response.json()
        return {"name": name, "details": data.get("details", {}),
                "modelfile_parameters": data.get("parameters", ""),
                "capabilities": data.get("capabilities"), "error": None}
    except Exception as exc:  # noqa: BLE001
        return {"name": name, "error": f"{type(exc).__name__}: {exc}"}


# Sampling options HealthAssist sends to Ollama. They are generic llama.cpp
# sampler options accepted for every Ollama model; `effective_options` reads
# them back from the LangChain object that is actually used.
SAMPLING_OPTIONS = ("temperature", "top_p", "top_k", "num_predict", "seed")


def effective_options(llm: Any) -> Dict[str, Any]:
    """Options the ChatOllama object will really send (read from the object)."""
    out = {"model": getattr(llm, "model", None)}
    for key in SAMPLING_OPTIONS:
        out[key] = getattr(llm, key, None)
    return out


def with_seed(llm: Any, seed: Optional[int]) -> Any:
    """Copy of a ChatOllama with a fixed sampling seed (all other settings unchanged).
    Seeds make a run reproducible; different seeds give independent runs."""
    return llm.model_copy(update={"seed": seed})


# ---------------------------------------------------------------------------
# Counting real model invocations
# ---------------------------------------------------------------------------
class LLMCallCounter(BaseCallbackHandler):
    """LangChain callback handler that records every chat-model / LLM call.

    Pass it as `config={"callbacks": [counter]}` to graph.invoke/stream or
    chain.invoke. LangChain propagates callbacks to the chains invoked inside
    LangGraph nodes, so each real request to the model is recorded together
    with the graph node that made it (metadata 'langgraph_node'). A parser
    retry is a second real request and is counted. Embedding calls made by the
    retriever are not chat-model calls and are not counted here.
    """

    raise_error = False

    def __init__(self):
        super().__init__()
        self._lock = threading.Lock()
        self.calls: List[Dict[str, Any]] = []
        self._open: Dict[Any, Dict[str, Any]] = {}

    def _start(self, run_id, metadata, kind):
        metadata = metadata or {}
        entry = {"kind": kind, "node": metadata.get("langgraph_node"),
                 "model": metadata.get("ls_model_name"),
                 "temperature": metadata.get("ls_temperature"),
                 "started": time.perf_counter(), "latency_s": None,
                 "output": None, "error": None}
        with self._lock:
            self.calls.append(entry)
            self._open[run_id] = entry

    def on_chat_model_start(self, serialized, messages, *, run_id, metadata=None, **kwargs):
        self._start(run_id, metadata, "chat")

    def on_llm_start(self, serialized, prompts, *, run_id, metadata=None, **kwargs):
        self._start(run_id, metadata, "llm")

    def on_llm_end(self, response, *, run_id, **kwargs):
        with self._lock:
            entry = self._open.pop(run_id, None)
        if entry is not None:
            entry["latency_s"] = time.perf_counter() - entry["started"]
            try:
                entry["output"] = response.generations[0][0].text
            except Exception:  # noqa: BLE001
                entry["output"] = None

    def on_llm_error(self, error, *, run_id, **kwargs):
        with self._lock:
            entry = self._open.pop(run_id, None)
        if entry is not None:
            entry["latency_s"] = time.perf_counter() - entry["started"]
            entry["error"] = f"{type(error).__name__}: {error}"

    # -- summaries ------------------------------------------------------------
    @property
    def n_calls(self) -> int:
        return len(self.calls)

    def by_node(self) -> Dict[str, int]:
        return dict(Counter(str(c["node"]) for c in self.calls))

    def outputs(self) -> List[Optional[str]]:
        return [c["output"] for c in self.calls]

    def reset(self):
        with self._lock:
            self.calls, self._open = [], {}


# ---------------------------------------------------------------------------
# Metadata and saving
# ---------------------------------------------------------------------------
def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def git_commit() -> Optional[str]:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True,
                              text=True, timeout=5).stdout.strip() or None
    except Exception:  # noqa: BLE001
        return None


def package_versions() -> Dict[str, Optional[str]]:
    from importlib.metadata import PackageNotFoundError, version
    out = {}
    for pkg in ("langchain-core", "langchain-ollama", "langgraph", "ollama", "pydantic",
                "chromadb", "pandas", "matplotlib"):
        try:
            out[pkg] = version(pkg)
        except PackageNotFoundError:
            out[pkg] = None
    return out


def run_metadata(experiment: str, smoke: bool, **extra) -> Dict[str, Any]:
    return {"experiment": experiment, "smoke_run": smoke, "started_at_utc": utc_now(),
            "test_set_path": str(TEST_SET_PATH.relative_to(REPO_ROOT)),
            "test_set_sha256": file_sha256(TEST_SET_PATH), "repository_commit": git_commit(),
            "python": platform.python_version(), "platform": platform.platform(),
            "packages": package_versions(), "configured_models": configured_models(),
            "global_seed": GLOBAL_SEED, **extra}


def to_jsonable(obj: Any) -> Any:
    """Pydantic models, enums, numpy values and paths -> plain JSON values."""
    if hasattr(obj, "model_dump"):
        return obj.model_dump(mode="json")
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [to_jsonable(v) for v in obj]
    if hasattr(obj, "value") and obj.__class__.__module__ != "builtins" and hasattr(obj, "name"):
        return obj.value
    if isinstance(obj, Path):
        return str(obj)
    try:
        import numpy as np
        if isinstance(obj, np.generic):
            return obj.item()
    except ImportError:  # pragma: no cover
        pass
    if isinstance(obj, float) and obj != obj:  # NaN
        return None
    return obj


def save_json(obj: Any, path: Path) -> Path:
    path = Path(path)
    path.write_text(json.dumps(to_jsonable(obj), indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def save_jsonl(rows: List[Dict[str, Any]], path: Path) -> Path:
    path = Path(path)
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(to_jsonable(row), ensure_ascii=False) + "\n")
    return path


def describe(values: List[float]) -> Dict[str, Optional[float]]:
    import statistics
    values = [v for v in values if v is not None]
    if not values:
        return {"mean": None, "std": None, "n": 0}
    return {"mean": statistics.fmean(values),
            "std": statistics.stdev(values) if len(values) > 1 else 0.0, "n": len(values)}


# ---------------------------------------------------------------------------
# Plot style (one consistent look for all experiment figures)
# ---------------------------------------------------------------------------
PALETTE = ["#2E5EAA", "#E07A2E", "#3A9B6A", "#8B5CB8"]   # validated against light bg
INK, MUTED, GRID = "#1B2A41", "#5B6B82", "#E3E8EF"


def apply_style():
    import matplotlib as mpl
    mpl.rcParams.update({
        "figure.dpi": 110, "savefig.dpi": 150, "savefig.bbox": "tight",
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.edgecolor": MUTED, "axes.labelcolor": INK, "axes.titlecolor": INK,
        "axes.titlesize": 12, "axes.titleweight": "bold", "axes.labelsize": 10,
        "xtick.color": MUTED, "ytick.color": MUTED, "axes.grid": True,
        "axes.grid.axis": "y", "grid.color": GRID, "grid.linewidth": 0.8,
        "axes.axisbelow": True, "font.size": 10, "legend.frameon": False,
    })


def bar_plot(labels, values, path: Path, title: str, ylabel: str, errors=None,
             ylim=None, fmt="{:.2f}", note: Optional[str] = None):
    """One bar per condition, value printed on each bar."""
    import matplotlib.pyplot as plt
    apply_style()
    fig, ax = plt.subplots(figsize=(6, 3.8))
    vals = [0 if v is None else v for v in values]
    errs = [0 if (e is None or e != e) else e for e in (errors or [0] * len(vals))]
    errors = errs if errors is not None else None
    bars = ax.bar(labels, vals, color=PALETTE[:len(labels)], width=0.6,
                  yerr=errors, capsize=4 if errors is not None else 0,
                  error_kw={"ecolor": INK, "elinewidth": 1})
    for bar, v, e in zip(bars, values, errs):
        ax.annotate("n/a" if v is None else fmt.format(v),
                    (bar.get_x() + bar.get_width() / 2, bar.get_height() + e),
                    xytext=(0, 4), textcoords="offset points", ha="center", color=INK, fontsize=9)
    ax.set_title(title, loc="left")
    ax.set_ylabel(ylabel)
    if ylim is not None:
        ax.set_ylim(*ylim)
    if note:
        fig.text(0.01, -0.02, note, fontsize=8, color=MUTED, ha="left", va="top")
    fig.savefig(path)
    plt.close(fig)
    return path


def confusion_plot(matrix: List[List[int]], labels: List[str], path: Path, title: str):
    import matplotlib.pyplot as plt
    apply_style()
    fig, ax = plt.subplots(figsize=(4.6, 4.0))
    ax.grid(False)
    vmax = max(1, max(max(r) for r in matrix))
    ax.imshow(matrix, cmap="Blues", vmin=0, vmax=vmax)
    ax.set_xticks(range(len(labels)), labels, rotation=30, ha="right")
    ax.set_yticks(range(len(labels)), labels)
    ax.set_xlabel("Predicted route")
    ax.set_ylabel("Expected route")
    for i, row in enumerate(matrix):
        for j, v in enumerate(row):
            ax.text(j, i, str(v), ha="center", va="center",
                    color="white" if v > vmax * 0.55 else INK, fontsize=10)
    ax.set_title(title, loc="left")
    fig.savefig(path)
    plt.close(fig)
    return path


def grouped_bar_plot(groups, series: Dict[str, List[Optional[float]]], path: Path, title: str,
                     ylabel: str, ylim=None, fmt="{:.2f}", note: Optional[str] = None):
    """Bars grouped by condition (x) with one bar per series; legend + value labels."""
    import matplotlib.pyplot as plt
    apply_style()
    fig, ax = plt.subplots(figsize=(6.8, 3.9))
    n = len(series)
    width = 0.8 / n
    for i, (name, values) in enumerate(series.items()):
        xs = [g + (i - (n - 1) / 2) * width for g in range(len(groups))]
        vals = [0 if v is None else v for v in values]
        bars = ax.bar(xs, vals, width=width * 0.92, color=PALETTE[i % len(PALETTE)], label=name)
        for bar, v in zip(bars, values):
            ax.annotate("n/a" if v is None else fmt.format(v),
                        (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                        xytext=(0, 3), textcoords="offset points", ha="center",
                        color=INK, fontsize=8)
    ax.set_xticks(range(len(groups)), groups)
    ax.set_title(title, loc="left")
    ax.set_ylabel(ylabel)
    if ylim is not None:
        ax.set_ylim(*ylim)
    ax.legend(loc="upper left", bbox_to_anchor=(1.0, 1.0))
    if note:
        fig.text(0.01, -0.02, note, fontsize=8, color=MUTED, ha="left", va="top")
    fig.savefig(path)
    plt.close(fig)
    return path
