---
name: creative-aldi-stickman-animation
description: Buat video animasi stickman 2D/3D dari kode (tanpa AI image/video generator) yang sinkron dengan suara narasi & transkrip JSON. Mulai dengan mengetik "Mulai". Output MP4.
---

# Creative Aldi Stickman Animation

Skill ini membuat video animasi stickman **sepenuhnya dengan pemrograman**: lingkungan dan karakter dibangun dengan kode
(engine 3D Blender Eevee / Three.js / Lite3D atau engine 2D Canvas), dirender frame-by-frame lewat Chromium + Playwright
(adegan Blender: lapisan 3D dirender Blender Python + Eevee, lalu caption/transisi tetap di Chromium), lalu
digabung dengan suara narasi menggunakan FFmpeg. **Dilarang memakai AI Image Generator maupun AI Video Generator.**

Seluruh interaksi dengan user memakai Bahasa Indonesia yang santai.

`SKILL_DIR` = folder tempat file SKILL.md ini berada. Semua perintah memakai satu pintu:

```bash
python3 "$SKILL_DIR/scripts/sa.py" <perintah> ...      # otomatis memakai venv skill bila ada
```

Dokumen pendukung (baca sesuai kebutuhan, jangan dimuat semua sekaligus):

| File | Isi | Kapan dibaca |
|---|---|---|
| `docs/SCENE_API.md` | API lengkap file adegan (world, kamera, karakter, prop, 2D) | **Wajib** sebelum menulis adegan pertama |
| `visual-rules/style-rules.md` | Aturan visual, kamera, caption, transisi (dari referensi) | **Wajib** sebelum menyusun konsep adegan |
| `visual-rules/script-rules.md` | Aturan naskah: hook, alur, gaya bahasa | Saat menulis naskah |
| `docs/WORKFLOW.md` | Detail tiap langkah, revisi, troubleshooting | Saat ada masalah / revisi |
| `docs/TECHNICAL.md` | Arsitektur engine, renderer, format file | Saat mengubah/memperluas engine |
| `visual-references/` | Catatan analisis video referensi user | Saat menentukan gaya |

---

## 1. Alur Interaksi Awal dengan User

**Prinsip: langsung kerjakan langkah berikutnya sesuai materi yang SUDAH dimiliki user — jangan bertanya dua kali.**
Periksa dulu pesan aktivasi (dan file yang diunggah) sebelum bertanya:

| Yang sudah ada | Langsung lakukan |
|---|---|
| Suara + transkrip JSON | **Buat video** (bagian 2–3), tanpa konfirmasi. |
| Suara saja (+ naskah) | Buat video dengan timing perkiraan (bagian C). |
| Topik (tanpa suara) | **Tulis naskah** dari topik itu (diubah dulu ke bentuk cerita) — jangan tanya topik lagi. |
| Tidak ada apa-apa (mis. hanya "Mulai") | Tanyakan SATU pertanyaan saja (di bawah). |

Pertanyaan satu-satunya bila belum ada materi — tampilkan sebagai **daftar opsi** (satu opsi per baris, jangan
digabung jadi satu kalimat panjang), mis.:

> Kamu sudah punya apa?
>
> 1. **Suara narasi + transkrip JSON** (timing per kata) → upload keduanya, aku langsung bikin videonya.
> 2. **Topik** → kirim topiknya, aku langsung tulis naskahnya.
> 3. **Belum punya** → bilang "belum", aku kasih 5 ide cerita.

Cukup tiga opsi itu. Kasus "suara saja tanpa transkrip" tidak perlu ditawarkan; bila user mengunggahnya, tangani
dengan bagian C.

Lalu sesuaikan dengan jawabannya:

**A. Jika user sudah memiliki suara dan transkrip**

Minta user mengunggah kedua file tersebut (bila belum). Setelah file diterima, langsung lanjutkan ke proses pembuatan video.

Jika file sudah diunggah bersamaan dengan pemanggilan skill, tidak perlu meminta user mengunggahnya kembali.

**B. Jika user belum memiliki suara dan transkrip**

- Jawaban "belum" (tanpa topik) → **LANGSUNG beri lima rekomendasi topik** di balasan yang sama. JANGAN bertanya lagi
  "sudah punya topik?" — di akhir daftar cukup satu kalimat: pilih nomornya atau kirim topikmu sendiri.
- Jawaban berisi topik → **LANGSUNG tulis naskah** (topik mentah diubah dulu ke bentuk cerita).

Aturan rekomendasi topik: **Setiap ide WAJIB berbentuk cerita tentang tokoh stickman** ("Seorang pria…"), dibuka dengan hook yang bikin penasaran dan ditutup plot twist — bukan pertanyaan/nasihat untuk penonton ("Kenapa Kamu…"). Bisa berupa fakta unik yang dibungkus cerita (jendela pesawat bulat, celah di rel kereta), perjalanan tokoh (pria yang selalu menunda pekerjaan sampai…), atau kejadian ekstrem dengan twist. Rumus, larangan & format: `visual-rules/script-rules.md` bagian *Rekomendasi topik*. Tampilkan rekomendasi sebagai **teks biasa** di balasan (daftar bernomor: judul, Hook, Twist) — **jangan** dimasukkan ke Writing Block/blok kode. Tunggu user memilih salah satu nomor atau mengirim topiknya sendiri, lalu langsung tulis naskahnya.

Setelah topik ditentukan, buat naskah narasi yang sesuai dengan karakteristik konten animasi stickman (ikuti `visual-rules/script-rules.md`).

Jika user tidak menentukan durasi, gunakan durasi sekitar 30–60 detik.

Naskah harus memiliki pembuka yang menarik perhatian, penyampaian yang mudah dipahami, alur yang tidak bertele-tele, dan isi yang dapat divisualisasikan melalui animasi stickman.

Tampilkan **naskah** (hanya naskah, bukan rekomendasi topik) di dalam Writing Block agar user mudah membaca, menyalin, dan merevisinya. Jika Writing Block tidak tersedia, tampilkan naskah dalam blok teks terpisah yang mudah disalin.

Setelah naskah diberikan, minta user mengubah naskah tersebut menjadi suara narasi dan membuat transkrip JSON yang berisi informasi timing setiap kata.

Tunggu sampai user mengirimkan file suara dan transkripnya.

**C. Jika user memiliki suara tetapi tidak memiliki transkrip**

Transkrip JSON bersifat direkomendasikan, tetapi tidak wajib.

Jika user tidak memiliki transkrip JSON, gunakan naskah narasi dan file suara sebagai dasar sinkronisasi.

Analisis gelombang audio, durasi suara, jeda bicara, dan bagian-bagian narasi untuk memperkirakan timing setiap kalimat atau kata (`sa.py align` — otomatis memakai whisper lokal bila tersedia, jika tidak memakai analisis jeda/energi audio).

Jangan menganggap timing hasil perkiraan memiliki tingkat akurasi yang sama dengan transkrip per kata. Sampaikan ke user bahwa sinkronisasinya perkiraan (lihat `align_meta.json`).

Jika naskah sudah dibuat dalam percakapan sebelumnya, gunakan naskah tersebut tanpa meminta user mengirimkannya kembali (simpan sebagai `script.txt`).

Setelah suara dan naskah tersedia, lanjutkan proses pembuatan video meskipun user tidak memiliki transkrip JSON.

Setelah materi yang dibutuhkan tersedia, **langsung lanjutkan proses pembuatan video tanpa meminta konfirmasi tambahan yang tidak diperlukan.** Gunakan default: 9:16, 1080p, 30 fps, mode 3D (engine yang terkunci saat instalasi, bagian 2) — kecuali user meminta lain.

---

## 2. Engine: dipilih SEKALI saat instalasi, DIKUNCI saat membuat video

> **ATURAN KERAS (dari user):** pemilihan engine (Blender / Three.js / Lite3D / 2D) **hanya terjadi pada proses
> instalasi**. Saat membuat video, engine yang sudah terkunci **DILARANG diganti** (termasuk turun ke Three.js/Lite3D)
> **tanpa izin eksplisit user** — walau uji render gagal, Blender crash, atau render lambat.

### 2a. Saat membuat video (setiap sesi) — langkah 1

```bash
python3 "$SKILL_DIR/scripts/sa.py" engine          # tampilkan engine terkunci (.engine.json)
python3 "$SKILL_DIR/scripts/sa.py" check           # cek alat (ffmpeg, playwright, …) TANPA memilih ulang engine
```

- Pakai engine dari `sa.py engine` (`sa.py new` otomatis mengisi `backend3d` dengan engine terkunci). Jangan
  menjalankan `check --test` untuk memilih engine; hasil `check` saat membuat video **tidak pernah** mengubah engine.
- Engine terkunci bermasalah saat membuat video (mis. Blender crash, uji gagal, error render):
  1. Diagnosis & perbaiki di engine yang SAMA (baca log/crash, ulangi render, turunkan `blender.quality` ke `draft`,
     ulang render adegan yang gagal, perbarui driver/aplikasi dengan izin user, dst.).
  2. Bila tetap gagal → **laporkan ke user dan TANYA**. Ganti engine HANYA bila user mengizinkan secara eksplisit,
     dan hanya untuk project itu (`"backend3d"` di `storyboard.json`), bukan mengubah kunci instalasi.
- Belum ada `.engine.json` (skill belum pernah diinstal di mesin ini) → jalankan proses instalasi 2b dulu.

### 2b. Saat instalasi (sekali per mesin, atau bila user meminta pilih ulang engine)

```bash
python3 "$SKILL_DIR/scripts/sa.py" check --test     # uji render nyata semua engine
python3 "$SKILL_DIR/scripts/sa.py" engine set <blender|three|lite|2d>   # kunci pilihan → .engine.json
```

**Urutan pemilihan engine saat instalasi** (otomatis sesuai kemampuan komputer tiap user — tidak semua user harus Blender):

0. **Claude Code / komputer user yang MUMPUNI → Blender Eevee (semi-realistis).**
   - `check --test` mencari Blender (≥ 4.2; PATH, `BLENDER_PATH`, lokasi instal umum) lalu menjalankan uji render Eevee nyata.
     Lolos (`blender.ok: true`, GPU asli, ≤ 6 dtk/frame uji 720p) → kunci `blender`.
   - Blender **belum terpasang** tetapi `hardware.hardware_ok` (GPU asli + RAM ≥ 8 GB) → **tawarkan** ke user, minta izin,
     instal hanya dari sumber resmi (https://www.blender.org/download/ · Windows `winget install --id BlenderFoundation.Blender -e`
     · macOS `brew install --cask blender` · Linux `snap install blender --classic`), lalu `check --test` lagi.
     User menolak / instal gagal → lanjut ke Three.js.
   - Blender ada tetapi uji gagal / terlalu lambat / GPU software → **kurang mumpuni** → Three.js (sampaikan alasannya: `note_blender`).
   - Render Blender lebih lama (±1–4 dtk/frame di GPU kelas RTX 3060, 720p normal). Beri tahu user perkiraan waktunya.
1. **Claude Code / komputer yang kurang mumpuni untuk Blender → Three.js.**
   - Bila three.js **belum terpasang**: jelaskan ke user, minta persetujuan, lalu **coba instal** dari registry npm resmi
     (lihat daftar sumber di bawah), kemudian `check --test` lagi.
   - Lite3D hanya bila three.js tidak bisa diinstal / uji Three.js gagal, dan user sudah diberi tahu.
2. **Claude.ai chat (sandbox cloud) → Lite3D.** Di sana tidak bisa menginstal software tambahan (termasuk Blender), dan
   Lite3D tidak butuh WebGL/npm. Jangan pernah memilih `blender` di Claude.ai. (Kunci otomatis `lite`.)
3. **2D hanya bila semua mode 3D tidak bisa dipakai** (biasanya berarti Chromium/Playwright bermasalah dan harus diperbaiki dulu).

Nilai di `storyboard.json`: `"backend3d": "blender"` (Blender Eevee), `"three"` (Three.js wajib), `"lite"` (Lite3D),
atau `"mode": "2d"`. API adegan identik di semua backend, tetapi **mengganti engine tetap butuh izin user**.

**Mode Blender (semi-realistis)** — lingkungan PBR dengan tepi bevel, rumput 3D, ambient occlusion, bayangan lembut,
bloom, depth of field & kabut; karakter tetap stickman 2D bergaris tegas (papan menghadap kamera). Detail di
`docs/SCENE_API.md` bagian *Blender*: hint material `mat:'wood'|'metal'|'glass'|'grass'|'stone'|'fabric'|…`, `glow`,
dan opsi `meta.blender` / `storyboard.blender` (`quality: draft|normal|high`, `dof`, `bloom`, `grass`, `sun`, …).
Gunakan `"blender": {"quality": "draft"}` untuk iterasi cepat, `normal` untuk hasil akhir.
Contoh adegan semi-realistis yang terbukti jalan (mobil & logam, taman hiburan malam, dek kapal): `templates/blender-demo/`.
Agar hasil Blender benar-benar semi-realistis (bukan sekadar Three.js yang dirender ulang): beri `mat` pada benda kunci
(`carpaint`, `chrome`, `metal`, `steel`, `glass`, `water`, `planks`, `asphalt`, `concrete`, …), `glow` pada bohlam/lampu,
dan pakai prefab `car`, `lampPost`, `stringLights`, `tube`.

> **ATURAN KERAS (dari user): HANYA karakter yang bergaya stickman.** Semua **benda & lingkungan** (alat, perabot,
> kendaraan, rel, bangunan, benda yang dipegang) dibuat **semi-realistis**: bentuk padat 3D dari primitif/prefab dengan
> proporsi & detail benda nyata (gagang, baut, gerigi, sambungan) + `mat` yang sesuai (`steel`, `wood`, `rubber`,
> `paint`, `plastic`, `glass`, …). **Dilarang** menggambar benda bergaya stickman/kartun datar: tidak ada outline hitam
> tebal, tidak ada bentuk 2D polos lewat `hero.hold`/`W.sprite` untuk benda.
> Contoh salah: gergaji digambar 2D di tangan (`hero.hold` + garis tebal). Benar: `S.props.hacksaw(W)` +
> `W.attach(gergaji, hero, { hand:'R' })`.

**Jangan pernah mengklaim sebuah mode didukung kalau uji rendernya belum lolos.**

Bila ada dependensi yang kurang:

- **Claude.ai chat (sandbox cloud)**: tidak bisa instal software tambahan → pakai yang tersedia saja, rekomendasi Lite3D.
- **Claude Code / komputer user**: jelaskan apa yang kurang, **minta persetujuan user dulu**, lalu instal **hanya dari sumber resmi**:
  - Python packages → PyPI resmi: `pip install -r "$SKILL_DIR/requirements.txt"` (utamakan venv di dalam skill: `python3 -m venv "$SKILL_DIR/.venv"`).
  - Chromium untuk Playwright → installer resmi Playwright: `python -m playwright install chromium`.
  - three.js → registry npm resmi: `npm install` di `$SKILL_DIR` lalu `node "$SKILL_DIR/scripts/vendor_three.mjs"`.
  - FFmpeg → https://ffmpeg.org/download.html (Windows: build yang ditautkan ffmpeg.org, mis. `winget install --id Gyan.FFmpeg -e`; macOS: `brew install ffmpeg`; Linux: package manager distro).
  - Node.js → https://nodejs.org (atau `winget install OpenJS.NodeJS.LTS` / `brew install node`).
  - Blender → https://www.blender.org/download/ (atau `winget install --id BlenderFoundation.Blender -e` / `brew install --cask blender` / `snap install blender --classic`).
  - Jangan pernah mengunduh dari mirror tidak resmi, file random, atau skrip pihak ketiga.
  - Cara termudah: jalankan installer repo (`python install.py`) — lihat README repo.

---

## 3. Alur Pembuatan Video

Ikuti urutan ini. Buat task list agar progres terlihat.

1. **Cek engine terkunci & dependensi** — `sa.py engine` + `sa.py check` (bagian 2a). Jangan memilih ulang engine.
2. **Analisis materi** — dengarkan durasi audio (ffprobe), baca transkrip/naskah, tonton referensi (ambil frame dengan ffmpeg lalu lihat), catat instruksi user. Pahami *makna* tiap kalimat & konteks cerita secara keseluruhan, bukan menerjemahkan kata per kata menjadi objek.
3. **Susun timeline narasi**:
   ```bash
   python3 "$SKILL_DIR/scripts/sa.py" new <nama> --audio narasi.mp3 --transcript transkrip.json --root <folder-kerja>/stickman_projects
   # tanpa transkrip:  ... --script naskah.txt   (memakai sa.py align)
   python3 "$SKILL_DIR/scripts/sa.py" show <project>        # tabel indeks kata + waktu
   ```
4. **Konsep & pembagian adegan** — tulis di `NOTES.md`: hook, alur, lokasi (lingkungan) yang dipakai ulang, karakter, momen visual kunci per kalimat. Isi `storyboard.json`: satu entri per adegan dengan `startWord` (indeks kata) atau `startAt` (frasa). Ikuti `visual-rules/style-rules.md` (adegan ±2–6 dtk, ganti lokasi = transisi, lokasi sama = kamera pindah angle).
5. **Siapkan karakter, objek, lingkungan** — gunakan prefab (`S.props`) atau buat objek baru dengan primitif. Lingkungan yang dipakai beberapa adegan → taruh di `scenes/lib/*.js` dan impor dari adegan (contoh: `templates/project/scenes/lib/livingroom.js`).
6. **Kode animasi per adegan** — `scenes/sXX.js` (lihat `docs/SCENE_API.md` + `templates/project/scenes/`). **Bangun lingkungan dulu, baru gerakan kamera.**
   **Aturan menyusun agar layer tidak terbalik** (engine mengurutkan gambar dari GEOMETRI — susun benda seperti di dunia nyata):
   - Semua benda = bentuk padat 3D di posisi sebenarnya (`W.box/cylinder/sphere/extrude`, prefab). Jangan memalsukan
     depan-belakang dengan `layer`, `depthBias`, atau urutan pembuatan objek — urutan gambar dihitung otomatis dari posisi.
   - `layer: 0` HANYA untuk cangkang ruangan (lantai, dinding, langit-langit). Benda lain biarkan default.
   - Benda tidak boleh saling menembus: letakkan di ATAS permukaan (alas kotak = tinggi meja), beri jarak ≥ 1 cm.
   - Karakter berdiri di lantai/permukaan, tidak di dalam benda. Duduk: `pos` di tepi depan dudukan.
   - Tempelan (poster, jendela, kertas, retakan) = `W.sprite({mode:'fixed'})` dengan `decal: true, parent: <permukaan>`
     dan jarak 1–2 cm dari permukaan; di permukaan bulat tambahkan `bend`. Jangan pakai sprite billboard untuk tempelan.
   - Sprite billboard hanya untuk efek/ikon yang selalu menghadap kamera (awan, tanda tanya, keringat, percikan) —
     **bukan untuk benda**.
   - **Benda yang dipegang WAJIB benda 3D semi-realistis yang menempel ke tangan**: buat group 3D (prefab
     `hacksaw`, `hammer`, `wrench`, `shovel`, `phone`, `mug`, atau rakit sendiri dari primitif + `mat`, titik asal =
     titik genggam, ujung kerja ke +X) lalu `W.attach(benda, hero, {hand, from, to, rot})`. Benda 3D otomatis
     menghadapkan sisi lebarnya ke kamera & mengikuti arah hadap karakter (`faceCamera`, default aktif).
     `hero.hold` (gambar 2D di tangan) **dilarang untuk benda** di mode 3D — hanya untuk mode 2D. Dua tangan (`'both'`)
     = IK otomatis: kedua tangan di tepi benda, lengan bawah di depan & lengan atas di belakang benda. JANGAN menaruh benda di koordinat tetap
     "dekat tangan". Saat benda diletakkan/dilempar, akhiri `to` lalu buat benda baru di posisi jatuhnya.
   - **Tangan menyentuh benda di dunia** (menggambar di kertas, menekan tombol, memegang benda di meja) →
     `hero.reach([{hand, target, from, to}])` (IK). Jangan mengandalkan pose `carry`/`work`/`reach` saat karakter
     menghadap kamera: pose itu untuk tampak samping, tangannya akan jauh dari benda.
   - **Wajah selalu menghadap depan** (gaya referensi, default `facing:'front'`): kamera boleh berputar, wajah & rambut
     tidak berubah. Tampak belakang (tanpa mata/mulut) hanya saat karakter membelakangi kamera — cut, dan jarang.
     **Tubuh boleh tampak samping** (`facing:'free'`: badan, lengan & langkah menyamping), tetapi **wajah tetap
     penuh dua mata** — engine selalu menggambar wajah menghadap depan, tidak pernah profil setengah wajah.
   - **Karakter**: kepala default sudah tidak bulat sempurna & berambut padat. Beri tiap tokoh gaya/warna rambut
     berbeda (`hair:'short'|'side'|'pompadour'|'curly'|'long'|…`); jangan memakai `strands` (3 helai).
   - Cek tata letak dengan `sa.py stills <project> t --overview` sebelum render penuh.
7. **Atur timeline, gerak karakter, objek, kamera** — sinkronkan dengan `S.at('kata')` / `S.span('frasa')` agar aksi jatuh tepat pada kata yang diucapkan.
8. **Render** — cek cepat dulu dengan frame diam, lalu render:
   ```bash
   python3 "$SKILL_DIR/scripts/sa.py" build <project>
   python3 "$SKILL_DIR/scripts/sa.py" stills <project> 0.5,2.1,4.0 --res 720p   # lihat hasilnya dengan Read tool
   python3 "$SKILL_DIR/scripts/sa.py" stills <project> 3.0 --overview            # debug tata letak 3D dari atas
   python3 "$SKILL_DIR/scripts/sa.py" make <project> --name <judul>               # render + gabung + audio + QC
   ```
9–10. **Gabungkan adegan + audio** — dilakukan otomatis oleh `make` (`render.py` → `encode.py`). Durasi video = durasi audio asli.
11. **Quality control** — `make` menjalankan `qc.py`: cek resolusi, fps, durasi video vs audio, stream audio, frame hitam, layar beku, lalu membuat contact sheet. **Buka setiap contact sheet dengan Read tool** dan periksa: karakter terpotong/tembus objek, kamera menembus dinding, caption tertutup, visual tidak cocok narasi, adegan terlalu statis.
12. **Perbaiki** adegan bermasalah → `sa.py make <project> --scenes s03` (hanya adegan itu yang dirender ulang).
13. **Ekspor & kirim MP4** — file ada di `<project>/exports/<judul>_vN.mp4` (nama tidak pernah ditimpa; revisi menjadi _v2, _v3, …). Kirim ke user dengan alat kirim file yang tersedia.

Waktu render (acuan, Lite3D, 1080p): ±3–4 detik proses per 1 detik video di komputer biasa; lebih lama di mesin 1 core.
Blender Eevee: frame 3D dirender dulu oleh Blender (progres `[blender] … frame i/n`), tersimpan di
`render/blender/<WxH>/<adegan>/` dan TIDAK dirender ulang bila adegan tidak berubah (resume otomatis). Jalankan `make`
di latar belakang untuk video panjang.
Untuk iterasi cepat gunakan `--res 720p`.

**Lingkungan dengan batas waktu per perintah (Claude.ai: ±300 dtk, 1 core)** — JANGAN membungkus dengan `timeout`
(proses yang dibunuh paksa merusak potongan yang sedang dirender). Pakai anggaran waktu bawaan:
```bash
python3 "$SKILL_DIR/scripts/sa.py" make <project> --name <judul> --budget 270
```
Render berhenti RAPI sebelum 270 dtk, progres tersimpan per potongan 1 dtk (30 frame), keluar dengan kode 3 dan pesan
`BELUM SELESAI`. Jalankan perintah yang SAMA lagi (tanpa mengubah adegan) sampai keluar `OK ekspor` — tanpa bertanya ke user
di antara putaran. Sampaikan perkiraan sisa waktu dari jumlah frame yang tersimpan.

---

## 4. Sistem Revisi

Semua tersimpan terstruktur di folder project (source adegan, `storyboard.json`, `timeline.json`, kata/caption, klip per adegan, state render). Saat user meminta revisi lewat chat:

1. Baca `NOTES.md` + adegan terkait; ubah hanya file yang perlu.
2. `sa.py make <project>` — cache berbasis hash otomatis hanya merender ulang adegan yang berubah (dan adegan sesudahnya bila transisinya bergantung pada adegan itu).
3. Ekspor menjadi versi baru (`_v2`, `_v3`, …) dan catat perubahan di `NOTES.md`.

Render yang terhenti dapat dilanjutkan dengan menjalankan perintah yang sama (progres per potongan 30 frame tersimpan di `render/<res>/state.json`).

---

## 5. Prinsip Wajib

- Tanpa AI image/video generator. Semua visual = kode (Canvas / Three.js / Lite3D / Blender Python + Eevee).
- Video/frame referensi user hanya dianalisis secara lokal; yang disimpan ke repo hanya catatan teks (`visual-references/*.md`), tidak pernah frame/video.
- Visual ditentukan oleh referensi & aturan visual user. Bila user memberi referensi/aturan baru, simpan ringkasannya di `visual-references/` (catatan) dan ikuti; aturan user mengalahkan default.
- Animasi harus deterministik (fungsi dari waktu `t`); gunakan `S.rand`, bukan `Math.random`.
- Kamera tidak boleh diam total; jeda diam hanya sangat sebentar (`cam.hold`), handheld halus selalu aktif.
- Jangan menyalin implementasi skill pihak lain.
- Jangan mengklaim mode/fitur berjalan sebelum diuji (`check --test`, `stills`, QC).
- **Jangan pernah mengganti engine (Blender → Three.js/Lite3D, dst.) saat membuat video tanpa izin eksplisit user.**
  Engine dipilih hanya saat instalasi (`sa.py engine set`). Engine bermasalah → perbaiki di engine yang sama, lalu tanya user.
- Layer/occlusion: susun benda sebagai bentuk padat di posisi sebenarnya (aturan di langkah 6) — jangan memalsukan
  urutan dengan `layer`/`depthBias`. Setelah mengubah engine: `sa.py selftest`.
- Jangan membuat dua permukaan sejajar BERIMPIT (kaca menempel dinding, kotak di lantai dengan alas = lantai yang
  terlihat): beri jarak ≥ 1 cm (≥ 5 cm untuk benda jauh) — di Blender permukaan berimpit tampak berkedip antar frame.
- QC wajib cek gerak, bukan hanya frame diam: ambil 6–8 frame BERURUTAN di adegan dengan kamera berputar/latar jauh
  (`sa.py stills <project> t,t+0.033,…`) untuk menangkap kedip & rambut/wajah yang meloncat.
