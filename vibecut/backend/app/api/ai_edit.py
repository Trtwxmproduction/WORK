"""VibeCut AI (Fase 5) — assistente de edição: análise, comandos, transcrição, tradução.

Reutiliza os providers/.env do módulo `ai` existente. O motor local de
comandos funciona SEMPRE (offline); o LLM é opcional.
"""
import json
import os
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..core import analyze, speech
from ..core.ai_edit import apply_operations, parse_command
from .ai import DEFAULT_MODELS, _load_env, _post
from .media import resolve_asset

router = APIRouter()

OPS_DOC = """Operações válidas (JSON array, só isso):
[{"op":"remove_silences"},
 {"op":"set_transitions","type":"fade|fadegrays|zoomin|wipeleft|dissolve|...","dur":0.5},
 {"op":"apply_filters","filters":{"curve":"curvaS","contrast":1.1,"saturation":1.05,"vDenoise":0.5,"temperature":20,"autoWB":1}},
 {"op":"audio_denoise"},
 {"op":"auto_subtitles","style":"tiktok|cinema|bonito"},
 {"op":"translate_subtitles","target":"en|nl|pt"},
 {"op":"add_music","volume":0.35},
 {"op":"speed","value":1.5},
 {"op":"trim_to","seconds":30}]"""

_AI_SYS = ("És o assistente de edição VibeCut AI. Converte a instrução do utilizador "
           "APENAS num array JSON de operações (sem texto extra). Documentação:\n"
           + OPS_DOC)


def _asset_path(asset_id: str) -> tuple[dict, Path]:
    a, path = resolve_asset(asset_id)
    if not a or not path or not Path(path).exists():
        raise HTTPException(404, "asset não encontrado")
    return a, Path(path)


def _extract_ops(txt: str) -> list[dict] | None:
    import re
    m = re.search(r"\[.*\]", txt, re.S)
    if not m:
        return None
    try:
        ops = json.loads(m.group(0))
        return ops if isinstance(ops, list) else None
    except Exception:
        return None


PROVIDERS = ["anthropic", "openai", "groq", "openrouter", "gemini"]


def llm_ops(instruction: str) -> list[dict] | None:
    """Converte instrução em operações via LLM (se houver chave). None = fallback local."""
    prompt = f"Instrução: {instruction}\nDevolve só o array JSON."
    env = {**os.environ, **_load_env()}
    for provider in PROVIDERS:
        key = env.get({"anthropic": "ANTHROPIC_API_KEY",
                       "openai": "OPENAI_API_KEY",
                       "groq": "GROQ_API_KEY",
                       "openrouter": "OPENROUTER_API_KEY",
                       "gemini": "GEMINI_API_KEY"}[provider]) or ""
        if not key:
            continue
        try:
            if provider == "anthropic":
                data = _post("https://api.anthropic.com/v1/messages",
                             {"x-api-key": key, "anthropic-version": "2023-06-01"},
                             {"model": DEFAULT_MODELS[provider], "max_tokens": 1024,
                              "system": _AI_SYS,
                              "messages": [{"role": "user", "content": prompt}]})
                return _extract_ops("".join(b.get("text", "") for b in data.get("content", [])))
            if provider in ("openai", "groq", "openrouter"):
                urls = {"openai": "https://api.openai.com/v1/chat/completions",
                        "groq": "https://api.groq.com/openai/v1/chat/completions",
                        "openrouter": "https://openrouter.ai/api/v1/chat/completions"}
                data = _post(urls[provider], {"Authorization": f"Bearer {key}"},
                             {"model": DEFAULT_MODELS[provider],
                              "messages": [{"role": "system", "content": _AI_SYS},
                                           {"role": "user", "content": prompt}]})
                return _extract_ops(data["choices"][0]["message"]["content"])
            if provider == "gemini":
                data = _post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{DEFAULT_MODELS[provider]}:generateContent?key={key}", {},
                    {"contents": [{"parts": [{"text": _AI_SYS + "\n\n" + prompt}]}]})
                return _extract_ops(data["candidates"][0]["content"]["parts"][0]["text"])
        except Exception:
            continue
    return None


# ---------------------------------------------------------------------------
# Análise de vídeo (cenas, silêncios, nível de áudio)
# ---------------------------------------------------------------------------

class AnalyzeIn(BaseModel):
    assetId: str
    sceneThreshold: float = 0.3
    silenceDb: float = -35.0


@router.post("/analyze")
def analyze_video(body: AnalyzeIn):
    a, path = _asset_path(body.assetId)
    duration = analyze.media_duration(path)
    scenes = analyze.detect_scenes(path, body.sceneThreshold)
    silences = analyze.detect_silences(path, body.silenceDb)
    level = analyze.audio_level(path)
    return {
        "assetId": body.assetId, "duration": duration,
        "scenes": scenes, "silences": silences, "audioLevel": level,
        "suggestedCuts": analyze.suggest_cuts(scenes, silences, duration),
    }


# ---------------------------------------------------------------------------
# Comando em linguagem natural → operações → nova timeline
# ---------------------------------------------------------------------------

class CommandIn(BaseModel):
    timeline: dict
    text: str
    analysis: dict = {}      # {silences, scenes, duration}
    segments: list = []      # transcrição (para legendas automáticas)
    subtitleStyle: dict = {} # estilo das legendas
    musicAsset: dict | None = None
    useLLM: bool = True


@router.post("/command")
def ai_command(body: CommandIn):
    ops, source = None, "local"
    if body.useLLM:
        ops = llm_ops(body.text)
        if ops:
            source = "llm"
    if not ops:
        ops = parse_command(body.text)
    if not ops:
        return {"timeline": body.timeline, "ops": [], "changes": [], "source": source,
                "detail": ["Não reconheci nenhum comando — tenta: «remove os "
                           "silêncios», «adiciona legendas animadas», «transições "
                           "cinematográficas», «filtro de cinema», «traduz para "
                           "inglês», «anúncio de 30 segundos», «remove ruído»."]}
    ctx = {
        "silences": body.analysis.get("silences", []),
        "scenes": body.analysis.get("scenes", []),
        "duration": body.analysis.get("duration", 0),
        "segments": body.segments,
        "subtitle_style": body.subtitleStyle,
        "music_asset": body.musicAsset,
    }
    new_tl, changes = apply_operations(body.timeline, ops, ctx)
    return {"timeline": new_tl, "ops": ops, "changes": changes, "source": source}


# ---------------------------------------------------------------------------
# Transcrição automática (faster-whisper, offline)
# ---------------------------------------------------------------------------

class TranscribeIn(BaseModel):
    assetId: str
    language: str | None = None   # pt | nl | en | None = auto
    modelSize: str = "small"


@router.post("/transcribe")
def transcribe(body: TranscribeIn):
    a, path = _asset_path(body.assetId)
    if a.get("type") == "audio" or a.get("hasAudio", True):
        try:
            return speech.transcribe(path, body.language, body.modelSize)
        except Exception as e:
            raise HTTPException(500, f"transcrição falhou: {e}")
    raise HTTPException(400, "o asset não tem faixa de áudio")


# ---------------------------------------------------------------------------
# Tradução (Argos, offline)
# ---------------------------------------------------------------------------

class TranslateIn(BaseModel):
    texts: list[str]
    fromLang: str = "pt"
    toLang: str = "en"


@router.post("/translate")
def translate(body: TranslateIn):
    try:
        out = speech.translate_texts(body.texts, body.fromLang, body.toLang)
    except LookupError:
        raise HTTPException(501, "pacote de tradução não disponível para este par de línguas")
    except Exception as e:
        raise HTTPException(500, f"tradução falhou: {e}")
    return {"translations": out, "from": body.fromLang, "to": body.toLang}
