# -*- coding: utf-8 -*-
"""config.py - Le as definicoes do ficheiro .env.

A chave da API NUNCA fica no codigo: fica no ficheiro .env ou numa
variavel de ambiente do Windows. Este modulo le tudo uma unica vez.
"""
import os

from dotenv import load_dotenv

# Carrega o ficheiro .env que estiver na pasta do projeto
load_dotenv()

CONFIG = {
    # --- Modelo com visao (o cerebro) ---
    "API_KEY": os.getenv("API_KEY", ""),
    "API_BASE_URL": os.getenv("API_BASE_URL", "https://api.openai.com/v1"),
    "MODEL": os.getenv("MODEL", "gpt-4o-mini"),

    # --- Voz ---
    "VOICE_ENABLED": os.getenv("VOICE_ENABLED", "1") == "1",
    "TTS_PROVIDER": os.getenv("TTS_PROVIDER", "edge"),          # edge | pyttsx3
    "TTS_VOICE": os.getenv("TTS_VOICE", "pt-PT-DuarteNeural"),  # voz em portugues de Portugal
    "STT_PROVIDER": os.getenv("STT_PROVIDER", "api"),           # api | local (faster-whisper)

    # --- Atalhos ---
    "HOTKEY": os.getenv("HOTKEY", "ctrl+alt+space"),
    "EMERGENCY_KEY": os.getenv("EMERGENCY_KEY", "esc"),

    # --- Limites de seguranca ---
    "MAX_STEPS": int(os.getenv("MAX_STEPS", "30")),
    "TASK_TIMEOUT": int(os.getenv("TASK_TIMEOUT", "300")),  # segundos

    # --- Visao ---
    "SCREEN_SCALE": float(os.getenv("SCREEN_SCALE", "0.6")),  # reduz a captura para poupar custo

    # --- Modo de funcionamento ---
    "SUGGEST_ONLY": os.getenv("SUGGEST_ONLY", "0") == "1",  # 1 = so sugerir, nunca executar
    "LANGUAGE": os.getenv("LANGUAGE", "pt-PT"),
}
