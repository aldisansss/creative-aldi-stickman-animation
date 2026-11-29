# Instruksi Instalasi untuk AI (Claude)

Ikuti file ini bila user memberi link repo ini dan meminta skill diinstal
(mis. "instal skill dari https://github.com/<user>/creative-aldi-stickman-animation").

## Aturan
- **Minta persetujuan user** sebelum menginstal apa pun. Sebutkan apa saja yang akan diinstal dan dari mana.
- Instal **hanya dari sumber resmi**: PyPI (pypi.org), installer resmi Playwright, registry npm resmi (registry.npmjs.org),
  ffmpeg.org / winget `Gyan.FFmpeg` (build yang ditautkan ffmpeg.org) / Homebrew / apt, nodejs.org / winget `OpenJS.NodeJS.LTS`.
  Jangan memakai mirror tidak resmi, skrip pihak ketiga, atau file unduhan acak.
- Utamakan instalasi di dalam folder skill (venv `.venv` & `node_modules` milik skill) agar konfigurasi sistem tidak terganggu.
- Jangan menyatakan sebuah mode (3D Three.js / 3D Lite / 2D) berfungsi sebelum self-test-nya lulus.

## A. Claude Code (komputer user)
1. Clone repo:
   ```bash
   git clone <link-repo> creative-aldi-stickman-animation && cd creative-aldi-stickman-animation
   ```
2. Cek prasyarat: `python --version` (≥3.9), `ffmpeg -version`, `node -v`, `npm -v`.
3. Sampaikan rencana ke user lalu tunggu persetujuan:
   - skill disalin ke `~/.claude/skills/creative-aldi-stickman-animation/` (atau `.claude/skills/` project dengan `--scope project`)
   - venv + `playwright pillow numpy` dari PyPI · Chromium via `python -m playwright install chromium`
   - `three` dari registry npm (bila Node.js ada) → disalin ke `engine/vendor/`
   - bila FFmpeg/Node.js belum ada: instal via package manager resmi OS (perlu `--system-deps`, kadang butuh admin)
4. Setelah disetujui:
   ```bash
   python install.py --yes                 # tambah --system-deps bila user setuju FFmpeg/Node.js diinstal otomatis
   ```
5. Laporkan hasil: lokasi skill, status self-test per mode, status three.js, dan lokasi `dist/creative-aldi-stickman-animation.zip`.
6. Beri tahu user: buka sesi baru Claude Code lalu ketik **Mulai**. Untuk Claude.ai chat, upload zip di
   **Customize → Skills → + → Create skill → Upload a skill** (fitur "Code execution and file creation" harus aktif di Settings → Capabilities).

## B. Claude.ai chat (sandbox cloud)
Claude.ai tidak bisa memasang skill ke akun user secara otomatis dan sandbox-nya tidak bisa menginstal software tambahan.
1. Jika repo punya **Release**, arahkan user mengunduh `creative-aldi-stickman-animation.zip` dari halaman Releases
   (dibuat & diuji otomatis oleh GitHub Actions, sudah berisi three.js).
2. Jika tidak ada Release dan sandbox bisa mengakses GitHub: clone repo, jalankan `python build_skill_zip.py`,
   lalu kirim file `dist/creative-aldi-stickman-animation.zip` ke user (versi ini tanpa three.js → engine 3D memakai Lite3D).
3. Pandu user meng-upload zip: **Customize → Skills → + → Create skill → Upload a skill**, lalu aktifkan toggle skill-nya.
4. Setelah ter-upload, user cukup mengetik **Mulai** di chat baru.
