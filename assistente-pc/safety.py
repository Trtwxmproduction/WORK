# -*- coding: utf-8 -*-
"""safety.py - Regras de seguranca obrigatorias do assistente.

- Paragem de emergencia global: premir Esc 3 vezes seguidas interrompe tudo.
- Deteccao de acoes sensiveis que exigem confirmacao do utilizador.
- Limites maximos de passos e de tempo por tarefa.
- Registo (log) de todas as acoes, nunca guardando palavras-passe
  nem dados bancarios vistos no ecra.
"""
import datetime
import os
import re
import threading
import time

from config import CONFIG

# Evento global: quando ativo, TODAS as acoes param de imediato.
STOP_EVENT = threading.Event()

_PASTA_RAIZ = os.path.dirname(os.path.abspath(__file__))
PASTA_LOGS = os.path.join(_PASTA_RAIZ, "logs")
PASTA_CAPTURAS = os.path.join(_PASTA_RAIZ, "captures")

# Palavras que indicam uma acao sensivel (exige confirmacao)
_PALAVRAS_SENSIVEIS = [
    "apagar", "eliminar", "deletar", "formatar", "limpar",
    "enviar", "mandar", "responder", "email", "e-mail", "mensagem", "whatsapp",
    "pagar", "pagamento", "comprar", "transferencia", "transferência", "banco", "bancario", "mbway",
    "instalar", "desinstalar", "setup", "instalador",
    "palavra-passe", "password", "senha",
    "definicoes", "definições", "configuracoes do sistema", "registry", "registo do windows", "bios",
]


class ParagemEmergencia(Exception):
    """Lancada quando o utilizador ativa a paragem de emergencia."""


class LimiteAtingido(Exception):
    """Lancada quando a tarefa excede o limite de passos ou de tempo."""


def _criar_pastas():
    os.makedirs(PASTA_LOGS, exist_ok=True)
    os.makedirs(PASTA_CAPTURAS, exist_ok=True)


def captures_dir():
    _criar_pastas()
    return PASTA_CAPTURAS


def logs_dir():
    _criar_pastas()
    return PASTA_LOGS


def _sem_secretos(texto):
    """Remove palavras-passe, cartoes e IBAN do texto antes de o guardar no log."""
    if not texto:
        return ""
    t = str(texto)
    t = re.sub(r"(?i)(password|palavra-passe|senha|pass)\s*[:=]\s*\S+", r"\1: ***", t)
    t = re.sub(r"\b(?:\d[ -]*?){13,19}\b", "***NUMERO***", t)          # cartoes / referencias
    t = re.sub(r"(?i)\bPT\s?50(?:\s?\d{4}){5}\s?\d{3}\b", "***IBAN***", t)
    return t


def log_action(tipo, detalhe=""):
    """Escreve uma linha no registo de acoes (logs/acoes.log)."""
    _criar_pastas()
    agora = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    linha = "%s | %-12s | %s" % (agora, tipo, _sem_secretos(detalhe))
    try:
        with open(os.path.join(PASTA_LOGS, "acoes.log"), "a", encoding="utf-8") as f:
            f.write(linha + "\n")
    except Exception:
        pass  # nunca deixar o registo quebrar o assistente


def apagar_registos():
    """Apaga todos os logs e capturas guardados localmente."""
    apagados = 0
    for pasta in (PASTA_LOGS, PASTA_CAPTURAS):
        if os.path.isdir(pasta):
            for nome in os.listdir(pasta):
                try:
                    os.remove(os.path.join(pasta, nome))
                    apagados += 1
                except Exception:
                    pass
    return apagados


def e_acao_sensivel(texto):
    """Devolve True se o pedido ou a acao parece sensivel e exige confirmacao."""
    t = (texto or "").lower()
    return any(p in t for p in _PALAVRAS_SENSIVEIS)


def instalar_paragem_emergencia():
    """Regista o detetor global de Esc 3 vezes seguidas."""
    try:
        import keyboard
        estado = {"vezes": 0, "t": 0.0}

        def ao_pressionar(evento):
            if getattr(evento, "name", "") == "esc":
                agora = time.time()
                if agora - estado["t"] < 1.5:
                    estado["vezes"] += 1
                else:
                    estado["vezes"] = 1
                estado["t"] = agora
                if estado["vezes"] >= 3:
                    STOP_EVENT.set()
                    log_action("EMERGENCIA", "Paragem de emergencia ativada (Esc x3)")

        keyboard.on_press(ao_pressionar)
    except Exception as e:
        log_action("AVISO", "Paragem de emergencia global indisponivel: %s" % e)


def verificar_limites(passo, inicio):
    """Garante os limites de passos e de tempo; levanta excecoes se excederem."""
    if STOP_EVENT.is_set():
        raise ParagemEmergencia()
    if passo >= CONFIG["MAX_STEPS"]:
        raise LimiteAtingido("Limite de %d passos atingido." % CONFIG["MAX_STEPS"])
    if time.time() - inicio > CONFIG["TASK_TIMEOUT"]:
        raise LimiteAtingido("Limite de %d segundos atingido." % CONFIG["TASK_TIMEOUT"])
