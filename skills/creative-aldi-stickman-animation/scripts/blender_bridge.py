#!/usr/bin/env python3
"""Jembatan Chromium ↔ Blender (Python bpy + Eevee) untuk backend3d "blender".

Alur untuk satu adegan 3D:
  1. Adegan dijalankan di Chromium (runtime.js, mode ekspor) → data statis + data per frame (engine/3d/blender_export.js)
  2. Gambar kanvas (tekstur, papan karakter, sprite, langit) ditulis sebagai PNG ke folder kerja
  3. Blender dijalankan di latar belakang:  blender -b --factory-startup -P scripts/blender_render.py -- dump.json
     → render/blender/<WxH>/<adegan>/f<frame>.jpg (lapisan 3D semi-realistis, Eevee)
  4. render.py lalu memakai frame itu seperti backend lain (overlay, transisi, grading, caption tetap di Chromium)

Frame yang sudah ada tidak dirender ulang (resume). Bila adegan/engine berubah (hash), folder adegan dikosongkan.

Juga dipakai check_env.py:  find_blender(), probe_blender(test=True), hardware_info()
"""
from __future__ import annotations

import base64
import glob
import json
import math
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ENGINE, SKILL_ROOT, eprint, load_json, save_json, sha_files  # noqa: E402

HERE = Path(__file__).resolve().parent
RENDER_PY = HERE / "blender_render.py"
MIN_VERSION = (4, 2)        # Eevee Next
MAX_SEC_PER_FRAME = 6.0     # uji 720p kualitas normal; lebih lambat = komputer kurang mumpuni → Three.js


# ------------------------------------------------------------------ deteksi
def find_blender() -> str | None:
    """Cari blender: BLENDER_PATH → PATH → lokasi instal umum (Windows/macOS/Linux). Versi terbaru dipilih."""
    env = os.environ.get("BLENDER_PATH")
    if env and Path(env).exists():
        return env
    w = shutil.which("blender")
    if w:
        return w
    cands: list[str] = []
    sysname = platform.system()
    if sysname == "Windows":
        for root in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
            cands += glob.glob(os.path.join(root, "Blender Foundation", "Blender*", "blender.exe"))
        cands += glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Blender Foundation", "Blender*", "blender.exe"))
        cands += glob.glob(r"C:\Program Files (x86)\Steam\steamapps\common\Blender\blender.exe")
    elif sysname == "Darwin":
        cands += ["/Applications/Blender.app/Contents/MacOS/Blender", str(Path.home() / "Applications/Blender.app/Contents/MacOS/Blender")]
    else:
        cands += ["/usr/bin/blender", "/usr/local/bin/blender", "/snap/bin/blender", "/var/lib/flatpak/exports/bin/org.blender.Blender"]
        cands += glob.glob(str(Path.home() / "blender*" / "blender")) + glob.glob("/opt/blender*/blender")

    def key(p):
        m = re.search(r"(\d+)\.(\d+)", p)
        return (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    cands = [c for c in cands if c and Path(c).exists()]
    return sorted(cands, key=key)[-1] if cands else None


def blender_version(path: str) -> tuple[int, int] | None:
    try:
        out = subprocess.run([path, "-b", "--factory-startup", "--version"], capture_output=True, text=True, timeout=60).stdout
        m = re.search(r"Blender (\d+)\.(\d+)", out)
        return (int(m.group(1)), int(m.group(2))) if m else None
    except Exception:
        return None


def hardware_info() -> dict:
    """GPU & RAM (tanpa dependensi tambahan). Dipakai untuk menilai apakah layak memasang Blender."""
    info: dict = {"gpus": [], "ram_gb": None}
    try:
        if shutil.which("nvidia-smi"):
            out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=20).stdout
            for line in out.strip().splitlines():
                n, mem = [x.strip() for x in line.split(",")[:2]]
                info["gpus"].append({"name": n, "vram_gb": round(float(mem) / 1024, 1)})
        sysname = platform.system()
        if sysname == "Windows":
            ps = ("Get-CimInstance Win32_VideoController | Select-Object Name | ConvertTo-Json -Compress; "
                  "(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory")
            out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=30).stdout.strip().splitlines()
            if out:
                js = json.loads(out[0]); js = js if isinstance(js, list) else [js]
                names = {g["name"] for g in info["gpus"]}
                info["gpus"] += [{"name": g["Name"]} for g in js if g.get("Name") and g["Name"] not in names]
                info["ram_gb"] = round(int(out[-1]) / 2**30, 1)
        elif sysname == "Darwin":
            out = subprocess.run(["system_profiler", "SPDisplaysDataType"], capture_output=True, text=True, timeout=30).stdout
            info["gpus"] += [{"name": m.strip()} for m in re.findall(r"Chipset Model:(.*)", out)]
            mem = subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout.strip()
            info["ram_gb"] = round(int(mem) / 2**30, 1) if mem else None
        else:
            if shutil.which("lspci"):
                out = subprocess.run(["lspci"], capture_output=True, text=True).stdout
                info["gpus"] += [{"name": l.split(":", 2)[-1].strip()} for l in out.splitlines() if re.search(r"VGA|3D|Display", l)]
            m = re.search(r"MemTotal:\s+(\d+)", Path("/proc/meminfo").read_text()) if Path("/proc/meminfo").exists() else None
            info["ram_gb"] = round(int(m.group(1)) / 2**20, 1) if m else None
    except Exception as e:  # noqa
        info["error"] = str(e)[:200]
    soft = re.compile(r"basic render|llvmpipe|swiftshader|software|virtual|vmware|virtualbox|parallels", re.I)
    real = [g for g in info["gpus"] if not soft.search(g["name"])]
    info["hardware_ok"] = bool(real) and (info["ram_gb"] is None or info["ram_gb"] >= 8)
    return info


BENCH = r'''
import bpy, time, math, json
for o in list(bpy.data.objects): bpy.data.objects.remove(o, do_unlink=True)
sc = bpy.context.scene
eng = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
sc.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in eng else "BLENDER_EEVEE"
sc.render.resolution_x, sc.render.resolution_y = 720, 1280
sc.eevee.taa_render_samples = 32
for k in ("use_raytracing", "use_shadows", "use_fast_gi"):
    if hasattr(sc.eevee, k): setattr(sc.eevee, k, True)
bpy.ops.mesh.primitive_plane_add(size=20)
for i in range(30):
    bpy.ops.mesh.primitive_cube_add(size=0.6, location=(math.sin(i) * 4, math.cos(i * 1.3) * 4, 0.3))
bpy.ops.mesh.primitive_uv_sphere_add(radius=1, location=(0, 0, 1))
bpy.ops.object.light_add(type="SUN"); bpy.context.object.rotation_euler = (0.7, 0.2, 0.5)
bpy.ops.object.light_add(type="POINT", location=(1, -2, 2)); bpy.context.object.data.energy = 300
bpy.ops.object.camera_add(location=(0, -8, 3), rotation=(math.radians(75), 0, 0)); sc.camera = bpy.context.object
sc.camera.data.dof.use_dof = True; sc.camera.data.dof.focus_distance = 8
sc.render.image_settings.file_format = "JPEG"
sc.render.filepath = OUT
times = []
for f in range(3):
    t = time.time(); bpy.ops.render.render(write_still=True); times.append(time.time() - t)
gpu = None
try:
    import gpu as _g; gpu = _g.platform.renderer_get() + " | " + _g.platform.backend_type_get()
except Exception as e: gpu = "?"
print("BENCH_JSON " + json.dumps({"times": times, "gpu": gpu}))
'''


def probe_blender(test: bool = False) -> dict:
    """{path, version, ok_version, tested, ok, sec_per_frame, gpu, reason}"""
    path = find_blender()
    rep: dict = {"path": path, "version": None, "ok": False}
    if not path:
        rep["reason"] = "Blender tidak ditemukan"
        return rep
    v = blender_version(path)
    rep["version"] = ".".join(map(str, v)) if v else None
    if not v or v < MIN_VERSION:
        rep["reason"] = f"Blender {rep['version']} terlalu lama (butuh ≥ {'.'.join(map(str, MIN_VERSION))} untuk Eevee Next)"
        return rep
    if not test:
        rep["reason"] = "belum diuji (jalankan check --test)"
        return rep
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "bench.jpg"
        code = f"OUT = {str(out)!r}\n" + BENCH
        try:
            r = subprocess.run([path, "-b", "--factory-startup", "--python-expr", code], capture_output=True, text=True, timeout=600)
            m = re.search(r"BENCH_JSON (.*)", r.stdout)
            if not m or not out.exists():
                rep["reason"] = "uji render Eevee gagal: " + (r.stdout[-300:] + r.stderr[-300:]).strip().replace("\n", " | ")
                return rep
            js = json.loads(m.group(1))
        except subprocess.TimeoutExpired:
            rep["reason"] = "uji render Eevee > 10 menit (terlalu lambat)"
            return rep
    rep["tested"] = True
    rep["gpu"] = js.get("gpu")
    spf = min(js["times"][1:]) if len(js["times"]) > 1 else js["times"][0]
    rep["sec_per_frame_720p"] = round(spf, 2)
    soft = re.search(r"llvmpipe|swiftshader|basic render|software", str(rep["gpu"]), re.I)
    if soft:
        rep["reason"] = f"Eevee berjalan di GPU software ({rep['gpu']}) → terlalu lambat"
    elif spf > MAX_SEC_PER_FRAME:
        rep["reason"] = f"render {spf:.1f} dtk/frame (720p) > batas {MAX_SEC_PER_FRAME} → komputer kurang mumpuni"
    else:
        rep["ok"] = True
        rep["reason"] = f"OK ({spf:.2f} dtk/frame 720p uji)"
    return rep


# ------------------------------------------------------------------ render frame adegan
def scene_backend(tl: dict, sc: dict) -> str:
    if sc.get("backend") or tl.get("backend3d"):
        return sc.get("backend") or tl.get("backend3d")
    from common import locked_engine
    e = locked_engine()
    return e if e and e != "2d" else "lite"


def quality(project: Path) -> str:
    q = os.environ.get("SA_BLENDER_QUALITY")
    if q:
        return q
    sb = load_json(project / "storyboard.json", {}) or {}
    return (sb.get("blender") or {}).get("quality", "normal")


def frame_dir(project: Path, tl: dict, sc: dict) -> Path:
    return project / "render" / "blender" / f"{tl['width']}x{tl['height']}" / sc["id"]


def scene_hash(project: Path, tl: dict, sc: dict, q: str) -> str:
    files = [project / sc["file"], ENGINE, RENDER_PY]
    lib = project / "scenes" / "lib"
    if lib.exists():
        files.append(lib)
    sig = json.dumps({"start": sc["start"], "w": tl["width"], "h": tl["height"], "fps": tl["fps"], "q": q,
                      "blender": (load_json(project / "storyboard.json", {}) or {}).get("blender")}, sort_keys=True)
    return sha_files(files, sig)


def _write(dirp: Path, images: dict) -> None:
    for k, url in images.items():
        (dirp / f"{k}.png").write_bytes(base64.b64decode(url.split(",", 1)[1]))


def _short_dir(d: Path) -> Path:
    """Windows: Blender gagal membuka/menulis file bila path > 260 karakter (mis. project di folder bertingkat dalam).
    Bila path folder frame panjang, kerja & render Blender dilakukan di folder temp pendek, lalu JPG dipindah ke d."""
    if os.name == "nt" and len(str(d)) > 120:
        import hashlib
        import tempfile
        sd = Path(tempfile.gettempdir()) / "sa_bl" / hashlib.md5(str(d).encode("utf-8")).hexdigest()[:10]
        sd.mkdir(parents=True, exist_ok=True)
        return sd
    return d


def ensure_frames(page, project: Path, tl: dict, sc: dict, frames, label: str = "") -> int:
    """Pastikan frame Blender (global) untuk adegan sc tersedia. Return jumlah frame yang dirender."""
    blender = find_blender()
    if not blender:
        raise SystemExit("backend3d 'blender' dipilih tetapi Blender tidak ditemukan. Instal dari https://www.blender.org/download/ "
                         "atau set BLENDER_PATH, lalu jalankan sa.py check --test. JANGAN mengganti engine tanpa izin user.")
    q = quality(project)
    d = frame_dir(project, tl, sc)
    d.mkdir(parents=True, exist_ok=True)
    h = scene_hash(project, tl, sc, q)
    meta = load_json(d / "blender.json", {}) or {}
    if meta.get("hash") != h:
        for f in d.glob("f*.jpg"):
            f.unlink()
        meta = {"hash": h}
        save_json(d / "blender.json", meta)
    if meta.get("mode2d"):
        return 0
    need = sorted({int(f) for f in frames if not (d / f"f{int(f):06d}.jpg").exists()})
    if not need:
        return 0
    wd = _short_dir(d)  # == d kecuali path Windows terlalu panjang
    work = wd / "_work"
    if work.exists():
        shutil.rmtree(work, ignore_errors=True)
    img = work / "img"
    img.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    try:
        st = page.evaluate("id => window.__blenderOpen(id)", sc["id"])
    except Exception as e:
        if "bukan adegan 3D" in str(e):
            meta["mode2d"] = True; save_json(d / "blender.json", meta)
            return 0
        raise
    _write(img, st.pop("images", {}))
    dump_frames = []
    for k, gi in enumerate(need):
        fr = page.evaluate("i => window.__blenderFrame(i)", gi)
        _write(img, fr.pop("images", {}))
        fr["gi"] = gi
        dump_frames.append(fr)
        if (k + 1) % 30 == 0:
            eprint(f"  [blender] {sc['id']}{label}: ekspor {k + 1}/{len(need)} frame ({time.time() - t0:.0f}s)")
    gopts = {k: v for k, v in ((load_json(project / "storyboard.json", {}) or {}).get("blender") or {}).items() if k != "quality"}
    dump = {"width": tl["width"], "height": tl["height"], "fps": tl["fps"], "quality": q, "outDir": str(wd), "imgDir": "img", "globalOpts": gopts,
            "static": st, "frames": dump_frames}
    (work / "dump.json").write_text(json.dumps(dump), encoding="utf-8")
    eprint(f"  [blender] {sc['id']}{label}: ekspor {len(need)} frame selesai ({time.time() - t0:.0f}s) → render Eevee [{q}]")
    rpy = RENDER_PY
    if os.name == "nt" and len(str(rpy)) > 200:  # skill terpasang di folder bertingkat dalam → Blender gagal membuka skrip
        rpy = work / "blender_render.py"
        shutil.copyfile(RENDER_PY, rpy)
    cmd = [blender, "-b", "--factory-startup", "-noaudio", "-P", str(rpy), "--", str(work / "dump.json")]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    tail: list[str] = []
    t1 = time.time()
    for line in proc.stdout:
        tail = (tail + [line.rstrip()])[-40:]
        m = re.match(r"BLENDER_FRAME (\d+)/(\d+)", line)
        if m:
            i, n = int(m.group(1)), int(m.group(2))
            if i == 1 or i % 15 == 0 or i == n:
                el = time.time() - t1
                eprint(f"  [blender] {sc['id']}{label}: frame {i}/{n} ({el:.0f}s, ±{el / i:.2f} dtk/frame)")
        elif "[blender]" in line or "Error" in line or "Traceback" in line:
            eprint("  " + line.rstrip())
    rc = proc.wait()
    if wd != d:  # pindahkan frame selesai dari folder temp pendek ke folder project
        for f in wd.glob("f*.jpg"):
            if not f.name.endswith(".tmp.jpg"):
                shutil.move(str(f), str(d / f.name))
    if rc != 0:
        raise RuntimeError("Blender gagal merender adegan %s:\n%s" % (sc["id"], "\n".join(tail)))
    missing = [gi for gi in need if not (d / f"f{gi:06d}.jpg").exists()]
    if missing:
        raise RuntimeError(f"Blender selesai tetapi {len(missing)} frame tidak ada (mis. {missing[:3]}). Log:\n" + "\n".join(tail))
    if not os.environ.get("SA_BLENDER_KEEP"):
        if wd != d:
            shutil.rmtree(wd, ignore_errors=True)
        shutil.rmtree(work, ignore_errors=True)  # PNG antara bisa besar; hasil JPG tetap disimpan (SA_BLENDER_KEEP=1 menyimpannya)
    return len(need)


def clip_frames(tl: dict, k: int) -> list[int]:
    """Frame global yang dibutuhkan klip adegan k dari adegan k sendiri + transisi masuk adegan berikutnya."""
    sc = tl["scenes"][k]
    fr = list(range(sc["startFrame"], sc["endFrame"]))
    if k + 1 < len(tl["scenes"]):
        tr = tl["scenes"][k + 1].get("transition") or {"type": "cut"}
        if tr.get("type", "cut") != "cut":
            n = math.ceil(float(tr.get("dur", 0.4)) * tl["fps"]) + 1
            fr += list(range(sc["endFrame"], sc["endFrame"] + n))
    return fr


def ensure_for_clip(page, project: Path, tl: dict, k: int) -> None:
    sc = tl["scenes"][k]
    if scene_backend(tl, sc) == "blender" and sc.get("mode", "3d") == "3d":
        ensure_frames(page, project, tl, sc, clip_frames(tl, k))
    # transisi masuk klip ini juga butuh frame adegan sebelumnya
    tr = sc.get("transition") or {"type": "cut"}
    if k > 0 and tr.get("type", "cut") != "cut":
        pv = tl["scenes"][k - 1]
        if scene_backend(tl, pv) == "blender" and pv.get("mode", "3d") == "3d":
            n = math.ceil(float(tr.get("dur", 0.4)) * tl["fps"]) + 1
            ensure_frames(page, project, tl, pv, range(sc["startFrame"], sc["startFrame"] + n), label=" (transisi)")


def ensure_for_times(page, project: Path, tl: dict, times: list[float]) -> None:
    for t in times:
        gi = round(t * tl["fps"])
        sc_list = tl["scenes"]
        i = next((j for j, s in enumerate(sc_list) if s["start"] <= t < s["end"]), len(sc_list) - 1 if t >= sc_list[-1]["start"] else 0)
        sc = sc_list[i]
        if scene_backend(tl, sc) == "blender" and sc.get("mode", "3d") == "3d":
            ensure_frames(page, project, tl, sc, [gi])
        tr = sc.get("transition") or {"type": "cut"}
        if i > 0 and tr.get("type", "cut") != "cut" and t - sc["start"] < float(tr.get("dur", 0.4)):
            pv = sc_list[i - 1]
            if scene_backend(tl, pv) == "blender" and pv.get("mode", "3d") == "3d":
                ensure_frames(page, project, tl, pv, [gi])


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Deteksi & uji Blender untuk backend3d 'blender'")
    ap.add_argument("--test", action="store_true", help="jalankan uji render Eevee nyata")
    a = ap.parse_args()
    print(json.dumps({"blender": probe_blender(a.test), "hardware": hardware_info()}, indent=2, ensure_ascii=False))
