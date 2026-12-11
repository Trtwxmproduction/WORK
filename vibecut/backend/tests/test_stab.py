"""VibeCut — testes da estabilização de vídeo (vidstab 2-passes)."""
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.core.paths import MEDIA_DIR, RENDER_DIR, load_registry, save_registry  # noqa: E402
from app.core.stabilize import SMOOTHING, ZOOM, analyze, stab_filter, trf_path  # noqa: E402
from app.core.ffmpeg_render import build_command  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app)

SHAKY = Path("/tmp/stab_shaky.mp4")


# ------------------------------------------------------------------ utilidades
def make_shaky_video() -> Path:
    """Vídeo tremido sintético: testsrc2 recortado com oscilação sinusoidal."""
    if SHAKY.exists():
        return SHAKY
    cmd = ["ffmpeg", "-y", "-v", "error",
           "-f", "lavfi", "-i", "testsrc2=size=680x400:rate=25:duration=2",
           "-vf", "crop=w=iw-40:h=ih-40:"
                  "x='20+15*sin(2*PI*t*3)':y='20+15*cos(2*PI*t*2)'",
           "-pix_fmt", "yuv420p", str(SHAKY)]
    subprocess.run(cmd, check=True, timeout=60)
    return SHAKY


def _vclip(dur=2.0, **kw):
    c = {"id": "c0", "kind": "video", "assetId": "aa", "dur": dur,
         "srcIn": 0, "speed": 1, "volume": 1, "muted": False,
         "fadeIn": 0, "fadeOut": 0, "fit": "cover",
         "transition": {"type": "none", "dur": 0}}
    c.update(kw)
    return c


# ------------------------------------------------------------------ unitários
def test_stab_filter_forcas():
    trf = trf_path("aa")
    trf.parent.mkdir(exist_ok=True)
    trf.write_bytes(b"x")  # trf falso só para o unit test
    c = _vclip(stab="baixa")
    f = stab_filter(c)
    assert f.startswith("vidstabtransform=")
    assert f"smoothing={SMOOTHING['baixa']}" in f
    assert f"zoom={ZOOM['baixa']}" in f
    assert "unsharp" not in f  # baixa não compensa nitidez
    c = _vclip(stab="alta")
    f = stab_filter(c)
    assert f"smoothing={SMOOTHING['alta']}" in f
    assert "unsharp" in f
    c = _vclip(stab="media")
    f = stab_filter(c)
    assert f"smoothing={SMOOTHING['media']}" in f
    assert "unsharp" in f


def test_stab_filter_sem_stab_vazio():
    trf_path("aa").write_bytes(b"x")
    assert stab_filter(_vclip()) == ""
    assert stab_filter(_vclip(stab=None)) == ""


def test_stab_filter_sem_trf_vazio():
    # clip pede stab mas o asset ainda não foi analisado
    trf_path("zzz").unlink(missing_ok=True)
    assert stab_filter(_vclip(assetId="zzz", stab="media")) == ""


def test_stab_filter_imagem_vazio():
    trf_path("aa").write_bytes(b"x")
    assert stab_filter(_vclip(_type="image", stab="alta")) == ""


def test_stab_filter_escapa_dois_pontos(tmp_path):
    trf = trf_path("aa")
    trf.write_bytes(b"x")
    f = stab_filter(_vclip(stab="media"))
    assert "vidstabtransform=input=" in f
    # o caminho absoluto contém ":" → tem de estar escapado
    p = str(trf)
    if ":" in p:
        assert p.replace(":", "\\:") in f


# ------------------------------------------------------------------ endpoint
def test_stab_endpoint_analisa_e_regista():
    src = make_shaky_video()
    with open(src, "rb") as f:
        r = client.post("/api/media", files={"file": ("shaky.mp4", f, "video/mp4")})
    assert r.status_code == 200
    aid = r.json()["id"]
    try:
        r = client.post(f"/api/media/{aid}/stab", json={"strength": "media"})
        assert r.status_code == 200, r.text
        assert r.json()["enabled"] is True
        # trf existe e registry atualizado
        assert trf_path(aid).exists()
        a = load_registry()[aid]
        assert a["stabFile"] == trf_path(aid).name
        # desativar limpa
        r = client.post(f"/api/media/{aid}/stab", json={"off": True})
        assert r.status_code == 200
        assert not trf_path(aid).exists()
        assert "stabFile" not in load_registry()[aid]
    finally:
        client.delete(f"/api/media/{aid}")


def test_stab_endpoint_validacoes():
    with open(make_shaky_video(), "rb") as f:
        r = client.post("/api/media", files={"file": ("shaky2.mp4", f, "video/mp4")})
    assert r.status_code == 200
    aid = r.json()["id"]
    try:
        r = client.post(f"/api/media/{aid}/stab", json={"strength": "extrema"})
        assert r.status_code == 400
        r = client.post("/api/media/naoexiste/stab", json={"strength": "media"})
        assert r.status_code == 404
    finally:
        client.delete(f"/api/media/{aid}")


# ------------------------------------------------------- integração no render
def test_build_command_inclui_vidstabtransform():
    aid = "stabrender1"
    shutil.copy(make_shaky_video(), MEDIA_DIR / "stab_shaky.mp4")
    reg = load_registry()
    reg[aid] = {"id": aid, "name": "shaky.mp4", "type": "video",
                "file": "stab_shaky.mp4", "url": "/media/files/stab_shaky.mp4",
                "thumb": "", "duration": 2, "width": 640, "height": 360,
                "hasVideo": True, "hasAudio": False, "stabFile": f"{aid}_stab.trf"}
    save_registry(reg)
    trf_path(aid).write_bytes(b"x")
    try:
        c = _vclip(assetId=aid, stab="media")
        c["srcPath"] = str(MEDIA_DIR / "stab_shaky.mp4")
        c["hasAudio"] = False
        c["_type"] = "video"
        tl = {"aspect": "16:9", "fps": 25, "video": [c], "audio": [], "text": []}
        cmd = " ".join(build_command(tl, {"resolution": "720"}, RENDER_DIR / "t.mp4"))
        assert "vidstabtransform" in cmd
        assert "crop=black" in cmd
        assert "unsharp" in cmd
    finally:
        reg = load_registry()
        reg.pop(aid, None)
        save_registry(reg)


def test_render_real_com_stab_concluido():
    """E2E: render completo de um clip estabilizado → MP4 válido."""
    aid = "stabrender2"
    shutil.copy(make_shaky_video(), MEDIA_DIR / "stab_shaky.mp4")
    reg = load_registry()
    reg[aid] = {"id": aid, "name": "shaky.mp4", "type": "video",
                "file": "stab_shaky.mp4", "url": "/media/files/stab_shaky.mp4",
                "thumb": "", "duration": 2, "width": 640, "height": 360,
                "hasVideo": True, "hasAudio": False}
    save_registry(reg)
    # análise vidstab REAL (pass 1) — o pass 2 exige um .trf válido
    analyze(MEDIA_DIR / "stab_shaky.mp4", aid, "media", timeout=120)
    try:
        tl = {"aspect": "16:9", "fps": 25,
              "video": [_vclip(assetId=aid, stab="media")],
              "audio": [], "text": []}
        r = client.post("/api/render", json={"timeline": tl, "settings": {"resolution": "720"}})
        assert r.status_code == 200, r.text
        job = r.json()["jobId"]
        st = {}
        for _ in range(120):
            st = client.get(f"/api/render/{job}").json()
            if st.get("status") in ("concluido", "erro"):
                break
            time.sleep(0.5)
        assert st["status"] == "concluido", st
        assert st["filesize"] > 10000
        # MP4 descarregável e com header ftyp
        dl = client.get(st["url"])
        assert dl.status_code == 200
        assert dl.content[4:8] == b"ftyp"
    finally:
        reg = load_registry()
        reg.pop(aid, None)
        save_registry(reg)
