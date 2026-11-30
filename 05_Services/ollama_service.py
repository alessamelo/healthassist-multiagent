"""
Minimal client for a local Ollama server (standard library only).

Configuration (environment variables or the project's .env file):
    OLLAMA_BASE_URL   default http://localhost:11434
    OLLAMA_MODEL      default llama3.2
    OLLAMA_TIMEOUT    request timeout in seconds, default 120

Any object with the same `chat_json` method and `model` attribute can replace
this client (used by the tests to mock Ollama).
"""

from __future__ import annotations

import json
import os
import socket
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DEFAULT_BASE_URL = "http://localhost:11434"
DEFAULT_MODEL = "llama3.2"
DEFAULT_TIMEOUT = 120.0


class OllamaError(RuntimeError):
    """The model could not produce a usable answer."""


class OllamaUnavailableError(OllamaError):
    """The Ollama server could not be reached."""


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


class OllamaService:
    def __init__(self, base_url: Optional[str] = None, model: Optional[str] = None,
                 timeout: Optional[float] = None):
        load_env_file()
        self.base_url = (base_url or os.getenv("OLLAMA_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
        self.model = model or os.getenv("OLLAMA_MODEL") or DEFAULT_MODEL
        self.timeout = float(timeout or os.getenv("OLLAMA_TIMEOUT") or DEFAULT_TIMEOUT)

    def chat_json(self, system: str, user: str, schema: Dict[str, Any]) -> Dict[str, Any]:
        """Send a chat request constrained to `schema` and return the parsed JSON.

        Uses Ollama structured outputs (`format` = JSON schema) with temperature 0.
        """
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "format": schema,
            "options": {"temperature": 0},
        }
        request = urllib.request.Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
            raise OllamaError(f"Ollama returned HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, socket.timeout, ConnectionError, TimeoutError) as exc:
            raise OllamaUnavailableError(
                f"Ollama is not reachable at {self.base_url} ({exc}).") from exc
        except json.JSONDecodeError as exc:
            raise OllamaError("Ollama returned a response that is not JSON.") from exc

        content = (payload.get("message") or {}).get("content")
        if not isinstance(content, str) or not content.strip():
            raise OllamaError("Ollama returned an empty message.")
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            raise OllamaError("The model output is not valid JSON.") from exc
        if not isinstance(parsed, dict):
            raise OllamaError("The model output is not a JSON object.")
        return parsed
