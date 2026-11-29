"""VibeCut — API de mídia: importar, listar, apagar e gerar miniaturas."""
import json
import uuid
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

from ..core.paths import MEDIA_DIR, load_registry, save_registry
from ..core.stabilize import analyze as stab_analyze, trf_path

router = APIRouter()


def _ffprobe(path: Path) -> dict:
    """Duração/largura/altura via ffprobe. Nunca falha (devolve defaults)."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json",
             "-show_format", "-show_streams", str(path)],
            capture_output=True, text=True, timeout=30,
        ).stdout
        data = json.loads(out or "{}")
        dur = float(data.get("format", {}).get("duration") or 0)
        w = h = 0
        has_v = has_a = False
        for s in data.get("streams", []):
            if s.get("codec_type") == "video" and not has_v and s.get("width"):
                w, h = int(s["width"]), int(s["height"])
                has_v = True
            elif s.get("codec_type") == "audio":
                has_a = True
        return {"duration": round(dur, 3), "width": w, "height": h,
                "hasVideo": has_v, "hasAudio": has_a}
    except Exception:
        return {"duration": 0, "width": 0, "height": 0, "hasVideo": False, "hasAudio": False}


import subprocess  # noqa: E402


def detect_type(name: str, has_v: bool, has_a: bool) -> str:
    ext = Path(name).suffix.lower()
    if ext in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"):
        return "image"
    if ext in (".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"):
        return "audio"
    if has_v:
        return "video"
    if has_a:
        return "audio"
    return "video"


def make_thumb(path: Path, kind: str, out: Path) -> bool:
    try:
        if kind == "image":
            return True  # o próprio ficheiro serve de miniatura
        subprocess.run(
            ["ffmpeg", "-y", "-v", "quiet", "-ss", "1", "-i", str(path),
             "-frames:v", "1", "-vf", "scale=320:-2", str(out)],
            timeout=30, check=True)
        return out.exists()
    except Exception:
        return False


@router.post("")
async def upload(file: UploadFile = File(...)):
    reg = load_registry()
    aid = uuid.uuid4().hex[:12]
    safe = Path(file.filename or "media").name
    dst = MEDIA_DIR / f"{aid}_{safe}"
    with open(dst, "wb") as f:
        while chunk := await file.read(1 << 20):
            f.write(chunk)

    meta = _ffprobe(dst)
    kind = detect_type(safe, meta["hasVideo"], meta["hasAudio"])
    thumb = f"{aid}_thumb.jpg"
    ok = make_thumb(dst, kind, MEDIA_DIR / thumb)
    if not ok and kind != "image":
        thumb = ""

    asset = {
        "id": aid,
        "name": safe,
        "type": kind,
        "file": dst.name,
        "url": f"/media/files/{dst.name}",
        "thumb": f"/media/files/{thumb}" if thumb else (f"/media/files/{dst.name}" if kind == "image" else ""),
        **meta,
    }
    reg[aid] = asset
    save_registry(reg)
    return asset


@router.get("")
def list_media():
    return sorted(load_registry().values(), key=lambda a: a["name"].lower())


@router.get("/{aid}")
def get_media(aid: str):
    a = load_registry().get(aid)
    if not a:
        raise HTTPException(404, "mídia não encontrada")
    return a


class StabIn(BaseModel):
    strength: str = "media"  # baixa | media | alta
    off: bool = False


@router.post("/{aid}/stab")
def stabilize_media(aid: str, body: StabIn):
    """Pass 1 do vidstab: analisa os tremores UMA vez por asset e guarda o .trf.
    O render (pass 2) aplica vidstabtransform aos clips que tenham `stab`.
    Com off=true remove a análise e desativa."""
    reg = load_registry()
    a = reg.get(aid)
    if not a:
        raise HTTPException(404, "mídia não encontrada")
    if a.get("type") != "video":
        raise HTTPException(400, "só vídeos podem ser estabilizados")
    trf = trf_path(aid)
    if body.off:
        if trf.exists():
            trf.unlink()
        a.pop("stabFile", None)
        a.pop("stab", None)
        save_registry(reg)
        return {"ok": True, "enabled": False}
    if body.strength not in ("baixa", "media", "alta"):
        raise HTTPException(400, "força deve ser baixa, media ou alta")
    path = MEDIA_DIR / a["file"]
    try:
        stab_analyze(path, aid, body.strength)
    except RuntimeError as e:
        raise HTTPException(500, f"análise de estabilização falhou: {e}")
    a["stabFile"] = trf.name
    a["stab"] = body.strength
    save_registry(reg)
    return {"ok": True, "enabled": True, "strength": body.strength}


@router.delete("/{aid}")
def delete_media(aid: str):
    reg = load_registry()
    a = reg.pop(aid, None)
    if not a:
        raise HTTPException(404, "mídia não encontrada")
    p = MEDIA_DIR / a["file"]
    if p.exists():
        p.unlink()
    save_registry(reg)
    return {"ok": True}


def resolve_asset(aid: str):
    a = load_registry().get(aid)
    if not a:
        raise HTTPException(404, f"mídia {aid} não encontrada")
    path = MEDIA_DIR / a["file"]
    if not path.exists():
        raise HTTPException(404, f"ficheiro de {aid} em falta")
    return a, path
