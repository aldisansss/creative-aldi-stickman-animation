#!/usr/bin/env python3
"""Pipeline lengkap: timeline build → render (cache/resume) → encode + audio → QC.

  python make_video.py <project> [--res 720p] [--scenes s02,s04] [--name judul] [--budget 270]

Aman dijalankan berulang: adegan yang tidak berubah tidak dirender ulang.
--budget DETIK: berhenti rapi sebelum batas waktu (progres tersimpan, exit code 3) → jalankan perintah yang SAMA
lagi sampai selesai. Wajib di lingkungan dengan batas waktu per perintah (Claude.ai: --budget 270).
"""
import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def step(args):
    print("\n$ " + " ".join(args), flush=True)
    return subprocess.run([sys.executable, *args]).returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--res", default=None)
    ap.add_argument("--scenes", default="")
    ap.add_argument("--name", default=None)
    ap.add_argument("--skip-build", action="store_true")
    ap.add_argument("--budget", type=float, default=0)
    a = ap.parse_args()
    p = str(Path(a.project).resolve())
    if not a.skip_build and step([str(HERE / "timeline.py"), "build", p]):
        sys.exit(1)
    r = [str(HERE / "render.py"), p] + (["--res", a.res] if a.res else []) + (["--scenes", a.scenes] if a.scenes else []) + (["--budget", str(a.budget)] if a.budget else [])
    rc = step(r)
    if rc == 3:
        print("➜ Render belum selesai (batas waktu). Jalankan perintah make yang SAMA lagi untuk melanjutkan.", flush=True)
        sys.exit(3)
    if rc:
        sys.exit(1)
    e = [str(HERE / "encode.py"), p] + (["--res", a.res] if a.res else []) + (["--name", a.name] if a.name else [])
    if step(e):
        sys.exit(1)
    sys.exit(step([str(HERE / "qc.py"), p]))


if __name__ == "__main__":
    main()
