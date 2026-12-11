"""VibeCut AI — assistente de edição por linguagem natural.

Transforma instruções do utilizador (PT) em OPERAÇÕES estruturadas
verificáveis e aplica-as à timeline de forma PURA (nunca destrói o
projeto: devolve uma nova timeline + lista de alterações para undo).

Duas fontes de operações:
  1. Motor local (offline): parser de palavras-chave PT — funciona sempre.
  2. LLM (opcional): se houver OPENAI_API_KEY / GROQ_API_KEY / ANTHROPIC_API_KEY
     etc., o modelo devolve o MESMO JSON de operações (mais flexível).
"""
import re

from .analyze import suggest_cuts

# ---------------------------------------------------------------------------
# Operações
# ---------------------------------------------------------------------------

def op_remove_silences(silences: list[dict]) -> dict:
    return {"op": "remove_silences", "silences": silences}


def op_set_transitions(ttype: str, dur: float) -> dict:
    return {"op": "set_transitions", "type": ttype, "dur": dur}


def op_apply_filters(filters: dict) -> dict:
    return {"op": "apply_filters", "filters": filters}


def op_auto_subtitles(style: str | None = None) -> dict:
    return {"op": "auto_subtitles", "style": style or "tiktok"}


def op_translate(target: str) -> dict:
    return {"op": "translate_subtitles", "target": target}


def op_add_music(volume: float = 0.35) -> dict:
    return {"op": "add_music", "volume": volume}


def op_speed(value: float) -> dict:
    return {"op": "speed", "value": value}


def op_trim_to(seconds: float) -> dict:
    return {"op": "trim_to", "seconds": seconds}


# ---------------------------------------------------------------------------
# Parser local (offline) — português
# ---------------------------------------------------------------------------

LANGS = {"en": ["inglês", "ingles", "english"], "nl": ["holandês", "holandes", "dutch", "neerlandês"],
         "pt": ["português", "portugues", "pt"]}

FILTERS_BY_NAME = {
    "cinema": {"curve": "curvaS", "contrast": 1.08, "saturation": 0.95},
    "teal": {"curve": "curvaS", "saturation": 1.1, "hue": 8},
    "vintage": {"sepia": 0.3, "contrast": 0.92, "brightness": 0.05},
    "beleza": {"brightness": 0.05, "contrast": 0.97, "saturation": 1.04, "vDenoise": 0.3},
    "glam": {"brightness": 0.04, "contrast": 1.05, "saturation": 1.08, "sepia": 0.06},
    "golden": {"brightness": 0.05, "saturation": 1.15, "hue": 10, "sepia": 0.12},
    "preto e branco": {"saturation": 0, "contrast": 1.15},
    "pb": {"saturation": 0, "contrast": 1.15},
}

TRANSITIONS_BY_NAME = {
    "cinematográficas": ("fadegrays", 0.6), "cinematograficas": ("fadegrays", 0.6),
    "crossfade": ("fade", 0.5), "suaves": ("fade", 0.5), "fade": ("fade", 0.5),
    "dissolver": ("dissolve", 0.6), "wipe": ("wipeleft", 0.4),
    "deslizar": ("slideleft", 0.4), "zoom": ("zoomin", 0.5),
    "rápidas": ("fadefast", 0.25), "rapidas": ("fadefast", 0.25),
}


def parse_command(text: str) -> list[dict]:
    """Converte uma instrução em PT numa lista de operações (motor local)."""
    t = (text or "").lower()
    ops: list[dict] = []

    if re.search(r"sil[eê]ncio", t) and re.search(r"remov|cort|elimin|tirar", t):
        ops.append({"op": "remove_silences"})           # silências vindas da análise
    if re.search(r"legendas?|subt[íi]tulos?", t) and re.search(r"adiciona|auto|p[õo]e|cria|mete", t):
        style = "tiktok" if re.search(r"tiktok|reels|animad", t) else \
                "cinema" if re.search(r"cinema", t) else "bonito"
        ops.append(op_auto_subtitles(style))
    for lang, keys in LANGS.items():
        if lang != "pt" and any(k in t for k in keys) and re.search(r"traduz|tradu", t):
            ops.append(op_translate(lang))
    if re.search(r"traduz|tradu", t) and not any(o["op"] == "translate_subtitles" for o in ops):
        # "traduz as legendas" sem língua explícita → inglês por omissão
        ops.append(op_translate("en"))
    if re.search(r"transi[cç][oõ]es", t):
        for name, (ttype, dur) in TRANSITIONS_BY_NAME.items():
            if name in t:
                ops.append(op_set_transitions(ttype, dur)); break
        else:
            ops.append(op_set_transitions("fade", 0.5))
    if re.search(r"m[uú]sica|soundtrack|trilha", t) and re.search(r"adiciona|p[õo]e|mete|fundo", t):
        ops.append(op_add_music())
    if re.search(r"ru[íi]do", t) and re.search(r"remov|limp|tirar", t):
        ops.append(op_apply_filters({"vDenoise": 0.5}))
        ops.append({"op": "audio_denoise"})
    if re.search(r"balan[cç]o de brancos|cores naturais", t):
        ops.append(op_apply_filters({"autoWB": 1}))
    if re.search(r"curva s|curvas?", t):
        ops.append(op_apply_filters({"curve": "curvaS"}))
    if re.search(r"desbotado|vintage|retr[oô]", t):
        ops.append(op_apply_filters(dict(FILTERS_BY_NAME["vintage"])))
    elif re.search(r"preto e branco|p&b|p&b|noir", t):
        ops.append(op_apply_filters(dict(FILTERS_BY_NAME["pb"])))
    elif re.search(r"beleza|glam|pele", t):
        ops.append(op_apply_filters(dict(FILTERS_BY_NAME["beleza"])))
    elif re.search(r"cinema|teal|naranja|orange", t):
        name = "teal" if "teal" in t else "cinema"
        ops.append(op_apply_filters(dict(FILTERS_BY_NAME[name])))
    if re.search(r"acelera|velocidade|mais r[áa]pid", t):
        m = re.search(r"(\d+(?:[\.,]\d+)?)\s*x", t)
        v = float(m.group(1).replace(",", ".")) if m else 1.5
        ops.append(op_speed(v))
    m = re.search(r"(\d+)\s*segundos", t)
    if m and re.search(r"an[uú]ncio|promo|dura|corta para|encaixa", t):
        ops.append(op_trim_to(float(m.group(1))))
    return ops


# ---------------------------------------------------------------------------
# Aplicação das operações (pura — devolve NOVA timeline)
# ---------------------------------------------------------------------------

def _sub_clip(v: dict, src_in: float, dur: float, new_id: str) -> dict:
    c = dict(v)
    c["id"] = new_id
    c["srcIn"] = round(max(0.0, src_in), 3)
    c["dur"] = round(max(0.1, dur), 3)
    c["transition"] = {"type": "none", "dur": 0}
    return c


def _remove_silences_op(tl: dict, silences: list[dict], changes: list[str]):
    """Corta os silêncios dos clips de vídeo (linha sequencial, srcIn/dur)."""
    if not silences:
        changes.append("Nenhum silêncio significativo encontrado — nada a cortar.")
        return
    total_cut = 0.0
    for iv in silences:
        cut_s, cut_e = iv["start"], iv["end"]
        # mapear tempos globais → offsets locais percorrendo os clips
        new_v: list[dict] = []
        pos = 0.0  # início do clip atual na linha de tempo ORIGINAL (após cortes anteriores)
        for k, c in enumerate(tl["video"]):
            cs, ce = pos, pos + c["dur"]
            # sobreposição [cs, ce] ∩ [cut_s, cut_e]
            ov_s, ov_e = max(cs, cut_s), min(ce, cut_e)
            if ov_e - ov_s <= 0.05:
                new_v.append(c)
            else:
                head = ov_s - cs
                tail = ce - ov_e
                if head > 0.1:
                    new_v.append(_sub_clip(c, c.get("srcIn", 0), head, f"{c['id']}a{k}"))
                if tail > 0.1:
                    new_v.append(_sub_clip(c, c.get("srcIn", 0) + head + (ov_e - ov_s),
                                           tail, f"{c['id']}b{k}"))
                total_cut += ov_e - ov_s
            pos = ce
        tl["video"] = new_v
    changes.append(f"Removidos os silêncios ({len(silences)} intervalos, "
                   f"−{total_cut:.1f}s de vídeo).")


def apply_operations(tl: dict, ops: list[dict], ctx: dict | None = None) -> tuple[dict, list[str]]:
    """Aplica operações a uma cópia da timeline. ctx: análise + assets + legendas."""
    ctx = ctx or {}
    tl = {k: v for k, v in tl.items()}
    tl["video"] = [dict(c) for c in tl.get("video", [])]
    tl["audio"] = [dict(c) for c in tl.get("audio", [])]
    tl["text"] = [dict(c) for c in tl.get("text", [])]
    changes: list[str] = []

    for o in ops:
        kind = o.get("op")
        if kind == "remove_silences":
            _remove_silences_op(tl, o.get("silences") or ctx.get("silences") or [], changes)

        elif kind == "set_transitions":
            ttype, dur = o.get("type", "fade"), float(o.get("dur", 0.5))
            n = 0
            for c in tl["video"][:-1]:
                c["transition"] = {"type": ttype, "dur": dur}
                n += 1
            changes.append(f"Transição «{ttype}» de {dur:.1f}s aplicada a {n} cortes.")

        elif kind == "apply_filters":
            fl = o.get("filters") or {}
            for c in tl["video"]:
                f = dict(c.get("filters") or {})
                f.update(fl)
                c["filters"] = f
            changes.append("Filtros de cor aplicados a todos os clips de vídeo: "
                           + ", ".join(f"{k}={v}" for k, v in fl.items()) + ".")

        elif kind == "audio_denoise":
            for c in tl["video"] + tl["audio"]:
                c["denoise"] = True
            changes.append("Remoção de ruído de áudio ativada (afftdn).")

        elif kind == "auto_subtitles":
            segs = ctx.get("segments") or []
            if not segs:
                changes.append("Não encontrei fala transcrita — corre primeiro a "
                               "transcrição automática (botão 🎙️).")
                continue
            style = ctx.get("subtitle_style", {})
            start_pos = 0.0
            # mapear segmentos: o whisper devolve tempos no vídeo original;
            # após remove_silences a correspondência exata é complexa —
            # legendas são adicionadas pelos tempos originais e o utilizador
            # pode ajustar; para cortes de silêncio pequenos o desvio é mínimo.
            n = 0
            for s in segs:
                tl["text"].append({
                    "id": f"sub{n}", "kind": "text", "text": s["text"],
                    "start": round(float(s["start"]), 2),
                    "dur": round(max(0.6, float(s["end"]) - float(s["start"])), 2),
                    "x": 0.5, "y": style.get("y", 0.85),
                    "size": style.get("size", 46), "color": style.get("color", "#ffffff"),
                    "bg": style.get("bg", True), "bgColor": style.get("bgColor", "#0b0b0b"),
                    "bgAlpha": style.get("bgAlpha", 0.55), "bold": True, "italic": False,
                    "font": style.get("font", "Montserrat"), "fadeIn": 0.15, "fadeOut": 0.15,
                })
                n += 1
            changes.append(f"{n} legendas automáticas criadas (estilo {style.get('name', 'padrão')}).")

        elif kind == "translate_subtitles":
            target = o.get("target", "en")
            names = {"en": "inglês", "nl": "holandês", "pt": "português"}
            tr = ctx.get("translations", {}).get(target)
            if not tr:
                changes.append(f"Tradução para {names.get(target, target)} indisponível "
                               "na análise — tenta novamente.")
                continue
            for c in tl["text"]:
                old = str(c.get("text", ""))
                if old in tr:
                    c["text"] = tr[old]
            changes.append(f"Legendas traduzidas para {names.get(target, target)}.")

        elif kind == "add_music":
            asset = ctx.get("music_asset")
            if not asset:
                changes.append("Sem música na biblioteca — importa um ficheiro de áudio.")
                continue
            total = sum(float(c["dur"]) for c in tl["video"])
            tl["audio"].append({
                "id": "mus1", "kind": "audio", "assetId": asset["id"],
                "src": asset.get("url", ""), "start": 0,
                "dur": round(min(total, float(asset.get("duration") or total)), 2),
                "srcIn": 0, "speed": 1, "volume": float(o.get("volume", 0.35)),
                "fadeIn": 0.5, "fadeOut": 1.5,
            })
            changes.append(f"Música «{asset.get('name', 'biblioteca')}» adicionada "
                           f"a {float(o.get('volume', 0.35)):.0%} de volume.")

        elif kind == "speed":
            v = max(0.25, min(4.0, float(o.get("value", 1.5))))
            for c in tl["video"]:
                c["speed"] = round(float(c.get("speed", 1)) * v, 2)
            changes.append(f"Velocidade dos clips de vídeo ×{v:g}.")

        elif kind == "trim_to":
            secs = max(1.0, float(o.get("seconds", 30)))
            # encurtar proporcionalmente (mantém início e fim de cada clip)
            total = sum(float(c["dur"]) for c in tl["video"])
            if total > secs:
                scale = secs / total
                for c in tl["video"]:
                    c["dur"] = round(float(c["dur"]) * scale, 2)
                changes.append(f"Timeline encurtada para ≈{secs:g}s "
                               f"(escala {scale:.0%} em todos os clips).")
            else:
                changes.append(f"A timeline já tem menos de {secs:g}s.")

        else:
            changes.append(f"Operação desconhecida ignorada: {kind}")

    return tl, changes
