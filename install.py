#!/usr/bin/env python3
"""Installer skill "Creative Aldi Stickman Animation".

Dijalankan dari root repo hasil `git clone`:

    python install.py            # tampilkan rencana lalu minta konfirmasi
    python install.py --yes      # langsung jalan (pakai SETELAH user menyetujui di chat)

Opsi:
    --scope user|project   user  → ~/.claude/skills/ (default, aktif di semua project Claude Code)
                           project → <project-dir>/.claude/skills/
    --project-dir PATH     folder project untuk --scope project (default: folder kerja saat ini)
    --system-deps          izinkan instal FFmpeg/Node.js lewat package manager resmi OS (winget / Homebrew / apt)
    --no-three             lewati three.js (engine 3D memakai Lite3D bawaan)
    --blender              izinkan instal/perbarui Blender (Eevee, mode semi-realistis) dari sumber resmi bila komputer
                           mumpuni: winget BlenderFoundation.Blender / brew --cask blender / snap blender
    --plan                 hanya tampilkan rencana + status (termasuk kelayakan Blender & alasannya), lalu keluar
    --skip-test            lewati self-test (termasuk uji render Blender)

Engine 3D di Claude Code: Blender Eevee (bila terpasang & lolos uji render) → Three.js → Lite3D.
Engine DIPILIH SEKALI DI SINI (proses instalasi) lalu dikunci di <skill>/.engine.json. Saat membuat video engine
tidak boleh diganti tanpa izin eksplisit user. Pilih manual: --engine blender|three|lite|2d.

Semua unduhan HANYA dari sumber resmi:
    Python packages  → PyPI (pypi.org) ke dalam venv milik skill (.venv) — tidak mengubah Python sistem
    Chromium         → installer resmi Playwright (`python -m playwright install chromium`)
    three.js         → registry npm resmi (registry.npmjs.org) ke node_modules milik skill
    FFmpeg / Node.js → hanya dengan --system-deps, via winget (Gyan.FFmpeg yang ditautkan ffmpeg.org, OpenJS.NodeJS.LTS),
                       Homebrew, atau apt; atau unduh manual dari ffmpeg.org / nodejs.org
    Blender          → hanya dengan --blender, via winget (BlenderFoundation.Blender), Homebrew cask, atau snap;
                       atau unduh manual dari https://www.blender.org/download/
"""
from __future__ import annotations

import argparse
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

# Windows: stdout yang di-pipe memakai cp1252 sehingga karakter seperti "→"/"←" membuat print() crash.
# Paksa UTF-8 untuk proses ini dan turunkan ke proses anak (sama dengan scripts/common.py).
os.environ.setdefault("PYTHONUTF8", "1")
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

NAME = "creative-aldi-stickman-animation"
REPO = Path(__file__).resolve().parent
SRC = REPO / "skills" / NAME
EXCLUDE_DIRS = {".venv", "node_modules", "__pycache__", ".git", "stickman_projects"}


def say(msg=""):
    print(msg, flush=True)


def run(cmd, cwd=None, check=True):
    say("  $ " + " ".join(str(c) for c in cmd))
    return subprocess.run([str(c) for c in cmd], cwd=cwd, check=check)


def venv_python(d: Path) -> Path:
    return d / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def blender_status(bb) -> dict:
    """Status Blender SEBELUM instal: ada/tidak, versi, kelayakan hardware, dan alasan bila tidak dipakai."""
    path = bb.find_blender()
    ver = bb.blender_version(path) if path else None
    hw = bb.hardware_info()
    gpus = ", ".join(g["name"] for g in hw.get("gpus", [])) or "tidak terdeteksi"
    ram = hw.get("ram_gb")
    why_hw = []
    if not hw.get("hardware_ok"):
        if not hw.get("gpus") or all(re.search(r"basic render|llvmpipe|swiftshader|software|virtual|vmware|virtualbox|parallels", g["name"], re.I) for g in hw["gpus"]):
            why_hw.append("tidak ada GPU asli (hanya GPU software/virtual) — Eevee butuh GPU")
        if ram is not None and ram < 8:
            why_hw.append(f"RAM {ram} GB < 8 GB")
    st = {"path": path, "version": ".".join(map(str, ver)) if ver else None, "hw_ok": bool(hw.get("hardware_ok")),
          "gpus": gpus, "ram": ram, "why_hw": "; ".join(why_hw) or None}
    min_v = bb.MIN_VERSION
    if path and ver and ver >= min_v:
        st["case"] = "ready"
        st["text"] = f"Blender {st['version']} terdeteksi → diuji render Eevee setelah instal; lolos = engine 3D default"
    elif path:
        st["case"] = "old"
        st["text"] = (f"Blender {st['version'] or '?'} terlalu lama (butuh ≥ {min_v[0]}.{min_v[1]} untuk Eevee Next) → "
                      + ("perbarui dengan --blender" if st["hw_ok"] else f"komputer kurang mumpuni ({st['why_hw']}) → Three.js"))
    elif st["hw_ok"]:
        st["case"] = "install"
        st["text"] = (f"Blender belum terpasang; komputer MUMPUNI (GPU: {gpus}; RAM: {ram} GB) → DISARANKAN instal Blender "
                      "(tambahkan --blender, ±400 MB dari sumber resmi). Tanpa Blender → Three.js")
    else:
        st["case"] = "weak"
        st["text"] = f"Blender tidak disarankan: komputer kurang mumpuni ({st['why_hw'] or 'hardware tidak terdeteksi'}) → Three.js"
    return st


def system_install(tool: str) -> bool:
    osname = platform.system()
    if osname == "Windows" and shutil.which("winget"):
        pkg = {"ffmpeg": "Gyan.FFmpeg", "node": "OpenJS.NodeJS.LTS", "blender": "BlenderFoundation.Blender"}[tool]
        cmd = ["winget", "install", "--id", pkg, "-e", "--accept-source-agreements", "--accept-package-agreements"]
    elif osname == "Darwin" and shutil.which("brew"):
        cmd = ["brew", "install"] + (["--cask", "blender"] if tool == "blender" else [{"ffmpeg": "ffmpeg", "node": "node"}[tool]])
    elif osname == "Linux" and tool == "blender":
        if not shutil.which("snap"):  # paket apt sering versi lama (< 4.2) → arahkan ke blender.org
            return False
        cmd = ["sudo", "snap", "install", "blender", "--classic"]
    elif osname == "Linux" and shutil.which("apt-get"):
        cmd = ["sudo", "apt-get", "install", "-y", {"ffmpeg": "ffmpeg", "node": "nodejs npm"}[tool]]
        cmd = cmd[:-1] + cmd[-1].split()
    else:
        return False
    try:
        run(cmd)
        return True
    except Exception as e:  # noqa
        say(f"  ! gagal: {e}")
        return False


def copy_skill(dest: Path):
    if dest.exists():
        backup = dest.parent.parent / "skill-backups" / f"{NAME}-{time.strftime('%Y%m%d-%H%M%S')}"
        backup.parent.mkdir(parents=True, exist_ok=True)
        keep = {d: dest / d for d in (".venv", "node_modules") if (dest / d).exists()}
        tmp = {}
        for d, p in keep.items():  # pertahankan dependensi agar update cepat
            t = dest.parent / f".{NAME}-{d}-keep"
            if t.exists():
                shutil.rmtree(t)
            shutil.move(str(p), str(t)); tmp[d] = t
        shutil.move(str(dest), str(backup))
        say(f"  versi lama dipindah ke {backup}")
    else:
        tmp = {}
    shutil.copytree(SRC, dest, ignore=shutil.ignore_patterns(*EXCLUDE_DIRS))
    for d, t in tmp.items():
        shutil.move(str(t), str(dest / d))


def build_zip(skill_dir: Path, out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(skill_dir.rglob("*")):
            rel = f.relative_to(skill_dir)
            if any(part in EXCLUDE_DIRS for part in rel.parts) or f.is_dir():
                continue
            if rel.parts[0] == "projects" and rel.name != "README.md":
                continue
            if rel.name in (".engine.json", ".blender_probe.json"):  # khusus mesin ini, tidak ikut paket
                continue
            z.write(f, Path(NAME) / rel)
    return out


def build_packages(skill_dir: Path, out_dir: Path) -> tuple[Path, Path]:
    """Buat paket untuk Claude.ai: `<nama>.skill` (UTAMA — dikirim ke user di chat, kartunya punya tombol
    **Save plugin**) dan `<nama>.zip` (CADANGAN — upload manual). Isinya identik (format ZIP, folder skill di level teratas)."""
    z = build_zip(skill_dir, out_dir / f"{NAME}.zip")
    sk = out_dir / f"{NAME}.skill"
    shutil.copyfile(z, sk)
    return sk, z


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--yes", action="store_true")
    ap.add_argument("--scope", choices=["user", "project"], default="user")
    ap.add_argument("--project-dir", default=".")
    ap.add_argument("--system-deps", action="store_true")
    ap.add_argument("--no-three", action="store_true")
    ap.add_argument("--skip-test", action="store_true")
    ap.add_argument("--engine", choices=["blender", "three", "lite", "2d"],
                    help="kunci engine secara manual (default: dipilih otomatis dari uji render instalasi)")
    ap.add_argument("--blender", action="store_true", help="izinkan instal/perbarui Blender dari sumber resmi bila komputer mumpuni")
    ap.add_argument("--plan", action="store_true", help="hanya tampilkan rencana & status lalu keluar")
    a = ap.parse_args()

    if sys.version_info < (3, 9):
        sys.exit("Butuh Python 3.9+ (unduh dari https://www.python.org/downloads/).")
    dest_root = (Path.home() / ".claude" / "skills") if a.scope == "user" else (Path(a.project_dir).resolve() / ".claude" / "skills")
    dest = dest_root / NAME
    have = {t: bool(shutil.which(t)) for t in ("ffmpeg", "ffprobe", "node", "npm")}

    say("=== Creative Aldi Stickman Animation — installer ===")
    say(f"Tujuan skill     : {dest}")
    say(f"Python           : {sys.version.split()[0]} ({sys.executable})")
    say(f"FFmpeg/FFprobe   : {'ada' if have['ffmpeg'] and have['ffprobe'] else 'TIDAK ADA'}")
    say(f"Node.js/npm      : {'ada' if have['node'] and have['npm'] else 'tidak ada (three.js dilewati → Lite3D)'}")
    sys.path.insert(0, str(SRC / "scripts"))
    import blender_bridge as bb  # noqa: E402 (stdlib saja; deteksi tanpa menginstal apa pun)
    bl = blender_status(bb)
    say(f"Blender (Eevee)  : {bl['text']}")
    say("Akan dilakukan   :")
    say("  1. salin skill ke folder tujuan")
    say("  2. buat venv di folder skill + pip install playwright pillow numpy (PyPI resmi)")
    say("  3. python -m playwright install chromium (installer resmi Playwright)")
    if not a.no_three:
        say("  4. npm install three (registry npm resmi) → engine/vendor/")
    if a.system_deps:
        say("  +  instal FFmpeg/Node.js yang belum ada via package manager resmi OS")
    if a.blender and bl["case"] in ("install", "old") and bl["hw_ok"]:
        say("  +  instal/perbarui Blender via package manager resmi OS (winget / Homebrew cask / snap)")
    elif a.blender and not bl["hw_ok"] and bl["case"] != "ready":
        say(f"  (--blender diabaikan: {bl['why_hw'] or 'komputer kurang mumpuni'})")
    say("  5. self-test render (2D, 3D Lite, 3D Three.js, audio, ekspor MP4) + uji render Blender Eevee (bila ada)")
    say("  6. buat dist/creative-aldi-stickman-animation.skill (+ .zip cadangan) untuk Claude.ai")
    if a.plan:
        say("\n(--plan: tidak ada yang diubah. Sampaikan rencana di atas ke user; setelah setuju jalankan dengan --yes"
            + (" --blender" if bl["case"] in ("install", "old") and bl["hw_ok"] else "") + ")")
        sys.exit(0)
    if not a.yes:
        try:
            ans = input("\nLanjutkan? [y/N] ")
        except EOFError:  # tidak ada terminal interaktif (mis. dijalankan AI) → batal dengan rapi
            sys.exit("\nDibatalkan: tidak ada input. Setelah user setuju, jalankan dengan --yes.")
        if ans.strip().lower() not in ("y", "ya", "yes"):
            sys.exit("Dibatalkan.")

    if not (have["ffmpeg"] and have["ffprobe"]):
        if a.system_deps and system_install("ffmpeg"):
            say("  FFmpeg terpasang — mungkin perlu membuka terminal baru agar PATH terbaca.")
        else:
            say("\n! FFmpeg belum ada. Instal dari sumber resmi: https://ffmpeg.org/download.html")
            say("  Windows: winget install --id Gyan.FFmpeg -e   |  macOS: brew install ffmpeg  |  Linux: sudo apt install ffmpeg")
            say("  (atau jalankan ulang installer dengan --system-deps)\n")
    if not a.no_three and not (have["node"] and have["npm"]) and a.system_deps:
        system_install("node")
        have["node"], have["npm"] = bool(shutil.which("node")), bool(shutil.which("npm"))

    if a.blender and bl["case"] in ("install", "old") and bl["hw_ok"]:
        say("\n[0] Blender (sumber resmi)…")
        if system_install("blender"):
            say("  Blender terpasang.")
        else:
            say("  ! Blender tidak bisa dipasang otomatis di sistem ini. Unduh manual: https://www.blender.org/download/ "
                "lalu jalankan ulang installer (atau tanyakan user apakah mau memakai Three.js: --engine three).")

    say("\n[1] Menyalin skill…")
    dest_root.mkdir(parents=True, exist_ok=True)
    copy_skill(dest)

    say("\n[2] Menyiapkan venv + paket Python (PyPI)…")
    vpy = venv_python(dest)
    if not vpy.exists():
        run([sys.executable, "-m", "venv", dest / ".venv"])
    run([vpy, "-m", "pip", "install", "--upgrade", "pip"], check=False)
    run([vpy, "-m", "pip", "install", "-r", dest / "requirements.txt"])

    say("\n[3] Chromium untuk Playwright (installer resmi)…")
    r = run([vpy, "-m", "playwright", "install", "chromium"], check=False)
    if r.returncode != 0:
        say("  ! gagal mengunduh Chromium Playwright. Render akan mencoba Chrome/Edge yang sudah terpasang.")
    if platform.system() == "Linux" and a.system_deps:
        run(["sudo", vpy, "-m", "playwright", "install-deps", "chromium"], check=False)

    three_ok = False
    if not a.no_three and shutil.which("npm"):
        say("\n[4] three.js (registry npm resmi)…")
        npm = shutil.which("npm")
        r = run([npm, "install", "--no-audit", "--no-fund"], cwd=dest, check=False)
        three_ok = r.returncode == 0 and (dest / "engine" / "vendor" / "three.module.js").exists()
        if not three_ok:
            say("  ! three.js tidak terpasang — engine 3D memakai Lite3D.")
    elif not a.no_three:
        say("\n[4] Node.js/npm tidak ada → three.js dilewati (Lite3D dipakai). Instal Node.js dari https://nodejs.org bila ingin Three.js.")

    test_ok = None
    if not a.skip_test and shutil.which("ffmpeg"):
        say("\n[5] Self-test…")
        args = [vpy, dest / "tests" / "selftest.py"] + (["--three"] if three_ok else [])
        test_ok = run(args, check=False).returncode == 0

    # uji Blender nyata → menentukan engine 3D default (disimpan untuk `sa.py new`)
    sys.path.insert(0, str(dest / "scripts"))
    blp = None
    if not a.skip_test:
        say("\n[5b] Uji render Blender Eevee…")
        try:
            blp = bb.probe_blender(test=True)
            if blp.get("tested"):
                import json
                (dest / ".blender_probe.json").write_text(json.dumps({**blp, "verified": bool(blp.get("ok"))}, indent=2), encoding="utf-8")
            say(f"  {blp.get('reason')}")
        except Exception as e:  # noqa
            say(f"  ! uji Blender gagal: {e}")
    if blp and blp.get("ok"):
        engine = f"Blender Eevee (semi-realistis) — {blp.get('reason')}"
    else:
        if blp and blp.get("path"):
            why = blp.get("reason")
        elif bl["case"] == "install":
            why = "Blender belum terpasang (komputer mumpuni — jalankan ulang dengan --blender untuk memasangnya)"
        elif a.skip_test and bl["case"] == "ready":
            why = "belum diuji (--skip-test) — jalankan: sa.py check --test"
        else:
            why = bl["why_hw"] or bl["text"]
        engine = f"{'Three.js' if three_ok else 'Lite3D'} — Blender tidak dipakai: {why}"
    # KUNCI engine: hanya di sini (instalasi). Saat membuat video engine tidak dipilih ulang (SKILL.md bagian 2).
    if a.engine:
        key, engine = a.engine, f"{a.engine} (dipilih manual dengan --engine)"
    else:
        key = "blender" if blp and blp.get("ok") else ("three" if three_ok else "lite")
    import json as _json
    import datetime as _dt
    (dest / ".engine.json").write_text(_json.dumps({
        "engine": key, "reason": engine, "locked_at": _dt.datetime.now().isoformat(timespec="seconds"),
        "rule": "Dipilih saat instalasi. Saat membuat video DILARANG diganti tanpa izin eksplisit user.",
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    say("\n[6] Membuat paket untuk Claude.ai…")
    sk, z = build_packages(dest, REPO / "dist")
    size = sk.stat().st_size / 1e6

    say("\n=== SELESAI ===")
    say(f"Claude Code : skill terpasang di {dest}")
    say("              buka sesi baru Claude Code lalu ketik: Mulai  (atau /skills untuk melihat daftar)")
    say(f"Claude.ai   : kirim/buka {sk} ({size:.1f} MB) di chat Claude.ai → klik 'Save plugin' pada kartu filenya")
    say(f"              cadangan: upload {z} di Customize → Skills → + → Create skill → Upload a skill")
    say("              (pastikan 'Code execution and file creation' aktif di Settings → Capabilities)")
    say(f"three.js    : {'terpasang & ikut di paket' if three_ok else 'tidak terpasang (Lite3D dipakai)'}")
    say(f"Engine 3D   : {engine}")
    say(f"Engine kunci: {key}  (.engine.json — saat membuat video tidak diganti tanpa izin user; ubah: sa.py engine set …)")
    if test_ok is not None:
        say(f"Self-test   : {'LULUS' if test_ok else 'GAGAL — lihat log di atas'}")
    if not shutil.which("ffmpeg"):
        say("PERHATIAN   : FFmpeg belum terpasang — render MP4 belum bisa jalan sampai FFmpeg diinstal.")
    sys.exit(0 if test_ok in (None, True) else 1)


if __name__ == "__main__":
    main()
