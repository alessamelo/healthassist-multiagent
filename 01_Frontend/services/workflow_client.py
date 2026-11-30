"""
Bridge between the Streamlit frontend and the LangGraph orchestrator.

This module contains NO clinical logic. It only:
  1. locates the workflow exposed by 03_Orchestrator/workflow.py,
  2. runs it in a background thread with the patient payload,
  3. records the node updates the graph actually reports while streaming,
  4. returns the final state (or the error) to the UI.

If the orchestrator is missing or fails, the error is surfaced to the user.
No mock or placeholder result is ever produced.

Supported entry points in the workflow module (see config.py), in order:
  - graph / app / workflow       (compiled LangGraph graph, preferred)
  - build_workflow() / build_graph() / ...  (factory returning a compiled graph)
  - run_workflow(patient_data) -> result
"""

from __future__ import annotations

import dataclasses
import importlib
import sys
import threading
import time
import traceback
import uuid
from typing import Any

import config


class BackendUnavailableError(RuntimeError):
    """Raised when the orchestrator cannot be located or imported."""


# ---------------------------------------------------------------------------
# LOCATING THE WORKFLOW
# ---------------------------------------------------------------------------
def _ensure_project_root_on_path() -> None:
    # Numbered folders (03_Orchestrator, 04_Schemas, ...) are importable through
    # importlib once the repository root is on sys.path.
    root = str(config.PROJECT_ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)


def _import_workflow_module():
    _ensure_project_root_on_path()
    module_name = config.WORKFLOW_MODULE
    try:
        return importlib.import_module(module_name)
    except ModuleNotFoundError as exc:
        top = module_name.split(".")[0]
        if exc.name and (exc.name == module_name or exc.name.startswith(top)):
            raise BackendUnavailableError(
                f"The orchestrator module '{module_name}' was not found. "
                f"Expected file: {module_name.replace('.', '/')}.py in the "
                "repository root."
            ) from exc
        raise BackendUnavailableError(
            f"The orchestrator could not be imported because a dependency is "
            f"missing: '{exc.name}'. Install the project requirements."
        ) from exc
    except Exception as exc:  # noqa: BLE001 - surfaced to the user
        raise BackendUnavailableError(
            f"The orchestrator module '{module_name}' failed to load: "
            f"{type(exc).__name__}: {exc}"
        ) from exc


def _resolve_entrypoint(module) -> tuple[str, Any]:
    """Return ("graph", compiled_graph) or ("function", fn).

    Compiled graphs are preferred because they can stream the real execution
    status of each node to the processing screen."""
    for name in config.WORKFLOW_GRAPH_NAMES:
        obj = getattr(module, name, None)
        if obj is not None and hasattr(obj, "invoke"):
            return "graph", obj

    for name in config.WORKFLOW_BUILDER_NAMES:
        builder = getattr(module, name, None)
        if callable(builder):
            graph = builder()
            # An uncompiled StateGraph exposes .compile()
            if not hasattr(graph, "invoke") and hasattr(graph, "compile"):
                graph = graph.compile()
            if hasattr(graph, "invoke"):
                return "graph", graph

    for name in config.WORKFLOW_FUNCTION_NAMES:
        obj = getattr(module, name, None)
        if callable(obj) and not hasattr(obj, "invoke"):
            return "function", obj

    expected = ", ".join(
        config.WORKFLOW_FUNCTION_NAMES
        + config.WORKFLOW_GRAPH_NAMES
        + [f"{n}()" for n in config.WORKFLOW_BUILDER_NAMES]
    )
    raise BackendUnavailableError(
        f"No workflow entry point was found in '{config.WORKFLOW_MODULE}'. "
        f"Expose one of: {expected}."
    )


def _graph_stage_names(graph) -> list[str]:
    """Node names declared by the compiled graph (empty if not introspectable)."""
    try:
        nodes = graph.get_graph().nodes
        names = list(nodes.keys()) if isinstance(nodes, dict) else [
            getattr(n, "id", str(n)) for n in nodes
        ]
        return [n for n in names if not str(n).startswith("__")]
    except Exception:  # noqa: BLE001
        return []


# ---------------------------------------------------------------------------
# RESULT NORMALIZATION
# ---------------------------------------------------------------------------
def to_plain(value: Any) -> Any:
    """Convert Pydantic models / dataclasses / containers to plain Python."""
    if hasattr(value, "model_dump"):
        try:
            return to_plain(value.model_dump(mode="json"))
        except TypeError:
            return to_plain(value.model_dump())
    if hasattr(value, "dict") and callable(value.dict) and hasattr(value, "__fields__"):
        return to_plain(value.dict())
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return to_plain(dataclasses.asdict(value))
    if isinstance(value, dict):
        return {str(k): to_plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [to_plain(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    # LangChain messages and other objects
    content = getattr(value, "content", None)
    if isinstance(content, str):
        return content
    return str(value)


# ---------------------------------------------------------------------------
# BACKGROUND JOB
# ---------------------------------------------------------------------------
class WorkflowJob:
    """Runs the workflow once in a daemon thread and exposes its real status."""

    def __init__(self, patient_data: dict):
        self.id = uuid.uuid4().hex[:8]
        self.patient_data = patient_data
        self.status = "pending"            # pending | running | succeeded | failed
        self.stages: list[str] = []         # declared graph nodes (if known)
        self.completed: list[str] = []      # nodes reported as finished
        self.result: Any = None
        self.error: str | None = None
        self.error_details: str | None = None
        self.started_at: float | None = None
        self.finished_at: float | None = None
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._run, daemon=True)

    # -- public -----------------------------------------------------------
    def start(self) -> "WorkflowJob":
        with self._lock:
            if self.status == "pending":
                self.status = "running"
                self.started_at = time.time()
                self._thread.start()
        return self

    @property
    def is_running(self) -> bool:
        return self.status in ("pending", "running")

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "status": self.status,
                "stages": list(self.stages),
                "completed": list(self.completed),
                "error": self.error,
                "error_details": self.error_details,
                "elapsed": (self.finished_at or time.time()) - (self.started_at or time.time()),
            }

    # -- internal ---------------------------------------------------------
    def _mark_completed(self, node: str) -> None:
        with self._lock:
            if node not in self.completed:
                self.completed.append(node)

    def _run(self) -> None:
        try:
            module = _import_workflow_module()
            kind, entry = _resolve_entrypoint(module)

            if kind == "function":
                result = entry(self.patient_data)
            else:
                with self._lock:
                    self.stages = _graph_stage_names(entry)
                result = self._run_graph(entry)

            with self._lock:
                self.result = to_plain(result)
                self.status = "succeeded"
        except BackendUnavailableError as exc:
            self._fail(str(exc), traceback.format_exc())
        except Exception as exc:  # noqa: BLE001 - surfaced to the user
            self._fail(f"The workflow stopped with an error: {type(exc).__name__}: {exc}",
                       traceback.format_exc())
        finally:
            with self._lock:
                self.finished_at = time.time()

    def _fail(self, message: str, details: str) -> None:
        with self._lock:
            self.status = "failed"
            self.error = message
            self.error_details = details

    def _run_graph(self, graph) -> Any:
        initial_state = {config.STATE_INPUT_KEY: self.patient_data}

        if not hasattr(graph, "stream"):
            return graph.invoke(initial_state)

        final_state = None
        started = False
        try:
            for item in graph.stream(initial_state, stream_mode=["updates", "values"]):
                started = True
                if isinstance(item, tuple) and len(item) == 2:
                    mode, chunk = item
                else:  # library returned a single stream mode
                    mode, chunk = "values", item
                if mode == "updates" and isinstance(chunk, dict):
                    for node in chunk:
                        if not str(node).startswith("__"):
                            self._mark_completed(str(node))
                elif mode == "values":
                    final_state = chunk
        except TypeError:
            # Older LangGraph versions without multi-mode streaming.
            if started:
                raise
            return graph.invoke(initial_state)

        return final_state


def start_job(patient_data: dict) -> WorkflowJob:
    return WorkflowJob(patient_data).start()
