# -*- coding: utf-8 -*-
"""actions.py - As maos do assistente.

Executa as acoes no computador com pyautogui. Cada acao tem tratamento
de erros: se falhar, tenta uma forma alternativa; se voltar a falhar,
lanca AcaoFalhou para o cerebro decidir o que fazer.
"""
import os
import re
import subprocess
import sys
import time

import pyautogui

from config import CONFIG
from safety import STOP_EVENT, log_action

# Mover o rato para um canto do ecra tambem para tudo (redundancia de seguranca)
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.3

# Nomes comuns de programas no Windows
PROGRAMAS = {
    "notepad": "notepad.exe",
    "bloco de notas": "notepad.exe",
    "calculadora": "calc.exe",
    "calculator": "calc.exe",
    "calc": "calc.exe",
    "paint": "mspaint.exe",
    "cmd": "cmd.exe",
    "consola": "cmd.exe",
    "explorer": "explorer.exe",
    "explorador": "explorer.exe",
    "explorador de ficheiros": "explorer.exe",
    "definicoes": "ms-settings:",
    "settings": "ms-settings:",
}

# Padrao que indica que o texto a escrever parece ter credenciais
_PADRAO_SECRETO = re.compile(r"(?i)(password|palavra-passe|senha|pass)\s*[:=]")


class AcaoFalhou(Exception):
    """A acao nao conseguiu ser executada nem na segunda tentativa."""


def _escala():
    return max(float(CONFIG.get("SCREEN_SCALE", 0.6)), 0.01)


def _converter(x, y):
    """Converte coordenadas da imagem reduzida para coordenadas reais do ecra."""
    return int(round(x / _escala())), int(round(y / _escala()))


def _parado():
    if STOP_EVENT.is_set():
        raise AcaoFalhou("Paragem de emergencia ativa.")


def executar(acao):
    """Executa uma acao validada. Levanta AcaoFalhou se nao conseguir."""
    tipo = acao["type"]
    log_action("ACAO", str(acao))
    _parado()
    try:
        if tipo == "click":
            _clique(acao, cliques=1)
        elif tipo == "double_click":
            _clique(acao, cliques=2)
        elif tipo == "right_click":
            _clique_direito(acao)
        elif tipo == "drag":
            _arrastar(acao)
        elif tipo == "type":
            _escrever(acao)
        elif tipo == "hotkey":
            _atalho(acao)
        elif tipo == "scroll":
            _rolar(acao)
        elif tipo == "open":
            _abrir(acao)
        elif tipo == "wait":
            _esperar(acao)
        else:
            raise AcaoFalhou("Acao nao executavel: %s" % tipo)
    except AcaoFalhou:
        raise
    except Exception as e:
        # Primeira falha: pausa curta e tenta uma forma alternativa
        time.sleep(0.6)
        _parado()
        try:
            _tentar_de_novo(tipo, acao)
        except Exception as e2:
            raise AcaoFalhou("%s | segunda tentativa tambem falhou: %s" % (e, e2))


def _clique(acao, cliques):
    x, y = _converter(acao["x"], acao["y"])
    pyautogui.moveTo(x, y, duration=0.2)
    pyautogui.click(x, y, clicks=cliques, interval=0.1 if cliques > 1 else 0)


def _clique_direito(acao):
    x, y = _converter(acao["x"], acao["y"])
    pyautogui.moveTo(x, y, duration=0.2)
    pyautogui.click(x, y, button="right")


def _arrastar(acao):
    x1, y1 = _converter(acao["x1"], acao["y1"])
    x2, y2 = _converter(acao["x2"], acao["y2"])
    pyautogui.moveTo(x1, y1, duration=0.3)
    pyautogui.dragTo(x2, y2, duration=0.5, button="left")


def _escrever(acao):
    _parado()
    texto = acao["texto"]
    if _PADRAO_SECRETO.search(texto):
        raise AcaoFalhou("Recusado: o texto parece conter uma palavra-passe.")
    try:
        import pyperclip
        pyperclip.copy(texto)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.2)
    except Exception:
        # Alternativa sem area de transferencia (pode falhar com acentos)
        pyautogui.typewrite(texto, interval=0.03)


def _atalho(acao):
    _parado()
    teclas = [k.strip() for k in str(acao["teclas"]).split("+") if k.strip()]
    if not teclas:
        raise AcaoFalhou("Atalho vazio.")
    pyautogui.hotkey(*teclas)


def _rolar(acao):
    _parado()
    cliques = int(acao.get("cliques", 5))
    fator = -1 if acao["direcao"] == "baixo" else 1
    pyautogui.scroll(120 * fator * cliques)


def _abrir(acao):
    _parado()
    nome = str(acao["programa"]).strip().lower()
    alvo = PROGRAMAS.get(nome, acao["programa"])
    if sys.platform == "win32":
        try:
            os.startfile(alvo)
        except Exception:
            subprocess.Popen(alvo, shell=True)
    else:
        subprocess.Popen([alvo])
    time.sleep(1.5)  # dar tempo a janela para abrir


def _esperar(acao):
    _parado()
    time.sleep(min(int(acao["segundos"]), 10))


def _tentar_de_novo(tipo, acao):
    """Segunda tentativa, com metodos alternativos aos originais."""
    if tipo in ("click", "double_click", "right_click"):
        x, y = _converter(acao["x"], acao["y"])
        pyautogui.moveTo(x, y, duration=0.3)
        pyautogui.mouseDown()
        time.sleep(0.05)
        pyautogui.mouseUp()
        if tipo == "double_click":
            pyautogui.click(clicks=2)
        elif tipo == "right_click":
            pyautogui.click(button="right")
    elif tipo == "type":
        pyautogui.typewrite(acao["texto"], interval=0.05)
    elif tipo == "hotkey":
        teclas = [k.strip() for k in str(acao["teclas"]).split("+") if k.strip()]
        for tecla in teclas:
            pyautogui.keyDown(tecla)
        time.sleep(0.1)
        for tecla in reversed(teclas):
            pyautogui.keyUp(tecla)
    elif tipo == "open":
        subprocess.Popen(str(acao["programa"]), shell=True)
        time.sleep(2.0)
    elif tipo == "scroll":
        pyautogui.scroll(-120 * int(acao.get("cliques", 5)) * (1 if acao["direcao"] == "cima" else -1))
    else:
        raise AcaoFalhou("Sem alternativa para %s" % tipo)
