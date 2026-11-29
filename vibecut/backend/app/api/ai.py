"""VibeCut — Assistente IA: liga ao Claude, ChatGPT, Groq, OpenRouter, Gemini…

As chaves ficam SEMPRE no ficheiro backend/.env (nunca no browser).
Só precisas de ligação à internet quando usares o assistente.
"""
import json
import os
import urllib.error
import urllib.request

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..core.paths import BACKEND

router = APIRouter()

# o .env é relido a cada pedido — permite colar/alterar chaves com o
# servidor já em execução (o editor abre o browser automaticamente)
_envfile = BACKEND / ".env"


def _load_env() -> dict:
    env: dict = {}
    if _envfile.exists():
        try:
            lines = _envfile.read_text(encoding="utf-8").splitlines()
        except OSError:
            return env
        for line in lines:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                k, v = k.strip(), v.strip().strip('"').strip("'")
                if k and v:
                    env[k] = v
                    os.environ.setdefault(k, v)
    return env

ENV_KEYS = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "groq": "GROQ_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "gemini": "GEMINI_API_KEY",
}
DEFAULT_MODELS = {
    "anthropic": "claude-sonnet-4-20250514",
    "openai": "gpt-4o-mini",
    "groq": "llama-3.3-70b-versatile",
    "openrouter": "openai/gpt-4o-mini",
    "gemini": "gemini-2.0-flash",
}


def key_for(provider: str) -> str:
    k = _load_env().get(ENV_KEYS[provider]) or os.environ.get(ENV_KEYS[provider]) or ""
    if not k:
        raise HTTPException(400, f"Sem chave {ENV_KEYS[provider]} — adiciona ao ficheiro backend/.env")
    return k


def _post(url: str, headers: dict, body: dict) -> dict:
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", **headers}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            err = json.loads(e.read().decode())
            detail = (err.get("error", {}) or {}).get("message") or err.get("message") or ""
        except Exception:
            pass
        raise RuntimeError(f"{e} {detail}".strip()) from None


class ChatIn(BaseModel):
    provider: str = "anthropic"
    prompt: str
    system: str = ""


@router.post("/chat")
def chat(body: ChatIn):
    p = body.provider
    if p not in DEFAULT_MODELS:
        raise HTTPException(400, "Fornecedor desconhecido")
    try:
        if p == "anthropic":
            data = _post(
                "https://api.anthropic.com/v1/messages",
                {"x-api-key": key_for(p), "anthropic-version": "2023-06-01"},
                {"model": DEFAULT_MODELS[p], "max_tokens": 2048,
                 "system": body.system or "Responde sempre em português europeu, de forma prática.",
                 "messages": [{"role": "user", "content": body.prompt}]},
            )
            return {"text": "".join(b.get("text", "") for b in data.get("content", [])).strip()}
        if p in ("openai", "groq", "openrouter"):
            urls = {
                "openai": "https://api.openai.com/v1/chat/completions",
                "groq": "https://api.groq.com/openai/v1/chat/completions",
                "openrouter": "https://openrouter.ai/api/v1/chat/completions",
            }
            data = _post(
                urls[p], {"Authorization": f"Bearer {key_for(p)}"},
                {"model": DEFAULT_MODELS[p],
                 "messages": ([{"role": "system", "content": body.system}] if body.system else [])
                 + [{"role": "user", "content": body.prompt}]},
            )
            return {"text": data["choices"][0]["message"]["content"].strip()}
        if p == "gemini":
            data = _post(
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{DEFAULT_MODELS[p]}:generateContent?key={key_for(p)}",
                {},
                {"contents": [{"parts": [{"text": (body.system + "\n\n" if body.system else "") + body.prompt}]}]},
            )
            return {"text": data["candidates"][0]["content"]["parts"][0]["text"].strip()}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(502, f"Erro a contactar {p}: {e}")


@router.get("/status")
def status():
    env = _load_env()
    return {"providers": [p for p in ENV_KEYS
                          if env.get(ENV_KEYS[p]) or os.environ.get(ENV_KEYS[p])]}
