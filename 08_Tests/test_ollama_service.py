"""ChatOllama factory, per-node parameters (R11) and error classification.
Uses a local fake Ollama HTTP server; no real model is called."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx
import pytest
from langchain_core.exceptions import OutputParserException

from conftest import load

ollama_service = load("05_Services.ollama_service")
llm_config = load("05_Services.llm_config")


# ---------------- Per-node configuration (R11) ----------------
def test_every_node_config_is_justified_and_uses_a_preset():
    for node, cfg in llm_config.NODE_CONFIGS.items():
        assert cfg.node == node
        assert cfg.preset in llm_config.PRESETS
        assert cfg.params == llm_config.PRESETS[cfg.preset]
        assert cfg.model_role in ("small", "large")
        assert len(cfg.justification) > 50


def test_presets_match_experiment_e1_ranges():
    det, bal, cre = (llm_config.PRESETS[k] for k in ("deterministic", "balanced", "creative"))
    assert det.temperature <= 0.2 and det.top_k == 20
    assert 0.5 <= bal.temperature <= 0.7 and bal.top_k == 40
    assert 0.9 <= cre.temperature <= 1.2 and cre.top_k == 100


def test_symptom_extraction_is_deterministic():
    cfg = llm_config.get_node_config("symptom_extraction")
    assert cfg.preset == "deterministic" and cfg.model_role == "small"


def test_preset_override_and_errors():
    cfg = llm_config.get_node_config("symptom_extraction", preset="creative")
    assert cfg.params.temperature == llm_config.PRESETS["creative"].temperature
    with pytest.raises(KeyError):
        llm_config.get_node_config("unknown_node")
    with pytest.raises(KeyError):
        llm_config.get_node_config("symptom_extraction", preset="wild")


def test_model_names_from_environment(monkeypatch):
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    monkeypatch.setenv("OLLAMA_MODEL_SMALL", "small-x")
    monkeypatch.setenv("OLLAMA_MODEL_LARGE", "large-y")
    assert llm_config.model_name("small") == "small-x"
    assert llm_config.model_name("large") == "large-y"
    monkeypatch.delenv("OLLAMA_MODEL_SMALL")
    monkeypatch.setenv("OLLAMA_MODEL", "shared")
    assert llm_config.model_name("small") == "shared"


def test_get_chat_model_applies_node_parameters(monkeypatch):
    monkeypatch.setenv("OLLAMA_MODEL_SMALL", "test-small")
    schema = {"type": "object"}
    model = ollama_service.get_chat_model("symptom_extraction", output_schema=schema)
    p = llm_config.PRESETS["deterministic"]
    assert model.model == "test-small"
    assert (model.temperature, model.top_p, model.top_k) == (p.temperature, p.top_p, p.top_k)
    assert model.format == schema


# ---------------- Requests actually sent to Ollama ----------------
class FakeOllama:
    """Answers /api/chat like Ollama (NDJSON stream with one final chunk)."""

    def __init__(self, content):
        self.requests = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.requests.append((self.path, body))
                chunk = {"model": body.get("model"), "created_at": "2026-01-01T00:00:00Z",
                         "message": {"role": "assistant", "content": content},
                         "done": True, "done_reason": "stop"}
                data = (json.dumps(chunk) + "\n").encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


def test_chat_model_sends_tuned_parameters_to_ollama(monkeypatch):
    fake = FakeOllama(json.dumps({"symptoms": []}))
    monkeypatch.setenv("OLLAMA_BASE_URL", fake.url)
    monkeypatch.setenv("OLLAMA_MODEL_SMALL", "test-small")
    schema = {"type": "object"}
    model = ollama_service.get_chat_model("symptom_extraction", output_schema=schema)
    answer = model.invoke("hello")
    fake.server.shutdown()

    assert json.loads(answer.content) == {"symptoms": []}
    path, body = fake.requests[0]
    assert path == "/api/chat"
    assert body["model"] == "test-small" and body["format"] == schema
    options = body["options"]
    p = llm_config.PRESETS["deterministic"]
    assert options["temperature"] == p.temperature
    assert options["top_p"] == p.top_p and options["top_k"] == p.top_k


def test_agent_chain_end_to_end_against_fake_server(monkeypatch, payload):
    quote = payload["symptoms"]["description"]
    fake = FakeOllama(json.dumps({"symptoms": [
        {"name": "symptom", "negated": False, "source_text": quote}]}))
    monkeypatch.setenv("OLLAMA_BASE_URL", fake.url)
    agent = load("02_Agents.patient_data_agent").PatientDataAgent(use_llm=True)
    report = load("02_Agents.input_validator_agent").InputValidatorAgent().run(payload)
    summary = agent.run(report.validated_data)
    fake.server.shutdown()
    assert summary.symptoms.extraction_status == "completed"
    assert summary.llm_used is True and summary.llm_model
    assert len(fake.requests) == 1


def test_unreachable_server_is_classified_unavailable(monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:9")
    model = ollama_service.get_chat_model("symptom_extraction")
    with pytest.raises(Exception) as exc:
        model.invoke("hello")
    assert ollama_service.classify_llm_error(exc.value) == "unavailable"


# ---------------- Error classification ----------------
@pytest.mark.parametrize("exc,expected", [
    (httpx.ConnectError("refused"), "unavailable"),
    (httpx.ReadTimeout("slow"), "unavailable"),
    (ConnectionError("x"), "unavailable"),
    (ollama_service.OllamaUnavailableError("x"), "unavailable"),
    (OutputParserException("bad json"), "failed"),
    (ollama_service.OllamaError("x"), "failed"),
    (ZeroDivisionError("bug"), None),
])
def test_classify_llm_error(exc, expected):
    assert ollama_service.classify_llm_error(exc) == expected


def test_model_not_found_is_unavailable():
    import ollama
    assert ollama_service.classify_llm_error(
        ollama.ResponseError("model not found", status_code=404)) == "unavailable"
    assert ollama_service.classify_llm_error(
        ollama.ResponseError("server error", status_code=500)) == "failed"


def test_env_file_does_not_override_existing_variables(tmp_path, monkeypatch):
    import os
    env = tmp_path / ".env"
    env.write_text("OLLAMA_MODEL=file-model\n# comment\nNEW_HA_TEST_VAR='x'\n")
    monkeypatch.setenv("OLLAMA_MODEL", "already-set")
    monkeypatch.delenv("NEW_HA_TEST_VAR", raising=False)
    ollama_service.load_env_file(env)
    assert os.environ["OLLAMA_MODEL"] == "already-set"
    assert os.environ["NEW_HA_TEST_VAR"] == "x"
    monkeypatch.delenv("NEW_HA_TEST_VAR")
