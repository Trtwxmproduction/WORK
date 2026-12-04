"""VibeCut AI — API dos Templates Inteligentes.

GET  /api/templates          → lista de templates
POST /api/templates/apply    → aplica um template aos assets → NOVA timeline
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .media import resolve_asset
from ..core.paths import load_registry
from ..core.templates import TEMPLATES, build_template

router = APIRouter()


@router.get("")
def list_templates():
    return list(TEMPLATES.values())


class ApplyIn(BaseModel):
    template: str
    assetIds: list[str] = Field(default_factory=list)
    params: dict = Field(default_factory=dict)


@router.post("/apply")
def apply_template(body: ApplyIn):
    reg = load_registry()
    assets = []
    for aid in body.assetIds:
        a = reg.get(aid)
        if not a:
            raise HTTPException(404, f"asset {aid} não encontrado")
        a = dict(a)
        try:
            _, path = resolve_asset(aid)
            a["_path"] = str(path)  # para o EXIF (StoryTrip)
        except Exception:
            pass
        assets.append(a)

    params = dict(body.params)
    # resolver a música já aqui (o template usa o asset diretamente)
    music_id = params.pop("musicAssetId", None)
    if music_id:
        if music_id not in reg:
            raise HTTPException(404, f"música {music_id} não encontrada")
        params["musicAsset"] = reg[music_id]

    try:
        tl, changes = build_template(body.template, assets, params)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"template": body.template, "timeline": tl, "changes": changes}
