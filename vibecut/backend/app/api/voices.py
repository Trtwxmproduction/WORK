"""VibeCut — vozes de narração: catálogo de personagens, avatar e síntese."""
import uuid

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from ..core import agent, tts
from ..core.paths import MEDIA_DIR, load_registry, save_registry
from .media import _ffprobe, detect_type

router = APIRouter()


@router.get("")
def voices_list():
    return {"voices": tts.list_voices(),
            "note": "6 vozes PT-PT (homem/mulher × adulto/jovem/criança); "
                    "a síntese usa voz neural e precisa de internet"}


@router.get("/avatar/{voice_id}.svg")
def voice_avatar(voice_id: str):
    try:
        svg = tts.avatar_svg(voice_id)
    except ValueError as e:
        raise HTTPException(404, str(e))
    return Response(svg, media_type="image/svg+xml",
                    headers={"Cache-Control": "max-age=86400"})


class NarrateIn(BaseModel):
    text: str
    voiceId: str = "joao"
    translateTo: str | None = None
    translateFrom: str = "pt"
    addToProject: bool = True


@router.post("/narrate")
def narrate(body: NarrateIn):
    """Traduz (opcional, Argos offline) e sintetiza a narração com a persona
    escolhida; registra o áudio na biblioteca e adiciona-o ao projeto ativo."""
    text = str(body.text or "").strip()
    if not text:
        raise HTTPException(400, "o texto da narração não pode estar vazio")
    try:
        voice = tts.get_voice(body.voiceId)
    except ValueError as e:
        raise HTTPException(400, str(e))

    translated = None
    if body.translateTo and body.translateTo != body.translateFrom:
        from ..core.speech import translate_texts
        try:
            translated = translate_texts([text], body.translateFrom, body.translateTo)[0]
        except Exception as e:
            raise HTTPException(502, f"tradução falhou ({e.__class__.__name__}: {e}) — "
                                     "verifica se o par de idiomas está instalado")
        text = translated

    aid = uuid.uuid4().hex[:12]
    dst = MEDIA_DIR / f"{aid}_voz_{voice['id']}.mp3"
    try:
        res = tts.synthesize(text, body.voiceId, dst)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except ConnectionError as e:
        raise HTTPException(502, str(e))

    meta = _ffprobe(dst)
    kind = detect_type(dst.name, meta["hasVideo"], meta["hasAudio"])
    asset = {
        "id": aid, "name": f"voz_{voice['id']}.mp3", "type": kind,
        "file": dst.name, "url": f"/media/files/{dst.name}",
        "thumb": "", "voice": voice["id"], **meta,
    }
    reg = load_registry()
    reg[aid] = asset
    save_registry(reg)

    added = False
    if body.addToProject:
        try:
            agent.commit(lambda p: agent.op_add_clip(p, reg, {
                "kind": "audio", "assetId": aid,
                "start": round(agent.timeline_duration(p["timeline"]), 3),
                "dur": min(asset["duration"] or 5.0, 3600)}))
            added = True
        except Exception:
            added = False

    return {"asset": {**asset, "inProject": added},
            "voice": voice["id"], "text": text, "translated": translated is not None,
            "duration": res["duration"], "addedToProject": added}
