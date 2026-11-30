"""VibeCut — narração com vozes neuronais (TTS) e personagens PT-PT.

6 vozes distintas (homem/mulher × adulto/jovem/criança) baseadas nas vozes
neuronais pt-PT do Microsoft Edge (Duarte/Fernanda) com taxa e tom ajustados
por persona. Precisa de internet para sintetizar; a tradução (Argos) é local.
"""
import asyncio
import subprocess
from pathlib import Path

# ---------------------------------------------------------------------------
# Personagens (6 vozes PT-PT): avatar desenhado em SVG dinâmico
# ---------------------------------------------------------------------------
VOICES: list[dict] = [
    {"id": "joao", "name": "João", "desc": "Homem adulto — narrador clássico",
     "gender": "masculino", "age": "adulto", "base": "pt-PT-DuarteNeural",
     "rate": "+0%", "pitch": "+0Hz", "color": "#2f6fed", "skin": "#f0c8a0",
     "hair": "#3a2a1c"},
    {"id": "ana", "name": "Ana", "desc": "Mulher adulta — voz calorosa",
     "gender": "feminino", "age": "adulto", "base": "pt-PT-FernandaNeural",
     "rate": "+0%", "pitch": "+0Hz", "color": "#c74fd1", "skin": "#f4d2b0",
     "hair": "#5a3620"},
    {"id": "miguel", "name": "Miguel", "desc": "Homem jovem — energético",
     "gender": "masculino", "age": "jovem", "base": "pt-PT-DuarteNeural",
     "rate": "+12%", "pitch": "+25Hz", "color": "#30b06a", "skin": "#e8bd90",
     "hair": "#1c1c1c"},
    {"id": "sofia", "name": "Sofia", "desc": "Mulher jovem — viva e clara",
     "gender": "feminino", "age": "jovem", "base": "pt-PT-FernandaNeural",
     "rate": "+10%", "pitch": "+20Hz", "color": "#ff9f0a", "skin": "#f6d6ba",
     "hair": "#b06a2a"},
    {"id": "tomas", "name": "Tomás", "desc": "Menino (criança) — divertido",
     "gender": "masculino", "age": "criança", "base": "pt-PT-DuarteNeural",
     "rate": "+5%", "pitch": "+55Hz", "color": "#32ade6", "skin": "#f2cba6",
     "hair": "#6a4526"},
    {"id": "beatriz", "name": "Beatriz", "desc": "Menina (criança) — doce",
     "gender": "feminino", "age": "criança", "base": "pt-PT-FernandaNeural",
     "rate": "+5%", "pitch": "+50Hz", "color": "#ff375f", "skin": "#f8dcc0",
     "hair": "#2a2a2a"},
]


def list_voices() -> list[dict]:
    return [{k: v for k, v in p.items() if k not in ("base", "rate", "pitch",
                                                     "color", "skin", "hair")}
            for p in VOICES]


def get_voice(voice_id: str) -> dict:
    for p in VOICES:
        if p["id"] == voice_id:
            return p
    raise ValueError(f"voz '{voice_id}' desconhecida — válidas: {[p['id'] for p in VOICES]}")


def avatar_svg(voice_id: str) -> str:
    """Avatar estilo cartoon da personagem (foto ilustrativa, gerada em SVG)."""
    p = get_voice(voice_id)
    long_hair = p["gender"] == "feminino"
    kid = p["age"] == "criança"
    hair_h = "60" if kid else "48"
    hair_y = "78" if kid else "72"
    mouth = "14" if kid else "16"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120" width="120" height="120">
  <defs><clipPath id="c"><circle cx="60" cy="60" r="58"/></clipPath></defs>
  <g clip-path="url(#c)">
    <rect width="120" height="120" fill="{p['color']}"/>
    <circle cx="60" cy="118" r="40" fill="#ffffff" opacity="0.22"/>
    {f'<ellipse cx="60" cy="{hair_y}" rx="34" ry="42" fill="{p["hair"]}"/>' if long_hair else ''}
    <circle cx="60" cy="58" r="28" fill="{p['skin']}"/>
    <path d="M32 56 q28 -34 56 0 q-4 -30 -28 -30 q-24 0 -28 30" fill="{p['hair']}"/>
    <ellipse cx="49" cy="58" rx="3" ry="4" fill="#1c1c1e"/>
    <ellipse cx="71" cy="58" rx="3" ry="4" fill="#1c1c1e"/>
    <path d="M50 {70 - (6 if kid else 0)} q10 {mouth} 20 0" stroke="#8a4a3a" stroke-width="3" fill="none" stroke-linecap="round"/>
    <circle cx="42" cy="66" r="4" fill="#ff9aa2" opacity="0.5"/>
    <circle cx="78" cy="66" r="4" fill="#ff9aa2" opacity="0.5"/>
  </g>
</svg>"""


# ---------------------------------------------------------------------------
# Síntese (edge-tts — voz neural, precisa de internet)
# ---------------------------------------------------------------------------
def _edge_synthesize(text: str, voice_id: str, out_path: Path) -> None:
    import edge_tts

    p = get_voice(voice_id)

    async def _run():
        c = edge_tts.Communicate(text, p["base"], rate=p["rate"], pitch=p["pitch"])
        await c.save(str(out_path))

    try:
        asyncio.run(asyncio.wait_for(_run(), timeout=90))
    except Exception as e:  # rede em baixo, serviço indisponível, etc.
        raise ConnectionError(
            "narração precisa de internet (voz neural) — liga a rede e tenta de "
            f"novo. Erro do provedor: {e.__class__.__name__}: {e}") from e
    if not out_path.exists() or out_path.stat().st_size < 200:
        raise ConnectionError("o provedor de voz não devolveu áudio — tenta de novo")


def _duration_of(path: Path) -> float:
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format",
             str(path)], capture_output=True, text=True, timeout=20)
        import json
        return float(json.loads(out.stdout)["format"]["duration"])
    except Exception:
        return 0.0


def synthesize(text: str, voice_id: str, out_path: str | Path) -> dict:
    """Sintetiza 'text' com a persona e devolve {path, duration}."""
    txt = str(text or "").strip()
    if not txt:
        raise ValueError("o texto da narração não pode estar vazio")
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    _edge_synthesize(txt[:2000], voice_id, out)
    return {"path": str(out), "duration": _duration_of(out)}
