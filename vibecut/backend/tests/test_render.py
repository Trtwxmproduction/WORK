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


def test_build_command_retoque_pele():
    """Retoque de pele: cadeia split/boxblur/geq/maskedmerge com labels
    v\u00e1lidos (o split recebe o label completo [vnN]) e a sa\u00edda [vnmN]
    \u00e9 a que alimenta o xfade."""
    tl = {"fps": 30, "aspect": "16:9",
          "video": [
              _vclip(0, 4, {"type": "fade", "dur": 0.5},
                     retouch={"strength": 0.7, "x": 0.5, "y": 0.35, "r": 0.3}),
              _vclip(1, 3),
          ], "audio": [], "text": []}
    tl["video"][0]["srcPath"] = "fake_a.mp4"
    tl["video"][1]["srcPath"] = "fake_b.mp4"
    cmd = build_command(tl, {"resolution": "720"}, Path("/tmp/out.mp4"))
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "[vn0]split=2[rts0][rtb0]" in graph          # split com label completo
    assert "maskedmerge[vnm0]" in graph
    assert "geq=lum='255*0.70*" in graph                # m\u00e1scara com strength
    assert "[vnm0][vn1]xfade" in graph                  # xfade l\u00ea o clip retocado
    # entrada extra lavfi da m\u00e1scara (\u00edndice 1, a seguir ao clip 0)
    assert "color=c=black" in " ".join(cmd)


def test_transicoes_expandidas_aceites():
    """As novas transições (ex.: zoomin, fadewhite, horzclose) são aceites
    e produzem xfade com offset correto."""
    for ttype in ("zoomin", "fadewhite", "horzclose", "diagbr", "revealleft"):
        v = [_vclip(0, 4, {"type": ttype, "dur": 0.5}), _vclip(1, 3)]
        tl = {"fps": 30, "aspect": "16:9", "video": v, "audio": [], "text": []}
        tl["video"][0]["srcPath"] = "fake_a.mp4"
        tl["video"][1]["srcPath"] = "fake_b.mp4"
        cmd = build_command(tl, {"resolution": "720"}, Path("/tmp/out.mp4"))
        graph = cmd[cmd.index("-filter_complex") + 1]
        assert f"xfade=transition={ttype}:duration=0.50:offset=3.500" in graph


def test_preset_moda_beauty_exporta():
    """Filtros manuais dos presets de moda/beleza (brilho aditivo) chegam ao eq."""
    tl = {"fps": 30, "aspect": "16:9",
          "video": [_vclip(0, 4, filters={"brightness": 0.05, "contrast": 1.05,
                                          "saturation": 1.08, "sepia": 0.06})],
          "audio": [], "text": []}
    tl["video"][0]["srcPath"] = "fake_a.mp4"
    cmd = build_command(tl, {"resolution": "720"}, Path("/tmp/out.mp4"))
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "eq=brightness=0.050:contrast=1.050:saturation=1.080" in graph
    assert "colorchannelmixer=" in graph  # sepia


def test_cor_curvas_temperatura_ruido():
    """Fase 5: curvas, temperatura, tint, balanço de brancos auto e
    remoção de ruído (vídeo hqdn3d + áudio afftdn) no comando FFmpeg."""
    tl = {"fps": 30, "aspect": "16:9",
          "video": [_vclip(0, 4, filters={"vDenoise": 0.5, "autoWB": 1,
                                           "temperature": 30, "tint": -20,
                                           "curve": "curvaS", "shadows": 20,
                                           "mids": 0, "highlights": -15})],
          "audio": [], "text": []}
    tl["video"][0]["srcPath"] = "fake_a.mp4"
    cmd = build_command(tl, {"resolution": "720"}, Path("/tmp/out.mp4"))
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "hqdn3d=2.00:1.50:3.00:2.25" in graph
    assert "grayworld" in graph
    assert "colortemperature=temperature=7100" in graph
    assert "colorbalance=gm=0.100" in graph
    assert "curves=master=" in graph
    # sliders fundidos com o preset curvaS (0.25 → 0.25+20/100*0.12=0.27)
    assert "0.25/0.27" in graph
    assert "0.75/0.73" in graph


def test_audio_denoise_afftdn():
    tl = {"fps": 30, "aspect": "16:9",
          "video": [_vclip(0, 4, denoise=True)], "audio": [], "text": []}
    tl["video"][0]["srcPath"] = "fake_a.mp4"
    cmd = build_command(tl, {"resolution": "720"}, Path("/tmp/out.mp4"))
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "afftdn=nr=12:nf=-25" in graph


def test_curva_sem_filtros_nao_emite_curves():
    tl = {"fps": 30, "aspect": "16:9", "video": [_vclip(0, 4)],
          "audio": [], "text": []}
    tl["video"][0]["srcPath"] = "fake_a.mp4"
    cmd = build_command(tl, {"resolution": "720"}, Path("/tmp/out.mp4"))
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "curves=" not in graph
    assert "grayworld" not in graph


def test_build_command_retoque_zero_ignorado():
    """Retoque com strength 0 n\u00e3o adiciona filtros nem entradas extra."""
    tl = {"fps": 30, "aspect": "16:9",
          "video": [_vclip(0, 4, retouch={"strength": 0, "x": 0.5, "y": 0.35, "r": 0.3}),
                    _vclip(1, 3)], "audio": [], "text": []}
    tl["video"][0]["srcPath"] = "fake_a.mp4"
    tl["video"][1]["srcPath"] = "fake_b.mp4"
    cmd = build_command(tl, {"resolution": "720"}, Path("/tmp/out.mp4"))
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "maskedmerge" not in graph
    assert "color=c=black" not in " ".join(cmd)


def test_reverse_video_e_audio():
    """Reverso: reverse no vídeo + areverse no áudio, na direção certa."""
    tl = {"fps": 30, "aspect": "16:9",
          "video": [_vclip(0, 4, reverse=True, hasAudio=True, fadeIn=0.5)], "audio": [], "text": []}
    tl["video"][0]["srcPath"] = "fake.mp4"
    cmd = build_command(tl, {"resolution": "720"}, Path("/tmp/out.mp4"))
    graph = cmd[cmd.index("-filter_complex") + 1]
    # o reverse tem de vir ANTES dos fades (fade-in respeita a direção final)
    assert ",reverse" in graph
    assert graph.index(",reverse") < graph.index("fade=t=in")
    assert ",areverse" in graph


def test_reverse_false_nao_emite():
    tl = {"fps": 30, "aspect": "16:9", "video": [_vclip(0, 4)],
          "audio": [], "text": []}
    tl["video"][0]["srcPath"] = "fake.mp4"
    cmd = build_command(tl, {"resolution": "720"}, Path("/tmp/out.mp4"))
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "reverse" not in graph


def test_8k_target_size():
    from app.core.ffmpeg_render import target_size
    assert target_size("16:9", "4320") == (7680, 4320)
    assert target_size("9:16", "4320") == (4320, 7680)
    assert target_size("1:1", "4320") == (4320, 4320)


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


def test_build_command_beauty_fase1():
    """Beleza (appearance fase 1): pele com máscara YCbCr (geq+maskedmerge),
    glow (blend screen), calor (colortemperature), brilho/contraste (eq)
    e unsharp — mesma família de parâmetros 0..100 da preview WebGL."""
    tl = {"fps": 30, "aspect": "16:9",
          "video": [_vclip(0, 4), _vclip(1, 3)], "audio": [], "text": []}
    tl["video"][0]["srcPath"] = "fake_a.mp4"
    tl["video"][1]["srcPath"] = "fake_b.mp4"
    tl["video"][0]["beauty"] = {"retouch": 60, "glow": 30, "sharpen": 40,
                                "brightness": 60, "contrast": 55, "warmth": 70}
    cmd = build_command(tl, {"resolution": "720"}, Path("/tmp/out.mp4"))
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "maskedmerge[vnb0]" in graph
    assert "extractplanes=g[bmg0]" in graph
    assert "blend=all_mode=screen:all_opacity=0.075" in graph
    assert "colortemperature=temperature=7900" in graph
    assert "brightness=0.060" in graph
    assert "contrast=1.030" in graph
    assert "unsharp=5:5:0.80" in graph
    assert "[vnb0]" in graph


# ---------------------------------------------------- templates editoriais 9:16
def _build_fc(tl, out="/tmp/x.mp4"):
    """Constrói o comando e devolve a parte do filter_complex (sem ffmpeg)."""
    cmd = build_command(tl, {"res": "720p", "fps": 30}, Path(out))
    i = cmd.index("-filter_complex")
    return cmd[i + 1]


def test_texto_vertical_e_fades_no_export():
    tl = {
        "fps": 30, "aspect": "9:16",
        "video": [{"id": "v1", "kind": "video", "assetId": "a", "dur": 4, "srcIn": 0,
                   "speed": 1, "volume": 1, "muted": False, "fadeIn": 0, "fadeOut": 0,
                   "fit": "cover", "transition": {"type": "none", "dur": 0}, "srcPath": "fake.mp4"}],
        "audio": [], "overlay": [],
        "text": [{"id": "t1", "kind": "text", "text": "MODERN FEMININITY",
                  "start": 0.5, "dur": 3, "x": 0.06, "y": 0.5, "size": 34,
                  "color": "#ffffff", "bg": False, "bgColor": "#000000", "bgAlpha": 0.4,
                  "bold": False, "italic": False, "font": "Bebas Neue",
                  "fadeIn": 0.6, "fadeOut": 0.5, "animIn": "fade", "animOut": "fade",
                  "vertical": True}],
    }
    fc = _build_fc(tl)
    assert "MODERN" not in fc.replace("\\n", "")
    for ch in "MODERNFEMINITY":
        assert ch in fc
    assert "alpha=" in fc


def test_grafico_moldura_e_linha_no_export():
    tl = {
        "fps": 30, "aspect": "9:16",
        "video": [{"id": "v1", "kind": "video", "assetId": "a", "dur": 4, "srcIn": 0,
                   "speed": 1, "volume": 1, "muted": False, "fadeIn": 0, "fadeOut": 0,
                   "fit": "cover", "transition": {"type": "none", "dur": 0}, "srcPath": "fake.mp4"}],
        "audio": [], "overlay": [],
        "text": [
            {"id": "t1", "kind": "text", "text": "", "start": 0, "dur": 3,
             "x": 0.5, "y": 0.5, "size": 40, "color": "#bfe3ff", "bg": False,
             "bgColor": "#000000", "bgAlpha": 0.4, "bold": False, "italic": False,
             "font": "Bebas Neue", "fadeIn": 0, "fadeOut": 0, "animIn": "fade",
             "animOut": "fade", "graphic": "frame"},
            {"id": "t2", "kind": "text", "text": "", "start": 1, "dur": 2,
             "x": 0.5, "y": 0.56, "size": 40, "color": "#bfe3ff", "bg": False,
             "bgColor": "#000000", "bgAlpha": 0.4, "bold": False, "italic": False,
             "font": "Bebas Neue", "fadeIn": 0, "fadeOut": 0, "animIn": "fade",
             "animOut": "fade", "graphic": "line"},
        ],
    }
    fc = _build_fc(tl)
    assert fc.count("drawbox") == 2
    assert "bfe3ff" in fc or hex_color("#bfe3ff") in fc


def test_typewriter_e_tracking_no_export():
    tl = {
        "fps": 30, "aspect": "9:16",
        "video": [{"id": "v1", "kind": "video", "assetId": "a", "dur": 4, "srcIn": 0,
                   "speed": 1, "volume": 1, "muted": False, "fadeIn": 0, "fadeOut": 0,
                   "fit": "cover", "transition": {"type": "none", "dur": 0}, "srcPath": "fake.mp4"}],
        "audio": [], "overlay": [],
        "text": [{"id": "t1", "kind": "text", "text": "MOVE", "start": 0, "dur": 2,
                  "x": 0.5, "y": 0.4, "size": 90, "color": "#ffffff", "bg": False,
                  "bgColor": "#000000", "bgAlpha": 0.4, "bold": True, "italic": False,
                  "font": "Bebas Neue", "fadeIn": 0.8, "fadeOut": 0.4,
                  "animIn": "letters", "animOut": "fade", "tracking": 0.05}],
    }
    fc = _build_fc(tl)
    assert "M\\u2009O\\u2009V\\u2009E".replace("\\u2009", "\u2009") in fc or "MOVE" in fc
