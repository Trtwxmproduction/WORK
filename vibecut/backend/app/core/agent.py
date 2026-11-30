"""VibeCut Agent — API de edição local para assistentes de IA/automação.

Estado do projeto ativo em memória (com histórico undo/redo), operações
VALIDADAS e REVERSÍVEIS, e serialização estruturada do projeto (IDs
estáveis, ficheiros, trilhas, in/out de origem, posições, durações,
transições, texto, áudio, proporção e estado de exportação).

Os ficheiros originais de mídia nunca são alterados. Operações destrutivas
(sobrescrever/apagar projetos) exigem confirmação explícita.
"""
import json
import re
import uuid
from pathlib import Path

from ..core.paths import MEDIA_DIR, PROJECTS_DIR
from ..core.ffmpeg_render import target_size, video_layout_starts, CURVE_PRESETS

SCHEMA = "vibecut-agent/1"
ASPECTS = ("16:9", "9:16", "1:1", "4:5")
RESOLUTIONS = ("720", "1080", "1440", "1800", "2160", "4320")
FPS_MIN, FPS_MAX = 1, 240
TRANSITION_TYPES = {
    "none", "fade", "fadeblack", "fadewhite", "fadefast", "fadeslow", "fadegrays",
    "wipeleft", "wiperight", "wipeup", "wipedown", "wipetl", "wipetr",
    "wipebl", "wipebr", "slideleft", "slideright", "slideup", "slidedown",
    "circleopen", "circleclose", "circlecrop", "rectcrop", "dissolve",
    "pixelize", "radial", "hblur", "distance", "smoothleft", "smoothright",
    "smoothup", "smoothdown", "horzopen", "horzclose", "vertopen", "vertclose",
    "diagtl", "diagtr", "diagbl", "diagbr", "hlslice", "hrslice",
    "vuslice", "vdslice", "squeezeh", "squeezev", "zoomin",
    "hlwind", "hrwind", "vuwind", "vdwind", "coverleft", "coverright",
    "coverup", "coverdown", "revealleft", "revealright", "revealup", "revealdown",
}
V_PATCH = {"speed", "volume", "muted", "fadeIn", "fadeOut", "fit",
           "transition", "filters", "animIn", "animOut", "animDur",
           "retouch", "beauty", "reverse"}
A_PATCH = {"start", "dur", "srcIn", "speed", "volume", "fadeIn", "fadeOut", "duck"}
O_PATCH = {"assetId", "start", "dur", "srcIn", "speed", "x", "y", "scale",
           "muted", "volume", "fadeIn", "fadeOut", "chroma", "fit"}
T_PATCH = {"text", "start", "dur", "x", "y", "size", "color", "bg",
           "bgColor", "bgAlpha", "bold", "italic", "font",
           "fadeIn", "fadeOut", "animIn", "animOut",
           "glass", "bgRadius", "borderColor", "borderAlpha"}
ANIMS = {"none", "fade", "zoom", "slide-left", "slide-right", "slide-up", "slide-down"}
T_ANIMS = {"none", "fade", "slide", "pop", "typewriter"}

FONTS_APPLE = ["SF Pro Display", "SF Pro Rounded", "SF Pro Text", "New York"]


def safe_name(name: str) -> str:
    return "".join(ch for ch in (name or "") if ch.isalnum() or ch in "_- ")[:60].strip() or "sem-nome"


def project_path(name: str) -> Path:
    return PROJECTS_DIR / f"{safe_name(name)}.json"


def list_projects() -> list[str]:
    return sorted(p.stem for p in PROJECTS_DIR.glob("*.json"))


def default_project(name: str, aspect: str = "16:9", fps: int = 30) -> dict:
    return {
        "schema": SCHEMA,
        "name": safe_name(name),
        "settings": {"aspect": aspect, "fps": int(fps), "resolution": "1080"},
        "assetIds": [],
        "timeline": {"fps": int(fps), "aspect": aspect, "video": [], "audio": [], "text": [], "overlay": []},
    }


def load_project(name: str) -> dict:
    """Abre um projeto em disco. Aceita o schema novo, o formato do editor
    ({"timeline": …}) ou uma timeline simples (compatibilidade)."""
    p = project_path(name)
    if not p.exists():
        raise FileNotFoundError(f"projeto '{safe_name(name)}' não encontrado")
    data = json.loads(p.read_text(encoding="utf-8"))
    proj = normalize_project(data, name)
    return proj


def normalize_project(data: dict, name: str | None = None) -> dict:
    tl = data.get("timeline") or data.get("tl")
    if not isinstance(tl, dict) or "video" not in tl:
        tl = data if isinstance(data.get("video"), list) else None
    if tl is None:
        raise ValueError("ficheiro de projeto sem timeline reconhecível")
    tl = {
        "fps": int(tl.get("fps") or 30),
        "aspect": tl.get("aspect") if tl.get("aspect") in ASPECTS else "16:9",
        "video": list(tl.get("video") or []),
        "audio": list(tl.get("audio") or []),
        "text": list(tl.get("text") or []),
        "overlay": list(tl.get("overlay") or tl.get("overlays") or []),
    }
    st = data.get("settings") or {}
    settings = {
        "aspect": st.get("aspect") if st.get("aspect") in ASPECTS else tl["aspect"],
        "fps": int(st.get("fps") or tl["fps"]),
        "resolution": str(st.get("resolution") or "1080"),
    }
    if settings["resolution"] not in RESOLUTIONS:
        settings["resolution"] = "1080"
    return {
        "schema": SCHEMA,
        "name": safe_name(name or data.get("name") or "sem-nome"),
        "settings": settings,
        "assetIds": [str(a) for a in (data.get("assetIds") or data.get("assets") or [])],
        "timeline": tl,
    }


def save_project(proj: dict) -> Path:
    p = project_path(proj["name"])
    p.write_text(json.dumps(proj, ensure_ascii=False), encoding="utf-8")
    return p


# ---------------------------------------------------------------------------
# Sessão ativa (memória) — projeto + histórico undo/redo
# ---------------------------------------------------------------------------

SESSION: dict = {"project": None, "past": [], "future": [], "rev": 0}
MAX_HISTORY = 60


def revision() -> int:
    return SESSION.get("rev", 0)


def active() -> dict | None:
    return SESSION["project"]


def require_active() -> dict:
    if not SESSION["project"]:
        raise PermissionError("nenhum projeto ativo — cria ou abre um projeto primeiro "
                              "(POST /api/agent/project/new ou /project/open)")
    return SESSION["project"]


def _snapshot():
    import copy
    SESSION["past"] = (SESSION["past"] + [copy.deepcopy(SESSION["project"])])[-MAX_HISTORY:]
    SESSION["future"] = []


def can_undo() -> int:
    return len(SESSION["past"])


def can_redo() -> int:
    return len(SESSION["future"])


def commit(mutator):
    """Atómico: aplica a mutação numa CÓPIA do projeto — se qualquer passo
    falhar, o projeto ativo fica intacto e não suja o histórico."""
    import copy
    require_active()
    cand = copy.deepcopy(SESSION["project"])
    note = mutator(cand)
    SESSION["past"] = (SESSION["past"] + [copy.deepcopy(SESSION["project"])])[-MAX_HISTORY:]
    SESSION["project"] = cand
    SESSION["future"] = []
    SESSION["rev"] = SESSION.get("rev", 0) + 1
    return note


def undo() -> bool:
    if not SESSION["past"]:
        return False
    import copy
    SESSION["future"] = (SESSION["future"] + [copy.deepcopy(SESSION["project"])])[-MAX_HISTORY:]
    SESSION["project"] = SESSION["past"].pop()
    SESSION["rev"] = SESSION.get("rev", 0) + 1
    return True


def redo() -> bool:
    if not SESSION["future"]:
        return False
    import copy
    SESSION["past"] = (SESSION["past"] + [copy.deepcopy(SESSION["project"])])[-MAX_HISTORY:]
    SESSION["project"] = SESSION["future"].pop()
    SESSION["rev"] = SESSION.get("rev", 0) + 1
    return True


# ---------------------------------------------------------------------------
# Utilidades de timeline
# ---------------------------------------------------------------------------

def find_clip(proj: dict, clip_id: str) -> tuple[str, dict]:
    tl = proj["timeline"]
    for kind in ("video", "audio", "text", "overlay"):
        for c in tl.get(kind, []):
            if c.get("id") == clip_id:
                return kind, c
    raise ValueError(f"clip '{clip_id}' não encontrado")


def timeline_duration(tl: dict) -> float:
    starts = video_layout_starts(tl["video"])
    total = 0.0
    for c, s in zip(tl["video"], starts):
        total = max(total, s + float(c.get("dur", 0)))
    for c in tl["audio"] + tl["text"] + tl.get("overlay", []):
        total = max(total, float(c.get("start", 0)) + float(c.get("dur", 0)))
    return round(total, 3)


def src_out(c: dict) -> float:
    return round(float(c.get("srcIn", 0)) + float(c.get("dur", 0)) * float(c.get("speed", 1)), 3)


# ---------------------------------------------------------------------------
# Serialização estruturada (contrato estável para IA/automação)
# ---------------------------------------------------------------------------

def structured_state(proj: dict, registry: dict, exports: list | None = None) -> dict:
    tl = proj["timeline"]
    starts = video_layout_starts(tl["video"])
    assets = {}
    for aid in proj.get("assetIds", []):
        a = registry.get(aid) or {}
        assets[aid] = {
            "id": aid,
            "filename": a.get("file", ""),
            "name": a.get("name", ""),
            "type": a.get("type", ""),
            "duration": a.get("duration", 0),
            "width": a.get("width", 0),
            "height": a.get("height", 0),
            "hasVideo": bool(a.get("hasVideo")),
            "hasAudio": bool(a.get("hasAudio")),
            "url": a.get("url", ""),
            "voice": a.get("voice", ""),
            "inProject": True,
            "fileExists": bool(a.get("file")) and (MEDIA_DIR / a["file"]).exists(),
        }
    video = []
    for i, c in enumerate(tl["video"]):
        a = assets.get(c.get("assetId"), {})
        video.append({
            "id": c["id"], "track": "video", "index": i,
            "assetId": c.get("assetId"), "filename": a.get("filename", ""),
            "srcIn": round(float(c.get("srcIn", 0)), 3),
            "srcOut": src_out(c),
            "start": round(starts[i], 3), "dur": round(float(c.get("dur", 0)), 3),
            "speed": c.get("speed", 1),
            "audio": {"volume": c.get("volume", 1), "muted": bool(c.get("muted")),
                      "fadeIn": c.get("fadeIn", 0), "fadeOut": c.get("fadeOut", 0)},
            "transition": c.get("transition", {"type": "none", "dur": 0}),
            "filters": c.get("filters") or {},
            "beauty": c.get("beauty") or {},
            "animIn": c.get("animIn"), "animOut": c.get("animOut"), "animDur": c.get("animDur"),
            "reverse": bool(c.get("reverse")),
            "hasVideo": a.get("hasVideo", True), "hasAudio": a.get("hasAudio", False),
        })
    audio = [{
        "id": c["id"], "track": "audio",
        "assetId": c.get("assetId"), "filename": assets.get(c.get("assetId"), {}).get("filename", ""),
        "srcIn": round(float(c.get("srcIn", 0)), 3), "srcOut": src_out(c),
        "start": round(float(c.get("start", 0)), 3), "dur": round(float(c.get("dur", 0)), 3),
        "speed": c.get("speed", 1),
        "audio": {"volume": c.get("volume", 1), "muted": False,
                  "fadeIn": c.get("fadeIn", 0), "fadeOut": c.get("fadeOut", 0)},
        "duck": bool(c.get("duck", False)),
    } for c in tl["audio"]]
    text = [{
        "id": c["id"], "track": "text",
        "start": round(float(c.get("start", 0)), 3), "dur": round(float(c.get("dur", 0)), 3),
        "text": c.get("text", ""),
        "position": {"x": c.get("x", 0.5), "y": c.get("y", 0.5)},
        "style": {"size": c.get("size", 56), "color": c.get("color", "#ffffff"),
                  "bg": bool(c.get("bg")), "bgColor": c.get("bgColor", "#000000"),
                  "bgAlpha": c.get("bgAlpha", 0.45), "bold": bool(c.get("bold")),
                  "italic": bool(c.get("italic")), "font": c.get("font", "Montserrat"),
                  "glass": bool(c.get("glass", False)),
                  "bgRadius": c.get("bgRadius", 12),
                  "borderColor": c.get("borderColor", "#ffffff"),
                  "borderAlpha": c.get("borderAlpha", 0.3)},
        "fades": {"fadeIn": c.get("fadeIn", 0), "fadeOut": c.get("fadeOut", 0)},
        "animIn": c.get("animIn", "fade"), "animOut": c.get("animOut", "fade"),
    } for c in tl["text"]]
    aspect = proj["settings"]["aspect"]
    W, H = target_size(aspect, proj["settings"]["resolution"])
    duration = timeline_duration(tl)
    return {
        "schema": SCHEMA,
        "project": {"name": proj["name"], "aspect": aspect, "fps": tl["fps"],
                    "resolution": proj["settings"]["resolution"],
                    "outputSize": [W, H], "duration": duration},
        "tracks": [{"name": "video", "clips": video},
                   {"name": "audio", "clips": audio},
                   {"name": "text", "clips": text},
                   {"name": "overlay", "clips": [{
                       "id": c["id"], "track": "overlay",
                       "assetId": c.get("assetId"),
                       "filename": assets.get(c.get("assetId"), {}).get("filename", ""),
                       "srcIn": round(float(c.get("srcIn", 0)), 3), "srcOut": src_out(c),
                       "start": round(float(c.get("start", 0)), 3),
                       "dur": round(float(c.get("dur", 0)), 3),
                       "speed": c.get("speed", 1),
                       "position": {"x": c.get("x", 0.7), "y": c.get("y", 0.7)},
                       "scale": c.get("scale", 0.3),
                       "audio": {"volume": c.get("volume", 1), "muted": bool(c.get("muted", True))},
                       "chroma": c.get("chroma"),
                       "hasVideo": True, "hasAudio": assets.get(c.get("assetId"), {}).get("hasAudio", False),
                   } for c in tl.get("overlay", [])]}],
        "assets": list(assets.values()),
        "history": {"undo": can_undo(), "redo": can_redo()},
        "revision": revision(),
        "exports": exports or [],
    }


def preview_state(proj: dict, registry: dict) -> dict:
    """Pré-visualização determinística: calculada do estado do projeto."""
    st = structured_state(proj, registry)
    W, H = st["project"]["outputSize"]
    fps = st["project"]["fps"]
    duration = st["project"]["duration"]
    clips = []
    for tr in st["tracks"]:
        for c in tr["clips"]:
            a = next((x for x in st["assets"] if x["id"] == c.get("assetId")), None)
            clips.append({
                "id": c["id"], "kind": tr["name"], "start": c["start"], "dur": c["dur"],
                "assetId": c.get("assetId"), "url": (a or {}).get("url", ""),
                "hasVideo": bool(c.get("hasVideo", tr["name"] in ("video", "text", "overlay"))),
                "hasAudio": bool(c.get("hasAudio", False)),
                "mediaReady": bool((a or {}).get("fileExists", True)) if c.get("assetId") else True,
                "error": None if ((a or {}).get("fileExists", True) or not c.get("assetId"))
                         else "ficheiro de mídia em falta",
            })
    return {"aspect": st["project"]["aspect"], "size": [W, H], "fps": fps,
            "duration": duration, "frames": int(round(duration * fps)),
            "clips": clips}


# ---------------------------------------------------------------------------
# Operações (validadas, reversíveis via histórico)
# ---------------------------------------------------------------------------

def _asset(registry: dict, proj: dict, asset_id: str) -> dict:
    a = registry.get(asset_id)
    if not a:
        raise ValueError(f"mídia '{asset_id}' não está na biblioteca — importa primeiro")
    if asset_id not in proj["assetIds"]:
        proj["assetIds"].append(asset_id)
    return a


def _num(v, lo=None, hi=None):
    f = float(v)
    if lo is not None:
        f = max(lo, f)
    if hi is not None:
        f = min(hi, f)
    return f


def op_add_clip(proj: dict, registry: dict, spec: dict) -> str:
    kind = spec.get("kind")
    tl = proj["timeline"]
    cid = uuid.uuid4().hex[:10]
    if kind == "video":
        if not spec.get("assetId"):
            raise ValueError("clip de vídeo precisa de assetId")
        a = _asset(registry, proj, spec["assetId"])
        max_dur = (a.get("duration") or 4) if a.get("type") != "image" else 4
        dur = _num(spec.get("dur") or max_dur or 4, 0.1)
        if a.get("type") != "image" and a.get("duration"):
            dur = min(dur, float(a["duration"]))
        src_in = _num(spec.get("srcIn") or 0, 0)
        c = {"id": cid, "kind": "video", "assetId": spec["assetId"], "dur": round(dur, 3),
             "srcIn": round(src_in, 3), "speed": 1, "volume": 1, "muted": False,
             "fadeIn": 0, "fadeOut": 0, "fit": "cover",
             "transition": {"type": "none", "dur": 0.5}}
        idx = int(spec.get("index") if spec.get("index") is not None else len(tl["video"]))
        idx = max(0, min(idx, len(tl["video"])))
        tl["video"].insert(idx, c)
        return f"clip de vídeo {cid} adicionado ({a.get('name', spec['assetId'])}, {round(dur, 3)}s, posição {idx})"
    if kind == "audio":
        if not spec.get("assetId"):
            raise ValueError("clip de áudio precisa de assetId")
        a = _asset(registry, proj, spec["assetId"])
        dur = _num(spec.get("dur") or a.get("duration") or 10, 0.1)
        c = {"id": cid, "kind": "audio", "assetId": spec["assetId"],
             "start": round(_num(spec.get("start") or timeline_duration(tl), 0), 3),
             "dur": round(dur, 3), "srcIn": round(_num(spec.get("srcIn") or 0, 0), 3),
             "speed": 1, "volume": 1, "fadeIn": 0, "fadeOut": 0}
        tl["audio"].append(c)
        return f"clip de áudio {cid} adicionado ({a.get('name', spec['assetId'])})"
    if kind == "text":
        c = {"id": cid, "kind": "text", "text": str(spec.get("text") or "Texto"),
             "start": round(_num(spec.get("start") or 0, 0), 3),
             "dur": round(_num(spec.get("dur") or 4, 0.1), 3),
             "x": _num(spec.get("x", 0.5), 0, 1), "y": _num(spec.get("y", 0.8), 0, 1),
             "size": _num(spec.get("size", 56), 8, 400), "color": spec.get("color", "#ffffff"),
             "bg": bool(spec.get("bg", False)), "bgColor": spec.get("bgColor", "#000000"),
             "bgAlpha": _num(spec.get("bgAlpha", 0.45), 0, 1),
             "glass": bool(spec.get("glass", False)),
             "bgRadius": _num(spec.get("bgRadius", 12), 0, 60),
             "borderColor": spec.get("borderColor", "#ffffff"),
             "borderAlpha": _num(spec.get("borderAlpha", 0.3), 0, 1),
             "bold": bool(spec.get("bold", True)), "italic": bool(spec.get("italic", False)),
             "font": spec.get("font", "Montserrat"),
             "fadeIn": _num(spec.get("fadeIn", 0.3), 0), "fadeOut": _num(spec.get("fadeOut", 0.3), 0),
             "animIn": spec.get("animIn", "fade"), "animOut": spec.get("animOut", "fade")}
        if c["animIn"] not in T_ANIMS or c["animOut"] not in T_ANIMS:
            raise ValueError(f"animação de texto deve estar em {sorted(T_ANIMS)}")
        tl["text"].append(c)
        return f"clip de texto {cid} adicionado ({c['dur']}s)"
    if kind == "overlay":
        if not spec.get("assetId"):
            raise ValueError("clip de sobreposição precisa de assetId")
        a = _asset(registry, proj, spec["assetId"])
        if a and a.get("type") == "audio":
            raise ValueError("sobreposições têm de ser vídeo ou imagem")
        max_dur = (a.get("duration") or 4) if a.get("type") != "image" else 4
        dur = _num(spec.get("dur") or max_dur or 4, 0.1)
        if a.get("type") != "image" and a.get("duration"):
            dur = min(dur, float(a["duration"]))
        chroma = spec.get("chroma") or None
        if chroma is not None:
            if not isinstance(chroma, dict):
                raise ValueError("chroma deve ser {color, similarity, blend}")
            chroma = {"color": str(chroma.get("color", "#00b140")),
                      "similarity": _num(chroma.get("similarity", 0.2), 0.01, 1),
                      "blend": _num(chroma.get("blend", 0.1), 0, 1)}
        c = {"id": cid, "kind": "overlay", "assetId": spec["assetId"],
             "start": round(_num(spec.get("start") or timeline_duration(tl), 0), 3),
             "dur": round(dur, 3), "srcIn": round(_num(spec.get("srcIn") or 0, 0), 3),
             "speed": 1, "x": _num(spec.get("x", 0.7), 0, 1), "y": _num(spec.get("y", 0.7), 0, 1),
             "scale": _num(spec.get("scale", 0.3), 0.05, 1), "muted": bool(spec.get("muted", True)),
             "volume": _num(spec.get("volume", 1), 0, 4), "fit": "cover",
             "fadeIn": _num(spec.get("fadeIn", 0), 0), "fadeOut": _num(spec.get("fadeOut", 0), 0),
             "chroma": chroma}
        tl.setdefault("overlay", []).append(c)
        return f"sobreposição {cid} adicionada ({a.get('name', spec['assetId'])}, " \
               f"início {c['start']}s, {c['dur']}s, escala {c['scale']}" \
               + (", chroma key" if chroma else "") + ")"
    raise ValueError("kind deve ser 'video', 'audio', 'text' ou 'overlay'")


def op_remove_clip(proj: dict, clip_id: str) -> str:
    kind, c = find_clip(proj, clip_id)
    proj["timeline"][kind].remove(c)
    return f"clip {clip_id} removido da trilha {kind}"


def op_move_clip(proj: dict, clip_id: str, spec: dict) -> str:
    kind, c = find_clip(proj, clip_id)
    tl = proj["timeline"]
    if kind == "video":
        i = tl["video"].index(c)
        idx = int(spec.get("index", i))
        idx = max(0, min(idx, len(tl["video"]) - 1))
        tl["video"].pop(i)
        tl["video"].insert(idx, c)
        return f"clip {clip_id} movido para a posição {idx} da trilha video"
    if "start" not in spec:
        raise ValueError("indica 'index' (video) ou 'start' (audio/text)")
    c["start"] = round(_num(spec["start"], 0), 3)
    return f"clip {clip_id} ({kind}) movido para {c['start']}s"


def op_trim_clip(proj: dict, registry: dict, clip_id: str, spec: dict) -> str:
    kind, c = find_clip(proj, clip_id)
    if kind == "text":
        if "dur" in spec:
            c["dur"] = round(_num(spec["dur"], 0.1), 3)
        if "start" in spec:
            c["start"] = round(_num(spec["start"], 0), 3)
        return f"clip de texto {clip_id}: start={c['start']}s dur={c['dur']}s"
    if kind == "video":
        a = registry.get(c.get("assetId")) or {}
        max_dur = 4.0 if a.get("type") == "image" else float(a.get("duration") or 4.0)
        if "srcIn" in spec:
            c["srcIn"] = round(_num(spec["srcIn"], 0), 3)
        if "srcOut" in spec:
            c["dur"] = round(max(0.1, (_num(spec["srcOut"], 0) - float(c["srcIn"])) / float(c.get("speed", 1))), 3)
        if "dur" in spec:
            c["dur"] = round(_num(spec["dur"], 0.1), 3)
        if a.get("type") != "image":
            c["srcIn"] = min(c["srcIn"], max(0, max_dur - 0.1))
            c["dur"] = min(c["dur"], max(0.1, max_dur - float(c["srcIn"])))
        return (f"clip de vídeo {clip_id}: srcIn={c['srcIn']}s "
                f"srcOut={src_out(c)}s dur={c['dur']}s")
    a = registry.get(c.get("assetId")) or {}
    max_dur = float(a.get("duration") or 10.0)
    if "srcIn" in spec:
        c["srcIn"] = round(_num(spec["srcIn"], 0), 3)
    if "srcOut" in spec:
        c["dur"] = round(max(0.1, (_num(spec["srcOut"], 0) - float(c["srcIn"])) / float(c.get("speed", 1))), 3)
    if "dur" in spec:
        c["dur"] = round(_num(spec["dur"], 0.1), 3)
    if "start" in spec:
        c["start"] = round(_num(spec["start"], 0), 3)
    c["srcIn"] = min(c["srcIn"], max(0, max_dur - 0.1))
    c["dur"] = min(c["dur"], max(0.1, max_dur - float(c["srcIn"])))
    return f"clip de áudio {clip_id}: srcIn={c['srcIn']}s srcOut={src_out(c)}s dur={c['dur']}s"


def op_split_clip(proj: dict, clip_id: str, at: float) -> str:
    kind, c = find_clip(proj, clip_id)
    at = _num(at, 0)
    if not (0.05 < at < float(c["dur"]) - 0.05):
        raise ValueError(f"'at' deve estar entre 0.05 e {round(float(c['dur']) - 0.05, 3)} "
                         f"(dentro do clip, duração atual {c['dur']}s)")
    import uuid as _u
    new_id = _u.uuid4().hex[:10]
    left = dict(c)
    left["dur"] = round(at, 3)
    right = dict(c)
    right["id"] = new_id
    right["dur"] = round(float(c["dur"]) - at, 3)
    right["srcIn"] = round(float(c.get("srcIn", 0)) + at * float(c.get("speed", 1)), 3)
    if kind == "video":
        left["transition"] = {"type": "none", "dur": 0.5}
    if kind in ("audio", "text"):
        right["start"] = round(float(c["start"]) + at, 3)
    if kind == "text":
        left["fadeOut"] = min(float(c.get("fadeOut", 0)), 0.2)
        right["fadeIn"] = min(float(c.get("fadeIn", 0)), 0.2)
    tl = proj["timeline"]
    i = tl[kind].index(c)
    tl[kind].pop(i)
    tl[kind].insert(i, left)
    tl[kind].insert(i + 1, right)
    return f"clip {clip_id} dividido em {round(at, 3)}s (novo clip {new_id})"


def op_duplicate_clip(proj: dict, clip_id: str) -> str:
    import uuid as _u
    kind, c = find_clip(proj, clip_id)
    n = dict(c)
    n["id"] = _u.uuid4().hex[:10]
    tl = proj["timeline"]
    if kind == "video":
        tl["video"].insert(tl["video"].index(c) + 1, n)
    else:
        n["start"] = round(float(c["start"]) + float(c["dur"]), 3)
        tl[kind].append(n)
    return f"clip {clip_id} duplicado como {n['id']}"


def op_update_clip(proj: dict, clip_id: str, patch: dict) -> str:
    kind, c = find_clip(proj, clip_id)
    allowed = {"video": V_PATCH, "audio": A_PATCH, "text": T_PATCH,
               "overlay": O_PATCH}[kind]
    unknown = set(patch) - allowed
    if unknown:
        raise ValueError(f"campos não permitidos para clip {kind}: {sorted(unknown)} "
                         f"(permitidos: {sorted(allowed)})")
    if kind == "video":
        if "transition" in patch:
            tr = patch["transition"] or {}
            ttype = str(tr.get("type", "none"))
            if ttype not in TRANSITION_TYPES:
                raise ValueError(f"transição desconhecida '{ttype}'")
            c["transition"] = {"type": ttype, "dur": _num(tr.get("dur", 0.5), 0, 4)}
        if "fit" in patch and patch["fit"] not in ("cover", "contain"):
            raise ValueError("fit deve ser 'cover' ou 'contain'")
        if "speed" in patch:
            c["speed"] = _num(patch["speed"], 0.25, 4)
        if "filters" in patch:
            f = patch["filters"] or {}
            if not isinstance(f, dict):
                raise ValueError("filters deve ser um objeto")
            c["filters"] = {k: _num(v) for k, v in f.items()}
        if "beauty" in patch:
            b = patch["beauty"] or {}
            if not isinstance(b, dict):
                raise ValueError("beauty deve ser um objeto (retouch/glow/sharpen/"
                                 "brightness/contrast/warmth, 0..100)")
            c["beauty"] = {k: _num(v, 0, 100) for k, v in b.items()}
        if patch.get("animIn") is not None and patch["animIn"] not in ANIMS:
            raise ValueError(f"animIn deve estar em {sorted(ANIMS)}")
        if patch.get("animOut") is not None and patch["animOut"] not in ANIMS:
            raise ValueError(f"animOut deve estar em {sorted(ANIMS)}")
    for k in patch:
        if k in allowed and k not in ("transition", "fit", "speed", "filters", "beauty", "animIn", "animOut"):
            v = patch[k]
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                c[k] = _num(v)
            else:
                c[k] = v
    return f"clip {clip_id} ({kind}) atualizado: {sorted(patch)}"


def op_settings(proj: dict, spec: dict) -> str:
    tl = proj["timeline"]
    if "aspect" in spec:
        if spec["aspect"] not in ASPECTS:
            raise ValueError(f"aspect deve estar em {list(ASPECTS)}")
        proj["settings"]["aspect"] = spec["aspect"]
        tl["aspect"] = spec["aspect"]
    if "fps" in spec:
        f = int(spec["fps"])
        if not (FPS_MIN <= f <= FPS_MAX):
            raise ValueError(f"fps deve estar entre {FPS_MIN} e {FPS_MAX}")
        proj["settings"]["fps"] = f
        tl["fps"] = f
    if "resolution" in spec:
        if str(spec["resolution"]) not in RESOLUTIONS:
            raise ValueError(f"resolution deve estar em {list(RESOLUTIONS)}")
        proj["settings"]["resolution"] = str(spec["resolution"])
    return f"definições: {proj['settings']}"


def op_set_duration(proj: dict, registry: dict, seconds: float) -> str:
    seconds = _num(seconds, 0.1)
    tl = proj["timeline"]
    cur = timeline_duration(tl)
    if abs(cur - seconds) < 0.01:
        return f"duração já é {round(seconds, 3)}s"
    if seconds < cur:
        # encurtar: trunca/clips que ultrapassem o alvo
        for kind in ("text", "audio", "overlay"):
            keep = []
            for c in tl[kind]:
                end = float(c.get("start", 0)) + float(c["dur"])
                if end <= seconds + 0.01:
                    keep.append(c)
                    continue
                new_dur = round(seconds - float(c.get("start", 0)), 3)
                if new_dur >= 0.1:
                    c["dur"] = new_dur
                    keep.append(c)
            tl[kind] = keep
        starts = video_layout_starts(tl["video"])
        kept = []
        for c, s in zip(tl["video"], starts):
            if s >= seconds - 0.01:
                continue
            if s + float(c["dur"]) > seconds:
                c = dict(c)
                c["dur"] = round(max(0.1, seconds - s), 3)
            kept.append(c)
        tl["video"] = kept
        return f"linha do tempo encurtada para {round(timeline_duration(tl), 3)}s"
    # alongar: estende o último clip de vídeo (respeitando a duração do asset)
    if not tl["video"]:
        raise ValueError("não há clips de vídeo para estender — adiciona um clip primeiro")
    last = tl["video"][-1]
    a = registry.get(last.get("assetId")) or {}
    if a.get("type") == "image":
        last["dur"] = round(float(last["dur"]) + (seconds - cur), 3)
        return f"último clip estendido — duração {round(timeline_duration(tl), 3)}s"
    max_dur = float(a.get("duration") or 0)
    room = max(0.0, max_dur - src_out(last))
    add = min(seconds - cur, room)
    if add <= 0:
        raise ValueError("o último clip já usa todo o asset — duplica-o ou importa mais mídia")
    last["dur"] = round(float(last["dur"]) + add, 3)
    note = f"duração {round(timeline_duration(tl), 3)}s"
    if timeline_duration(tl) < seconds - 0.01:
        note += " (asset do último clip esgotado — importa mais mídia para chegar ao alvo)"
    return note


# ---------------------------------------------------------------------------
# Verificação de exportação (ffprobe + decodificação)
# ---------------------------------------------------------------------------

def verify_export(path: str | Path) -> dict:
    """Confirma que o ficheiro existe, abre e descodifica. Nunca levanta."""
    import subprocess
    p = Path(path)
    out = {"exists": p.exists(), "filetype": "MP4", "verified": False,
           "resolution": None, "fps": None, "duration": None,
           "hasAudio": False, "audioCodec": None, "videoCodec": None,
           "filesize": p.stat().st_size if p.exists() else 0, "error": None}
    if not p.exists():
        out["error"] = "ficheiro de saída não encontrado"
        return out
    try:
        probe = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json",
             "-show_format", "-show_streams", str(p)],
            capture_output=True, text=True, timeout=60).stdout
        data = json.loads(probe or "{}")
        for s in data.get("streams", []):
            if s.get("codec_type") == "video" and not out["resolution"]:
                out["resolution"] = f"{s.get('width')}x{s.get('height')}"
                out["videoCodec"] = s.get("codec_name")
                fr = s.get("avg_frame_rate") or s.get("r_frame_rate") or "0/1"
                try:
                    num, den = fr.split("/")
                    out["fps"] = round(float(num) / float(den), 3) if float(den) else None
                except Exception:
                    pass
            elif s.get("codec_type") == "audio":
                out["hasAudio"] = True
                out["audioCodec"] = s.get("codec_name")
        out["duration"] = round(float(data.get("format", {}).get("duration") or 0), 3)
    except Exception as e:
        out["error"] = f"ffprobe falhou: {e}"
        return out
    if not out["resolution"]:
        out["error"] = "ficheiro sem faixa de vídeo — não descodificável como MP4 de vídeo"
        return out
    try:
        dec = subprocess.run(
            ["ffmpeg", "-v", "error", "-xerror", "-i", str(p), "-f", "null", "-"],
            capture_output=True, text=True, timeout=600)
        if dec.returncode != 0:
            out["error"] = "descodificação falhou: " + \
                "\n".join((dec.stderr or "").strip().splitlines()[-3:])
            return out
    except subprocess.TimeoutExpired:
        out["error"] = "descodificação excedeu o tempo limite"
        return out
    except Exception as e:
        out["error"] = f"descodificação falhou: {e}"
        return out
    out["verified"] = True
    return out


# ---------------------------------------------------------------------------
# Legendas (estilizadas) e lote atómico
# ---------------------------------------------------------------------------

SUB_PRESETS = {
    "bonito": {"name": "Bonito", "size": 46, "color": "#ffffff", "bg": True,
               "bgColor": "#0b0b0b", "bgAlpha": 0.55, "y": 0.85, "font": "Montserrat"},
    "tiktok": {"name": "TikTok", "size": 54, "color": "#ffe23e", "bg": True,
               "bgColor": "#0b0b0b", "bgAlpha": 0.75, "y": 0.82, "font": "Poppins ExtraBold"},
    "cinema": {"name": "Cinema", "size": 44, "color": "#f5efe0", "bg": False,
               "bgColor": "#0b0b0b", "bgAlpha": 0, "y": 0.88, "font": "Bebas Neue"},
    # ---- tipografia Apple + Liquid Glass ----
    "apple": {"name": "Apple SF", "size": 44, "color": "#ffffff", "bg": True,
              "glass": True, "bgColor": "#1c1c1e", "bgAlpha": 0.38, "bgRadius": 12,
              "borderColor": "#ffffff", "borderAlpha": 0.30,
              "y": 0.86, "font": "SF Pro Display", "bold": False},
    "liquid-glass": {"name": "Liquid Glass", "size": 46, "color": "#ffffff", "bg": True,
                     "glass": True, "bgColor": "#1c1c1e", "bgAlpha": 0.28, "bgRadius": 16,
                     "borderColor": "#ffffff", "borderAlpha": 0.45,
                     "y": 0.85, "font": "SF Pro Display", "bold": False},
    "apple-rounded": {"name": "Apple Rounded", "size": 46, "color": "#f5f5f7", "bg": True,
                      "glass": True, "bgColor": "#1c1c1e", "bgAlpha": 0.42, "bgRadius": 18,
                      "borderColor": "#ffffff", "borderAlpha": 0.25,
                      "y": 0.86, "font": "SF Pro Rounded", "bold": True},
    "apple-serif": {"name": "Apple New York", "size": 44, "color": "#f5efe0", "bg": False,
                    "y": 0.87, "font": "New York", "bold": False, "italic": False},
}

# Títulos animados (estilo Apple/Final Cut)
TITLE_PRESETS = {
    "apple-title": {"name": "Título Apple", "size": 84, "color": "#ffffff", "bg": False,
                    "bold": True, "font": "SF Pro Display", "y": 0.42,
                    "animIn": "pop", "animOut": "fade", "fadeIn": 0.5, "fadeOut": 0.5},
    "liquid-glass": {"name": "Liquid Glass", "size": 72, "color": "#ffffff", "bg": True,
                     "glass": True, "bgColor": "#1c1c1e", "bgAlpha": 0.30, "bgRadius": 20,
                     "borderColor": "#ffffff", "borderAlpha": 0.45, "bold": True,
                     "font": "SF Pro Display", "y": 0.45,
                     "animIn": "pop", "animOut": "fade", "fadeIn": 0.4, "fadeOut": 0.4},
    "lower-third": {"name": "Lower Third", "size": 44, "color": "#f5f5f7", "bg": True,
                    "glass": True, "bgColor": "#1c1c1e", "bgAlpha": 0.40, "bgRadius": 12,
                    "borderColor": "#ffffff", "borderAlpha": 0.30, "bold": False,
                    "font": "SF Pro Display", "x": 0.5, "y": 0.84,
                    "animIn": "slide", "animOut": "fade", "fadeIn": 0.35, "fadeOut": 0.35},
    "capa": {"name": "Capa (serif)", "size": 96, "color": "#ffffff", "bg": False,
             "bold": True, "font": "New York", "y": 0.5,
             "animIn": "fade", "animOut": "fade", "fadeIn": 0.8, "fadeOut": 0.8},
}


def op_subtitles(proj: dict, segments: list, style: dict | None = None) -> str:
    """Adiciona legendas (clips de texto) a partir de segmentos de transcrição.

    segments: [{start, end, text}]; style: tamanho/cor/fundo/fonte/y —
    campos livres; preset nomeado via /subtitles {preset}.
    """
    if not isinstance(segments, list) or not segments:
        raise ValueError("segments deve ser uma lista não vazia [{start, end, text}]")
    st = dict(SUB_PRESETS["bonito"])
    st.update(style or {})
    added = 0
    for i, sgm in enumerate(segments):
        try:
            a, b = float(sgm["start"]), float(sgm["end"])
            txt = str(sgm["text"]).strip()
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"segmento {i} inválido — precisa de start, end e text")
        if not txt:
            continue
        if b <= a:
            b = a + 0.6
        proj["timeline"]["text"].append({
            "id": uuid.uuid4().hex[:10], "kind": "text", "text": txt,
            "start": round(a, 3), "dur": round(max(0.4, b - a), 3),
            "x": 0.5, "y": _num(st.get("y", 0.85), 0, 1),
            "size": _num(st.get("size", 46), 8, 400), "color": st.get("color", "#ffffff"),
            "bg": bool(st.get("bg", True)), "bgColor": st.get("bgColor", "#0b0b0b"),
            "bgAlpha": _num(st.get("bgAlpha", 0.55), 0, 1),
            "glass": bool(st.get("glass", False)),
            "bgRadius": _num(st.get("bgRadius", 12), 0, 60),
            "borderColor": st.get("borderColor", "#ffffff"),
            "borderAlpha": _num(st.get("borderAlpha", 0.3), 0, 1),
            "bold": bool(st.get("bold", True)), "italic": False,
            "font": st.get("font", "Montserrat"), "fadeIn": 0.15, "fadeOut": 0.15,
            "animIn": "fade", "animOut": "fade",
        })
        added += 1
    if not added:
        raise ValueError("nenhum segmento com texto válido")
    return f"{added} legendas adicionadas (estilo {st.get('name', 'personalizado')})"


def op_title(proj: dict, text: str, preset: str = "apple-title",
             start: float | None = None, dur: float = 4.0, style: dict | None = None) -> str:
    """Adiciona um título animado (preset Apple/Final Cut) à trilha de texto."""
    if preset not in TITLE_PRESETS:
        raise ValueError(f"preset de título desconhecido '{preset}' — "
                         f"válidos: {sorted(TITLE_PRESETS)}")
    txt = str(text or "").strip()
    if not txt:
        raise ValueError("o título precisa de texto")
    st = dict(TITLE_PRESETS[preset])
    st.update(style or {})
    stt = round(_num(start if start is not None else timeline_duration(proj["timeline"]), 0), 3)
    c = {
        "id": uuid.uuid4().hex[:10], "kind": "text", "text": txt,
        "start": stt, "dur": round(_num(dur, 0.2, 3600), 3),
        "x": _num(st.get("x", 0.5), 0, 1), "y": _num(st.get("y", 0.42), 0, 1),
        "size": _num(st.get("size", 84), 8, 400), "color": st.get("color", "#ffffff"),
        "bg": bool(st.get("bg", False)), "bgColor": st.get("bgColor", "#1c1c1e"),
        "bgAlpha": _num(st.get("bgAlpha", 0.35), 0, 1),
        "glass": bool(st.get("glass", False)),
        "bgRadius": _num(st.get("bgRadius", 16), 0, 60),
        "borderColor": st.get("borderColor", "#ffffff"),
        "borderAlpha": _num(st.get("borderAlpha", 0.35), 0, 1),
        "bold": bool(st.get("bold", True)), "italic": bool(st.get("italic", False)),
        "font": st.get("font", "SF Pro Display"),
        "fadeIn": _num(st.get("fadeIn", 0.4), 0), "fadeOut": _num(st.get("fadeOut", 0.4), 0),
        "animIn": st.get("animIn", "pop"), "animOut": st.get("animOut", "fade"),
    }
    if c["animIn"] not in T_ANIMS or c["animOut"] not in T_ANIMS:
        raise ValueError(f"animação de texto deve estar em {sorted(T_ANIMS)}")
    proj["timeline"]["text"].append(c)
    return f"título '{txt[:30]}' adicionado ({st.get('name', preset)}, " \
           f"início {stt}s, {c['dur']}s, anim {c['animIn']})"


def op_ducking(proj: dict, enable: bool = True, level: float = 8.0) -> str:
    """Ducking automático: a música (trilha de áudio) baixa quando há fala
    (áudio dos clips de vídeo). Aplicado na exportação (sidechaincompress)."""
    if not proj["timeline"]["audio"]:
        raise ValueError("não há clips de áudio para fazer ducking")
    n = 0
    for c in proj["timeline"]["audio"]:
        c["duck"] = bool(enable)
        n += 1
    if enable:
        return f"ducking automático ativado em {n} clips de áudio (ratio {level:g})"
    return f"ducking automático desativado em {n} clips de áudio"


def op_narration(proj: dict, registry: dict, text: str, voice_id: str = "joao",
                 translate_to: str | None = None, start: float | None = None,
                 volume: float = 1.0) -> str:
    """Narração TTS: sintetiza 'text' com a persona escolhida (6 vozes PT-PT),
    registra o áudio na biblioteca e adiciona-o à trilha de áudio.
    Tradução opcional (translate_to) via Argos (offline)."""
    from ..core import tts as _tts
    txt = str(text or "").strip()
    if not txt:
        raise ValueError("o texto da narração não pode estar vazio")
    if translate_to and translate_to != "pt":
        from ..core.speech import translate_texts
        txt = translate_texts([txt], "pt", translate_to)[0]
    aid = uuid.uuid4().hex[:12]
    from ..core.paths import MEDIA_DIR as _MD
    out = _MD / f"{aid}_voz_{voice_id}.mp3"
    try:
        res = _tts.synthesize(txt, voice_id, out)
    except ConnectionError as e:
        raise ValueError(str(e))
    registry[aid] = {"id": aid, "name": out.name, "type": "audio",
                     "file": out.name, "url": f"/media/files/{out.name}",
                     "thumb": "", "duration": res["duration"],
                     "width": 0, "height": 0,
                     "hasVideo": False, "hasAudio": True, "voice": voice_id}
    if aid not in proj["assetIds"]:
        proj["assetIds"].append(aid)
    stt = round(_num(start if start is not None else timeline_duration(tl_of(proj)), 0), 3)
    proj["timeline"]["audio"].append({
        "id": uuid.uuid4().hex[:10], "kind": "audio", "assetId": aid,
        "start": stt, "dur": round(max(0.2, res["duration"]), 3), "srcIn": 0,
        "speed": 1, "volume": _num(volume, 0, 4), "fadeIn": 0, "fadeOut": 0})
    return f"narração '{txt[:24]}…' com a voz {voice_id} adicionada ({res['duration']:.1f}s)"


def tl_of(proj: dict) -> dict:
    return proj["timeline"]


# ---------------------------------------------------------------------------
# Legendas SRT/VTT (exportar e importar)
# ---------------------------------------------------------------------------

def _tc_srt(t: float, comma: bool) -> str:
    total = max(0, int(round(t * 1000)))
    base, ms = divmod(total, 1000)
    return f"{base // 3600:02d}:{base % 3600 // 60:02d}:{base % 60:02d}{',' if comma else '.'}{ms:03d}"


def to_srt(tl: dict) -> str:
    out = []
    clips = sorted(tl.get("text", []), key=lambda c: float(c.get("start", 0)))
    for i, c in enumerate(clips, 1):
        a = float(c.get("start", 0))
        b = a + float(c.get("dur", 0))
        out.append(f"{i}\n{_tc_srt(a, True)} --> {_tc_srt(b, True)}\n{c.get('text', '')}\n")
    return "\n".join(out)


def to_vtt(tl: dict) -> str:
    out = ["WEBVTT", ""]
    for c in sorted(tl.get("text", []), key=lambda c: float(c.get("start", 0))):
        a = float(c.get("start", 0))
        b = a + float(c.get("dur", 0))
        out.append(f"{_tc_srt(a, False)} --> {_tc_srt(b, False)}")
        out.append(c.get("text", ""))
        out.append("")
    return "\n".join(out)


def parse_srt(srt: str) -> list[dict]:
    """Analisa SRT ou VTT em segmentos [{start, end, text}]."""
    import re
    tc = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)")
    segments, cur = [], None
    for line in (srt or "").replace("\r", "").split("\n"):
        m = tc.search(line)
        if m:
            g = [int(x) for x in m.groups()]
            frac = 10 ** len(m.group(4))
            start = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / frac
            end = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / frac
            cur = {"start": start, "end": end, "text": ""}
            segments.append(cur)
            continue
        if cur is not None:
            if line.strip():
                cur["text"] = (cur["text"] + "\n" + line.strip()).strip()
            elif cur["text"]:
                cur = None
    return [s for s in segments if s["text"]]


BATCH_ACTIONS = {
    "clip.add": lambda p, reg, o: op_add_clip(p, reg, o.get("spec") or o),
    "clip.remove": lambda p, reg, o: op_remove_clip(p, o["id"]),
    "clip.move": lambda p, reg, o: op_move_clip(p, o["id"], o.get("spec") or {k: v for k, v in o.items() if k in ("index", "start")}),
    "clip.trim": lambda p, reg, o: op_trim_clip(p, reg, o["id"], o.get("spec") or {k: v for k, v in o.items() if k in ("srcIn", "srcOut", "dur", "start")}),
    "clip.split": lambda p, reg, o: op_split_clip(p, o["id"], o.get("at", 0)),
    "clip.duplicate": lambda p, reg, o: op_duplicate_clip(p, o["id"]),
    "clip.update": lambda p, reg, o: op_update_clip(p, o["id"], o.get("patch") or {}),
    "clip.transition": lambda p, reg, o: op_update_clip(p, o["id"], {"transition": {"type": o.get("type", "fade"), "dur": o.get("dur", 0.5)}}),
    "settings": lambda p, reg, o: op_settings(p, {k: v for k, v in o.items() if k in ("aspect", "fps", "resolution")}),
    "duration": lambda p, reg, o: op_set_duration(p, reg, o.get("seconds", 0)),
    "subtitles": lambda p, reg, o: op_subtitles(p, o.get("segments") or [], o.get("style")),
    "ducking": lambda p, reg, o: op_ducking(p, bool(o.get("enable", True))),
    "narration": lambda p, reg, o: op_narration(p, reg, o.get("text", ""),
                                                 o.get("voiceId", "joao"),
                                                 o.get("translateTo"),
                                                 o.get("start"), o.get("volume", 1.0)),
    "titles": lambda p, reg, o: op_title(p, o.get("text") or o.get("spec", {}).get("text", ""),
                                        o.get("preset") or (o.get("spec") or {}).get("preset", "apple-title"),
                                        o.get("start") if o.get("start") is not None
                                        else (o.get("spec") or {}).get("start"),
                                        o.get("dur") or (o.get("spec") or {}).get("dur", 4.0),
                                        o.get("style") or (o.get("spec") or {}).get("style")),
}


def op_batch(proj: dict, registry: dict, ops: list) -> list[str]:
    """Aplica uma lista de operações por ordem. ATÓMICO: se qualquer uma
    falhar, nenhuma é aplicada (o commit() trabalha sobre uma cópia)."""
    if not isinstance(ops, list) or not ops:
        raise ValueError("ops deve ser uma lista não vazia de operações")
    notes = []
    for i, o in enumerate(ops):
        if not isinstance(o, dict) or "action" not in o:
            raise ValueError(f"operação {i} inválida — precisa de 'action'")
        fn = BATCH_ACTIONS.get(o["action"])
        if not fn:
            raise ValueError(f"ação desconhecida '{o['action']}' — válidas: {sorted(BATCH_ACTIONS)}")
        try:
            notes.append(fn(proj, registry, o))
        except KeyError as e:
            raise ValueError(f"operação {i} ({o['action']}): falta o campo {e}")
    return notes


def capabilities() -> dict:
    """Manifesto máquina-legível: tudo o que um agente pode fazer."""
    from .tts import VOICES
    return {
        "schema": SCHEMA,
        "revision": revision(),
        "actions": sorted(BATCH_ACTIONS),
        "clipKinds": {"video": {"patch": sorted(V_PATCH | {"srcIn", "dur"})},
                      "overlay": {"patch": sorted(O_PATCH | {"srcIn", "dur"})},
                      "audio": {"patch": sorted(A_PATCH)},
                      "text": {"patch": sorted(T_PATCH)}},
        "aspects": list(ASPECTS),
        "resolutions": list(RESOLUTIONS),
        "fps": {"min": FPS_MIN, "max": FPS_MAX},
        "transitions": sorted(TRANSITION_TYPES),
        "videoAnims": sorted(ANIMS),
        "textAnims": sorted(T_ANIMS),
        "subtitlePresets": {k: v["name"] for k, v in SUB_PRESETS.items()},
        "titlePresets": {k: v["name"] for k, v in TITLE_PRESETS.items()},
        "appleFonts": FONTS_APPLE,
        "subtitleFormats": ["srt", "vtt"],
        "filters": ["chroma", "curve", "brightness", "contrast", "saturation", "hue", "sepia",
                    "shadows", "mids", "highlights", "temperature", "tint",
                    "autoWB", "vDenoise", "sharpness", "grain"],
        "curves": sorted(CURVE_PRESETS),
        "voices": [v["id"] for v in VOICES],
        "undoRedo": {"maxHistory": MAX_HISTORY},
        "docs": "/api/agent/docs (docs/AGENT-API.md)",
    }
