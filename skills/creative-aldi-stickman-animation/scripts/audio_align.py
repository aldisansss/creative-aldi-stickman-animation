#!/usr/bin/env python3
"""Perkiraan timing per kata TANPA transkrip JSON: dari file suara + naskah.

Urutan metode (otomatis memakai yang tersedia):
  1. faster-whisper / openai-whisper lokal (word timestamps) → dicocokkan ke kata naskah (difflib).
  2. Analisis gelombang (NumPy): deteksi jeda/hening → batas kalimat dipetakan ke jeda terpanjang,
     kata dalam kalimat dibagi proporsional jumlah suku kata di sepanjang waktu bicara (hening dilewati).

Hasil: words.json (+ align_meta.json berisi metode & tingkat keyakinan). Timing metode 2 adalah PERKIRAAN —
akurasinya lebih rendah daripada transkrip per kata. Caption & sinkronisasi tetap dibuat, tetapi beri tahu user.

Pakai:  python audio_align.py <project> --audio audio/narasi.mp3 --script naskah.txt
"""
from __future__ import annotations

import argparse
import difflib
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import save_json  # noqa: E402

SR = 16000


def load_pcm(path: Path):
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"], check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def tokenize(script: str) -> list[str]:
    return [t for t in re.split(r"\s+", script.strip()) if t]


def syllables(word: str) -> int:
    w = re.sub(r"[^a-zA-ZÀ-ɏ0-9]", "", word.lower())
    if not w:
        return 1
    if w.isdigit():
        return max(2, len(w))
    n = len(re.findall(r"[aiueoy]+", w))
    return max(1, n)


def try_whisper(audio: Path):
    try:
        from faster_whisper import WhisperModel  # type: ignore
        model = WhisperModel("base", device="cpu", compute_type="int8")
        segs, _ = model.transcribe(str(audio), word_timestamps=True)
        return [(w.word.strip(), w.start, w.end) for s in segs for w in (s.words or [])], "faster-whisper"
    except Exception:
        pass
    try:
        import whisper  # type: ignore
        model = whisper.load_model("base")
        r = model.transcribe(str(audio), word_timestamps=True)
        return [(w["word"].strip(), w["start"], w["end"]) for s in r["segments"] for w in s.get("words", [])], "openai-whisper"
    except Exception:
        return None, None


def map_asr_to_script(tokens, asr):
    norm = lambda s: re.sub(r"[^\w]", "", s.lower())  # noqa: E731
    a = [norm(t) for t in tokens]
    b = [norm(w[0]) for w in asr]
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    times = [None] * len(tokens)
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            times[blk.a + k] = (asr[blk.b + k][1], asr[blk.b + k][2])
    # interpolasi kata yang tidak cocok
    known = [i for i, t in enumerate(times) if t]
    for i in range(len(times)):
        if times[i] is None:
            prev = max([k for k in known if k < i], default=None)
            nxt = min([k for k in known if k > i], default=None)
            s = times[prev][1] if prev is not None else 0.0
            e = times[nxt][0] if nxt is not None else s + 0.4
            span = (nxt - prev) if (prev is not None and nxt is not None) else 2
            off = (i - (prev if prev is not None else i - 1))
            st = s + (e - s) * (off - 1) / max(1, span - 1)
            times[i] = (st, st + max(0.12, (e - s) / max(1, span - 1)))
    return times


def energy_align(tokens, pcm):
    import numpy as np
    hop = int(SR * 0.01)
    n = len(pcm) // hop
    rms = np.sqrt(np.mean(pcm[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(rms)
    floor, peak = np.percentile(db, 10), np.percentile(db, 95)
    thr = floor + (peak - floor) * 0.28
    voiced = db > thr
    # haluskan: tutup celah < 80ms
    v = voiced.copy()
    i = 0
    while i < n:
        if not v[i]:
            j = i
            while j < n and not v[j]:
                j += 1
            if j - i < 8 and i > 0 and j < n:
                v[i:j] = True
            i = j
        else:
            i += 1
    idx = np.where(v)[0]
    if len(idx) == 0:
        raise SystemExit("Audio tampak hening.")
    s0, s1 = idx[0], idx[-1] + 1
    # jeda (hening) di dalam rentang bicara
    pauses = []
    i = s0
    while i < s1:
        if not v[i]:
            j = i
            while j < s1 and not v[j]:
                j += 1
            pauses.append((i, j))
            i = j
        else:
            i += 1
    # kalimat dari naskah
    sent_breaks = [k for k, t in enumerate(tokens[:-1]) if re.search(r"[.!?…]['\")]*$", t)]
    soft_breaks = [k for k, t in enumerate(tokens[:-1]) if re.search(r"[,;:]['\")]*$", t)]
    speech_all = np.where(v[s0:s1])[0] + s0
    weights_all = np.array([syllables(tk) + (1.0 if k in soft_breaks else 0) + (1.6 if k in sent_breaks else 0) for k, tk in enumerate(tokens)], dtype=float)
    cum_all = np.concatenate([[0], np.cumsum(weights_all)]) / weights_all.sum()

    def frame_at(frac, speech):
        return speech[min(len(speech) - 1, int(frac * (len(speech) - 1)))]

    # 1) estimasi proporsional global; 2) snap batas kalimat ke jeda terdekat (bila dekat dengan perkiraan)
    anchors = [(0, s0)]
    snapped = 0
    for k in sent_breaks:
        te = frame_at(cum_all[k + 1], speech_all)
        best = None
        for (p0, p1) in pauses:
            if p1 - p0 < 12:  # < 120 ms bukan jeda kalimat
                continue
            c = (p0 + p1) / 2
            if abs(c - te) <= 120 and (best is None or abs(c - te) < abs((best[0] + best[1]) / 2 - te)):
                best = (p0, p1)
        if best and best[1] > anchors[-1][1]:
            anchors.append((k + 1, best[1])); snapped += 1
        else:
            anchors.append((k + 1, te))
    anchors.append((len(tokens), s1))
    times = [None] * len(tokens)
    for (ka, fa), (kb, fb) in zip(anchors[:-1], anchors[1:]):
        if kb <= ka:
            continue
        speech = np.where(v[fa:fb])[0] + fa
        if len(speech) < 2:
            speech = np.arange(fa, max(fb, fa + 2))
        w = weights_all[ka:kb]
        cum = np.concatenate([[0], np.cumsum(w)]) / w.sum()
        for j, k in enumerate(range(ka, kb)):
            i0 = frame_at(cum[j], speech)
            i1 = max(i0 + 8, frame_at(cum[j + 1], speech))
            times[k] = (i0 * 0.01, i1 * 0.01)
    return times, {"pauses": len(pauses), "sentenceBreaks": len(sent_breaks), "snappedToPauses": snapped}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("--audio", required=True)
    ap.add_argument("--script", required=True, help="file .txt berisi naskah narasi")
    ap.add_argument("--no-asr", action="store_true", help="lewati whisper meskipun tersedia")
    a = ap.parse_args()
    project = Path(a.project).resolve()
    audio = (project / a.audio) if not Path(a.audio).is_absolute() else Path(a.audio)
    tokens = tokenize(Path(a.script).read_text(encoding="utf-8"))
    method, meta = None, {}
    times = None
    if not a.no_asr:
        asr, method = try_whisper(audio)
        if asr:
            times = map_asr_to_script(tokens, asr)
            meta = {"confidence": "tinggi (ASR lokal)"}
    if times is None:
        times, meta = energy_align(tokens, load_pcm(audio))
        method = "energy-pauses"
        meta["confidence"] = "perkiraan — umumnya meleset ±0.25s (median), kadang hingga ~1–1.5s; batas kalimat di-snap ke jeda"
    words = [{"i": i, "text": t, "start": round(s, 3), "end": round(max(e, s + 0.08), 3), "estimated": method != "faster-whisper" and method != "openai-whisper"} for i, (t, (s, e)) in enumerate(zip(tokens, times))]
    save_json(project / "words.json", words)
    save_json(project / "align_meta.json", {"method": method, **meta})
    from timeline import sentences
    save_json(project / "sentences.json", sentences(words))
    print(f"OK {len(words)} kata via {method}. Keyakinan: {meta.get('confidence')}")


if __name__ == "__main__":
    main()
