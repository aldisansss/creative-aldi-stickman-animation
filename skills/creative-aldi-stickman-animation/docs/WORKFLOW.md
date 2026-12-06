# Workflow, Revisi & Troubleshooting

## Folder project
```
stickman_projects/<nama>/
  audio/narration.*     suara asli (tidak diubah)
  references/           referensi visual dari user
  scenes/sXX.js         kode adegan (+ scenes/lib/*.js untuk lingkungan bersama)
  storyboard.json       rencana adegan (diedit AI)
  timeline.json         hasil build (jangan edit manual)
  words.json / sentences.json / captions.json / align_meta.json
  render/<res>/clips|chunks|state.json, render/stills, render/qc
  exports/<judul>_vN.mp4  + LATEST.txt
  NOTES.md              konsep, pembagian adegan, riwayat revisi
```
Lokasi `stickman_projects`: di folder kerja aktif (Claude Code: folder project user; Claude.ai: folder kerja sandbox). Jangan simpan project di dalam folder skill (bisa read-only).

## Langkah kerja cepat
1. `sa.py check --test`
2. `sa.py new <nama> --audio … --transcript …` (atau `--script` tanpa transkrip)
3. `sa.py show <project>` → tentukan potongan adegan → tulis `storyboard.json` + `NOTES.md`
4. Tulis `scenes/*.js` (mulai dari `templates/project/scenes/`), `sa.py build`
5. `sa.py stills <project> t1,t2,… --res 720p` → lihat → perbaiki (ulang sampai bagus)
6. `sa.py make <project> --name <judul>` → baca `render/qc/sheet_*.jpg` → perbaiki adegan bermasalah → `make` lagi
7. Kirim `exports/<judul>_vN.mp4`

## Revisi dari chat
- "Adegan ke-3 kameranya terlalu cepat" → ubah `scenes/s03.js` → `sa.py make <project>` (s03 & klip yang bergantung saja yang dirender ulang) → `_v2`.
- Ganti titik potong → ubah `storyboard.json` (`startWord`) → `make` (adegan terdampak dirender ulang otomatis karena hash timeline berubah).
- Ganti caption → `captionStyle` di storyboard atau edit `captions.json`.
- Catat setiap revisi di `NOTES.md`.

## Troubleshooting

- **Wajah/badan karakter terpotong atau muncul-hilang** di dekat kursi/meja/dinding → engine sudah menarik papan ke
  kamera (`boardPull`, default 0.16 × tinggi). Bila masih, naikkan `W.character({ boardPull: 0.4 })` atau beri jarak.
- **Badan/tangan karakter tampak menembus meja di depannya** → versi ini membatasi tarikan papan oleh benda padat di
  depan karakter (`W.obstacleDist`). Pastikan meja dibuat dari `W.box`/prefab (bukan `plane`/decal) agar terdeteksi.
- **Mata/wajah setengah hilang atau rambut bergerak saat kamera pindah angle** → pastikan karakter memakai
  `facing:'front'` (default): wajah selalu depan, tampak belakang hanya cut saat membelakangi. Uji: `sa.py holdtest`
  (`view_front`; mode `'free'` diuji `view_smooth`).
- **Ada yang berkedip di latar (Blender)** → hampir selalu dua permukaan BERIMPIT (z-fighting): mis. kotak kaca/air yang
  sisinya menempel di dinding, atau kotak tipis di lantai yang tebalnya 0. Benda tembus pandang kini tidak lagi dua
  sisi; tetap beri jarak ≥ 1 cm (≥ 5 cm untuk benda > 50 m dari kamera) antar permukaan sejajar.
- **Tangan tidak menyentuh benda** → jangan pakai pose `carry/work/reach` untuk menyentuh; pakai `ch.reach` (titik
  dunia), `W.attach(..,{hand:'both'})` atau `hold` `'both'` (IK). Cek dengan `sa.py stills`.
- **Blender: `FileNotFoundError ... dump.json` di Windows** → path project terlalu panjang; versi ini otomatis memakai
  folder temp pendek. Bila masih, pindahkan project ke folder yang lebih pendek.
| Gejala | Solusi |
|---|---|
| `Tidak bisa meluncurkan Chromium` | Claude Code: `python -m playwright install chromium` (setelah izin user). Set `CHROME_PATH` ke Chrome/Edge yang terpasang. |
| Log `[three] tidak tersedia` | three.js belum diinstal. Bila engine terkunci = `three`, instal (dengan izin user); jangan turun ke Lite3D tanpa izin. |
| `backend3d 'blender' dipilih tetapi Blender tidak ditemukan` | Instal Blender ≥ 4.2 dari blender.org atau set `BLENDER_PATH`, lalu `check --test`. **Jangan** mengganti `backend3d` ke engine lain tanpa izin eksplisit user. |
| `Frame Blender belum ada` | Render lewat `sa.py stills/render/make` (bukan `preview`) — script itu yang menjalankan Blender dulu. |
| Render Blender terlalu lama | `"blender": {"quality": "draft"}` di storyboard untuk draf, `--res 720p`, atau kurangi `grass.density`. |
| Hasil Blender perlu dicek detail | `SA_BLENDER_KEEP=1` menyimpan `render/blender/<WxH>/<adegan>/_work/dump.json`; jalankan ulang Blender dengan `SA_BLENDER_OPTS='{"sun":5}'` untuk mencoba opsi. |
| Objek menembus / urutan gambar salah | Pastikan skill versi terbaru (jalankan `sa.py layertest`). Jangan buat dua benda padat saling menembus (Lite3D), pakai `layer:0` untuk cangkang ruangan, `decal:true` untuk benda tempel, `bend` untuk tempelan di permukaan bulat, atau `depthBias` (+ = digambar lebih awal/di belakang). Cek dengan `stills --overview`. |
| Gambar buram/pecah saat close-up | Pastikan skill versi terbaru (`sa.py sharptest` harus lulus). Tekstur kini mengikuti ukuran tampil; jangan menaikkan `texRes` berlebihan. |
| Benda tempel (jendela/retakan/logo) melayang di badan pesawat/tong | Pakai `W.sprite({mode:'fixed', bend:{radius: R, axis:'x'}})` agar melengkung mengikuti silinder. |
| Kamera menembus dinding | Kurangi `dist`, atau ubah `yaw` agar kamera tetap di dalam ruangan (lihat overview). |
| `[at] kata tidak ditemukan` | Kata tidak ada di rentang adegan itu; cek `sa.py show` (tanda baca diabaikan, huruf kecil). |
| QC: `layar beku` | Tambah gerak kamera/karakter (handheld minimal, hold ≤ 0.5 dtk). |
| QC: durasi tidak cocok | Jalankan `sa.py build` ulang setelah mengganti audio. |
| Render lambat | Gunakan `--res 720p` untuk draft; kurangi partikel/tekstur dinamis. |

## Engine terkunci (aturan user)
- Engine dipilih SEKALI saat instalasi (`install.py` / `sa.py engine set …`) dan disimpan di `<skill>/.engine.json`.
- Saat membuat video: `sa.py engine` untuk melihatnya; `sa.py new` otomatis memakainya; `sa.py check` tidak mengubahnya.
- Engine gagal/crash saat membuat video (mis. Blender `EXCEPTION_ACCESS_VIOLATION`) → diagnosis & ulangi di engine
  yang sama (ulang uji/render, `blender.quality: draft`, render ulang adegan, perbarui driver dengan izin user).
  Tetap gagal → laporkan & TANYA user. **Dilarang pindah ke Three.js/Lite3D tanpa izin eksplisit.**

