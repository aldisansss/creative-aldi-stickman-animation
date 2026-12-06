#!/usr/bin/env python3
"""Creative Aldi Stickman Animation — satu pintu untuk semua perintah.

  python sa.py engine [set blender|three|lite|2d]  tampilkan / KUNCI engine (pilih HANYA saat instalasi)
  python sa.py check [--test]                     cek lingkungan (+ uji render nyata; tidak mengubah engine terkunci)
  python sa.py blender [--test]                   deteksi Blender + uji render Eevee (kelayakan mode semi-realistis)
  python sa.py selftest [--three]                 uji fondasi teknis lengkap (termasuk uji layer)
  python sa.py layertest [--three] [--keep DIR]    uji akurasi layer/occlusion (lantai, dinding, karakter, silinder)
  python sa.py layercompare [--n 40 --seed 5] [--keep DIR]  uji layer SELURUH layar Lite3D vs Three.js
  python sa.py layerfuzz [--n 60 --seed 1] [--three] [--keep DIR]   uji ACAK layer (raycast) berbagai kondisi
  python sa.py sharptest [--three] [--keep DIR]    uji KETAJAMAN (anti-buram) close-up karakter/poster/dinding
  python sa.py gaittest                           uji FISIKA jalan/lari (telapak menapak, tidak meluncur)
  python sa.py holdtest                           uji tangan MEMEGANG/MERAIH (IK), papan karakter, kepala & rambut
  python sa.py perftest [--three]                  uji KECEPATAN render adegan berat (cegah perlambatan drastis)
  python sa.py new <nama> --audio a.mp3 [--transcript t.json | --script naskah.txt] [--aspect 9:16 --res 1080p --fps 30 --root DIR]
  python sa.py words <project> --transcript t.json
  python sa.py align <project> --audio audio/narration.mp3 --script script.txt
  python sa.py captions <project> [--max-words 2]
  python sa.py show <project> [--from 0 --to 20]   tabel kata+waktu untuk memilih titik potong adegan
  python sa.py build <project>                    storyboard.json → timeline.json
  python sa.py stills <project> 1.2,4,9.5 [--overview] [--res 720p]
  python sa.py render <project> [--scenes s02,s04] [--res 720p]
  python sa.py encode <project> [--name judul] [--res 720p]
  python sa.py qc <project> [--video file.mp4]
  python sa.py make <project> [--res 720p] [--scenes s03] [--name judul]   pipeline lengkap
  python sa.py preview <project>                  server pratinjau interaktif di browser

Otomatis memakai venv milik skill (<skill>/.venv) bila ada.
"""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent


def venv_python():
    for c in (SKILL / ".venv" / "bin" / "python", SKILL / ".venv" / "Scripts" / "python.exe"):
        if c.exists():
            return c
    return None


def main():
    vp = venv_python()
    if vp and Path(sys.executable).resolve() != vp.resolve() and not os.environ.get("SA_NO_VENV"):
        os.environ["SA_NO_VENV"] = "1"
        sys.exit(subprocess.call([str(vp), __file__, *sys.argv[1:]]))
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__); return
    cmd, rest = sys.argv[1], sys.argv[2:]
    py = sys.executable
    table = {
        "check": ["check_env.py"], "engine": ["engine_lock.py"], "new": ["new_project.py"], "words": ["timeline.py", "words"],
        "captions": ["timeline.py", "captions"], "show": ["timeline.py", "show"], "build": ["timeline.py", "build"],
        "align": ["audio_align.py"], "blender": ["blender_bridge.py"], "render": ["render.py"], "encode": ["encode.py"], "qc": ["qc.py"], "make": ["make_video.py"],
    }
    if cmd == "selftest":
        sys.exit(subprocess.call([py, str(SKILL / "tests" / "selftest.py"), *rest]))
    if cmd == "holdtest":
        sys.exit(subprocess.call([py, str(SKILL / "tests" / "holdtest.py"), *rest]))
    if cmd == "gaittest":
        sys.exit(subprocess.call([py, str(SKILL / "tests" / "gaittest.py"), *rest]))
    if cmd == "perftest":
        sys.exit(subprocess.call([py, str(SKILL / "tests" / "perftest.py"), *rest]))
    if cmd == "sharptest":
        sys.exit(subprocess.call([py, str(SKILL / "tests" / "sharptest.py"), *rest]))
    if cmd == "layercompare":
        sys.exit(subprocess.call([py, str(SKILL / "tests" / "layercompare.py"), *rest]))
    if cmd == "layerfuzz":
        sys.exit(subprocess.call([py, str(SKILL / "tests" / "layerfuzz.py"), *rest]))
    if cmd == "layertest":
        sys.exit(subprocess.call([py, str(SKILL / "tests" / "layertest.py"), *rest]))
    if cmd == "stills":
        if len(rest) < 2:
            sys.exit("pakai: sa.py stills <project> 1.0,2.5 [--overview]")
        sys.exit(subprocess.call([py, str(HERE / "render.py"), rest[0], "--stills", rest[1], *rest[2:]]))
    if cmd == "preview":
        sys.path.insert(0, str(HERE))
        from common import start_server
        srv, port = start_server(Path(rest[0]).resolve())
        print(f"Buka: http://127.0.0.1:{port}/skill/engine/player.html?project=/project/&preview=1  (Ctrl+C untuk berhenti; Spasi = play/pause)")
        try:
            import time
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            srv.shutdown()
        return
    if cmd not in table:
        sys.exit(f"perintah tidak dikenal: {cmd}\n{__doc__}")
    script, *pre = table[cmd]
    sys.exit(subprocess.call([py, str(HERE / script), *pre, *rest]))


if __name__ == "__main__":
    main()
