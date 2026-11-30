"""VibeCut Agent — testes do núcleo de edição (sem ffmpeg).

Cobrem: schema de projeto, serialização estruturada (IDs estáveis,
trilhas, in/out, transições, texto, áudio), operações validadas e
reversíveis (undo/redo), definições, duração e isolamento de mídia.
"""
import pytest

from app.core import agent


@pytest.fixture()
def proj():
    return agent.default_project("t")


@pytest.fixture()
def registry():
    return {
        "a1": {"id": "a1", "name": "clip.mp4", "file": "a1_clip.mp4", "type": "video",
               "duration": 10.0, "width": 1280, "height": 720,
               "hasVideo": True, "hasAudio": True, "url": "/media/files/a1_clip.mp4"},
        "a2": {"id": "a2", "name": "musica.mp3", "file": "a2_musica.mp3", "type": "audio",
               "duration": 30.0, "width": 0, "height": 0,
               "hasVideo": False, "hasAudio": True, "url": "/media/files/a2_musica.mp3"},
    }


def _add_video(proj, reg, **kw):
    agent.op_add_clip(proj, reg, {"kind": "video", "assetId": "a1", **kw})
    return proj["timeline"]["video"][-1]


def _add_audio(proj, reg, **kw):
    agent.op_add_clip(proj, reg, {"kind": "audio", "assetId": "a2", **kw})
    return proj["timeline"]["audio"][-1]


def _add_text(proj, **kw):
    agent.op_add_clip(proj, {"a1": {}, "a2": {}}, {"kind": "text", **kw})
    return proj["timeline"]["text"][-1]


# ---------------------------------------------------------------------------
# Projeto: defaults, load/save, duplicação de schema
# ---------------------------------------------------------------------------

def test_default_project_shape():
    p = agent.default_project("Demo X", "9:16", 60)
    assert p["schema"] == agent.SCHEMA
    assert p["name"] == "Demo X"
    assert p["settings"] == {"aspect": "9:16", "fps": 60, "resolution": "1080"}
    assert p["timeline"]["video"] == []


def test_normalize_aceita_formato_do_editor():
    legacy = {"timeline": {"fps": 30, "aspect": "1:1", "video": [], "audio": [], "text": []}}
    p = agent.normalize_project(legacy, "velho")
    assert p["settings"]["aspect"] == "1:1"
    assert p["assetIds"] == []


def test_normalize_rejeita_sem_timeline():
    with pytest.raises(ValueError):
        agent.normalize_project({"foo": 1})


def test_safe_name_remove_caracteres_perigosos():
    assert agent.safe_name("../../etc/passwd") == "etcpasswd"
    assert agent.safe_name("") == "sem-nome"


# ---------------------------------------------------------------------------
# Serialização estruturada (contrato da API)
# ---------------------------------------------------------------------------

def test_estado_estruturado_campos_completos(proj, registry):
    _add_video(proj, registry, dur=5)
    _add_audio(proj, registry, start=1, dur=3)
    _add_text(proj, text="Olá", start=0, dur=2)
    st = agent.structured_state(proj, registry)
    assert st["project"]["name"] == "t"
    assert st["project"]["aspect"] == "16:9"
    assert st["project"]["fps"] == 30
    assert st["project"]["duration"] == 5.0
    tracks = {t["name"]: t["clips"] for t in st["tracks"]}
    v = tracks["video"][0]
    assert v["id"] == proj["timeline"]["video"][0]["id"]
    assert v["filename"] == "a1_clip.mp4"
    assert v["srcIn"] == 0 and v["srcOut"] == 5
    assert v["start"] == 0 and v["dur"] == 5
    assert v["transition"] == {"type": "none", "dur": 0.5}
    assert v["audio"] == {"volume": 1, "muted": False, "fadeIn": 0, "fadeOut": 0}
    assert tracks["audio"][0]["start"] == 1
    t = tracks["text"][0]
    assert t["text"] == "Olá"
    assert t["position"] == {"x": 0.5, "y": 0.8}
    assert t["style"]["size"] == 56


def test_estado_inclui_assets_do_projeto(proj, registry):
    _add_video(proj, registry)
    st = agent.structured_state(proj, registry)
    assert len(st["assets"]) == 1
    a = st["assets"][0]
    assert a["id"] == "a1" and a["inProject"] and a["hasAudio"] and a["hasVideo"]


# ---------------------------------------------------------------------------
# Operações de clipes
# ---------------------------------------------------------------------------

def test_add_clip_video_com_indice(proj, registry):
    _add_video(proj, registry)
    _add_video(proj, registry)
    agent.op_add_clip(proj, registry, {"kind": "video", "assetId": "a1", "index": 1, "dur": 2})
    assert len(proj["timeline"]["video"]) == 3
    assert proj["timeline"]["video"][1]["dur"] == 2


def test_add_clip_sem_asset_falha(proj, registry):
    with pytest.raises(ValueError):
        agent.op_add_clip(proj, registry, {"kind": "video"})
    with pytest.raises(ValueError):
        agent.op_add_clip(proj, registry, {"kind": "audio"})


def test_add_clip_asset_desconhecido_falha(proj, registry):
    with pytest.raises(ValueError):
        agent.op_add_clip(proj, registry, {"kind": "video", "assetId": "zzz"})


def test_asset_fica_isolado_no_projeto(proj, registry):
    _add_video(proj, registry)
    assert proj["assetIds"] == ["a1"]


def test_trim_video_limitado_a_duracao_do_asset(proj, registry):
    c = _add_video(proj, registry, dur=5)
    agent.op_trim_clip(proj, registry, c["id"], {"srcIn": 8, "dur": 50})
    assert c["srcIn"] == 8
    assert c["dur"] <= 2.0  # 10s de asset − 8s de srcIn


def test_trim_com_srcout(proj, registry):
    c = _add_video(proj, registry)
    agent.op_trim_clip(proj, registry, c["id"], {"srcOut": 3.5})
    assert c["dur"] == 3.5


def test_split_clip(proj, registry):
    c = _add_video(proj, registry, dur=6)
    note = agent.op_split_clip(proj, c["id"], 2.5)
    v = proj["timeline"]["video"]
    assert len(v) == 2
    assert v[0]["dur"] == 2.5 and v[1]["dur"] == 3.5
    assert v[1]["srcIn"] == 2.5
    assert "2.5" in note


def test_split_fora_do_clip_falha(proj, registry):
    c = _add_video(proj, registry, dur=6)
    with pytest.raises(ValueError):
        agent.op_split_clip(proj, c["id"], 0.01)
    with pytest.raises(ValueError):
        agent.op_split_clip(proj, c["id"], 7)


def test_split_audio_preserva_origem(proj, registry):
    c = _add_audio(proj, registry, start=1, dur=8, srcIn=2)
    agent.op_split_clip(proj, c["id"], 3)
    a = proj["timeline"]["audio"]
    assert a[0]["dur"] == 3 and a[1]["dur"] == 5
    assert a[1]["srcIn"] == 5 and a[1]["start"] == 4


def test_move_video_reordena(proj, registry):
    a = _add_video(proj, registry, dur=1)
    b = _add_video(proj, registry, dur=1)
    cc = _add_video(proj, registry, dur=1)
    agent.op_move_clip(proj, cc["id"], {"index": 0})
    assert [x["id"] for x in proj["timeline"]["video"]] == [cc["id"], a["id"], b["id"]]


def test_move_audio_posicao(proj, registry):
    c = _add_audio(proj, registry)
    agent.op_move_clip(proj, c["id"], {"start": 7})
    assert c["start"] == 7


def test_move_sem_parametro_falha(proj, registry):
    c = _add_audio(proj, registry)
    with pytest.raises(ValueError):
        agent.op_move_clip(proj, c["id"], {})


def test_remove_clip(proj, registry):
    c = _add_video(proj, registry)
    note = agent.op_remove_clip(proj, c["id"])
    assert proj["timeline"]["video"] == []
    assert c["id"] in note


def test_duplicate_clip(proj, registry):
    c = _add_video(proj, registry)
    note = agent.op_duplicate_clip(proj, c["id"])
    v = proj["timeline"]["video"]
    assert len(v) == 2 and v[0]["id"] != v[1]["id"]
    assert v[1]["id"] in note


def test_update_clip_whitelist(proj, registry):
    c = _add_video(proj, registry)
    agent.op_update_clip(proj, c["id"], {"volume": 0.5, "muted": True})
    assert c["volume"] == 0.5 and c["muted"] is True
    with pytest.raises(ValueError):
        agent.op_update_clip(proj, c["id"], {"assetId": "a2"})


def test_update_transicao_valida(proj, registry):
    c = _add_video(proj, registry)
    agent.op_update_clip(proj, c["id"], {"transition": {"type": "fade", "dur": 0.8}})
    assert c["transition"] == {"type": "fade", "dur": 0.8}
    with pytest.raises(ValueError):
        agent.op_update_clip(proj, c["id"], {"transition": {"type": "zoom-magico"}})


def test_update_transicao_dur_limitada(proj, registry):
    c = _add_video(proj, registry)
    agent.op_update_clip(proj, c["id"], {"transition": {"type": "dissolve", "dur": 99}})
    assert c["transition"]["dur"] == 4


def test_update_velocidade_limitada(proj, registry):
    c = _add_video(proj, registry)
    agent.op_update_clip(proj, c["id"], {"speed": 99})
    assert c["speed"] == 4
    agent.op_update_clip(proj, c["id"], {"speed": 0.01})
    assert c["speed"] == 0.25


def test_update_filtros_numericos(proj, registry):
    c = _add_video(proj, registry)
    agent.op_update_clip(proj, c["id"], {"filters": {"contrast": 1.2, "curve": 0}})
    assert c["filters"] == {"contrast": 1.2, "curve": 0}


def test_update_texto(proj):
    c = _add_text(proj)
    agent.op_update_clip(proj, c["id"], {"text": "Novo", "y": 0.5, "size": 90})
    assert c["text"] == "Novo" and c["y"] == 0.5 and c["size"] == 90


def test_clip_desconhecido_falha(proj, registry):
    with pytest.raises(ValueError):
        agent.op_remove_clip(proj, "nao-existe")


# ---------------------------------------------------------------------------
# Definições e duração
# ---------------------------------------------------------------------------

def test_settings_valida(proj):
    agent.op_settings(proj, {"aspect": "9:16", "fps": 60, "resolution": "2160"})
    assert proj["settings"] == {"aspect": "9:16", "fps": 60, "resolution": "2160"}
    with pytest.raises(ValueError):
        agent.op_settings(proj, {"aspect": "21:9"})
    with pytest.raises(ValueError):
        agent.op_settings(proj, {"fps": 0})
    with pytest.raises(ValueError):
        agent.op_settings(proj, {"resolution": "999"})


def test_set_duration_encurta(proj, registry):
    _add_video(proj, registry, dur=8)
    _add_text(proj, start=0, dur=8)
    note = agent.op_set_duration(proj, registry, 5)
    assert agent.timeline_duration(proj["timeline"]) == 5
    assert "encurtada" in note


def test_set_duration_alongha_ultimo_clip(proj, registry):
    _add_video(proj, registry, dur=4)
    agent.op_set_duration(proj, registry, 7)
    assert agent.timeline_duration(proj["timeline"]) == 7


def test_set_duration_sem_video_falha(proj, registry):
    with pytest.raises(ValueError):
        agent.op_set_duration(proj, registry, 5)


# ---------------------------------------------------------------------------
# Histórico undo/redo (operações reversíveis)
# ---------------------------------------------------------------------------

def test_commit_undo_redo(proj, registry, monkeypatch):
    monkeypatch.setattr(agent, "SESSION", {"project": proj, "past": [], "future": []})
    agent.commit(lambda p: agent.op_add_clip(p, registry, {"kind": "video", "assetId": "a1"}))
    assert len(agent.SESSION["project"]["timeline"]["video"]) == 1
    assert agent.can_undo() == 1 and agent.can_redo() == 0
    assert agent.undo()
    assert agent.SESSION["project"]["timeline"]["video"] == []
    assert agent.can_redo() == 1
    assert agent.redo()
    assert len(agent.SESSION["project"]["timeline"]["video"]) == 1


def test_commit_com_erro_nao_suja_historico(proj, registry, monkeypatch):
    monkeypatch.setattr(agent, "SESSION", {"project": proj, "past": [], "future": []})
    with pytest.raises(ValueError):
        agent.commit(lambda p: agent.op_add_clip(p, registry, {"kind": "video", "assetId": "zz"}))
    assert agent.can_undo() == 0


def test_undo_sem_historico_devolve_false(monkeypatch):
    monkeypatch.setattr(agent, "SESSION", {"project": {"x": 1}, "past": [], "future": []})
    assert agent.undo() is False
    assert agent.redo() is False


# ---------------------------------------------------------------------------
# Pré-visualização determinística
# ---------------------------------------------------------------------------

def test_preview_deterministico(proj, registry):
    _add_video(proj, registry, dur=5)
    p1 = agent.preview_state(proj, registry)
    p2 = agent.preview_state(proj, registry)
    assert p1 == p2
    assert p1["fps"] == 30
    assert p1["frames"] == 150
    assert p1["size"] == [1920, 1080]
    assert p1["clips"][0]["hasVideo"] and p1["clips"][0]["hasAudio"]


def test_preview_marca_midia_em_falta(proj, registry):
    _add_video(proj, registry, dur=5)
    reg2 = dict(registry)
    del reg2["a1"]["file"]  # simular ficheiro desaparecido
    p = agent.preview_state(proj, reg2)
    assert p["clips"][0]["mediaReady"] is False
    assert "em falta" in p["clips"][0]["error"]


# ---------------------------------------------------------------------------
# Tipografia Apple / Liquid Glass, títulos animados e typewriter
# ---------------------------------------------------------------------------


def test_presets_apple_e_liquid_glass():
    for k in ("apple", "liquid-glass", "apple-rounded", "apple-serif"):
        assert k in agent.SUB_PRESETS
    assert agent.SUB_PRESETS["liquid-glass"]["glass"] is True
    assert agent.SUB_PRESETS["apple"]["font"] == "SF Pro Display"
    assert "SF Pro Rounded" in agent.FONTS_APPLE
    assert set(agent.TITLE_PRESETS) >= {"apple-title", "liquid-glass", "lower-third", "capa"}


def test_op_title_adiciona_clip_animado(proj):
    note = agent.op_title(proj, "VibeCut", preset="apple-title", start=1.0, dur=3.0)
    c = proj["timeline"]["text"][-1]
    assert "título" in note
    assert c["text"] == "VibeCut" and c["start"] == 1.0 and c["dur"] == 3.0
    assert c["font"] == "SF Pro Display" and c["animIn"] == "pop"


def test_op_title_liquid_glass_tem_vidro(proj):
    agent.op_title(proj, "Glass", preset="liquid-glass")
    c = proj["timeline"]["text"][-1]
    assert c["glass"] is True and c["bg"] is True and c["bgRadius"] >= 12


def test_op_title_validacoes(proj):
    with pytest.raises(ValueError):
        agent.op_title(proj, "x", preset="nao-existe")
    with pytest.raises(ValueError):
        agent.op_title(proj, "   ")


def test_op_title_sem_start_comeca_no_fim_da_timeline(proj, registry):
    _add_video(proj, registry, dur=6.0)
    agent.op_title(proj, "fim")
    assert proj["timeline"]["text"][-1]["start"] == pytest.approx(6.0)


def test_typewriter_animacao_aceita(proj):
    c = _add_text(proj, animIn="typewriter", fadeIn=1.0)
    assert c["animIn"] == "typewriter"


def test_batch_com_titles(proj, registry):
    notes = agent.op_batch(proj, registry, [
        {"action": "titles", "text": "Abertura", "preset": "apple-title", "dur": 2.5},
        {"action": "subtitles", "segments": [{"start": 0, "end": 1, "text": "oi"}],
         "preset": "liquid-glass"},
    ])
    assert len(notes) == 2
    assert proj["timeline"]["text"][-1]["text"] == "oi"
    assert proj["timeline"]["text"][0]["glass"] is False  # título apple-title


def test_state_estruturado_inclui_glass(proj, registry):
    _add_video(proj, registry, dur=4.0)
    agent.op_title(proj, "T", preset="liquid-glass")
    st = agent.structured_state(proj, registry)
    style = st["tracks"][2]["clips"][0]["style"]
    assert style["glass"] is True and style["bgRadius"] >= 12


# ---------------------------------------------------------------------------
# Sobreposições (overlay V2), ducking e legendas SRT/VTT
# ---------------------------------------------------------------------------

def test_overlay_defaults_e_estado(proj, registry):
    _add_video(proj, registry, dur=5.0)
    note = agent.op_add_clip(proj, registry, {"kind": "overlay", "assetId": "a1"})
    c = proj["timeline"]["overlay"][-1]
    assert c["muted"] is True and c["scale"] == 0.3 and c["x"] == 0.7
    assert c["chroma"] is None
    st = agent.structured_state(proj, registry)
    ov = next(t for t in st["tracks"] if t["name"] == "overlay")["clips"][0]
    assert ov["track"] == "overlay" and ov["hasVideo"] is True
    assert ov["position"] == {"x": 0.7, "y": 0.7} and ov["scale"] == 0.3
    assert "chroma key" not in note


def test_overlay_chroma_e_validacoes(proj, registry):
    _add_video(proj, registry, dur=5.0)
    agent.op_add_clip(proj, registry, {
        "kind": "overlay", "assetId": "a1", "chroma": {"color": "#00b140", "similarity": 0.25}})
    c = proj["timeline"]["overlay"][-1]
    assert c["chroma"]["color"] == "#00b140" and c["chroma"]["similarity"] == 0.25
    import pytest
    with pytest.raises(ValueError):
        agent.op_add_clip(proj, registry, {"kind": "overlay", "assetId": "a2"})  # áudio
    with pytest.raises(ValueError):
        agent.op_add_clip(proj, registry, {"kind": "overlay", "assetId": "a1",
                                           "chroma": "verde"})
    # update de overlay aceita campos O_PATCH
    agent.op_update_clip(proj, c["id"], {"scale": 0.5, "y": 0.2})
    assert c["scale"] == 0.5 and c["y"] == 0.2


def test_ducking_liga_desliga(proj, registry):
    _add_video(proj, registry, dur=5.0)
    _add_audio(proj, registry, dur=5.0)
    note = agent.op_ducking(proj, True)
    assert all(c.get("duck") is True for c in proj["timeline"]["audio"])
    assert "ativado" in note
    agent.op_ducking(proj, False)
    assert all(c.get("duck") is False for c in proj["timeline"]["audio"])
    import pytest
    vazio = agent.default_project("v")
    with pytest.raises(ValueError):
        agent.op_ducking(vazio, True)


def test_srt_vtt_roundtrip(proj):
    agent.op_add_clip(proj, {"a1": {}, "a2": {}}, {"kind": "text", "text": "Olá mundo",
                                                   "start": 0.0, "dur": 1.5})
    agent.op_add_clip(proj, {"a1": {}, "a2": {}}, {"kind": "text", "text": "Segunda linha",
                                                   "start": 2.0, "dur": 1.75})
    tl = proj["timeline"]
    srt = agent.to_srt(tl)
    assert "00:00:00,000 --> 00:00:01,500" in srt
    assert "Olá mundo" in srt
    segs = agent.parse_srt(srt)
    assert [(round(s["start"], 3), round(s["end"], 3), s["text"]) for s in segs] == \
        [(0.0, 1.5, "Olá mundo"), (2.0, 3.75, "Segunda linha")]
    vtt = agent.to_vtt(tl)
    assert vtt.startswith("WEBVTT")
    assert "00:00:02.000 --> 00:00:03.750" in vtt
    segs2 = agent.parse_srt(vtt)
    assert segs2[0]["text"] == "Olá mundo" and round(segs2[1]["end"], 3) == 3.75


def test_parse_srt_vazio(proj):
    assert agent.parse_srt("") == []
    assert agent.parse_srt("texto sem timecodes") == []


def test_update_beauty(proj, registry):
    """Beleza fase 1: patch com valores 0..100, clamp e estado estruturado."""
    c = _add_video(proj, registry)
    agent.op_update_clip(proj, c["id"], {"beauty": {"retouch": 60, "glow": 30,
                                                    "sharpen": 40, "brightness": 60,
                                                    "contrast": 55, "warmth": 70}})
    assert c["beauty"]["retouch"] == 60 and c["beauty"]["warmth"] == 70
    agent.op_update_clip(proj, c["id"], {"beauty": {"retouch": 500}})
    assert c["beauty"]["retouch"] == 100
    with pytest.raises(ValueError):
        agent.op_update_clip(proj, c["id"], {"beauty": "forte"})
    st = agent.structured_state(proj, registry)
    tracks = {t["name"]: t["clips"] for t in st["tracks"]}
    assert tracks["video"][0]["beauty"]["retouch"] == 100
