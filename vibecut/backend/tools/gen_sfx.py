#!/usr/bin/env python3
"""VibeCut — gerador de efeitos sonoros originais (sintese procedural).

Gera todos os WAV da biblioteca de SFX em backend/sfx/. Nenhum som e
copiado de terceiros: tudo e sintetizado localmente com a stdlib
(math, random, wave), por isso a biblioteca pode ser regenerada em
qualquer maquina sem downloads nem dependencias extra.

Uso:  python tools/gen_sfx.py          (a partir de backend/)
"""
import math
import random
import struct
import wave
from pathlib import Path

SR = 22050
OUT = Path(__file__).resolve().parent.parent / "sfx"
random.seed(42)


# ---------------------------------------------------------------- helpers
def silence(d):
    return [0.0] * int(d * SR)


def place(buf, sig, t, gain=1.0):
    i0 = int(t * SR)
    for i, v in enumerate(sig):
        j = i0 + i
        if 0 <= j < len(buf):
            buf[j] += v * gain


def tone(freq, d, vol=1.0, shape="sin"):
    n = int(d * SR)
    out = []
    for i in range(n):
        ph = 2 * math.pi * freq * i / SR
        if shape == "sin":
            v = math.sin(ph)
        elif shape == "square":
            v = 1.0 if math.sin(ph) >= 0 else -1.0
        else:  # saw
            v = 2.0 * (((i * freq) / SR) % 1.0) - 1.0
        out.append(v * vol)
    return out


def saw(freq, d, vol=1.0):
    n = int(d * SR)
    out = []
    for i in range(n):
        out.append((2.0 * (((i * freq) / SR) % 1.0) - 1.0) * vol)
    return out


def noise(d, vol=1.0):
    return [random.uniform(-1, 1) * vol for _ in range(int(d * SR))]


def lp(x, cutoff):
    a = 1.0 - math.exp(-2.0 * math.pi * cutoff / SR)
    s = 0.0
    out = []
    for v in x:
        s += a * (v - s)
        out.append(s)
    return out


def hp(x, cutoff):
    return [v - s for v, s in zip(x, lp(x, cutoff))]


def bp(x, lo, hi):
    return hp(lp(x, hi), lo)


def env_ar(x, a=0.005, r=None):
    """Attack/release simples em segundos."""
    n = len(x)
    na = max(1, int(a * SR))
    nr = max(1, int((r if r is not None else min(0.05, len(x) / SR / 4)) * SR))
    out = list(x)
    for i in range(min(na, n)):
        out[i] *= i / na
    for i in range(min(nr, n)):
        out[n - 1 - i] *= i / nr
    return out


def decay(x, k):
    """Multiplica por exp(-k*t)."""
    return [v * math.exp(-k * i / SR) for i, v in enumerate(x)]


def ping(freq, d, k=8.0, partials=((1, 1.0),), vol=1.0):
    n = int(d * SR)
    out = [0.0] * n
    for ratio, amp in partials:
        f = freq * ratio
        if f >= SR / 2:
            continue
        for i in range(n):
            out[i] += math.sin(2 * math.pi * f * i / SR) * amp
    return [v * vol * math.exp(-k * i / SR) for i, v in enumerate(out)]


def sweep(f0, f1, d, vol=1.0, shape="sin"):
    n = int(d * SR)
    out = []
    ph = 0.0
    for i in range(n):
        t = i / n
        f = f0 + (f1 - f0) * t
        ph += 2 * math.pi * f / SR
        if shape == "square":
            v = 1.0 if math.sin(ph) >= 0 else -1.0
        elif shape == "saw":
            v = 2.0 * ((ph / (2 * math.pi)) % 1.0) - 1.0
        else:
            v = math.sin(ph)
        out.append(v * vol)
    return out


def write(name, x, peak=0.8):
    m = max(1e-9, max(abs(v) for v in x))
    g = min(1.0, peak / m)
    p = OUT / name
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(b"".join(
            struct.pack("<h", int(max(-1.0, min(1.0, v * g)) * 32767)) for v in x))


# ------------------------------------------------------------- receitas
def steps(buf, t0, count, gap, click_d, click_vol, thud_f, thud_k, wood=False, jitter=0.03):
    for i in range(count):
        t = t0 + i * gap + random.uniform(-jitter, jitter)
        place(buf, decay(bp(noise(click_d, 1), 900, 5200), 90), t, click_vol)
        f = thud_f * random.uniform(0.9, 1.1)
        th = decay(tone(f, 0.14), thud_k)
        if wood:
            th = [a + b for a, b in zip(th, decay(tone(f * 2.76, 0.09), thud_k * 1.4))]
        place(buf, th, t + 0.004, click_vol * 1.4)


def build_all():
    OUT.mkdir(parents=True, exist_ok=True)

    # ---- camara -------------------------------------------------------
    x = silence(0.45)
    place(x, decay(bp(noise(0.004), 1500, 8000), 700), 0.0, 0.9)
    place(x, decay(tone(140, 0.05), 60), 0.002, 0.5)
    place(x, decay(bp(noise(0.02), 800, 6000), 200), 0.09, 0.7)
    write("camara_disparo.wav", x)

    x = silence(0.3)
    place(x, decay(bp(noise(0.003), 3000, 9000), 800), 0.0, 0.8)
    place(x, decay(tone(2400, 0.12), 30), 0.01, 0.12)
    write("camara_flash.wav", x)

    x = silence(0.35)
    for i, t in enumerate((0.0, 0.05, 0.11)):
        place(x, decay(bp(noise(0.008), 1000, 6000), 300), t, 0.6 - i * 0.1)
    place(x, decay(tone(180, 0.08), 40), 0.11, 0.4)
    write("camara_obturador.wav", x)

    x = silence(0.35)
    place(x, env_ar(tone(880, 0.16), 0.01, 0.04), 0.0, 0.5)
    place(x, decay(bp(noise(0.005), 1200, 7000), 500), 0.22, 0.5)
    write("camara_video_on.wav", x)

    x = silence(0.35)
    place(x, env_ar(tone(660, 0.16), 0.01, 0.04), 0.0, 0.5)
    place(x, decay(bp(noise(0.005), 1000, 6000), 500), 0.22, 0.5)
    write("camara_video_off.wav", x)

    x = silence(1.6)
    for t in (0.0, 0.4, 0.8):
        place(x, env_ar(tone(1000, 0.12), 0.005, 0.03), t, 0.5)
    place(x, env_ar(tone(1400, 0.5), 0.01, 0.1), 1.05, 0.6)
    write("camara_timer.wav", x)

    wh = lp(saw(95, 0.5, 0.4), 900)
    wh = [v * (0.7 + 0.3 * math.sin(2 * math.pi * 13 * i / SR)) for i, v in enumerate(wh)]
    x = silence(0.7)
    place(x, env_ar(wh, 0.05, 0.06), 0.0)
    place(x, decay(bp(noise(0.01), 1200, 6000), 400), 0.52, 0.6)
    write("camara_polariod.wav", x)

    # ---- tecnologia ----------------------------------------------------
    x = silence(1.0)
    for k in range(2):
        t = k * 0.45
        vib = [math.sin(2 * math.pi * 175 * i / SR) for i in range(int(0.22 * SR))]
        vib = [v * (1 if (int(i / SR * 40) % 2) else 0.35) for i, v in enumerate(vib)]
        place(x, lp(vib, 500), t, 0.5)
    write("tecnologia_telefone_vibrar.wav", x)

    x = silence(0.5)
    place(x, env_ar(tone(1318, 0.12), 0.005, 0.05), 0.0, 0.45)
    place(x, env_ar(tone(1046, 0.22), 0.005, 0.12), 0.11, 0.45)
    write("tecnologia_notificacao.wav", x)

    x = silence(1.1)
    t = 0.0
    for _ in range(14):
        place(x, decay(bp(noise(0.004), 1800, 8000), 600), t, random.uniform(0.25, 0.5))
        t += random.uniform(0.045, 0.11)
    write("tecnologia_teclado.wav", x)

    x = silence(0.2)
    place(x, env_ar(tone(1200, 0.05, 1, "square"), 0.002, 0.01), 0.0, 0.4)
    place(x, decay(tone(600, 0.04), 80), 0.02, 0.3)
    write("tecnologia_ligar.wav", x)

    x = silence(0.2)
    place(x, env_ar(tone(800, 0.05, 1, "square"), 0.002, 0.01), 0.0, 0.4)
    place(x, decay(tone(400, 0.04), 80), 0.02, 0.3)
    write("tecnologia_desligar.wav", x)

    x = silence(0.6)
    place(x, env_ar(sweep(600, 1400, 0.3), 0.01, 0.05), 0.0, 0.3)
    write("tecnologia_espiao.wav", x)

    # ---- passos e corpo --------------------------------------------------
    x = silence(2.4); steps(x, 0.05, 5, 0.44, 0.01, 0.55, 900, 55); write("passos_salto_alto_asfalto.wav", x)
    x = silence(2.4); steps(x, 0.05, 5, 0.44, 0.01, 0.5, 300, 22, wood=True); write("passos_salto_alto_madeira.wav", x)
    x = silence(2.8); steps(x, 0.05, 5, 0.52, 0.012, 0.4, 170, 26); write("passos_homem_asfalto.wav", x)
    x = silence(2.8); steps(x, 0.05, 5, 0.52, 0.012, 0.35, 210, 20, wood=True); write("passos_homem_madeira.wav", x)
    x = silence(2.2); steps(x, 0.05, 6, 0.33, 0.008, 0.35, 520, 50); write("passos_crianca.wav", x)
    x = silence(2.0); steps(x, 0.05, 7, 0.27, 0.012, 0.6, 240, 30); write("passos_corrida.wav", x)

    x = silence(2.6)
    for i in range(5):
        t = 0.05 + i * 0.5
        place(x, decay(bp(noise(0.05, 1), 300, 2500), 40), t, 0.35)
        place(x, decay(lp(noise(0.03, 1), 900), 60), t + 0.03, 0.3)
    write("passos_neve.wav", x)

    x = silence(2.6)
    for i in range(5):
        t = 0.05 + i * 0.5
        place(x, decay(tone(120, 0.12), 30), t, 0.45)
        place(x, decay(bp(noise(0.06), 500, 3000), 35), t + 0.01, 0.25)
    write("passos_terra.wav", x)

    x = silence(1.1)
    place(x, env_ar(bp(noise(0.35, 1), 400, 2500), 0.08, 0.15), 0.0, 0.35)
    place(x, decay(tone(950, 0.06), 60), 0.42, 0.6)
    place(x, decay(tone(150, 0.2), 18), 0.44, 0.7)
    write("salto_mulher_aterrissagem.wav", x)

    x = silence(1.1)
    place(x, env_ar(bp(noise(0.3, 1), 300, 2000), 0.08, 0.12), 0.0, 0.3)
    place(x, decay(tone(95, 0.3), 12), 0.38, 0.9)
    place(x, decay(bp(noise(0.04), 400, 3000), 70), 0.39, 0.5)
    write("salto_homem_aterrissagem.wav", x)

    x = silence(0.8)
    place(x, env_ar(sweep(300, 900, 0.25), 0.02, 0.05), 0.0, 0.4)
    boing = sweep(700, 180, 0.45)
    boing = [v * math.exp(-4 * i / SR) * (1 + 0.4 * math.sin(2 * math.pi * 9 * i / SR)) for i, v in enumerate(boing)]
    place(x, boing, 0.3, 0.55)
    write("pulo_cartoon.wav", x)

    x = silence(0.4)
    place(x, env_ar(bp(noise(0.28, 1), 900, 5000), 0.08, 0.1), 0.0, 0.4)
    write("roupa_rocar.wav", x)

    x = silence(0.35)
    place(x, decay(sweep(900, 250, 0.12), 30), 0.0, 0.6)
    place(x, decay(bp(noise(0.03), 700, 4000), 90), 0.1, 0.5)
    write("beijo_pop.wav", x)

    x = silence(0.2)
    place(x, decay(bp(noise(0.006), 1500, 7000), 400), 0.0, 0.85)
    place(x, decay(tone(320, 0.06), 70), 0.003, 0.4)
    write("estalo_dedos.wav", x)

    x = silence(0.3)
    place(x, decay(bp(noise(0.015), 800, 5000), 150), 0.0, 0.8)
    place(x, decay(tone(210, 0.1), 40), 0.005, 0.5)
    write("palmas_so.wav", x)

    x = silence(0.6)
    place(x, decay(tone(110, 0.35), 9), 0.0, 0.9)
    place(x, decay(bp(noise(0.08), 200, 1800), 35), 0.0, 0.5)
    write("corpo_pancada.wav", x)

    x = silence(1.6)
    n2 = int(0.7 * SR)
    br = lp(noise(0.7, 1), 500)
    br = [v * math.sin(math.pi * i / n2) for i, v in enumerate(br)]
    place(x, br, 0.1, 0.4)
    br2 = lp(noise(0.6, 1), 700)
    br2 = [v * math.sin(math.pi * i / len(br2)) for i, v in enumerate(br2)]
    place(x, br2, 0.95, 0.35)
    write("respiracao_profunda.wav", x)

    # ---- veiculos ---------------------------------------------------------
    eng = silence(2.6)
    ph = 0.0
    for i in range(len(eng)):
        t = i / SR
        f = 78 + 55 * math.exp(-t * 1.4) * math.sin(math.pi * min(1, t / 0.8))
        ph += f / SR
        v = 0.0
        for h, a in ((1, 1.0), (2, 0.6), (3, 0.35), (4.5, 0.2)):
            v += a * math.sin(2 * math.pi * f * h * t)
        eng[i] = v
    eng = [v * (0.55 + 0.45 * math.exp(-((i / SR) - 1.1) ** 2 / 0.35)) for i, v in enumerate(eng)]
    x = silence(2.6)
    place(x, lp(eng, 1200), 0.0, 0.7)
    place(x, lp(noise(2.6), 2000), 0.0, 0.06)
    write("carro_passagem.wav", x)

    x = silence(1.6)
    rev = silence(1.2)
    ph = 0.0
    for i in range(len(rev)):
        t = i / len(rev)
        f = 65 + 170 * t * t
        ph += f / SR
        rev[i] = math.sin(2 * math.pi * f * 2 * i / SR) + 0.5 * math.sin(2 * math.pi * f * 3.5 * i / SR)
    place(x, env_ar(lp(rev, 1400), 0.1, 0.3), 0.0, 0.7)
    write("carro_arrancar.wav", x)

    x = silence(2.2)
    idle = silence(2.0)
    for i in range(len(idle)):
        t = i / SR
        f = 48 + 3 * math.sin(2 * math.pi * 4.5 * t)
        idle[i] = math.sin(2 * math.pi * f * t) + 0.4 * math.sin(2 * math.pi * f * 2.3 * t)
    place(x, lp(idle, 600), 0.0, 0.8)
    write("carro_ralenti.wav", x)

    sk = hp(noise(1.0, 1), 2200)
    sk = [v * (0.6 + 0.4 * math.sin(2 * math.pi * 31 * i / SR)) for i, v in enumerate(sk)]
    x = silence(1.2)
    place(x, env_ar(sk, 0.03, 0.2), 0.0, 0.55)
    place(x, decay(tone(90, 0.3), 14), 0.85, 0.7)
    write("carro_travao.wav", x)

    def horn(d=0.7):
        h = silence(d)
        for i in range(len(h)):
            f1, f2 = 370, 466
            h[i] = 0.6 * math.sin(2 * math.pi * f1 * i / SR) + 0.6 * math.sin(2 * math.pi * f2 * i / SR) + 0.25 * math.sin(2 * math.pi * f1 * 2 * i / SR)
        return lp(h, 2500)
    x = silence(1.0)
    place(x, env_ar(horn(0.7), 0.02, 0.05), 0.0, 0.6)
    write("carro_buzina.wav", x)

    x = silence(1.4)
    place(x, env_ar(horn(0.4), 0.02, 0.04), 0.0, 0.6)
    place(x, env_ar(horn(0.5), 0.02, 0.05), 0.55, 0.6)
    write("carro_buzina_dupla.wav", x)

    x = silence(0.8)
    place(x, decay(tone(70, 0.3), 10), 0.0, 0.95)
    place(x, decay(bp(noise(0.12), 300, 3000), 30), 0.0, 0.6)
    for t in (0.08, 0.14, 0.21):
        place(x, decay(bp(noise(0.02), 900, 4000), 90), t, 0.3)
    write("carro_porta_bater.wav", x)

    def engine_high(d, f0, f1):
        e = silence(d)
        for i in range(len(e)):
            t = i / len(e)
            f = f0 + (f1 - f0) * t
            e[i] = math.sin(2 * math.pi * f * 2 * i / SR) + 0.4 * math.sin(2 * math.pi * f * 3 * i / SR)
        return e
    x = silence(2.2)
    e = engine_high(2.0, 130, 190)
    e = [v * (0.5 + 0.5 * math.exp(-(((i / SR) - 1.0) ** 2) / 0.3)) for i, v in enumerate(e)]
    place(x, lp(e, 3000), 0.0, 0.6)
    place(x, hp(noise(2.0), 3000), 0.0, 0.1)
    write("mota_passagem.wav", x)

    x = silence(1.6)
    e = engine_high(1.3, 140, 420)
    place(x, env_ar(lp(e, 4000), 0.08, 0.2), 0.0, 0.6)
    write("mota_acelerar.wav", x)

    x = silence(2.2)
    t = 0.0
    for _ in range(6):
        place(x, decay(lp(noise(0.03, 1), 800), 60), t, 0.5)
        t += random.uniform(0.09, 0.16)
    e = engine_high(1.0, 90, 130)
    place(x, env_ar(lp(e, 900), 0.15, 0.25), 1.15, 0.65)
    write("mota_arranque.wav", x)

    x = silence(3.2)
    for i in range(22):
        t = i * 0.13
        sp = 1 - i / 26
        place(x, decay(bp(noise(0.02), 400, 2500), 120), t, 0.5 * (1 - i / 30))
        place(x, decay(tone(140, 0.05), 60), t, 0.25)
    place(x, lp(noise(3.0), 300), 0.0, 0.12)
    write("comboio_passagem.wav", x)

    x = silence(1.6)
    place(x, env_ar(hp(noise(0.9, 1), 900), 0.15, 0.3), 0.0, 0.4)
    place(x, env_ar(tone(950, 0.5), 0.01, 0.05), 0.5, 0.3)
    write("autocarro_portas.wav", x)

    x = silence(0.9)
    for t in (0.0, 0.16):
        p = ping(2093, 0.4, 6, ((1, 1), (2.32, 0.4), (3.01, 0.25)))
        place(x, p, t, 0.4)
    write("bicicleta_sino.wav", x)

    # ---- natureza ----------------------------------------------------------
    def sea(d, swell, hiss=0.15):
        s = silence(d)
        br = [0.0] * len(s)
        prev = 0.0
        for i in range(len(br)):
            prev = 0.995 * prev + 0.005 * random.uniform(-1, 1)
            br[i] = prev * 18
        out = []
        for i, v in enumerate(br):
            t = i / SR
            m = 0.55 + 0.45 * math.sin(2 * math.pi * swell * t - 1.2)
            out.append(v * m)
        out = lp(out, 900)
        hs = hp(noise(d, 1), 2000)
        return [a + b * hiss * (0.5 + 0.5 * math.sin(2 * math.pi * swell * i / SR - 1.2)) for a, b in zip(out, hs)]

    x = sea(4.0, 0.35); write("mar_ondas_suave.wav", x, 0.75)
    x = sea(4.0, 0.5, 0.3); write("mar_ondas_fortes.wav", x, 0.85)
    x = env_ar(hp(lp(noise(1.8, 1), 6000), 1200), 0.4, 0.6); write("praia_espuma.wav", x, 0.5)
    x = lp(noise(3.0, 1), 4000); write("cachoeira.wav", x, 0.7)

    x = silence(2.4)
    place(x, lp(noise(2.4), 1500), 0.0, 0.25)
    t = 0.1
    for _ in range(9):
        place(x, decay(sweep(500, 900, 0.07), 25), t, 0.35)
        t += random.uniform(0.15, 0.3)
    write("ribeiro.wav", x)

    x = silence(0.7)
    place(x, decay(sweep(420, 950, 0.16), 12), 0.0, 0.6)
    write("gota_agua.wav", x)

    x = silence(3.0)
    place(x, hp(noise(3.0), 1500), 0.0, 0.12)
    for _ in range(90):
        place(x, decay(bp(noise(0.004), 2000, 8000), 500), random.uniform(0, 2.8), 0.3)
    write("chuva_leve.wav", x)

    x = silence(3.0)
    place(x, hp(noise(3.0), 900), 0.0, 0.3)
    for _ in range(160):
        place(x, decay(bp(noise(0.005), 1500, 7000), 400), random.uniform(0, 2.8), 0.35)
    write("chuva_forte.wav", x)

    x = silence(4.0)
    th = [0.0] * int(4.0 * SR)
    prev = 0.0
    for i in range(len(th)):
        prev = 0.998 * prev + 0.002 * random.uniform(-1, 1)
        th[i] = prev * 40
    th = lp(th, 350)
    th = [v * math.exp(-1.1 * i / SR) * (1 + 0.35 * math.sin(2 * math.pi * 2.2 * i / SR)) for i, v in enumerate(th)]
    place(x, th, 0.0, 0.9)
    place(x, decay(bp(noise(0.25), 200, 2000), 14), 0.0, 0.5)
    write("trovoada.wav", x)

    w = bp(noise(3.5, 1), 200, 900)
    w = [v * (0.5 + 0.5 * math.sin(2 * math.pi * 0.5 * i / SR + 1)) * (0.6 + 0.4 * math.sin(2 * math.pi * 2.3 * i / SR)) for i, v in enumerate(w)]
    write("vento.wav", w, 0.6)

    x = env_ar(bp(noise(1.4, 1), 300, 1400), 0.18, 0.4)
    write("vento_rajada.wav", x, 0.7)

    def chirp(f0, f1, d, rep=1, gap=0.06):
        c = silence(d)
        for k in range(rep):
            s = sweep(f0 + random.uniform(-150, 150), f1 + random.uniform(-200, 200), d / max(1, rep) * 0.8)
            place(c, env_ar(s, 0.004, 0.008), k * (d + gap) / rep, random.uniform(0.5, 0.9))
        return c
    x = silence(3.0)
    t = 0.0
    for _ in range(7):
        c = chirp(random.uniform(2400, 3200), random.uniform(1800, 2600), random.uniform(0.12, 0.22), random.randint(1, 3))
        place(x, c, t)
        t += random.uniform(0.25, 0.5)
    write("passaros_manha.wav", x, 0.55)

    x = silence(3.0)
    t = 0.0
    for _ in range(6):
        c = chirp(random.uniform(3000, 4200), random.uniform(2200, 3400), 0.18, 3, 0.03)
        place(x, c, t, 0.8)
        t += random.uniform(0.3, 0.55)
    write("passaros_exoticos.wav", x, 0.5)

    x = silence(1.6)
    caw = sweep(1250, 750, 0.5, shape="saw")
    caw = [v * (1 + 0.35 * math.sin(2 * math.pi * 38 * i / SR)) for i, v in enumerate(caw)]
    place(x, env_ar(lp(caw, 3000), 0.04, 0.1), 0.0, 0.5)
    place(x, env_ar(lp(caw, 3000), 0.04, 0.1), 0.8, 0.4)
    write("gaivota.wav", x, 0.5)

    x = silence(3.2)
    for i in range(int(3.0 / 0.09)):
        t = i * 0.09
        pulse = decay(tone(4400, 0.035, 1, "square"), 60)
        place(x, pulse, t + (0.03 if i % 2 else 0), 0.18)
    write("grilos_noite.wav", x, 0.35)

    x = silence(2.0)
    for _ in range(26):
        place(x, decay(bp(noise(random.uniform(0.03, 0.09), 1), 1500, 7000), 60), random.uniform(0, 1.8), random.uniform(0.2, 0.45))
    write("folhas_vento.wav", x, 0.55)

    # ---- fogo ---------------------------------------------------------------
    x = silence(3.2)
    place(x, lp(noise(3.2), 400), 0.0, 0.18)
    for _ in range(38):
        place(x, decay(bp(noise(random.uniform(0.008, 0.05), 1), 1200, 6000), 80), random.uniform(0, 3.0), random.uniform(0.2, 0.55))
    write("fogo_arder.wav", x, 0.65)

    x = silence(1.2)
    place(x, env_ar(bp(noise(0.16, 1), 1500, 6000), 0.02, 0.04), 0.0, 0.7)
    place(x, env_ar(hp(noise(0.9), 3000), 0.1, 0.4), 0.2, 0.2)
    write("fogo_estalidos.wav", x, 0.6)

    x = silence(1.2)
    place(x, env_ar(bp(noise(0.22, 1), 800, 5000), 0.01, 0.06), 0.0, 0.75)
    place(x, env_ar(hp(noise(0.85), 2500), 0.08, 0.35), 0.26, 0.22)
    write("fosforo_acender.wav", x, 0.6)

    x = silence(0.9)
    place(x, decay(bp(noise(0.008), 1200, 6000), 300), 0.0, 0.7)
    place(x, decay(bp(noise(0.008), 1200, 6000), 300), 0.07, 0.7)
    place(x, env_ar(hp(noise(0.6), 3000), 0.05, 0.3), 0.16, 0.25)
    write("isqueiro.wav", x, 0.55)

    x = silence(1.4)
    boom = decay(sweep(160, 38, 0.9), 4)
    place(x, boom, 0.0, 1.0)
    place(x, decay(lp(noise(0.5, 1), 2500), 8), 0.0, 0.8)
    write("explosao_pequena.wav", x, 0.9)

    x = silence(2.6)
    boom = decay(sweep(120, 30, 2.0), 2.2)
    boom = [v * (1 + 0.3 * math.sin(2 * math.pi * 8 * i / SR)) for i, v in enumerate(boom)]
    place(x, boom, 0.0, 1.0)
    place(x, decay(lp(noise(1.2, 1), 3000), 4), 0.0, 0.9)
    place(x, decay(tone(46, 1.8), 1.6), 0.1, 0.8)
    write("explosao_grande.wav", x, 0.95)

    x = silence(3.4)
    place(x, env_ar(sweep(600, 2100, 1.6, shape="saw"), 0.2, 0.1), 0.0, 0.15)
    for _ in range(30):
        place(x, decay(bp(noise(random.uniform(0.01, 0.06), 1), 2000, 8000), 70), random.uniform(1.5, 3.2), random.uniform(0.3, 0.6))
    place(x, decay(lp(noise(1.0, 1), 1200), 5), 1.55, 0.4)
    write("fogo_artificio.wav", x, 0.7)

    # ---- impactos ------------------------------------------------------------
    x = silence(1.4)
    partials = [(1.0, 1.0), (2.76, 0.5), (5.4, 0.3), (8.9, 0.2)]
    for r, a in partials:
        place(x, decay(tone(220 * r, 1.2), 3.5 * r), 0.0, 0.4 * a)
    place(x, decay(tone(80, 0.25), 16), 0.0, 0.6)
    write("impacto_metalico.wav", x, 0.75)

    x = silence(0.7)
    place(x, decay(tone(190, 0.3), 16), 0.0, 0.8)
    place(x, decay(tone(190 * 2.76, 0.15), 30), 0.0, 0.3)
    place(x, decay(bp(noise(0.02), 500, 3000), 120), 0.0, 0.5)
    write("impacto_madeira.wav", x, 0.75)

    x = silence(0.5)
    place(x, decay(tone(130, 0.2), 20), 0.0, 0.85)
    place(x, decay(bp(noise(0.05), 600, 4000), 70), 0.0, 0.5)
    write("soco.wav", x, 0.85)

    x = silence(1.3)
    place(x, decay(tone(60, 0.5), 8), 0.0, 0.8)
    for _ in range(24):
        f = random.uniform(1800, 6500)
        place(x, decay(tone(f, random.uniform(0.05, 0.3)), random.uniform(20, 60)), random.uniform(0, 0.5), random.uniform(0.1, 0.3))
    place(x, decay(hp(noise(0.35, 1), 2500), 12), 0.0, 0.6)
    write("estaleca_vidro.wav", x, 0.75)

    x = silence(0.9)
    for t in (0.0, 0.13, 0.28):
        place(x, decay(tone(random.uniform(2000, 3400), 0.25), 18), t, 0.3)
        place(x, decay(tone(random.uniform(4200, 5600), 0.18), 24), t + 0.01, 0.2)
    write("vidro_tinir.wav", x, 0.5)

    x = silence(0.5)
    place(x, env_ar(bp(noise(0.3, 1), 600, 4000), 0.03, 0.08), 0.0, 0.65)
    write("espada_whoosh.wav", x, 0.7)

    x = silence(1.2)
    for r, a in ((1.0, 1.0), (1.83, 0.6), (2.71, 0.4)):
        place(x, decay(tone(640 * r, 0.9), 5), 0.0, 0.35 * a)
    place(x, decay(hp(noise(0.06, 1), 2000), 100), 0.0, 0.7)
    write("espadas_metal.wav", x, 0.7)

    x = silence(0.9)
    tw = decay(tone(196, 0.4), 12)
    tw = [v * (1 + 0.3 * math.sin(2 * math.pi * 16 * i / SR)) for i, v in enumerate(tw)]
    place(x, tw, 0.0, 0.6)
    place(x, env_ar(bp(noise(0.35, 1), 800, 3500), 0.03, 0.1), 0.06, 0.4)
    write("flecha.wav", x, 0.65)

    x = silence(2.0)
    for t in (0.0, 0.09, 0.22):
        place(x, decay(tone(random.uniform(150, 240), 0.4), 9), t, 0.7)
        place(x, decay(hp(noise(0.15, 1), 1800), 20), t, 0.6)
    for _ in range(16):
        place(x, decay(tone(random.uniform(2000, 6000), 0.15), 30), random.uniform(0.1, 0.8), random.uniform(0.15, 0.3))
    place(x, decay(sweep(110, 40, 1.2), 3), 0.25, 0.7)
    write("colisao_carros.wav", x, 0.9)

    x = silence(1.6)
    t = 0.0
    for _ in range(9):
        place(x, decay(tone(random.uniform(160, 420), 0.15), 22), t, random.uniform(0.3, 0.55))
        place(x, decay(bp(noise(0.03), 600, 3500), 90), t, 0.3)
        t += random.uniform(0.1, 0.2)
    write("derrubar_objectos.wav", x, 0.7)

    x = silence(0.6)
    place(x, decay(tone(1150, 0.1), 45), 0.0, 0.5)
    place(x, decay(tone(180, 0.25), 14), 0.0, 0.8)
    place(x, decay(bp(noise(0.02), 800, 5000), 150), 0.0, 0.6)
    write("martelada.wav", x, 0.8)

    # ---- transicoes ---------------------------------------------------------
    x = env_ar(bp(noise(0.5, 1), 400, 3500), 0.05, 0.12)
    write("whoosh_curto.wav", x, 0.7)

    x = env_ar(bp(noise(1.4, 1), 300, 2600), 0.25, 0.35)
    write("whoosh_longo.wav", x, 0.7)

    x = silence(1.0)
    r = bp(noise(0.8, 1), 300, 2500)
    r = [v * (i / len(r)) ** 1.6 for i, v in enumerate(r)]
    place(x, r, 0.0, 0.6)
    place(x, env_ar(tone(140, 0.12), 0.005, 0.04), 0.82, 0.6)
    write("whoosh_reverso.wav", x, 0.7)

    x = env_ar(sweep(200, 1900, 0.7), 0.02, 0.1)
    write("sweep_subida.wav", x, 0.5)

    x = env_ar(sweep(1900, 200, 0.7), 0.02, 0.1)
    write("sweep_descida.wav", x, 0.5)

    x = silence(2.2)
    r = bp(noise(2.0, 1), 250, 2000)
    r = [v * (i / len(r)) ** 2 * (0.7 + 0.3 * math.sin(2 * math.pi * 7 * i / SR)) for i, v in enumerate(r)]
    place(x, r, 0.0, 0.7)
    place(x, env_ar(sweep(220, 1500, 1.9), 0.1, 0.05), 0.0, 0.25)
    write("riser_tensao.wav", x, 0.7)

    x = silence(0.9)
    z = sweep(1800, 200, 0.4)
    z = [v * (1 + 0.5 * math.sin(2 * math.pi * 90 * i / SR)) for i, v in enumerate(z)]
    place(x, env_ar(z, 0.005, 0.05), 0.0, 0.5)
    for r, a in ((1.0, 1.0), (2.4, 0.4)):
        place(x, decay(tone(1300 * r, 0.5), 7), 0.4, 0.25 * a)
    write("transicao_scifi.wav", x, 0.6)

    x = silence(0.7)
    place(x, env_ar(sweep(2400, 500, 0.35, shape="square"), 0.005, 0.05), 0.0, 0.25)
    place(x, decay(tone(180, 0.25), 15), 0.3, 0.6)
    write("laser.wav", x, 0.55)

    x = silence(1.2)
    place(x, env_ar(sweep(300, 2400, 0.5), 0.02, 0.1), 0.0, 0.3)
    for r, a in ((1.0, 1.0), (1.5, 0.5), (2.0, 0.3)):
        place(x, decay(tone(1500 * r, 0.6), 5), 0.5, 0.2 * a)
    place(x, env_ar(sweep(2000, 350, 0.4), 0.02, 0.1), 0.75, 0.2)
    write("teleporte.wav", x, 0.6)

    # ---- ui e pop ------------------------------------------------------------
    x = silence(0.35)
    place(x, decay(sweep(380, 850, 0.1), 18), 0.0, 0.6)
    place(x, decay(bp(noise(0.02), 800, 4000), 120), 0.09, 0.3)
    write("ui_bolha.wav", x, 0.6)

    x = silence(0.9)
    for f, a, t in ((1046, 1.0, 0.0), (1318, 0.7, 0.0), (1568, 0.5, 0.0)):
        place(x, decay(tone(f, 0.8), 4), t, 0.25 * a)
    write("ui_ding.wav", x, 0.55)

    x = silence(0.5)
    for t in (0.0, 0.18):
        place(x, env_ar(tone(196, 0.14, 1, "square"), 0.004, 0.02), t, 0.3)
        place(x, env_ar(tone(155, 0.14, 1, "square"), 0.004, 0.02), t, 0.3)
    write("ui_erro.wav", x, 0.45)

    x = silence(1.0)
    for f, t in ((659, 0.0), (880, 0.09), (1318, 0.18)):
        place(x, decay(tone(f, 0.5), 5), t, 0.35)
    write("ui_sucesso.wav", x, 0.55)

    x = silence(0.6)
    place(x, decay(tone(988, 0.1), 40), 0.0, 0.5)
    place(x, decay(tone(1319, 0.4), 8), 0.07, 0.5)
    write("ui_moeda.wav", x, 0.5)

    x = silence(1.0)
    for t in (0.0, 0.25):
        place(x, env_ar(tone(1000, 0.1, 1, "square"), 0.004, 0.02), t, 0.35)
    write("ui_alerta.wav", x, 0.45)

    x = silence(0.3)
    place(x, decay(tone(2100, 0.02), 150), 0.0, 0.4)
    write("ui_tick.wav", x, 0.45)

    # ---- ritmo ----------------------------------------------------------------
    x = silence(0.5)
    place(x, decay(sweep(150, 42, 0.25), 14), 0.0, 0.95)
    write("ritmo_bumbo.wav", x, 0.9)

    x = silence(0.4)
    place(x, decay(tone(185, 0.12), 30), 0.0, 0.5)
    place(x, decay(bp(noise(0.16, 1), 1000, 6000), 22), 0.0, 0.7)
    write("ritmo_caixa.wav", x, 0.8)

    x = silence(0.25)
    place(x, decay(hp(noise(0.07, 1), 7000), 60), 0.0, 0.5)
    write("ritmo_chimbal.wav", x, 0.55)

    x = silence(0.5)
    for _ in range(4):
        place(x, decay(bp(noise(0.012, 1), 900, 5000), 200), random.uniform(0, 0.02), 0.55)
    write("ritmo_palma.wav", x, 0.7)

    x = silence(0.7)
    place(x, decay(tone(98, 0.5), 8), 0.0, 0.9)
    place(x, decay(tone(98 * 1.5, 0.3), 12), 0.0, 0.3)
    place(x, decay(bp(noise(0.05), 300, 2000), 50), 0.0, 0.4)
    write("ritmo_tambor_tribal.wav", x, 0.9)

    x = silence(3.0)
    partials = [(0.5, 1.0), (1.0, 0.8), (1.19, 0.5), (1.56, 0.4), (2.0, 0.3), (2.66, 0.2)]
    for r, a in partials:
        place(x, decay(tone(110 * r, 2.8), 1.1), 0.0, 0.3 * a)
    write("sino_grande.wav", x, 0.7)

    x = silence(3.0)
    t = 0.0
    for _ in range(11):
        f = random.choice([1568, 1976, 2349, 2637, 3136])
        place(x, decay(tone(f, 0.9), 4), t, random.uniform(0.15, 0.3))
        t += random.uniform(0.12, 0.3)
    write("sinos_vento.wav", x, 0.45)

    MELODY = [(988, 0.22), (1175, 0.22), (1319, 0.22), (1568, 0.22), (1319, 0.22), (1175, 0.22), (988, 0.4)]
    x = silence(2.2)
    t = 0.0
    for f, d in MELODY:
        place(x, decay(tone(f, d + 0.3), 6), t, 0.3)
        place(x, decay(tone(f * 2, d + 0.2), 9), t, 0.12)
        t += d
    write("caixinha_musica.wav", x, 0.5)

    # ---- multidao ---------------------------------------------------------------
    x = silence(3.2)
    for _ in range(130):
        place(x, decay(bp(noise(random.uniform(0.008, 0.02), 1), 900, 5000), random.uniform(150, 400)),
              random.uniform(0, 2.9), random.uniform(0.15, 0.4))
    write("multidao_aplausos.wav", x, 0.65)

    x = silence(3.4)
    for _ in range(150):
        place(x, decay(bp(noise(random.uniform(0.008, 0.02), 1), 900, 5000), random.uniform(150, 400)),
              random.uniform(0, 3.1), random.uniform(0.15, 0.4))
    cheer = bp(noise(2.6, 1), 400, 1600)
    cheer = [v * math.sin(math.pi * i / len(cheer)) * (1 + 0.25 * math.sin(2 * math.pi * 5.5 * i / SR)) for i, v in enumerate(cheer)]
    place(x, cheer, 0.5, 0.3)
    write("multidao_festejar.wav", x, 0.7)

    x = silence(1.4)
    g = bp(noise(0.7, 1), 500, 1500)
    g = [v * math.sin(math.pi * i / len(g)) ** 0.5 for i, v in enumerate(g)]
    place(x, g, 0.2, 0.4)
    write("multidao_gasp.wav", x, 0.55)


if __name__ == "__main__":
    build_all()
    files = sorted(OUT.glob("*.wav"))
    total = sum(f.stat().st_size for f in files)
    print(f"{len(files)} efeitos gerados em {OUT} ({total / 1e6:.1f} MB)")
