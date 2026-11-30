"""VibeCut — testes das vozes de narração (sem rede; síntese mocked)."""
import pathlib

import pytest
from fastapi.testclient import TestClient

import app.core.tts as tts_mod
import app.api.voices as voices_api
import app.api.agent as agent_api
from app.core import agent


REG: dict = {}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    REG.clear()
    monkeypatch.setattr(agent, "PROJECTS_DIR", tmp_path / "projects")
    monkeypatch.setattr(agent, "MEDIA_DIR", tmp_path / "media")
    (tmp_path / "projects").mkdir()
    (tmp_path / "media").mkdir()
    agent.SESSION.update({"project": None, "past": [], "future": [], "rev": 0})
    monkeypatch.setattr(voices_api, "load_registry", lambda: dict(REG))
    monkeypatch.setattr(voices_api, "save_registry", lambda r: (REG.clear(), REG.update(r)))
    monkeypatch.setattr(agent_api, "load_registry", lambda: dict(REG))
    monkeypatch.setattr(agent_api, "save_registry", lambda r: (REG.clear(), REG.update(r)))
    from app.main import app
    return TestClient(app)


def _fake_synth(text, voice_id, out):
    pathlib.Path(str(out)).write_bytes(b"\xff\xfb" + b"\x00" * 500)
    return {"path": str(out), "duration": 2.5}


def test_catalogo_tem_6_vozes_pt(client):
    r = client.get("/api/voices")
    assert r.status_code == 200
    v = r.json()["voices"]
    assert len(v) == 6
    genders = {x["gender"] for x in v}
    ages = {x["age"] for x in v}
    assert genders == {"masculino", "feminino"}
    assert ages == {"adulto", "jovem", "criança"}
    ids = [x["id"] for x in v]
    assert len(set(ids)) == 6


def test_avatares_svg_de_todas_as_personagens(client):
    for v in client.get("/api/voices").json()["voices"]:
        r = client.get(f"/api/voices/avatar/{v['id']}.svg")
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("image/svg+xml")
        assert "<svg" in r.text
    assert client.get("/api/voices/avatar/inexistente.svg").status_code == 404


def test_narrate_sintetiza_registra_e_adiciona(client, monkeypatch):
    client.post("/api/agent/project/new", json={"name": "narra"})
    monkeypatch.setattr(tts_mod, "synthesize", _fake_synth)
    monkeypatch.setattr(voices_api, "_ffprobe",
                        lambda p: {"duration": 2.5, "width": 0, "height": 0,
                                   "hasVideo": False, "hasAudio": True})
    r = client.post("/api/voices/narrate",
                    json={"text": "Olá mundo", "voiceId": "beatriz"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["voice"] == "beatriz" and body["duration"] == 2.5
    assert body["addedToProject"] is True
    st = client.get("/api/agent/state").json()
    assert st["assets"] and st["assets"][0]["voice"] == "beatriz"
    audio = next(t for t in st["tracks"] if t["name"] == "audio")["clips"]
    assert len(audio) == 1 and audio[0]["dur"] == 2.5


def test_narrate_voz_invalida_e_texto_vazio(client):
    r = client.post("/api/voices/narrate", json={"text": "x", "voiceId": "robo"})
    assert r.status_code == 400
    r = client.post("/api/voices/narrate", json={"text": "  ", "voiceId": "joao"})
    assert r.status_code == 400


def test_narrate_sem_rede_mensagem_clara(client, monkeypatch):
    client.post("/api/agent/project/new", json={"name": "offline"})

    def fake_synth(text, voice_id, out):
        raise ConnectionError("narração precisa de internet (voz neural)")

    monkeypatch.setattr(tts_mod, "synthesize", fake_synth)
    r = client.post("/api/voices/narrate", json={"text": "olá", "voiceId": "joao"})
    assert r.status_code == 502
    assert "internet" in r.json()["detail"]


def test_narration_acao_lote_com_undo(client, monkeypatch):
    client.post("/api/agent/project/new", json={"name": "lotenar"})
    monkeypatch.setattr(tts_mod, "synthesize", _fake_synth)
    r = client.post("/api/agent/ops", json={"ops": [
        {"action": "narration", "text": "Bem-vindo ao VibeCut", "voiceId": "ana"}]})
    assert r.status_code == 200, r.text
    audio = next(t for t in r.json()["tracks"] if t["name"] == "audio")["clips"]
    assert len(audio) == 1
    client.post("/api/agent/undo")
    st = client.get("/api/agent/state").json()
    audio = next(t for t in st["tracks"] if t["name"] == "audio")["clips"]
    assert audio == []


def test_capabilities_inclui_vozes_e_novos_filtros(client):
    cap = client.get("/api/agent/capabilities").json()
    assert len(cap["voices"]) == 6
    assert "narration" in cap["actions"]
    assert "sharpness" in cap["filters"] and "grain" in cap["filters"]
    assert "log" in cap["curves"]
