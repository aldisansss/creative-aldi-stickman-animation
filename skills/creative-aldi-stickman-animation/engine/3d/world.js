// World 3D (scene graph netral-backend). Data yang sama dirender oleh Lite3D (Canvas) atau Three.js.
// Satuan: meter. Sumbu: X kanan, Y atas, Z ke arah kamera default.
// Rotasi dalam DERAJAT [rx, ry, rz], urutan penerapan: Z → X → Y.
import { v3, deg, rng } from '../core/math.js';
import { createCharacter } from '../character/controller.js';
import { drawStickman } from '../character/stickman.js';
import { cameraBasis } from '../camera/camera3d.js';

// konteks kanvas palsu (tanpa menggambar) untuk menghitung posisi sendi stickman
const NOOP = new Proxy(function () {}, { get: (t, k) => (k === 'canvas' ? {} : NOOP), set: () => true, apply: () => NOOP });

let _id = 0;
const nid = (p) => `${p}${++_id}`;

// ---------- mesh generators (lokal) ----------
export function boxMesh(w, h, d, anchor = 'bottom', colors = {}) {
  const y0 = anchor === 'bottom' ? 0 : -h / 2, y1 = y0 + h, x = w / 2, z = d / 2;
  const V = [[-x, y0, -z], [x, y0, -z], [x, y1, -z], [-x, y1, -z], [-x, y0, z], [x, y0, z], [x, y1, z], [-x, y1, z]];
  const c = (k) => colors[k] || colors.sides || colors.all;
  const F = [
    { idx: [4, 5, 6, 7], color: c('front') }, { idx: [1, 0, 3, 2], color: c('back') },
    { idx: [5, 1, 2, 6], color: c('right') }, { idx: [0, 4, 7, 3], color: c('left') },
    { idx: [7, 6, 2, 3], color: colors.top }, { idx: [0, 1, 5, 4], color: colors.bottom },
  ];
  return { verts: V, faces: F };
}

export function planeMesh(w, d, seg = 1, checker = null) {
  const verts = [], faces = [], uv = [];
  const n = Math.max(1, seg | 0);
  for (let j = 0; j <= n; j++) for (let i = 0; i <= n; i++) { verts.push([-w / 2 + (w * i) / n, 0, -d / 2 + (d * j) / n]); uv.push([i / n, j / n]); }
  for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
    const a = j * (n + 1) + i;
    faces.push({ idx: [a + n + 1, a + n + 2, a + 1, a], color: checker ? checker[(i + j) % 2] : undefined });
  }
  return { verts, faces, uv }; // uv per-vertex: u kanan, v=0 di tepi -Z (atas tekstur)
}

export function cylinderMesh(r, h, sides = 14, rTop = null, anchor = 'bottom', caps = true) {
  const rt = rTop ?? r, y0 = anchor === 'bottom' ? 0 : -h / 2, y1 = y0 + h;
  const verts = [], faces = [];
  for (let i = 0; i < sides; i++) {
    const a = (i / sides) * Math.PI * 2;
    verts.push([Math.cos(a) * r, y0, Math.sin(a) * r], [Math.cos(a) * rt, y1, Math.sin(a) * rt]);
  }
  for (let i = 0; i < sides; i++) {
    const a = i * 2, b = ((i + 1) % sides) * 2;
    faces.push({ idx: [a + 1, b + 1, b, a], smoothGroup: 1 }); // CCW dari luar (normal keluar)
  }
  if (caps) {
    if (rt > 0.0001) faces.push({ idx: Array.from({ length: sides }, (_, i) => i * 2 + 1).reverse(), cap: 'top' });
    faces.push({ idx: Array.from({ length: sides }, (_, i) => i * 2), cap: 'bottom' });
  }
  return { verts, faces };
}

export function sphereMesh(r, wSeg = 12, hSeg = 8) {
  const verts = [], faces = [];
  for (let j = 0; j <= hSeg; j++) {
    const th = (j / hSeg) * Math.PI;
    for (let i = 0; i < wSeg; i++) {
      const ph = (i / wSeg) * Math.PI * 2;
      verts.push([Math.sin(th) * Math.cos(ph) * r, Math.cos(th) * r, Math.sin(th) * Math.sin(ph) * r]);
    }
  }
  for (let j = 0; j < hSeg; j++) for (let i = 0; i < wSeg; i++) {
    const a = j * wSeg + i, b = j * wSeg + ((i + 1) % wSeg);
    faces.push({ idx: [a, b, b + wSeg, a + wSeg], smoothGroup: 1 }); // CCW dari luar (normal keluar)
  }
  return { verts, faces };
}

/** Prisma dari poligon 2D (XZ) setinggi h — untuk bentuk bebas (atap, panggung, dsb). */
export function extrudeMesh(points, h) {
  const n = points.length, verts = [], faces = [];
  for (const [x, z] of points) verts.push([x, 0, z], [x, h, z]);
  for (let i = 0; i < n; i++) { const a = i * 2, b = ((i + 1) % n) * 2; faces.push({ idx: [a, a + 1, b + 1, b] }); }
  faces.push({ idx: points.map((_, i) => i * 2 + 1), cap: 'top' });
  faces.push({ idx: points.map((_, i) => i * 2).reverse(), cap: 'bottom' });
  return { verts, faces };
}

// ---------- transform ----------
export function applyTRS(p, o) {
  const s = Array.isArray(o.scale) ? o.scale : [o.scale ?? 1, o.scale ?? 1, o.scale ?? 1];
  let q = [p[0] * s[0], p[1] * s[1], p[2] * s[2]];
  const r = o.rot || [0, 0, 0];
  if (r[2]) q = v3.rotZ(q, deg(r[2]));
  if (r[0]) q = v3.rotX(q, deg(r[0]));
  if (r[1]) q = v3.rotY(q, deg(r[1]));
  return [q[0] + (o.pos?.[0] || 0), q[1] + (o.pos?.[1] || 0), q[2] + (o.pos?.[2] || 0)];
}
export function rotOnly(p, o) {
  const r = o.rot || [0, 0, 0];
  let q = p;
  if (r[2]) q = v3.rotZ(q, deg(r[2]));
  if (r[0]) q = v3.rotX(q, deg(r[0]));
  if (r[1]) q = v3.rotY(q, deg(r[1]));
  return q;
}
export function toWorld(p, o) {
  let q = applyTRS(p, o);
  let par = o.parent;
  while (par) { q = applyTRS(q, par); par = par.parent; }
  return q;
}

// ---------- World ----------
export function createWorld(opts = {}) {
  const W = {
    objects: [],
    byId: {},
    env: {
      sky: opts.sky || { top: '#8fc8ff', bottom: '#e9f4ff' },
      sun: v3.norm(opts.sunDir || [-0.45, 0.8, 0.4]),
      ambient: opts.ambient ?? 0.55,
      lightColor: opts.lightColor || '#ffffff',
      fog: opts.fog || null,          // {color, near, far}
      outline: opts.outline ?? '#1b1b22',
      outlineW: opts.outlineW ?? 2.2, // px pada jarak 1m @1080p (diskalakan)
      shadow: opts.shadow ?? 0.22,    // opasitas bayangan
      toon: opts.toon ?? true,
      grade: opts.grade || null,      // {tint:'#2040a0', amount:0.3, vignette:0.35, glow:[...]}
    },
    updaters: [],
    rand: rng(opts.seed || 7),
  };

  const add = (o) => {
    o.id = o.id || nid(o.type);
    o.visible = o.visible ?? true;
    o.layer = o.layer ?? 1;
    W.objects.push(o); W.byId[o.id] = o;
    if (o.update) W.updaters.push(o);
    o.set = (props) => Object.assign(o, props);
    return o;
  };
  W.get = (id) => (typeof id === 'string' ? W.byId[id] : id);

  const meshObj = (type, mesh, p) => add({
    type: 'mesh', shape: type, mesh,
    pos: p.pos || [0, 0, 0], rot: p.rot || [0, 0, 0], scale: p.scale ?? 1,
    color: p.color || '#cccccc', outline: p.outline ?? true, castShadow: p.castShadow ?? (p.layer ?? 1) > 0,
    doubleSided: p.doubleSided ?? false, emissive: p.emissive ?? false, flat: p.flat ?? false,
    opacity: p.opacity ?? 1, parent: p.parent ? W.get(p.parent) : null, layer: p.layer,
    decal: p.decal ?? false, texture: p.texture || null, texRes: p.texRes || 256, texStatic: p.texStatic ?? true,
    id: p.id, update: p.update, depthBias: p.depthBias || 0, smooth: p.smooth ?? false,
    params: p,
  });

  /** Balok. size:[w,h,d]; anchor 'bottom' (default) → pos = titik tengah dasar. colors:{top,sides,front,...} */
  W.box = (p = {}) => { const [w, h, d] = p.size || [1, 1, 1]; return meshObj('box', boxMesh(w, h, d, p.anchor || 'bottom', p.colors || {}), p); };
  /** Bidang horizontal (lantai). size:[w,d], seg, checker:[c1,c2]. Pakai rot untuk dinding. */
  W.plane = (p = {}) => { const [w, d] = p.size || [10, 10]; return meshObj('plane', planeMesh(w, d, p.seg || (p.checker ? p.checkerN || 8 : 1), p.checker), { layer: 0, castShadow: false, outline: false, doubleSided: true, ...p }); };
  W.cylinder = (p = {}) => meshObj('cylinder', cylinderMesh(p.r ?? 0.5, p.h ?? 1, p.sides || 14, p.rTop ?? null, p.anchor || 'bottom', p.caps ?? true), { smooth: true, ...p });
  W.cone = (p = {}) => meshObj('cone', cylinderMesh(p.r ?? 0.5, p.h ?? 1, p.sides || 14, 0, p.anchor || 'bottom'), { smooth: true, ...p });
  W.sphere = (p = {}) => meshObj('sphere', sphereMesh(p.r ?? 0.5, p.wSeg || 14, p.hSeg || 9), { smooth: true, ...p });
  W.extrude = (p = {}) => meshObj('extrude', extrudeMesh(p.points, p.h ?? 1), p);
  /** Mesh bebas: {verts:[[x,y,z]], faces:[{idx:[..], color}]} */
  W.mesh = (p = {}) => meshObj('custom', p.mesh, p);

  /** Dinding vertikal dari titik a=[x,z] ke b=[x,z]. Bisa diberi texture (wallpaper/jendela) lewat `texture`. */
  W.wall = (p = {}) => {
    const [ax, az] = p.from, [bx, bz] = p.to, h = p.h ?? 2.8, y0 = p.y0 ?? 0;
    const len = Math.hypot(bx - ax, bz - az);
    const yaw = (Math.atan2(-(bz - az), bx - ax) * 180) / Math.PI;
    const seg = p.seg || 1;
    const m = planeMesh(len, h, seg, p.checker);
    // plane XZ → berdiri: putar -90° di X → menjadi XY, normal +Z
    m.verts = m.verts.map(([x, , z]) => [x, -z + h / 2, 0]);
    if (p.flip) m.faces.forEach((f) => f.idx.reverse()); // default normal = sisi kanan arah a→b dilihat dari atas
    return meshObj('wall', m, { layer: 0, castShadow: false, outline: p.outline ?? true, doubleSided: p.doubleSided ?? true, ...p, pos: [(ax + bx) / 2, y0, (az + bz) / 2], rot: [0, yaw, 0] });
  };

  /** Group/empty untuk menggabungkan objek. Anak: {parent: group}. */
  W.group = (p = {}) => add({ type: 'group', pos: p.pos || [0, 0, 0], rot: p.rot || [0, 0, 0], scale: p.scale ?? 1, parent: p.parent ? W.get(p.parent) : null, id: p.id, update: p.update, layer: p.layer ?? 1, visible: p.visible });

  /**
   * Sprite 2D di ruang 3D (gaya "2D tapi 3D").
   * draw(ctx, t, o): ctx sudah ditranslasi ke anchor & diskalakan sehingga 1 unit = 1 meter (y ke bawah).
   * mode: 'billboard' (selalu menghadap kamera) | 'fixed' (bidang tetap, pakai rot) — fixed dirender sebagai plane bertekstur.
   */
  W.sprite = (p = {}) => {
    if (p.mode === 'fixed') {
      const [w, h] = p.size || [1, 1];
      const m = planeMesh(w, h, p.seg || (p.bend ? 16 : 4));
      m.verts = m.verts.map(([x, , z]) => [x, -z + (p.anchor === 'center' ? 0 : h / 2), 0]);
      // bend: tempelkan bidang ke permukaan SILINDER (badan pesawat, tiang, tong) agar tidak melayang.
      // bend = { radius, axis:'x'|'y' } — axis = sumbu lokal yang SEJAJAR sumbu silinder. Bidang menyentuh
      // permukaan di titik tengahnya (pos) dan melengkung ke belakang (−Z lokal) mengikuti jari-jari.
      if (p.bend) {
        const R = p.bend.radius ?? p.bend, ax = p.bend.axis || 'x', yc = p.anchor === 'center' ? 0 : h / 2;
        m.verts = m.verts.map(([x, y]) => {
          if (ax === 'x') { const th = (y - yc) / R; return [x, yc + R * Math.sin(th), R * (Math.cos(th) - 1)]; }
          const th = x / R; return [R * Math.sin(th), y, R * (Math.cos(th) - 1)];
        });
      }
      m.faces.forEach((f) => f.idx.reverse());
      const drawFn = p.draw;
      return meshObj('spriteFixed', m, {
        doubleSided: true, outline: false, castShadow: false, flat: true, ...p,
        texture: (ctx, t, o, W2, H2) => { ctx.save(); ctx.scale(W2 / w, H2 / h); ctx.translate(w / 2, h); drawFn(ctx, t, o); ctx.restore(); },
        texRes: p.texRes || 512,
      });
    }
    return add({ type: 'sprite', pos: p.pos || [0, 0, 0], size: p.size || [1, 1], anchor: p.anchor || 'bottom', draw: p.draw, parent: p.parent ? W.get(p.parent) : null, id: p.id, update: p.update, castShadow: p.castShadow ?? false, layer: p.layer ?? 1, depthBias: p.depthBias || 0, fog: p.fog ?? true, opacity: p.opacity ?? 1 });
  };

  /** Karakter stickman (billboard yang tahu arah hadap). opts = createCharacter opts + height (meter). */
  W.character = (opts = {}) => {
    const ch = createCharacter({ height: 1.7, ...opts });
    add({ type: 'character', ch, id: ch.id, layer: 1, castShadow: opts.shadow !== false, depthBias: opts.depthBias || 0, parent: opts.parent ? W.get(opts.parent) : null });
    W.byId[ch.id].pos = ch.pos;
    return ch;
  };

  /** Cahaya titik (glow + memengaruhi grading lokal). */
  W.light = (p = {}) => add({ type: 'light', pos: p.pos || [0, 2, 0], color: p.color || '#ffd27a', radius: p.radius ?? 1.5, intensity: p.intensity ?? 0.8, parent: p.parent ? W.get(p.parent) : null, id: p.id, update: p.update, layer: 2 });

  /** Partikel sederhana deterministik (debu, percikan, hujan). */
  W.particles = (p = {}) => add({ type: 'particles', layer: p.layer ?? 2, count: p.count || 60, seed: p.seed || 3, origin: p.origin || [0, 1, 0], spread: p.spread || [2, 2, 2], color: p.color || '#ffffff', size: p.size || 0.03, life: p.life || 1.5, start: p.start ?? 0, velocity: p.velocity || [0, 1, 0], gravity: p.gravity ?? -2, kind: p.kind || 'dot', id: p.id, opacity: p.opacity ?? 1, loop: p.loop ?? true, fade: p.fade ?? true });

  W.update = (t) => {
    for (const o of W.updaters) o.update(t, o, W);
    for (const o of W.objects) if (o.type === 'character') { const s = o.ch.state(t); o.pos = s.pos; o._state = s; o.visible = s.visible; }
  };

  /** Posisi dunia objek (memperhitungkan parent). */
  W.worldPos = (o, offset = [0, 0, 0]) => {
    o = W.get(o);
    if (!o) return offset;
    if (o.kind === 'character') o = W.byId[o.id];
    const base = o.type === 'character' ? o.pos : o.pos || [0, 0, 0];
    let q = v3.add(base, offset);
    let par = o.parent;
    while (par) { q = applyTRS(q, par); par = par.parent; }
    return q;
  };
  /**
   * Tempelkan benda 3D ke TANGAN karakter: posisinya dihitung ulang setiap frame dari pose + sudut kamera,
   * sehingga benda selalu ikut tangan (tidak pernah melayang). Benda harus objek tingkat atas (tanpa parent).
   * opts: { hand:'R'|'L'|'both', offset:[x,y,z] (meter, dunia), from, to (detik lokal; di luar rentang benda disembunyikan) }
   */
  W.attachments = [];
  W.attach = (obj, ch, opts = {}) => { obj = W.get(obj); W.attachments.push({ obj, ch, hand: opts.hand || 'R', offset: opts.offset || [0, 0, 0], from: opts.from, to: opts.to }); return obj; };
  /** Dipanggil runtime setelah kamera diketahui (sebelum render). kind = 'three' | 'lite'. */
  W.resolveAttachments = (pose, kind, t) => {
    if (!W.attachments.length) return;
    const { f, r } = cameraBasis(pose);
    for (const a of W.attachments) {
      const rec = W.byId[a.ch.id]; const s = rec && rec._state;
      if (!s) continue;
      const on = (a.from == null || t >= a.from) && (a.to == null || t <= a.to) && s.visible !== false;
      a.obj.visible = on;
      if (!on) continue;
      // arah hadap relatif kamera — sama persis dengan backend
      const yaw = deg(s.yaw || 0), fw = [Math.sin(yaw), 0, Math.cos(yaw)];
      const front = -v3.dot(fw, f), side = v3.dot(fw, r), view = front < -0.3 ? 'back' : 'front';
      const turn = Math.min(1, Math.abs(side) * 1.1);
      const j = drawStickman(NOOP, 0, 0, 1, { ...s, turn: view === 'back' ? turn * 0.5 : turn, flip: side < 0, view });
      const hp = a.hand === 'L' ? j.handL : a.hand === 'both' ? [(j.handR[0] + j.handL[0]) / 2, (j.handR[1] + j.handL[1]) / 2] : j.handR;
      if (!hp) continue;
      const h = a.ch.height * (s.scale || 1), pos = s.pos;
      const dx = pose.pos[0] - pos[0], dz = pose.pos[2] - pos[2], L = Math.hypot(dx, dz) || 1e-6;
      const nb = [dx / L, 0, dz / L], rb = [nb[2], 0, -nb[0]];
      const elev = Math.atan2(Math.abs(pose.pos[1] - (pos[1] + h * 0.5)), L);
      // tinggi tampil papan karakter: Three.js = 1/max(0.74,cos), Lite3D = tegak di layar (≈1/cos)
      const k = 1 / Math.max(kind === 'three' ? 0.74 : 0.3, Math.cos(elev));
      // Three.js menggambar stickman setinggi 0.94 papan; Lite3D setinggi penuh
      const g = kind === 'three' ? 0.94 : 1;
      // sedikit di depan papan (ke arah kamera) agar benda tampil DI tangan, bukan di belakangnya
      a.obj.pos = [pos[0] + rb[0] * hp[0] * h * g + nb[0] * 0.04 * h + a.offset[0], pos[1] - hp[1] * h * g * k + a.offset[1], pos[2] + rb[2] * hp[0] * h * g + nb[2] * 0.04 * h + a.offset[2]];
    }
  };
  return W;
}
