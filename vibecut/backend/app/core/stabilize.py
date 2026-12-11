"""VibeCut — estabilização de vídeo (vidstab 2-passes).

Pass 1 (análise): vidstabdetect corre UMA vez por asset e guarda as
transformações num ficheiro .trf (media/{aid}_stab.trf).
Pass 2 (render): build_command insere vidstabtransform nos clips que têm
`stab` ativado e o .trf do asset disponível. Originais nunca alterados.
"""
import subprocess
from pathlib import Path

from .paths import MEDIA_DIR

FFMPEG = "ffmpeg"

# força da análise (shakiness do vidstabdetect, 1..10)
SHAKINESS = {"baixa": 3, "media": 5, "alta": 8}

# força da correção → smoothing (frames de suavização) + zoom (esconde bordas)
SMOOTHING = {"baixa": 15, "media": 35, "alta": 60}
ZOOM = {"baixa": 0, "media": 5, "alta": 10}


def trf_path(aid: str) -> Path:
    return MEDIA_DIR / f"{aid}_stab.trf"


def analyze(src_path: Path, aid: str, strength: str = "media",
            timeout: int = 900) -> dict:
    """Pass 1: deteta os movimentos da câmara. Lento (corre ao ritmo do vídeo)."""
    out = trf_path(aid)
    if out.exists():
        out.unlink()
    shak = SHAKINESS.get(strength, 5)
    cmd = [FFMPEG, "-y", "-v", "warning", "-i", str(src_path),
           "-vf", f"scale=640:-2,vidstabdetect=shakiness={shak}:accuracy=12:"
                  f"result={out}",
           "-f", "null", "-"]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if not out.exists():
        raise RuntimeError(p.stderr[-400:] or "vidstabdetect não produziu resultados")
    return {"file": out.name, "strength": strength}


def stab_filter(c: dict) -> str:
    """Pass 2: string do filtro para o clip (ou '' quando não aplicável)."""
    aid = c.get("assetId", "")
    strength = c.get("stab") or "media"
    trf = trf_path(aid)
    if not (c.get("stab") and trf.exists()):
        return ""
    if c.get("_type") == "image":  # imagens nunca estabilizam
        return ""
    sm = SMOOTHING.get(strength, 35)
    zm = ZOOM.get(strength, 5)
    inp = str(trf).replace("\\", "/").replace(":", "\\:")
    f = (f"vidstabtransform=input={inp}:smoothing={sm}:optalgo=avg:"
         f"zoom={zm}:crop=black:interpol=bicubic")
    if strength != "baixa":
        # vidstab suaviza e perde um pouco de nitidez — compensar
        f += ",unsharp=5:5:0.6:5:5:0.0"
    return f
