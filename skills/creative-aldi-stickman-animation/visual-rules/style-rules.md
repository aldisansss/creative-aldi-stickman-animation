# Aturan Visual (versi awal — dari pola referensi Aldi)

> Ini aturan dasar. Bila user memberi referensi/aturan baru, **aturan user yang berlaku** dan file ini diperbarui.

## Pola yang diamati Aldi (wajib diikuti)

1. **Naskah ber-hook** — pembuka memunculkan pertanyaan yang membuat penonton menunggu jawabannya sampai ujung video. Jawaban kadang tersirat, bukan dijelaskan gamblang. (Detail: `script-rules.md`.)
2. **Terlihat 2D, ruang 3D** — karakter & objek bergaya kartun 2D (flat/toon, outline gelap), tetapi lingkungan dan gerak kamera terasa 3D (perspektif, parallax, kamera mengitari objek).
3. **Kamera selalu berpindah angle di lingkungan yang sama** — sesekali diam *sangat sebentar* (0.2–0.5 dtk) untuk memperlihatkan sesuatu, lalu bergerak lagi. Sesekali transisi ke adegan lain.
4. **Bangun lingkungan 3D dulu, baru rancang gerakan kamera** di dalamnya (satu set dipakai untuk beberapa shot).
5. **Gerakan atraktif**: tampilkan objek A → geser ke B (kadang zoom-in beberapa saat) → geser ke C, dst. Pindah adegan = transisi ke adegan baru dengan gerakan kamera yang masih senada (arah gerak berlanjut).
6. **Caption** di sekitar 3/4 area bawah (±70% tinggi layar), muncul **per satu atau dua kata**.

## Pengamatan tambahan dari 5 video referensi (Rick's Clips)

- Format: vertikal 9:16, 720×1280, 30 fps, durasi 57–67 dtk.
- **Karakter**: kepala bulat putih besar (±⅓ tinggi badan) dengan outline hitam tebal, wajah minimal (mata titik/oval, alis tebal ekspresif, mulut garis), tungkai garis hitam tipis, tangan bola kecil, badan "baju" berwarna berbentuk kapsul. Identitas lewat atribut: topi (polisi, beanie, helm), kacamata, rambut, jenggot, warna baju.
- **Ekspresi kuat** per momen cerita (sinis/setengah merem, kaget mata bulat, tertawa mata ^^, panik).
- **Lingkungan** kaya detail & berwarna cerah (ruang tamu, dapur kotak-kotak, eksterior rumah, benteng, padang rumput), pencahayaan hangat; adegan malam bernuansa biru dengan sumber cahaya hangat (lampu, senter).
- **Shot**: banyak low-angle & close-up wajah, close-up objek kunci (kaki sofa, tiket, bola naga), wide establishing untuk lokasi baru, top-down untuk ruangan/ranjang.
- **Ritme**: ganti angle setiap ±1–3 dtk; ganti lokasi mengikuti kalimat cerita.
- **Transisi**: whip/geser cepat dengan motion blur, zoom-through, iris/teropong untuk sudut pandang, dissolve pendek. Durasi 0.25–0.5 dtk.
- **Caption**: putih, sans tebal, outline hitam + bayangan halus, rata tengah, ±70% tinggi layar, 1–2 kata, muncul dengan pop kecil.
- **Efek**: partikel (debu, percikan, hujan), glow cahaya, guncangan kamera saat impact/kejutan.

## Revisi karakter & lingkungan (referensi "RicksClips3000-14JT", 5 Des 2026)

- **Kepala tidak bulat sempurna**: sedikit kotak membulat, pipi lebih lebar (default `headShape:'bean'`).
- **Rambut padat** di setiap tokoh (bukan 3 helai): `short`, `side`, `pompadour` (tokoh licik/bos), `curly`, `long`,
  dll. Warna rambut membedakan tokoh. Topi boleh menutup rambut.
- **Tangan selalu menyentuh benda yang dipegang/diraih**: `hold 'both'` / `W.attach(...,{hand:'both'})` / `ch.reach`.
- **Lingkungan Blender lebih semi-realistis & jenuh**: langit biru pekat, awan 3D, rumput & pohon bergumpal, bayangan
  matahari tegas, kayu/logam bertekstur. Hindari palet pucat/abu kecuali adegan murung/badai.
- **Wajah tidak boleh terpotong** oleh benda di samping/belakang karakter (engine menarik papan karakter ke kamera);
  bila tetap terjadi, beri jarak benda ≥ 0.4 m dari karakter atau naikkan `boardPull`.

## Revisi benda & lingkungan (user, 6 Des 2026)

- **Hanya karakter yang bergaya stickman.** Benda & lingkungan = **semi-realistis**: bentuk 3D padat, proporsi dan
  detail benda nyata, material PBR (`mat`). Tanpa outline hitam tebal, tanpa gambar 2D datar.
- Benda yang dipegang = group 3D (`S.props.hacksaw/hammer/wrench/shovel/phone/mug` atau rakitan sendiri) +
  `W.attach(...)`; **bukan** `hero.hold`. Contoh salah yang dikoreksi user: gergaji digambar 2D bergaya stickman.

## Terjemahan ke engine (default skill)

| Aspek | Default | API |
|---|---|---|
| Rasio/res/fps | 9:16, 1080p, 30 fps | `storyboard.json` |
| Mode | Engine TERKUNCI saat instalasi (`sa.py engine`): Blender Eevee (komputer mumpuni) / Three.js / Lite3D (Claude.ai chat) / 2D. Dilarang diganti saat membuat video tanpa izin user | `backend3d` |
| Durasi adegan | 2–6 dtk (mengikuti kalimat) | `startWord`/`startAt` |
| Shot per adegan | 3–5 key kamera, minimal 1 arc + 1 zoom-in | `cam.shot` / `cam.hold` |
| Hold | 0.2–0.5 dtk | `cam.hold(t, 0.3)` |
| Handheld | selalu aktif (amp 0.02–0.03 m) | default kamera |
| Transisi antar-lokasi | `whip` 0.3–0.4 dtk (arah konsisten), `zoom` saat masuk ke detail/ruang dalam | `transition` |
| Caption | putih + outline hitam, y=0.70, 1–2 kata | `captionStyle` |
| Grading | vignette 0.2–0.3; malam: tint biru 0.18–0.25 | `meta.grade` |

## Checklist visual per adegan
- [ ] Aksi utama jatuh tepat pada kata kuncinya (`S.at`).
- [ ] Kamera bergerak dari subjek A ke B (tidak diam > 0.5 dtk).
- [ ] Ekspresi karakter sesuai emosi kalimat.
- [ ] Objek kunci cerita diperlihatkan close-up minimal sekali.
- [ ] Caption tidak tertutup elemen penting (wajah tidak berada di 64–76% tinggi layar saat close-up, atau geser target kamera).
- [ ] Tidak ada kamera menembus dinding / karakter terpotong tidak sengaja (cek `stills --overview`).
