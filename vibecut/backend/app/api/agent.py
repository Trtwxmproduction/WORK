"""VibeCut Agent — endpoints locais de edição para IA/automação.

Documentação completa: vibecut/docs/AGENT-API.md
Todas as operações de edição são validadas e reversíveis (undo/redo).
Operações destrutivas (sobrescrever/apagar projetos) exigem confirm=True.
"""
import shutil
import threading

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel

from ..core import agent
from ..core.paths import MEDIA_DIR, load_registry, save_registry
from ..core.ffmpeg_render import JOBS, start_job, _timeline_total
from .media import _ffprobe, detect_type, make_thumb, resolve_asset

router = APIRouter()

EXPORTS: dict = {}
_EXPORT_LOCK = threading.Lock()
SESSION_LOCK = threading.Lock()
_LOCK_TIMEOUT = 10.0


def _state() -> dict:
    return agent.structured_state(agent.require_active(), load_registry(),
                                  exports=list(EXPORTS.values()))


def _need_project():
    """409 se não houver projeto ativo."""
    try:
        agent.require_active()
    except PermissionError as e:
        raise HTTPException(409, str(e))


def _agent_op(fn):
    if not SESSION_LOCK.acquire(timeout=_LOCK_TIMEOUT):
        raise HTTPException(409, "servidor ocupado a processar outra operação de edição — tenta de novo")
    try:
        return fn()
    except (ValueError, FileNotFoundError, PermissionError) as e:
        code = 404 if isinstance(e, FileNotFoundError) else \
            409 if isinstance(e, PermissionError) else 400
        raise HTTPException(code, str(e))
    finally:
        SESSION_LOCK.release()


# ---------------------------------------------------------------------------
# Estado e projetos
# ---------------------------------------------------------------------------

@router.get("/state")
def state(since: int | None = None):
    """Estado completo; com ?since=N devolve apenas {changed, revision}
    se a revisão não mudou (polling barato para automação)."""
    if since is not None and since == agent.revision():
        return {"changed": False, "revision": agent.revision()}
    if not agent.active():
        return {"schema": agent.SCHEMA, "project": None, "tracks": [], "assets": [],
                "history": {"undo": 0, "redo": 0}, "revision": agent.revision(),
                "changed": True,
                "exports": list(EXPORTS.values()),
                "hint": "POST /api/agent/project/new para criar ou /project/open para abrir"}
    return {**_state(), "changed": True}


@router.get("/capabilities")
def get_capabilities():
    return agent.capabilities()


@router.get("/presets")
def presets():
    """Catálogo de estilos: legendas (Apple/Liquid Glass incl.), títulos animados e fontes."""
    return {"subtitles": {k: {kk: vv for kk, vv in v.items() if kk != "name"}
                          for k, v in agent.SUB_PRESETS.items()},
            "titles": {k: {kk: vv for kk, vv in v.items() if kk != "name"}
                       for k, v in agent.TITLE_PRESETS.items()},
            "subtitleNames": {k: v["name"] for k, v in agent.SUB_PRESETS.items()},
            "titleNames": {k: v["name"] for k, v in agent.TITLE_PRESETS.items()},
            "appleFonts": agent.FONTS_APPLE,
            "textAnims": sorted(agent.T_ANIMS)}


class TitleIn(BaseModel):
    text: str
    preset: str = "apple-title"
    start: float | None = None
    dur: float = 4.0
    style: dict | None = None


@router.post("/titles")
def titles(body: TitleIn):
    """Título animado (presets Apple / Liquid Glass / Lower Third / Capa)."""
    note = _agent_op(lambda: agent.commit(
        lambda p: agent.op_title(p, body.text, body.preset, body.start,
                                 body.dur, body.style)))
    return {**_state(), "note": note}


@router.get("/media")
def media_list():
    """Média do projeto ativo (isolada por projeto) com estado de ficheiro."""
    _need_project()
    reg = load_registry()
    out = []
    for aid in agent.active().get("assetIds", []):
        a = reg.get(aid)
        if not a:
            out.append({"id": aid, "status": "registo em falta", "inProject": True})
            continue
        path = agent.MEDIA_DIR / a.get("file", "")
        out.append({**a, "inProject": True,
                    "fileExists": path.exists(),
                    "status": "pronto" if path.exists() else "ficheiro em falta"})
    return {"assets": out}


@router.get("/exports")
def exports_list():
    with _EXPORT_LOCK:
        return {"exports": sorted(EXPORTS.values(),
                                  key=lambda e: e.get("jobId", ""))}


@router.get("/project/list")
def project_list():
    return {"projects": agent.list_projects()}


class NewIn(BaseModel):
    name: str
    aspect: str = "16:9"
    fps: int = 30
    overwrite: bool = False


@router.post("/project/new")
def project_new(body: NewIn):
    if body.aspect not in agent.ASPECTS:
        raise HTTPException(400, f"aspect deve estar em {list(agent.ASPECTS)}")
    if not (agent.FPS_MIN <= body.fps <= agent.FPS_MAX):
        raise HTTPException(400, f"fps deve estar entre {agent.FPS_MIN} e {agent.FPS_MAX}")
    p = agent.project_path(body.name)
    if p.exists() and not body.overwrite:
        raise HTTPException(409, f"projeto '{agent.safe_name(body.name)}' já existe — "
                                 "reenvia com overwrite:true para confirmar, ou usa outro nome")
    proj = agent.default_project(body.name, body.aspect, body.fps)
    agent.save_project(proj)
    with SESSION_LOCK:
        agent.SESSION.update({"project": proj, "past": [], "future": [], "rev": 0})
    return _state()


class OpenIn(BaseModel):
    name: str


@router.post("/project/open")
def project_open(body: OpenIn):
    try:
        proj = agent.load_project(body.name)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    with SESSION_LOCK:
        agent.SESSION.update({"project": proj, "past": [], "future": [], "rev": 0})
    return _state()


@router.post("/project/save")
def project_save():
    _need_project()
    p = agent.save_project(agent.active())
    return {"ok": True, "name": agent.active()["name"], "path": str(p)}


class DuplicateIn(BaseModel):
    fromName: str
    toName: str
    overwrite: bool = False


@router.post("/project/duplicate")
def project_duplicate(body: DuplicateIn):
    src, dst = agent.project_path(body.fromName), agent.project_path(body.toName)
    if not src.exists():
        raise HTTPException(404, f"projeto '{agent.safe_name(body.fromName)}' não encontrado")
    if dst.exists() and not body.overwrite:
        raise HTTPException(409, f"projeto '{agent.safe_name(body.toName)}' já existe — "
                                 "reenvia com overwrite:true para confirmar")
    data = body.overwrite and dst.exists()
    shutil.copyfile(src, dst)
    # garantir nome próprio no duplicado
    import json
    proj = agent.normalize_project(json.loads(dst.read_text(encoding="utf-8")), body.toName)
    agent.save_project(proj)
    return {"ok": True, "from": agent.safe_name(body.fromName),
            "to": agent.safe_name(body.toName), "overwritten": bool(data)}


class DeleteIn(BaseModel):
    confirm: bool = False


@router.delete("/project/{name}")
def project_delete(name: str, confirm: bool = False):
    p = agent.project_path(name)
    if not p.exists():
        raise HTTPException(404, f"projeto '{agent.safe_name(name)}' não encontrado")
    if not confirm:
        raise HTTPException(409, "operação destrutiva — reenvia com confirm:true para apagar "
                                 f"'{agent.safe_name(name)}' permanentemente")
    p.unlink()
    if agent.active() and agent.active()["name"] == agent.safe_name(name):
        with SESSION_LOCK:
            agent.SESSION.update({"project": None, "past": [], "future": [], "rev": 0})
    return {"ok": True, "deleted": agent.safe_name(name)}


# ---------------------------------------------------------------------------
# Mídia (isolada por projeto)
# ---------------------------------------------------------------------------

@router.post("/media/import")
async def media_import(file: UploadFile = File(...)):
    _need_project()
    reg = load_registry()
    import uuid
    aid = uuid.uuid4().hex[:12]
    safe = (file.filename or "media").replace("\\", "/").split("/")[-1]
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
    asset = {"id": aid, "name": safe, "type": kind, "file": dst.name,
             "url": f"/media/files/{dst.name}",
             "thumb": f"/media/files/{thumb}" if thumb else
                      (f"/media/files/{dst.name}" if kind == "image" else ""),
             **meta}
    reg[aid] = asset
    save_registry(reg)

    def _add(proj):
        if aid not in proj["assetIds"]:
            proj["assetIds"].append(aid)
        return f"mídia '{safe}' importada ({kind}, {meta['duration']}s)"

    note = _agent_op(lambda: agent.commit(lambda p: _add(p)))
    return {"asset": {**asset, "inProject": True}, "note": note}


@router.get("/media/{aid}")
def media_status(aid: str):
    _need_project()
    reg = load_registry()
    a = reg.get(aid)
    if not a:
        raise HTTPException(404, "mídia não encontrada na biblioteca")
    from pathlib import Path as _P
    path = agent.MEDIA_DIR / a.get("file", "")
    return {**a, "inProject": aid in agent.active().get("assetIds", []),
            "fileExists": path.exists(),
            "status": "pronto" if path.exists() else "ficheiro em falta"}


# ---------------------------------------------------------------------------
# Clipes
# ---------------------------------------------------------------------------

class ClipAddIn(BaseModel):
    kind: str
    assetId: str | None = None
    text: str | None = None
    index: int | None = None
    start: float | None = None
    dur: float | None = None
    srcIn: float | None = None
    x: float | None = None
    y: float | None = None
    size: float | None = None
    color: str | None = None
    font: str | None = None
    scale: float | None = None
    muted: bool | None = None
    volume: float | None = None
    chroma: dict | None = None
    animIn: str | None = None
    animOut: str | None = None
    glass: bool | None = None
    bg: bool | None = None
    bgColor: str | None = None
    bgAlpha: float | None = None
    bgRadius: float | None = None
    bold: bool | None = None
    fadeIn: float | None = None
    fadeOut: float | None = None
    preset: str | None = None


@router.post("/clip/add")
def clip_add(body: ClipAddIn):
    spec = body.model_dump(exclude_none=True)
    note = _agent_op(lambda: agent.commit(lambda p: agent.op_add_clip(p, load_registry(), spec)))
    return {**_state(), "note": note}


class IdIn(BaseModel):
    id: str


@router.post("/clip/remove")
def clip_remove(body: IdIn):
    note = _agent_op(lambda: agent.commit(lambda p: agent.op_remove_clip(p, body.id)))
    return {**_state(), "note": note}


class MoveIn(BaseModel):
    id: str
    index: int | None = None
    start: float | None = None


@router.post("/clip/move")
def clip_move(body: MoveIn):
    note = _agent_op(lambda: agent.commit(
        lambda p: agent.op_move_clip(p, body.id, body.model_dump(exclude_none=True))))
    return {**_state(), "note": note}


class TrimIn(BaseModel):
    id: str
    srcIn: float | None = None
    srcOut: float | None = None
    dur: float | None = None
    start: float | None = None


@router.post("/clip/trim")
def clip_trim(body: TrimIn):
    note = _agent_op(lambda: agent.commit(
        lambda p: agent.op_trim_clip(p, load_registry(), body.id,
                                     body.model_dump(exclude_none=True))))
    return {**_state(), "note": note}


class SplitIn(BaseModel):
    id: str
    at: float


@router.post("/clip/split")
def clip_split(body: SplitIn):
    note = _agent_op(lambda: agent.commit(lambda p: agent.op_split_clip(p, body.id, body.at)))
    return {**_state(), "note": note}


@router.post("/clip/duplicate")
def clip_duplicate(body: IdIn):
    note = _agent_op(lambda: agent.commit(lambda p: agent.op_duplicate_clip(p, body.id)))
    return {**_state(), "note": note}


class UpdateIn(BaseModel):
    id: str
    patch: dict


@router.post("/clip/update")
def clip_update(body: UpdateIn):
    note = _agent_op(lambda: agent.commit(lambda p: agent.op_update_clip(p, body.id, body.patch)))
    return {**_state(), "note": note}


class TransitionIn(BaseModel):
    id: str
    type: str
    dur: float = 0.5


@router.post("/clip/transition")
def clip_transition(body: TransitionIn):
    note = _agent_op(lambda: agent.commit(
        lambda p: agent.op_update_clip(p, body.id, {"transition": {"type": body.type, "dur": body.dur}})))
    return {**_state(), "note": note}


# ---------------------------------------------------------------------------
# Definições do projeto
# ---------------------------------------------------------------------------

class SettingsIn(BaseModel):
    aspect: str | None = None
    fps: int | None = None
    resolution: str | None = None


@router.post("/settings")
def settings(body: SettingsIn):
    note = _agent_op(lambda: agent.commit(
        lambda p: agent.op_settings(p, body.model_dump(exclude_none=True))))
    return {**_state(), "note": note}


class DurationIn(BaseModel):
    seconds: float


@router.post("/duration")
def duration(body: DurationIn):
    note = _agent_op(lambda: agent.commit(
        lambda p: agent.op_set_duration(p, load_registry(), body.seconds)))
    return {**_state(), "note": note}


# ---------------------------------------------------------------------------
# Lote atómico, legendas e comando em linguagem natural
# ---------------------------------------------------------------------------

class OpsIn(BaseModel):
    ops: list[dict]


@router.post("/ops")
def ops_batch(body: OpsIn):
    """Aplica várias operações NUMA só transação do histórico.
    ATÓMICO: se qualquer operação falhar, nada é aplicado."""
    notes = _agent_op(lambda: agent.commit(
        lambda p: agent.op_batch(p, load_registry(), body.ops)))
    return {**_state(), "notes": notes}


class SubtitlesIn(BaseModel):
    segments: list[dict]
    preset: str | None = None
    style: dict | None = None


class SubtitlesImportIn(BaseModel):
    srt: str
    preset: str | None = None
    style: dict = {}


class DuckingIn(BaseModel):
    enable: bool = True


@router.get("/subtitles/srt")
def subtitles_srt():
    """Exporta as legendas do projeto ativo em formato SRT."""
    _need_project()
    return PlainTextResponse(
        agent.to_srt(agent.active()["timeline"]),
        media_type="application/x-subrip",
        headers={"Content-Disposition": "attachment; filename=legendas.srt"})


@router.get("/subtitles/vtt")
def subtitles_vtt():
    """Exporta as legendas do projeto ativo em formato WebVTT."""
    _need_project()
    return PlainTextResponse(
        agent.to_vtt(agent.active()["timeline"]),
        media_type="text/vtt",
        headers={"Content-Disposition": "attachment; filename=legendas.vtt"})


@router.post("/subtitles/import")
def subtitles_import(body: SubtitlesImportIn):
    """Importa legendas SRT ou VTT (campo 'srt') para a trilha de texto,
    com estilo opcional (preset nomeado ou campos livres)."""
    segments = agent.parse_srt(body.srt)
    if not segments:
        raise HTTPException(400, "nenhuma legenda encontrada no ficheiro SRT/VTT")
    style = dict(body.style or {})
    if body.preset:
        if body.preset not in agent.SUB_PRESETS:
            raise HTTPException(400, f"preset desconhecido '{body.preset}' "
                                     f"— válidos: {sorted(agent.SUB_PRESETS)}")
        style = {**agent.SUB_PRESETS[body.preset], **style}
    note = _agent_op(lambda: agent.commit(
        lambda p: agent.op_subtitles(p, segments, style or None)))
    return {**_state(), "note": note, "imported": len(segments)}


@router.post("/ducking")
def ducking(body: DuckingIn):
    """Ducking automático: liga/desliga em todos os clips de áudio.
    Aplicado de facto na exportação (sidechaincompress)."""
    note = _agent_op(lambda: agent.commit(
        lambda p: agent.op_ducking(p, body.enable)))
    return {**_state(), "note": note}


@router.post("/subtitles")
def subtitles(body: SubtitlesIn):
    style = dict(body.style or {})
    if body.preset:
        if body.preset not in agent.SUB_PRESETS:
            raise HTTPException(400, f"preset desconhecido '{body.preset}' "
                                     f"— válidos: {sorted(agent.SUB_PRESETS)}")
        style = {**agent.SUB_PRESETS[body.preset], **style}
    note = _agent_op(lambda: agent.commit(
        lambda p: agent.op_subtitles(p, body.segments,
                                     style or None)))
    return {**_state(), "note": note}


class CommandIn(BaseModel):
    text: str
    useLLM: bool = False
    analysis: dict = {}
    segments: list = []
    subtitleStyle: dict = {}
    musicAsset: dict | None = None


@router.post("/command")
def command(body: CommandIn):
    """Comando em linguagem natural sobre o projeto ativo.
    Motor local sempre disponível; useLLM:true usa a chave do backend
    (opcional, pode falhar sem rede). Aplicado numa única transação."""
    from .ai_edit import llm_ops
    from ..core.ai_edit import apply_operations, parse_command
    ops, source = None, "local"
    if body.useLLM:
        ops = llm_ops(body.text)
        if ops:
            source = "llm"
    if not ops:
        ops = parse_command(body.text)
    if not ops:
        raise HTTPException(400, "não reconheci nenhum comando — tenta «remove os "
                                 "silêncios», «adiciona legendas animadas», "
                                 "«transições cinematográficas», «filtro de cinema», "
                                 "«traduz para inglês», «remove ruído»")
    ctx = {
        "silences": body.analysis.get("silences", []),
        "scenes": body.analysis.get("scenes", []),
        "duration": body.analysis.get("duration", 0),
        "segments": body.segments,
        "subtitle_style": body.subtitleStyle,
        "music_asset": body.musicAsset,
    }

    def _apply(p):
        import copy as _copy
        new_tl, changes = apply_operations(_copy.deepcopy(p["timeline"]), ops, ctx)
        p["timeline"] = new_tl
        return changes or [f"comando aplicado ({source})"]

    changes = _agent_op(lambda: agent.commit(_apply))
    return {**_state(), "ops": ops, "source": source, "changes": changes}


# ---------------------------------------------------------------------------
# Histórico (undo/redo)
# ---------------------------------------------------------------------------

@router.post("/undo")
def undo():
    _need_project()
    if not agent.undo():
        raise HTTPException(409, "não há operações para desfazer")
    return _state()


@router.post("/redo")
def redo():
    _need_project()
    if not agent.redo():
        raise HTTPException(409, "não há operações para refazer")
    return _state()


# ---------------------------------------------------------------------------
# Pré-visualização determinística
# ---------------------------------------------------------------------------

@router.get("/preview")
def preview():
    _need_project()
    return agent.preview_state(agent.require_active(), load_registry())


# ---------------------------------------------------------------------------
# Exportação com verificação explícita
# ---------------------------------------------------------------------------

class ExportIn(BaseModel):
    resolution: str | None = None
    fps: int | None = None
    quality: str = "media"


@router.post("/export")
def export_start(body: ExportIn):
    _need_project()
    proj = agent.active()
    if body.quality not in ("alta", "media", "leve"):
        raise HTTPException(400, "quality deve ser alta, media ou leve")
    tl = dict(proj["timeline"])
    tl["fps"] = int(body.fps or proj["settings"]["fps"])
    for c in tl.get("video", []) + tl.get("audio", []) + tl.get("overlay", []):
        a, path = resolve_asset(c["assetId"])
        c["srcPath"] = str(path)
        c["hasAudio"] = bool(a.get("hasAudio", True))
        c["_type"] = a.get("type", "video")
        c["stabFile"] = a.get("stabFile", "")
    v = tl.get("video") or []
    for c, st in zip(v, agent.video_layout_starts(v)):
        c["start"] = st
    if not v:
        raise HTTPException(400, "a exportação precisa de pelo menos um clip de vídeo")
    settings = {"resolution": body.resolution or proj["settings"]["resolution"],
                "quality": body.quality, "fps": tl["fps"]}
    job_id = start_job(tl, settings)
    with _EXPORT_LOCK:
        EXPORTS[job_id] = {"jobId": job_id, "project": proj["name"], "status": "a_iniciar",
                           "progress": 0.0, "settings": settings,
                           "url": f"/api/agent/export/{job_id}/file",
                           "outputPath": None, "verification": None}
    return {"jobId": job_id, "statusUrl": f"/api/agent/export/{job_id}",
            "settings": settings, "duration": _timeline_total(tl)}


@router.get("/export/{job_id}")
def export_status(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "exportação não encontrada")
    with _EXPORT_LOCK:
        rec = EXPORTS.setdefault(job_id, {"jobId": job_id, "status": job.get("status"),
                                          "progress": job.get("progress", 0)})
        rec["status"] = job.get("status")
        rec["progress"] = job.get("progress", 0)
        if job.get("error"):
            rec["error"] = job["error"]
        if job.get("filesize"):
            rec["filesize"] = job["filesize"]
        rec.setdefault("settings", {})
        if rec["status"] == "concluido" and not rec.get("verification"):
            from pathlib import Path
            rec["outputPath"] = job.get("file")
            rec["verification"] = agent.verify_export(job["file"])
            if rec["verification"].get("verified"):
                rec["filetype"] = "MP4 (H.264/AAC)"
                rec["resolution"] = rec["verification"].get("resolution")
                rec["fps"] = rec["verification"].get("fps")
                rec["duration"] = rec["verification"].get("duration")
                rec["hasAudio"] = rec["verification"].get("hasAudio")
        out = dict(rec)
    return out


@router.get("/export/{job_id}/file")
def export_file(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "exportação não encontrada")
    if job.get("status") != "concluido":
        raise HTTPException(409, "exportação ainda em curso")
    return FileResponse(job["file"], media_type="video/mp4",
                        filename=f"vibecut_{job_id}.mp4")
