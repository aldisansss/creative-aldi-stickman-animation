// Stickman renderer (Canvas 2D). Dipakai oleh engine 2D, engine 3D Lite (billboard), dan backend Three.js (CanvasTexture).
// Unit lokal: tinggi karakter ≈ 1.0, kaki di y=0, sumbu y canvas ke bawah.
// Semua sudut pose dalam DERAJAT. Sudut tungkai diukur dari arah "lurus ke bawah";
// positif = berputar ke kanan layar (untuk karakter yang menghadap kanan / depan).
import { deg, lerp, noise1, shade } from '../core/math.js';

export const DEFAULT_STYLE = {
  headR: 0.19,        // radius kepala (relatif tinggi 1)
  torsoLen: 0.29,
  torsoW: 0.2,
  upperArm: 0.15, foreArm: 0.15,
  thigh: 0.19, shin: 0.18,
  line: '#141414',    // warna garis/outline
  lineW: 0.022,       // tebal garis tungkai (relatif tinggi)
  outlineW: 0.012,    // tebal outline kepala/badan (lebih tipis dari garis tungkai agar tidak terlihat berat)
  skin: '#ffffff',    // warna kepala
  body: 'shirt',      // 'shirt' (badan berwarna) | 'stick' (garis klasik)
  shirt: '#2fa39a',
  shirtShade: true,
  belt: null,         // warna sabuk, mis. '#1a1a1a'
  buckle: null,       // warna gesper, mis. '#f2c230'
  hands: 'ball',      // 'ball' | 'none'
  handColor: '#141414',
  feet: '#141414',
  hat: null,          // null | 'cap' | 'beanie' | 'helmet' | 'tophat' | 'headband' | 'bandana'
  hatColor: '#2848a8',
  hatAccent: '#f2c230',
  hair: null,         // null | 'tuft' | 'spiky' | 'bun' | 'bob' | 'messy'
  hairColor: '#8a5a2b',
  glasses: false,
  beard: null,        // null | 'full' | 'stubble' | 'mustache'
  beardColor: '#3a2618',
  cheeks: false,      // pipi merona
  badge: null,        // warna lencana di dada
  backpack: null,     // warna tas punggung
  scale: 1,
};

// ---------------- Pose library ----------------
// Kunci pose: armR/armL = [bahu, siku], legR/legL = [pinggul, lutut], lean, headTilt, bodyY, squash
const P = (o) => ({ armR: [14, 8], armL: [-14, -8], legR: [5, 0], legL: [-5, 0], lean: 0, headTilt: 0, bodyY: 0, squash: 1, ...o });

export const POSES = {
  idle: P({}),
  stand: P({ armR: [6, 4], armL: [-6, -4], legR: [3, 0], legL: [-3, 0] }),
  point: P({ armR: [92, 0], armL: [-10, -6], headTilt: 4 }),
  pointUp: P({ armR: [165, 0], armL: [-12, -8] }),
  wave: P({ armR: [140, 35], armL: [-12, -8] }),
  cheer: P({ armR: [155, 15], armL: [-155, -15], legR: [12, 0], legL: [-12, 0] }),
  shrug: P({ armR: [55, -115], armL: [-55, 115], headTilt: 8 }),
  think: P({ armR: [25, 150], armL: [-35, -100], headTilt: -8 }),
  handsHips: P({ armR: [45, -95], armL: [-45, 95], legR: [10, 0], legL: [-10, 0] }),
  scared: P({ armR: [130, 70], armL: [-130, -70], legR: [16, -10], legL: [-16, 10], lean: -6, bodyY: 0.02 }),
  surprised: P({ armR: [120, 20], armL: [-120, -20], legR: [8, 0], legL: [-8, 0], bodyY: -0.01 }),
  laugh: P({ armR: [30, 80], armL: [-30, -80], lean: -10, headTilt: -12 }),
  sad: P({ armR: [6, 0], armL: [-6, 0], lean: 8, headTilt: 14, bodyY: 0.01 }),
  carry: P({ armR: [80, 20], armL: [70, 25] }),
  push: P({ armR: [85, -10], armL: [78, -5], legR: [25, 0], legL: [-30, 20], lean: 18 }),
  reach: P({ armR: [100, 0], armL: [-20, -10], lean: 10 }),
  sit: P({ armR: [25, 40], armL: [20, 45], legR: [92, -95], legL: [88, -92], bodyY: 0.17 }),
  crouch: P({ armR: [40, 50], armL: [-30, -40], legR: [70, -130], legL: [-55, 120], bodyY: 0.13 }),
  sneak: P({ armR: [60, 60], armL: [40, 70], legR: [30, -40], legL: [-25, 30], lean: 22, bodyY: 0.05 }),
  facepalm: P({ armR: [150, 150], armL: [-14, -8], headTilt: 15 }),
  angry: P({ armR: [30, 60], armL: [-30, -60], legR: [12, 0], legL: [-12, 0], lean: 6 }),
  holdUp: P({ armR: [125, 40], armL: [-14, -8] }), // mengangkat benda/tiket
  lieDown: P({ armR: [170, 0], armL: [-170, 0], legR: [2, 0], legL: [-2, 0] }),
};

// ---------------- Gait (jalan/lari) berbasis fisika ----------------
// Telapak kaki yang menapak DIAM di tanah (tidak meluncur), kaki ayun diangkat lalu diletakkan di depan, pinggul
// naik-turun seperti bandul terbalik (tertinggi saat kaki tumpu tegak), sudut lutut dihitung dengan IK 2 ruas.
// Satuan: tinggi karakter = 1. Fase langkah idealnya dihitung dari JARAK TEMPUH (controller.js) → langkah selalu
// sesuai kecepatan pindah karakter.
const LEG_T = 0.19, LEG_S = 0.18, LEG = LEG_T + LEG_S; // = DEFAULT_STYLE.thigh + shin
export const GAIT = {
  walk: { step: 0.30, stance: 0.5, lift: 0.07, reach: 0.985, arm: 22, elbow: 12, lean: 4 },
  run: { step: 0.40, stance: 0.34, lift: 0.17, reach: 0.93, arm: 52, elbow: 85, lean: 13, hop: 0.03 },
};
/** Jarak tempuh satu siklus langkah penuh (kiri+kanan) untuk tinggi karakter `height`. */
export function gaitStride(name, height = 1) {
  const g = GAIT[name]; if (!g) return 0;
  return (name === 'walk' ? 2 * g.step : g.step / g.stance) * height;
}
function legIK(fx, fy) {
  const d = Math.max(1e-4, Math.min(Math.hypot(fx, fy), LEG * 0.9995));
  const phi = Math.atan2(fx, fy);
  const al = Math.acos(Math.max(-1, Math.min(1, (LEG_T * LEG_T + d * d - LEG_S * LEG_S) / (2 * LEG_T * d))));
  const a1 = phi + al; // lutut ke depan
  const kx = Math.sin(a1) * LEG_T, ky = Math.cos(a1) * LEG_T;
  const b = Math.atan2(fx - kx, fy - ky);
  return [(a1 * 180) / Math.PI, ((b - a1) * 180) / Math.PI];
}
const smooth = (u) => u * u * (3 - 2 * u);
function footAt(g, q) { // q = fase kaki 0..1 (0 = mulai menapak)
  if (q < g.stance) return { x: g.step / 2 - g.step * (q / g.stance), lift: 0, stance: true };
  const u = (q - g.stance) / (1 - g.stance);
  return { x: -g.step / 2 + g.step * smooth(u), lift: g.lift * Math.sin(Math.PI * u), stance: false, u };
}
export function gaitPose(name, phase) {
  const g = GAIT[name];
  const p = ((phase % 1) + 1) % 1;
  const R = footAt(g, p), L = footAt(g, (p + 0.5) % 1);
  const Lr = LEG * g.reach;
  let hip;
  const st = [R, L].filter((f) => f.stance);
  if (st.length) hip = Math.min(...st.map((f) => Math.sqrt(Math.max(0, Lr * Lr - f.x * f.x))));
  else { // fase melayang (lari): lintasan parabola di atas tinggi saat lepas landas
    const h0 = Math.sqrt(Lr * Lr - (g.step / 2) ** 2);
    const fq = ((p % 0.5) - g.stance) / (0.5 - g.stance);
    hip = h0 + (g.hop || 0) * Math.sin(Math.PI * Math.max(0, Math.min(1, fq)));
  }
  const half = g.step / 2;
  return P({
    legR: legIK(R.x, hip - R.lift), legL: legIK(L.x, hip - L.lift),
    armR: [-(R.x / half) * g.arm, g.elbow], armL: [-(L.x / half) * g.arm, name === 'run' ? g.elbow : -g.elbow],
    bodyY: LEG - hip, lean: g.lean, headTilt: (hip - Lr) * 30,
  });
}

/** Koreksi kontak tanah: geser bodyY agar telapak TERENDAH tepat di tanah (dipakai saat blend dari/ke jalan/lari). */
export function groundPose(p) {
  const D = Math.PI / 180;
  const fy = (a) => Math.cos(a[0] * D) * LEG_T + Math.cos((a[0] + a[1]) * D) * LEG_S; // jarak pinggul → telapak (ke bawah)
  const low = -LEG + (p.bodyY || 0) + Math.max(fy(p.legR), fy(p.legL));
  return { ...p, bodyY: (p.bodyY || 0) - low };
}

// Pose prosedural (bergantung waktu). phase (opsional, siklus) = fase langkah dari jarak tempuh (controller).
export function proceduralPose(name, t, speed = 1, phase = null) {
  const ph = t * speed * Math.PI * 2;
  if (name === 'walk' || name === 'run') return gaitPose(name, phase ?? t * speed);
  if (name === 'talk') {
    return P({ armR: [28 + Math.sin(ph * 0.7) * 22, 40 + Math.sin(ph * 1.3) * 25], armL: [-16, -10], headTilt: Math.sin(ph * 0.5) * 4 });
  }
  if (name === 'panic') {
    return P({ armR: [140 + Math.sin(ph * 2.2) * 25, 40], armL: [-140 + Math.sin(ph * 2.2 + 1) * 25, -40], legR: [Math.sin(ph * 2) * 20, -20], legL: [-Math.sin(ph * 2) * 20, 20], bodyY: -Math.abs(Math.sin(ph * 2)) * 0.03 });
  }
  if (name === 'laughHard') {
    return P({ armR: [30, 85], armL: [-30, -85], lean: -12 + Math.sin(ph * 3) * 5, headTilt: -14 + Math.sin(ph * 3) * 6, bodyY: Math.abs(Math.sin(ph * 3)) * 0.015 });
  }
  if (name === 'drill' || name === 'work') {
    return P({ armR: [80 + Math.sin(ph * 3) * 8, 10], armL: [70 + Math.sin(ph * 3 + 1) * 8, 20], lean: 8 + Math.sin(ph * 3) * 2 });
  }
  return POSES[name] || POSES.idle;
}

export function blendPose(a, b, k) {
  const o = {};
  for (const key of Object.keys(a)) {
    const va = a[key], vb = b[key] ?? va;
    o[key] = Array.isArray(va) ? va.map((v, i) => lerp(v, vb[i], k)) : lerp(va, vb, k);
  }
  return o;
}

// ---------------- Drawing ----------------
function limb(ctx, x, y, a1, a2, l1, l2) {
  const r1 = deg(a1), r2 = deg(a1 + a2);
  const ex = x + Math.sin(r1) * l1, ey = y + Math.cos(r1) * l1;
  const hx = ex + Math.sin(r2) * l2, hy = ey + Math.cos(r2) * l2;
  ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(ex, ey); ctx.lineTo(hx, hy); ctx.stroke();
  return { elbow: [ex, ey], end: [hx, hy] };
}

function roundRect(ctx, x, y, w, h, r) {
  r = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath();
}

/**
 * Gambar stickman.
 * @param ctx CanvasRenderingContext2D
 * @param x,y posisi KAKI di layar (px)
 * @param size tinggi karakter dalam px
 * @param st state: { pose, style, expr:{eyes,mouth,brows}, turn(-1..1), view:'front'|'back', flip, t, talking, blink }
 * @returns joints dalam px (head, handR, handL, chest, ...)
 */
export function drawStickman(ctx, x, y, size, st = {}) {
  const S = { ...DEFAULT_STYLE, ...(st.style || {}) };
  const pose = st.pose || POSES.idle;
  const t = st.t || 0;
  const turn = st.turn || 0;
  const back = st.view === 'back';
  const u = size * (S.scale || 1);
  ctx.save();
  ctx.translate(x, y);
  if (st.flip) ctx.scale(-1, 1);
  if (st.rotate) ctx.rotate(st.rotate);
  ctx.scale(u, u * (pose.squash || 1));
  ctx.lineCap = 'round'; ctx.lineJoin = 'round';

  const legLen = S.thigh + S.shin;
  const bob = (pose.bodyY || 0);
  const hipY = -legLen + bob;
  ctx.translate(0, hipY);
  // breathing idle
  const breath = Math.sin(t * 2.4) * 0.004;
  const lean = deg(pose.lean || 0);

  // --- legs (tidak ikut lean) ---
  ctx.strokeStyle = S.line; ctx.lineWidth = S.lineW;
  const legGap = 0.045;
  const lR = limb(ctx, legGap, 0, pose.legR[0], pose.legR[1], S.thigh, S.shin);
  const lL = limb(ctx, -legGap, 0, pose.legL[0], pose.legL[1], S.thigh, S.shin);
  // feet
  ctx.fillStyle = S.feet;
  for (const [L, sgn] of [[lR, 1], [lL, -1]]) {
    ctx.beginPath();
    const fx = L.end[0] + (turn !== 0 ? Math.sign(turn) * 0.02 : sgn * 0.012);
    ctx.ellipse(fx, L.end[1] - 0.005, 0.04, 0.022, 0, 0, Math.PI * 2); ctx.fill();
  }

  // --- upper body (ikut lean) ---
  ctx.save();
  ctx.rotate(lean);
  const torsoTop = -S.torsoLen + breath;
  const shoulderY = torsoTop + 0.06;
  const shoulderX = S.body === 'shirt' ? S.torsoW * 0.42 : 0.0;

  const drawArm = (side) => {
    const a = side > 0 ? pose.armR : pose.armL;
    ctx.strokeStyle = S.line; ctx.lineWidth = S.lineW;
    const L = limb(ctx, side * shoulderX, shoulderY, a[0], a[1], S.upperArm, S.foreArm);
    if (S.hands === 'ball') { ctx.fillStyle = S.handColor; ctx.beginPath(); ctx.arc(L.end[0], L.end[1], 0.026, 0, Math.PI * 2); ctx.fill(); }
    return L;
  };
  // back arm first when turned, else draw both after torso
  const backSide = turn >= 0 ? -1 : 1;
  let aBack = null;
  if (Math.abs(turn) > 0.3) aBack = drawArm(backSide);

  // torso
  if (S.body === 'shirt') {
    const w = S.torsoW * (1 - Math.abs(turn) * 0.25);
    roundRect(ctx, -w / 2, torsoTop, w, S.torsoLen + 0.02, w * 0.45);
    ctx.fillStyle = S.shirt; ctx.fill();
    if (S.shirtShade) { // bayangan sel sisi kanan
      ctx.save(); ctx.clip();
      ctx.fillStyle = shade(S.shirt, 0.78);
      ctx.fillRect(w * 0.18, torsoTop - 0.05, w, S.torsoLen + 0.1);
      ctx.restore();
    }
    ctx.lineWidth = S.outlineW; ctx.strokeStyle = S.line; ctx.stroke();
    if (S.backpack && !back) { /* tali tas */ ctx.lineWidth = 0.012; ctx.beginPath(); ctx.moveTo(-w * 0.3, torsoTop + 0.02); ctx.lineTo(-w * 0.3, torsoTop + S.torsoLen * 0.7); ctx.stroke(); }
    if (S.belt) {
      ctx.fillStyle = S.belt; ctx.fillRect(-w / 2 + 0.004, -0.045, w - 0.008, 0.035);
      if (S.buckle) { ctx.fillStyle = S.buckle; ctx.fillRect(-0.018 + turn * 0.04, -0.047, 0.036, 0.039); }
    }
    if (S.badge && !back) {
      ctx.fillStyle = S.badge; ctx.beginPath();
      const bx = w * 0.18 + turn * 0.03, by = torsoTop + 0.1;
      for (let i = 0; i < 10; i++) { const r = i % 2 ? 0.012 : 0.026, an = (i / 10) * Math.PI * 2 - Math.PI / 2; ctx.lineTo(bx + Math.cos(an) * r, by + Math.sin(an) * r); }
      ctx.closePath(); ctx.fill();
    }
  } else {
    ctx.strokeStyle = S.line; ctx.lineWidth = S.lineW;
    ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(0, torsoTop); ctx.stroke();
  }

  let aR, aL;
  if (Math.abs(turn) > 0.3) { const front = drawArm(-backSide); if (backSide > 0) { aR = aBack; aL = front; } else { aL = aBack; aR = front; } }
  else { aR = drawArm(1); aL = drawArm(-1); }

  // benda di tangan (2D, selalu menempel ke tangan). hold = objek atau ARRAY objek:
  // { hand:'R'|'L'|'both', draw(ctx,{t,u}), from?, to? }  — 'both' = di tengah kedua tangan; from/to = detik lokal
  for (const hd of (Array.isArray(st.hold) ? st.hold : st.hold ? [st.hold] : [])) {
    if ((hd.from != null && t < hd.from) || (hd.to != null && t > hd.to)) continue;
    const at = hd.hand === 'L' ? aL.end : hd.hand === 'both' ? [(aR.end[0] + aL.end[0]) / 2, (aR.end[1] + aL.end[1]) / 2] : aR.end;
    ctx.save(); ctx.translate(at[0], at[1]);
    hd.draw(ctx, { t, u: 1 });
    ctx.restore();
  }

  // --- head ---
  const hr = S.headR;
  ctx.save();
  ctx.translate(0, torsoTop - hr * 0.82);
  ctx.rotate(deg(pose.headTilt || 0));
  drawHead(ctx, hr, S, { ...st, turn, back, t });
  ctx.restore();
  ctx.restore(); // lean

  ctx.restore();
  // joints (px) untuk menempelkan benda — termasuk rotasi lean badan atas (lengan & kepala ikut condong)
  const cl = Math.cos(lean), sl = Math.sin(lean);
  const toPxRaw = (p) => [x + (st.flip ? -1 : 1) * p[0] * u, y + (p[1] + hipY) * u * (pose.squash || 1)];
  const toPx = (p) => toPxRaw([p[0] * cl - p[1] * sl, p[0] * sl + p[1] * cl]);
  return {
    feet: [x, y],
    hip: toPxRaw([0, 0]),
    chest: toPx([0, -S.torsoLen * 0.6]),
    head: toPx([0, -S.torsoLen - hr * 0.82]),
    handR: aR ? toPx(aR.end) : null,
    handL: aL ? toPx(aL.end) : null,
    headR: hr * u,
  };
}

function drawHead(ctx, r, S, st) {
  const { turn, back, t } = st;
  const lw = S.outlineW * 1.1;
  // rambut belakang (bob/bun)
  ctx.strokeStyle = S.line; ctx.lineWidth = lw;
  if (S.hair === 'bun') { ctx.fillStyle = S.hairColor; ctx.beginPath(); ctx.arc(-turn * r * 0.5, -r * 1.02, r * 0.32, 0, Math.PI * 2); ctx.fill(); ctx.stroke(); }
  if (S.hair === 'bob') { ctx.fillStyle = S.hairColor; ctx.beginPath(); ctx.ellipse(0, r * 0.05, r * 1.12, r * 1.05, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke(); }
  // kepala
  ctx.beginPath(); ctx.ellipse(0, 0, r, r * 0.97, 0, 0, Math.PI * 2);
  ctx.fillStyle = S.skin; ctx.fill();
  // shading sel halus
  ctx.save(); ctx.clip();
  ctx.fillStyle = 'rgba(120,130,160,0.13)';
  ctx.beginPath(); ctx.ellipse(r * 0.35, r * 0.25, r * 0.9, r * 0.9, 0, 0, Math.PI * 2); ctx.ellipse(r * 0.05, -r * 0.05, r * 1.0, r * 1.0, 0, 0, Math.PI * 2, true); ctx.fill('evenodd');
  ctx.restore();
  ctx.beginPath(); ctx.ellipse(0, 0, r, r * 0.97, 0, 0, Math.PI * 2); ctx.stroke();

  if (back) { drawHat(ctx, r, S, 0, true); if (S.hair && S.hair !== 'bob') drawHair(ctx, r, S, 0, true); return; }

  const fx = turn * r * 0.42; // pergeseran fitur wajah
  const ex = r * 0.36 * (1 - Math.abs(turn) * 0.35);
  const e = st.expr || {};
  // blink otomatis deterministik
  const blinkPhase = (t * 0.31 + (st.seed || 0) * 0.17) % 1;
  const blinking = st.blink !== false && blinkPhase > 0.965;
  const eyes = blinking ? 'closed' : e.eyes || 'normal';
  ctx.fillStyle = S.line; ctx.strokeStyle = S.line;
  const eyeY = -r * 0.05;
  const oneEye = Math.abs(turn) > 0.85;
  const eyeXs = oneEye ? [fx + Math.sign(turn) * r * 0.12] : [fx - ex, fx + ex];
  for (const exx of eyeXs) drawEye(ctx, exx, eyeY, r, eyes, S, e.look || [0, 0]);
  if (S.glasses) {
    ctx.lineWidth = lw * 0.75;
    for (const exx of eyeXs) { ctx.beginPath(); ctx.arc(exx, eyeY, r * 0.2, 0, Math.PI * 2); ctx.stroke(); }
    if (eyeXs.length === 2) { ctx.beginPath(); ctx.moveTo(eyeXs[0] + r * 0.2, eyeY); ctx.lineTo(eyeXs[1] - r * 0.2, eyeY); ctx.stroke(); }
  }
  drawBrows(ctx, eyeXs, eyeY, r, e.brows || (eyes === 'angry' ? 'angry' : null), lw);
  if (S.cheeks) { ctx.fillStyle = 'rgba(255,120,130,0.35)'; for (const exx of eyeXs) { ctx.beginPath(); ctx.ellipse(exx + (exx < fx ? -r * 0.08 : r * 0.08), eyeY + r * 0.3, r * 0.12, r * 0.07, 0, 0, Math.PI * 2); ctx.fill(); } }
  if (S.beard) drawBeard(ctx, r, S, fx);
  // mulut (bicara = buka/tutup deterministik)
  let mouth = e.mouth || 'flat';
  if (st.talking) { const n = noise1(t * 11, (st.seed || 1) * 3.1); mouth = n > 0.15 ? 'open' : n > -0.35 ? 'talkMid' : 'flat'; }
  drawMouth(ctx, fx, r * 0.42, r, mouth, lw, S);
  drawHair(ctx, r, S, fx, false);
  drawHat(ctx, r, S, fx, false);
}

function drawEye(ctx, x, y, r, type, S, look) {
  const lx = (look[0] || 0) * r * 0.06, ly = (look[1] || 0) * r * 0.06;
  ctx.lineWidth = S.outlineW;
  switch (type) {
    case 'closed': ctx.beginPath(); ctx.moveTo(x - r * 0.11, y); ctx.lineTo(x + r * 0.11, y); ctx.stroke(); break;
    case 'happy': ctx.beginPath(); ctx.arc(x, y + r * 0.04, r * 0.11, Math.PI * 1.1, Math.PI * 1.9); ctx.stroke(); break;
    case 'wide':
      ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.arc(x, y, r * 0.14, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.fillStyle = S.line; ctx.beginPath(); ctx.arc(x + lx, y + ly, r * 0.05, 0, Math.PI * 2); ctx.fill(); break;
    case 'half': // curiga / sinis
      ctx.beginPath(); ctx.ellipse(x + lx, y + ly + r * 0.02, r * 0.06, r * 0.05, 0, 0, Math.PI * 2); ctx.fill();
      ctx.beginPath(); ctx.moveTo(x - r * 0.12, y - r * 0.02); ctx.lineTo(x + r * 0.12, y - r * 0.02); ctx.stroke(); break;
    case 'dead': ctx.beginPath(); ctx.moveTo(x - r * 0.08, y - r * 0.08); ctx.lineTo(x + r * 0.08, y + r * 0.08); ctx.moveTo(x + r * 0.08, y - r * 0.08); ctx.lineTo(x - r * 0.08, y + r * 0.08); ctx.stroke(); break;
    case 'star': ctx.fillStyle = '#f2c230'; ctx.beginPath(); for (let i = 0; i < 10; i++) { const rr = i % 2 ? r * 0.05 : r * 0.12, a = (i / 10) * Math.PI * 2 - Math.PI / 2; ctx.lineTo(x + Math.cos(a) * rr, y + Math.sin(a) * rr); } ctx.closePath(); ctx.fill(); ctx.fillStyle = S.line; break;
    default: ctx.beginPath(); ctx.ellipse(x + lx, y + ly, r * 0.065, r * 0.085, 0, 0, Math.PI * 2); ctx.fill();
  }
}

function drawBrows(ctx, xs, y, r, type, lw) {
  if (!type) return;
  ctx.lineWidth = lw * 0.9;
  for (const x of xs) {
    const s = xs.length === 2 ? (x === xs[0] ? -1 : 1) : 1;
    ctx.beginPath();
    if (type === 'angry') { ctx.moveTo(x - s * r * 0.13, y - r * 0.24); ctx.lineTo(x + s * r * 0.1, y - r * 0.14); }
    else if (type === 'sad' || type === 'worried') { ctx.moveTo(x - s * r * 0.13, y - r * 0.15); ctx.lineTo(x + s * r * 0.1, y - r * 0.25); }
    else if (type === 'raised') { ctx.arc(x, y - r * 0.12, r * 0.13, Math.PI * 1.2, Math.PI * 1.8); }
    else if (type === 'flat') { ctx.moveTo(x - r * 0.13, y - r * 0.2); ctx.lineTo(x + r * 0.13, y - r * 0.2); }
    ctx.stroke();
  }
}

function drawMouth(ctx, x, y, r, type, lw, S) {
  ctx.lineWidth = lw * 0.9; ctx.strokeStyle = S.line; ctx.fillStyle = S.line;
  const w = r * 0.24;
  ctx.beginPath();
  switch (type) {
    case 'smile': ctx.arc(x, y - r * 0.12, w, Math.PI * 0.2, Math.PI * 0.8); ctx.stroke(); break;
    case 'grin': ctx.moveTo(x - w, y - r * 0.04); ctx.quadraticCurveTo(x, y + r * 0.26, x + w, y - r * 0.04); ctx.closePath(); ctx.fill();
      ctx.fillStyle = '#e85a5a'; ctx.beginPath(); ctx.ellipse(x, y + r * 0.07, w * 0.45, r * 0.05, 0, 0, Math.PI * 2); ctx.fill(); break;
    case 'open': ctx.ellipse(x, y, w * 0.55, r * 0.13, 0, 0, Math.PI * 2); ctx.fill(); break;
    case 'talkMid': ctx.ellipse(x, y, w * 0.5, r * 0.06, 0, 0, Math.PI * 2); ctx.fill(); break;
    case 'o': ctx.ellipse(x, y, r * 0.07, r * 0.09, 0, 0, Math.PI * 2); ctx.fill(); break;
    case 'frown': ctx.arc(x, y + r * 0.16, w * 0.8, Math.PI * 1.2, Math.PI * 1.8); ctx.stroke(); break;
    case 'smirk': ctx.moveTo(x - w * 0.7, y + r * 0.02); ctx.quadraticCurveTo(x + w * 0.2, y + r * 0.04, x + w, y - r * 0.08); ctx.stroke(); break;
    case 'wavy': ctx.moveTo(x - w, y); for (let i = 1; i <= 4; i++) ctx.lineTo(x - w + (i * w) / 2, y + (i % 2 ? -1 : 1) * r * 0.04); ctx.stroke(); break;
    case 'scream': ctx.ellipse(x, y + r * 0.06, w * 0.75, r * 0.22, 0, 0, Math.PI * 2); ctx.fill(); break;
    case 'none': break;
    default: ctx.moveTo(x - w * 0.6, y); ctx.lineTo(x + w * 0.6, y); ctx.stroke(); // flat
  }
}

function drawBeard(ctx, r, S, fx) {
  ctx.fillStyle = S.beardColor;
  if (S.beard === 'full') {
    ctx.beginPath(); ctx.ellipse(fx * 0.6, r * 0.38, r * 0.82, r * 0.6, 0, 0, Math.PI); ctx.fill();
  } else if (S.beard === 'mustache') {
    ctx.beginPath(); ctx.ellipse(fx - r * 0.1, r * 0.3, r * 0.13, r * 0.05, 0.2, 0, Math.PI * 2); ctx.ellipse(fx + r * 0.1, r * 0.3, r * 0.13, r * 0.05, -0.2, 0, Math.PI * 2); ctx.fill();
  } else if (S.beard === 'stubble') {
    ctx.fillStyle = 'rgba(60,50,40,0.25)'; ctx.beginPath(); ctx.ellipse(fx * 0.6, r * 0.45, r * 0.6, r * 0.38, 0, 0, Math.PI); ctx.fill();
  }
}

function drawHair(ctx, r, S, fx, back) {
  if (!S.hair || S.hair === 'bob') return;
  ctx.strokeStyle = S.hairColor; ctx.fillStyle = S.hairColor; ctx.lineWidth = S.outlineW * 1.2;
  if (S.hair === 'tuft' || S.hair === 'spiky') {
    const n = S.hair === 'spiky' ? 5 : 3;
    for (let i = 0; i < n; i++) {
      const a = -Math.PI / 2 + (i - (n - 1) / 2) * 0.28 + fx / r * 0.3;
      const bx = Math.cos(a) * r * 0.95, by = Math.sin(a) * r * 0.95;
      ctx.beginPath(); ctx.moveTo(bx, by); ctx.quadraticCurveTo(bx + r * 0.1, by - r * 0.25, bx + r * 0.18 * (i - 1), by - r * 0.3); ctx.stroke();
    }
  } else if (S.hair === 'messy') {
    ctx.beginPath(); ctx.ellipse(fx * 0.3, -r * 0.72, r * 0.8, r * 0.35, 0, Math.PI, Math.PI * 2); ctx.fill();
  }
}

function drawHat(ctx, r, S, fx, back) {
  if (!S.hat) return;
  const c = S.hatColor;
  ctx.lineWidth = S.outlineW; ctx.strokeStyle = S.line;
  if (S.hat === 'cap') { // topi petugas/polisi
    ctx.fillStyle = c;
    ctx.beginPath(); ctx.moveTo(-r * 1.02, -r * 0.55); ctx.lineTo(-r * 0.95, -r * 1.05); ctx.quadraticCurveTo(0, -r * 1.35, r * 0.95, -r * 1.05); ctx.lineTo(r * 1.02, -r * 0.55); ctx.closePath(); ctx.fill(); ctx.stroke();
    ctx.fillStyle = shade(c, 0.55); ctx.beginPath(); ctx.ellipse(fx * 0.5, -r * 0.55, r * 1.05, r * 0.16, 0, 0, Math.PI); ctx.fill(); ctx.stroke();
    if (!back && S.hatAccent) { ctx.fillStyle = S.hatAccent; ctx.beginPath(); for (let i = 0; i < 10; i++) { const rr = i % 2 ? r * 0.07 : r * 0.15, a = (i / 10) * Math.PI * 2 - Math.PI / 2; ctx.lineTo(fx * 0.6 + Math.cos(a) * rr, -r * 0.85 + Math.sin(a) * rr); } ctx.closePath(); ctx.fill(); }
  } else if (S.hat === 'beanie') {
    ctx.fillStyle = c; ctx.beginPath(); ctx.ellipse(0, -r * 0.45, r * 1.03, r * 0.75, 0, Math.PI, Math.PI * 2); ctx.closePath(); ctx.fill(); ctx.stroke();
    ctx.fillStyle = shade(c, 0.8); roundRect(ctx, -r * 1.05, -r * 0.6, r * 2.1, r * 0.25, r * 0.1); ctx.fill(); ctx.stroke();
  } else if (S.hat === 'helmet') {
    ctx.fillStyle = c; ctx.beginPath(); ctx.ellipse(0, -r * 0.35, r * 1.08, r * 0.85, 0, Math.PI, Math.PI * 2); ctx.closePath(); ctx.fill(); ctx.stroke();
    ctx.fillStyle = shade(c, 1.3); ctx.beginPath(); ctx.ellipse(-r * 0.4, -r * 0.8, r * 0.25, r * 0.12, -0.4, 0, Math.PI * 2); ctx.fill();
    if (S.hatAccent) { ctx.fillStyle = S.hatAccent; ctx.beginPath(); ctx.ellipse(0, -r * 1.25, r * 0.18, r * 0.35, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke(); }
  } else if (S.hat === 'tophat') {
    ctx.fillStyle = c; ctx.fillRect(-r * 0.55, -r * 1.7, r * 1.1, r * 0.95); ctx.strokeRect(-r * 0.55, -r * 1.7, r * 1.1, r * 0.95);
    ctx.beginPath(); ctx.ellipse(0, -r * 0.75, r * 0.95, r * 0.14, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
  } else if (S.hat === 'headband' || S.hat === 'bandana') {
    ctx.fillStyle = c; ctx.beginPath(); ctx.ellipse(0, -r * 0.55, r * 0.98, r * 0.18, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    if (S.hat === 'bandana') { ctx.beginPath(); ctx.ellipse(0, -r * 0.78, r * 0.86, r * 0.3, 0, Math.PI, Math.PI * 2); ctx.fill(); }
  }
}
