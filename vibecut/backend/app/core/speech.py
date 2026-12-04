"""VibeCut AI — transcrição automática (faster-whisper) e tradução (Argos).

Ambos offline: os modelos são descarregados na primeira utilização e
ficam em cache. PT-PT, NL e EN.
"""
import threading
from pathlib import Path

# ---------------------------------------------------------------------------
# Transcrição
# ---------------------------------------------------------------------------

_WHISPER: dict[str, object] = {}
_WLOCK = threading.Lock()

# línguas suportadas na UI (código → etiqueta)
LANGS = {"pt": "Português (PT)", "nl": "Nederlands", "en": "English"}


def _model(size: str):
    from faster_whisper import WhisperModel
    size = size if size in ("tiny", "base", "small", "medium") else "small"
    with _WLOCK:
        if size not in _WHISPER:
            _WHISPER[size] = WhisperModel(size, device="cpu", compute_type="int8")
        return _WHISPER[size]


def transcribe(path: str | Path, language: str | None = None,
               model_size: str = "small") -> dict:
    """Devolve {language, segments:[{start,end,text,words?}]}.

    words inclui timestamps palavra-a-palavra (word_timestamps=True) para
    legendas com destaque por palavra.
    """
    model = _model(model_size)
    segments, info = model.transcribe(
        str(path), language=language or None,
        word_timestamps=True, vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 400})
    out = []
    for s in segments:
        seg = {"start": round(s.start, 3), "end": round(s.end, 3),
               "text": s.text.strip()}
        if s.words:
            seg["words"] = [{"w": w.word.strip(), "start": round(w.start, 3),
                             "end": round(w.end, 3)} for w in s.words
                            if w.word.strip()]
        if seg["text"]:
            out.append(seg)
    return {"language": info.language, "segments": out}


# ---------------------------------------------------------------------------
# Tradução (Argos — offline)
# ---------------------------------------------------------------------------

_TLOCK = threading.Lock()


def _ensure_pair(from_lang: str, to_lang: str):
    import argostranslate.package as pkg
    import argostranslate.translate as argos
    installed = {(p.from_code, p.to_code) for p in pkg.get_installed_packages()}
    if (from_lang, to_lang) not in installed:
        pkg.update_package_index()
        avail = pkg.get_available_packages()
        found = next((p for p in avail
                      if p.from_code == from_lang and p.to_code == to_lang), None)
        if not found:
            raise LookupError(f"sem pacote de tradução {from_lang}→{to_lang}")
        pkg.install_from_path(found.download())
    return argos


def translate_texts(texts: list[str], from_lang: str, to_lang: str) -> list[str]:
    """Traduz uma lista de textos (legendas) mantendo a ordem."""
    from_lang, to_lang = from_lang[:2], to_lang[:2]
    if from_lang == to_lang:
        return list(texts)
    try:
        argos = _ensure_pair(from_lang, to_lang)
    except LookupError:
        # rota via inglês: pt→en→nl
        if from_lang != "en" and to_lang != "en":
            mid = translate_texts(texts, from_lang, "en")
            return translate_texts(mid, "en", to_lang)
        raise
    with _TLOCK:
        return [argos.translate(t, from_lang, to_lang) for t in texts]


def available_translation_pairs() -> list[list[str]]:
    try:
        import argostranslate.package as pkg
        return [[p.from_code, p.to_code] for p in pkg.get_installed_packages()]
    except Exception:
        return []
