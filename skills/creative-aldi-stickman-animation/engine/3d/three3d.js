// Backend Three.js (WebGL) untuk World yang sama dengan Lite3D.
// three.js dimuat dari /vendor/three.module.js (disediakan server render dari engine/vendor/ atau node_modules/three).
// Jika gagal dimuat, runtime otomatis memakai Lite3D (lihat runtime.js). Status teruji: lihat tests/selftest.py --three.
import { drawStickman } from '../character/stickman.js';
import { cameraBasis } from '../camera/camera3d.js';
import { v3, deg, clamp, hexToRgb } from '../core/math.js';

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
    if (hasUV) {
      const c = document.createElement('canvas');
      const [w, h] = o.params.size || [1, 1];
      const ar = o.shape === 'wall' ? Math.hypot(o.params.to[0] - o.params.from[0], o.params.to[1] - o.params.from[1]) / (o.params.h ?? 2.8) : w / h;
      c.width = Math.round(o.texRes * Math.min(2, Math.max(0.5, ar))); c.height = Math.round(o.texRes * Math.min(2, Math.max(0.5, 1 / ar)));
      const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace;
      o._glTex = { c, tex, drawn: false };
      mat = (o.emissive || o.flat) ? new THREE.MeshBasicMaterial({ map: tex, side, transparent: true }) : new THREE.MeshToonMaterial({ map: tex, side, gradientMap: gradMap, transparent: true });
    } else {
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

  function spriteFor(o, pxW, pxH) {
    const c = document.createElement('canvas'); c.width = pxW; c.height = pxH;
    const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace;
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
      const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace;
      const geo = new THREE.PlaneGeometry(1, 1); geo.translate(0, 0.5, 0);
      node = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ map: tex, transparent: true, alphaTest: 0.04, depthWrite: true, side: THREE.DoubleSide }));
      node.userData = { c, tex };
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

  function render(world, pose, t) {
    const env = world.env;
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
    sunL.position.set(tgt[0] + env.sun[0] * 30, tgt[1] + env.sun[1] * 30, tgt[2] + env.sun[2] * 30); sunL.target.position.set(tgt[0], tgt[1], tgt[2]);

    for (const o of world.objects) {
      const n = ensure(o, world);
      let vis = o.visible !== false;
      n.visible = vis;
      if (o.type === 'character') {
        const s = o._state; if (!s) continue;
        n.position.set(...s.pos);
        const h = o.ch.height * (s.scale || 1);
        // hadapkan papan ke kamera (sumbu Y saja) + kompensasi pemendekan vertikal saat kamera tinggi/rendah
        const dx = pose.pos[0] - s.pos[0], dz = pose.pos[2] - s.pos[2], dy = pose.pos[1] - (s.pos[1] + h * 0.5);
        n.rotation.set(0, Math.atan2(dx, dz), 0);
        const k = 1 / Math.max(0.74, Math.cos(Math.atan2(Math.abs(dy), Math.hypot(dx, dz))));
        n.scale.set(h * 0.8, h * k, 1);
        const yaw = deg(s.yaw || 0), fw = [Math.sin(yaw), 0, Math.cos(yaw)];
        const front = -v3.dot(fw, f), side = v3.dot(fw, r), view = front < -0.3 ? 'back' : 'front', turn = clamp(Math.abs(side) * 1.1, 0, 1);
        const { c, tex } = n.userData; const x = c.getContext('2d'); x.clearRect(0, 0, c.width, c.height);
        const sz = c.height * 0.94;
        const j = drawStickman(x, c.width / 2, c.height - 4, sz, { ...s, turn: view === 'back' ? turn * 0.5 : turn, flip: side < 0, view });
        if (o.ch.extra) o.ch.extra(x, j, s.t, sz);
        tex.needsUpdate = true;
        if (n.userData.blob) { n.userData.blob.visible = vis; n.userData.blob.position.set(s.pos[0], s.pos[1] + 0.006, s.pos[2]); }
        continue;
      }
      if (o.pos && o.type !== 'particles') n.position.set(...o.pos);
      if (o.rot && o.type !== 'sprite' && o.type !== 'light') { n.rotation.order = 'YXZ'; n.rotation.set(deg(o.rot[0]), deg(o.rot[1]), deg(o.rot[2])); }
      if (o.type === 'mesh' || o.type === 'group') { const s = Array.isArray(o.scale) ? o.scale : [o.scale ?? 1, o.scale ?? 1, o.scale ?? 1]; n.scale.set(...s); }
      if (o.type === 'mesh' && o._glTex && (!o._glTex.drawn || !o.texStatic)) {
        const { c, tex } = o._glTex; const x = c.getContext('2d'); x.clearRect(0, 0, c.width, c.height); o.texture(x, t, o, c.width, c.height); tex.needsUpdate = true; o._glTex.drawn = true;
      }
      if (o.type === 'sprite') {
        const [w, h] = o.size; n.scale.set(w, h, 1);
        const { c, tex } = n.userData; const x = c.getContext('2d'); x.clearRect(0, 0, c.width, c.height);
        x.save(); x.scale(c.width / w, c.height / h); x.translate(w / 2, o.anchor === 'center' ? h / 2 : h); o.draw(x, t, o); x.restore();
        tex.needsUpdate = true; n.material.opacity = o.opacity ?? 1;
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
    camera.fov = pose.fov || 45; camera.updateProjectionMatrix();
    camera.position.set(...pose.pos);
    const { u } = cameraBasis(pose);
    camera.up.set(...u);
    camera.lookAt(...pose.target);
    renderer.render(scene, camera);
    out.drawImage(gl, 0, 0);
  }
  return { render, kind: 'three' };
}
