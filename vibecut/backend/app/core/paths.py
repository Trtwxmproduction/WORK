"""VibeCut — paths e constantes globais."""
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]       # vibecut/backend/
ROOT = BACKEND.parent                               # vibecut/
MEDIA_DIR = BACKEND / "media"
PROXY_DIR = BACKEND / "proxies"
RENDER_DIR = BACKEND / "renders"
PROJECTS_DIR = BACKEND / "projects"

for d in (MEDIA_DIR, PROXY_DIR, RENDER_DIR, PROJECTS_DIR):
    d.mkdir(parents=True, exist_ok=True)

REGISTRY = MEDIA_DIR / "assets.json"


def load_registry() -> dict:
    import json
    if REGISTRY.exists():
        return json.loads(REGISTRY.read_text(encoding="utf-8"))
    return {}


def save_registry(reg: dict) -> None:
    import json
    REGISTRY.write_text(json.dumps(reg, ensure_ascii=False, indent=1), encoding="utf-8")
