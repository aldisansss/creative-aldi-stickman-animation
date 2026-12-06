# Dokumentasi Teknis

## Arsitektur
```
storyboard.json ──(timeline.py build)──► timeline.json ─┐
transkrip.json ──(timeline.py words)──► words.json      ├─► player.html + runtime.js (Chromium/Playwright)
                 (timeline.py captions)► captions.json  ┘        │ window.__frame(i) → JPEG
naskah + audio ─(audio_align.py)──────► words.json               ▼
                                                    render.py → klip MP4 per adegan (chunk 90 frame, resume)
                                                    encode.py → concat + audio narasi → exports/<judul>_vN.mp4
                                                    qc.py     → laporan + contact sheet
```

## Engine (`engine/`)
| Modul | Fungsi |
|---|---|
| `core/math.js` | vektor, warna, rng & noise deterministik |
| `core/easing.js` | easing (termasuk `camera`, `whip`) |
| `core/keyframes.js` | track keyframe, tween, pop, envelope, shake |
| `character/stickman.js` | renderer stickman Canvas (pose, ekspresi, atribut) — dipakai 2D, Lite3D, Three.js |
| `character/controller.js` | jadwal pose/ekspresi/bicara/posisi/arah hadap berbasis waktu |
| `3d/world.js` | scene graph netral-backend + generator mesh |
| `3d/lite3d.js` | renderer 3D software (Canvas 2D): proyeksi perspektif, near-clip, painter's sort berlapis, toon shading 3 pita, outline, bayangan proyeksi (convex hull), tekstur affine, billboard karakter, glow, partikel |
| `3d/blender_export.js` | ekspor World → data Blender: mesh/warna/uv/hint, tekstur kanvas (PNG), per frame matriks (hanya yang berubah), kamera, papan karakter & sprite (PNG, dedup) |
| `3d/three3d.js` | backend Three.js (WebGL): MeshToonMaterial + gradient map, EdgesGeometry outline, shadow map, karakter = papan tegak CanvasTexture (menulis depth), renderOrder cangkang/decal |
| `camera/camera3d.js` | kamera shot orbit/eksplisit, interpolasi busur (yaw/pitch/log-dist), handheld fbm, shake |
| `2d/engine2d.js` | stage 2D: layer parallax, kamera pan/zoom/rotate |
| `objects/props3d.js`, `objects/props2d.js` | prefab |
| `caption/captions.js` | caption 1–2 kata, pop-in |
| `runtime.js` | memuat project, membangun adegan (lazy), komposisi transisi, grading, caption; API `__init`, `__renderTime`, `__frame` |

## Render frame-by-frame
- Waktu global frame `i` = `i / fps`. Animasi murni fungsi waktu → hasil identik di mesin cepat/lambat.
- Klip adegan N mencakup frame `[startFrame_N, startFrame_N+1)`, termasuk transisi masuk (merender adegan N-1 dan N lalu dikomposit).
- Frame dikirim sebagai JPEG (q=0.95) via pipe ke ffmpeg → H.264 CRF 17, yuv420p.
- Cache: hash (file adegan + adegan sebelumnya bila ada transisi + engine + caption + pengaturan). Chunk selesai dicatat di `render/<res>/state.json`.
- Durasi total = `round(durasi_audio × fps)` frame → video & audio sama panjang.

## Three.js
- Dicari di: `engine/vendor/three.module.js` → `<skill>/node_modules/three/build/three.module.js` → `./node_modules/...`.
- Server render memetakan `/vendor/*` ke folder file tersebut. `backend3d:"three"` gagal keras bila three.js tidak ada (agar AI sadar & mencoba instal); `"auto"` diam-diam turun ke Lite3D — karena itu storyboard tanpa `backend3d` kini memakai engine TERKUNCI (`.engine.json`, dipilih saat instalasi), bukan `auto`.
- Status: backend Three.js diuji oleh `tests/selftest.py --three` (installer & GitHub Actions). Lite3D diuji di semua lingkungan.

## Urutan layer & occlusion (wajib dijaga)
Kedua backend harus menghasilkan urutan tutup-menutup yang SAMA. Aturannya:
- **Winding mesh**: setiap face ditulis berlawanan arah jarum jam (CCW) bila dilihat dari LUAR (normal keluar).
  Silinder/bola yang terbalik membuat sisi dekat dibuang (backface culling) → objek terlihat tembus pandang.
- **Three.js**: mesh bertekstur memakai material transparan sehingga ikut diurutkan dengan karakter/sprite berdasarkan
  jarak titik pusat objek, dan pusat lantai/dinding sering lebih dekat ke kamera daripada karakter. Karena itu
  `renderOrder`: cangkang layer 0 = -20, decal = -10, bayangan blob = -5, isi = 0.
- **Karakter (Three.js)**: papan tegak yang hanya berputar di sumbu Y menghadap kamera (sama dengan Lite3D), menulis
  depth (`alphaTest`) dan diberi kompensasi pemendekan vertikal (maks. 1/0.74). Papan tidak miring masuk ke lantai/dinding.
- **Lite3D — BSP tree**: urutan gambar disusun dengan BSP tree dari SEMUA sisi (dinding, benda, decal); sisi yang
  saling menembus dipotong, sehingga urutan belakang→depan benar secara geometris di seluruh layar. Karakter & sprite
  = papan yang disisipkan ke tree; bila terpotong, tiap potongan digambar dengan clip. Lantai (cangkang datar di bawah
  kamera) digambar pertama, lalu bayangan; partikel & cahaya terakhir. `layer`/`depthBias` tidak lagi menentukan urutan.
- **Decal melengkung**: `W.sprite({mode:'fixed', bend:{radius, axis}})` melengkungkan bidang mengikuti silinder agar benda
  tempel (jendela, retakan) tidak melayang di permukaan bulat.
- **Uji**: `sa.py layercompare` (SELURUH layar Lite3D vs Three.js pada adegan acak; ≤ 0.5% piksel beda) +
  `sa.py layertest` (8 kasus tetap) + `sa.py layerfuzz` (adegan ACAK: lantai/dinding/sekat/kotak/silinder/bola/
  karakter + penghalang di jalur pandang, kamera tinggi/rendah/samping; kebenaran dihitung dengan raycast analitik).
  Keduanya dijalankan oleh `selftest`. Bug layer baru → tambahkan kasus tetap di `tests/layertest.py`, atau perluas
  generator di `tests/layerfuzz.py`. Ulangi kasus gagal dengan `--seed` yang sama.

## Ketajaman tekstur (anti-buram)
Semua yang digambar lewat kanvas lalu ditempel ke 3D harus beresolusi sesuai UKURAN TAMPIL di layar, bukan tetap.
Penyebab buram sebelumnya: karakter Three.js selalu 512×640 px → close-up diperbesar 4–5×; sprite 256 px; poster,
dinding, lantai 256–512 px (juga di Lite3D).
- **Three.js — karakter/sprite**: ukuran kanvas = tinggi tampil × 1.15 (dibulatkan 64 px, maks `MAXT` 4096, histeresis
  agar tidak realokasi tiap frame). Close-up ekstrem (> 4096 px): hanya bagian papan yang terlihat di layar yang
  digambar (crop via `texture.offset/repeat`).
- **Three.js — mesh bertekstur**: permukaan datar (dinding, lantai, poster tanpa `bend`) dipecah jadi ubin (≤ 8×8, ±1 m+);
  tiap ubin punya kanvas sendiri sesuai ukuran tampil (maks 2048). Permukaan melengkung: satu kanvas dinamis.
  Anggaran total 40 juta texel — bila terlampaui semua ubin diturunkan merata. Anisotropic filtering aktif.
- **Lite3D**: karakter & sprite billboard digambar vektor langsung (selalu tajam). Face bertekstur memakai kanvas
  WILAYAH (bagian tekstur yang dipakai face itu) seukuran tampilnya; face yang tampil besar dipecah 1/2/4/8/16 bagian
  (stabil antar frame). Kanvas yang tidak dipakai > 3 frame dibuang; anggaran 48 juta piksel per frame.
- Fungsi `texture(ctx, t, o, W, H)` tetap menerima ukuran NOMINAL (dari `texRes`) — engine menskalakan konteks, jadi
  gambar & ketebalan garis tidak berubah, hanya lebih tajam.
- **Anggaran gambar-ulang per frame** (Three.js): karakter, sprite billboard & tekstur beranimasi digambar ulang tiap
  frame; total dibatasi (`DYN_BUDGET` 14 jt px, `ANIM_BUDGET` 8 jt px, sprite maks 2048) — bila terlampaui semua
  diturunkan merata. Tanpa ini, 50 awan billboard dekat kamera membuat render ±8 dtk/frame. Lite3D: tekstur
  beranimasi dibatasi 8 jt px/frame.
- **Uji**: `sa.py sharptest` (6 kasus close-up × 2 backend; lebar transisi tepi ≤ 2.6 px pada 1080p) dan
  `sa.py perftest` (adegan stres 1080p; ≤ 2 dtk/frame), keduanya juga di `selftest`.
- **Pelepasan adegan**: `runtime.js` hanya menyimpan adegan yang sedang tampil + adegan sebelumnya (untuk transisi).
  Adegan lain di-`dispose()` (Three.js: tekstur, geometri, konteks WebGL; Lite3D: kanvas wilayah). Browser membatasi
  ±16 konteks WebGL aktif — tanpa pelepasan, video dengan banyak adegan bisa menghasilkan frame hitam. Adegan yang
  dibutuhkan lagi dibangun ulang (deterministik, hasil identik).

## Blender Eevee (`backend3d: "blender"`)
```
render.py ─► blender_bridge.ensure_frames(adegan, frame yang dibutuhkan)
              ├─ Chromium: __blenderOpen(id) → data statis · __blenderFrame(i) → data frame (engine/3d/blender_export.js)
              ├─ tulis PNG + dump.json  (render/blender/<WxH>/<adegan>/_work/, dihapus setelah sukses)
              └─ blender -b --factory-startup -P scripts/blender_render.py -- dump.json  → f<frame>.jpg
runtime.js (backend 'blender'): prepare(t) memuat f<frame>.jpg → overlay, transisi, grading, caption seperti biasa
```
- Koordinat engine (Y atas) dipertahankan; Blender memutar semua dengan satu matriks akar (X +90°) → Z atas.
- Matriks objek per frame = matriks dunia (parent sudah dihitung); hanya yang berubah dikirim. Rotasi Z→X→Y sama dengan `applyTRS`.
- Karakter = papan tegak menghadap kamera di sumbu Y, ukuran & tinggi tampil SAMA dengan Three.js (`resolveAttachments(…,'three')`),
  gambar stickman dirender di Chromium per frame (resolusi = tinggi tampil × 1.15, maks 3072) dan didedup bila identik.
  Papan memberi bayangan nyata (alpha) + blob kontak di kaki.
- Kamera: fov vertikal (`sensor_fit VERTICAL`), DOF fokus = jarak ke `target`. Langit = gambar kanvas di sinar kamera
  (koordinat Window); pencahayaan ambient = warna rata-rata langit × `ambient`.
- Material: vertex color per face (warna engine) + preset PBR sesuai hint (`PRESETS`: roughness bervariasi, clearcoat +
  serpih metalik cat mobil, logam brushed anisotropik, kaca/air raytraced, pola papan/bata/aspal) + AO + bevel;
  tekstur kanvas + bump dari kecerahan.
- Lingkungan pantul: world shader = gradasi zenit→horizon→tanah + pendar arah matahari (untuk sinar NON-kamera);
  sinar kamera melihat gambar langit kanvas. Langit berupa fungsi → warna zenit/horizon diambil dari gambarnya.
- Rumput 3D: titik dibuat di Python setelah frame pertama diterapkan, dibuang bila di bawah jejak benda yang menapak
  tanah (bounding box dunia), lalu helai di-instance lewat Geometry Nodes.
- Cache: hash (file adegan + `scenes/lib` + engine + `blender_render.py` + resolusi + kualitas + opsi) di `blender.json`;
  frame yang sudah ada tidak dirender ulang (resume). Hasil di `render/blender/` hanya lapisan 3D (tanpa caption).
- Deteksi & kelayakan: `blender_bridge.probe_blender(test=True)` (versi ≥ 4.2, uji render Eevee 720p 3 frame,
  tolak GPU software / > 6 dtk/frame) dan `hardware_info()` (GPU, RAM). Hasil uji disimpan di `.blender_probe.json`
  (dipakai `sa.py new` untuk memilih `blender`).
- Diuji di Blender 5.3 (API compositor node group); kode juga menangani API 4.2–4.5 (`scene.node_tree`, `BLENDER_EEVEE_NEXT`).

## Gerak jalan/lari (fisika)
`stickman.js` `gaitPose()` — telapak tumpu bergerak linear ke belakang relatif pinggul (diam di dunia), kaki ayun
diangkat (sinus) & diletakkan di depan (smoothstep), tinggi pinggul = bandul terbalik `sqrt(L² − x²)`, sudut
pinggul/lutut dari IK 2 ruas; lari punya fase melayang (parabola). `controller.js` menghitung fase dari JARAK TEMPUH
`move()` (bukan waktu), sehingga irama langkah mengikuti kecepatan (ease-in/out, berhenti). Blend dari/ke jalan/lari
dikoreksi `groundPose()` agar telapak terendah tetap di tanah. Uji: `sa.py gaittest` (ikut `selftest`).

## Format data
- `words.json`: `[{i, text, start, end, estimated?}]` (detik, global).
- `captions.json`: `[{text, start, end, words:[i], hl?}]`.
- `timeline.json`: hasil build — jangan edit manual; ubah `storyboard.json`.

## Performa (acuan sandbox cloud, Lite3D)
- 1080×1920: ±2.5 dtk proses / 1 dtk video. 720p: ±1.2.
- Adegan dengan ratusan objek/partikel memperlambat; gunakan `seg` kecil dan tekstur statis.

## Memperluas engine
- Prefab baru → `objects/props3d.js` (kembalikan group). Pose baru → `POSES` di `stickman.js`. Transisi baru → `composite()` di `runtime.js`.
- Setelah mengubah engine jalankan `python scripts/sa.py selftest` (sudah termasuk `layertest`).


## Papan karakter, IK tangan, kepala & rambut (revisi Des 2026)

- **`charBoard()` (world.js)** = satu sumber kebenaran posisi papan karakter untuk Three.js, Blender & penempelan benda.
  Papan tegak menghadap kamera (sumbu Y), lalu **ditarik sepanjang sinar kamera→kaki** sejauh `boardPull`
  (default 0.16 × tinggi) dan diperkecil sebanding (`m = (L - pull)/L`) → proyeksi layar identik, tetapi papan lebar
  (0.8 × tinggi) tidak lagi menembus benda di dekat karakter. Penyebab bug lama "wajah muncul-hilang": papan berdiri
  tepat di kaki sehingga sisi kiri/kanannya terpotong sandaran kursi/meja di sebelahnya saat kamera bergerak.
  Blender: papan terlihat tidak melempar bayangan; papan `<id>_sh` di posisi asli (tak terlihat kamera) yang
  melempar bayangan.
- **IK lengan (stickman.js)**: `st.ik = {R:{p,w}, L:{p,w}}` (satuan layar karakter) → `solveArm` 2 ruas (siku ke luar,
  boleh memanjang ≤ 1.35× gaya kartun), dibaurkan dengan pose (`w`). Sumber target: `hold 'both'` (2D),
  `W.attach(..., {hand:'both'})` dan `ch.reach(...)` — dihitung di `W.resolveAttachments` setelah kamera diketahui
  (`boardUnits` memproyeksikan titik dunia ke bidang papan sepanjang sinar kamera).
- **Papan lengan**: bila tangan meraih benda yang lebih dekat ke kamera daripada badan (`armPull`), lengan + benda
  2D di tangan digambar di papan kedua (`part:'arms'`) pada kedalaman target; badan (`part:'body'`) tetap di papan
  utama → tangan tampil di atas kertas/meja, badan tetap tertutup meja. `W.attach 'both'` juga memakai papan lengan
  sedikit di depan benda agar tangan menutupi tepi benda.
- **Kepala `bean`**: superelips (n=2.45), pipi lebih lebar, ubun-ubun lebih sempit (`headPt/headPath`).
- **Rambut padat**: kontur kepala diperbesar (1.05×) dipotong garis tumbuh rambut (`hairline`: poni, pelipis,
  cambang); saat menoleh, belakang kepala (relatif pusat kepala, bukan wajah) tertutup rambut. Gaya `long/bob`
  punya lapisan belakang (`drawHairBack`). Uji: `sa.py holdtest`.
- **Blender**: awan `props.cloud` (sprite `kind:'cloud'`) → mesh kumulus 3D; grading compositor saturasi/kontras;
  path Windows > 260 karakter → kerja Blender di folder temp pendek lalu JPG dipindah ke project.

## Revisi Des 2026 (2): arah hadap kontinu, lengan atas, batas tarikan papan, kedip Blender

- **`charView(front, side)` (stickman.js)** = satu sumber arah hadap untuk 2D, Lite3D, Three.js, Blender & `resolveAttachments`.
  Dulu: `view = front < -0.3 ? 'back' : 'front'` dan `flip = side < 0` → saat kamera melintas di depan karakter, gambar
  CERMIN mendadak (belahan rambut `side`, bayangan rambut/kepala/baju, lencana) dan saat sedikit membelakangi, gambar
  langsung berganti ke tampak belakang (rambut "menutupi muka"). Sekarang:
  `backK` 0..1 (profil → belakang) menggeser wajah keluar tepi kepala (dipotong kontur kepala), memudarkannya di
  akhir, dan menurunkan garis rambut bertahap ke `BACK_HAIR_Y`; tampak belakang dipakai hanya bila `backK ≥ 0.97`
  (gambar sudah nyaris identik). Detail asimetris digambar di bingkai LAYAR (`fl` kompensasi flip). Dua mata → satu
  mata bertahap (`k1`). Uji: `holdtest` → `view_smooth` (kamera mengitari karakter tiap 3°, tidak boleh ada lonjakan
  piksel > 2× tetangganya; logika lama menghasilkan lonjakan 51%).
- **Lengan dipisah per ruas** (`limbSplit`): saat karakter digambar di dua papan (`part:'body'|'arms'`), lengan ATAS ikut
  papan badan (di belakang benda yang dipegang/disentuh), lengan BAWAH + tangan di papan lengan. Dulu seluruh lengan di
  papan depan → lengan atas tampak menembus bungkus/kotak.
- **Batas `boardPull`** (`W.obstacleDist`, world.js): AABB dunia setiap mesh padat (bukan layer 0/decal/plane/wall/
  sprite tetap, bukan benda yang sedang dipegang) yang setinggi badan dan memotong sinar horizontal kaki→kamera; papan
  berhenti 4 cm sebelum benda. Kaki di dalam jejak benda (duduk) diabaikan. Uji: `holdtest` → `board_block`.
- **Blender kedip**: material tembus pandang (`glass/water/tinted`, `opacity<1`) dulu otomatis dua sisi → sisi belakang
  kotak kaca yang berimpit dengan dinding saling berebut kedalaman (z-fighting) dan berkedip antar frame. Sekarang dua
  sisi hanya bila `doubleSided`. `blender_bridge` juga menyalin `blender_render.py` ke folder kerja pendek bila path skill
  > 200 karakter (Windows).

## Revisi Des 2026 (3): wajah selalu depan (gaya referensi)

Pengamatan user pada video referensi: wajah hampir selalu menghadap depan & rambut tidak bergerak walau kamera pindah
angle; tampak belakang jarang dan berupa CUT (saat karakter menengok ke belakang); tampak samping setengah wajah
hampir tidak ada. Transisi bertahap revisi (2) justru membuat mata tampak perlahan setengah hilang.
→ `charView(front, side, mode)`: mode default `'front'` = `turn 0`, tampak belakang bila `front < -0.58` (cut);
mode `'free'` = perilaku bertahap revisi (2). `ch.facing` (controller) memilih mode; dipakai semua backend.
Uji: `holdtest` → `view_front` (kamera ±110°: selisih piksel kepala < 0.3%) & `view_smooth` (mode free).
