"""VibeCut AI — análise de vídeo com FFmpeg (cenas, silêncios, ruído).

Funções puras usadas pelo assistente de edição: detetam cortes de cena
(select=gt(scene,T)), intervalos de silêncio (silencedetect) e medem o
nível médio de áudio. Nunca alteram os ficheiros originais.
"""
import json
import re
import subprocess
from pathlib import Path


def _run(args: list[str], timeout: int = 120) -> str:
    return subprocess.run(args, capture_output=True, text=True,
                          timeout=timeout).stderr


def detect_scenes(path: str | Path, threshold: float = 0.3) -> list[float]:
    """Instantes (segundos) dos cortes de cena, via metadados do select."""
    out = _run(["ffmpeg", "-i", str(path), "-vf",
                rf"select=gt(scene\,{threshold}),metadata=print",
                "-an", "-f", "null", "-"])
    times: list[float] = []
    for m in re.finditer(r"pts_time:([\d.]+)", out):
        t = float(m.group(1))
        if not times or t - times[-1] > 0.1:
            times.append(round(t, 3))
    return times


def detect_silences(path: str | Path, db: float = -35.0,
                    min_dur: float = 0.4) -> list[dict]:
    """Intervalos [início, fim] com silêncio (nível < db durante > min_dur s)."""
    out = _run(["ffmpeg", "-i", str(path), "-af",
                f"silencedetect=noise={db}dB:d={min_dur}", "-f", "null", "-"])
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", out)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", out)]
    ivs = []
    for i, s in enumerate(starts):
        e = ends[i] if i < len(ends) else s + min_dur
        if e - s >= min_dur:
            ivs.append({"start": round(s, 3), "end": round(e, 3)})
    return ivs


def audio_level(path: str | Path) -> float | None:
    """Média integrada (I) em LUFS via ebur128; None se não houver áudio."""
    out = _run(["ffmpeg", "-i", str(path), "-af", "ebur128", "-f", "null", "-"])
    m = re.findall(r"I:\s*(-?[\d.]+) LUFS", out)
    return float(m[-1]) if m else None


def media_duration(path: str | Path) -> float:
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json",
             "-show_format", str(path)],
            capture_output=True, text=True, timeout=30).stdout
        return float(json.loads(out or "{}").get("format", {}).get("duration") or 0)
    except Exception:
        return 0.0


def suggest_cuts(scenes: list[float], silences: list[dict],
                 duration: float) -> list[dict]:
    """Sugestão de cortes: remove os silêncios mais longos fora das cenas."""
    cuts = []
    for iv in silences:
        dur = iv["end"] - iv["start"]
        if dur >= 0.8:
            cuts.append({"type": "silencio", "start": iv["start"],
                         "end": iv["end"], "dur": round(dur, 2),
                         "razao": f"silêncio de {dur:.1f}s"})
    return cuts
