#!/usr/bin/env python3
"""Tampilkan / kunci engine render. Engine dipilih HANYA saat instalasi; saat membuat video DILARANG diganti
tanpa izin eksplisit user.

  python sa.py engine                       tampilkan engine terkunci
  python sa.py engine set blender           kunci engine (blender | three | lite | 2d) — hanya saat instalasi
                                            atau bila user sendiri meminta mengganti engine
"""
import argparse
import datetime
import json
import sys

from common import ENGINE_CHOICES, ENGINE_LOCK, locked_engine


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", nargs="?", choices=["show", "set"], default="show")
    ap.add_argument("engine", nargs="?", choices=ENGINE_CHOICES)
    ap.add_argument("--reason", default="")
    a = ap.parse_args()
    if a.action == "set":
        if not a.engine:
            sys.exit("pakai: sa.py engine set blender|three|lite|2d")
        prev = locked_engine()
        ENGINE_LOCK.write_text(json.dumps({
            "engine": a.engine, "previous": prev, "reason": a.reason,
            "locked_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "rule": "Dipilih saat instalasi. Saat membuat video DILARANG diganti tanpa izin eksplisit user.",
        }, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"OK engine dikunci: {a.engine}" + (f" (sebelumnya: {prev})" if prev else ""))
        return
    e = locked_engine()
    if e:
        print(json.dumps({"engine": e, "locked": True,
                          "rule": "Pakai engine ini. Jangan ganti tanpa izin eksplisit user; bila bermasalah, perbaiki di engine yang sama lalu tanya user."},
                         indent=2, ensure_ascii=False))
    else:
        print(json.dumps({"engine": None, "locked": False,
                          "next": "Belum diinstal/dipilih: jalankan `sa.py check --test`, pilih engine sesuai SKILL.md 2b, lalu `sa.py engine set <engine>`."},
                         indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
