#!/usr/bin/env bash
# VIBECUT BY TRTWXM — arrancar no Mac ou Linux com um comando
set -e
cd "$(dirname "$0")/backend"

echo "============================================"
echo "  VIBECUT BY TRTWXM — arrancar editor"
echo "============================================"

if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERRO] Python 3 não encontrado — instala de https://www.python.org/downloads/"
  exit 1
fi

echo "[1/3] A instalar dependências (rápido da 2ª vez em diante)..."
python3 -m pip install -r requirements.txt --quiet \
  || python3 -m pip install -r requirements.txt --user --quiet

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "[AVISO] FFmpeg não está no PATH — a exportação MP4 não vai funcionar."
  echo "        Mac: brew install ffmpeg   |   Linux: sudo apt install ffmpeg"
fi

echo "[3/3] A arrancar em http://localhost:8557 (o navegador abre sozinho)"
echo ""
echo "Para FECHAR o VibeCut: fecha este terminal ou prime Ctrl+C."
python3 run.py
