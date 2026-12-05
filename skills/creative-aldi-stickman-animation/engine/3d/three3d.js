// Backend Three.js (WebGL) untuk World yang sama dengan Lite3D.
// three.js dimuat dari /vendor/three.module.js (disediakan server render dari engine/vendor/ atau node_modules/three).
// Jika gagal dimuat, runtime otomatis memakai Lite3D (lihat runtime.js). Status teruji: lihat tests/selftest.py --three.
import { drawStickman } from '../character/stickman.js';
import { cameraBasis } from '../camera/camera3d.js';
import { v3, deg, clamp, hexToRgb } from '../core/math.js';
import { charBoard } from './world.js';

export async function loadThreeBackend() {
  const THREE = await import('/vendor/three.module.js');
  if (!THREE.WebGLRenderer) throw new Error('three.module.js tidak valid');
  const probe = document.createElement('canvas');
  if (!(probe.getContext('webgl2') || probe.getContext('webgl'))) throw new Error('WebGL tidak tersedia');
  return { create: (canvas) => createThree(THREE, canvas), THREE };
}

function createThree(THREE, outCanvas) {
  const W = outCanvas.width, H = outCanvas.height;
  const gl = document.createElement('canvas'); gl.width = W; gl.height = H;
  const renderer = new THREE.WebGLRenderer({ canvas: gl, antialias: true, preserveDrawingBuffer: true, alpha: false });
  renderer.setPixelRatio(1); renderer.setSize(W, H, false);
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  const out = outCanvas.getContext('2d');
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, W / H, 0.05, 500);
  const hemi = new THREE.HemisphereLight(0xffffff, 0x888888, 0.6); scene.add(hemi);
  const sunL = new THREE.DirectionalLight(0xffffff, 1.6); sunL.castShadow = true;
  sunL.shadow.mapSize.set(2048, 2048); Object.assign(sunL.shadow.camera, { left: -15, right: 15, top: 15, bottom: -15, near: 0.5, far: 80 });
  sunL.shadow.camera.updateProjectionMatrix(); sunL.shadow.bias = -0.0008; scene.add(sunL); scene.add(sunL.target);
  const gradData = new Uint8Array([90, 160, 255]);
  const gradMap = new THREE.DataTexture(gradData, 3, 1, THREE.RedFormat); gradMap.minFilter = gradMap.magFilter = THREE.NearestFilter; gradMap.needsUpdate = true;
  const map = new Map();
  let skyKey = null;

  // ---------- Resolusi tekstur DINAMIS (anti-buram) ----------
  // Tekstur kanvas (karakter, sprite, poster/decal, dinding, lantai) dibuat SESUAI ukuran tampilnya di layar setiap
  // frame, bukan ukuran tetap. Sebelumnya karakter selalu 512×640 px → saat close-up diperbesar 4–5× → buram.
  const MAXT = Math.min(4096, renderer.capabilities.maxTextureSize || 4096);
  const MAXTILE = Math.min(2048, MAXT);
  // Catatan kinerja: render headless sering memakai SwiftShader (GPU tiruan di CPU). Mipmap & anisotropic filtering
  // yang murah di GPU asli jadi sangat mahal di sana → hanya dipakai untuk cangkang statis (lantai/dinding).
  const ANISO = Math.min(4, renderer.capabilities.getMaxAnisotropy ? renderer.capabilities.getMaxAnisotropy() : 1);
  const quant = (v, lo, hi) => clamp(Math.ceil(v / 64) * 64, lo, hi);
  // dyn = digambar ulang tiap frame (karakter, sprite, tekstur beranimasi): resolusinya sudah ≈1:1 dengan layar →
  // tanpa mipmap (membuat mipmap tiap frame sangat mahal). Statis: mipmap + anisotropic (hanya cangkang layer 0).
  const newTex = (c, dyn = true, aniso = false) => {
    const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace;
    if (dyn) { tex.generateMipmaps = false; tex.minFilter = THREE.LinearFilter; }
    if (!dyn && aniso) tex.anisotropy = ANISO;
    return tex;
  };
  // ganti ukuran kanvas bila perlu (histeresis agar tidak realokasi tiap frame). Return true bila kanvas baru.
  function fitCanvas(hold, w, h, mat) {
    const cw = hold.c.width, ch = hold.c.height;
    const grow = w > cw * 1.1 || h > ch * 1.1, shrink = w * h < cw * ch * 0.3;
    if (!grow && !shrink) return false;
    const c = document.createElement('canvas'); c.width = w; c.height = h;
    hold.tex.dispose(); hold.c = c; hold.tex = newTex(c, hold.dyn !== false, !!hold.aniso);
    mat.map = hold.tex; mat.needsUpdate = true;
    return true;
  }
  let FPX = H / 2 / Math.tan(deg(22.5)); // piksel layar per meter pada jarak 1 m (diperbarui tiap frame dari fov)
  const camV = new THREE.Vector3(), tmpV = new THREE.Vector3();
  const frustum = new THREE.Frustum(), projM = new THREE.Matrix4(), sph = new THREE.Sphere();
  // apakah bola (pusat p, jari-jari r) terlihat kamera? Benda di luar layar tidak perlu digambar ulang.
  const inView = (p, r) => { sph.center.set(p[0], p[1], p[2]); sph.radius = r; return frustum.intersectsSphere(sph); };
  const textured = []; // daftar objek mesh bertekstur (untuk pass resolusi)
  // Anggaran GAMBAR ULANG per frame (karakter, sprite billboard, tekstur beranimasi digambar ulang tiap frame).
  // Bila kebutuhan total melebihi anggaran, semua diturunkan merata → render tidak pernah melambat drastis
  // (mis. 50 awan billboard dekat kamera). Sprite dibatasi MAXSPR per sisi.
  const DYN_BUDGET = 8e6, ANIM_BUDGET = 6e6, MAXSPR = Math.min(2048, MAXT);
  let dynF = 1;

  const col = (hex) => new THREE.Color().setStyle(typeof hex === 'string' ? hex : '#cccccc');

  function buildMesh(o) {
    const pos = [], colors = [], uvs = [];
    const hasUV = !!(o.texture && o.mesh.uv);
    for (const f of o.mesh.faces) {
      let c = f.color || (f.cap === 'top' && o.params.capColor) || o.color; if (typeof c === 'function') c = o.color;
      const cc = col(c);
      for (let i = 1; i < f.idx.length - 1; i++) {
        for (const vi of [f.idx[0], f.idx[i], f.idx[i + 1]]) {
          pos.push(...o.mesh.verts[vi]); colors.push(cc.r, cc.g, cc.b);
          if (hasUV) { const uv = o.mesh.uv[vi]; uvs.push(uv[0], 1 - uv[1]); }
        }
      }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3));
    if (hasUV) g.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2));
    g.computeVertexNormals();
    let mat;
    const side = o.doubleSided ? THREE.DoubleSide : THREE.FrontSide;
    if (hasUV) return buildTextured(o, g, side);
    {
      mat = (o.emissive || o.flat) ? new THREE.MeshBasicMaterial({ vertexColors: true, side }) : new THREE.MeshToonMaterial({ vertexColors: true, side, gradientMap: gradMap });
    }
    if (o.opacity < 1) { mat.transparent = true; mat.opacity = o.opacity; }
    if (o.decal) { mat.polygonOffset = true; mat.polygonOffsetFactor = -2 - (o.decalOrder || 0); mat.polygonOffsetUnits = -2; }
    const m = new THREE.Mesh(g, mat);
    // Urutan layer: mesh bertekstur memakai material transparan sehingga ikut diurutkan bersama karakter/sprite
    // berdasarkan jarak titik pusat objek. Pusat lantai/dinding sering lebih dekat ke kamera daripada karakter,
    // sehingga lantai tergambar menimpa karakter. Cangkang (layer 0) & decal selalu digambar lebih dulu.
    if (hasUV) m.renderOrder = (o.layer === 0) ? -20 : (o.decal ? -10 : 0);
    m.castShadow = !!o.castShadow; m.receiveShadow = true;
    if (o.outline && !o.smooth && !hasUV) {
      const e = new THREE.LineSegments(new THREE.EdgesGeometry(g, 25), new THREE.LineBasicMaterial({ color: col(typeof o.outline === 'string' ? o.outline : '#1b1b22') }));
      m.add(e);
    }
    return m;
  }

  // Mesh bertekstur. Permukaan DATAR (dinding, lantai, poster tanpa bend) dipecah jadi UBIN ±1–2 m, tiap ubin punya
  // kanvas sendiri yang resolusinya mengikuti ukuran tampil ubin itu → bagian dekat kamera tajam, bagian jauh hemat.
  // Permukaan melengkung (bend) memakai satu kanvas dinamis.
  function buildTextured(o, gFull, side) {
    const [w, h] = o.params.size || [1, 1];
    const ar = o.shape === 'wall' ? Math.hypot(o.params.to[0] - o.params.from[0], o.params.to[1] - o.params.from[1]) / (o.params.h ?? 2.8) : w / h;
    const FW = Math.round(o.texRes * Math.min(2, Math.max(0.5, ar))), FH = Math.round(o.texRes * Math.min(2, Math.max(0.5, 1 / ar)));
    const mkMat = (tex) => {
      const m = (o.emissive || o.flat) ? new THREE.MeshBasicMaterial({ map: tex, side, transparent: true }) : new THREE.MeshToonMaterial({ map: tex, side, gradientMap: gradMap, transparent: true });
      if (o.opacity < 1) m.opacity = o.opacity;
      if (o.decal) { m.polygonOffset = true; m.polygonOffsetFactor = -2 - (o.decalOrder || 0); m.polygonOffsetUnits = -2; }
      return m;
    };
    const order = (o.layer === 0) ? -20 : (o.decal ? -10 : 0);
    const uv = o.mesh.uv, V = o.mesh.verts;
    const find = (a, b) => uv.findIndex((q) => Math.abs(q[0] - a) < 1e-6 && Math.abs(q[1] - b) < 1e-6);
    const i00 = find(0, 0), i10 = find(1, 0), i01 = find(0, 1);
    const flat = !o.params.bend && i00 >= 0 && i10 >= 0 && i01 >= 0 && ['wall', 'plane', 'spriteFixed'].includes(o.shape);
    const node = new THREE.Group();
    const tiles = [];
    const addTile = (geo, u0, v0, u1, v1, lw, lh, center) => {
      const c = document.createElement('canvas'); c.width = Math.max(16, Math.round(FW * (u1 - u0))); c.height = Math.max(16, Math.round(FH * (v1 - v0)));
      const dyn = !o.texStatic, aniso = o.layer === 0;
      const hold = { c, tex: newTex(c, dyn, aniso), dyn, aniso };
      const m = new THREE.Mesh(geo, mkMat(hold.tex));
      m.renderOrder = order; m.castShadow = !!o.castShadow; m.receiveShadow = true;
      node.add(m);
      tiles.push({ mesh: m, hold, u0, v0, u1, v1, lw, lh, center: new THREE.Vector3(...center), drawnT: null });
    };
    if (flat) {
      const P0 = V[i00], Pu = v3.sub(V[i10], V[i00]), Pv = v3.sub(V[i01], V[i00]);
      const Lu = v3.len(Pu), Lv = v3.len(Pv);
      const nu = clamp(Math.ceil(Lu / Math.max(1.0, Lu / 8)), 1, 8), nv = clamp(Math.ceil(Lv / Math.max(1.0, Lv / 8)), 1, 8);
      const P = (u, v) => v3.add(P0, v3.add(v3.mul(Pu, u), v3.mul(Pv, v)));
      // arah normal mengikuti face asli
      const f0 = o.mesh.faces[0].idx.map((i) => V[i]);
      const nOrig = v3.cross(v3.sub(f0[1], f0[0]), v3.sub(f0[2], f0[0]));
      const flip = v3.dot(nOrig, v3.cross(Pu, Pv)) < 0;
      for (let i = 0; i < nu; i++) for (let j = 0; j < nv; j++) {
        const u0 = i / nu, u1 = (i + 1) / nu, v0 = j / nv, v1 = (j + 1) / nv;
        const q = [P(u0, v0), P(u1, v0), P(u1, v1), P(u0, v1)];
        const t2 = [[0, 1], [1, 1], [1, 0], [0, 0]]; // uv three (v dibalik: v mesh 0 = atas kanvas)
        const idx = flip ? [0, 2, 1, 0, 3, 2] : [0, 1, 2, 0, 2, 3];
        const g = new THREE.BufferGeometry();
        g.setAttribute('position', new THREE.Float32BufferAttribute(idx.flatMap((k) => q[k]), 3));
        g.setAttribute('uv', new THREE.Float32BufferAttribute(idx.flatMap((k) => t2[k]), 2));
        g.computeVertexNormals();
        const cen = P((u0 + u1) / 2, (v0 + v1) / 2);
        addTile(g, u0, v0, u1, v1, Lu * (u1 - u0), Lv * (v1 - v0), cen);
      }
    } else {
      gFull.computeBoundingSphere();
      const bs = gFull.boundingSphere;
      addTile(gFull, 0, 0, 1, 1, bs.radius * 2, bs.radius * 2, [bs.center.x, bs.center.y, bs.center.z]);
    }
    o._tiles = { tiles, FW, FH };
    textured.push(o);
    return node;
  }

  // Pass resolusi: hitung ukuran tampil tiap ubin → sesuaikan kanvas → gambar ulang bila perlu.
  const TEX_BUDGET = 40e6; // texel total semua ubin (≈160 MB GPU); di atas itu semua ubin diturunkan merata
  function updateTextures(t) {
    // 1) hitung ukuran yang diinginkan tiap ubin
    const want = [];
    let total = 0;
    for (const o of textured) {
      const node = map.get(o); if (!node || !node.visible) continue;
      const { tiles, FW, FH } = o._tiles;
      for (const tl of tiles) {
        const sc = tl.mesh.matrixWorld.getMaxScaleOnAxis();
        tmpV.copy(tl.center).applyMatrix4(tl.mesh.matrixWorld);
        const ww = tl.lw * sc, wh = tl.lh * sc;
        const dist = Math.max(0.12, tmpV.distanceTo(camV) - 0.5 * Math.hypot(ww, wh));
        const base = [FW * (tl.u1 - tl.u0), FH * (tl.v1 - tl.v0)]; // tidak pernah lebih rendah dari resolusi lama
        const cap = tiles.length > 1 ? MAXTILE : MAXT;
        const w0 = clamp(Math.max(base[0], ww * FPX / dist * 1.15), 32, cap), h0 = clamp(Math.max(base[1], wh * FPX / dist * 1.15), 32, cap);
        want.push({ o, tl, w0, h0, base, cap, FW, FH }); total += w0 * h0;
      }
    }
    const fct = total > TEX_BUDGET ? Math.sqrt(TEX_BUDGET / total) : 1;
    // tekstur beranimasi (texStatic:false) digambar ulang tiap frame → anggaran tambahan
    const animTot = want.filter((q) => !q.o.texStatic).reduce((a, q) => a + q.w0 * q.h0 * fct * fct, 0);
    const fa = animTot > ANIM_BUDGET ? Math.sqrt(ANIM_BUDGET / animTot) : 1;
    // 2) terapkan & gambar ulang bila perlu
    for (const { o, tl, w0, h0, base, cap, FW, FH } of want) {
      {
        const ff = fct * (o.texStatic ? 1 : fa);
        const cw = quant(Math.max(Math.min(base[0], w0), w0 * ff), 32, cap), ch = quant(Math.max(Math.min(base[1], h0), h0 * ff), 32, cap);
        const resized = fitCanvas(tl.hold, cw, ch, tl.mesh.material);
        if (!resized && tl.drawnT !== null && o.texStatic) continue;
        const c = tl.hold.c, x = c.getContext('2d');
        x.setTransform(1, 0, 0, 1, 0, 0); x.clearRect(0, 0, c.width, c.height);
        const sx = c.width / (FW * (tl.u1 - tl.u0)), sy = c.height / (FH * (tl.v1 - tl.v0));
        x.setTransform(sx, 0, 0, sy, -tl.u0 * FW * sx, -tl.v0 * FH * sy);
        o.texture(x, t, o, FW, FH);
        x.setTransform(1, 0, 0, 1, 0, 0);
        tl.hold.tex.needsUpdate = true; tl.drawnT = t;
      }
    }
  }

  function spriteFor(o, pxW, pxH) {
    const c = document.createElement('canvas'); c.width = pxW; c.height = pxH;
    const tex = newTex(c);
    const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, depthWrite: false }));
    sp.center.set(0.5, 0);
    return { sp, c, tex };
  }

  function ensure(o, world) {
    if (map.has(o)) return map.get(o);
    let node;
    if (o.type === 'group') node = new THREE.Group();
    else if (o.type === 'mesh') node = buildMesh(o);
    else if (o.type === 'character') {
      // Karakter = papan TEGAK (hanya berputar di sumbu Y menghadap kamera), sama seperti Lite3D.
      // Papan tegak tidak miring masuk ke lantai/dinding saat kamera menunduk/mendongak, dan menulis depth
      // (alphaTest) sehingga tertutup benar oleh objek di depannya & tidak tertimpa objek di belakangnya.
      const c = document.createElement('canvas'); c.width = 512; c.height = 640;
      const tex = newTex(c);
      const geo = new THREE.PlaneGeometry(1, 1); geo.translate(0, 0.5, 0);
      node = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ map: tex, transparent: true, alphaTest: 0.04, depthWrite: true, side: THREE.DoubleSide }));
      node.userData = { c, tex };
      { // papan LENGAN (IK meraih benda di depan badan) — kedalaman = benda yang diraih
        const ca = document.createElement('canvas'); ca.width = 256; ca.height = 320;
        const ta = newTex(ca);
        const arms = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ map: ta, transparent: true, alphaTest: 0.04, depthWrite: true, side: THREE.DoubleSide }));
        arms.visible = false; arms.userData = { c: ca, tex: ta }; scene.add(arms); node.userData.arms = arms;
      }
      if (o.castShadow) { const b = new THREE.Mesh(new THREE.CircleGeometry(o.ch.height * 0.2, 24), new THREE.MeshBasicMaterial({ color: 0x000000, transparent: true, opacity: world.env.shadow, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1 })); b.rotation.x = -Math.PI / 2; b.scale.y = 0.7; b.renderOrder = -5; node.userData.blob = b; scene.add(b); }
    } else if (o.type === 'sprite') {
      const [w, h] = o.size; const s = spriteFor(o, Math.round(256 * Math.min(4, w / Math.min(w, h))), Math.round(256 * Math.min(4, h / Math.min(w, h)))); node = s.sp; node.userData = s;
      if (o.anchor === 'center') node.center.set(0.5, 0.5);
    } else if (o.type === 'light') {
      const c = document.createElement('canvas'); c.width = c.height = 128; const x = c.getContext('2d');
      const g = x.createRadialGradient(64, 64, 0, 64, 64, 64); const rgb = hexToRgb(o.color);
      g.addColorStop(0, `rgba(${rgb},0.55)`); g.addColorStop(0.35, `rgba(${rgb},0.22)`); g.addColorStop(1, `rgba(${rgb},0)`); x.fillStyle = g; x.fillRect(0, 0, 128, 128);
      node = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), blending: THREE.AdditiveBlending, transparent: true, depthWrite: false, opacity: o.intensity }));
      node.scale.set(o.radius * 2, o.radius * 2, 1);
      const pl = new THREE.PointLight(col(o.color), o.intensity * 2, o.radius * 4); node.add(pl);
    } else if (o.type === 'particles') {
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(new Float32Array(o.count * 3), 3));
      node = new THREE.Points(g, new THREE.PointsMaterial({ color: col(o.color), size: o.size * 2, transparent: true, opacity: o.opacity, depthWrite: false }));
    } else node = new THREE.Group();
    map.set(o, node);
    const parentNode = o.parent ? ensure(o.parent, world) : scene;
    parentNode.add(node);
    return node;
  }

  // profil opsional: set window.__profOn = true → waktu (ms) per bagian terkumpul di window.__prof
  const now = () => performance.now();
  const prof = (k, t0) => { if (window.__profOn) { const P = (window.__prof = window.__prof || {}); P[k] = (P[k] || 0) + now() - t0; } };
  function render(world, pose, t) {
    const env = world.env;
    const tStart = now();
    // langit
    const key = JSON.stringify(typeof env.sky === 'function' ? 'fn' : env.sky);
    if (key !== skyKey) {
      skyKey = key;
      const c = document.createElement('canvas'); c.width = 4; c.height = 256; const x = c.getContext('2d');
      if (typeof env.sky === 'function') { c.width = 512; c.height = 910; env.sky(x, c.width, c.height, 0, pose); }
      else { const g = x.createLinearGradient(0, 0, 0, 256); g.addColorStop(0, env.sky.top); g.addColorStop(1, env.sky.bottom); x.fillStyle = g; x.fillRect(0, 0, 4, 256); }
      const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace; scene.background = tex;
    }
    scene.fog = env.fog ? new THREE.Fog(col(env.fog.color), env.fog.near ?? 10, env.fog.far ?? 40) : null;
    hemi.intensity = env.ambient * 1.3;
    sunL.color = col(env.lightColor);
    const { f, r } = cameraBasis(pose);
    const tgt = pose.target;
    FPX = H / 2 / Math.tan(deg(pose.fov || 45) / 2);
    camV.set(...pose.pos);
    camera.fov = pose.fov || 45; camera.updateProjectionMatrix();
    camera.position.set(...pose.pos);
    { const { u } = cameraBasis(pose); camera.up.set(...u); }
    camera.lookAt(...pose.target); camera.updateMatrixWorld(true);
    frustum.setFromProjectionMatrix(projM.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse));
    const depthOf = (p) => Math.max(0.08, (p[0] - pose.pos[0]) * f[0] + (p[1] - pose.pos[1]) * f[1] + (p[2] - pose.pos[2]) * f[2]);
    const charPx = (o) => { const s = o._state; const h = o.ch.height * (s.scale || 1); return Math.min(16384, (h * 1.15 * FPX) / depthOf([s.pos[0], s.pos[1] + h * 0.5, s.pos[2]])); };
    const sprPx = (o) => { const p = world.worldPos(o); return Math.min(MAXSPR, (Math.max(o.size[0], o.size[1]) * 1.15 * FPX) / depthOf(p)); };
    // pra-hitung kebutuhan piksel gambar-ulang frame ini → faktor anggaran
    {
      let tot = 0;
      for (const o of world.objects) {
        if (o.visible === false) continue;
        if (o.type === 'character' && o._state) { const s = o._state, hh = o.ch.height * (s.scale || 1); if (!inView([s.pos[0], s.pos[1] + hh * 0.6, s.pos[2]], hh)) continue; const hp = charPx(o); tot += Math.min(hp * hp * 0.8, W * H * 1.3); }
        else if (o.type === 'sprite') { if (!inView(world.worldPos(o), Math.max(o.size[0], o.size[1]))) continue; const L = sprPx(o); tot += L * L; }
      }
      dynF = tot > DYN_BUDGET ? Math.sqrt(DYN_BUDGET / tot) : 1;
    }
    sunL.position.set(tgt[0] + env.sun[0] * 30, tgt[1] + env.sun[1] * 30, tgt[2] + env.sun[2] * 30); sunL.target.position.set(tgt[0], tgt[1], tgt[2]);

    for (const o of world.objects) {
      const n = ensure(o, world);
      let vis = o.visible !== false;
      n.visible = vis;
      if (o.type === 'character') {
        const s = o._state; if (!s) continue;
        const tc0 = now();
        const h = o.ch.height * (s.scale || 1);
        // hadapkan papan ke kamera (sumbu Y saja) + kompensasi pemendekan vertikal saat kamera tinggi/rendah.
        // Papan DITARIK ke arah kamera (ukuran layar tetap) agar tidak menembus benda di dekat karakter (charBoard).
        const dx = pose.pos[0] - s.pos[0], dz = pose.pos[2] - s.pos[2];
        const B = s._board || charBoard(pose, s, h, 'three', s.boardPull);
        const k = B.k;
        n.position.set(...B.base);
        n.rotation.set(0, Math.atan2(dx, dz), 0);
        n.scale.set(h * 0.8 * B.m, h * k * B.m, 1);
        const armsN = n.userData.arms;
        if (armsN) armsN.visible = false;
        if (n.userData.blob) { n.userData.blob.visible = vis; n.userData.blob.position.set(s.pos[0], s.pos[1] + 0.006, s.pos[2]); }
        if (!inView([s.pos[0], s.pos[1] + h * k * 0.5, s.pos[2]], h * k * 0.75)) { prof('karakter', tc0); continue; } // di luar layar
        const yaw = deg(s.yaw || 0), fw = [Math.sin(yaw), 0, Math.cos(yaw)];
        const front = -v3.dot(fw, f), side = v3.dot(fw, r), view = front < -0.3 ? 'back' : 'front', turn = clamp(Math.abs(side) * 1.1, 0, 1);
        // Resolusi kanvas karakter = tinggi tampilnya di layar (+15%). Saat close-up ekstrem (lebih besar dari batas
        // tekstur GPU), hanya BAGIAN papan yang terlihat di layar yang digambar (crop) → tetap tajam.
        const FHc = clamp((h * k * FPX) / depthOf([s.pos[0], s.pos[1] + h * 0.5, s.pos[2]]) * 1.15 * dynF, 256, 16384), FWc = FHc * 0.8;
        let u0 = 0, u1 = 1, b0 = 0, b1 = 1; // wilayah papan yang terlihat (u: kiri→kanan, b: bawah→atas)
        // Wilayah papan yang TERLIHAT: grid titik di papan diproyeksikan ke layar; sel yang masuk layar (+margin)
        // menentukan crop. Tidak ada yang terlihat → karakter dilewati (tidak digambar ulang).
        {
          const ang = Math.atan2(dx, dz), rb = [Math.cos(ang), 0, -Math.sin(ang)];
          const NU = 8, NV = 12; let minU = 1, maxU = 0, minB = 1, maxB = 0, any = false;
          for (let a = 0; a <= NU; a++) for (let b = 0; b <= NV; b++) {
            const uu = a / NU, bb = b / NV, x0 = (uu - 0.5) * h * 0.8;
            tmpV.set(s.pos[0] + rb[0] * x0, s.pos[1] + bb * h * k, s.pos[2] + rb[2] * x0).project(camera);
            if (tmpV.z < -1 || tmpV.z > 1 || Math.abs(tmpV.x) > 1.25 || Math.abs(tmpV.y) > 1.25) continue;
            any = true; minU = Math.min(minU, uu); maxU = Math.max(maxU, uu); minB = Math.min(minB, bb); maxB = Math.max(maxB, bb);
          }
          if (!any) { prof('karakter', tc0); continue; }
          u0 = clamp(minU - 1 / NU, 0, 1); u1 = clamp(maxU + 1 / NU, 0, 1); b0 = clamp(minB - 1 / NV, 0, 1); b1 = clamp(maxB + 1 / NV, 0, 1);
        }
        const du = u1 - u0, db = b1 - b0;
        fitCanvas(n.userData, quant(du * FWc, 64, MAXT), quant(db * FHc, 64, MAXT), n.material);
        const { c, tex } = n.userData; const x = c.getContext('2d');
        x.setTransform(1, 0, 0, 1, 0, 0); x.clearRect(0, 0, c.width, c.height);
        const sxc = c.width / (du * FWc), syc = c.height / (db * FHc);
        x.setTransform(sxc, 0, 0, syc, -u0 * FWc * sxc, -(1 - b1) * FHc * syc);
        const sz = FHc * 0.94;
        const st2 = { ...s, turn: view === 'back' ? turn * 0.5 : turn, flip: side < 0, view };
        const split = s.armPull != null && armsN;
        const j = drawStickman(x, FWc / 2, FHc * 0.994, sz, split ? { ...st2, part: 'body' } : st2);
        if (o.ch.extra) o.ch.extra(x, j, s.t, sz);
        x.setTransform(1, 0, 0, 1, 0, 0);
        if (split) {
          const BA = charBoard(pose, s, h, 'three', s.armPull);
          armsN.visible = vis; armsN.position.set(...BA.base); armsN.rotation.set(0, Math.atan2(dx, dz), 0);
          armsN.scale.set(h * 0.8 * BA.m, h * k * BA.m, 1);
          const AH = quant(Math.min(FHc, MAXT), 64, MAXT), AW = quant(AH * 0.8, 64, MAXT);
          fitCanvas(armsN.userData, AW, AH, armsN.material);
          const xa = armsN.userData.c.getContext('2d');
          xa.setTransform(1, 0, 0, 1, 0, 0); xa.clearRect(0, 0, armsN.userData.c.width, armsN.userData.c.height);
          xa.setTransform(armsN.userData.c.width / (AH * 0.8), 0, 0, armsN.userData.c.height / AH, 0, 0);
          drawStickman(xa, AH * 0.4, AH * 0.994, AH * 0.94, { ...st2, part: 'arms' });
          xa.setTransform(1, 0, 0, 1, 0, 0);
          armsN.userData.tex.needsUpdate = true;
        }
        tex.repeat.set(1 / du, 1 / db); tex.offset.set(-u0 / du, -b0 / db);
        tex.needsUpdate = true;
        if (n.userData.blob) { n.userData.blob.visible = vis; n.userData.blob.position.set(s.pos[0], s.pos[1] + 0.006, s.pos[2]); }
        prof('karakter', tc0);
        continue;
      }
      if (o.pos && o.type !== 'particles') n.position.set(...o.pos);
      if (o.rot && o.type !== 'sprite' && o.type !== 'light') { n.rotation.order = 'YXZ'; n.rotation.set(deg(o.rot[0]), deg(o.rot[1]), deg(o.rot[2])); }
      if (o.type === 'mesh' || o.type === 'group') { const s = Array.isArray(o.scale) ? o.scale : [o.scale ?? 1, o.scale ?? 1, o.scale ?? 1]; n.scale.set(...s); }
      if (o.type === 'sprite') {
        const ts0 = now();
        const [w, h] = o.size; n.scale.set(w, h, 1);
        n.material.opacity = o.opacity ?? 1;
        if (!inView(world.worldPos(o), Math.max(w, h))) { prof('sprite', ts0); continue; } // di luar layar: tidak digambar ulang
        const L = quant(sprPx(o) * dynF, 64, MAXSPR), m2 = Math.max(w, h);
        fitCanvas(n.userData, Math.max(16, Math.round(L * w / m2)), Math.max(16, Math.round(L * h / m2)), n.material);
        const { c, tex } = n.userData; const x = c.getContext('2d'); x.clearRect(0, 0, c.width, c.height);
        x.save(); x.scale(c.width / w, c.height / h); x.translate(w / 2, o.anchor === 'center' ? h / 2 : h); o.draw(x, t, o); x.restore();
        tex.needsUpdate = true; n.material.opacity = o.opacity ?? 1;
        prof('sprite', ts0);
      }
      if (o.type === 'particles') {
        const arr = n.geometry.attributes.position.array;
        for (let i = 0; i < o.count; i++) {
          const fr = (k, a, b) => { const h = Math.sin(i * a + o.seed * b) * k; return h - Math.floor(h); };
          const r1 = fr(43758.5453, 12.9898, 78.233), r2 = fr(24634.6345, 39.3468, 11.135), r3 = fr(12345.6789, 73.156, 52.235);
          let age = t - o.start; if (age < 0) { arr.fill(1e4, i * 3, i * 3 + 3); continue; }
          let ph = age / o.life + r1; if (!o.loop && ph >= 1 + r1) { arr.fill(1e4, i * 3, i * 3 + 3); continue; }
          ph %= 1; age = ph * o.life;
          const v = [o.velocity[0] * (0.6 + r3 * 0.8), o.velocity[1] * (0.6 + r2 * 0.8), o.velocity[2] * (0.6 + r1 * 0.8)];
          arr[i * 3] = o.origin[0] + (r2 - 0.5) * o.spread[0] + v[0] * age;
          arr[i * 3 + 1] = o.origin[1] + (r3 - 0.5) * o.spread[1] + v[1] * age + 0.5 * o.gravity * age * age;
          arr[i * 3 + 2] = o.origin[2] + (r1 - 0.5) * o.spread[2] + v[2] * age;
        }
        n.geometry.attributes.position.needsUpdate = true;
      }
    }
    scene.updateMatrixWorld(true);
    const tt0 = now(); updateTextures(t); prof('tekstur', tt0);
    const tg0 = now(); renderer.render(scene, camera); prof('gpu_render', tg0);
    const td0 = now(); out.drawImage(gl, 0, 0); prof('salin_hasil', td0);
    prof('total', tStart);
    if (window.__profOn) { // ringkasan ukuran kanvas yang DIUNGGAH frame ini (debug)
      let up = 0; const parts = [];
      for (const o of world.objects) { const n = map.get(o); if (!n || !n.visible) continue;
        if ((o.type === 'character' || o.type === 'sprite') && n.userData.c) { up += n.userData.c.width * n.userData.c.height; parts.push(o.type[0] + n.userData.c.width + 'x' + n.userData.c.height); } }
      window.__lastUpload = { mpx: +(up / 1e6).toFixed(2), parts: parts.slice(0, 8) };
    }
  }
  // Lepas semua sumber daya GPU adegan ini (konteks WebGL dibatasi browser ±16; adegan lama harus dilepas).
  function dispose() {
    scene.traverse((n) => {
      if (n.geometry) n.geometry.dispose();
      const mats = Array.isArray(n.material) ? n.material : n.material ? [n.material] : [];
      for (const m of mats) { if (m.map) m.map.dispose(); m.dispose(); }
    });
    if (scene.background && scene.background.dispose) scene.background.dispose();
    renderer.dispose(); renderer.forceContextLoss();
    textured.length = 0; map.clear();
  }
  return { render, dispose, kind: 'three' };
}
