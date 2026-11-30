"""VibeCut — servidor FastAPI principal.

Servir:  python backend/run.py   →  http://localhost:8557
"""
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .api import ai, ai_edit, agent, media, projects, render, sfx, templates, voices
from .core.paths import MEDIA_DIR

app = FastAPI(title="VibeCut", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
)

app.include_router(media.router, prefix="/api/media", tags=["media"])
app.include_router(projects.router, prefix="/api/projects", tags=["projects"])
app.include_router(render.router, prefix="/api/render", tags=["render"])
app.include_router(ai.router, prefix="/api/ai", tags=["ai"])
app.include_router(ai_edit.router, prefix="/api/ai", tags=["ai-edit"])
app.include_router(agent.router, prefix="/api/agent", tags=["agent"])
app.include_router(sfx.router, prefix="/api/sfx", tags=["sfx"])
app.include_router(templates.router, prefix="/api/templates", tags=["templates"])
app.include_router(voices.router, prefix="/api/voices", tags=["voices"])


@app.get("/api/health")
def health():
    return {"ok": True, "app": "VibeCut"}


# ficheiros de mídia (com suporte a Range para o seek do <video>)
app.mount("/media/files", StaticFiles(directory=str(MEDIA_DIR)), name="media-files")

# assets pesados do frontend vivem em frontend/public (modelo + wasm do face
# tracking) e são servidos mesmo que o dist não os tenha (evita duplicação)
pub = Path(__file__).resolve().parents[2] / "frontend" / "public"
for sub in ("models", "mediapipe"):
    d = pub / sub
    if d.exists():
        app.mount(f"/{sub}", StaticFiles(directory=str(d)), name=f"{sub}-pub")

# frontend compilado (frontend/dist) — se existir, servimos tudo num só porto
# NOTA: tem de ficar DEPOIS das rotas /api/* (o mount "/" intercepta tudo)
dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if dist.exists():
    app.mount("/", StaticFiles(directory=str(dist), html=True), name="ui")
