"""Utilitas bersama: path skill, ffmpeg/ffprobe, server statis lokal untuk player, peluncuran Chromium."""
from __future__ import annotations

import functools
import hashlib
import http.server
import json
import os
import shutil
import socketserver
import subprocess
import sys
import threading
from pathlib import Path

# Windows: stdout yang di-pipe memakai cp1252 sehingga karakter seperti "→" membuat print() crash.
# Paksa UTF-8 untuk proses ini dan turunkan ke semua proses anak (subprocess mewarisi os.environ).
os.environ.setdefault("PYTHONUTF8", "1")
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

SKILL_ROOT = Path(__file__).resolve().parent.parent
ENGINE = SKILL_ROOT / "engine"

ASPECTS = {"9:16": (9, 16), "16:9": (16, 9), "1:1": (1, 1)}
RES = {"720p": 720, "1080p": 1080}

# Engine dipilih SEKALI saat instalasi (`sa.py engine set …`) lalu DIKUNCI di file ini. Saat membuat video,
# engine ini TIDAK BOLEH diganti tanpa izin eksplisit user (lihat SKILL.md bagian 2).
ENGINE_LOCK = SKILL_ROOT / ".engine.json"
ENGINE_CHOICES = ("blender", "three", "lite", "2d")


def locked_engine():
    """Engine yang dikunci saat instalasi, atau None bila belum pernah dipilih."""
    try:
        v = json.loads(ENGINE_LOCK.read_text(encoding="utf-8")).get("engine")
        return v if v in ENGINE_CHOICES else None
    except Exception:
        return None


def frame_size(aspect: str = "9:16", resolution: str = "1080p") -> tuple[int, int]:
    """Sisi pendek = 720/1080. 9:16 @1080p → 1080x1920."""
    a, b = ASPECTS[aspect]
    short = RES[resolution]
    if a <= b:
        w, h = short, round(short * b / a)
    else:
        w, h = round(short * a / b), short
    return w - w % 2, h - h % 2


def which(name: str) -> str | None:
    return shutil.which(name)


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, **kw)


def ffprobe_json(path: str | Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        check=True, capture_output=True, text=True,
    ).stdout
    return json.loads(out)


def media_duration(path: str | Path) -> float:
    return float(ffprobe_json(path)["format"]["duration"])


def find_three() -> Path | None:
    """Cari three.module.js: engine/vendor → node_modules skill → node_modules project/cwd."""
    cands = [
        ENGINE / "vendor" / "three.module.js",
        ENGINE / "vendor" / "three.module.min.js",
        SKILL_ROOT / "node_modules" / "three" / "build" / "three.module.js",
        Path.cwd() / "node_modules" / "three" / "build" / "three.module.js",
    ]
    for c in cands:
        if c.exists():
            return c
    return None


def sha_files(paths, extra: str = "") -> str:
    h = hashlib.sha256(extra.encode())
    for p in sorted(str(x) for x in paths):
        pp = Path(p)
        if pp.is_dir():
            for f in sorted(pp.rglob("*")):
                if f.is_file() and f.suffix in (".js", ".json", ".ttf", ".html"):
                    h.update(f.read_bytes())
        elif pp.exists():
            h.update(pp.read_bytes())
    return h.hexdigest()[:16]


class _Handler(http.server.SimpleHTTPRequestHandler):
    routes: dict = {}

    def log_message(self, *a):  # diam
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def guess_type(self, path):
        if str(path).endswith((".js", ".mjs")):
            return "text/javascript"
        return super().guess_type(path)

    def translate_path(self, path):
        path = path.split("?", 1)[0].split("#", 1)[0]
        from urllib.parse import unquote
        path = unquote(path)
        if path.startswith("/vendor/"):
            t = find_three()
            if not t:
                return "/nonexistent-three"
            name = Path(path).name
            if name.startswith("three.module"):
                return str(t)
            cand = t.parent / name  # mis. three.core.js (three r169+)
            return str(cand) if cand.exists() else "/nonexistent-three"
        for prefix, root in self.routes.items():
            if path.startswith(prefix):
                rel = path[len(prefix):].lstrip("/")
                full = (Path(root) / rel).resolve()
                if not str(full).startswith(str(Path(root).resolve())):
                    return "/nonexistent"
                return str(full)
        return "/nonexistent"


def start_server(project_dir: Path) -> tuple[socketserver.TCPServer, int]:
    handler = type("H", (_Handler,), {"routes": {"/skill/": str(SKILL_ROOT), "/project/": str(project_dir)}})

    class TS(socketserver.ThreadingMixIn, http.server.HTTPServer):
        daemon_threads = True
        allow_reuse_address = True

    srv = TS(("127.0.0.1", 0), handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, port


CHROME_ARGS = [
    "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist",
    "--disable-web-security", "--autoplay-policy=no-user-gesture-required",
    "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
]


def launch_browser(pw):
    """Coba Chromium bawaan Playwright, lalu Chrome/Chromium/Edge sistem."""
    errors = []
    try:
        return pw.chromium.launch(args=CHROME_ARGS)
    except Exception as e:  # noqa
        errors.append(f"playwright-chromium: {str(e)[:120]}")
    cands = [os.environ.get("CHROME_PATH"), shutil.which("google-chrome"), shutil.which("chromium"),
             shutil.which("chromium-browser"), shutil.which("chrome"), shutil.which("msedge"),
             r"C:\Program Files\Google\Chrome\Application\chrome.exe",
             r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
             "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
    for c in cands:
        if c and Path(c).exists():
            try:
                return pw.chromium.launch(executable_path=c, args=CHROME_ARGS)
            except Exception as e:  # noqa
                errors.append(f"{c}: {str(e)[:120]}")
    for ch in ("chrome", "msedge"):
        try:
            return pw.chromium.launch(channel=ch, args=CHROME_ARGS)
        except Exception as e:  # noqa
            errors.append(f"channel {ch}: {str(e)[:80]}")
    raise RuntimeError("Tidak bisa meluncurkan Chromium. Jalankan: python -m playwright install chromium\n" + "\n".join(errors))


def open_player(browser, port: int, width: int | None = None, height: int | None = None):
    page = browser.new_page(viewport={"width": 540, "height": 960})
    logs = []
    page.on("console", lambda m: logs.append(f"[{m.type}] {m.text}"))
    page.on("pageerror", lambda e: logs.append(f"[pageerror] {e}"))
    page.goto(f"http://127.0.0.1:{port}/skill/engine/player.html?project=/project/")
    page.wait_for_function("window.__ready === true", timeout=30000)
    info = page.evaluate("o => window.__init(o)", {"skillBase": "/skill/", **({"width": width, "height": height} if width else {})})
    return page, info, logs


def load_json(p: Path, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def save_json(p: Path, data) -> None:
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def eprint(*a, **kw):
    print(*a, file=sys.stderr, flush=True, **kw)
