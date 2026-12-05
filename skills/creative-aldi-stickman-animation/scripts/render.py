#!/usr/bin/env python3
"""Render frame-by-frame (Chromium + Playwright) → klip MP4 per adegan, dengan resume & render ulang selektif.

  python render.py <project>                      render semua adegan yang berubah (cache berbasis hash)
  python render.py <project> --scenes s03,s05     paksa render ulang adegan tertentu
  python render.py <project> --stills 1.2,4,9.5   render frame diam (cek visual cepat) → render/stills/
  python render.py <project> --res 720p           override resolusi (draft cepat)

Setiap adegan dipecah menjadi chunk (default 90 frame). Progres tersimpan di render/state.json,
sehingga proses yang terhenti bisa dilanjutkan dengan menjalankan perintah yang sama.
Klip adegan N mencakup [start_N, start_N+1) termasuk transisi masuknya, jadi hash klip juga bergantung pada adegan sebelumnya.
"""
from __future__ import annotations

import argparse
import os
import base64
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blender_bridge  # noqa: E402
from common import ENGINE, eprint, frame_size, launch_browser, load_json, open_player, save_json, sha_files, start_server  # noqa: E402

CHUNK = 30  # frame per potongan (1 dtk @30fps): progres tersimpan sering → aman bila proses dihentikan


class BudgetStop(Exception):
    """Anggaran waktu (--budget) hampir habis: berhenti rapi, progres tersimpan, jalankan lagi untuk melanjutkan."""


BUDGET = {"t0": time.time(), "sec": 0.0, "per_frame": None}


def budget_left() -> float:
    return float("inf") if not BUDGET["sec"] else BUDGET["sec"] - (time.time() - BUDGET["t0"])


def encoder_cmd(out: Path, fps: int, crf: int = 17, preset: str = "veryfast") -> list[str]:
    return ["ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", str(fps), "-i", "-",
            "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p", "-r", str(fps), "-movflags", "+faststart", str(out)]


def clip_hash(project: Path, tl: dict, k: int) -> str:
    sc = tl["scenes"][k]
    files = [project / sc["file"], ENGINE, project / "captions.json", project / "words.json"]
    if k > 0 and sc.get("transition", {}).get("type", "cut") != "cut":
        files.append(project / tl["scenes"][k - 1]["file"])
    blend = any(blender_bridge.scene_backend(tl, s) == "blender" for s in tl["scenes"][max(0, k - 1):k + 1])
    if blend:  # frame Blender ikut menentukan isi klip
        files.append(blender_bridge.RENDER_PY)
        if (project / "scenes" / "lib").exists():
            files.append(project / "scenes" / "lib")
    import json
    sig = json.dumps({"sc": sc, "prev": tl["scenes"][k - 1] if k else None, "w": tl["width"], "h": tl["height"], "fps": tl["fps"],
                      "cap": tl.get("captionStyle"), "grade": tl.get("grade"), "b": tl.get("backend3d"),
                      "bq": blender_bridge.quality(project) if blend else None}, sort_keys=True)
    return sha_files(files, sig)


def render_clip(page, tl, sc, out_dir: Path, h: str, state: dict, quality: float, logs: list) -> Path:
    fps = tl["fps"]
    f0, f1 = sc["startFrame"], sc["endFrame"]
    cdir = out_dir / "chunks" / sc["id"]
    cdir.mkdir(parents=True, exist_ok=True)
    st = state.setdefault("chunks", {}).setdefault(sc["id"], {})
    if st.get("hash") != h:
        for f in cdir.glob("*.mp4"):
            f.unlink()
        st.clear(); st["hash"] = h; st["done"] = []
    chunks = [(a, min(a + CHUNK, f1)) for a in range(f0, f1, CHUNK)]
    t_start = time.time()
    for ci, (a, b) in enumerate(chunks):
        cf = cdir / f"{ci:04d}.mp4"
        if ci in st["done"] and cf.exists():
            continue
        # cukupkah sisa anggaran untuk potongan ini? (perkiraan dari kecepatan frame sebelumnya + 8 dtk cadangan)
        if BUDGET["per_frame"] is not None and budget_left() < BUDGET["per_frame"] * (b - a) + 8:
            raise BudgetStop()
        proc = subprocess.Popen(encoder_cmd(cf, fps), stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
        tc = time.time()
        try:
            for fi in range(a, b):
                data_url = page.evaluate("([i,q]) => window.__frame(i,q)", [fi, quality])
                proc.stdin.write(base64.b64decode(data_url.split(",", 1)[1]))
                if budget_left() < 4:  # darurat: potongan ini dibuang, potongan sebelumnya aman
                    raise BudgetStop()
        except BudgetStop:
            proc.stdin.close(); proc.wait(); cf.unlink(missing_ok=True)
            raise
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError(f"ffmpeg gagal pada {cf}")
        pf = (time.time() - tc) / max(1, b - a)
        BUDGET["per_frame"] = pf if BUDGET["per_frame"] is None else 0.5 * BUDGET["per_frame"] + 0.5 * pf
        st["done"].append(ci)
        save_json(out_dir / "state.json", state)
        el = time.time() - t_start
        eprint(f"  {sc['id']}: chunk {ci + 1}/{len(chunks)} ({b - f0}/{f1 - f0} frame, {el:.0f}s)")
        errs = [l for l in logs if "error" in l.lower() and "three" not in l.lower() and "404" not in l]
        if errs:
            eprint("  ⚠ log browser:", *errs[-5:], sep="\n    ")
            logs.clear()
    lst = cdir / "list.txt"
    lst.write_text("".join(f"file '{(cdir / f'{i:04d}.mp4').as_posix()}'\n" for i in range(len(chunks))))
    clip = out_dir / "clips" / f"{sc['id']}.mp4"
    clip.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(clip)], check=True)
    return clip


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("--scenes", default="", help="id adegan dipisah koma untuk dipaksa render ulang")
    ap.add_argument("--stills", default="", help="daftar waktu (detik) untuk frame diam")
    ap.add_argument("--res", default=None, help="720p/1080p override")
    ap.add_argument("--overview", action="store_true", help="stills dengan kamera atas (cek tata letak 3D / debug)")
    ap.add_argument("--quality", type=float, default=0.95, help="kualitas JPEG frame antara (0.8–1.0)")
    ap.add_argument("--budget", type=float, default=float(os.environ.get("SA_BUDGET", 0) or 0),
                    help="batas waktu (detik) untuk SATU panggilan; berhenti rapi sebelum habis, jalankan lagi untuk "
                         "melanjutkan (exit code 3). Pakai di lingkungan dengan batas waktu perintah, mis. Claude.ai: --budget 270")
    a = ap.parse_args()
    BUDGET["sec"] = a.budget
    project = Path(a.project).resolve()
    tl = load_json(project / "timeline.json")
    if not tl:
        raise SystemExit("timeline.json belum ada. Jalankan: python timeline.py build <project>")
    width = height = None
    if a.res:
        width, height = frame_size(tl["aspect"], a.res)
    out_dir = project / "render" / (f"{a.res}" if a.res else "main")
    from playwright.sync_api import sync_playwright
    srv, port = start_server(project)
    try:
        with sync_playwright() as pw:
            browser = launch_browser(pw)
            page, info, logs = open_player(browser, port, width, height)
            if width:
                tl = {**tl, "width": width, "height": height}
            if a.stills:
                sdir = project / "render" / "stills"; sdir.mkdir(parents=True, exist_ok=True)
                if a.overview:
                    page.evaluate("() => { window.__overview = {}; }")
                else:  # adegan backend 'blender': render dulu frame yang dibutuhkan di Blender
                    blender_bridge.ensure_for_times(page, project, tl, [float(x) for x in a.stills.split(",") if x.strip()])
                for tt in [float(x) for x in a.stills.split(",") if x.strip()]:
                    r = page.evaluate("t => window.__renderTime(t)", tt)
                    url = page.evaluate("() => (window.__state.out || window.__state.main).toDataURL('image/jpeg', 0.92)")
                    p = sdir / f"{'ov_' if a.overview else ''}t{tt:07.2f}.jpg"
                    p.write_bytes(base64.b64decode(url.split(",", 1)[1]))
                    print(f"still {tt:.2f}s [{r['scene']}/{r['backend']}] → {p}")
                for l in logs:
                    if "error" in l.lower() or "warn" in l.lower():
                        eprint(l)
                return
            state = load_json(out_dir / "state.json", {}) or {}
            force = set(x for x in a.scenes.split(",") if x)
            clips = []
            t0 = time.time()
            for k, sc in enumerate(tl["scenes"]):
                h = clip_hash(project, tl, k)
                clip = out_dir / "clips" / f"{sc['id']}.mp4"
                prev = state.get("clips", {}).get(sc["id"])
                if sc["id"] not in force and prev == h and clip.exists():
                    eprint(f"✓ {sc['id']} tidak berubah (cache)")
                    clips.append(clip); continue
                if sc["id"] in force:
                    state.get("chunks", {}).pop(sc["id"], None)
                eprint(f"▶ render {sc['id']} [{sc['start']:.2f}–{sc['end']:.2f}s]")
                blender_bridge.ensure_for_clip(page, project, tl, k)  # no-op bila bukan backend 'blender'
                try:
                    clip = render_clip(page, tl, sc, out_dir, h, state, a.quality, logs)
                except BudgetStop:
                    save_json(out_dir / "state.json", state)
                    browser.close()
                    total = sum(x["endFrame"] - x["startFrame"] for x in tl["scenes"])
                    done = sum((x["endFrame"] - x["startFrame"]) for x in tl["scenes"] if state.get("clips", {}).get(x["id"]) and (out_dir / "clips" / f"{x['id']}.mp4").exists())
                    done += sum(min(CHUNK * len(c.get("done", [])), 10**9) for sid, c in state.get("chunks", {}).items() if not state.get("clips", {}).get(sid))
                    print(f"BELUM SELESAI (batas waktu {a.budget:.0f} dtk): ±{min(done, total)}/{total} frame tersimpan. "
                          f"Jalankan perintah yang SAMA lagi untuk melanjutkan.", flush=True)
                    sys.exit(3)
                state.setdefault("clips", {})[sc["id"]] = h
                save_json(out_dir / "state.json", state)
                clips.append(clip)
            backends = page.evaluate("() => Object.entries(window.__state.backendUsed || {})")
            browser.close()
        save_json(out_dir / "manifest.json", {"clips": [str(c) for c in clips], "fps": tl["fps"], "width": tl["width"], "height": tl["height"], "backends": dict(backends)})
        print(f"OK render selesai dalam {time.time() - t0:.0f}s → {out_dir / 'clips'} | backend: {dict(backends)}")
    finally:
        srv.shutdown()


if __name__ == "__main__":
    main()
