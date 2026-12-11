"""VibeCut — biblioteca de efeitos sonoros (SFX).

Os ficheiros vivem em backend/sfx/ (a pasta pode ser enchida à mão
com .mp3/.wav/.ogg/.m4a ou via POST /api/sfx/upload). O import copia
o ficheiro para a biblioteca de mídia normal, por isso o clip comporta-se
como qualquer outro áudio: timeline, volume, fades e render.
"""
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

from .media import _ffprobe
from ..core.paths import BACKEND, MEDIA_DIR, load_registry, save_registry

router = APIRouter()
SFX_DIR = BACKEND / "sfx"
SFX_DIR.mkdir(parents=True, exist_ok=True)
EXTS = {".mp3", ".wav", ".ogg", ".m4a", ".flac", ".aac"}


def _sfx_files() -> list[Path]:
    return sorted([p for p in SFX_DIR.iterdir() if p.suffix.lower() in EXTS],
                  key=lambda p: p.name.lower())


@router.get("")
def list_sfx():
    """Lista da biblioteca de SFX + quais já foram importados."""
    reg = load_registry()
    out = []
    for p in _sfx_files():
        imported = next((a for a in reg.values() if a.get("file") == f"sfx_{p.name}"), None)
        meta = _ffprobe(p)
        out.append({
            "name": p.stem,
            "file": p.name,
            "url": f"/api/sfx/preview/{p.name}",
            "duration": meta.get("duration", 0),
            "imported": imported["id"] if imported else None,
        })
    return out


@router.post("/import/{name}")
def import_sfx(name: str):
    """Copia um SFX da biblioteca para a mídia do projeto (devolve o asset)."""
    key = Path(name).name
    src = next((p for p in _sfx_files() if p.name == key or p.stem == key), None)
    if not src:
        raise HTTPException(404, "efeito sonoro não encontrado")
    dst = MEDIA_DIR / f"sfx_{src.name}"
    if not dst.exists():
        dst.write_bytes(src.read_bytes())
    aid = f"sfx_{src.stem}_{dst.stat().st_size}"
    meta = _ffprobe(dst)
    asset = {
        "id": aid,
        "name": f"💥 {src.stem}",
        "type": "audio",
        "file": dst.name,
        "url": f"/media/files/{dst.name}",
        "duration": meta.get("duration", 0),
        "width": 0, "height": 0,
        "hasAudio": True,
    }
    reg = load_registry()
    reg[aid] = asset
    save_registry(reg)
    return asset


@router.post("/upload")
async def upload_sfx(file: UploadFile = File(...)):
    """Adiciona novos efeitos à biblioteca (fica disponível em todos os projetos)."""
    name = Path(file.filename or "sfx.wav").name
    if Path(name).suffix.lower() not in EXTS:
        raise HTTPException(400, "formato não suportado (usa mp3/wav/ogg/m4a)")
    dst = SFX_DIR / name
    dst.write_bytes(await file.read())
    return {"ok": True, "name": Path(name).stem}


@router.get("/preview/{name}")
def preview_sfx(name: str):
    p = SFX_DIR / Path(name).name
    if not p.exists():
        raise HTTPException(404, "não encontrado")
    mt = {".mp3": "audio/mpeg", ".wav": "audio/wav", ".ogg": "audio/ogg",
          ".m4a": "audio/mp4", ".flac": "audio/flac", ".aac": "audio/aac"}
    return FileResponse(p, media_type=mt.get(p.suffix.lower(), "application/octet-stream"))
