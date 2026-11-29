#!/usr/bin/env python3
"""Quality control otomatis untuk hasil render.

  python qc.py <project> [--video exports/x_v1.mp4]

Memeriksa (FFprobe/FFmpeg): file valid, codec H.264 + yuv420p, resolusi, fps, durasi video vs audio,
ada stream audio, frame hitam, layar beku > 1.5 dtk (gaya ini menuntut kamera selalu bergerak).
Membuat contact sheet (Pillow): 3 frame per adegan berlabel → render/qc/sheet_XX.jpg untuk dicek AI secara visual.
Hasil: render/qc/qc_report.json. Exit code 1 bila ada ERROR.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ffprobe_json, load_json, media_duration, save_json  # noqa: E402


def grab(video: Path, t: float, w: int) -> "Image.Image":
    from PIL import Image
    import io
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t):.3f}", "-i", str(video), "-frames:v", "1", "-vf", f"scale={w}:-2", "-f", "image2", "-c:v", "png", "-"], check=True, capture_output=True).stdout
    return Image.open(io.BytesIO(raw)).convert("RGB")


def contact_sheets(video: Path, tl: dict, out: Path, thumb_w: int = 240, per_sheet: int = 8) -> list[str]:
    from PIL import Image, ImageDraw, ImageFont
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for s in tl["scenes"]:
        d = s["end"] - s["start"]
        ts = [s["start"] + min(0.15, d * 0.1), s["start"] + d / 2, s["end"] - min(0.15, d * 0.1) - 1 / tl["fps"]]
        rows.append((s, ts, [grab(video, t, thumb_w) for t in ts]))
    try:
        font = ImageFont.truetype(str(Path(__file__).resolve().parent.parent / "assets/fonts/Poppins-Bold.ttf"), 16)
    except Exception:
        font = ImageFont.load_default()
    sheets = []
    for si in range(0, len(rows), per_sheet):
        chunk = rows[si:si + per_sheet]
        th = chunk[0][2][0].height
        W = 110 + thumb_w * 3 + 40
        H = len(chunk) * (th + 12) + 12
        img = Image.new("RGB", (W, H), (24, 24, 28))
        dr = ImageDraw.Draw(img)
        for ri, (s, ts, ims) in enumerate(chunk):
            y = 12 + ri * (th + 12)
            dr.text((10, y + 4), s["id"], fill=(255, 210, 63), font=font)
            dr.text((10, y + 26), f"{s['start']:.1f}-{s['end']:.1f}s", fill=(200, 200, 200), font=font)
            dr.text((10, y + 48), s.get("transition", {}).get("type", ""), fill=(140, 180, 255), font=font)
            for ci, (im, t) in enumerate(zip(ims, ts)):
                x = 110 + ci * (thumb_w + 10)
                img.paste(im, (x, y))
                dr.text((x + 6, y + 4), f"{t:.2f}s", fill=(255, 255, 255), font=font, stroke_width=2, stroke_fill=(0, 0, 0))
        p = out / f"sheet_{si // per_sheet + 1:02d}.jpg"
        img.save(p, quality=88)
        sheets.append(str(p))
    return sheets


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("--video", default=None)
    ap.add_argument("--freeze-sec", type=float, default=1.5)
    a = ap.parse_args()
    project = Path(a.project).resolve()
    tl = load_json(project / "timeline.json")
    video = Path(a.video).resolve() if a.video else None
    if not video:
        latest = project / "exports" / "LATEST.txt"
        if not latest.exists():
            raise SystemExit("Tidak ada video. Beri --video atau jalankan encode.py dulu.")
        video = project / "exports" / latest.read_text().strip()
    issues, info = [], {}
    try:
        pj = ffprobe_json(video)
    except Exception as e:
        print(json.dumps({"ok": False, "error": f"file tidak valid: {e}"})); sys.exit(1)
    vs = [s for s in pj["streams"] if s["codec_type"] == "video"]
    au = [s for s in pj["streams"] if s["codec_type"] == "audio"]
    v = vs[0]
    num, den = (int(x) for x in v["r_frame_rate"].split("/"))
    fps = num / den
    vdur = float(v.get("duration") or pj["format"]["duration"])
    info.update(file=str(video), width=v["width"], height=v["height"], fps=round(fps, 3), codec=v["codec_name"], pix_fmt=v.get("pix_fmt"),
                video_duration=round(vdur, 3), container_duration=round(float(pj["format"]["duration"]), 3), audio_streams=len(au))
    if v["codec_name"] != "h264": issues.append(("ERROR", f"codec {v['codec_name']} (harus h264)"))
    if v.get("pix_fmt") != "yuv420p": issues.append(("WARN", f"pix_fmt {v.get('pix_fmt')}"))
    exp_w, exp_h = tl["width"], tl["height"]
    if (v["width"], v["height"]) != (exp_w, exp_h) and "_720p" not in video.name and "_1080p" not in video.name:
        issues.append(("ERROR", f"resolusi {v['width']}x{v['height']} ≠ {exp_w}x{exp_h}"))
    if abs(fps - tl["fps"]) > 0.01: issues.append(("ERROR", f"fps {fps} ≠ {tl['fps']}"))
    audio = tl.get("audio")
    if audio and (project / audio).exists():
        adur = media_duration(project / audio)
        info["source_audio_duration"] = round(adur, 3)
        if not au: issues.append(("ERROR", "stream audio tidak ada di video"))
        else:
            info["audio_duration_in_video"] = round(float(au[0].get("duration") or 0), 3)
        if abs(vdur - adur) > 1.5 / tl["fps"] + 0.05:
            issues.append(("ERROR", f"durasi video {vdur:.3f}s ≠ audio {adur:.3f}s"))
    # frame hitam & beku
    r = subprocess.run(["ffmpeg", "-v", "info", "-i", str(video), "-vf", f"blackdetect=d=0.25:pix_th=0.06,freezedetect=n=0.0015:d={a.freeze_sec}", "-an", "-f", "null", "-"], capture_output=True, text=True)
    blacks = re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", r.stderr)
    freezes = re.findall(r"freeze_start: ([\d.]+)", r.stderr)
    for s, e in blacks: issues.append(("WARN", f"frame hitam {s}–{e}s"))
    for s in freezes: issues.append(("WARN", f"layar beku ≥{a.freeze_sec}s mulai {float(s):.2f}s — tambahkan gerak kamera/karakter"))
    sheets = contact_sheets(video, tl, project / "render" / "qc")
    ok = not any(lv == "ERROR" for lv, _ in issues)
    rep = {"ok": ok, "info": info, "issues": [{"level": lv, "msg": m} for lv, m in issues], "contact_sheets": sheets,
           "next": "Buka setiap contact sheet dengan Read tool dan periksa: komposisi, karakter terpotong, objek tembus, caption tertutup, adegan cocok dengan narasi."}
    save_json(project / "render" / "qc" / "qc_report.json", rep)
    print(json.dumps(rep, indent=2, ensure_ascii=False))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
