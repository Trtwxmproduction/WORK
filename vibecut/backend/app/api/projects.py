"""VibeCut — projetos: guardar/carregar/autosave (JSON não destrutivo)."""
import json

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..core.paths import PROJECTS_DIR

router = APIRouter()


class SaveIn(BaseModel):
    name: str
    data: dict


@router.post("/save")
def save(body: SaveIn):
    safe = "".join(ch for ch in body.name if ch.isalnum() or ch in "_- ")[:60] or "sem-nome"
    p = PROJECTS_DIR / f"{safe}.json"
    p.write_text(json.dumps(body.data, ensure_ascii=False), encoding="utf-8")
    return {"ok": True, "name": safe}


@router.get("")
def list_projects():
    return sorted([p.stem for p in PROJECTS_DIR.glob("*.json")])


@router.get("/{name}")
def load(name: str):
    p = PROJECTS_DIR / f"{name}.json"
    if not p.exists():
        raise HTTPException(404, "projeto não encontrado")
    return json.loads(p.read_text(encoding="utf-8"))


@router.delete("/{name}")
def delete(name: str):
    p = PROJECTS_DIR / f"{name}.json"
    if p.exists():
        p.unlink()
    return {"ok": True}
