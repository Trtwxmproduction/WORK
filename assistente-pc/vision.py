# -*- coding: utf-8 -*-
"""vision.py - A visao do assistente.

Captura o ecra com mss, reduz o tamanho para poupar custos da API,
guarda as capturas e compara o ecra antes/depois de cada acao.
"""
import base64
import io
import os
import time

import mss
from PIL import Image

from config import CONFIG
from safety import captures_dir, log_action


def capturar_ecra(guardar=True, etiqueta=""):
    """Captura o ecra inteiro. Devolve (imagem PIL, caminho do ficheiro)."""
    with mss.mss() as sct:
        monitor = sct.monitors[0]  # ecra inteiro (todos os monitores juntos)
        tiro = sct.grab(monitor)
        img = Image.frombytes("RGB", tiro.size, tiro.bgra, "raw", "BGRX")

    escala = float(CONFIG.get("SCREEN_SCALE", 0.6))
    if escala < 1.0:
        novo_tamanho = (max(1, int(img.width * escala)), max(1, int(img.height * escala)))
        img = img.resize(novo_tamanho, Image.LANCZOS)

    caminho = None
    if guardar:
        nome = time.strftime("%Y%m%d-%H%M%S")
        if etiqueta:
            nome += "-" + etiqueta
        caminho = os.path.join(captures_dir(), nome + ".png")
        try:
            img.save(caminho)
        except Exception:
            caminho = None
    return img, caminho


def imagem_para_base64(img):
    """Converte a imagem para base64 JPEG (mais leve que PNG para a API)."""
    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=70)
    return base64.b64encode(buffer.getvalue()).decode("utf-8")


def ecras_diferentes(img_a, img_b):
    """Comparacao simples: percentagem de pixeis que mudaram (0 a 100)."""
    a = img_a.convert("L").resize((256, 144))
    b = img_b.convert("L").resize((256, 144))
    pa = list(a.getdata())
    pb = list(b.getdata())
    diferentes = sum(1 for x, y in zip(pa, pb) if abs(x - y) > 20)
    return diferentes / len(pa) * 100.0
