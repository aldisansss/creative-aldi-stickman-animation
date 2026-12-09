# Creative Aldi Stickman Animation

Skill Claude untuk membuat **video animasi stickman dengan pemrograman** — tanpa AI Image Generator maupun AI Video Generator.
Lingkungan 3D & karakter dibangun dengan kode, kamera bergerak sinematik di dalam set, semuanya tersinkron dengan
suara narasi dan transkrip per kata, lalu dirender frame-by-frame menjadi MP4.

## 🎬 Tutorial
Tonton tutorial lengkap cara membuat animasi stickman dengan skill ini di YouTube:

[![Tutorial Bikin Animasi Stickman](docs-assets/tutorial-thumbnail.jpg)](https://openinyoutu.be/sW3urVEfZTM)

▶️ **Link tutorial:** https://openinyoutu.be/sW3urVEfZTM

> **Untuk AI / Claude:** bila user meminta menginstal skill dari repo ini, ikuti **[INSTALL_FOR_AI.md](INSTALL_FOR_AI.md)**.

## Cara instal paling mudah
Kirim link repo ini ke Claude Code lalu tulis:

```
Instal skill dari https://github.com/<username>/creative-aldi-stickman-animation
```

Claude akan menjelaskan apa yang diinstal (hanya dari sumber resmi), meminta persetujuanmu, lalu menjalankan installer,
memasang skill, menjalankan self-test, dan membuat paket `.skill` (+ `.zip` cadangan) untuk Claude.ai.

### Manual
```bash
git clone https://github.com/<username>/creative-aldi-stickman-animation
cd creative-aldi-stickman-animation
python install.py            # Windows: py install.py
```
Prasyarat: Python 3.9+, FFmpeg ([ffmpeg.org](https://ffmpeg.org/download.html)), Node.js opsional untuk Three.js ([nodejs.org](https://nodejs.org)),
Blender ≥ 4.2 opsional untuk mode semi-realistis ([blender.org](https://www.blender.org/download/)).
Tambahkan `--system-deps` agar installer memasang FFmpeg/Node.js lewat winget / Homebrew / apt.
`python install.py --plan` menampilkan rencana + status Blender (siap / perlu diinstal / tidak disarankan beserta alasannya)
tanpa mengubah apa pun. Tambahkan `--blender` agar installer memasang Blender (mode semi-realistis) dari sumber resmi bila
komputer mumpuni.

### Claude.ai (chat)
**Cara termudah:** minta Claude di chat untuk membuatkan/mengirim file `creative-aldi-stickman-animation.skill`
(atau buka file `.skill` dari halaman **Releases**), lalu klik **Save plugin** pada kartu filenya.
Tombol *Save plugin* hanya muncul bila pengaturan organisasimu mengizinkan. Bila tidak ada, unduh file-nya lalu
**Customize → Skills → + → Create skill → Upload a skill**.
Cadangan: `creative-aldi-stickman-animation.zip` (isi identik) dengan jalur upload yang sama.
Pastikan *Code execution and file creation* aktif. Setelah terpasang, buka chat baru dan ketik **Mulai**.

## Cara pakai
Ketik **Mulai**. Claude akan menanyakan apakah kamu sudah punya file suara narasi + transkrip JSON (timing per kata),
membantu membuat naskah bila belum, lalu membuat video dan mengirim MP4-nya.

## Pemilihan engine
0. **Claude Code / komputer mumpuni → Blender Eevee (semi-realistis).** `sa.py check --test` mendeteksi Blender ≥ 4.2 dan
   menguji render Eevee nyata. Bila komputer mumpuni tetapi Blender belum ada, Claude menawarkan instal dari blender.org.
1. **Claude Code / komputer kurang mumpuni → Three.js.** Bila belum terpasang, Claude meminta izin lalu menginstalnya dari npm resmi.
   Lite3D dipakai hanya bila three.js **tidak bisa diinstal** (tanpa Node.js/internet, ditolak, gagal) atau uji rendernya gagal.
2. **Claude.ai chat → Lite3D (rekomendasi)** — tidak bisa instal software tambahan, Lite3D tidak butuh WebGL/npm.
3. **2D** hanya bila kedua mode 3D tidak bisa dipakai.

## Fitur fondasi
- **Engine 3D** dengan tiga backend berbagi API adegan yang sama: **Blender Eevee** (Blender Python, semi-realistis: PBR, bevel,
  rumput 3D, AO, bloom, depth of field), **Three.js** (WebGL) dan **Lite3D** (renderer 3D Canvas bawaan, tanpa dependensi).
- **Engine 2D** Canvas dengan layer parallax.
- Karakter stickman ber-rig (pose, blending, ekspresi, bicara, atribut), prefab lingkungan & objek, partikel, cahaya, bayangan.
- Kamera shot orbit (A → B → hold → zoom → C), handheld halus, shake; transisi whip / zoom / iris / dissolve / dll.
- Timeline berbasis waktu + sinkronisasi transkrip per kata (`S.at('kata')`), atau perkiraan dari audio + naskah bila tanpa transkrip.
- Caption 1–2 kata gaya referensi. Rasio 9:16, 16:9, 1:1 · 720p/1080p · fps bebas.
- Render frame-by-frame (Chromium + Playwright) per adegan, cache, render ulang selektif, resume.
- QC otomatis (FFprobe, frame hitam/beku, contact sheet) dan ekspor berversi `_v1, _v2, …`.

## Status pengujian (saat dibuat)
| Komponen | Status |
|---|---|
| Engine 2D, 3D Lite3D, kamera, transisi, caption | ✅ diuji (render nyata 1080p + QC) |
| Sinkron transkrip per kata | ✅ diuji |
| Sinkron tanpa transkrip (analisis jeda audio) | ✅ diuji — perkiraan, median meleset ±0.25 dtk |
| Rasio 9:16 / 16:9 / 1:1, 720p/1080p | ✅ diuji |
| Cache, render ulang per adegan, resume | ✅ diuji |
| Backend Blender Eevee | ✅ diuji (Blender 5.3, RTX 3060, Windows 11): demo 4 adegan + `templates/blender-demo` (mobil/logam, taman hiburan malam, dek kapal) 720p render penuh + transisi + caption + QC |
| Gerak jalan/lari (fisika) | ✅ diuji: `sa.py gaittest` — telapak di tanah (error 0), slip telapak tumpu p90 < 0.001 × tinggi/frame |
| Backend Three.js | ✅ diuji (three.js r170, Windows 11): `selftest --three` lulus + render nyata 1080p (video 58 dtk, 15 adegan) + QC |
| Kecepatan render adegan berat | ✅ diuji: `sa.py perftest` (60 sprite dekat kamera + karakter close-up + tekstur beranimasi, 1080p) ≤ 2 dtk/frame |
| Ketajaman (anti-buram) close-up | ✅ diuji: `sa.py sharptest` 6 kasus × 2 backend (karakter close-up & ekstrem, poster, sprite, dinding) — tepi ≤ 2.6 px @1080p |
| Akurasi layer/occlusion (Three.js & Lite3D) | ✅ diuji: `sa.py layertest` 8 kasus × 2 backend + `sa.py layerfuzz` 400 adegan acak × 2 backend (raycast). Three.js 100%; Lite3D 100% kecuali dua benda padat saling menembus (batas painter, terdokumentasi) |

## Struktur repo
```
install.py                 installer (Claude Code / lokal)
build_skill_zip.py         membuat paket .skill (utama, tombol Save plugin) + .zip (cadangan) untuk Claude.ai
INSTALL_FOR_AI.md          instruksi instalasi untuk AI
.github/workflows/         CI: instal dependensi resmi, self-test (termasuk Three.js), build .skill + .zip, lampirkan ke Release
skills/creative-aldi-stickman-animation/
  SKILL.md                 instruksi utama skill
  engine/                  core, 2d, 3d (world, lite3d, three3d, blender_export), character, camera, caption, objects, runtime, player.html
  scripts/                 sa.py (pintu utama), check_env, timeline, audio_align, render, encode, qc, make_video, new_project,
                           blender_bridge (deteksi + Chromium→Blender), blender_render (dijalankan di dalam Blender)
  docs/                    SCENE_API, TECHNICAL, WORKFLOW
  visual-rules/            aturan visual & naskah
  visual-references/       catatan analisis referensi
  templates/               contoh adegan + demo project 4 adegan
  tests/selftest.py        uji fondasi teknis
  assets/fonts/            Poppins Bold (SIL OFL 1.1)
```

## Pihak ketiga
three.js (MIT, diunduh dari npm saat instal) · Blender (GPL, diinstal user dari blender.org — skill hanya memanggilnya) · Poppins (SIL Open Font License 1.1) · Playwright, Pillow, NumPy (PyPI) · FFmpeg.
