"""VibeCut — motor de render: timeline JSON → FFmpeg filter_complex → MP4 H.264.

Não destrutivo: lê os originais e escreve sempre em backend/renders/<id>.mp4.
"""
import re
import subprocess
import threading
import uuid
from pathlib import Path

from ..core.paths import RENDER_DIR
from ..core.stabilize import stab_filter

FFMPEG = "ffmpeg"

# Transições suportadas (nomes do filtro xfade do FFmpeg)
# Todas as transições xfade suportadas pelo FFmpeg (validado com `ffmpeg -h filter=xfade`)
XFADES = {
    "fade", "fadeblack", "fadewhite", "fadefast", "fadeslow", "fadegrays",
    "wipeleft", "wiperight", "wipeup", "wipedown",
    "wipetl", "wipetr", "wipebl", "wipebr",
    "slideleft", "slideright", "slideup", "slidedown",
    "circleopen", "circleclose", "circlecrop", "rectcrop",
    "dissolve", "pixelize", "radial", "hblur", "distance",
    "smoothleft", "smoothright", "smoothup", "smoothdown",
    "horzopen", "horzclose", "vertopen", "vertclose",
    "diagtl", "diagtr", "diagbl", "diagbr",
    "hlslice", "hrslice", "vuslice", "vdslice",
    "squeezeh", "squeezev", "zoomin",
    "hlwind", "hrwind", "vuwind", "vdwind",
    "coverleft", "coverright", "coverup", "coverdown",
    "revealleft", "revealright", "revealup", "revealdown",
}

# ---------------------------------------------------------------------------
# Estado dos trabalhos de render (em memória)
# ---------------------------------------------------------------------------
JOBS: dict = {}
_LOCK = threading.Lock()


def _set(job_id, **kw):
    with _LOCK:
        JOBS[job_id].update(kw)


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def target_size(aspect: str, res: str) -> tuple[int, int]:
    long_side = {"720": 720, "1080": 1080, "1440": 1440, "2160": 2160, "1800": 1800, "4320": 4320}[res]
    if aspect == "16:9":
        return (round(long_side * 16 / 9 / 2) * 2, long_side)
    if aspect == "9:16":
        return (long_side, round(long_side * 16 / 9 / 2) * 2)
    if aspect == "1:1":
        return (long_side, long_side)
    if aspect == "4:5":
        return (round(long_side * 4 / 5 / 2) * 2, long_side)
    return (1280, 720)


def clampf(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def esc_drawtext(s: str) -> str:
    return (s.replace("\\", "\\\\").replace(":", "\\:")
             .replace("'", "\u2019").replace("%", "\\%")
             .replace(",", "\\,").replace(";", "\\;"))


def atempo_chain(speed: float) -> str:
    """atempo aceita 0.5..2 por passo → encadeia para cobrir 0.25..4."""
    parts, s = [], speed
    while s > 2.0:
        parts.append("atempo=2.0"); s /= 2.0
    while s < 0.5:
        parts.append("atempo=0.5"); s *= 2.0
    if abs(s - 1.0) > 1e-3:
        parts.append(f"atempo={s:.4f}")
    return ",".join(parts)


def hex_color(c: str) -> str:
    c = (c or "#ffffff").lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    return "0x" + c


# Curvas de cor: presets + sliders (sombras/meios/realces) → pontos do filtro
# curves (spline natural, igual à preview JS).
CURVE_PRESETS: dict[str, list[tuple[float, float]]] = {
    "curvaS":   [(0.0, 0.0), (0.25, 0.18), (0.5, 0.5), (0.75, 0.82), (1.0, 1.0)],
    "fade":     [(0.0, 0.08), (0.5, 0.52), (1.0, 0.92)],
    "contraste": [(0.0, 0.0), (0.45, 0.38), (0.55, 0.62), (1.0, 1.0)],
    "sombraLift": [(0.0, 0.07), (0.3, 0.32), (1.0, 1.0)],
    # LOG → Rec.709: recupera pretos e contraste de filmagens em log (cor real)
    "log": [(0.0, 0.0), (0.09, 0.01), (0.35, 0.30), (0.65, 0.72), (1.0, 1.0)],
}


def _curve_points(fl: dict) -> list[str]:
    """Converte filters{curve,shadows,mids,highlights} nos pontos do `curves`.
    Devolve [] quando não há curva a aplicar."""
    pts: list[tuple[float, float]] | None = None
    cp = fl.get("curve")
    if cp and cp in CURVE_PRESETS:
        pts = list(CURVE_PRESETS[cp])
    manual: list[tuple[float, float]] = []
    for key, xx, amp in (("shadows", 0.25, 0.12), ("mids", 0.5, 0.10),
                         ("highlights", 0.75, 0.12)):
        v = float(fl.get(key, 0) or 0)
        if abs(v) > 0.5:  # slider -100..100
            manual.append((xx, clampf(xx + v / 100.0 * amp, 0.0, 1.0)))
    if manual:
        base = pts or [(0.0, 0.0), (1.0, 1.0)]
        merged = {x: y for x, y in base}
        for x, y in manual:
            merged[x] = y
        pts = sorted(merged.items())
    if not pts:
        return []
    # garantir monotonia em x (pontos distintos) e extremos fixos
    out, last_x = [], -1e-9
    for x, y in pts:
        if x - last_x > 1e-3:
            out.append(f"{x:g}/{y:g}")
            last_x = x
    if out[0].split("/")[0] != "0":
        out.insert(0, "0/0")
    if out[-1].split("/")[0] != "1":
        out.append("1/1")
    return out


def resolve_font(tc: dict) -> str:
    """Devolve o parâmetro de fonte para drawtext.

    1º Tenta fontfile= em backend/fonts/ (multi-plataforma, sem fontconfig).
    2º Caso contrário usa padrão fontconfig (Windows/Mac com FFmpeg normal).
    """
    fam = (tc.get("font") or "Sans").replace("'", "").replace(":", "").replace("\\", "")
    bold, italic = bool(tc.get("bold")), bool(tc.get("italic"))
    fonts_dir = Path(__file__).resolve().parents[1] / "fonts"
    cands: list[Path] = []
    if fonts_dir.exists():
        cands = list(fonts_dir.glob("*.ttf")) + list(fonts_dir.glob("*.otf"))
    if cands:
        def score(p: Path):
            n = p.stem.lower()
            s = 0
            if fam.lower().split()[0] in n:
                s += 4
            if bold and "bold" in n:
                s += 2
            if not bold and "bold" not in n:
                s += 1
            if italic and ("italic" in n or "oblique" in n):
                s += 1
            if not italic and "italic" not in n and "oblique" not in n:
                s += 1
            return s
        best = max(cands, key=score)
        fp = str(best.resolve()).replace("\\", "/").replace(":", "\\:")
        return f"fontfile='{fp}'"
    # fallback fontconfig (o ':' do padrão tem de estar escapado)
    if bold and italic:
        pat = f"{fam}\\:style=Bold Italic"
    elif bold:
        pat = f"{fam}\\:style=Bold"
    elif italic:
        pat = f"{fam}\\:style=Italic"
    else:
        pat = fam
    return f"font='{pat}'"


def _audio_chain(c: dict, idx: int) -> str:
    """Cadeia de filtro para a parte de áudio de um clip (vídeo ou trilha)."""
    speed = max(0.25, min(4.0, float(c.get("speed", 1.0))))
    src_len = float(c["dur"]) * speed
    fc = (f"[{idx}:a]atrim=start={float(c.get('srcIn', 0)):.3f}:"
          f"end={float(c.get('srcIn', 0)) + src_len:.3f},"
          f"asetpts=PTS-STARTPTS")
    if c.get("reverse"):
        fc += ",areverse"
    at = atempo_chain(speed)
    if at:
        fc += "," + at
    fc += f",volume={float(c.get('volume', 1.0)):.3f}"
    if c.get("denoise"):
        # remoção de ruído de fundo (ar condicionado, vento, hiss) — FFT denoiser
        fc += ",afftdn=nr=12:nf=-25"
    fi, fo = float(c.get("fadeIn", 0) or 0), float(c.get("fadeOut", 0) or 0)
    if fi > 0:
        fc += f",afade=t=in:st=0:d={fi:.2f}"
    if fo > 0:
        fc += f",afade=t=out:st={max(0, float(c['dur']) - fo):.2f}:d={fo:.2f}"
    return fc


# ---------------------------------------------------------------------------
# Construção do comando
# ---------------------------------------------------------------------------
def build_command(tl: dict, settings: dict, out_path: Path) -> list[str]:
    W, H = target_size(tl.get("aspect", "16:9"), settings.get("resolution", "1080"))
    fps = int(tl.get("fps", 30))
    v_clips = tl.get("video", []) or []
    a_clips = tl.get("audio", []) or []
    t_clips = tl.get("text", []) or []
    o_clips = tl.get("overlay", []) or []
    starts = video_layout_starts(v_clips)

    cmd = [FFMPEG, "-y", "-v", "warning", "-progress", "pipe:1", "-nostats"]

    fc_parts: list[str] = []
    alabels: list[str] = []   # labels [caN] prontos para o amix
    v_audio_labels: list[str] = []  # áudio embutido nos clips de vídeo (fala)
    duck_labels: list[str] = []     # música com ducking automático
    n_in = 0
    vmap = amap = None

    # ---------- entradas + vídeo ----------
    v_norm_labels = []
    for i, c in enumerate(v_clips):
        speed = max(0.25, min(4.0, float(c.get("speed", 1.0))))
        src_len = float(c["dur"]) * speed
        if c.get("_type") == "image":
            # imagens: -loop 1 com duração do clip (sem trim/pts — não têm linha temporal)
            cmd += ["-loop", "1", "-t", f"{float(c['dur']):.3f}", "-i", c["srcPath"]]
            idx = n_in; n_in += 1
            c["_inIdx"] = idx
            fc = f"[{idx}:v]fps={fps},"
        else:
            cmd += ["-i", c["srcPath"]]
            idx = n_in; n_in += 1
            c["_inIdx"] = idx
            fc = (f"[{idx}:v]trim=start={float(c.get('srcIn', 0)):.3f}:"
                  f"end={float(c.get('srcIn', 0)) + src_len:.3f},"
                  f"setpts=(PTS-STARTPTS)/{speed:.4f},fps={fps},")
        if c.get("fit", "cover") == "contain":
            fc += (f"scale={W}:{H}:force_original_aspect_ratio=decrease,"
                   f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black,")
        else:
            fc += f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
        if c.get("_type") != "image":
            stab = stab_filter(c)  # estabilização vidstab (pass 2)
            if stab:
                fc += stab + ","  # fc termina sempre com vírgula neste ponto
        fc += "setsar=1,format=yuv420p"
        if c.get("reverse"):
            # reproduzir ao contrário (buffers frames em memória — ideal em clips curtos)
            fc += ",reverse"
        fi, fo = float(c.get("fadeIn", 0) or 0), float(c.get("fadeOut", 0) or 0)
        if fi > 0:
            fc += f",fade=t=in:st=0:d={fi:.2f}"
        if fo > 0:
            fc += f",fade=t=out:st={max(0, float(c['dur']) - fo):.2f}:d={fo:.2f}"

        # ---- remoção de ruído de vídeo ----
        vd = float((c.get("filters") or {}).get("vDenoise", 0) or 0)
        if vd > 0.01:
            vd = clampf(vd, 0, 1)
            fc += f",hqdn3d={4 * vd:.2f}:{3 * vd:.2f}:{6 * vd:.2f}:{4.5 * vd:.2f}"

        # ---- beleza (appearance fase 1): pele com máscara YCbCr, glow, calor ----
        # mesmos parâmetros 0..100 do passe WebGL da preview (lib/beautyGL.ts)
        bt = c.get("beauty") or {}
        b_sm = clampf(float(bt.get("retouch", 0) or 0), 0, 100) / 100
        b_gl = clampf(float(bt.get("glow", 0) or 0), 0, 100) / 100
        if b_sm > 0.01:
            # suavização bilateral aproximada: gblur misturado só na pele
            # (máscara YCbCr com feather — a mesma fórmula do shader da preview)
            pre = f"[vbx{i}]"
            fc_parts.append(fc + pre)
            fc = f"[vnb{i}]"
            sig = 1.2 + b_sm * 3.5 * (H / 720)
            _r, _g, _b = "(r(X,Y)/255)", "(g(X,Y)/255)", "(b(X,Y)/255)"
            cb = f"(-0.169*{_r}-0.331*{_g}+0.5*{_b}+0.5)"
            cr = f"(0.5*{_r}-0.419*{_g}-0.081*{_b}+0.5)"
            msk = (f"(clip(({cb}-0.30)/0.04,0,1)*(1-clip(({cb}-0.46)/0.04,0,1))"
                   f"*clip(({cr}-0.51)/0.03,0,1)*(1-clip(({cr}-0.64)/0.04,0,1)))")
            sexpr = f"255*{b_sm:.2f}*{msk}"
            fc_parts.append(
                f"{pre}split=3[bs{i}][bb{i}][b3{i}]"
                f";[bb{i}]gblur=sigma={sig:.2f}[bbl{i}]"
                f";[bs{i}]format=gbrp,geq=r='{sexpr}':g='{sexpr}':b='{sexpr}'[bmk{i}]"
                f";[bmk{i}]extractplanes=g[bmg{i}]"
                f";[b3{i}][bbl{i}][bmg{i}]maskedmerge[vnb{i}]")
        if b_gl > 0.01:
            # glow: cópia desfocada em blend screen levanta os realces
            pre = f"[vbg{i}]"
            fc_parts.append(fc + pre)
            fc = f"[vng{i}]"
            fc_parts.append(
                f"{pre}split=2[gs{i}][gb{i}]"
                f";[gb{i}]gblur=sigma={max(3.0, 9.0 * H / 720):.1f}[gbl{i}]"
                f";[gs{i}][gbl{i}]blend=all_mode=screen:all_opacity={b_gl * 0.25:.3f}[vng{i}]")
        b_wr = clampf(float(bt.get("warmth", 0) or 0), 0, 100)
        if b_wr > 1:
            fc += f",colortemperature=temperature={6500 + b_wr * 20:.0f}"

        # ---- correção de cor: balanço de brancos + curvas + temperatura ----
        fl = c.get("filters") or {}
        if fl.get("autoWB"):
            fc += ",grayworld"
        temp = float(fl.get("temperature", 0) or 0)   # -100..100 → 4500..8500 K
        tint = float(fl.get("tint", 0) or 0)          # -100 (verde) .. 100 (magenta)
        if abs(temp) > 1:
            fc += f",colortemperature=temperature={6500 + temp * 20:.0f}"
        if abs(tint) > 1:
            g = -tint / 200.0
            fc += f",colorbalance=gm={g:.3f}:gh={g:.3f}:gs={g:.3f}"
        pts = _curve_points(fl)
        if pts:
            fc += ",curves=master='" + " ".join(pts) + "'"

        # ---- nitidez (unsharp) e grão de filme (noise) ----
        shp = float(fl.get("sharpness", 0) or 0)     # 0..100 → unsharp amount 0..2
        shp = max(shp, clampf(float(bt.get("sharpen", 0) or 0), 0, 100))
        if shp > 0.5:
            fc += f",unsharp=5:5:{min(2.0, shp / 50.0):.2f}:5:5:0.0"
        grn = float(fl.get("grain", 0) or 0)         # 0..100 → noise 2..45
        if grn > 0.5:
            fc += f",noise=alls={int(2 + grn * 0.43)}:allf=t+u"

        # ---- filtros de cor (presets + manuais, iguais à preview) ----
        eqs = []
        if fl.get("brightness"):
            eqs.append(f"brightness={float(fl['brightness']):.3f}")
        if fl.get("contrast") is not None and float(fl["contrast"]) != 1:
            eqs.append(f"contrast={float(fl['contrast']):.3f}")
        if fl.get("saturation") is not None and float(fl["saturation"]) != 1:
            eqs.append(f"saturation={float(fl['saturation']):.3f}")
        # beleza: luminosidade/contraste 0..100 (50 = neutro)
        b_br = float(bt.get("brightness", 50) or 50)
        if abs(b_br - 50) > 0.5:
            eqs.append(f"brightness={((b_br - 50) / 100) * 0.6:.3f}")
        b_ct = float(bt.get("contrast", 50) or 50)
        if abs(b_ct - 50) > 0.5:
            eqs.append(f"contrast={1 + ((b_ct - 50) / 100) * 0.6:.3f}")
        if eqs:
            fc += ",eq=" + ":".join(eqs)
        if fl.get("hue"):
            fc += f",hue=h={int(fl['hue'])}"
        if fl.get("sepia"):
            s = float(fl["sepia"])
            fc += (",colorchannelmixer="
                   f"rr={1 - s + 0.393 * s:.3f}:rg={0.769 * s:.3f}:rb={0.189 * s:.3f},"
                   f"gr={0.349 * s:.3f}:gg={1 - s + 0.686 * s:.3f}:gb={0.168 * s:.3f},"
                   f"br={0.272 * s:.3f}:bg={0.534 * s:.3f}:bb={1 - s + 0.131 * s:.3f}")

        # ---- animações de entrada/saída (motion graphics) ----
        # zoom usa zoompan (o crop só avalia t em x/y); deslizar usa crop x/y
        ai = c.get("animIn") or "none"
        ao = c.get("animOut") or "none"
        ad = max(0.1, float(c.get("animDur", 0.6) or 0.6))
        n_frames = max(1, int(float(c["dur"]) * fps))
        adf = max(1, int(ad * fps))
        if ai == "zoom":
            fc += (f",zoompan=z='max(1.25-0.25*in/{adf},1.0)'")
            fc += f":x='iw/2-(iw/zoom)/2':y='ih/2-(ih/zoom)/2':d=1:s={W}x{H}:fps={fps}"
        elif ai in ("slide-left", "slide-right", "slide-up", "slide-down"):
            if ai == "slide-left":
                pos = f"x='(iw-ow)*(1-min(t/{ad},1))':y='(ih-oh)/2'"
            elif ai == "slide-right":
                pos = f"x='(iw-ow)*min(t/{ad},1)':y='(ih-oh)/2'"
            elif ai == "slide-up":
                pos = f"x='(iw-ow)/2':y='(ih-oh)*(1-min(t/{ad},1))'"
            else:
                pos = f"x='(iw-ow)/2':y='(ih-oh)*min(t/{ad},1)'"
            fc += f",crop=w='iw*0.82':h='ih*0.82':{pos},scale={W}:{H}"
        elif ai == "fade" and fi <= 0:
            fc += f",fade=t=in:st=0:d={ad:.2f}"
        if ao == "zoom":
            fc += (f",zoompan=z='min(1.25,max(1.0,1.0+0.25*(in-{n_frames - adf})/{adf}))'")
            fc += f":x='iw/2-(iw/zoom)/2':y='ih/2-(ih/zoom)/2':d=1:s={W}x{H}:fps={fps}"
        elif ao == "fade" and fo <= 0:
            fc += f",fade=t=out:st={max(0, float(c['dur']) - ad):.2f}:d={ad:.2f}"

        lbl = f"[vn{i}]"
        fc_parts.append(fc + lbl)
        v_norm_labels.append(lbl)

        # ---- retoque de pele (suavização numa zona oval com borda suave) ----
        # aplicado DEPOIS das animações → a zona fica estável nas coordenadas
        # finais do frame (o utilizador posiciona o oval sobre o rosto).
        rt = c.get("retouch") or {}
        strength = float(rt.get("strength", 0) or 0)
        if strength > 0.01:
            # entrada extra: máscara oval gerada por geq (feather incluído;
            # o nível 0..255 define a intensidade da mistura no maskedmerge)
            mkin = n_in; n_in += 1
            cmd += ["-f", "lavfi", "-i",
                    f"color=c=black:s={W}x{H}:r={fps}:duration={float(c['dur']):.3f},format=gray"]
            cx = clampf(float(rt.get("x", 0.5)), 0, 1) * W
            cy = clampf(float(rt.get("y", 0.5)), 0, 1) * H
            R = clampf(float(rt.get("r", 0.35)), 0.02, 1.0) * H
            fth = max(1.0, R * 0.4)
            br = max(2, int(6 * (0.4 + 0.6 * strength) * H / 720))
            fc_parts.append(
                f"{lbl}split=2[rts{i}][rtb{i}]"
                f";[rtb{i}]boxblur=luma_radius={br}:luma_power=2:chroma_radius={br}[rtbl{i}]"
                f";[{mkin}:v]geq=lum='255*{strength:.2f}*"
                f"clip(({R:.1f}-hypot(X-{cx:.0f},Y-{cy:.0f}))/{fth:.1f},0,1)'[rtm{i}]"
                f";[rts{i}][rtbl{i}][rtm{i}]maskedmerge[vnm{i}]")
            v_norm_labels[-1] = f"[vnm{i}]"

        # áudio embutido do clip de vídeo (só se o original tiver faixa de áudio)
        if (not c.get("muted") and c.get("hasAudio", True)
                and c.get("_type") != "image"):
            a_chain = _audio_chain(c, idx)
            ms = int(max(0.0, starts[i]) * 1000)
            lbla = f"[ca{len(alabels)}]"
            fc_parts.append(f"{a_chain},adelay={ms}:all=1{lbla}")
            alabels.append(lbla)
            v_audio_labels.append(lbla)

    # ---------- trilha de áudio ----------
    for c in a_clips:
        cmd += ["-i", c["srcPath"]]
        idx = n_in; n_in += 1
        a_chain = _audio_chain(c, idx)
        ms = int(max(0, float(c["start"])) * 1000)
        lbla = f"[ca{len(alabels)}]"
        fc_parts.append(f"{a_chain},adelay={ms}:all=1{lbla}")
        if c.get("duck") and v_audio_labels:
            duck_labels.append(lbla)
        else:
            alabels.append(lbla)

    # ---------- xfade/concat entre clips de vídeo ----------
    if v_clips:
        cur = v_norm_labels[0]
        for i in range(1, len(v_norm_labels)):
            tr = v_clips[i - 1].get("transition") or {}
            ttype = str(tr.get("type", "none"))
            if ttype == "cross":
                ttype = "fade"  # compatibilidade
            td = float(tr.get("dur", 0) or 0) if ttype in XFADES else 0.0
            td = min(td, float(v_clips[i - 1]["dur"]) / 2, float(v_clips[i]["dur"]) / 2)
            if td > 0.01:
                lbl = f"[xv{i}]"
                # o offset do xfade é o início efetivo do clip i (igual à preview)
                fc_parts.append(
                    f"{cur}{v_norm_labels[i]}xfade=transition={ttype}:"
                    f"duration={td:.2f}:offset={max(0.0, starts[i]):.3f}{lbl}")
                cur = lbl
            else:
                lbl = f"[xc{i}]"
                fc_parts.append(f"{cur}{v_norm_labels[i]}concat=n=2:v=1:a=0{lbl}")
                cur = lbl

        # ---------- sobreposições (PiP / green screen) ----------
        for k, oc in enumerate(o_clips):
            if not oc.get("srcPath"):
                continue
            is_img = oc.get("_type") == "image"
            speed = max(0.25, min(4.0, float(oc.get("speed", 1.0))))
            src_len = float(oc["dur"]) * speed
            if is_img:
                cmd += ["-loop", "1", "-t", f"{float(oc['dur']):.3f}", "-i", oc["srcPath"]]
            else:
                cmd += ["-i", oc["srcPath"]]
            idx = n_in; n_in += 1
            ow = max(16, int(W * float(oc.get("scale", 0.3))))
            if is_img:
                ofc = f"[{idx}:v]fps={fps},"
            else:
                ofc = (f"[{idx}:v]trim=start={float(oc.get('srcIn', 0)):.3f}:"
                       f"end={float(oc.get('srcIn', 0)) + src_len:.3f},"
                       f"setpts=(PTS-STARTPTS)/{speed:.4f},fps={fps},")
            ofc += f"scale={ow}:-2,format=rgba"
            ch = oc.get("chroma") or None
            if ch:
                col = hex_color(ch.get("color", "#00b140"))
                ofc += (f",chromakey=color={col}:"
                        f"similarity={clampf(float(ch.get('similarity', 0.2)), 0.01, 1):.2f}:"
                        f"blend={clampf(float(ch.get('blend', 0.1)), 0, 1):.2f}")
            fi, fo = float(oc.get("fadeIn", 0) or 0), float(oc.get("fadeOut", 0) or 0)
            if fi > 0:
                ofc += f",fade=t=in:st=0:d={fi:.2f}:alpha=1"
            if fo > 0:
                ofc += f",fade=t=out:st={max(0, float(oc['dur']) - fo):.2f}:d={fo:.2f}:alpha=1"
            stt = float(oc.get("start", 0))
            ofc += f",setpts=PTS+{stt:.3f}/TB[ovl{k}]"
            fc_parts.append(ofc)
            lbl = f"[ovr{k}]"
            fc_parts.append(
                f"{cur}[ovl{k}]overlay=x=(main_w-overlay_w)*{clampf(float(oc.get('x', 0.7)), 0, 1):.3f}:"
                f"y=(main_h-overlay_h)*{clampf(float(oc.get('y', 0.7)), 0, 1):.3f}:"
                f"enable='between(t,{stt:.2f},{stt + float(oc['dur']):.2f})'{lbl}")
            cur = lbl
            if not oc.get("muted", True) and oc.get("hasAudio", False) and not is_img:
                ach = _audio_chain(oc, idx)
                fc_parts.append(f"{ach},adelay={int(stt * 1000)}:all=1[oa{k}]")
                alabels.append(f"[oa{k}]")

        # ---------- textos ----------
        for j, tc in enumerate(t_clips):
            st_t = float(tc.get("start", 0))
            en_t = st_t + float(tc.get("dur", 4))
            en = f"between(t,{st_t:.2f},{en_t:.2f})"

            # ---- gráficos editoriais (moldura, linha; mira ≈ moldura fina) ----
            g = tc.get("graphic")
            if g in ("frame", "brackets", "line"):
                gcol = hex_color(tc.get("color", "#bfe3ff"))
                if g == "line":
                    gy = int(clampf(float(tc.get("y", 0.5)), 0, 1) * H)
                    gt = max(2, H // 480)
                    fc_parts.append(
                        f"{cur}drawbox=x=0:y={gy}:w=iw:h={gt}:color={gcol}@0.9:t=fill:"
                        f"enable='{en}'[tx{j}g]")
                else:
                    ix, iy = int(W * 0.045), int(H * 0.05)
                    gt = max(2, H // 480)
                    fc_parts.append(
                        f"{cur}drawbox=x={ix}:y={iy}:w={W - ix * 2}:h={H - iy * 2}:"
                        f"color={gcol}@0.9:t={gt}:enable='{en}'[tx{j}g]")
                cur = f"[tx{j}g]"
                continue
            if g == "circle":
                continue  # só na preview (limitação documentada)

            size = max(10, int(float(tc.get("size", 64)) * H / 720))
            col = hex_color(tc.get("color", "#ffffff"))
            style = f"fontsize={size}:fontcolor={col}:{resolve_font(tc)}"
            if tc.get("bg"):
                bg = hex_color(tc.get("bgColor", "#000000"))
                alpha = float(tc.get("bgAlpha", 0.5))
                bw = max(8, size // 4)
                if tc.get("glass"):
                    # Liquid Glass: caixa translúcida mais larga (aproximação;
                    # cantos arredondados e brilho completos só na preview)
                    bw = max(12, int(size * 0.42))
                style += f":box=1:boxcolor={bg}@{alpha:.2f}:boxborderw={bw}"
            x = f"(w-text_w)*{float(tc.get('x', 0.5)):.3f}"
            y_base = f"(h-text_h)*{float(tc.get('y', 0.8)):.3f}"
            # fades reais do texto (entrada/saída suaves) via alpha do drawtext
            fa, fo_ = float(tc.get("fadeIn", 0) or 0), float(tc.get("fadeOut", 0) or 0)
            if fa > 0 or fo_ > 0:
                fa = max(0.01, fa); fo_ = max(0.01, fo_)
                a_in = f"(t-{st_t:.2f})/{fa:.2f}"
                a_out = f"({en_t:.2f}-t)/{fo_:.2f}"
                style += f":alpha='clip(min({a_in}\\,{a_out})\\,0\\,1)'"
            raw_text = str(tc.get("text", ""))
            if tc.get("tracking"):
                raw_text = "\u2009".join(list(raw_text))
            if tc.get("vertical"):
                raw_text = "\n".join(list(raw_text.replace(" ", "")))
            raw_lines = raw_text.split("\n")
            if len(raw_lines) > 1:
                lh = int(size * 1.25)
                for k, line in enumerate(raw_lines):
                    y = f"{y_base}+{k}*{lh}" if k else y_base
                    lbl = f"[tx{j}k{k}]"
                    fc_parts.append(
                        f"{cur}drawtext=text='{esc_drawtext(line)}':{style}"
                        f":x={x}:y={y}:enable='{en}'{lbl}")
                    cur = lbl
            else:
                if tc.get("animIn") in ("typewriter", "letters"):
                    # máquina de escrever: prefixos progressivos (máx. 30 filtros)
                    txt = raw_lines[0]
                    nch = max(1, len(txt))
                    n_chunks = min(nch, 30)
                    step = max(0.03, min(0.15, float(tc["dur"]) / nch))
                    for k in range(n_chunks):
                        n_show = max(1, int(round((k + 1) * nch / n_chunks)))
                        t0 = float(tc["start"]) + k * step
                        en_k = f"between(t,{t0:.2f},{float(tc['start']) + float(tc['dur']):.2f})"
                        lbl = f"[tx{j}w{k}]"
                        fc_parts.append(
                            f"{cur}drawtext=text='{esc_drawtext(txt[:n_show])}':{style}"
                            f":x={x}:y={y_base}:enable='{en_k}'{lbl}")
                        cur = lbl
                else:
                    lbl = f"[tx{j}]"
                    fc_parts.append(
                        f"{cur}drawtext=text='{esc_drawtext(raw_lines[0])}':{style}"
                        f":x={x}:y={y_base}:enable='{en}'{lbl}")
                    cur = lbl

        fc_parts.append(f"{cur}format=yuv420p[vout]")
        vmap = "[vout]"

    # ---------- ducking automático (música baixa com a fala) ----------
    if duck_labels:
        key_ins = []
        for i, l in enumerate(v_audio_labels):
            a2, k2 = f"[va{i}]", f"[vk{i}]"
            fc_parts.append(f"{l}asplit=2{a2}{k2}")
            for jx, ax in enumerate(alabels):
                if ax == l:
                    alabels[jx] = a2
            key_ins.append(k2)
        if len(key_ins) == 1:
            key = key_ins[0]
        else:
            fc_parts.append("".join(key_ins) +
                            f"amix=inputs={len(key_ins)}:duration=longest:normalize=0[spk]")
            if len(duck_labels) > 1:
                fc_parts.append(f"[spk]asplit={len(duck_labels)}"
                                + "".join(f"[dk{i}]" for i in range(len(duck_labels))))
                key = None
            else:
                key = "[spk]"
        for i, l in enumerate(duck_labels):
            klab = f"[dk{i}]" if key is None else key
            fc_parts.append(
                f"{l}{klab}sidechaincompress=threshold=0.02:ratio=8:"
                f"attack=20:release=400[mus{i}]")
            alabels.append(f"[mus{i}]")

    # ---------- mix de áudio ----------
    if alabels:
        mix_ins = "".join(alabels)
        total = _timeline_total(tl)
        fc_parts.append(
            f"{mix_ins}amix=inputs={len(alabels)}:duration=longest:normalize=0,"
            f"apad=whole_dur={total:.3f},loudnorm=I=-14:TP=-1.5:LRA=11[aout]")
        amap = "[aout]"

    if not fc_parts:
        raise ValueError("linha do tempo vazia — nada para renderizar")

    cmd += ["-filter_complex", ";".join(fc_parts)]
    if vmap:
        cmd += ["-map", vmap]
    if amap:
        cmd += ["-map", amap]
    cmd += ["-t", f"{_timeline_total(tl):.3f}"]
    if vmap:
        crf = {"alta": "17", "media": "20", "leve": "23"}.get(settings.get("quality", "media"), "20")
        cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", crf,
                "-pix_fmt", "yuv420p", "-r", str(fps)]
    if amap:
        cmd += ["-c:a", "aac", "-b:a", "192k"]
    if not amap:
        cmd += ["-an"]
    cmd += ["-movflags", "+faststart", str(out_path)]
    return cmd


def video_layout_starts(v_clips: list) -> list[float]:
    """Inícios efetivos dos clips de vídeo na saída (fonte única de verdade).

    Igual ao videoLayout() do frontend: a transição vive no clip ANTERIOR e
    subtrai-se ao acumulado. O backend nunca deve confiar num 'start' enviado
    pelo cliente — calcula sempre aqui.
    """
    starts: list[float] = []
    acc = 0.0
    for i, c in enumerate(v_clips):
        starts.append(acc)
        td = 0.0
        tr = c.get("transition") or {}
        ttype = str(tr.get("type", "none"))
        if ttype == "cross":
            ttype = "fade"  # compatibilidade
        nx = v_clips[i + 1] if i + 1 < len(v_clips) else None
        if nx and ttype in XFADES:
            td = min(float(tr.get("dur", 0) or 0),
                     float(c["dur"]) / 2, float(nx["dur"]) / 2)
        acc += float(c["dur"]) - td
    return starts


def _timeline_total(tl: dict) -> float:
    total = 0.0
    v = tl.get("video", []) or []
    if v:
        starts = video_layout_starts(v)
        total = starts[-1] + float(v[-1]["dur"])
    for c in tl.get("audio", []) + tl.get("text", []) + tl.get("overlay", []):
        total = max(total, float(c.get("start", 0)) + float(c["dur"]))
    return max(total, 1.0)


# ---------------------------------------------------------------------------
# Execução com progresso
# ---------------------------------------------------------------------------
def _run_job(job_id: str, cmd: list[str], out_path: Path, total: float):
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)
        _set(job_id, status="a_renderizar", pid=proc.pid)
        for line in proc.stdout:
            m = re.match(r"out_time_ms=(\d+)", line.strip())
            if m and total > 0:
                secs = int(m.group(1)) / 1_000_000
                _set(job_id, progress=min(0.99, secs / total))
        rc = proc.wait()
        err = proc.stderr.read() if proc.stderr else ""
        if rc == 0 and out_path.exists():
            _set(job_id, status="concluido", progress=1.0,
                 url=f"/api/render/{job_id}/file", filesize=out_path.stat().st_size)
        else:
            tail = "\n".join(err.strip().splitlines()[-8:])
            _set(job_id, status="erro", error=tail or f"ffmpeg saiu com código {rc}")
    except Exception as e:
        _set(job_id, status="erro", error=str(e))


def start_job(tl: dict, settings: dict) -> str:
    job_id = uuid.uuid4().hex[:12]
    out_path = RENDER_DIR / f"{job_id}.mp4"
    cmd = build_command(tl, settings, out_path)
    total = _timeline_total(tl)
    with _LOCK:
        JOBS[job_id] = {"id": job_id, "status": "a_iniciar", "progress": 0.0,
                        "url": None, "error": None, "file": str(out_path)}
    threading.Thread(target=_run_job, args=(job_id, cmd, out_path, total),
                     daemon=True).start()
    return job_id
