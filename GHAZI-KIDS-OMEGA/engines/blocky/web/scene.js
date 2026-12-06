// GHAZI KIDS blocky world renderer (Phase V). Original voxel worlds and characters, drawn with Three.js (MIT).
// Deterministic: every frame is a pure function of (spec, t). No Math.random, no clock.
import * as THREE from './vendor/three.module.min.js';

const TAU = Math.PI * 2;
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const lerp = (a, b, k) => a + (b - a) * k;
const smooth = k => k * k * (3 - 2 * k);
const easeOut = k => 1 - (1 - k) ** 3;
const backOut = k => { const c = 1.70158, c3 = c + 1; return 1 + c3 * (k - 1) ** 3 + c * (k - 1) ** 2; };
const bounceOut = k => { const n = 7.5625, d = 2.75;
  if (k < 1 / d) return n * k * k; if (k < 2 / d) return n * (k -= 1.5 / d) * k + .75;
  if (k < 2.5 / d) return n * (k -= 2.25 / d) * k + .9375; return n * (k -= 2.625 / d) * k + .984375; };
function rng(seed) { let a = seed >>> 0; return () => { a = (a + 0x6D2B79F5) >>> 0; let t = a;
  t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
const col = c => new THREE.Color(c);

// ---------------------------------------------------------------- palettes
const BIOMES = {
  meadow: { top: ['#6cc24a', '#62b843', '#78cc52'], under: '#8a5a35', hill: ['#5fae3e', '#57a33a'], deco: 'oak' },
  desert: { top: ['#e8cf8a', '#e2c47c', '#eed899'], under: '#c9a25d', hill: ['#d9b76f', '#cfa95f'], deco: 'cactus' },
  snow: { top: ['#f4f8fb', '#e9f1f7', '#ffffff'], under: '#9fb3c4', hill: ['#dfe9f1', '#d3e0ea'], deco: 'pine' },
  candy: { top: ['#ffb3d1', '#ffc4dc', '#ffa6c9'], under: '#c77dff', hill: ['#b8f2e6', '#a8e6d8'], deco: 'lolly' },
  beach: { top: ['#f3dfa2', '#efd894', '#f7e6b5'], under: '#d8bb72', hill: ['#8fd16a', '#7fc45c'], deco: 'palm' },
  forest: { top: ['#4f9a3a', '#468f34', '#58a442'], under: '#6e4528', hill: ['#3f8530', '#377a2a'], deco: 'oakdark' },
  autumn: { top: ['#9ccc65', '#a5c95a', '#c0ca33'], under: '#7b5134', hill: ['#d4a24c', '#c98f3c'], deco: 'autumn', air: 'leaves' },
  moon: { top: ['#cfd3dc', '#c3c8d3', '#d9dde5'], under: '#8d93a3', hill: ['#b7bdca', '#aab1bf'], deco: 'crystal', air: 'sparkle' },
  mushroom: { top: ['#7fcf8f', '#74c483', '#8ad99a'], under: '#6d4c41', hill: ['#a78bfa', '#9575cd'], deco: 'shroom', air: 'spores' },
  // Phase VI worlds
  reef: { top: ['#f2d7a6', '#ecd09a', '#f6dfb2'], under: '#c9a46a', hill: ['#ff8a80', '#80cbc4'], deco: 'coral', air: 'bubbles',
    sky: ['#1b7fc0', '#7fd6f2'], fog: '#56bde3', fogNear: 16, fogFar: 58, tint: '#bfe9ff' },
  sky: { top: ['#7ed957', '#74cf4d', '#88e060'], under: '#8a5a35', hill: ['#6cc24a', '#62b843'], deco: 'oak', shape: 'islands',
    sky: ['#3d9cff', '#e6f6ff'], fog: '#dff2ff', fogNear: 40, fogFar: 110 },
  toytown: { top: ['#a5d6a7', '#9ccc9c', '#b2dfb2'], under: '#8d6e63', hill: ['#ffcc80', '#ffab91'], deco: 'toyhouse', air: null },
  jungle: { top: ['#43a047', '#388e3c', '#4caf50'], under: '#5d4037', hill: ['#2e7d32', '#1b5e20'], deco: 'jungle', air: 'pollen' },
};
const TIMES = {
  day: { skyTop: '#5fb7ff', skyBot: '#c8ecff', sun: '#fff6e0', sunI: 2.4, hemiI: 1.25, ground: '#9fbf7f', fog: '#c8ecff' },
  sunset: { skyTop: '#ff8a65', skyBot: '#ffd59e', sun: '#ffc48a', sunI: 2.0, hemiI: 1.0, ground: '#a07a5f', fog: '#ffd2a0' },
  night: { skyTop: '#0b1a3a', skyBot: '#25407a', sun: '#a9c4ff', sunI: 1.7, hemiI: 1.6, ground: '#3a4870', fog: '#1d3160' },
  golden: { skyTop: '#6fb8ff', skyBot: '#ffe2ad', sun: '#ffd49a', sunI: 2.3, hemiI: 1.1, ground: '#b39a6a', fog: '#ffe3b8' },
};

// ---------------------------------------------------------------- textures
function edgeTex() { // soft voxel edge, multiplied by the block colour
  const c = document.createElement('canvas'); c.width = c.height = 32; const g = c.getContext('2d');
  g.fillStyle = '#ffffff'; g.fillRect(0, 0, 32, 32);
  g.fillStyle = 'rgba(0,0,0,0.16)'; g.fillRect(0, 0, 32, 2); g.fillRect(0, 30, 32, 2); g.fillRect(0, 0, 2, 32); g.fillRect(30, 0, 2, 32);
  g.fillStyle = 'rgba(255,255,255,0.10)'; g.fillRect(2, 2, 28, 3);
  const t = new THREE.CanvasTexture(c); t.magFilter = THREE.LinearFilter; t.colorSpace = THREE.SRGBColorSpace; return t;
}
function skyTex(top, bot) {
  const c = document.createElement('canvas'); c.width = 4; c.height = 256; const g = c.getContext('2d');
  const gr = g.createLinearGradient(0, 0, 0, 256); gr.addColorStop(0, top); gr.addColorStop(1, bot); g.fillStyle = gr; g.fillRect(0, 0, 4, 256);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}
const FACE_CACHE = {};
function faceTex(style, expr, skin) {
  const key = style + expr + skin; if (FACE_CACHE[key]) return FACE_CACHE[key];
  const c = document.createElement('canvas'); c.width = c.height = 128; const g = c.getContext('2d');
  g.fillStyle = skin; g.fillRect(0, 0, 128, 128);
  const ink = style === 'robot' ? '#7ff7ff' : '#2b2233';
  if (style === 'robot') { g.fillStyle = '#16324a'; g.fillRect(10, 18, 108, 84); }
  const eye = (x, y) => {
    g.fillStyle = ink;
    if (expr === 'happy' || expr === 'celebrate') { g.lineWidth = 9; g.strokeStyle = ink; g.beginPath(); g.arc(x, y + 6, 11, Math.PI * 1.1, Math.PI * 1.9); g.stroke(); return; }
    if (expr === 'laugh' || expr === 'proud' || (expr === 'wink' && x > 64)) { g.lineWidth = 9; g.strokeStyle = ink; g.beginPath(); g.arc(x, y + 8, 11, Math.PI * 1.15, Math.PI * 1.85); g.stroke(); return; }
    if (expr === 'love') { g.beginPath(); g.moveTo(x, y + 12); g.bezierCurveTo(x - 22, y - 4, x - 8, y - 18, x, y - 6); g.bezierCurveTo(x + 8, y - 18, x + 22, y - 4, x, y + 12); g.fillStyle = '#ff4f7a'; g.fill(); return; }
    const h = expr === 'surprised' ? 30 : expr === 'sleepy' ? 6 : expr === 'worried' ? 24 : 22, w = expr === 'surprised' ? 20 : 16;
    g.beginPath(); g.roundRect(x - w / 2, y - h / 2, w, h, 7); g.fill();
    if (style !== 'robot' && expr !== 'sleepy') { g.fillStyle = '#ffffff'; g.fillRect(x - 3, y - h / 2 + 4, 5, 6); }
    if (style !== 'robot' && (expr === 'neutral' || expr === 'surprised' || expr === 'worried')) { // brows carry most of the feeling
      g.strokeStyle = ink; g.lineWidth = 5; g.beginPath(); const by = y - h / 2 - 9 - (expr === 'surprised' ? 6 : 0), side = x < 64 ? -1 : 1;
      if (expr === 'worried') { g.moveTo(x - 11, by + (side < 0 ? 4 : -4)); g.lineTo(x + 11, by + (side < 0 ? -4 : 4)); } else { g.moveTo(x - 10, by); g.lineTo(x + 10, by); }
      g.stroke(); }
    if (expr === 'sad') { g.strokeStyle = ink; g.lineWidth = 5; g.beginPath(); g.moveTo(x - 12, y - 20); g.lineTo(x + 10, y - 26); g.stroke(); }
    if (expr === 'determined') { g.strokeStyle = ink; g.lineWidth = 6; g.beginPath(); g.moveTo(x - 13, y - 24); g.lineTo(x + 12, y - 17); g.stroke(); }
  };
  eye(42, 54); eye(86, 54);
  if (style !== 'robot') { g.fillStyle = 'rgba(255,110,140,0.35)'; g.fillRect(18, 74, 18, 10); g.fillRect(92, 74, 18, 10); }
  g.strokeStyle = ink; g.fillStyle = ink; g.lineWidth = 6; g.beginPath();
  if (expr === 'surprised') { g.ellipse(64, 92, 9, 12, 0, 0, TAU); g.fill(); }
  else if (expr === 'sad') { g.arc(64, 104, 14, Math.PI * 1.15, Math.PI * 1.85); g.stroke(); }
  else if (expr === 'celebrate') { g.arc(64, 82, 16, 0.1, Math.PI - 0.1); g.closePath(); g.fill(); }
  else if (expr === 'determined') { g.moveTo(52, 92); g.lineTo(76, 92); g.stroke(); }
  else if (expr === 'laugh') { g.moveTo(46, 80); g.quadraticCurveTo(64, 112, 82, 80); g.closePath(); g.fill(); g.fillStyle = '#ff8a9a'; g.beginPath(); g.ellipse(64, 95, 8, 5, 0, 0, TAU); g.fill(); }
  else if (expr === 'worried') { g.moveTo(50, 94); g.quadraticCurveTo(57, 88, 64, 94); g.quadraticCurveTo(71, 100, 78, 94); g.stroke(); }
  else if (expr === 'proud' || expr === 'wink') { g.moveTo(50, 84); g.quadraticCurveTo(68, 98, 82, 80); g.stroke(); }
  else if (expr === 'love') { g.arc(64, 82, 13, 0.25, Math.PI - 0.25); g.stroke(); }
  else { g.arc(64, 82, 13, 0.25, Math.PI - 0.25); g.stroke(); }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; FACE_CACHE[key] = t; return t;
}

// ---------------------------------------------------------------- builders
let EDGE; const MATS = {};
function mat(color, opts = {}) {
  const key = color + JSON.stringify(opts); if (MATS[key]) return MATS[key];
  const m = new THREE.MeshLambertMaterial({ color: col(color), map: opts.plain ? null : EDGE, transparent: !!opts.opacity, opacity: opts.opacity ?? 1,
    emissive: opts.glow ? col(opts.glow) : col('#000000'), emissiveIntensity: opts.glow ? 0.9 : 0 });
  MATS[key] = m; return m;
}
const BOX = new THREE.BoxGeometry(1, 1, 1);
function box(w, h, d, color, x = 0, y = 0, z = 0, opts) {
  const m = new THREE.Mesh(BOX, mat(color, opts)); m.scale.set(w, h, d); m.position.set(x, y, z);
  m.castShadow = !opts?.noShadow; m.receiveShadow = true; return m;
}
function pivot(x, y, z, child) { const g = new THREE.Group(); g.position.set(x, y, z); g.add(child); return g; }

function character(def) {
  const P = def.palette || {}, kind = def.kind, root = new THREE.Group(), body = new THREE.Group(); root.add(body);
  const parts = { root, body, kind };
  if (kind === 'kid' || kind === 'robot') {
    const robot = kind === 'robot', skin = P.skin || (robot ? '#b8c4d6' : '#f2c59b');
    const legL = pivot(-0.17, 0.62, 0, box(0.26, 0.6, 0.3, P.pants || '#3d5a99', 0, -0.3, 0));
    const legR = pivot(0.17, 0.62, 0, box(0.26, 0.6, 0.3, P.pants || '#3d5a99', 0, -0.3, 0));
    legL.add(box(0.28, 0.12, 0.36, P.shoes || '#2b2b38', 0, -0.58, 0.03)); legR.add(box(0.28, 0.12, 0.36, P.shoes || '#2b2b38', 0, -0.58, 0.03));
    const torso = box(0.66, 0.62, 0.38, P.shirt || '#ff7043', 0, 0.93, 0);
    const armL = pivot(-0.43, 1.18, 0, box(0.2, 0.56, 0.24, P.sleeve || P.shirt || '#ff7043', 0, -0.25, 0));
    const armR = pivot(0.43, 1.18, 0, box(0.2, 0.56, 0.24, P.sleeve || P.shirt || '#ff7043', 0, -0.25, 0));
    armL.add(box(0.2, 0.14, 0.22, skin, 0, -0.58, 0)); armR.add(box(0.2, 0.14, 0.22, skin, 0, -0.58, 0));
    const head = new THREE.Group(); head.position.set(0, 1.24, 0);
    const skull = box(0.9, 0.84, 0.84, skin, 0, 0.42, 0);
    const faceMat = new THREE.MeshLambertMaterial({ map: faceTex(robot ? 'robot' : 'kid', 'neutral', skin) });
    const face = new THREE.Mesh(new THREE.PlaneGeometry(0.86, 0.8), faceMat); face.position.set(0, 0.42, 0.425);
    head.add(skull, face);
    if (robot) {
      head.add(box(0.06, 0.3, 0.06, '#8a97ab', 0, 0.98, 0)); head.add(box(0.16, 0.16, 0.16, P.light || '#ffd54f', 0, 1.18, 0, { glow: P.light || '#ffd54f' }));
      head.add(box(0.12, 0.3, 0.3, '#8a97ab', -0.5, 0.42, 0)); head.add(box(0.12, 0.3, 0.3, '#8a97ab', 0.5, 0.42, 0));
    } else {
      const hair = P.hair || '#4a2f23';
      head.add(box(0.96, 0.24, 0.9, hair, 0, 0.86, -0.01)); head.add(box(0.96, 0.6, 0.18, hair, 0, 0.58, -0.4));
      if (P.hat === 'cap') { head.add(box(0.98, 0.18, 0.92, P.hatColor || '#e53935', 0, 0.98, 0)); head.add(box(0.7, 0.06, 0.4, P.hatColor || '#e53935', 0, 0.9, 0.6)); }
      if (P.hat === 'bow') { head.add(box(0.26, 0.2, 0.12, P.hatColor || '#ff4f9a', 0.32, 1.0, 0.1)); head.add(box(0.26, 0.2, 0.12, P.hatColor || '#ff4f9a', 0.6, 1.0, 0.1)); }
      if (P.hat === 'band') head.add(box(0.98, 0.12, 0.9, P.hatColor || '#ffd54f', 0, 0.78, 0));
      if (P.pack) body.add(box(0.5, 0.5, 0.2, P.pack, 0, 0.98, -0.3));
    }
    body.add(legL, legR, torso, armL, armR, head);
    Object.assign(parts, { legL, legR, armL, armR, head, faceMat, style: robot ? 'robot' : 'kid', skin, height: 2.3 });
  } else if (kind === 'jelly') {
    const c = P.body || '#7ee081';
    const blob = box(1.0, 0.9, 1.0, c, 0, 0.45, 0, { opacity: 0.82 }); blob.castShadow = true;
    const core = box(0.5, 0.42, 0.5, P.core || '#4caf50', 0, 0.38, 0, { opacity: 0.9 });
    const faceMat = new THREE.MeshLambertMaterial({ map: faceTex('kid', 'neutral', c), transparent: true, opacity: 0.95 });
    const face = new THREE.Mesh(new THREE.PlaneGeometry(0.8, 0.7), faceMat); face.position.set(0, 0.48, 0.505);
    body.add(blob, core, face); Object.assign(parts, { faceMat, style: 'kid', skin: c, height: 1.0, jelly: true });
  } else { // animals: cat, puppy, chick, bunny, bear
    const c = P.body || ({ cat: '#ffb74d', puppy: '#d7a26b', chick: '#ffe14d', bunny: '#f5f5f5', bear: '#a1714f' })[kind] || '#ffb74d';
    const small = kind === 'chick' ? 0.75 : 1;
    const torso = box(0.7 * small, 0.55 * small, 1.0 * small, c, 0, 0.6 * small, 0);
    const legs = [];
    if (kind !== 'chick') for (const [x, z] of [[-0.22, 0.33], [0.22, 0.33], [-0.22, -0.33], [0.22, -0.33]]) {
      const l = pivot(x, 0.42, z, box(0.18, 0.42, 0.18, P.feet || c, 0, -0.21, 0)); legs.push(l); body.add(l);
    } else for (const x of [-0.14, 0.14]) { const l = pivot(x, 0.3, 0, box(0.08, 0.3, 0.08, '#ff9800', 0, -0.15, 0.04)); legs.push(l); body.add(l); }
    const head = new THREE.Group(); head.position.set(0, 0.85 * small, 0.45 * small);
    const hs = kind === 'chick' ? 0.62 : 0.66;
    head.add(box(hs, hs, hs, c, 0, 0.2, 0));
    const faceMat = new THREE.MeshLambertMaterial({ map: faceTex('kid', 'neutral', c) });
    const face = new THREE.Mesh(new THREE.PlaneGeometry(hs * 0.96, hs * 0.9), faceMat); face.position.set(0, 0.2, hs / 2 + 0.005); head.add(face);
    if (kind === 'cat') { head.add(box(0.16, 0.2, 0.08, c, -0.2, 0.6, 0)); head.add(box(0.16, 0.2, 0.08, c, 0.2, 0.6, 0)); }
    if (kind === 'bunny') { head.add(box(0.13, 0.5, 0.08, c, -0.15, 0.75, 0)); head.add(box(0.13, 0.5, 0.08, c, 0.15, 0.75, 0)); }
    if (kind === 'puppy') { head.add(box(0.14, 0.32, 0.2, P.ears || '#8d5a3b', -0.38, 0.22, 0)); head.add(box(0.14, 0.32, 0.2, P.ears || '#8d5a3b', 0.38, 0.22, 0)); }
    if (kind === 'bear') { head.add(box(0.18, 0.18, 0.1, c, -0.24, 0.56, 0)); head.add(box(0.18, 0.18, 0.1, c, 0.24, 0.56, 0)); }
    if (kind === 'chick') head.add(box(0.16, 0.1, 0.16, '#ff9800', 0, 0.12, hs / 2 + 0.06));
    const tail = pivot(0, 0.75 * small, -0.5 * small, box(0.12, 0.12, 0.42, c, 0, 0.1, -0.18));
    if (kind === 'chick') tail.visible = false;
    body.add(torso, head, tail);
    Object.assign(parts, { legs, head, tail, faceMat, style: 'kid', skin: c, height: 1.3 * small, animal: true });
  }
  if (parts.faceMat) { parts.faceMat.emissive = col("#ffffff"); parts.faceMat.emissiveIntensity = S.spec.world?.time === "night" ? 0.45 : 0.18; parts.faceMat.emissiveMap = parts.faceMat.map; }
  parts.setFace = expr => { if (parts.faceMat && parts._expr !== expr) { parts.faceMat.map = faceTex(parts.style, expr, parts.skin); parts.faceMat.emissiveMap = parts.faceMat.map; parts.faceMat.needsUpdate = true; parts._expr = expr; } };
  root.traverse(o => { if (o.isMesh) { o.castShadow = true; } });
  return parts;
}

function prop(def, R) {
  const g = new THREE.Group(), k = def.kind, C = def.color;
  const add = (...a) => { const m = box(...a); g.add(m); return m; };
  switch (k) {
    case 'chest': add(1, 0.6, 0.7, C || '#a0632f', 0, 0.3, 0); add(1.04, 0.08, 0.74, '#ffd54f', 0, 0.45, 0);
      { const lid = pivot(0, 0.6, -0.35, box(1, 0.3, 0.7, C || '#b8743a', 0, 0.12, 0.35)); g.add(lid); g.userData.lid = lid; add(0.16, 0.2, 0.06, '#ffd54f', 0, 0.55, 0.37); } break;
    case 'gem': add(0.5, 0.5, 0.5, C || '#40c4ff', 0, 0.6, 0, { glow: C || '#40c4ff' }).rotation.set(0.6, 0.4, 0.6); g.userData.spin = true; break;
    case 'star': add(0.6, 0.6, 0.14, C || '#ffd54f', 0, 0.7, 0, { glow: '#ffb300' }).rotation.z = Math.PI / 4; add(0.6, 0.6, 0.14, C || '#ffd54f', 0, 0.7, 0, { glow: '#ffb300' }); g.userData.spin = true; break;
    case 'key': add(0.12, 0.6, 0.08, '#ffca28', 0, 0.6, 0); add(0.34, 0.34, 0.08, '#ffca28', 0, 0.98, 0); add(0.22, 0.08, 0.08, '#ffca28', 0.12, 0.36, 0); g.userData.spin = true; break;
    case 'block': add(1, 1, 1, C || '#ef5350', 0, 0.5, 0); break;
    case 'apple': add(0.42, 0.4, 0.42, C || '#e53935', 0, 0.2, 0); add(0.06, 0.14, 0.06, '#5d4037', 0, 0.46, 0); add(0.14, 0.06, 0.1, '#66bb6a', 0.08, 0.48, 0); break;
    case 'ball': add(0.55, 0.55, 0.55, C || '#ff5252', 0, 0.28, 0); add(0.57, 0.12, 0.57, '#ffffff', 0, 0.28, 0); break;
    case 'gift': add(0.8, 0.7, 0.8, C || '#7e57c2', 0, 0.35, 0); add(0.84, 0.72, 0.14, '#ffd54f', 0, 0.36, 0); add(0.14, 0.72, 0.84, '#ffd54f', 0, 0.36, 0);
      { const lid = pivot(0, 0.7, 0, box(0.88, 0.16, 0.88, C || '#9575cd', 0, 0.08, 0)); g.add(lid); g.userData.lid = lid; g.userData.giftLid = true; } break;
    case 'balloon': add(0.6, 0.72, 0.6, C || '#ff4081', 0, 2.2, 0); add(0.03, 1.6, 0.03, '#ffffff', 0, 1.1, 0, { noShadow: true }); g.userData.bob = true; break;
    case 'flag': add(0.12, 2.4, 0.12, '#eeeeee', 0, 1.2, 0); add(0.9, 0.55, 0.06, C || '#ff5252', 0.5, 2.05, 0); break;
    case 'arch': for (const x of [-2.6, 2.6]) add(0.5, 3.2, 0.5, '#fafafa', x, 1.6, 0);
      for (let i = 0; i < 11; i++) add(0.5, 0.5, 0.5, i % 2 ? '#212121' : '#fafafa', -2.5 + i * 0.5, 3.35, 0); break;
    case 'cart': { add(1.2, 0.4, 1.7, C || '#29b6f6', 0, 0.5, 0); add(1.0, 0.5, 0.2, C || '#29b6f6', 0, 0.85, -0.78); add(0.9, 0.1, 0.9, '#37474f', 0, 0.72, 0.1);
      const wheels = []; for (const [x, z] of [[-0.62, 0.55], [0.62, 0.55], [-0.62, -0.55], [0.62, -0.55]]) { const w = box(0.18, 0.4, 0.4, '#263238', x, 0.22, z); g.add(w); wheels.push(w); }
      g.userData.wheels = wheels; } break;
    case 'loco': { add(1.3, 1.1, 2.2, C || '#e53935', 0, 0.95, 0); add(1.1, 0.9, 0.9, '#ffca28', 0, 1.9, -0.6); add(0.36, 0.7, 0.36, '#424242', 0, 1.8, 0.7);
      add(1.36, 0.2, 2.3, '#37474f', 0, 0.38, 0); const wheels = []; for (const z of [-0.7, 0, 0.7]) for (const x of [-0.7, 0.7]) { const w = box(0.14, 0.5, 0.5, '#263238', x, 0.3, z); g.add(w); wheels.push(w); }
      g.userData.wheels = wheels; g.userData.smoke = true; } break;
    case 'wagon': { add(1.2, 0.7, 1.8, C || '#43a047', 0, 0.85, 0); add(1.26, 0.16, 1.9, '#37474f', 0, 0.42, 0); const wheels = [];
      for (const z of [-0.55, 0.55]) for (const x of [-0.65, 0.65]) { const w = box(0.14, 0.44, 0.44, '#263238', x, 0.26, z); g.add(w); wheels.push(w); } g.userData.wheels = wheels; } break;
    case 'house': { const w = def.w || 3; add(w, 2, w, C || '#ffe0b2', 0, 1, 0); for (let i = 0; i < 4; i++) add(w + 0.4 - i * 0.8, 0.4, w + 0.4 - i * 0.8, def.roof || '#d84315', 0, 2.2 + i * 0.4, 0);
      add(0.7, 1.1, 0.06, '#6d4c41', 0, 0.55, w / 2 + 0.03); add(0.6, 0.6, 0.06, '#81d4fa', -w / 4 - 0.2, 1.3, w / 2 + 0.03, { glow: def.lit ? '#ffe082' : undefined }); } break;
    case 'tower': for (let i = 0; i < (def.h || 4); i++) add(1, 1, 1, ['#ef5350', '#ffca28', '#66bb6a', '#42a5f5', '#ab47bc'][i % 5], 0, 0.5 + i, 0); break;
    case 'machine': { add(1.6, 1.4, 1.2, C || '#90a4ae', 0, 0.7, 0); add(0.4, 0.4, 0.8, '#546e7a', 0.6, 1.6, 0); add(0.3, 0.3, 0.3, '#ff5252', -0.4, 1.1, 0.62, { glow: '#ff5252' });
      add(0.3, 0.3, 0.3, '#69f0ae', 0, 1.1, 0.62, { glow: '#69f0ae' }); const gear = box(0.7, 0.7, 0.12, '#ffca28', -0.3, 1.75, 0); g.add(gear); g.userData.gear = gear; } break;
    case 'rocket': add(0.9, 2.4, 0.9, '#eceff1', 0, 1.6, 0); add(0.6, 0.6, 0.6, '#ef5350', 0, 3.1, 0); add(0.5, 0.5, 0.06, '#4fc3f7', 0, 2.0, 0.46);
      for (const [x, z] of [[-0.6, 0], [0.6, 0], [0, -0.6], [0, 0.6]]) add(x ? 0.3 : 0.6, 0.8, z ? 0.3 : 0.6, '#ef5350', x, 0.6, z); break;
    case 'umbrella': add(0.08, 1.6, 0.08, '#5d4037', 0, 0.8, 0); add(1.6, 0.16, 1.6, C || '#ff7043', 0, 1.65, 0); add(1.0, 0.16, 1.0, C || '#ff7043', 0, 1.8, 0); break;
    case 'cake': add(1.0, 0.5, 1.0, '#fff3e0', 0, 0.25, 0); add(1.04, 0.14, 1.04, C || '#f06292', 0, 0.52, 0); add(0.08, 0.3, 0.08, '#fff176', 0, 0.75, 0); add(0.1, 0.12, 0.1, '#ffb300', 0, 0.96, 0, { glow: '#ffb300' }); break;
    case 'nest': add(1.0, 0.3, 1.0, '#8d6e63', 0, 0.15, 0); add(0.7, 0.1, 0.7, '#5d4037', 0, 0.32, 0); break;
    case 'egg': add(0.36, 0.46, 0.36, '#fffde7', 0, 0.23, 0); break;
    case 'fish': add(0.6, 0.3, 0.14, C || '#ff8a65', 0, 0.3, 0); add(0.24, 0.3, 0.06, C || '#ff8a65', -0.38, 0.3, 0); break;
    case 'lamp': add(0.14, 2.2, 0.14, '#455a64', 0, 1.1, 0); add(0.42, 0.42, 0.42, '#fff59d', 0, 2.35, 0, { glow: '#ffe082' }); break;
    case 'plank': add(def.w || 1, 0.18, def.d || 2.4, C || '#a1887f', 0, 0, 0); break;
    case 'hat': add(0.8, 0.08, 0.8, C || '#7e57c2', 0, 0.04, 0); add(0.5, 0.5, 0.5, C || '#7e57c2', 0, 0.3, 0); add(0.52, 0.1, 0.52, '#ffd54f', 0, 0.12, 0); break;
    case 'rock': add(1.1, 0.7, 0.9, '#9e9e9e', 0, 0.35, 0); add(0.6, 0.4, 0.5, '#bdbdbd', 0.3, 0.75, 0.1); break;
    case 'sign': add(0.12, 1.2, 0.12, '#795548', 0, 0.6, 0); add(1.1, 0.6, 0.1, '#a1887f', 0, 1.2, 0); add(0.5, 0.12, 0.12, def.arrow || '#ffffff', 0.1, 1.2, 0.06); break;
    case 'trampoline': add(1.8, 0.14, 1.8, '#29b6f6', 0, 0.55, 0); for (const [x, z] of [[-0.8, -0.8], [0.8, -0.8], [-0.8, 0.8], [0.8, 0.8]]) add(0.12, 0.5, 0.12, '#455a64', x, 0.25, z); break;
    case 'bubblegun': add(0.6, 0.4, 0.4, '#ff80ab', 0, 1.0, 0); add(0.2, 0.2, 0.5, '#80deea', 0, 1.0, 0.4); break;
    case 'domino': add(0.62, 1.3, 0.22, C || '#ef5350', 0, 0.65, 0); add(0.5, 0.06, 0.24, '#ffffff', 0, 0.65, 0.0); break;
    case 'bell': add(0.14, 2.6, 0.14, '#6d4c41', -0.8, 1.3, 0); add(0.14, 2.6, 0.14, '#6d4c41', 0.8, 1.3, 0); add(1.8, 0.16, 0.16, '#6d4c41', 0, 2.6, 0);
      { const b = pivot(0, 2.5, 0, box(0.7, 0.7, 0.7, C || '#ffca28', 0, -0.45, 0, { glow: '#8d6e00' })); b.add(box(0.9, 0.16, 0.9, C || '#ffca28', 0, -0.82, 0)); g.add(b); g.userData.bell = b; } break;
    case 'door': add(1.5, 2.4, 0.3, '#8d6e63', 0, 1.2, -0.1); { const d = pivot(-0.6, 0, 0.1, box(1.2, 2.1, 0.12, C || '#42a5f5', 0.6, 1.05, 0)); d.add(box(0.14, 0.14, 0.1, '#ffd54f', 1.0, 1.05, 0.1)); g.add(d); g.userData.door = d; } break;
    case 'sprout': add(0.9, 0.5, 0.9, '#a1887f', 0, 0.25, 0); add(0.7, 0.08, 0.7, '#5d4037', 0, 0.52, 0); add(0.08, 0.3, 0.08, '#66bb6a', 0, 0.7, 0); add(0.24, 0.06, 0.12, '#81c784', 0.1, 0.84, 0); break;
    case 'can': add(0.5, 0.45, 0.4, C || '#4fc3f7', 0, 0.25, 0); add(0.1, 0.1, 0.5, C || '#4fc3f7', 0, 0.4, 0.4); add(0.3, 0.08, 0.08, '#0288d1', 0, 0.55, -0.1); break;
    case 'pad': add(1.4, 0.2, 1.4, C || '#ffca28', 0, 0.1, 0); add(0.9, 0.06, 0.9, '#ffffff', 0, 0.22, 0, { glow: '#fff59d' }); break;
    case 'hurdle': add(0.12, 0.8, 0.12, '#eceff1', -1.1, 0.4, 0); add(0.12, 0.8, 0.12, '#eceff1', 1.1, 0.4, 0); add(2.4, 0.2, 0.12, C || '#ef5350', 0, 0.75, 0); break;
    case 'ramp': for (let i = 0; i < 4; i++) add(1.4, 0.3 * (i + 1), 0.6, C || '#90a4ae', 0, 0.15 * (i + 1), -0.9 + i * 0.6); break;
    case 'pot': add(0.9, 0.6, 0.9, C || '#ff8a65', 0, 0.3, 0); add(1.0, 0.12, 1.0, '#ffab91', 0, 0.62, 0); add(0.7, 0.06, 0.7, '#5d4037', 0, 0.6, 0); break;
    default: add(0.6, 0.6, 0.6, C || '#bdbdbd', 0, 0.3, 0);
  }
  return g;
}

function decoTree(type, r, R) {
  const g = new THREE.Group(), add = (...a) => { const m = box(...a); g.add(m); return m; };
  if (type === 'crystal') {
    const c = ['#80deea', '#ce93d8', '#fff59d'][Math.floor(R() * 3)];
    for (let i = 0; i < 3; i++) { const h = 0.8 + R() * 1.6; const m = add(0.45, h, 0.45, c, (R() - 0.5) * 0.9, h / 2, (R() - 0.5) * 0.9, { glow: c }); m.rotation.z = (R() - 0.5) * 0.5; }
  } else if (type === 'shroom') {
    const h = 1.4 + R() * 1.6, cap = ['#ef5350', '#ab47bc', '#ffa726'][Math.floor(R() * 3)];
    add(0.55, h, 0.55, '#fff3e0', 0, h / 2, 0); add(2.0, 0.6, 2.0, cap, 0, h + 0.25, 0); add(1.3, 0.4, 1.3, cap, 0, h + 0.7, 0);
    add(0.3, 0.12, 0.3, '#ffffff', 0.5, h + 0.56, 0.3); add(0.3, 0.12, 0.3, '#ffffff', -0.4, h + 0.56, -0.4);
  } else if (type === 'oak' || type === 'oakdark' || type === 'autumn') {
    const h = 2 + Math.floor(R() * 2), leaf = type === 'oak' ? ['#4caf50', '#43a047', '#66bb6a'] : type === 'autumn' ? ['#ff8f00', '#e65100', '#fbc02d'] : ['#2e7d32', '#388e3c', '#1b5e20'];
    add(0.6, h, 0.6, '#8d6e63', 0, h / 2, 0);
    for (let i = 0; i < 6; i++) add(1.2 + R() * 0.6, 1.0 + R() * 0.4, 1.2 + R() * 0.6, leaf[i % 3], (R() - 0.5) * 1.4, h + 0.3 + R() * 1.0, (R() - 0.5) * 1.4);
  } else if (type === 'coral') {
    const cs = ['#ff7043', '#f06292', '#ba68c8', '#4db6ac', '#ffd54f'];
    for (let i = 0; i < 4; i++) { const h = 0.8 + R() * 2.2, c = cs[Math.floor(R() * cs.length)], x = (R() - 0.5) * 1.6, z = (R() - 0.5) * 1.6;
      add(0.4, h, 0.4, c, x, h / 2, z); add(0.9, 0.3, 0.3, c, x + 0.3, h * 0.7, z); }
    add(0.25, 2.8 + R(), 0.25, '#2e7d32', 1.2, 1.5, 0.3);
  } else if (type === 'toyhouse') {
    const w = 2 + Math.floor(R() * 2), c = ['#fff59d', '#b3e5fc', '#f8bbd0', '#c8e6c9'][Math.floor(R() * 4)], rf = ['#ef5350', '#5c6bc0', '#26a69a', '#ffa726'][Math.floor(R() * 4)];
    add(w, 1.8, w, c, 0, 0.9, 0); for (let i = 0; i < 3; i++) add(w + 0.3 - i * 0.7, 0.4, w + 0.3 - i * 0.7, rf, 0, 2.0 + i * 0.4, 0);
    add(0.5, 0.5, 0.06, '#81d4fa', 0, 1.1, w / 2 + 0.03);
  } else if (type === 'jungle') {
    const h = 4 + Math.floor(R() * 3); add(0.7, h, 0.7, '#6d4c41', 0, h / 2, 0);
    for (const [x, z] of [[1.4, 0], [-1.4, 0], [0, 1.4], [0, -1.4], [0, 0]]) add(x ? 2.2 : 1.6, 0.35, z ? 2.2 : 1.6, R() < 0.5 ? '#2e7d32' : '#43a047', x, h + 0.2 - (x || z ? 0.4 : 0), z);
    for (let i = 0; i < 2; i++) add(0.1, 2 + R() * 1.5, 0.1, '#558b2f', (R() - 0.5) * 2.4, h - 1.2, (R() - 0.5) * 2.4);
  } else if (type === 'pine') {
    add(0.5, 1.2, 0.5, '#6d4c41', 0, 0.6, 0);
    for (let i = 0; i < 4; i++) add(2.2 - i * 0.5, 0.6, 2.2 - i * 0.5, i % 2 ? '#2e7d32' : '#1b5e20', 0, 1.3 + i * 0.6, 0);
    add(0.8, 0.18, 0.8, '#ffffff', 0, 3.2, 0);
  } else if (type === 'cactus') {
    const h = 1.6 + R() * 1.2; add(0.5, h, 0.5, '#43a047', 0, h / 2, 0); add(0.36, 0.7, 0.36, '#43a047', 0.45, h * 0.55, 0); add(0.36, 0.36, 0.36, '#43a047', 0.3, h * 0.4, 0);
  } else if (type === 'lolly') {
    add(0.18, 2.2, 0.18, '#fafafa', 0, 1.1, 0); add(1.2, 1.2, 0.4, ['#ff4081', '#7c4dff', '#ffd740', '#64ffda'][Math.floor(R() * 4)], 0, 2.6, 0);
  } else if (type === 'palm') {
    for (let i = 0; i < 5; i++) add(0.45, 0.6, 0.45, '#a1887f', i * 0.12, 0.3 + i * 0.6, 0);
    for (const [x, z] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) add(x ? 1.8 : 0.5, 0.18, z ? 1.8 : 0.5, '#43a047', 0.5 + x * 0.8, 3.1, z * 0.8);
  }
  return g;
}

// ---------------------------------------------------------------- scene
const S = { spec: null };
window.SCENE = { load, frame, ready: false };

async function load(spec, W, H) {
  S.spec = spec; S.W = W; S.H = H; S.R = rng(spec.seed || 1); S.trees = [];
  EDGE = edgeTex();
  const Q = spec.render || {};
  const renderer = new THREE.WebGLRenderer({ antialias: Q.aa ?? true, preserveDrawingBuffer: true });
  renderer.setSize(W, H, false); renderer.setPixelRatio(1);
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = (Q.soft === false ? THREE.PCFShadowMap : THREE.PCFSoftShadowMap);
  renderer.outputColorSpace = THREE.SRGBColorSpace; renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = spec.world?.time === 'night' ? 1.4 : 1.05;
  S.renderer = renderer;
  const scene = new THREE.Scene(); S.scene = scene;
  const T = TIMES[spec.world.time] || TIMES.day, B = BIOMES[spec.world.biome] || BIOMES.meadow;
  const skyC = B.sky && spec.world.time !== 'night' ? B.sky : [T.skyTop, T.skyBot];
  scene.background = skyTex(skyC[0], skyC[1]); scene.fog = new THREE.Fog(col(B.fog && spec.world.time !== 'night' ? B.fog : T.fog), B.fogNear ?? 30, B.fogFar ?? 78);
  // rim light from behind the action: separates characters from the background (no shadow, cheap)
  const rim = new THREE.DirectionalLight(col(spec.world.time === 'sunset' || spec.world.time === 'golden' ? '#ffd0a0' : spec.world.time === 'night' ? '#9fb8ff' : '#e8f4ff'), spec.world.time === 'night' ? 0.9 : 0.7);
  rim.position.set(-10, 9, -22); scene.add(rim);
  scene.add(new THREE.HemisphereLight(col(T.skyBot), col(T.ground), T.hemiI));
  const sun = new THREE.DirectionalLight(col(T.sun), T.sunI); sun.position.set(14, 24, 12); sun.castShadow = true;
  sun.shadow.mapSize.set(Q.shadow ?? 1536, Q.shadow ?? 1536); const sc = sun.shadow.camera; sc.left = -22; sc.right = 22; sc.top = 22; sc.bottom = -22; sc.near = 1; sc.far = 80;
  sun.shadow.bias = -0.0006; sun.shadow.normalBias = 0.02; scene.add(sun, sun.target); S.sun = sun;
  buildWorld(scene, spec.world, B, T);
  S.camera = new THREE.PerspectiveCamera(50, W / H, 0.1, 200);
  // actors
  S.actors = {};
  for (const [id, def] of Object.entries(spec.actors || {})) { const a = character(def); a.def = def; scene.add(a.root); S.actors[id] = a; }
  S.props = (spec.props || []).map(def => { const g = prop(def, S.R); g.userData.def = def; scene.add(g); return g; });
  S.builds = (spec.builds || []).map(b => b.blocks.map((bl, i) => { const m = box(1, 1, 1, bl[3] || '#ef5350'); scene.add(m); return { m, x: bl[0], y: bl[1], z: bl[2], t: b.t0 + i * b.dt, b }; })).flat();
  S.fx = (spec.fx || []).map(f => makeFx(f, scene));
  // overlay
  const ov = document.createElement('canvas'); ov.width = W; ov.height = H; S.ov = ov; S.og = ov.getContext('2d');
  await document.fonts.ready;
  renderer.compile(scene, S.camera);
  window.SCENE.ready = true;
}

function heightAt(world, x, z) {
  const R = rng((world.seed || 7) + Math.floor(x) * 73856093 ^ Math.floor(z) * 19349663);
  const back = -z - (world.flatDepth ?? 9);
  if (back > 0) return Math.max(0, Math.min(5, Math.floor(back * 0.22 + R() * 0.7 + Math.sin(x * 0.3) * 0.9 + Math.sin(x * 0.11 + 1) * 0.8)));
  return 0;
}

function buildWorld(scene, world, B, T) {
  const R = rng((world.seed || 7) * 31 + 5);
  const xs = world.x || [-22, 22], zs = world.z || [-34, 12];
  const cells = [];
  const river = world.river, inRiver = (x, z) => river && Math.abs(z - river.z) <= river.w / 2 && x > (river.x0 ?? -99) && x < (river.x1 ?? 99);
  const pathAt = (x, z) => world.path && Math.abs(z - world.path.z) <= world.path.w / 2;
  const islands = (world.shape || B.shape) === 'islands';
  const onIsland = (x, z) => { const ex = Math.sin(z * 0.7 + 1) * 1.2 + Math.sin(z * 0.23) * 1.5, ez = Math.sin(x * 0.6) * 1.0;
    return Math.abs(x) <= 10 + ex && z >= -13 + ez && z <= 8 - ez; };
  for (let x = xs[0]; x <= xs[1]; x++) for (let z = zs[0]; z <= zs[1]; z++) {
    if (islands && !onIsland(x, z)) continue;
    if (inRiver(x, z)) { cells.push([x, -2, z, B.under]); continue; }
    const h = heightAt(world, x, z);
    const top = pathAt(x, z) ? (world.path.color || '#c8a27a') : (h > 0 ? B.hill[(x + z + 99) % 2] : B.top[Math.floor(R() * 3)]);
    for (let y = Math.max(0, h - 1); y <= h; y++) cells.push([x, y - 1, z, y === h ? top : B.under]);
    if (h === 0 && R() < 0.06 && !pathAt(x, z)) cells.push(['f', x, z]);
  }
  if (islands) { // tapered rock under the main island, and small floating islands around it
    for (let x = -11; x <= 11; x++) for (let z = -14; z <= 9; z++) { if (!onIsland(x, z)) continue;
      const depth = Math.max(1, Math.floor(5 - (Math.abs(x) / 10 + Math.abs(z + 2.5) / 10.5) * 4 + R() * 1.5));
      for (let y = 2; y <= depth; y++) cells.push([x, -y - 1 + 1, z, y > depth - 1 ? '#6d4c41' : B.under]); }
    for (const [cx, cy, cz, r] of [[-17, 3, -16, 2], [15, 5, -22, 3], [-9, 8, -30, 3], [19, -1, -6, 2], [-20, -2, -4, 2]])
      for (let x = -r; x <= r; x++) for (let z = -r; z <= r; z++) { if (x * x + z * z > r * r + 1) continue;
        cells.push([cx + x, cy, cz + z, B.top[0]]); if (x * x + z * z < r * r - 1) cells.push([cx + x, cy - 1, cz + z, B.under]); }
  }
  const blocks = cells.filter(c => c[0] !== 'f');
  const im = new THREE.InstancedMesh(BOX, new THREE.MeshLambertMaterial({ map: EDGE }), blocks.length);
  const m4 = new THREE.Matrix4(), cc = new THREE.Color();
  blocks.forEach((b, i) => { m4.makeTranslation(b[0], b[1] + 0.5, b[2]); im.setMatrixAt(i, m4);
    cc.set(b[3]); const j = (R() - 0.5) * 0.06; cc.offsetHSL(0, 0, j); im.setColorAt(i, cc); });
  im.receiveShadow = true; im.castShadow = true; scene.add(im);
  // flowers / pebbles
  const flowers = cells.filter(c => c[0] === 'f'), fc = ['#ff5252', '#ffeb3b', '#ffffff', '#e040fb', '#40c4ff'];
  for (const f of flowers) { if (Math.abs(f[1]) < 3 && f[2] > -6 && f[2] < 6) continue; const fl = box(0.22, 0.22, 0.22, B.deco === 'cactus' ? '#a1887f' : fc[Math.floor(R() * fc.length)], f[1], 0.12, f[2]); fl.castShadow = false; scene.add(fl); }
  if (river) { const w = new THREE.Mesh(new THREE.BoxGeometry(xs[1] - xs[0] + 1, 0.1, river.w + 1), new THREE.MeshLambertMaterial({ color: col('#4fc3f7'), transparent: true, opacity: 0.85, emissive: col('#0277bd'), emissiveIntensity: 0.15 }));
    w.position.set((xs[0] + xs[1]) / 2, -0.4, river.z); w.receiveShadow = true; scene.add(w); S.water = w; }
  // trees, clear of the action area (|x|<7, z in [-8, 8])
  const n = world.trees ?? 26;
  for (let i = 0; i < n; i++) {
    const x = Math.round(lerp(xs[0] + 2, xs[1] - 2, R())), z = Math.round(lerp(zs[0] + 4, zs[1] - 1, R()));
    if (Math.abs(x) < 8 && z > -10 && z < 9) continue; if (inRiver(x, z) || pathAt(x, z)) continue;
    if (islands && !onIsland(x, z)) continue;
    if (world.path && Math.abs(z - world.path.z) < world.path.w / 2 + 3.5 && Math.abs(x) < 18) continue;  // keep tracks and finish lines visible
    const t = decoTree(B.deco, 0, R); t.position.set(x, heightAt(world, x, z), z); scene.add(t); (S.trees ||= []).push([x, z, heightAt(world, x, z) + 5.5]);
  }
  // clouds
  S.clouds = [];
  for (let i = 0; i < 7; i++) { const g = new THREE.Group(); for (let j = 0; j < 4; j++) g.add(box(2 + R() * 2, 0.8, 1.4 + R(), T === TIMES.night ? '#5c6b94' : '#ffffff', j * 1.4, R() * 0.4, R() * 0.6, { noShadow: true }));
    g.position.set(lerp(-30, 30, R()), (islands && i % 2 ? -7 - R() * 4 : 13 + R() * 6), lerp(-45, -15, R())); g.userData.v = 0.2 + R() * 0.3; scene.add(g); S.clouds.push(g); }
  // ambient air: slow, soft particles that make the world feel alive (never flashing; positions are pure in t)
  const air = world.air ?? B.air ?? (world.biome === 'snow' ? 'snow' : world.time === 'night' ? 'fireflies' : null);
  S.air = [];
  if (air) {
    const AIR = { snow: ['#ffffff', 0.12, 0.6], leaves: ['#ff9800', 0.2, 0.45], sparkle: ['#e1f5fe', 0.09, 0.15], spores: ['#e1bee7', 0.1, 0.25],
      bubbles: ['#e1f5fe', 0.16, -0.5], pollen: ['#fff59d', 0.08, 0.12],
      fireflies: ['#fff59d', 0.1, 0.05] }[air] || ['#ffffff', 0.1, 0.3];
    for (let i = 0; i < 70; i++) {
      const glow = air === 'fireflies' || air === 'sparkle' || air === 'spores' || air === 'pollen';
      const m = box(AIR[1], AIR[1], air === 'leaves' ? 0.04 : AIR[1], air === 'leaves' ? ['#ff9800', '#f4511e', '#fbc02d'][i % 3] : AIR[0], 0, 0, 0,
        { noShadow: true, ...(glow ? { glow: AIR[0] } : {}) });
      m.userData = { x0: lerp(-9, 9, R()), z0: lerp(-12, 6, R()), y0: R() * 9, v: AIR[2] * (0.6 + R() * 0.8), ph: R() * 6.28, kind: air };
      scene.add(m); S.air.push(m);
    }
  }
  if (world.time === 'night') { const st = new THREE.Group(); for (let i = 0; i < 90; i++) st.add(box(0.18, 0.18, 0.18, '#ffffff', lerp(-60, 60, R()), 18 + R() * 30, -60 - R() * 10, { plain: true, glow: '#ffffff', noShadow: true }));
    scene.add(st); const moon = box(3, 3, 0.5, '#fff8e1', 14, 30, -62, { plain: true, glow: '#fff8e1', noShadow: true }); scene.add(moon); }
  else { const s = box(4, 4, 0.5, world.time === 'sunset' ? '#ff7043' : '#fff59d', 16, 26, -64, { plain: true, glow: world.time === 'sunset' ? '#ff7043' : '#fff59d', noShadow: true }); scene.add(s); }
  for (const lp of world.lamps || []) { const g = prop({ kind: 'lamp' }); g.position.set(lp[0], 0, lp[1]); scene.add(g);
    if (world.time === 'night') { const pl = new THREE.PointLight(col('#ffcc80'), 14, 9, 1.6); pl.position.set(lp[0], 2.4, lp[1]); scene.add(pl); } }
}

// ---------------------------------------------------------------- particles
function makeFx(f, scene) {
  const R = rng(Math.floor(f.t * 1000) + 17), n = f.n || ({ confetti: 70, sparkle: 18, puff: 10, hearts: 9, bubbles: 22, splash: 16, smoke: 8 })[f.kind] || 12;
  const palette = { confetti: ['#ff5252', '#ffeb3b', '#69f0ae', '#40c4ff', '#e040fb', '#ff9100'], sparkle: ['#fff59d', '#ffffff'], puff: ['#ffffff', '#eeeeee'],
    hearts: ['#ff4f9a', '#ff80ab'], bubbles: ['#b3e5fc', '#e1f5fe'], splash: ['#4fc3f7', '#b3e5fc'], smoke: ['#eceff1', '#cfd8dc'] }[f.kind] || ['#ffffff'];
  const parts = [];
  for (let i = 0; i < n; i++) {
    const s = f.kind === 'confetti' ? 0.16 : f.kind === 'puff' || f.kind === 'smoke' ? 0.45 : f.kind === 'hearts' ? 0.3 : 0.2;
    const m = box(s, f.kind === 'confetti' ? s * 0.4 : s, s, palette[i % palette.length], 0, 0, 0,
      { noShadow: true, opacity: f.kind === 'bubbles' ? 0.6 : undefined, glow: f.kind === 'sparkle' ? '#fff59d' : undefined, plain: true });
    m.castShadow = false; m.visible = false; scene.add(m);
    const a = R() * TAU, up = f.kind === 'confetti' ? 6 + R() * 4 : f.kind === 'splash' ? 4 + R() * 2 : f.kind === 'hearts' || f.kind === 'bubbles' ? 1.2 + R() : 1.5 + R();
    const sp = f.kind === 'confetti' ? 1.5 + R() * 2.5 : f.kind === 'sparkle' ? 0.6 + R() : 0.8 + R() * 1.2;
    parts.push({ m, vx: Math.cos(a) * sp, vz: Math.sin(a) * sp, vy: up, rot: R() * 8, delay: R() * (f.kind === 'bubbles' ? 1.4 : 0.15) });
  }
  return { f, parts, life: f.life || ({ confetti: 2.6, sparkle: 1.2, puff: 0.9, hearts: 1.8, bubbles: 2.6, splash: 1.0, smoke: 1.6 })[f.kind] || 1.5 };
}
function updFx(fx, t) {
  const { f, parts, life } = fx, p = f.pos || [0, 1, 0];
  for (const q of parts) {
    const a = t - f.t - q.delay;
    if (a < 0 || a > life) { q.m.visible = false; continue; }
    q.m.visible = true; const k = a / life;
    const grav = f.kind === 'confetti' ? 6 : f.kind === 'splash' ? 12 : f.kind === 'hearts' || f.kind === 'bubbles' || f.kind === 'smoke' ? -0.6 : 1;
    const drag = f.kind === 'confetti' ? Math.exp(-a * 1.2) : 1;
    q.m.position.set(p[0] + q.vx * a * drag, p[1] + q.vy * a - 0.5 * grav * a * a, p[2] + q.vz * a * drag);
    if (f.kind === 'confetti') { q.m.rotation.set(q.rot * a, q.rot * a * 0.7, 0); }
    const sc = f.kind === 'puff' || f.kind === 'smoke' ? 0.6 + k * 1.6 : f.kind === 'sparkle' ? Math.sin(k * Math.PI) * 1.4 : 1 - smooth(clamp((k - 0.75) / 0.25));
    if (f.kind === 'confetti') q.m.scale.set(0.16 * sc, 0.06 * sc, 0.16 * sc);
    else if (f.kind === 'puff' || f.kind === 'smoke') q.m.scale.setScalar(0.45 * sc);
    else q.m.scale.setScalar((f.kind === 'hearts' ? 0.3 : 0.2) * Math.max(0.001, sc));
  }
}

// ---------------------------------------------------------------- tracks
function trackAt(keys, t) { // keys: [{t, pos:[x,z] | [x,y,z], ease?}] -> {x,y,z,vx,vz,moving,dist}
  if (!keys || !keys.length) return null;
  const P = k => k.pos.length === 2 ? [k.pos[0], k.y ?? 0, k.pos[1]] : k.pos;
  if (t <= keys[0].t) return { p: P(keys[0]), moving: false, i: 0 };
  for (let i = 0; i < keys.length - 1; i++) {
    const a = keys[i], b = keys[i + 1];
    if (t <= b.t) { const raw = (t - a.t) / Math.max(1e-6, b.t - a.t), e = b.ease === 'linear' ? raw : smooth(raw);
      const pa = P(a), pb = P(b), d = Math.hypot(pb[0] - pa[0], pb[2] - pa[2]);
      return { p: [lerp(pa[0], pb[0], e), lerp(pa[1], pb[1], e), lerp(pa[2], pb[2], e)], dir: d > 0.01 ? Math.atan2(pb[0] - pa[0], pb[2] - pa[2]) : null,
        moving: d > 0.01, speed: d / Math.max(0.1, b.t - a.t), i, seg: d * e, face: d > 0.01 ? b.face : (b.face ?? a.face),
        arrive: a.t, prevDir: d > 0.01 ? null : lastDir(keys, i) }; }
  }
  const last = keys[keys.length - 1]; return { p: P(last), moving: false, i: keys.length - 1, face: last.face, arrive: last.t, prevDir: lastDir(keys, keys.length - 1) };
}
function lastDir(keys, i) { const P = k => [k.pos[0], k.pos[k.pos.length - 1]];
  for (let j = i; j > 0; j--) { const a = P(keys[j - 1]), b = P(keys[j]); if (Math.hypot(b[0] - a[0], b[1] - a[1]) > 0.01) return Math.atan2(b[0] - a[0], b[1] - a[1]); }
  return null; }
const angLerp = (a, b, k) => { let d = ((b - a + Math.PI) % TAU + TAU) % TAU - Math.PI; return a + d * k; };
function distUpTo(keys, t) { let s = 0; const P = k => [k.pos[0], k.pos[k.pos.length - 1]];
  for (let i = 0; i < keys.length - 1; i++) { const a = keys[i], b = keys[i + 1], d = Math.hypot(P(b)[0] - P(a)[0], P(b)[1] - P(a)[1]);
    if (t >= b.t) s += d; else if (t > a.t) { const e = smooth((t - a.t) / (b.t - a.t)); s += d * e; break; } else break; }
  return s; }

function yawAt(id, t) {  // pure: the facing an actor has at time t (no frame-to-frame state)
  const a = S.actors[id], st = trackAt((S.spec.tracks || {})[id], t);
  if (st && st.moving && st.dir !== null) return st.dir;
  if (st && st.face !== undefined) return st.face * Math.PI / 180;
  if (st && st.prevDir !== null && st.prevDir !== undefined) return st.prevDir;
  return (a?.def.face ?? 0) * Math.PI / 180;
}

function updActor(id, a, t) {
  const sp = S.spec, keys = (sp.tracks || {})[id], st = trackAt(keys, t), def = a.def;
  let p = st ? st.p : [def.start?.[0] ?? 0, 0, def.start?.[1] ?? 0];
  // facing: explicit face on key (deg) > travel direction > previous
  let yaw = a._yaw ?? (def.face ?? 0) * Math.PI / 180;
  if (st && st.moving && st.dir !== null) yaw = st.dir;
  else if (st && st.face !== undefined) { const f = st.face * Math.PI / 180, from = st.prevDir ?? f;
    yaw = angLerp(from, f, smooth(clamp((t - (st.arrive ?? -9)) / 0.35))); }
  else if (st && st.prevDir !== null && st.prevDir !== undefined) yaw = st.prevDir;
  a._yaw = yaw;
  const dist = keys ? distUpTo(keys, t) : 0, moving = st && st.moving;
  const seated = def.seat && t >= (def.seat.from ?? 0) && t < (def.seat.until ?? 1e9);
  const amp = moving && !seated ? Math.min(1, (st.speed || 1) / 2.2) : 0, ph = dist * 2.6;
  let y = p[1] + (seated ? def.seat.y : 0), bodyRotX = 0, bodyRotY = 0, sq = 1, expr = def.expr || 'neutral';
  const L = a; // reset pose
  if (L.legL) { L.legL.rotation.x = Math.sin(ph) * 0.7 * amp; L.legR.rotation.x = -Math.sin(ph) * 0.7 * amp;
    L.armL.rotation.set(-Math.sin(ph) * 0.6 * amp, 0, 0.06); L.armR.rotation.set(Math.sin(ph) * 0.6 * amp, 0, -0.06); L.head.rotation.set(0, 0, 0); }
  if (L.legs) L.legs.forEach((l, i) => l.rotation.x = Math.sin(ph * 1.4 + (i % 2 ? Math.PI : 0) + (i > 1 ? Math.PI : 0)) * 0.6 * amp);
  if (L.tail) L.tail.rotation.y = Math.sin(t * 6) * 0.3;
  y += moving && !seated ? Math.abs(Math.sin(ph)) * 0.06 : Math.sin(t * 2.2 + id.length) * 0.015;
  if (seated && L.legL) { L.legL.rotation.x = -1.3; L.legR.rotation.x = -1.3; y -= 0.25; }
  if (L.jelly) { const hop = moving ? Math.abs(Math.sin(ph * 0.8)) : 0; y += hop * 0.5; sq = 1 + (moving ? (hop < 0.2 ? -0.18 : 0.08) : Math.sin(t * 3) * 0.04); }
  // blink
  const blink = ((t + id.length * 0.37) % 3.1) < 0.12;
  for (const act of sp.acts || []) {
    if (act.who !== id) continue; const k = (t - act.t) / (act.dur || 0.8); if (k < 0 || k > 1) continue;
    const d = act.do;
    if (d === 'jump' || d === 'hop') { // anticipation crouch, stretched take-off, squash on landing
      const hgt = act.h ?? (d === 'jump' ? 1.4 : 0.5), pre = d === 'jump' ? 0.18 : 0.1;
      if (k < pre) { const c = Math.sin(Math.PI * k / pre); y -= 0.12 * c; sq = 1 - 0.16 * c; if (L.armL) { L.armL.rotation.x = 0.5 * c; L.armR.rotation.x = 0.5 * c; } }
      else { const k2 = (k - pre) / (1 - pre); y += hgt * Math.sin(Math.PI * k2); sq = k2 < 0.25 ? 1.14 : k2 > 0.9 ? 0.86 : 1.04;
        if (L.legL) { L.legL.rotation.x = -0.6; L.legR.rotation.x = 0.4; L.armL.rotation.x = -2.4; L.armR.rotation.x = -2.4; } } }
    if (d === 'laugh') { y += Math.abs(Math.sin(k * TAU * 3)) * 0.12; bodyRotX = -0.08; expr = 'laugh'; if (L.armL) { L.armL.rotation.set(-0.4, 0, 0.5); L.armR.rotation.set(-0.4, 0, -0.5); } }
    if (d === 'worried') { expr = 'worried'; if (L.armL) { L.armL.rotation.set(-1.6, 0, -0.5); L.armR.rotation.set(-1.6, 0, 0.5); } if (L.head) L.head.rotation.z = Math.sin(k * TAU) * 0.1; }
    if (d === 'dance') { const b = Math.sin(k * TAU * (act.beats || 4)); bodyRotY = b * 0.35; y += Math.abs(b) * 0.12; expr = 'happy';
      if (L.armL) { L.armL.rotation.set(0, 0, 1.4 + b * 0.8); L.armR.rotation.set(0, 0, -1.4 + b * 0.8); } if (L.tail) L.tail.rotation.y = b; }
    if (d === 'clap' && L.armL) { const c = Math.abs(Math.sin(k * TAU * 3)); L.armL.rotation.set(-1.4, 0, -0.5 * c); L.armR.rotation.set(-1.4, 0, 0.5 * c); expr = 'happy'; }
    if (d === 'proud') { expr = 'proud'; bodyRotX = -0.1; if (L.armL) { L.armL.rotation.set(0, 0, 0.5); L.armR.rotation.set(0, 0, -0.5); } }
    if (d === 'wink') expr = 'wink';
    if (d === 'love') expr = 'love';
    if (d === 'peek') { bodyRotX = 0.3 * Math.sin(Math.PI * k); expr = 'surprised'; }
    if (d === 'wave' && L.armR) { L.armR.rotation.set(0, 0, -2.6 + Math.sin(k * TAU * 3) * 0.35); expr = 'happy'; }
    if (d === 'celebrate') { y += Math.abs(Math.sin(k * TAU * 2)) * 0.5; if (L.armL) { L.armL.rotation.set(0, 0, 2.7); L.armR.rotation.set(0, 0, -2.7); } expr = 'celebrate'; if (L.tail) L.tail.rotation.y = Math.sin(t * 18) * 0.6; }
    if (d === 'shake' && L.head) { L.head.rotation.y = Math.sin(k * TAU * 3) * 0.45; expr = act.expr || 'sad'; }
    if (d === 'nod' && L.head) { L.head.rotation.x = Math.sin(k * TAU * 2) * 0.25; expr = 'happy'; }
    if (d === 'surprised') { y += 0.35 * Math.sin(Math.PI * clamp(k * 3)); expr = 'surprised'; if (L.armL) { L.armL.rotation.z = 1.2; L.armR.rotation.z = -1.2; } }
    if (d === 'sad') { expr = 'sad'; if (L.head) L.head.rotation.x = 0.25; bodyRotX = 0.08; }
    if (d === 'happy') expr = 'happy';
    if (d === 'think') { expr = 'determined'; if (L.armR) L.armR.rotation.set(-2.0, 0, -0.6); if (L.head) L.head.rotation.z = 0.12; }
    if (d === 'push' && L.armL) { L.armL.rotation.x = -1.45; L.armR.rotation.x = -1.45; bodyRotX = 0.25; expr = 'determined'; }
    if (d === 'carry' && L.armL) { L.armL.rotation.x = -2.9; L.armR.rotation.x = -2.9; }
    if (d === 'spin') bodyRotY = TAU * easeOut(k);
    if (d === 'fall') { const kk = clamp(k * 2); bodyRotX = -1.2 * Math.sin(Math.PI * kk) * (k < 0.5 ? 1 : 0); expr = 'surprised'; y += 0.2 * Math.sin(Math.PI * kk); }
    if (d === 'dizzy') { bodyRotY = Math.sin(k * TAU * 2) * 0.3; if (L.head) L.head.rotation.z = Math.sin(k * TAU * 3) * 0.25; expr = 'sleepy'; }
    if (d === 'sleep') { expr = 'sleepy'; if (L.head) L.head.rotation.x = 0.3; y -= 0.05; }
    if (d === 'look') { yaw = (act.face ?? 0) * Math.PI / 180; a._yaw = yaw; }
    if (d === 'expr') expr = act.expr;
  }
  if (blink && (expr === 'neutral' || expr === 'determined' || expr === 'worried')) expr = 'sleepy';
  a.root.position.set(p[0], y, p[2]); a.root.rotation.set(0, yaw + bodyRotY, 0); a.body.rotation.x = bodyRotX;
  a.body.scale.set(1 / Math.sqrt(sq), sq, 1 / Math.sqrt(sq)); a.setFace(expr);
  let sc = a.def.scaleKeys ? 1 : a.def.scale || 1;  // scaleKeys hold absolute scales
  if (a.def.scaleKeys) { const K = a.def.scaleKeys; let v = K[0][1];
    for (let i = 0; i < K.length - 1; i++) if (t >= K[i][0]) v = t >= K[i + 1][0] ? K[i + 1][1] : lerp(K[i][1], K[i + 1][1], backOut(clamp((t - K[i][0]) / (K[i + 1][0] - K[i][0]))));
    sc *= Math.max(0.001, v); }
  a.root.scale.setScalar(sc);
}

function updProp(g, t) {
  const d = g.userData.def; let pos = d.pos ? [...d.pos] : [0, 0, 0]; if (pos.length === 2) pos = [pos[0], 0, pos[1]];
  let s = d.scale ?? 1, vis = true;
  if (d.appear !== undefined) { const k = (t - d.appear) / 0.4; vis = k >= 0; s *= backOut(clamp(k)); }
  if (d.hide !== undefined) { const k = (t - d.hide) / 0.3; if (k >= 1) vis = false; else if (k > 0) s *= 1 - smooth(k); }
  if (d.moves) { const st = trackAt([{ t: -1e9, pos: pos }, ...d.moves.map(m => ({ t: m.t, pos: m.to, ease: m.ease }))], t); if (st) pos = st.p;
    if (st && st.moving && d.faceTravel) g.rotation.y = st.dir; }
  for (const c of [d.carry, ...(d.carries || [])]) { if (!c) continue; // several carriers in turn (chase: hero -> pet -> hero)
    if (t >= c.t0 && t <= (c.t1 ?? 1e9)) { const a = S.actors[c.who]; if (a) { const off = c.off || [0, a.height + 0.25, 0];
    const yw = a.root.rotation.y; pos = [a.root.position.x + Math.sin(yw) * off[2] + Math.cos(yw) * off[0], a.root.position.y + off[1], a.root.position.z + Math.cos(yw) * off[2] - Math.sin(yw) * off[0]]; } } }
  if (d.ride) { const a = S.actors[d.ride.who]; if (a && t >= (d.ride.t0 ?? -1e9) && t <= (d.ride.t1 ?? 1e9)) {
    const yw = a._yaw ?? a.root.rotation.y, bk = d.ride.back || 0;
    pos = [a.root.position.x - Math.sin(yw) * bk, 0, a.root.position.z - Math.cos(yw) * bk]; g.rotation.y = yw; } }
  if (g.userData.bob) pos[1] += Math.sin(t * 2 + pos[0]) * 0.15;
  g.visible = vis && s > 0.001; g.position.set(pos[0], pos[1], pos[2]); g.scale.setScalar(Math.max(0.001, s));
  if (d.rot !== undefined && !d.ride && !d.faceTravel) g.rotation.y = d.rot * Math.PI / 180;
  if (g.userData.spin) g.rotation.y = t * 1.8;
  if (g.userData.lid) { const k = d.open !== undefined ? easeOut(clamp((t - d.open) / 0.5)) : 0; if (g.userData.giftLid) { g.userData.lid.position.y = 0.7 + k * 1.2; g.userData.lid.rotation.z = k * 0.6; } else g.userData.lid.rotation.x = -k * 1.9; }
  if (g.userData.wheels) { const mv = d.ride ? S.actors[d.ride.who] : null; const dist = mv && S.spec.tracks[d.ride.who] ? distUpTo(S.spec.tracks[d.ride.who], t) : t * (d.wheelSpeed || 0);
    g.userData.wheels.forEach(w => w.rotation.x = dist * 2.2); }
  if (g.userData.gear) g.userData.gear.rotation.z = (d.gearFrom !== undefined && t > d.gearFrom) ? (t - d.gearFrom) * 4 : 0;
  if (d.wobble !== undefined) { const k = (t - d.wobble) / 1.2; if (k > 0 && k < 1) g.rotation.z = Math.sin(k * TAU * 3) * 0.12 * (1 - k); }
  if (d.fly !== undefined && t > d.fly) { const a = t - d.fly; g.position.y += 0.5 * 3.5 * a * a; }
  if (d.topple !== undefined) { const k = clamp((t - d.topple) / 0.32), a = 1.32 * k * k; // falls forward along its facing
    g.rotation.order = 'YXZ'; g.rotation.x = a; }
  if (g.userData.bell) { const k = d.ring !== undefined ? (t - d.ring) / 1.6 : -1; g.userData.bell.rotation.z = k > 0 && k < 1 ? Math.sin(k * TAU * 3) * 0.5 * (1 - k) : 0; }
  if (g.userData.door) { const k = d.open !== undefined ? easeOut(clamp((t - d.open) / 0.6)) : 0; g.userData.door.rotation.y = -k * 1.9; }
}

function updBuilds(t) {
  for (const q of S.builds) {
    const b = q.b; let k = (t - q.t) / 0.45;
    if (k < 0) { q.m.visible = false; continue; }
    q.m.visible = true; k = clamp(k); let y = q.y + 0.5 + (1 - bounceOut(k)) * 6, x = q.x, z = q.z, rx = 0, rz = 0, s = 1;
    if (b.grow) { y = q.y + 0.5; s = Math.max(0.001, backOut(k)); }
    if (b.collapse !== undefined && t > b.collapse) { const a = t - b.collapse, R = rng(Math.floor(q.x * 7 + q.y * 131 + q.z * 13 + 5));
      const vx = (R() - 0.5) * 4, vz = (R() - 0.2) * 3; x += vx * a; z += vz * a; y = Math.max(0.5, y + 3 * a - 6 * a * a); rx = a * 4 * (R() - 0.5); rz = a * 4 * (R() - 0.5);
      s = 1 - smooth(clamp((a - 1.0) / 0.5)); if (s <= 0.001) { q.m.visible = false; continue; } }
    if (b.grow && b.collapse === undefined) { q.m.position.set(x, y, z); q.m.rotation.set(0, 0, 0); q.m.scale.setScalar(s); continue; }
    q.m.position.set(x, y, z); q.m.rotation.set(rx, 0, rz); q.m.scale.setScalar(s);
  }
}

// Automatic framing: a 9:16 frame is narrow (≈29° wide at fov 50), so a wide or medium shot dollies back
// until every visible character near the look point fits with a margin. Weights fade with distance and scale,
// so the dolly is continuous and frames stay a pure function of t.
const V3 = (x, y, z) => new THREE.Vector3(x, y, z);
function fitFrame(from, look, fov) {
  const f = V3(look[0] - from[0], look[1] - from[1], look[2] - from[2]), d = f.length(); f.normalize();
  const r = V3(0, 0, 0).crossVectors(f, V3(0, 1, 0)).normalize(), u = V3(0, 0, 0).crossVectors(r, f);
  const tv = Math.tan(fov * Math.PI / 360) * 0.86, th = tv * S.W / S.H;
  let need = d;
  for (const a of Object.values(S.actors)) {
    const s = a.root.scale.x, p = a.root.position; if (s < 0.15 || !a.root.visible) continue;
    const w = clamp((7.5 - Math.hypot(p.x - look[0], p.z - look[2])) / 2.5) * clamp((s - 0.15) / 0.5);
    if (w <= 0) continue;
    const hh = (a.height || 1.5) * s, q = V3(p.x - look[0], p.y + hh / 2 - look[1], p.z - look[2]);
    const req = Math.max((Math.abs(q.dot(r)) + 0.55 * s) / th, (Math.abs(q.dot(u)) + hh / 2 + 0.1) / tv) - q.dot(f);
    if (req > d) need = Math.max(need, d + w * (req - d));
  }
  need = Math.min(need, d * 2.6);
  return [look[0] - f.x * need, look[1] - f.y * need, look[2] - f.z * need];
}

// Clear line of sight: the camera never sits inside a hill, a tree or a character, and nothing stands between
// it and the look point. The smallest crane-up that clears the view is found by bisection (continuous in t).
function blockedAt(x, y, z, skip) {
  if (y < heightAt(S.spec.world, x, z) + 0.3) return true;
  for (const [tx, tz, top] of S.trees) if (Math.abs(x - tx) < 2.1 && Math.abs(z - tz) < 2.1 && y < top) return true;
  for (const [id, a] of Object.entries(S.actors)) {
    if (skip.has(id)) continue; const s = a.root.scale.x, p = a.root.position; if (s < 0.15) continue;
    if (Math.hypot(x - p.x, z - p.z) < 0.55 * s + 0.15 && y > p.y - 0.1 && y < p.y + (a.height || 1.5) * s + 0.1) return true;
  }
  return false;
}
function segBlocked(c, look, skip) {
  for (let i = 2; i <= 24; i++) { const k = i / 24; if (blockedAt(lerp(look[0], c[0], k), lerp(look[1], c[1], k), lerp(look[2], c[2], k), skip)) return true; }
  return false;
}
function clearView(from, look, follow) {
  const skip = new Set(follow ? [follow] : []);
  for (const [id, a] of Object.entries(S.actors)) { const p = a.root.position; if (Math.hypot(look[0] - p.x, look[2] - p.z) < 0.7 * a.root.scale.x + 0.2) skip.add(id); }
  if (!segBlocked(from, look, skip)) return from;
  let lo = 0, hi = 8;
  if (segBlocked([from[0], from[1] + hi, from[2]], look, skip)) return from;
  for (let i = 0; i < 9; i++) { const m = (lo + hi) / 2; if (segBlocked([from[0], from[1] + m, from[2]], look, skip)) lo = m; else hi = m; }
  return [from[0], from[1] + hi, from[2]];
}

function updCamera(t) {
  const shots = S.spec.shots; let sh = shots[shots.length - 1];
  for (const s of shots) if (t >= s.t0 && t < s.t1) { sh = s; break; }
  const k = smooth(clamp((t - sh.t0) / Math.max(0.01, sh.t1 - sh.t0)));
  const v = (a, b) => b ? [lerp(a[0], b[0], k), lerp(a[1], b[1], k), lerp(a[2], b[2], k)] : a;
  let from = v(sh.from, sh.to), look = v(sh.look, sh.lookTo);
  if (sh.follow) { const a = S.actors[sh.follow] || null; const pr = a ? a.root.position : null;
    if (pr) { const o = sh.offset || [0, 4, 9], lo = sh.lookOff || [0, 1.2, 0];
      // offsets are in the actor's own frame (+z = the way it faces) so a close-up shows the face, not the back.
      // The facing is read once per shot (at its middle) so the camera does not swing; it stays on the open
      // (+z) side of the world, within ±100° of the default view.
      let yw = sh.world ? 0 : yawAt(sh.follow, (sh.t0 + sh.t1) / 2);
      yw = Math.atan2(Math.sin(yw), Math.cos(yw)); yw = Math.max(-1.75, Math.min(1.75, yw));
      const c = Math.cos(yw), s = Math.sin(yw), ox = o[0] * c + o[2] * s, oz = -o[0] * s + o[2] * c;
      from = [pr.x + ox, o[1], pr.z + oz]; look = [pr.x + lo[0], lo[1], pr.z + lo[2]]; } }
  const fov = (sh.fov || 50) * (1 - (sh.push || 0) * k);
  if (!sh.follow && sh.fit !== false) from = fitFrame(from, look, fov);
  if (!sh.still) { from = [from[0] + Math.sin(t * 0.71) * 0.07, from[1] + Math.sin(t * 0.53 + 1) * 0.05, from[2] + Math.sin(t * 0.37 + 2) * 0.05]; }
  from = clearView(from, look, sh.follow);
  const shake = sh.shake && t - sh.t0 < 0.5 ? Math.sin(t * 60) * 0.05 * (1 - (t - sh.t0) / 0.5) : 0;
  S.camera.fov = fov; S.camera.updateProjectionMatrix();
  S.camera.position.set(from[0] + shake, from[1], from[2]); S.camera.lookAt(look[0], look[1], look[2]);
  S.sun.position.set(look[0] + 14, 24, look[2] + 12); S.sun.target.position.set(look[0], 0, look[2]);
}

function overlay(t) {
  const g = S.og, W = S.W, H = S.H; g.clearRect(0, 0, W, H);
  g.filter = S.spec.grade || 'saturate(1.08) contrast(1.05)'; g.drawImage(S.renderer.domElement, 0, 0); g.filter = 'none';
  const B = BIOMES[S.spec.world.biome] || {}; if (B.tint && S.spec.world.time !== 'night') { g.save(); g.globalCompositeOperation = 'multiply'; g.fillStyle = B.tint; g.globalAlpha = 0.35; g.fillRect(0, 0, W, H); g.restore(); }
  emotes(t);
  const sp = S.spec, title = sp.titleCard ? sp.title : null;
  if (title) { const a = t < 0.3 ? t / 0.3 : t > 2.6 ? 1 - clamp((t - 2.6) / 0.5) : 1;
    if (a > 0) { g.save(); g.globalAlpha = a; const fs = Math.round(W * 0.062); g.font = `700 ${fs}px "Noto Kufi Arabic", "Noto Sans Arabic"`; g.direction = 'rtl'; g.textAlign = 'center';
      const tw = g.measureText(title).width, pw = tw + fs * 1.4, ph = fs * 1.9, x = W / 2, y = H * 0.14;
      g.fillStyle = 'rgba(255,255,255,0.94)'; g.beginPath(); g.roundRect(x - pw / 2, y - ph / 2, pw, ph, ph / 2); g.fill();
      g.lineWidth = Math.max(4, fs * 0.12); g.strokeStyle = sp.accent || '#ff7043'; g.stroke();
      g.fillStyle = '#263238'; g.textBaseline = 'middle'; g.fillText(title, x, y + fs * 0.06); g.restore(); } }
  // soft vignette
  const gr = g.createRadialGradient(W / 2, H / 2, H * 0.35, W / 2, H / 2, H * 0.75); gr.addColorStop(0, 'rgba(0,0,0,0)'); gr.addColorStop(1, 'rgba(0,0,0,0.18)');
  g.fillStyle = gr; g.fillRect(0, 0, W, H);
  const fade = Math.min(clamp(t / 0.35), clamp((sp.duration - t) / 0.5));
  if (fade < 1) { g.fillStyle = `rgba(0,0,0,${1 - fade})`; g.fillRect(0, 0, W, H); }
}

// Comic emotes above heads (!, ?, z, stars): a wordless way to show what a character feels or thinks.
const EMOTE = { surprised: '!', think: '?', sleep: 'z', dizzy: '*', worried: '!?', love: 'heart' };
function emotes(t) {
  const g = S.og, W = S.W, H = S.H, v = new THREE.Vector3();
  for (const act of S.spec.acts || []) {
    const e = act.emote ?? EMOTE[act.do]; if (!e) continue;
    const k = (t - act.t) / Math.max(0.5, act.dur || 0.8); if (k < 0 || k > 1) continue;
    const a = S.actors[act.who]; if (!a || !a.root.visible) continue;
    v.set(a.root.position.x, a.root.position.y + (a.height || 1.4) * a.root.scale.y + 0.75, a.root.position.z).project(S.camera);
    if (v.z > 1 || Math.abs(v.x) > 1.1 || Math.abs(v.y) > 1.1) continue;
    const x = (v.x + 1) / 2 * W, y = (1 - v.y) / 2 * H, pop = backOut(clamp(k * 5)), fade = 1 - smooth(clamp((k - 0.8) / 0.2));
    const r = W * 0.05 * pop; if (r < 1) continue;
    g.save(); g.globalAlpha = fade; g.translate(x, y + Math.sin(t * 6) * W * 0.004);
    g.fillStyle = '#ffffff'; g.strokeStyle = '#263238'; g.lineWidth = Math.max(2, W * 0.006);
    g.beginPath(); g.arc(0, 0, r, 0, TAU); g.fill(); g.stroke();
    if (e === 'heart') { const h = r * 0.55; g.fillStyle = '#ff4f7a'; g.beginPath(); g.moveTo(0, h * 0.9); g.bezierCurveTo(-h * 1.6, -h * 0.2, -h * 0.6, -h * 1.4, 0, -h * 0.4); g.bezierCurveTo(h * 0.6, -h * 1.4, h * 1.6, -h * 0.2, 0, h * 0.9); g.fill(); }
    else if (e === '*') { g.fillStyle = '#ffb300'; for (let i = 0; i < 3; i++) { const an = t * 5 + i * TAU / 3; g.beginPath(); g.arc(Math.cos(an) * r * 0.45, Math.sin(an) * r * 0.3, r * 0.17, 0, TAU); g.fill(); } }
    else { g.fillStyle = e === 'z' ? '#5c6bc0' : '#e53935'; g.font = `900 ${Math.round(r * 1.25)}px "Noto Kufi Arabic", sans-serif`; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(e, 0, r * 0.06); }
    g.restore();
  }
}

function renderOnly(t) {
  for (const [id, a] of Object.entries(S.actors)) updActor(id, a, t);
  for (const g of S.props) updProp(g, t);
  updBuilds(t); for (const f of S.fx) updFx(f, t);
  for (const c of S.clouds) { c.userData.x0 ??= c.position.x; c.position.x = c.userData.x0 + t * c.userData.v; }
  if (S.water) S.water.position.y = -0.4 + Math.sin(t * 2) * 0.03;
  for (const m of S.air || []) { const u = m.userData;
    const y = u.kind === 'fireflies' || u.kind === 'sparkle' || u.kind === 'pollen' ? 0.6 + (u.y0 % 4) + Math.sin(t * 0.9 + u.ph) * 0.5 : ((u.y0 - u.v * t) % 9 + 9) % 9;
    m.position.set(u.x0 + Math.sin(t * 0.5 + u.ph) * 0.8, y, u.z0 + Math.cos(t * 0.4 + u.ph) * 0.5);
    m.rotation.set(t * 0.7 + u.ph, t * 0.5, 0); }
  updCamera(t); S.renderer.render(S.scene, S.camera);
  S.renderer.getContext().finish();
}
function frame(t, q = 0.9) { renderOnly(t); overlay(t); return S.ov.toDataURL('image/jpeg', q); }
window.SCENE.renderOnly = renderOnly;
