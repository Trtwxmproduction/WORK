"""VibeCut AI (Fase 5) — testes do assistente de edição.

Motor local de comandos, operações, análise de silêncio/cenas e, quando
disponível, transcrição (whisper) e tradução (argos).
"""
import subprocess
from pathlib import Path

import pytest

from app.core.ai_edit import (apply_operations, op_auto_subtitles, op_add_music,
                              op_apply_filters, op_remove_silences,
                              op_set_transitions, op_speed, op_trim_to,
                              op_translate, parse_command)
from app.core.analyze import detect_silences, detect_scenes

HAS_FFMPEG = subprocess.run(["ffmpeg", "-version"], capture_output=True).returncode == 0


def _tl():
    return {"fps": 30, "aspect": "16:9",
            "video": [
                {"id": "v1", "kind": "video", "assetId": "a", "dur": 5.0, "srcIn": 0,
                 "speed": 1, "volume": 1, "muted": False, "fadeIn": 0, "fadeOut": 0,
                 "fit": "cover", "transition": {"type": "none", "dur": 0}},
                {"id": "v2", "kind": "video", "assetId": "b", "dur": 3.0, "srcIn": 0,
                 "speed": 1, "volume": 1, "muted": False, "fadeIn": 0, "fadeOut": 0,
                 "fit": "cover", "transition": {"type": "none", "dur": 0}}],
            "audio": [], "text": []}


# ----------------------------------------------------------------- parser
def test_parser_silencios():
    ops = parse_command("remove os silêncios do vídeo")
    assert {"op": "remove_silences"} in ops


def test_parser_legendas_estilo():
    ops = parse_command("adiciona legendas animadas estilo tiktok")
    assert op_auto_subtitles("tiktok") in ops


def test_parser_traducao():
    ops = parse_command("traduz as legendas para holandês")
    assert op_translate("nl") in ops
    ops = parse_command("traduz as legendas")
    assert op_translate("en") in ops  # omissão: inglês


def test_parser_transicoes():
    ops = parse_command("põe transições cinematográficas")
    assert op_set_transitions("fadegrays", 0.6) in ops


def test_parser_filtros():
    assert op_apply_filters({"curve": "curvaS", "contrast": 1.08, "saturation": 0.95}) \
        in parse_command("mete filtro de cinema")
    assert op_apply_filters({"saturation": 0, "contrast": 1.15}) \
        in parse_command("fica a preto e branco")


def test_parser_ruido_e_velocidade_e_trim():
    ops = parse_command("remove ruído e acelera 2x para um anúncio de 30 segundos")
    assert op_apply_filters({"vDenoise": 0.5}) in ops
    assert {"op": "audio_denoise"} in ops
    assert op_speed(2.0) in ops
    assert op_trim_to(30.0) in ops


def test_parser_sem_comando():
    assert parse_command("olá bom dia") == []


# ------------------------------------------------------- apply_operations
def test_apply_transicoes_e_filtros():
    tl, changes = apply_operations(_tl(), [
        op_set_transitions("fade", 0.5), op_apply_filters({"curve": "curvaS"})])
    assert tl["video"][0]["transition"] == {"type": "fade", "dur": 0.5}
    assert tl["video"][1]["transition"]["type"] == "none"  # último clip sem transição
    assert tl["video"][0]["filters"] == {"curve": "curvaS"}
    assert any("Transição" in c for c in changes)


def test_apply_remove_silencios():
    tl = _tl()
    ops = [op_remove_silences([{"start": 1.0, "end": 3.0}])]
    new, changes = apply_operations(tl, ops)
    # clip v1 (0..5) perde 1..3 → cabeça 1s + cauda 2s
    durs = [c["dur"] for c in new["video"]]
    assert durs == [1.0, 2.0, 3.0]
    assert new["video"][0]["srcIn"] == 0
    assert new["video"][1]["srcIn"] == 3.0
    assert any("silêncio" in c.lower() for c in changes)


def test_apply_sem_destruir_original():
    tl = _tl()
    original_dur = tl["video"][0]["dur"]
    apply_operations(tl, [op_set_transitions("fade", 1.0)])
    assert tl["video"][0]["dur"] == original_dur      # original intacto
    assert tl["video"][0]["transition"]["type"] == "none"


def test_apply_legendas_automaticas():
    tl = _tl()
    ctx = {"segments": [{"start": 0.5, "end": 2.0, "text": "Olá mundo"},
                        {"start": 2.5, "end": 4.0, "text": "Bem-vindos"}],
           "subtitle_style": {"name": "TikTok", "size": 54, "y": 0.82}}
    new, changes = apply_operations(tl, [op_auto_subtitles("tiktok")], ctx)
    assert len(new["text"]) == 2
    assert new["text"][0]["text"] == "Olá mundo"
    assert new["text"][0]["size"] == 54
    assert any("2 legendas" in c for c in changes)


def test_apply_traducao_com_mapa():
    tl = _tl()
    tl["text"] = [{"id": "sub0", "kind": "text", "text": "Olá mundo", "start": 0,
                   "dur": 2, "x": 0.5, "y": 0.85, "size": 46, "color": "#fff",
                   "bg": True, "bgColor": "#000", "bgAlpha": 0.5, "bold": True,
                   "italic": False, "font": "Montserrat"}]
    ctx = {"translations": {"nl": {"Olá mundo": "Hallo wereld"}}}
    new, _ = apply_operations(tl, [op_translate("nl")], ctx)
    assert new["text"][0]["text"] == "Hallo wereld"


def test_apply_music_sem_asset():
    tl, changes = apply_operations(_tl(), [op_add_music()], {})
    assert tl["audio"] == []
    assert any("biblioteca" in c for c in changes)


# ----------------------------------------------- análise (ffmpeg real)
@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg indisponível")
def test_analise_silencio_real(tmp_path):
    # 4s: 1s tom + 2s silêncio + 1s tom
    wav = tmp_path / "aud.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
         "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono:d=2",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
         "-filter_complex", "[0:a][1:a][2:a]concat=n=3:v=0:a=1", str(wav)], check=True)
    ivs = detect_silences(str(wav), db=-40, min_dur=0.5)
    assert len(ivs) >= 1
    assert ivs[0]["start"] >= 0.8 and ivs[0]["end"] <= 3.2


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg indisponível")
def test_analise_cenas_real(tmp_path):
    vid = tmp_path / "scenes.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error",
         "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=15:duration=2",
         "-f", "lavfi", "-i", "smptebars=size=320x240:rate=15:duration=2",
         "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0", str(vid)], check=True)
    scenes = detect_scenes(str(vid), threshold=0.2)
    assert len(scenes) >= 1           # deteta o corte aos ~2s
    assert any(abs(s - 2.0) < 0.5 for s in scenes)


# --------------------------------------- transcrição e tradução (opcionais)
def test_transcribe_smoke():
    pytest.importorskip("faster_whisper")
    from app.core.speech import transcribe
    wav = Path("/tmp/vibecut_tone.wav")
    if not wav.exists():
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
             "sine=frequency=200:duration=1", str(wav)], check=True)
    out = transcribe(str(wav), language="en", model_size="tiny")
    assert isinstance(out.get("segments"), list)   # tom puro → 0 ou mais segmentos


def test_translate_se_pacote():
    pytest.importorskip("argostranslate")
    from app.core.speech import translate_texts
    try:
        out = translate_texts(["Olá mundo"], "pt", "en")
        assert isinstance(out, list) and len(out) == 1 and out[0]
    except LookupError:
        pytest.skip("pacote pt→en não instalado (descarrega na 1ª utilização)")
