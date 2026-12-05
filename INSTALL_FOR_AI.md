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
5. Laporkan hasil: lokasi skill, status self-test per mode, status three.js, dan lokasi paket
   `dist/creative-aldi-stickman-animation.skill` (+ cadangan `.zip`).
6. Beri tahu user: buka sesi baru Claude Code lalu ketik **Mulai**. Untuk Claude.ai chat, lihat bagian B
   (kirim / buka file `.skill` → **Save plugin**; cadangan: upload `.zip`).

## B. Claude.ai chat (sandbox cloud)
Sandbox Claude.ai tidak bisa menginstal software tambahan. Cara terbaik: **buatkan file `.skill` lalu KIRIM ke user di chat**.
Kartu file `.skill` di chat punya tombol **Save plugin** (pasang dengan satu klik) dan tombol unduh.

**Rekomendasi utama — file `.skill`:**
1. Siapkan paketnya (pilih yang tersedia, urut dari yang terbaik):
   - Unduh `creative-aldi-stickman-animation.skill` dari halaman **Releases** terbaru (dibuat & diuji otomatis oleh
     GitHub Actions, sudah berisi three.js), **atau**
   - bila sandbox bisa mengakses GitHub: clone repo lalu `python build_skill_zip.py` →
     `dist/creative-aldi-stickman-animation.skill` (tanpa three.js → engine 3D memakai Lite3D, mode yang memang
     direkomendasikan di Claude.ai).
2. **Kirim file `.skill` itu ke user** sebagai lampiran/file keluaran di chat (jangan hanya memberi link).
3. Sampaikan ke user: klik **Save plugin** pada kartu file tersebut. Tombol ini hanya muncul bila pengaturan
   organisasi user mengizinkan — Claude tidak bisa melihat pengaturan itu, jadi selalu sertakan jalur manual:
   unduh file-nya lalu **Customize → Skills → + → Create skill → Upload a skill**.
4. Setelah tersimpan, user membuka chat baru lalu mengetik **Mulai**.

**Cadangan — file `.zip`** (bila file `.skill` tidak bisa dibuat/dikirim, atau tombol Save plugin & upload `.skill` tidak tersedia):
- Gunakan `creative-aldi-stickman-animation.zip` (isinya identik dengan `.skill`) dari Releases atau `dist/`, kirim ke user,
  lalu pandu upload: **Customize → Skills → + → Create skill → Upload a skill**, dan aktifkan toggle skill-nya.

Catatan: fitur **Code execution and file creation** harus aktif di Settings → Capabilities. Bila user sebelumnya sudah
memasang versi lama, minta user menghapus/menonaktifkan versi lama itu agar yang dipakai adalah versi terbaru.
