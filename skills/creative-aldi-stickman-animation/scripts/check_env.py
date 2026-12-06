#!/usr/bin/env python3
"""Cek kemampuan lingkungan secara otomatis (tidak menginstal apa pun).

  python check_env.py            ringkasan cepat
  python check_env.py --test     + uji render nyata: engine 2D, 3D Lite, 3D Three.js (bila ada), Blender Eevee (bila ada), audio mux

Urutan engine 3D: Claude Code/komputer user → Blender Eevee (bila terpasang & komputer mumpuni) → Three.js → Lite3D.
Claude.ai chat (sandbox cloud) → Lite3D.

Output JSON: tools yang ada, mode yang TERBUKTI berjalan, dan rekomendasi.
Prinsip: sebuah mode hanya dinyatakan "didukung" jika uji rendernya berhasil di mesin ini.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import SKILL_ROOT, find_three, save_json  # noqa: E402
import blender_bridge  # noqa: E402


def ver(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout.strip().splitlines()[0]
    except Exception:
        return None


def detect_surface():
    if Path("/mnt/user-data").exists() or Path("/mnt/skills").exists():
        return "claude-ai-sandbox"
    if os.environ.get("CLAUDECODE") or os.environ.get("CLAUDE_CODE_ENTRYPOINT"):
        return "claude-code"
    return "local"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true")
    a = ap.parse_args()
    rep = {
        "surface": detect_surface(), "os": platform.platform(), "python": sys.version.split()[0],
        "tools": {
            "node": ver(["node", "-v"]) if shutil.which("node") else None,
            "npm": ver(["npm", "-v"]) if shutil.which("npm") else None,
            "ffmpeg": ver(["ffmpeg", "-version"]) if shutil.which("ffmpeg") else None,
            "ffprobe": ver(["ffprobe", "-version"]) if shutil.which("ffprobe") else None,
        },
        "python_modules": {m: importlib.util.find_spec(m) is not None for m in ("playwright", "PIL", "numpy", "scipy", "faster_whisper", "whisper")},
        "three_js": str(find_three()) if find_three() else None,
        "verified": {},
    }
    missing = []
    if not rep["tools"]["ffmpeg"] or not rep["tools"]["ffprobe"]: missing.append("ffmpeg/ffprobe")
    for m in ("playwright", "PIL", "numpy"):
        if not rep["python_modules"][m]: missing.append(m)
    rep["missing"] = missing

    if a.test and not missing:
        sys.path.insert(0, str(SKILL_ROOT / "tests"))
        from selftest import run_selftest
        with tempfile.TemporaryDirectory() as td:
            rep["verified"] = run_selftest(Path(td), quick=True)
    v = rep["verified"]
    chat = rep["surface"] == "claude-ai-sandbox"
    # ---- Blender (hanya Claude Code / komputer user) ----
    bl = None
    if not chat:
        bl = blender_bridge.probe_blender(test=a.test and not missing)
        rep["blender"] = bl
        rep["hardware"] = blender_bridge.hardware_info()
        if bl.get("tested"):
            save_json(SKILL_ROOT / ".blender_probe.json", {**bl, "verified": bool(bl.get("ok"))})
    three_present = bool(rep["three_js"])
    can_npm = bool(rep["tools"]["npm"])
    blender_note = None
    if bl and bl.get("ok"):
        pass
    elif bl and bl.get("path"):
        blender_note = f"Blender ada tetapi tidak dipakai: {bl.get('reason')}"
    elif bl and rep["hardware"].get("hardware_ok"):
        blender_note = ("Komputer tampak mumpuni untuk Blender (GPU: " + ", ".join(g["name"] for g in rep["hardware"]["gpus"]) +
                        ") tetapi Blender belum terpasang → TAWARKAN ke user (minta izin) instal dari sumber resmi: "
                        "https://www.blender.org/download/ (Windows: winget install --id BlenderFoundation.Blender -e; "
                        "macOS: brew install --cask blender; Linux: snap install blender --classic), lalu check --test lagi. "
                        "Bila user menolak → tanyakan engine lain yang diinginkan.")
        rep["blender_install"] = True
    if chat:
        rep["backend3d"] = "lite" if (not v or v.get("lite3d")) else None
        rep["recommended"] = "3D Lite3D (rekomendasi untuk Claude.ai chat — tidak bisa instal software tambahan)"
    elif v.get("three"):
        rep["backend3d"] = "three"; rep["recommended"] = "3D Three.js (default)"
    elif not three_present:
        rep["backend3d"] = "three-install"
        rep["recommended"] = ("Three.js belum terpasang → minta izin user lalu instal dari registry npm resmi: "
                              "cd <SKILL_DIR> && npm install (otomatis menyalin ke engine/vendor), lalu check --test lagi. "
                              + ("" if can_npm else "Node.js/npm belum ada → instal dari https://nodejs.org (atau winget/brew) dulu, ") +
                              "Bila tidak bisa diinstal → pakai Lite3D.")
    else:
        rep["backend3d"] = "lite" if (not v or v.get("lite3d")) else None
        rep["recommended"] = "Three.js terpasang tetapi uji render gagal → pakai Lite3D (lihat errors)"
    if not chat and bl and bl.get("ok"):
        rep["backend3d"] = "blender"
        rep["recommended"] = f"3D Blender Eevee semi-realistis (default komputer mumpuni) — {bl.get('reason')}"
    elif blender_note:
        rep["note_blender"] = blender_note
    if v and not v.get("lite3d") and not v.get("three") and rep.get("backend3d") != "blender":
        rep["backend3d"] = None
        rep["recommended"] = ("2D (kedua mode 3D tidak bisa dipakai)" if v.get("2d") else "tidak ada mode yang lolos uji — perbaiki Chromium/Playwright dulu")
        rep["mode"] = "2d" if v.get("2d") else None
    if not v and missing:
        rep["recommended"] = f"lengkapi dulu: {', '.join(missing)}"
    elif not v:
        rep["note_test"] = "jalankan dengan --test untuk verifikasi nyata"
    if chat:
        rep["note"] = "Claude.ai chat: tidak bisa instal paket tambahan — gunakan yang tersedia (Lite3D)."
    # ---- Engine TERKUNCI (dipilih saat instalasi) menang atas hasil uji sesi ini ----
    from common import locked_engine
    locked = locked_engine()
    if locked:
        rep["engine_suggested_by_test"] = rep.get("backend3d")
        rep["engine_locked"] = locked
        rep["backend3d"] = locked if locked != "2d" else None
        if locked == "2d":
            rep["mode"] = "2d"
        rep["recommended"] = (f"Pakai engine TERKUNCI '{locked}' (dipilih saat instalasi). DILARANG mengganti engine "
                              "tanpa izin eksplisit user.")
        if locked == "blender" and bl and bl.get("tested") and not bl.get("ok"):
            rep["note_blender"] = ("Uji Blender sesi ini gagal: " + str(bl.get("reason")) + " → JANGAN pindah ke Three.js/Lite3D. "
                                   "Diagnosis & perbaiki di Blender (ulang uji/render, quality draft, cek driver GPU); "
                                   "bila tetap gagal, laporkan ke user dan TANYA sebelum mengganti engine.")
    else:
        rep["engine_locked"] = None
        rep["note_engine"] = ("Engine belum dikunci → ini proses INSTALASI: pilih engine sesuai SKILL.md 2b lalu "
                              "`sa.py engine set <engine>`.")
    print(json.dumps(rep, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
