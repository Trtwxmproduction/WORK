# -*- coding: utf-8 -*-
"""brain.py - O cerebro do assistente.

Manda ao modelo com visao: a captura de ecra, o pedido do utilizador e o
historico dos passos. Recebe de volta UMA acao em JSON estruturado e
valida-a antes de a devolver. A chave da API vem sempre do .env.
"""
import json

from config import CONFIG
from safety import log_action
from vision import imagem_para_base64

CRASES = chr(96) * 3  # tres crases, caso o modelo as use para cercar o JSON

ESQUEMA = """Eres o cerebro de um assistente de computador para Windows. Ves uma captura de ecra.
O utilizador fez um pedido. Decide a PROXIMA acao (uma so) e responde APENAS com um objeto JSON valido, sem mais texto.
Formato exato:
{"thought": "raciocinio curto", "say": "frase curta em portugues de Portugal para dizer em voz alta", "action": {...}}

Tipos de action e campos obrigatorios:
- click / double_click / right_click: {"type": "...", "x": <int>, "y": <int>} coordenadas em pixeis NA IMAGEM que recebes.
- drag: {"type": "drag", "x1": <int>, "y1": <int>, "x2": <int>, "y2": <int>}
- type: {"type": "type", "texto": "..."}
- hotkey: {"type": "hotkey", "teclas": "ctrl+s"}
- scroll: {"type": "scroll", "direcao": "cima" ou "baixo", "cliques": <int>}
- open: {"type": "open", "programa": "notepad"}
- wait: {"type": "wait", "segundos": <int, maximo 10>}
- done: {"type": "done", "resumo": "..."} quando o pedido ja esta CONCLUIDO e confirmado no ecra.
- fail: {"type": "fail", "motivo": "..."} se for impossivel.

Regras:
- Nunca digas que algo ficou feito sem o confirmares no ecra.
- Prefere o menu Iniciar / pesquisa do Windows para abrir programas.
- Prefere atalhos de teclado a muitos cliques.
- Se houver "erro_anterior", tenta uma abordagem DIFERENTE.
- Nunca escrevas palavras-passe nem dados bancarios."""


class AcaoInvalida(Exception):
    """O modelo devolveu algo que nao e uma acao valida."""


# Campos obrigatorios por tipo de acao
CAMPOS = {
    "click": ["x", "y"],
    "double_click": ["x", "y"],
    "right_click": ["x", "y"],
    "drag": ["x1", "y1", "x2", "y2"],
    "type": ["texto"],
    "hotkey": ["teclas"],
    "scroll": ["direcao"],
    "open": ["programa"],
    "wait": ["segundos"],
    "done": ["resumo"],
    "fail": ["motivo"],
}


def _cliente():
    from openai import OpenAI
    return OpenAI(api_key=CONFIG["API_KEY"],
                  base_url=CONFIG["API_BASE_URL"] or None)


def _instrucao(pedido, historico, erro_anterior):
    partes = ["Pedido do utilizador: " + pedido]
    if historico:
        partes.append("Passos ja feitos: " + json.dumps(historico[-8:], ensure_ascii=False))
    if erro_anterior:
        partes.append("erro_anterior: " + erro_anterior + " (tenta outra abordagem)")
    partes.append("Responde so com o JSON.")
    return "\n".join(partes)


def _extrair_json(texto):
    t = (texto or "").strip()
    if t.startswith(CRASES):
        t = t.strip(chr(96))
        if t.lower().startswith("json"):
            t = t[4:]
    inicio = t.find("{")
    fim = t.rfind("}")
    if inicio == -1 or fim == -1 or fim <= inicio:
        raise AcaoInvalida("A resposta do modelo nao tem JSON.")
    try:
        return json.loads(t[inicio:fim + 1])
    except json.JSONDecodeError as e:
        raise AcaoInvalida("JSON invalido do modelo: %s" % e)


def _validar(dados):
    """Confirma que o JSON tem o formato esperado e normaliza a acao."""
    if not isinstance(dados, dict) or "action" not in dados:
        raise AcaoInvalida("Falta o campo 'action'.")
    acao = dados["action"]
    if not isinstance(acao, dict) or acao.get("type") not in CAMPOS:
        raise AcaoInvalida("Tipo de acao invalido: %s" % acao.get("type") if isinstance(acao, dict) else acao)
    tipo = acao["type"]
    for campo in CAMPOS[tipo]:
        if campo not in acao:
            raise AcaoInvalida("Falta o campo '%s' na acao %s." % (campo, tipo))
    if tipo in ("click", "double_click", "right_click", "drag"):
        for campo in CAMPOS[tipo]:
            if not isinstance(acao[campo], (int, float)):
                raise AcaoInvalida("Coordenada '%s' nao e numerica." % campo)
    if tipo == "wait":
        acao["segundos"] = max(1, min(int(acao["segundos"]), 10))
    if tipo == "type":
        acao["texto"] = str(acao["texto"])[:500]
    if tipo == "hotkey":
        acao["teclas"] = str(acao["teclas"])[:80]
    if tipo == "scroll":
        if acao.get("direcao") not in ("cima", "baixo"):
            raise AcaoInvalida("Direcao de scroll invalida.")
        acao["cliques"] = max(1, min(int(acao.get("cliques", 5)), 10))

    saida = dict(acao)
    saida["thought"] = str(dados.get("thought", ""))[:300]
    saida["say"] = str(dados.get("say", ""))[:300]
    return saida


def decidir_proxima_acao(imagem, pedido, historico, erro_anterior=""):
    """Pede ao modelo a proxima acao e devolve-a validada. Tenta 2 vezes."""
    cliente = _cliente()
    conteudo = [
        {"type": "text", "text": _instrucao(pedido, historico, erro_anterior)},
        {"type": "image_url", "image_url": {
            "url": "data:image/jpeg;base64," + imagem_para_base64(imagem)
        }},
    ]
    ultima = ""
    for tentativa in (1, 2):
        try:
            resposta = cliente.chat.completions.create(
                model=CONFIG["MODEL"],
                messages=[
                    {"role": "system", "content": ESQUEMA},
                    {"role": "user", "content": conteudo},
                ],
                temperature=0,
                max_tokens=600,
            )
            texto = resposta.choices[0].message.content or ""
            return _validar(_extrair_json(texto))
        except AcaoInvalida as e:
            ultima = str(e)
            log_action("AVISO", "Cerebro devolveu acao invalida (tentativa %d): %s" % (tentativa, e))
        except Exception as e:
            ultima = "Falha ao contactar o modelo: %s" % e
            log_action("AVISO", ultima)
    raise AcaoInvalida(ultima)
