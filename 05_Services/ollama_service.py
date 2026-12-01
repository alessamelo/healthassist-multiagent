"""
Ollama access through LangChain (course requirement R10: open-weight models).

    get_chat_model(node)  -> ChatOllama configured with that node's model and
                             inference parameters (llm_config.NODE_CONFIGS)
    classify_llm_error(e) -> "unavailable" | "failed" | None

Connection settings (environment variables or the project's .env file):
    OLLAMA_BASE_URL   default http://localhost:11434
    OLLAMA_TIMEOUT    request timeout in seconds, default 120
"""

from __future__ import annotations

import importlib
import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BASE_URL = "http://localhost:11434"
DEFAULT_TIMEOUT = 120.0

_config = importlib.import_module("05_Services.llm_config")


class OllamaError(RuntimeError):
    """The model answered, but the answer could not be used."""


class OllamaUnavailableError(OllamaError):
    """The Ollama server (or the requested model) could not be reached."""


def load_env_file(path: Path = PROJECT_ROOT / ".env") -> None:
    """Read KEY=VALUE lines from .env without overriding existing variables."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def llm_enabled() -> bool:
    """HEALTHASSIST_USE_LLM=0 turns off every Ollama call (LLMs and embeddings).
    The tests use it; agents then fall back to their rule-based behaviour."""
    load_env_file()
    return os.getenv("HEALTHASSIST_USE_LLM", "1").strip().lower() not in ("0", "false", "no", "off")


def base_url() -> str:
    load_env_file()
    return (os.getenv("OLLAMA_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")


def get_chat_model(node: str, *, preset: Optional[str] = None,
                   output_schema: Optional[Dict[str, Any]] = None):
    """ChatOllama for `node` using its configured model and parameters.

    `output_schema` (JSON schema) enables Ollama structured outputs so the
    model can only produce JSON matching the schema.
    """
    from langchain_ollama import ChatOllama

    load_env_file()
    cfg = _config.get_node_config(node, preset)
    p = cfg.params
    timeout = float(os.getenv("OLLAMA_TIMEOUT") or DEFAULT_TIMEOUT)
    return ChatOllama(
        model=_config.model_name(cfg.model_role),
        base_url=base_url(),
        temperature=p.temperature,
        top_p=p.top_p,
        top_k=p.top_k,
        num_predict=p.num_predict,
        seed=p.seed,
        format=output_schema,
        client_kwargs={"timeout": timeout},
    )


def classify_llm_error(exc: BaseException) -> Optional[str]:
    """Map an exception raised while calling the model to an outcome.

    "unavailable": server unreachable, timed out, or model not installed.
    "failed":      the model answered but the output could not be parsed.
    None:          unexpected error (a bug); the caller should re-raise it.
    """
    from langchain_core.exceptions import OutputParserException
    from pydantic import ValidationError

    if isinstance(exc, OllamaUnavailableError):
        return "unavailable"
    if isinstance(exc, (OllamaError, OutputParserException, json.JSONDecodeError,
                        ValidationError)):
        return "failed"
    if isinstance(exc, (ConnectionError, TimeoutError)):
        return "unavailable"
    try:
        import httpx
        if isinstance(exc, (httpx.ConnectError, httpx.TimeoutException)):
            return "unavailable"
    except ImportError:  # pragma: no cover
        pass
    try:
        import ollama
        if isinstance(exc, ollama.ResponseError):
            return "unavailable" if getattr(exc, "status_code", None) == 404 else "failed"
    except ImportError:  # pragma: no cover
        pass
    return None
