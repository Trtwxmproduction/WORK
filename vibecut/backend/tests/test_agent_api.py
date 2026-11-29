"""VibeCut Agent — testes dos endpoints /api/agent (sem ffmpeg).

Cobrem: sessão de projeto (criar/abrir/guardar/duplicar/apagar com
confirmação), importação de mídia com estado, operações de clipes via
HTTP, undo/redo, pré-visualização e validações de exportação.
"""
import json

import pytest
from fastapi.testclient import TestClient

import app.api.agent as agent_api
from app.core import agent


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, "PROJECTS_DIR", tmp_path / "projects")
    monkeypatch.setattr(agent, "MEDIA_DIR", tmp_path / "media")
    (tmp_path / "projects").mkdir()
    (tmp_path / "media").mkdir()
    (tmp_path / "media" / "a1_clip.mp4").touch()
    agent.SESSION.update({"project": None, "past": [], "future": []})
    agent_api.EXPORTS.clear()
    reg = {
        "a1": {"id": "a1", "name": "clip.mp4", "file": "a1_clip.mp4", "type": "video",
               "duration": 10.0, "width": 1280, "height": 720,
               "hasVideo": True, "hasAudio": True, "url": "/media/files/a1_clip.mp4"},
    }
    monkeypatch.setattr(agent_api, "load_registry", lambda: dict(reg))
    monkeypatch.setattr(agent_api, "save_registry", lambda r: None)
    from app.main import app
    return TestClient(app)


def test_state_sem_projeto(client):
    r = client.get("/api/agent/state")
    assert r.status_code == 200
    assert r.json()["project"] is None
    assert "project/new" in r.json()["hint"]


def test_fluxe_completo_de_projeto(client):
    r = client.post("/api/agent/project/new", json={"name": "meu proj", "aspect": "9:16", "fps": 30})
    assert r.status_code == 200
    st = r.json()
    assert st["project"]["name"] == "meu proj"
    assert st["project"]["aspect"] == "9:16"
    assert all(t["clips"] == [] for t in st["tracks"])

    r = client.get("/api/agent/project/list")
    assert "meu proj" in r.json()["projects"]

    r = client.post("/api/agent/project/save")
    assert r.status_code == 200 and r.json()["ok"]

    r = client.post("/api/agent/project/duplicate",
                    json={"fromName": "meu proj", "toName": "copia"})
    assert r.status_code == 200 and r.json()["to"] == "copia"
    r = client.post("/api/agent/project/open", json={"name": "copia"})
    assert r.status_code == 200 and r.json()["project"]["name"] == "copia"


def test_new_projeto_duplicado_exige_confirmacao(client):
    client.post("/api/agent/project/new", json={"name": "dup"})
    r = client.post("/api/agent/project/new", json={"name": "dup"})
    assert r.status_code == 409
    assert "overwrite" in r.json()["detail"]
    r = client.post("/api/agent/project/new", json={"name": "dup", "overwrite": True})
    assert r.status_code == 200


def test_apagar_projeto_exige_confirmacao(client):
    client.post("/api/agent/project/new", json={"name": "para-apagar"})
    r = client.request("DELETE", "/api/agent/project/para-apagar")
    assert r.status_code == 409
    assert "confirm" in r.json()["detail"]
    r = client.request("DELETE", "/api/agent/project/para-apagar?confirm=true")
    assert r.status_code == 200
    assert "para-apagar" not in client.get("/api/agent/project/list").json()["projects"]
    r = client.get("/api/agent/state")
    assert r.json()["project"] is None


def test_import_media_registra_no_projeto(client, monkeypatch):
    client.post("/api/agent/project/new", json={"name": "com-midia"})
    monkeypatch.setattr(agent_api, "_ffprobe",
                        lambda p: {"duration": 3.5, "width": 640, "height": 360,
                                   "hasVideo": True, "hasAudio": False})
    monkeypatch.setattr(agent_api, "make_thumb", lambda p, k, o: False)
    r = client.post("/api/agent/media/import",
                    files={"file": ("teste.mp4", b"\x00\x00fake", "video/mp4")})
    assert r.status_code == 200
    a = r.json()["asset"]
    assert a["name"] == "teste.mp4" and a["type"] == "video"
    assert a["duration"] == 3.5 and a["hasAudio"] is False
    assert a["inProject"] is True
    st = client.get("/api/agent/state").json()
    assert len(st["assets"]) == 1


def test_import_sem_projeto_ativo(client):
    r = client.post("/api/agent/media/import",
                    files={"file": ("x.mp4", b"xx", "video/mp4")})
    assert r.status_code == 409


def test_ciclo_de_clipes_via_http(client):
    client.post("/api/agent/project/new", json={"name": "clips"})
    r = client.post("/api/agent/clip/add", json={"kind": "video", "assetId": "a1", "dur": 4})
    assert r.status_code == 200
    v = r.json()["tracks"][0]["clips"][0]
    assert v["dur"] == 4 and v["track"] == "video"
    cid = v["id"]

    r = client.post("/api/agent/clip/trim", json={"id": cid, "srcOut": 2.5})
    assert r.status_code == 200
    assert r.json()["tracks"][0]["clips"][0]["srcOut"] == 2.5

    r = client.post("/api/agent/clip/split", json={"id": cid, "at": 1})
    assert r.status_code == 200
    clips = r.json()["tracks"][0]["clips"]
    assert len(clips) == 2

    r = client.post("/api/agent/clip/duplicate", json={"id": clips[0]["id"]})
    assert r.status_code == 200
    assert len(r.json()["tracks"][0]["clips"]) == 3

    r = client.post("/api/agent/clip/move", json={"id": clips[0]["id"], "index": 2})
    assert r.status_code == 200
    assert r.json()["tracks"][0]["clips"][2]["id"] == clips[0]["id"]

    r = client.post("/api/agent/clip/update",
                    json={"id": clips[0]["id"], "patch": {"transition": {"type": "fade", "dur": 0.4}}})
    assert r.status_code == 200
    assert r.json()["tracks"][0]["clips"][2]["transition"]["type"] == "fade"

    r = client.post("/api/agent/clip/remove", json={"id": clips[0]["id"]})
    assert r.status_code == 200
    assert len(r.json()["tracks"][0]["clips"]) == 2


def test_clip_add_com_asset_de_outro_contexto_so_via_biblioteca(client):
    client.post("/api/agent/project/new", json={"name": "isolado"})
    r = client.post("/api/agent/clip/add", json={"kind": "video", "assetId": "nao-existe"})
    assert r.status_code == 400
    assert "importa" in r.json()["detail"]


def test_texto_via_http(client):
    client.post("/api/agent/project/new", json={"name": "com-texto"})
    r = client.post("/api/agent/clip/add",
                    json={"kind": "text", "text": "Título", "start": 1, "dur": 3})
    assert r.status_code == 200
    t = r.json()["tracks"][2]["clips"][0]
    assert t["text"] == "Título" and t["start"] == 1 and t["dur"] == 3
    assert t["style"]["font"] == "Montserrat"


def test_undo_redo_via_http(client):
    client.post("/api/agent/project/new", json={"name": "hist"})
    r = client.post("/api/agent/clip/add", json={"kind": "video", "assetId": "a1"})
    cid = r.json()["tracks"][0]["clips"][0]["id"]
    assert client.get("/api/agent/state").json()["history"]["undo"] == 1
    r = client.post("/api/agent/undo")
    assert r.status_code == 200
    assert r.json()["tracks"][0]["clips"] == []
    assert r.json()["history"]["redo"] == 1
    r = client.post("/api/agent/redo")
    assert r.status_code == 200
    assert len(r.json()["tracks"][0]["clips"]) == 1
    r = client.post("/api/agent/undo")
    r = client.post("/api/agent/undo")
    assert r.status_code == 409


def test_settings_e_duracao_via_http(client):
    client.post("/api/agent/project/new", json={"name": "defs"})
    r = client.post("/api/agent/settings", json={"aspect": "1:1", "fps": 60, "resolution": "720"})
    assert r.status_code == 200
    assert r.json()["project"]["aspect"] == "1:1"
    assert r.json()["project"]["outputSize"] == [720, 720]
    r = client.post("/api/agent/settings", json={"aspect": "21:9"})
    assert r.status_code == 400
    client.post("/api/agent/clip/add", json={"kind": "video", "assetId": "a1", "dur": 6})
    r = client.post("/api/agent/duration", json={"seconds": 3})
    assert r.status_code == 200
    assert r.json()["project"]["duration"] == 3
    r = client.post("/api/agent/duration", json={"seconds": 5})
    assert r.json()["project"]["duration"] == 5


def test_preview_via_http_deterministico(client):
    client.post("/api/agent/project/new", json={"name": "prev", "fps": 30})
    client.post("/api/agent/clip/add", json={"kind": "video", "assetId": "a1", "dur": 4})
    p1 = client.get("/api/agent/preview").json()
    p2 = client.get("/api/agent/preview").json()
    assert p1 == p2
    assert p1["frames"] == 120
    assert p1["clips"][0]["hasVideo"] and p1["clips"][0]["hasAudio"]
    assert p1["clips"][0]["mediaReady"] is True
    assert p1["clips"][0]["error"] is None


def test_export_validacoes(client):
    client.post("/api/agent/project/new", json={"name": "exp"})
    r = client.post("/api/agent/export", json={})
    assert r.status_code == 400
    assert "vídeo" in r.json()["detail"]
    client.post("/api/agent/clip/add", json={"kind": "video", "assetId": "a1"})
    r = client.post("/api/agent/export", json={"quality": "ultra"})
    assert r.status_code == 400
    assert "quality" in r.json()["detail"]


def test_export_status_desconhecido(client):
    assert client.get("/api/agent/export/zzz").status_code == 404


def test_save_guarda_schema_completo_em_disco(client, tmp_path):
    client.post("/api/agent/project/new", json={"name": "disco"})
    client.post("/api/agent/clip/add", json={"kind": "video", "assetId": "a1"})
    client.post("/api/agent/project/save")
    data = json.loads((tmp_path / "projects" / "disco.json").read_text(encoding="utf-8"))
    assert data["schema"] == agent.SCHEMA
    assert data["assetIds"] == ["a1"]
    assert len(data["timeline"]["video"]) == 1
    r = client.post("/api/agent/project/open", json={"name": "disco"})
    assert len(r.json()["tracks"][0]["clips"]) == 1
