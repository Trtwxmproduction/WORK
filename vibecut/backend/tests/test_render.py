"""VibeCut — testes do motor de render (Fase 1).

Executar:  cd vibecut/backend && python -m pytest tests -v
"""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.core.ffmpeg_render import (  # noqa: E402
    _timeline_total, atempo_chain, build_command, esc_drawtext,
    video_layout_starts,
)


# ---------------------------------------------------------------- utilidades
def test_atempo_chain_speed_1_vazio():
    assert atempo_chain(1.0) == ""


def test_atempo_chain_4x():
    assert atempo_chain(4.0) == "atempo=2.0,atempo=2.0000"


def test_atempo_chain_025x():
    assert atempo_chain(0.25) == "atempo=0.5,atempo=0.5000"


def test_atempo_chain_15x():
    assert atempo_chain(1.5) == "atempo=1.5000"


def test_esc_drawtext():
    assert esc_drawtext("a:b") == "a\\:b"
    assert esc_drawtext("50%") == "50\\%"


# ------------------------------------------------------- layout da timeline
def _vclip(i, dur, trans=None, **kw):
    c = {"id": f"c{i}", "kind": "video", "assetId": "a", "dur": dur,
         "srcIn": 0, "speed": 1, "volume": 1, "muted": False,
         "fadeIn": 0, "fadeOut": 0, "fit": "cover",
         "transition": trans or {"type": "none", "dur": 0}}
    c.update(kw)
    return c


def test_layout_sem_transicoes():
    v = [_vclip(0, 4), _vclip(1, 3)]
    assert video_layout_starts(v) == [0.0, 4.0]
    tl = {"video": v, "audio": [], "text": []}
    assert _timeline_total(tl) == pytest.approx(7.0)


def test_layout_com_transicao_fade():
    v = [_vclip(0, 4, {"type": "fade", "dur": 0.5}), _vclip(1, 3)]
    starts = video_layout_starts(v)
    assert starts[0] == 0.0
    assert starts[1] == pytest.approx(3.5)
    assert _timeline_total({"video": v, "audio": [], "text": []}) == pytest.approx(6.5)


def test_total_considera_audio_e_texto():
    tl = {"video": [_vclip(0, 2)],
          "audio": [{"id": "a", "kind": "audio", "assetId": "a", "start": 1,
                     "dur": 5, "srcIn": 0, "speed": 1, "volume": 1,
                     "fadeIn": 0, "fadeOut": 0}],
          "text": []}
    assert _timeline_total(tl) == pytest.approx(6.0)


def test_transicao_duracao_limitada_a_metade():
    v = [_vclip(0, 2, {"type": "fade", "dur": 3}), _vclip(1, 4)]
    starts = video_layout_starts(v)
    assert starts[1] == pytest.approx(1.0)  # min(3, 2/2, 4/2) = 1


# ------------------------------------------------- build_command (sem ffmpeg)
def test_build_command_aceita_frontend_sem_start():
    """Bug #1: timeline tal como o frontend React envia (VClip sem 'start')
    não pode provocar KeyError."""
    tl = {"fps": 30, "aspect": "16:9",
          "video": [
              _vclip(0, 4, {"type": "fade", "dur": 0.5}),
              _vclip(1, 3),
          ],
          "audio": [],
          "text": [{"id": "t", "kind": "text", "text": "Olá mundo", "start": 1,
                    "dur": 2, "x": 0.5, "y": 0.8, "size": 64, "color": "#ffffff",
                    "bg": True, "bgColor": "#0b2a4a", "bgAlpha": 0.6,
                    "bold": True, "italic": False, "font": "Montserrat",
                    "fadeIn": 0.2, "fadeOut": 0.3, "animIn": "slide",
                    "animOut": "fade"}]}
    tl["video"][0]["srcPath"] = "fake_a.mp4"
    tl["video"][1]["srcPath"] = "fake_b.mp4"
    cmd = build_command(tl, {"resolution": "720", "quality": "leve"},
                        Path("/tmp/out.mp4"))
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "drawtext" in graph
    assert "xfade=transition=fade:duration=0.50:offset=3.500" in graph


def test_build_command_sem_faixa_de_audio():
    """Bug #2: vídeo sem faixa de áudio não gera [N:a] (matches no streams)."""
    tl = {"fps": 30, "aspect": "16:9",
          "video": [_vclip(0, 4, hasAudio=False)],
          "audio": [], "text": []}
    tl["video"][0]["srcPath"] = "fake.mp4"
    cmd = build_command(tl, {"resolution": "720"}, Path("/tmp/out.mp4"))
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "[0:a]" not in graph
    assert "amix" not in graph


def test_build_command_com_faixa_de_audio():
    tl = {"fps": 30, "aspect": "16:9",
          "video": [_vclip(0, 4, hasAudio=True)],
          "audio": [], "text": []}
    tl["video"][0]["srcPath"] = "fake.mp4"
    cmd = build_command(tl, {"resolution": "720"}, Path("/tmp/out.mp4"))
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "[0:a]" in graph
    assert "loudnorm" in graph


def test_build_command_texto_multilinha():
    tl = {"fps": 30, "aspect": "16:9",
          "video": [_vclip(0, 4)], "audio": [],
          "text": [{"id": "t", "kind": "text", "text": "linha1\nlinha2",
                    "start": 0, "dur": 4, "x": 0.5, "y": 0.5, "size": 48,
                    "color": "#ffffff", "bg": False, "bold": True,
                    "italic": False, "font": "Montserrat",
                    "fadeIn": 0, "fadeOut": 0, "animIn": "none",
                    "animOut": "none"}]}
    tl["video"][0]["srcPath"] = "fake.mp4"
    cmd = build_command(tl, {"resolution": "720"}, Path("/tmp/out.mp4"))
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert graph.count("drawtext") == 2  # uma por linha


# ----------------------------------------------------------------- API (TestClient)
def test_health_200():
    """Bug #3: /api/health tem de responder antes do mount '/'."""
    from fastapi.testclient import TestClient
    from app.main import app
    client = TestClient(app)
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"ok": True, "app": "VibeCut"}


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg não instalado")
def test_upload_e_ciclo_de_media(tmp_path):
    """Importação real de um vídeo gerado, com ffprobe correto."""
    from fastapi.testclient import TestClient
    from app.main import app
    f = tmp_path / "tiny.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
         "-i", "testsrc2=size=160x120:duration=1",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
         "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
         "-pix_fmt", "yuv420p", str(f)], check=True)
    client = TestClient(app)
    with open(f, "rb") as fh:
        r = client.post("/api/media", files={"file": ("tiny.mp4", fh, "video/mp4")})
    assert r.status_code == 200
    a = r.json()
    assert a["type"] == "video"
    assert a["hasAudio"] is True
    assert a["duration"] == pytest.approx(1.0, abs=0.2)
    # apagar
    r = client.delete(f"/api/media/{a['id']}")
    assert r.json() == {"ok": True}
