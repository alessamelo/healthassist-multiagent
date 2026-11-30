"""OllamaService tests against a local fake HTTP server (no real Ollama)."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from conftest import load

ollama = load("05_Services.ollama_service")


class FakeOllama:
    def __init__(self, status=200, body=None):
        self.status, self.body, self.requests = status, body, []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers["Content-Length"])
                fake.requests.append((self.path, json.loads(self.rfile.read(length))))
                self.send_response(fake.status)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(fake.body).encode())

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()


@pytest.fixture
def fake():
    servers = []

    def make(**kwargs):
        server = FakeOllama(**kwargs)
        servers.append(server)
        return server

    yield make
    for s in servers:
        s.close()


SCHEMA = {"type": "object", "properties": {"symptoms": {"type": "array"}}}


def test_chat_json_sends_structured_request(fake):
    server = fake(body={"message": {"content": json.dumps({"symptoms": []})}})
    client = ollama.OllamaService(base_url=server.url, model="test-model", timeout=5)
    assert client.chat_json("sys", "user text", SCHEMA) == {"symptoms": []}
    path, body = server.requests[0]
    assert path == "/api/chat"
    assert body["model"] == "test-model" and body["stream"] is False
    assert body["format"] == SCHEMA and body["options"]["temperature"] == 0
    assert body["messages"][1] == {"role": "user", "content": "user text"}


def test_non_json_model_output_raises(fake):
    server = fake(body={"message": {"content": "not json"}})
    with pytest.raises(ollama.OllamaError):
        ollama.OllamaService(base_url=server.url, timeout=5).chat_json("s", "u", SCHEMA)


def test_http_error_raises(fake):
    server = fake(status=404, body={"error": "model not found"})
    with pytest.raises(ollama.OllamaError, match="404"):
        ollama.OllamaService(base_url=server.url, timeout=5).chat_json("s", "u", SCHEMA)


def test_unreachable_server_raises_unavailable():
    client = ollama.OllamaService(base_url="http://127.0.0.1:9", timeout=2)
    with pytest.raises(ollama.OllamaUnavailableError):
        client.chat_json("s", "u", SCHEMA)


def test_configuration_from_environment(monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://example.local:1234/")
    monkeypatch.setenv("OLLAMA_MODEL", "env-model")
    client = ollama.OllamaService()
    assert client.base_url == "http://example.local:1234" and client.model == "env-model"


def test_env_file_does_not_override_existing_variables(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("OLLAMA_MODEL=file-model\n# comment\nNEW_HA_TEST_VAR='x'\n")
    monkeypatch.setenv("OLLAMA_MODEL", "already-set")
    monkeypatch.delenv("NEW_HA_TEST_VAR", raising=False)
    ollama.load_env_file(env)
    import os
    assert os.environ["OLLAMA_MODEL"] == "already-set"
    assert os.environ["NEW_HA_TEST_VAR"] == "x"
    monkeypatch.delenv("NEW_HA_TEST_VAR")
