#!/usr/bin/env python3
"""Sistem timeline & sinkronisasi audio.

Subcommand:
  words     <project> --transcript file.json      → words.json (waktu per kata) dari transkrip JSON
  captions  <project> [--max-words 2]             → captions.json (chunk 1–2 kata)
  show      <project> [--from 0 --to 999]          → tabel indeks kata + waktu (untuk memilih titik potong adegan)
  build     <project>                              → timeline.json dari storyboard.json (dikuantisasi ke frame)

Format transkrip yang didukung:
  - ElevenLabs: {"segments":[{"words":[{"text","start_time","end_time"}...]}]} (spasi & tag [..] diabaikan)
  - Whisper/umum: {"words":[{"word"|"text","start","end"}]} atau {"segments":[{"words":[...]}]} atau list kata.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import frame_size, load_json, media_duration, save_json  # noqa: E402

PUNCT_END = re.compile(r"[.!?…]+[\"')\]]*$")
PUNCT_SOFT = re.compile(r"[,;:—–-]+[\"')\]]*$")



def _locked_or_auto():
    """storyboard tanpa backend3d → engine yang dikunci saat instalasi (bukan turun diam-diam)."""
    try:
        from common import locked_engine
        e = locked_engine()
        return e if e and e != "2d" else "auto"
    except Exception:
        return "auto"

def _wtxt(w):
    return (w.get("text") or w.get("word") or "").strip()


def _wstart(w):
    return float(w.get("start_time", w.get("start", 0.0)))


def _wend(w):
    return float(w.get("end_time", w.get("end", _wstart(w))))


def parse_transcript(path: Path) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    raw = []
    if isinstance(data, list):
        raw = data
    elif "segments" in data:
        for s in data["segments"]:
            raw.extend(s.get("words") or [])
    elif "words" in data:
        raw = data["words"]
    words = []
    for w in raw:
        t = _wtxt(w)
        if not t or (t.startswith("[") and t.endswith("]")) or w.get("type") in ("spacing", "audio_event"):
            continue
        words.append({"i": len(words), "text": t, "start": round(_wstart(w), 3), "end": round(_wend(w), 3)})
    if not words:
        raise SystemExit("Transkrip tidak berisi kata dengan timing.")
    return words


def make_captions(words: list[dict], max_words: int = 2, max_chars: int = 16, gap_hold: float = 0.6) -> list[dict]:
    chunks, cur = [], []

    def flush():
        if cur:
            chunks.append({"text": " ".join(w["text"] for w in cur), "start": cur[0]["start"], "lastEnd": cur[-1]["end"], "words": [w["i"] for w in cur]})
            cur.clear()

    for w in words:
        clean = w["text"]
        if cur:
            joined = " ".join(x["text"] for x in cur) + " " + clean
            if len(cur) >= max_words or len(joined) > max_chars or w["start"] - cur[-1]["end"] > 0.35:
                flush()
        cur.append(w)
        if PUNCT_END.search(clean) or PUNCT_SOFT.search(clean) or len(clean) >= 9:
            flush()
    flush()
    for i, c in enumerate(chunks):
        nxt = chunks[i + 1]["start"] if i + 1 < len(chunks) else c["lastEnd"] + 0.4
        c["end"] = round(nxt if nxt - c["lastEnd"] <= gap_hold else c["lastEnd"] + 0.25, 3)
        c["start"] = round(c["start"], 3)
        del c["lastEnd"]
    return chunks


def sentences(words: list[dict]) -> list[dict]:
    out, cur = [], []
    for w in words:
        cur.append(w)
        if PUNCT_END.search(w["text"]):
            out.append({"text": " ".join(x["text"] for x in cur), "start": cur[0]["start"], "end": cur[-1]["end"], "w0": cur[0]["i"], "w1": cur[-1]["i"]})
            cur = []
    if cur:
        out.append({"text": " ".join(x["text"] for x in cur), "start": cur[0]["start"], "end": cur[-1]["end"], "w0": cur[0]["i"], "w1": cur[-1]["i"]})
    return out


def find_phrase(words, phrase: str, after: float = -1) -> int:
    norm = lambda s: re.sub(r"[^\w']", "", s.lower())  # noqa: E731
    toks = [norm(t) for t in phrase.split() if norm(t)]
    for i in range(len(words) - len(toks) + 1):
        if words[i]["start"] < after:
            continue
        if all(norm(words[i + j]["text"]) == tk for j, tk in enumerate(toks)):
            return i
    raise SystemExit(f"Frasa tidak ditemukan di transkrip: {phrase!r}")


def build_timeline(project: Path) -> dict:
    sb = load_json(project / "storyboard.json")
    if not sb:
        raise SystemExit("storyboard.json tidak ditemukan.")
    words = load_json(project / "words.json", [])
    fps = int(sb.get("fps", 30))
    aspect = sb.get("aspect", "9:16")
    res = sb.get("resolution", "1080p")
    w, h = frame_size(aspect, res)
    audio = sb.get("audio")
    if audio and (project / audio).exists():
        duration = media_duration(project / audio)
    else:
        duration = float(sb.get("duration") or (words[-1]["end"] + 0.6 if words else 10))
    total_frames = round(duration * fps)
    q = lambda t: round(t * fps) / fps  # noqa: E731
    scenes = []
    last = -1.0
    for k, s in enumerate(sb["scenes"]):
        if k == 0:
            st = 0.0
        elif "start" in s:
            st = float(s["start"])
        elif "startWord" in s:
            st = words[int(s["startWord"])]["start"] - float(s.get("lead", 0.12))
        elif "startAt" in s:
            st = words[find_phrase(words, s["startAt"], after=last)]["start"] - float(s.get("lead", 0.12))
        else:
            raise SystemExit(f"Adegan {s.get('id')} butuh start / startWord / startAt")
        st = max(q(st), last + 1 / fps if k else 0.0)
        last = st
        scenes.append({
            "id": s["id"], "file": s.get("file", f"scenes/{s['id']}.js"), "start": st,
            "mode": s.get("mode", sb.get("mode", "3d")),
            "transition": s.get("transition", {"type": "cut"} if k == 0 else sb.get("defaultTransition", {"type": "whip", "dur": 0.35, "dir": "left"})),
            "notes": s.get("notes", ""),
            **({"backend": s["backend"]} if "backend" in s else {}),
        })
    for k, s in enumerate(scenes):
        s["end"] = scenes[k + 1]["start"] if k + 1 < len(scenes) else total_frames / fps
        s["startFrame"] = round(s["start"] * fps)
        s["endFrame"] = round(s["end"] * fps)
        if s["endFrame"] <= s["startFrame"]:
            raise SystemExit(f"Adegan {s['id']} berdurasi nol — cek titik potong.")
    tl = {
        "title": sb.get("title", project.name), "fps": fps, "aspect": aspect, "resolution": res,
        "width": w, "height": h, "duration": total_frames / fps, "totalFrames": total_frames,
        "audio": audio, "words": "words.json" if words else None, "captions": "captions.json" if (project / "captions.json").exists() else None,
        "captionStyle": sb.get("captionStyle", {}), "grade": sb.get("grade"),
        "backend3d": sb.get("backend3d") or _locked_or_auto(), "timingSource": sb.get("timingSource", "transcript"),
        "scenes": scenes,
    }
    save_json(project / "timeline.json", tl)
    return tl


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("words"); a.add_argument("project"); a.add_argument("--transcript", required=True)
    b = sub.add_parser("captions"); b.add_argument("project"); b.add_argument("--max-words", type=int, default=2); b.add_argument("--max-chars", type=int, default=16)
    c = sub.add_parser("show"); c.add_argument("project"); c.add_argument("--from", dest="f", type=float, default=0); c.add_argument("--to", type=float, default=1e9)
    d = sub.add_parser("build"); d.add_argument("project")
    args = ap.parse_args()
    project = Path(args.project).resolve()
    if args.cmd == "words":
        words = parse_transcript(Path(args.transcript))
        save_json(project / "words.json", words)
        save_json(project / "sentences.json", sentences(words))
        print(f"OK {len(words)} kata, {words[-1]['end']:.2f}s → words.json, sentences.json")
    elif args.cmd == "captions":
        words = load_json(project / "words.json")
        caps = make_captions(words, args.max_words, args.max_chars)
        save_json(project / "captions.json", caps)
        print(f"OK {len(caps)} chunk caption → captions.json")
    elif args.cmd == "show":
        words = load_json(project / "words.json")
        for s in load_json(project / "sentences.json") or sentences(words):
            if s["end"] < args.f or s["start"] > args.to:
                continue
            print(f"\n[{s['start']:6.2f}–{s['end']:6.2f}] {s['text']}")
            print("   " + "  ".join(f"{w['i']}:{w['text']}@{w['start']:.2f}" for w in words[s["w0"]:s["w1"] + 1]))
    elif args.cmd == "build":
        tl = build_timeline(project)
        print(f"OK timeline: {len(tl['scenes'])} adegan, {tl['duration']:.2f}s, {tl['width']}x{tl['height']} @{tl['fps']}fps")
        for s in tl["scenes"]:
            print(f"  {s['id']:>6}  {s['start']:6.2f} → {s['end']:6.2f}  ({s['end'] - s['start']:.2f}s)  {s['transition'].get('type')}")


if __name__ == "__main__":
    main()
