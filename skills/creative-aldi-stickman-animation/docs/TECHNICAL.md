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
- Server render memetakan `/vendor/*` ke folder file tersebut. `backend3d:"three"` gagal keras bila three.js tidak ada (agar AI sadar & mencoba instal); `"auto"` diam-diam turun ke Lite3D.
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
- **Lite3D (painter)**: layer 0 digambar dulu, lalu isi diurutkan dari jauh ke dekat. Bila ada isi di SISI SEBERANG
  bidang cangkang dari kamera (mis. karakter di balik dinding), face cangkang itu dinaikkan ke layer isi dan digambar
  tepat setelah isi yang ada di baliknya. Decal ikut layer induknya.
- **Lite3D — karakter menembus benda**: sisi benda yang menembus papan karakter (karakter di kursi/meja/kotak) dipotong
  oleh bidang papan (`splitPoly`): bagian belakang digambar sebelum karakter, bagian depan sesudahnya.
- **Lite3D — sisi besar**: sisi isi (bukan cangkang/decal/bertekstur) yang lebih besar dari `MAX_FACE` (0.5 m) dipecah
  menjadi grid agar urutan painter presisi; outline hanya digambar di tepi asli.
- **Batas yang diketahui (Lite3D)**: dua benda PADAT yang saling menembus tidak dijamin benar (keterbatasan painter's
  algorithm tanpa z-buffer). Three.js benar. Hindari di adegan; uji acak mencatatnya di `known_limit_fails`.
- **Decal melengkung**: `W.sprite({mode:'fixed', bend:{radius, axis}})` melengkungkan bidang mengikuti silinder agar benda
  tempel (jendela, retakan) tidak melayang di permukaan bulat.
- **Uji**: `sa.py layertest` (8 kasus tetap) + `sa.py layerfuzz` (adegan ACAK: lantai/dinding/sekat/kotak/silinder/bola/
  karakter + penghalang di jalur pandang, kamera tinggi/rendah/samping; kebenaran dihitung dengan raycast analitik).
  Keduanya dijalankan oleh `selftest`. Bug layer baru → tambahkan kasus tetap di `tests/layertest.py`, atau perluas
  generator di `tests/layerfuzz.py`. Ulangi kasus gagal dengan `--seed` yang sama.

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
