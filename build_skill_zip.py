#!/usr/bin/env python3
"""Buat paket skill untuk Claude.ai (format upload: folder skill di level teratas ZIP).

  dist/creative-aldi-stickman-animation.skill   UTAMA — kirim file ini ke user di chat Claude.ai; kartu filenya
                                                 punya tombol **Save plugin** (bila diizinkan organisasi) & unduh.
  dist/creative-aldi-stickman-animation.zip     CADANGAN — isi identik, untuk upload manual:
                                                 Customize → Skills → + → Create skill → Upload a skill.

    python build_skill_zip.py                 # dari skills/creative-aldi-stickman-animation
    python build_skill_zip.py --require-three # gagal bila engine/vendor/three.module.js belum ada (dipakai CI)
"""
import argparse
import sys
from pathlib import Path

from install import REPO, SRC, build_packages

ap = argparse.ArgumentParser()
ap.add_argument("--src", default=str(SRC))
ap.add_argument("--require-three", action="store_true")
a = ap.parse_args()
src = Path(a.src).resolve()
if a.require_three and not (src / "engine" / "vendor" / "three.module.js").exists():
    sys.exit("three.js belum di-vendor. Jalankan: npm install (di folder skill)")
sk, z = build_packages(src, REPO / "dist")
print(f"OK {sk} ({sk.stat().st_size / 1e6:.2f} MB)  ← utama (Save plugin)")
print(f"OK {z} ({z.stat().st_size / 1e6:.2f} MB)  ← cadangan (upload manual)")
