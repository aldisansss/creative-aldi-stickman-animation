#!/usr/bin/env python3
"""Buat folder project baru + siapkan audio, transkrip, caption.

  python new_project.py <nama> --audio narasi.mp3 [--transcript t.json | --script naskah.txt]
                       [--aspect 9:16] [--res 1080p] [--fps 30] [--root ./stickman_projects]

Struktur:
  <root>/<nama>/
    audio/          suara narasi (asli, tidak diubah)
    references/     video/gambar referensi visual dari user
    scenes/         kode animasi per adegan (sXX.js)
    storyboard.json rencana adegan (diisi AI) → timeline.json (dibuat timeline.py build)
    words.json, sentences.json, captions.json
    render/         klip per adegan, chunk, state resume, stills, qc
    exports/        MP4 final berversi (_v1, _v2, ...)
    NOTES.md        catatan konsep & riwayat revisi
"""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import SKILL_ROOT, find_three, save_json  # noqa: E402


def default_backend() -> str:
    """Claude.ai chat → lite. Lainnya → blender bila `check --test` membuktikan Blender Eevee mumpuni di komputer ini,
    lalu three bila three.js terpasang, selain itu lite (AI wajib mencoba instal dulu, lihat SKILL.md)."""
    from common import locked_engine
    locked = locked_engine()
    if locked:  # engine dikunci saat instalasi → selalu dipakai, tidak dipilih ulang
        return locked
    if Path("/mnt/user-data").exists() or Path("/mnt/skills").exists():
        return "lite"
    probe = SKILL_ROOT / ".blender_probe.json"
    try:
        import json
        if probe.exists() and json.loads(probe.read_text(encoding="utf-8")).get("verified"):
            import blender_bridge
            if blender_bridge.find_blender():
                return "blender"
    except Exception:
        pass
    return "three" if find_three() else "lite"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("name")
    ap.add_argument("--audio", required=False)
    ap.add_argument("--transcript")
    ap.add_argument("--script")
    ap.add_argument("--aspect", default="9:16", choices=["9:16", "16:9", "1:1"])
    ap.add_argument("--res", default="1080p", choices=["720p", "1080p"])
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--root", default="stickman_projects")
    ap.add_argument("--backend", choices=["blender", "three", "lite"], default=None, help="override pilihan engine 3D")
    a = ap.parse_args()
    proj = Path(a.root).resolve() / a.name
    for d in ("audio", "references", "scenes", "render", "exports"):
        (proj / d).mkdir(parents=True, exist_ok=True)
    audio_rel = None
    if a.audio:
        src = Path(a.audio)
        dst = proj / "audio" / ("narration" + src.suffix.lower())
        shutil.copy2(src, dst)
        audio_rel = f"audio/{dst.name}"
    if a.script:
        shutil.copy2(a.script, proj / "script.txt")
    if a.transcript:
        shutil.copy2(a.transcript, proj / "transcript.json")
        subprocess.run([sys.executable, str(HERE / "timeline.py"), "words", str(proj), "--transcript", str(proj / "transcript.json")], check=True)
        timing = "transcript"
    elif a.script and audio_rel:
        subprocess.run([sys.executable, str(HERE / "audio_align.py"), str(proj), "--audio", audio_rel, "--script", str(proj / "script.txt")], check=True)
        timing = "estimated"
    else:
        timing = "none"
    if timing != "none":
        subprocess.run([sys.executable, str(HERE / "timeline.py"), "captions", str(proj)], check=True)
    sb = proj / "storyboard.json"
    if not sb.exists():
        save_json(sb, {
            "title": a.name, "fps": a.fps, "aspect": a.aspect, "resolution": a.res, "audio": audio_rel,
            "timingSource": timing, "backend3d": (a.backend or default_backend()) if (a.backend or default_backend()) != "2d" else "lite",
            "mode": "2d" if (a.backend or default_backend()) == "2d" else "3d",
            "defaultTransition": {"type": "whip", "dur": 0.35, "dir": "left"},
            "captionStyle": {}, "grade": {"vignette": 0.22},
            "scenes": [{"id": "s01", "startWord": 0, "notes": "HOOK"}],
        })
    tpl = SKILL_ROOT / "templates" / "project" / "scenes" / "example_3d.js"
    if tpl.exists() and not any((proj / "scenes").iterdir()):
        shutil.copy2(tpl, proj / "scenes" / "_example_3d.js")
        shutil.copy2(SKILL_ROOT / "templates" / "project" / "scenes" / "example_2d.js", proj / "scenes" / "_example_2d.js")
    notes = proj / "NOTES.md"
    if not notes.exists():
        notes.write_text(f"# {a.name}\n\n## Konsep\n\n## Pembagian adegan\n\n## Riwayat revisi\n- v1: dibuat\n", encoding="utf-8")
    print(f"OK project: {proj}\n  timing: {timing}\n  lanjut: isi storyboard.json + scenes/*.js lalu `python {HERE / 'make_video.py'} {proj}`")


if __name__ == "__main__":
    main()
