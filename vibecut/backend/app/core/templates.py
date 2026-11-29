"""VibeCut AI — Templates Inteligentes ("pequenos realizadores").

Cada template é um pipeline que analisa os assets do utilizador e produz
uma timeline completa (estrutura narrativa, textos, movimentos de câmara,
transições, filtros, música e efeitos). Devolve SEMPRE uma NOVA timeline —
o projeto do utilizador nunca é destruído.

Se existir uma chave de IA no backend/.env, os textos (slogans, legendas,
roteiro) são gerados pelo LLM; sem chave, usamos os textos do utilizador
ou defaults inteligentes. Tudo o resto funciona offline.
"""
from pathlib import Path

# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def _photo_exif(path: Path) -> dict:
    """Data + GPS dos EXIF (Pillow). Nunca falha."""
    try:
        from PIL import Image, ExifTags
        im = Image.open(path)
        ex = im.getexif()
        out: dict = {}
        dt = ex.get(36867) or ex.get(306)  # DateTimeOriginal / DateTime
        if dt:
            out["date"] = str(dt)
        gps_raw = ex.get_ifd(34853) if hasattr(ex, "get_ifd") else None
        if gps_raw:
            def conv(v):
                try:
                    return float(v[0]) + float(v[1]) / 60 + float(v[2]) / 3600
                except Exception:
                    return None
            lat, lon = conv(gps_raw.get(2)), conv(gps_raw.get(4))
            if lat is not None and lon is not None:
                if gps_raw.get(1) == "S":
                    lat = -lat
                if gps_raw.get(3) == "W":
                    lon = -lon
                out["gps"] = (round(lat, 5), round(lon, 5))
        return out
    except Exception:
        return {}


def _place_name(gps: tuple[float, float]) -> str:
    """Coordenadas → etiqueta curta (sem internet: mostra as coordenadas)."""
    la, lo = gps
    ns = "N" if la >= 0 else "S"
    ew = "E" if lo >= 0 else "W"
    return f"{abs(la):.2f}°{ns} {abs(lo):.2f}°{ew}"


def _base_timeline(assets: list[dict], params: dict) -> tuple[dict, list[str]]:
    """Timeline inicial: cada asset vira um clip sequencial (fotos = ken burn)."""
    aspect = params.get("aspect", "9:16")
    photo_dur = float(params.get("photoDur", 3.0))
    clips = []
    notes: list[str] = []
    for k, a in enumerate(assets):
        if a.get("type") == "image":
            dur = photo_dur
        else:
            dur = max(0.5, min(float(a.get("duration") or 4.0),
                               float(params.get("maxClipDur", 6.0))))
        c = {
            "id": f"tpl{k}", "kind": "video", "assetId": a["id"],
            "dur": round(dur, 2), "srcIn": 0, "speed": 1, "volume": 1,
            "muted": False, "fadeIn": 0, "fadeOut": 0, "fit": "cover",
            "transition": {"type": "none", "dur": 0},
            "filters": {}, "_type": a.get("type", "video"),
        }
        if a.get("type") == "image":
            c["animIn"] = "zoom"          # ken burns de entrada
            c["animDur"] = min(1.2, dur / 2)
        clips.append(c)
    tl = {"aspect": aspect, "fps": 30, "video": clips, "audio": [], "text": []}
    notes.append(f"{len(clips)} clips criados ({sum(1 for a in assets if a.get('type') == 'image')} fotos, "
                 f"{sum(1 for a in assets if a.get('type') != 'image')} vídeos).")
    return tl, notes


def _text_clip(tl: dict, i: int, text: str, start: float, dur: float, *,
               size: int = 56, y: float = 0.42, color: str = "#ffffff",
               bg: bool = False, bg_color: str = "#0b0b0b", bg_alpha: float = 0.55,
               anim: str = "slide", font: str = "Montserrat", fade: float = 0.35) -> None:
    tl["text"].append({
        "id": f"t{i}", "kind": "text", "text": text, "start": round(start, 2),
        "dur": round(dur, 2), "x": 0.5, "y": y, "size": size, "color": color,
        "bg": bg, "bgColor": bg_color, "bgAlpha": bg_alpha,
        "bold": True, "italic": False, "font": font,
        "fadeIn": fade, "fadeOut": fade, "animIn": anim, "animOut": "fade",
    })


def _add_music(tl: dict, asset: dict | None, volume: float = 0.3,
               changes: list[str] | None = None) -> None:
    if not asset:
        changes.append("Sem música na biblioteca — importa um áudio para o fundo musical.")
        return
    total = sum(float(c["dur"]) for c in tl["video"])
    tl["audio"].append({
        "id": "mus", "kind": "audio", "assetId": asset["id"],
        "start": 0, "dur": round(total, 2), "srcIn": 0, "speed": 1,
        "volume": volume, "fadeIn": 1.0, "fadeOut": 1.5,
    })
    changes.append(f"Música de fundo «{asset.get('name', '')}» com fade ({volume:.0%}).")


def _llm_lines(prompt: str, n: int = 3) -> list[str]:
    """Pede N linhas curtas ao LLM (opcional). Devolve [] sem chaves/erro."""
    try:
        from .ai import ChatIn, chat, ENV_KEYS, key_for
        import os
        for prov in ("anthropic", "openai", "groq", "openrouter", "gemini"):
            if not (os.environ.get(ENV_KEYS[prov]) or ""):
                continue
            try:
                r = chat(ChatIn(
                    provider=prov,
                    prompt=f"{prompt}\n\nDevolve exatamente {n} linhas, uma por linha, "
                           "sem numeração nem explicações.",
                    system="Escreve em português europeu, frases curtas de anúncio.",
                ))
                text = (r or {}).get("text") or ""
                lines = [l.strip().strip('"').strip("-• ") for l in text.splitlines() if l.strip()]
                if len(lines) >= min(2, n):
                    return lines[:n]
            except Exception:
                continue
    except Exception:
        pass
    return []


# ---------------------------------------------------------------------------
# Template 1 — Product Cinema AI (anúncio profissional de produto)
# ---------------------------------------------------------------------------

def product_cinema(assets: list[dict], params: dict, changes: list[str]) -> dict:
    tl, notes = _base_timeline(assets, params)
    changes.extend(notes)
    product = params.get("title") or "O teu produto"
    tagline = params.get("tagline") or ""
    cta = params.get("cta") or "Encomenda já!"
    total = sum(float(c["dur"]) for c in tl["video"])

    # copy publicitária: LLM se disponível, senão estrutura fixa
    llm = _llm_lines(f"Cria um anúncio curto para o produto «{product}». "
                     f"Tagline base: «{tagline}». Escreve 3 frases curtas: gancho, benefício, chamada à ação.")
    lines = llm or [f"{product}", tagline or "Qualidade que se sente", cta]
    changes.append("Copy publicitária gerada com IA."
                   if llm else "Copy publicitária com estrutura fixa (sem chave de IA — usa os teus textos).")

    # estrutura: gancho → produto → benefício → CTA (Ken Burns alternado)
    kinds = ["zoom", "none", "zoom"]
    for k, c in enumerate(tl["video"]):
        c["filters"] = {"curve": "curvaS", "contrast": 1.08, "saturation": 1.06,
                        "brightness": 0.02}
        if k < len(tl["video"]) - 1:
            c["transition"] = {"type": "zoomin" if k % 2 == 0 else "fade", "dur": 0.5}
        if c.get("animIn") is None and k > 0:
            c["animIn"] = kinds[k % len(kinds)]
            c["animDur"] = 0.8
    _text_clip(tl, 0, lines[0], 0.3, min(2.5, total / 3), size=72, y=0.38, anim="pop")
    _text_clip(tl, 1, lines[1], total / 3, min(2.5, total / 3), size=46, y=0.78,
               color="#ffe23e", bg=True, bg_alpha=0.6)
    _text_clip(tl, 2, lines[2], max(0, total - 2.5), 2.2, size=58, y=0.5, anim="pop",
               color="#ffffff", bg=True, bg_color="#0b2a4a", bg_alpha=0.8)
    changes.append(f"Estrutura de anúncio: gancho → produto → CTA ({total:.1f}s).")
    _add_music(tl, params.get("musicAsset"), 0.28, changes)
    changes.append("Filtro de cinema (Curva S) + movimentos de câmara aplicados.")
    return tl


# ---------------------------------------------------------------------------
# Template 2 — Property Film AI (vídeo imobiliário multi-formato)
# ---------------------------------------------------------------------------

def property_film(assets: list[dict], params: dict, changes: list[str]) -> dict:
    tl, notes = _base_timeline(assets, params)
    changes.extend(notes)
    rooms = params.get("rooms") or []       # etiquetas por clip (ex.: Sala, Cozinha...)
    title = params.get("title") or "Visita guiada"
    cta = params.get("cta") or "Agenda a tua visita 💙"
    total = sum(float(c["dur"]) for c in tl["video"])

    _text_clip(tl, 0, title, 0.3, min(2.2, total / 3), size=64, y=0.4, anim="slide")
    for k, c in enumerate(tl["video"]):
        c["filters"] = {"curve": "contraste", "autoWB": 1, "brightness": 0.02}
        if k < len(tl["video"]) - 1:
            c["transition"] = {"type": "smoothleft", "dur": 0.6}
        start = sum(float(x["dur"]) for x in tl["video"][:k])
        label = rooms[k] if k < len(rooms) else ""
        if label:
            _text_clip(tl, 10 + k, label, start + 0.3, min(2.2, c["dur"] - 0.5),
                       size=40, y=0.85, bg=True, bg_alpha=0.55)
    _text_clip(tl, 50, cta, max(0, total - 2.6), 2.4, size=52, y=0.5,
               anim="pop", bg=True, bg_color="#0b2a4a", bg_alpha=0.8)
    changes.append(f"Percurso visual com {len(rooms) or 0} divisões etiquetadas.")
    _add_music(tl, params.get("musicAsset"), 0.25, changes)
    changes.append("Filtro claro com balanço de brancos automático (ideal para interiores).")
    changes.append("Exporta em 9:16 (Instagram/TikTok) e 16:9 (YouTube/portais) — muda a proporção e exporta outra vez.")
    return tl


# ---------------------------------------------------------------------------
# Template 3 — StoryTrip AI (viagem → história com início, meio e fim)
# ---------------------------------------------------------------------------

def storytrip(assets: list[dict], params: dict, changes: list[str]) -> dict:
    # ordenar fotos/vídeos por data EXIF quando existir (cronologia da viagem)
    meta = []
    for a in assets:
        info = {}
        p = a.get("_path")
        if p and a.get("type") == "image":
            info = _photo_exif(Path(p))
        meta.append((info.get("date") or "9999", a, info))
    meta.sort(key=lambda x: x[0])
    ordered = [a for _, a, _ in meta]
    n_exif = sum(1 for _, _, i in meta if i.get("date"))
    changes.append("Cronologia pela data EXIF das fotos." if n_exif >= 2
                   else "Sem EXIF — ordem da biblioteca mantida.")

    tl, notes = _base_timeline(ordered, params)
    changes.extend(notes)
    title = params.get("title") or "A Nossa Viagem"
    total = sum(float(c["dur"]) for c in tl["video"])

    # narrativa: título → momentos → final
    _text_clip(tl, 0, title, 0.4, min(2.6, total / 3), size=68, y=0.4,
               color="#ffe9c4", anim="slide")
    n_mom = max(1, (len(tl["video"]) - 1) // 2)  # legendas de momento a meio
    pos = 0.0
    day = 1
    for k, c in enumerate(tl["video"]):
        start = pos
        pos += float(c["dur"])
        if k < len(tl["video"]) - 1:
            c["transition"] = {"type": "fade" if k % 2 == 0 else "circleopen", "dur": 0.6}
        c["filters"] = {"curve": "fade", "saturation": 1.12, "brightness": 0.04,
                        "temperature": 25}
        _, _, info = meta[k] if k < len(meta) else (None, None, {})
        label = info.get("date", "")[:10] if info.get("date") else f"Dia {day}"
        if info.get("gps"):
            label += f" · {_place_name(info['gps'])}"
        if k % 2 == 1 and k < len(tl["video"]) - 1:
            _text_clip(tl, 10 + k, label, start + 0.4, min(2.0, c["dur"] - 0.4),
                       size=34, y=0.88, bg=True, bg_alpha=0.5)
        if info.get("date") and k > 0 and label.startswith("20"):
            day += 1
    _text_clip(tl, 40, params.get("cta") or "Fim da viagem ✨",
               max(0, total - 2.2), 2.0, size=48, y=0.5, anim="pop",
               bg=True, bg_color="#0b0b0b", bg_alpha=0.6)
    changes.append(f"História em 3 atos: título → {len(tl['video']) - 1} momentos → final "
                   f"({total:.1f}s, ritmo de slideshow cinematográfico).")
    _add_music(tl, params.get("musicAsset"), 0.3, changes)
    changes.append("Look de viagem: curva fade + tons quentes (golden hour).")
    return tl


# ---------------------------------------------------------------------------
# Registo de templates
# ---------------------------------------------------------------------------

TEMPLATES = {
    "product_cinema": {
        "id": "product_cinema",
        "emoji": "🛍️",
        "name": "Product Cinema AI",
        "desc": "Anúncio profissional de produto: gancho → produto → benefício → CTA, com movimentos de câmara, copy publicitária e música.",
        "fields": ["title", "tagline", "cta", "aspect", "photoDur", "musicAssetId"],
    },
    "property_film": {
        "id": "property_film",
        "emoji": "🏠",
        "name": "Property Film AI",
        "desc": "Vídeo imobiliário: percurso visual com divisões etiquetadas, luz clara e CTA. Exporta em 9:16 e 16:9.",
        "fields": ["title", "rooms", "cta", "aspect", "musicAssetId"],
    },
    "storytrip": {
        "id": "storytrip",
        "emoji": "🧳",
        "name": "StoryTrip AI",
        "desc": "Transforma fotos e vídeos de viagem numa história: cronologia por EXIF, legendas de data/local, ritmo e final.",
        "fields": ["title", "cta", "aspect", "photoDur", "musicAssetId"],
    },
}


def build_template(tid: str, assets: list[dict], params: dict) -> tuple[dict, list[str]]:
    """Ponto de entrada: devolve (nova timeline, alterações)."""
    if tid not in TEMPLATES:
        raise ValueError(f"template desconhecido: {tid}")
    assets = [a for a in assets if a] or []
    if not assets:
        raise ValueError("sem assets para o template")
    changes: list[str] = []
    if tid == "product_cinema":
        tl = product_cinema(assets, params, changes)
    elif tid == "property_film":
        tl = property_film(assets, params, changes)
    else:
        tl = storytrip(assets, params, changes)
    return tl, changes
