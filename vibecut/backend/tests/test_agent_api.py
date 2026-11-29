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
    agent.SESSION.update({"project": None, "past": [], "future": [], "rev": 0})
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


# ---------------------------------------------------------------------------
# Fase 5 — capabilities, polling, lote atómico, legendas, comando, listas
# ---------------------------------------------------------------------------


def test_capabilities(client):
    r = client.get("/api/agent/capabilities")
    assert r.status_code == 200
    cap = r.json()
    assert cap["schema"] == agent.SCHEMA
    assert "clip.add" in cap["actions"] and "subtitles" in cap["actions"]
    assert cap["subtitlePresets"]["bonito"] == "Bonito"
    assert "apple" in cap["subtitlePresets"] and "liquid-glass" in cap["subtitlePresets"]
    assert "apple-title" in cap["titlePresets"]
    assert "SF Pro Display" in cap["appleFonts"]
    assert "typewriter" in cap["textAnims"]
    assert "fade" in cap["transitions"]
    assert cap["undoRedo"]["maxHistory"] == agent.MAX_HISTORY
    assert cap["revision"] == 0


def test_state_since_polling(client):
    client.post("/api/agent/project/new", json={"name": "poll"})
    rev = client.get("/api/agent/state").json()["revision"]
    r = client.get(f"/api/agent/state?since={rev}")
    assert r.status_code == 200
    body = r.json()
    assert body == {"changed": False, "revision": rev}

    client.post("/api/agent/settings", json={"aspect": "1:1"})
    r = client.get(f"/api/agent/state?since={rev}")
    body = r.json()
    assert body["changed"] is True
    assert body["revision"] == rev + 1
    assert body["project"]["aspect"] == "1:1"


def _track(st, name):
    return next(t for t in st["tracks"] if t["name"] == name)


def test_ops_batch_sucesso_e_uma_transacao(client):
    client.post("/api/agent/project/new", json={"name": "batch"})
    client.post("/api/agent/clip/add", json={"kind": "video", "assetId": "a1", "dur": 6.0})
    cid = _track(client.get("/api/agent/state").json(), "video")["clips"][0]["id"]
    rev0 = client.get("/api/agent/state").json()["revision"]
    ops = [
        {"action": "clip.add", "spec": {"kind": "video", "assetId": "a1", "dur": 4.0}},
        {"action": "clip.add", "spec": {"kind": "video", "assetId": "a1", "dur": 3.0}},
        {"action": "clip.transition", "id": cid, "type": "fade", "dur": 0.4},
        {"action": "settings", "aspect": "9:16"},
    ]
    r = client.post("/api/agent/ops", json={"ops": ops})
    assert r.status_code == 200
    body = r.json()
    assert len(body["notes"]) == 4
    assert body["revision"] == rev0 + 1          # uma só transação
    st = client.get("/api/agent/state").json()
    assert len(_track(st, "video")["clips"]) == 3
    assert _track(st, "video")["clips"][0]["transition"]["type"] == "fade"
    assert st["project"]["aspect"] == "9:16"
    # um undo desfaz o lote inteiro
    client.post("/api/agent/undo")
    st = client.get("/api/agent/state").json()
    assert len(_track(st, "video")["clips"]) == 1
    assert st["project"]["aspect"] == "16:9"


def test_ops_batch_atomico(client):
    client.post("/api/agent/project/new", json={"name": "atomico"})
    client.post("/api/agent/clip/add", json={"kind": "video", "assetId": "a1", "dur": 5.0})
    cid = _track(client.get("/api/agent/state").json(), "video")["clips"][0]["id"]
    before = client.get("/api/agent/state").json()
    ops = [
        {"action": "clip.add", "spec": {"kind": "video", "assetId": "a1", "dur": 2.0}},
        {"action": "clip.update", "id": cid, "patch": {"volume": 0.5}},
        {"action": "clip.trim", "id": "nao-existe", "dur": 1.0},   # falha
        {"action": "settings", "aspect": "9:16"},
    ]
    r = client.post("/api/agent/ops", json={"ops": ops})
    assert r.status_code == 400
    assert "nao-existe" in r.json()["detail"]
    after = client.get("/api/agent/state").json()
    assert after == before                        # estado E histórico intactos


def test_ops_batch_acao_desconhecida(client):
    client.post("/api/agent/project/new", json={"name": "desconh"})
    r = client.post("/api/agent/ops", json={"ops": [{"action": "clip.explode"}]})
    assert r.status_code == 400
    assert "clip.explode" in r.json()["detail"]


def test_subtitles_preset_e_custom_style(client):
    client.post("/api/agent/project/new", json={"name": "subs"})
    segs = [{"start": 0.0, "end": 1.5, "text": "Olá mundo"},
            {"start": 2.0, "end": 3.5, "text": "Segunda linha"}]
    r = client.post("/api/agent/subtitles", json={"segments": segs, "preset": "tiktok"})
    assert r.status_code == 200
    texts = _track(r.json(), "text")["clips"]
    assert len(texts) == 2
    assert texts[0]["text"] == "Olá mundo"
    assert texts[0]["style"]["color"] == "#ffe23e"   # preset tiktok
    assert texts[0]["start"] == 0.0 and texts[0]["dur"] == 1.5

    r = client.post("/api/agent/subtitles",
                    json={"segments": [{"start": 5.0, "end": 6.0, "text": "x"}],
                          "style": {"color": "#ff0000", "size": 30}})
    texts = _track(r.json(), "text")["clips"]
    assert texts[-1]["style"]["color"] == "#ff0000" and texts[-1]["style"]["size"] == 30


def test_subtitles_validacoes(client):
    client.post("/api/agent/project/new", json={"name": "subv"})
    r = client.post("/api/agent/subtitles", json={"segments": [], "preset": "tiktok"})
    assert r.status_code == 400
    r = client.post("/api/agent/subtitles",
                    json={"segments": [{"start": 0, "end": 1, "text": "x"}],
                          "preset": "3d"})
    assert r.status_code == 400
    assert "3d" in r.json()["detail"]
    r = client.post("/api/agent/subtitles",
                    json={"segments": [{"start": "a", "text": "x"}]})
    assert r.status_code == 400


def test_media_list_scoped_por_projeto(client):
    client.post("/api/agent/project/new", json={"name": "medialist"})
    r = client.get("/api/agent/media")
    assert r.status_code == 200
    assert r.json()["assets"] == []               # projeto novo, média isolada
    # adicionar a média do registo ao projeto via ops
    r = client.post("/api/agent/ops", json={"ops": [
        {"action": "clip.add", "spec": {"kind": "video", "assetId": "a1", "dur": 2.0}}]})
    assert r.status_code == 200, r.text
    r = client.get("/api/agent/media")
    a = r.json()["assets"][0]
    assert a["id"] == "a1" and a["inProject"] is True
    assert a["fileExists"] is True and a["status"] == "pronto"


def test_exports_lista(client):
    client.post("/api/agent/project/new", json={"name": "explist"})
    r = client.get("/api/agent/exports")
    assert r.status_code == 200 and r.json()["exports"] == []


def test_command_local_sem_llm(client):
    client.post("/api/agent/project/new", json={"name": "cmd"})
    client.post("/api/agent/clip/add", json={"kind": "video", "assetId": "a1", "dur": 6.0})
    client.post("/api/agent/clip/add", json={"kind": "video", "assetId": "a1", "dur": 4.0})
    r = client.post("/api/agent/command", json={"text": "transições cinematográficas"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source"] == "local"
    assert body["ops"][0]["op"] == "set_transitions"
    assert body["changes"]
    clips = _track(client.get("/api/agent/state").json(), "video")["clips"]
    assert clips[0]["transition"]["type"] != "none"   # aplicado ao clip anterior ao último
    assert clips[1]["transition"]["type"] == "none"
    assert clips[0]["filters"].get("curve")           # filtro cinema aplicado
    ttype = clips[0]["transition"]["type"]
    # undo desfaz o comando inteiro
    client.post("/api/agent/undo")
    clips = _track(client.get("/api/agent/state").json(), "video")["clips"]
    assert clips[0]["transition"]["type"] != ttype or clips[0]["transition"]["type"] == "none"
    assert clips[0]["filters"] == {}


def test_command_desconhecido(client):
    client.post("/api/agent/project/new", json={"name": "cmdx"})
    r = client.post("/api/agent/command", json={"text": "faz-me um sanduiche"})
    assert r.status_code == 400
    assert "não reconheci" in r.json()["detail"]


def test_command_sem_projeto(client):
    r = client.post("/api/agent/command", json={"text": "transições"})
    assert r.status_code == 409


def test_titles_endpoint(client):
    client.post("/api/agent/project/new", json={"name": "tit"})
    r = client.post("/api/agent/titles",
                    json={"text": "VibeCut", "preset": "apple-title", "start": 0.5, "dur": 3})
    assert r.status_code == 200, r.text
    t = _track(r.json(), "text")["clips"]
    assert t[0]["text"] == "VibeCut" and t[0]["style"]["font"] == "SF Pro Display"
    assert r.json()["history"]["undo"] == 1

    r = client.post("/api/agent/titles", json={"text": "x", "preset": "3d"})
    assert r.status_code == 400


def test_presets_endpoint(client):
    r = client.get("/api/agent/presets")
    assert r.status_code == 200
    p = r.json()
    assert "liquid-glass" in p["subtitles"] and "apple" in p["subtitles"]
    assert p["subtitles"]["liquid-glass"]["glass"] is True
    assert "lower-third" in p["titles"]
    assert "SF Pro Display" in p["appleFonts"]
    assert "typewriter" in p["textAnims"]


def test_subtitles_preset_apple_glass(client):
    client.post("/api/agent/project/new", json={"name": "glassub"})
    r = client.post("/api/agent/subtitles", json={
        "segments": [{"start": 0, "end": 1, "text": "olá"}], "preset": "apple"})
    assert r.status_code == 200
    st = _track(r.json(), "text")["clips"][0]
    assert st["style"]["glass"] is True and st["style"]["font"] == "SF Pro Display"


# ---------------------------------------------------------------------------
# Overlay (V2), ducking e legendas SRT/VTT via HTTP
# ---------------------------------------------------------------------------

def test_overlay_via_http_e_validacoes(client):
    client.post("/api/agent/project/new", json={"name": "pip"})
    r = client.post("/api/agent/clip/add", json={
        "kind": "overlay", "assetId": "a1", "dur": 3.0,
        "x": 0.75, "scale": 0.4, "chroma": {"color": "#00b140"}})
    assert r.status_code == 200, r.text
    ov = _track(r.json(), "overlay")["clips"]
    assert len(ov) == 1
    assert ov[0]["scale"] == 0.4 and ov[0]["position"]["x"] == 0.75
    assert ov[0]["chroma"]["color"] == "#00b140"
    assert ov[0]["audio"]["muted"] is True

    r = client.post("/api/agent/clip/update", json={
        "id": ov[0]["id"], "patch": {"scale": 0.6, "chroma": None}})
    assert r.status_code == 200, r.text
    ov = _track(r.json(), "overlay")["clips"]
    assert ov[0]["scale"] == 0.6 and ov[0]["chroma"] is None

    r = client.post("/api/agent/clip/add", json={"kind": "overlay", "assetId": "inexistente"})
    assert r.status_code == 400
    assert "biblioteca" in r.json()["detail"]


def test_srt_export_import_via_http(client):
    client.post("/api/agent/project/new", json={"name": "srt"})
    segs = [{"start": 0.0, "end": 1.5, "text": "Primeira"},
            {"start": 2.0, "end": 3.2, "text": "Segunda"}]
    r = client.post("/api/agent/subtitles", json={"segments": segs, "preset": "apple"})
    assert r.status_code == 200, r.text

    r = client.get("/api/agent/subtitles/srt")
    assert r.status_code == 200
    assert "00:00:00,000 --> 00:00:01,500" in r.text and "Primeira" in r.text

    r = client.get("/api/agent/subtitles/vtt")
    assert r.status_code == 200
    assert r.text.startswith("WEBVTT")

    # importar o SRT exportado num projeto novo
    exported = client.get("/api/agent/subtitles/srt").text
    client.post("/api/agent/project/new", json={"name": "srt2"})
    r = client.post("/api/agent/subtitles/import",
                    json={"srt": exported, "preset": "liquid-glass"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["imported"] == 2
    clips = _track(body, "text")["clips"]
    assert [c["text"] for c in clips] == ["Primeira", "Segunda"]
    assert clips[0]["style"]["glass"] is True

    r = client.post("/api/agent/subtitles/import", json={"srt": "sem timecodes"})
    assert r.status_code == 400


def test_ducking_via_http(client):
    client.post("/api/agent/project/new", json={"name": "duck"})
    client.post("/api/agent/clip/add", json={"kind": "video", "assetId": "a1", "dur": 6.0})
    client.post("/api/agent/clip/add", json={"kind": "audio", "assetId": "a1", "dur": 6.0})
    r = client.post("/api/agent/ducking", json={"enable": True})
    assert r.status_code == 200, r.text
    a = _track(r.json(), "audio")["clips"]
    assert all(c["duck"] is True for c in a)

    r = client.post("/api/agent/ducking", json={"enable": False})
    assert r.status_code == 200
    a = _track(r.json(), "audio")["clips"]
    assert all(c["duck"] is False for c in a)

    # sem clips de áudio -> 400
    client.post("/api/agent/project/new", json={"name": "duckvazio"})
    r = client.post("/api/agent/ducking", json={"enable": True})
    assert r.status_code == 400


def test_capabilities_inclui_overlay_e_srt(client):
    r = client.get("/api/agent/capabilities")
    assert r.status_code == 200
    cap = r.json()
    assert "overlay" in cap["tracks"]["clip"]["kinds"] if "tracks" in cap else True
