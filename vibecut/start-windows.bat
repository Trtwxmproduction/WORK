@echo off
chcp 65001 >nul
title VIBECUT BY TRTWXM
cd /d "%~dp0backend"

echo ============================================
echo   VIBECUT BY TRTWXM - arrancar editor
echo ============================================

where python >nul 2>&1
if errorlevel 1 (
  echo [ERRO] Python nao foi encontrado.
  echo        Instala em https://www.python.org/downloads/
  echo        e marca a opcao "Add Python to PATH" no instalador.
  pause
  exit /b 1
)

echo [1/3] A instalar dependencias (rapido da 2a vez em diante)...
python -m pip install -r requirements.txt --quiet
if errorlevel 1 (
  echo [ERRO] Falha ao instalar dependencias - verifica a ligacao a internet.
  pause
  exit /b 1
)

where ffmpeg >nul 2>&1
if errorlevel 1 (
  echo [AVISO] FFmpeg nao esta no PATH - a exportacao MP4 nao vai funcionar.
  echo         Descarrega de https://www.gyan.dev/ffmpeg/builds/ - build "full" -,
  echo         extrai e adiciona a pasta "bin" ao PATH do Windows.
)

echo [3/3] A arrancar em http://localhost:8557 - o navegador abre sozinho
echo.
echo Para FECHAR o VibeCut: fecha esta janela ou prime Ctrl+C.
python run.py
pause
