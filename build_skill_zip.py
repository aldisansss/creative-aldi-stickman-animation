#!/usr/bin/env python3
"""Buat dist/creative-aldi-stickman-animation.zip (format upload Claude.ai: folder skill di level teratas ZIP).

    python build_skill_zip.py                 # dari skills/creative-aldi-stickman-animation
    python build_skill_zip.py --require-three # gagal bila engine/vendor/three.module.js belum ada (dipakai CI)
"""
import argparse
import sys
from pathlib import Path

from install import NAME, REPO, SRC, build_zip

ap = argparse.ArgumentParser()
ap.add_argument("--src", default=str(SRC))
ap.add_argument("--require-three", action="store_true")
a = ap.parse_args()
src = Path(a.src).resolve()
if a.require_three and not (src / "engine" / "vendor" / "three.module.js").exists():
    sys.exit("three.js belum di-vendor. Jalankan: npm install (di folder skill)")
out = build_zip(src, REPO / "dist" / f"{NAME}.zip")
print(f"OK {out} ({out.stat().st_size / 1e6:.2f} MB)")
