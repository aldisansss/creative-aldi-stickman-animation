# Analisis Referensi: 2 video "RicksClips3000" (diberikan Aldi, 5 Des 2026) — acuan mode Blender

Hanya catatan teks. Frame/video referensi TIDAK disimpan di repo (dianalisis lokal dengan ffmpeg lalu dibuang).

Video: taman hiburan & roller coaster (siang → malam → pembukaan) · kapal bajak laut di laut (siang → badai).

| Atribut | Temuan |
|---|---|
| Format | 1080×1920, 30 fps, ±63–65 dtk |
| Gaya | **semi-realistis**: lingkungan 3D ber-PBR (kayu papan bertekstur, logam rangka, rumput tinggi, air laut beriak), cahaya matahari dengan bayangan lembut, GI/AO di sudut, bloom pada lampu hias & bulan, depth of field ringan |
| Karakter | tetap stickman 2D kartun (kepala putih besar, garis hitam tebal) — kontras dengan lingkungan realistis; disinari ringan, tidak pernah gelap total |
| Malam | langit biru tua + bulan, lampu warna-warni berpendar (bloom), rumput gelap; karakter tetap terbaca |
| Kamera | close-up wajah, wide establishing (wahana, kapal), low-angle, dolly mengikuti benda (gerbong, minyak tumpah) |
| Caption | putih tebal + outline, 1–2 kata, ±70% tinggi (sama dengan analisis sebelumnya) |

Implementasi: backend `blender` (docs/SCENE_API.md bagian Blender) — bevel, rumput 3D, AO, bloom, DOF, mist,
material hint (`wood`, `metal`, `water`, `grass`, …), `glow` untuk lampu hias.
