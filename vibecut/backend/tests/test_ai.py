"""VibeCut — testes do Assistente IA (/api/ai).

Cobrem a deteção de chaves em backend/.env sem reiniciar o servidor
(bug: o .env só era lido uma vez no arranque e o editor dizia
"Sem chaves configuradas" mesmo com a chave já gravada).
"""
import pytest
from fastapi.testclient import TestClient

import app.api.ai as ai
from app.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(ai, "_envfile", tmp_path / ".env")
    for k in ai.ENV_KEYS.values():
        monkeypatch.delenv(k, raising=False)
    return TestClient(app)


def test_status_sem_chaves(client):
    assert client.get("/api/ai/status").json() == {"providers": []}


def test_chave_no_env_detectada_sem_reiniciar(client):
    assert client.get("/api/ai/status").json() == {"providers": []}
    ai._envfile.write_text("OPENAI_API_KEY=sk-test\n", encoding="utf-8")
    assert client.get("/api/ai/status").json() == {"providers": ["openai"]}


def test_chave_no_ambiente_tambem_conta(client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    assert client.get("/api/ai/status").json() == {"providers": ["openai"]}


def test_chat_sem_chave_dá_400_claro(client):
    r = client.post("/api/ai/chat", json={"provider": "openai", "prompt": "oi"})
    assert r.status_code == 400
    assert "OPENAI_API_KEY" in r.json()["detail"]


def test_chat_fornecedor_desconhecido(client):
    assert client.post("/api/ai/chat", json={"provider": "x", "prompt": "oi"}).status_code == 400


def test_llm_ops_encontra_chave_do_env(tmp_path, monkeypatch):
    from app.api.ai_edit import llm_ops

    monkeypatch.setattr(ai, "_envfile", tmp_path / ".env")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    (tmp_path / ".env").write_text("OPENAI_API_KEY=sk-test\n", encoding="utf-8")

    class _R:
        def read(self):
            return b'{"choices":[{"message":{"content":"[\\"x\\"]"}}]}'

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    class _Ctx:
        @staticmethod
        def urlopen(req, timeout=0):
            return _R()

    monkeypatch.setattr(ai.urllib.request, "urlopen", _Ctx.urlopen)
    assert llm_ops("corta os silêncios") == ["x"]
