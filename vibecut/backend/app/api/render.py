"""VibeCut — API de renderização: iniciar trabalho, progresso, descarregar MP4."""
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ..core.ffmpeg_render import JOBS, start_job, _timeline_total, video_layout_starts
from .media import resolve_asset

router = APIRouter()


class RenderIn(BaseModel):
    timeline: dict
    settings: dict = {}


@router.post("")
def begin_render(body: RenderIn):
    tl = body.timeline
    # resolver srcPath a partir dos assets registados (originais nunca alterados)
    for c in tl.get("video", []) + tl.get("audio", []) + tl.get("overlay", []):
        a, path = resolve_asset(c["assetId"])
        c["srcPath"] = str(path)
        # verdade do registry (ffprobe): se o vídeo não tem faixa de áudio, não
        # geramos [N:a] — evita "Stream specifier ':a' matches no streams"
        c["hasAudio"] = bool(a.get("hasAudio", True))
        c["_type"] = a.get("type", "video")  # imagens entram com -loop 1 no motor
        c["stabFile"] = a.get("stabFile", "")  # análise vidstab (se existir)
    # o backend calcula sempre os inícios (fonte única de verdade, igual à preview)
    v = tl.get("video", []) or []
    for c, st in zip(v, video_layout_starts(v)):
        c["start"] = st
    if not any([tl.get("video"), tl.get("audio"), tl.get("text"), tl.get("overlay")]):
        raise HTTPException(400, "linha do tempo vazia")
    if not tl.get("video"):
        raise HTTPException(400, "a exportação MP4 precisa de pelo menos um clip de vídeo")
    job_id = start_job(tl, body.settings)
    return {"jobId": job_id, "total": _timeline_total(tl)}


@router.get("/{job_id}")
def job_status(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "trabalho não encontrado")
    # verificação explícita do ficheiro exportado (uma vez por trabalho)
    if job.get("status") == "concluido" and "verified" not in job:
        from ..core.agent import verify_export
        v = verify_export(job["file"])
        job["verified"] = v
        job["outputPath"] = job.get("file")
        job["filetype"] = "MP4 (H.264/AAC)" if v.get("verified") else "MP4 (não verificado)"
        job["resolution"] = v.get("resolution")
        job["fps"] = v.get("fps")
        job["duration"] = v.get("duration")
        job["hasAudio"] = v.get("hasAudio")
        if not v.get("verified") and v.get("error"):
            job["verifyError"] = v["error"]
    return {k: v for k, v in job.items() if k not in ("file", "pid") or k == "outputPath"}


@router.get("/{job_id}/file")
def job_file(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "trabalho não encontrado")
    if job.get("status") != "concluido":
        raise HTTPException(409, "renderização ainda em curso")
    return FileResponse(Path(job["file"]), media_type="video/mp4",
                        filename=f"vibecut_{job_id}.mp4")
