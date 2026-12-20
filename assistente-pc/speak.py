# -*- coding: utf-8 -*-
"""speak.py - A voz do assistente.

Fala em portugues de Portugal com edge-tts (gratuito, usa a voz Duarte
ou Raquel). Pode ser silenciado pela interface. Tem fallback offline
com pyttsx3 se a Internet falhar.
"""
import ctypes
import os
import subprocess
import sys
import tempfile
import threading

from config import CONFIG
from safety import log_action

_mudo = threading.Event()


def alternar_mudo(mudo):
    """Ativa ou desativa o silencio."""
    if mudo:
        _mudo.set()
    else:
        _mudo.clear()


def esta_mudo():
    return _mudo.is_set()


def falar(texto):
    """Fala uma frase curta em segundo plano (nao bloqueia a app)."""
    if not texto or esta_mudo() or not CONFIG["VOICE_ENABLED"]:
        return
    threading.Thread(target=_falar_em_fundo, args=(texto,), daemon=True).start()


def _falar_em_fundo(texto):
    try:
        if CONFIG["TTS_PROVIDER"] == "edge":
            _falar_edge(texto)
        else:
            _falar_pyttsx3(texto)
    except Exception as e:
        log_action("AVISO", "TTS falhou (%s), a tentar voz offline." % e)
        try:
            _falar_pyttsx3(texto)
        except Exception as e2:
            log_action("AVISO", "TTS offline tambem falhou: %s" % e2)


def _falar_edge(texto):
    import asyncio
    import edge_tts

    caminho = os.path.join(tempfile.gettempdir(), "assistente_voz.mp3")

    async def gerar():
        comunicacao = edge_tts.Communicate(texto, CONFIG["TTS_VOICE"])
        await comunicacao.save(caminho)

    asyncio.run(gerar())
    _tocar_mp3(caminho)


def _tocar_mp3(caminho):
    if sys.platform == "win32":
        mci = ctypes.windll.winmm
        mci.mciSendStringW("close voz", None, 0, 0)
        mci.mciSendStringW('open "%s" type mpegvideo alias voz' % caminho, None, 0, 0)
        mci.mciSendStringW("play voz wait", None, 0, 0)
        mci.mciSendStringW("close voz", None, 0, 0)
    elif sys.platform == "darwin":
        subprocess.run(["afplay", caminho], check=False)
    else:
        subprocess.run(["mpg123", "-q", caminho], check=False)


def _falar_pyttsx3(texto):
    import pyttsx3
    motor = pyttsx3.init()
    for voz in motor.getProperty("voices"):
        if "pt" in (voz.id + voz.name).lower():
            motor.setProperty("voice", voz.id)
            break
    motor.setProperty("rate", 175)
    motor.say(texto)
    motor.runAndWait()
