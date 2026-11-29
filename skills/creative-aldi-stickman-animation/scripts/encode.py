#!/usr/bin/env python3
"""Gabungkan klip adegan → satu video, masukkan audio narasi (FFmpeg), ekspor MP4 berversi.

  python encode.py <project> [--res 720p] [--name judul] [--music musik.mp3 --music-db -22]

Nama file TIDAK pernah ditimpa: exports/<nama>_v1.mp4, _v2.mp4, dst.
Durasi video = durasi audio asli (dikuantisasi ke frame).
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import load_json  # noqa: E402


def next_version(folder: Path, stem: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    vs = [int(m.group(1)) for f in folder.glob(f"{stem}_v*.mp4") if (m := re.search(r"_v(\d+)\.mp4$", f.name))]
    return folder / f"{stem}_v{(max(vs) if vs else 0) + 1}.mp4"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("--res", default=None)
    ap.add_argument("--name", default=None)
    ap.add_argument("--music", default=None, help="musik latar opsional")
    ap.add_argument("--music-db", type=float, default=-22)
    a = ap.parse_args()
    project = Path(a.project).resolve()
    tl = load_json(project / "timeline.json")
    out_dir = project / "render" / (a.res or "main")
    clips = [out_dir / "clips" / f"{s['id']}.mp4" for s in tl["scenes"]]
    missing = [c.name for c in clips if not c.exists()]
    if missing:
        raise SystemExit(f"Klip belum dirender: {missing}. Jalankan render.py dulu.")
    lst = out_dir / "concat.txt"
    lst.write_text("".join(f"file '{c.as_posix()}'\n" for c in clips))
    silent = out_dir / "video_noaudio.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(silent)], check=True)
    stem = re.sub(r"[^\w\-]+", "_", a.name or tl.get("title") or project.name).strip("_") or "video"
    if a.res:
        stem += f"_{a.res}"
    out = next_version(project / "exports", stem)
    dur = f"{tl['duration']:.3f}"
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(silent)]
    audio = tl.get("audio")
    if audio and (project / audio).exists():
        cmd += ["-i", str(project / audio)]
        if a.music:
            cmd += ["-stream_loop", "-1", "-i", str(Path(a.music).resolve())]
            cmd += ["-filter_complex", f"[2:a]volume={a.music_db}dB[m];[1:a][m]amix=inputs=2:duration=first:dropout_transition=0[aout]", "-map", "0:v", "-map", "[aout]"]
        else:
            cmd += ["-map", "0:v", "-map", "1:a"]
        cmd += ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", dur, "-movflags", "+faststart", str(out)]
    else:
        cmd += ["-c:v", "copy", "-t", dur, "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True)
    print(f"OK ekspor → {out}")
    (project / "exports" / "LATEST.txt").write_text(out.name)


if __name__ == "__main__":
    main()
