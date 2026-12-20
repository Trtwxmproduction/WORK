# -*- coding: utf-8 -*-
"""listen.py - O ouvido do assistente.

Grava o microfone e transcreve com Whisper (pela API ou localmente com
faster-whisper). Tambem regista o atalho global para ativar a escuta.
"""
import os
import tempfile
import threading
import time
import wave

import numpy as np
import sounddevice as sd

from config import CONFIG
from safety import log_action

_TAXA = 16000        # amostras por segundo
_BLOCO = 1024        # tamanho de cada bloco gravado


def gravar_do_micro(max_segundos=15):
    """Grava do microfone ate 1.5 s de silencio (apos comecar a falar) ou limite.

    Devolve o caminho de um ficheiro WAV temporario.
    """
    blocos = []
    fim = threading.Event()
    estado = {"comecou": False, "ultimo_som": time.time()}

    def callback(indata, frames, tempo, status):
        bloco = indata.copy()
        blocos.append(bloco)
        rms = float(np.sqrt(np.mean(bloco.astype(np.float32) ** 2)))
        if rms > 300:  # detetou voz
            estado["comecou"] = True
            estado["ultimo_som"] = time.time()
        duracao = len(blocos) * _BLOCO / _TAXA
        if duracao >= max_segundos:
            fim.set()
        if estado["comecou"] and (time.time() - estado["ultimo_som"]) > 1.5:
            fim.set()  # 1.5 s de silencio depois de falar

    with sd.InputStream(samplerate=_TAXA, channels=1, dtype="int16",
                        blocksize=_BLOCO, callback=callback):
        fim.wait(timeout=max_segundos + 5)

    if not blocos:
        return None

    caminho = os.path.join(tempfile.gettempdir(), "assistente_pedido.wav")
    audio = np.concatenate(blocos, axis=0)
    with wave.open(caminho, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(_TAXA)
        f.writeframes(audio.tobytes())
    return caminho


def transcrever(caminho_wav):
    """Transcreve o audio para texto, em portugues ou ingles."""
    if not caminho_wav or not os.path.exists(caminho_wav):
        return ""
    if CONFIG["STT_PROVIDER"] == "local":
        return _transcrever_local(caminho_wav)
    return _transcrever_api(caminho_wav)


def _transcrever_api(caminho_wav):
    try:
        from openai import OpenAI
        cliente = OpenAI(api_key=CONFIG["API_KEY"],
                         base_url=CONFIG["API_BASE_URL"] or None)
        with open(caminho_wav, "rb") as f:
            resposta = cliente.audio.transcriptions.create(
                model="whisper-1", file=f, language=CONFIG["LANGUAGE"][:2]
            )
        return (resposta.text or "").strip()
    except Exception as e:
        log_action("AVISO", "Transcricao por API falhou: %s" % e)
        return _transcrever_local(caminho_wav)


def _transcrever_local(caminho_wav):
    try:
        from faster_whisper import WhisperModel
        modelo = WhisperModel("small", device="cpu", compute_type="int8")
        segmentos, _info = modelo.transcribe(caminho_wav, language=CONFIG["LANGUAGE"][:2])
        texto = " ".join(s.text for s in segmentos).strip()
        return texto
    except Exception as e:
        log_action("AVISO", "Transcricao local falhou: %s" % e)
        return ""


def instalar_atalho_global(callback):
    """Regista o atalho global (por defeito Ctrl+Alt+Espaco) para ouvir."""
    try:
        import keyboard
        keyboard.add_hotkey(CONFIG["HOTKEY"], callback, suppress=False)
    except Exception as e:
        log_action("AVISO", "Atalho global indisponivel: %s" % e)
