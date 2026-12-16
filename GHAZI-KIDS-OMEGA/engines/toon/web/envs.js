// Worlds for the toon renderer. Original, stylised places inspired by Saudi architecture and landscapes
// (Najdi mud-brick courtyards, Hijazi wooden bay windows, Asir terraces, AlUla sandstone, the Red Sea),
// never a copy of a real building or a photograph. Each world has foreground, middle and far layers.
import * as THREE from '../../blocky/web/vendor/three.module.min.js';
import { mat, sph, grp, TAU } from './chars.js';

const lerp = (a, b, k) => a + (b - a) * k;
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
function R(seed) { let a = seed >>> 0; return () => { a = (a + 0x6D2B79F5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
function tex(w, h, draw, rep) { const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; if (rep) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(rep[0], rep[1]); } return t; }
const noiseTex = (base, spots, n, rep, size = 3) => tex(256, 256, (g, w) => { g.fillStyle = base; g.fillRect(0, 0, w, w); const r = R(n);
  for (let i = 0; i < 900; i++) { g.fillStyle = spots[i % spots.length]; g.globalAlpha = 0.18 + r() * 0.25; g.beginPath(); g.arc(r() * w, r() * w, size * (0.4 + r()), 0, TAU); g.fill(); } }, rep);
function box(w, h, d, color, x, y, z, o) { const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), color.isMaterial ? color : mat(color, o)); m.position.set(x, y, z); m.castShadow = true; m.receiveShadow = true; return m; }
function rbox(w, h, d, r, color, x, y, z, o) { // rounded box via extrude
  const s = new THREE.Shape(); const W = w / 2 - r, H = h / 2 - r;
  s.moveTo(-W, -h / 2); s.lineTo(W, -h / 2); s.quadraticCurveTo(w / 2, -h / 2, w / 2, -H); s.lineTo(w / 2, H); s.quadraticCurveTo(w / 2, h / 2, W, h / 2);
  s.lineTo(-W, h / 2); s.quadraticCurveTo(-w / 2, h / 2, -w / 2, H); s.lineTo(-w / 2, -H); s.quadraticCurveTo(-w / 2, -h / 2, -W, -h / 2);
  const g = new THREE.ExtrudeGeometry(s, { depth: d - 2 * r, bevelEnabled: true, bevelThickness: r, bevelSize: r * 0.9, bevelSegments: 3, curveSegments: 6 });
  g.translate(0, 0, -(d - 2 * r) / 2); const m = new THREE.Mesh(g, color.isMaterial ? color : mat(color, o)); m.position.set(x, y, z); m.castShadow = m.receiveShadow = true; return m;
}
export { box, rbox, tex, R };

function skyDome(top, mid, bot) {
  const t = tex(8, 512, (g, w, h) => { const gr = g.createLinearGradient(0, 0, 0, h); gr.addColorStop(0, top); gr.addColorStop(0.55, mid); gr.addColorStop(1, bot); g.fillStyle = gr; g.fillRect(0, 0, w, h); });
  const m = new THREE.Mesh(new THREE.SphereGeometry(180, 32, 16), new THREE.MeshBasicMaterial({ map: t, side: THREE.BackSide, fog: false })); return m;
}
function cloud(x, y, z, s, r) { const g = grp(x, y, z); for (let i = 0; i < 6; i++) g.add(sph(1, '#ffffff', (i - 2.5) * 0.9 + r() * 0.4, Math.sin(i) * 0.3 + r() * 0.3, r() * 0.6, 1.1 + r() * 0.5, 0.8 + r() * 0.3, 1, { rough: 1, shadow: false })); g.scale.setScalar(s); return g; }
export function palm(x, z, h = 4, r = R(5)) {
  const g = grp(x, 0, z); const trunkM = mat('#9c7a52', { rough: 0.9 });
  for (let i = 0; i < 9; i++) { const s = sph(0.17 - i * 0.008, trunkM, Math.sin(i * 0.4) * 0.12 * (i / 9), i * h / 9 + 0.2, 0, 1, 1.4, 1, { seg: 12 }); g.add(s); }
  const top = grp(Math.sin(3.6) * 0.12, h + 0.1, 0); g.add(top);
  for (let i = 0; i < 9; i++) { const a = i * TAU / 9 + r() * 0.3, f = grp(); f.rotation.y = a; const leaf = grp(); leaf.rotation.z = -0.9 - r() * 0.4; f.add(leaf);
    for (let j = 0; j < 6; j++) leaf.add(sph(0.22 - j * 0.02, '#3f9a46', 0, j * 0.32 + 0.15, 0, 0.35, 1.4, 1.2, { seg: 10 })); top.add(f); }
  for (let i = 0; i < 5; i++) top.add(sph(0.09, '#c97b2e', Math.cos(i) * 0.15, -0.15, Math.sin(i) * 0.15, 1, 1, 1, { seg: 10 }));
  return g;
}
export function tree(x, z, s = 1, color = '#58a85a', r = R(9)) {
  const g = grp(x, 0, z); g.add(Object.assign(new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.18, 1.4, 10), mat('#8a6040')), { castShadow: true }));
  g.children[0].position.y = 0.7;
  for (let i = 0; i < 5; i++) g.add(sph(0.7 + r() * 0.25, color, (r() - 0.5) * 0.9, 1.7 + r() * 0.6, (r() - 0.5) * 0.9, 1, 0.9, 1, { seg: 14, rough: 0.9 }));
  g.scale.setScalar(s); return g;
}
function bush(x, z, s, color, r, flowers) { const g = grp(x, 0, z); for (let i = 0; i < 4; i++) g.add(sph(0.35, color, (r() - 0.5) * 0.6, 0.25 + r() * 0.1, (r() - 0.5) * 0.4, 1, 0.8, 1, { seg: 12, rough: 0.9 }));
  if (flowers) for (let i = 0; i < 6; i++) g.add(sph(0.06, flowers[i % flowers.length], (r() - 0.5) * 0.7, 0.45 + r() * 0.15, 0.1 + r() * 0.25, 1, 1, 1, { seg: 8 }));
  g.scale.setScalar(s); return g; }
function najdiWall(len, h, color, x, z, rotY, opts = {}) { // mud-brick wall with triangular crenellations and small triangle vents
  const g = grp(x, 0, z); g.rotation.y = rotY || 0; const m = mat('#ffffff', { map: noiseTex(color, ['#b98d5f', '#e7c79a', '#a97f55'], 3, [len / 2, h / 2], 2), rough: 0.95 });
  g.add(box(len, h, 0.4, m, 0, h / 2, 0));
  const tri = new THREE.Shape(); tri.moveTo(-0.22, 0); tri.lineTo(0.22, 0); tri.lineTo(0, 0.42); const tg = new THREE.ExtrudeGeometry(tri, { depth: 0.36, bevelEnabled: false });
  for (let xx = -len / 2 + 0.3; xx < len / 2; xx += 0.62) { const c = new THREE.Mesh(tg, m); c.position.set(xx, h, -0.18); c.castShadow = true; g.add(c); }
  for (let xx = -len / 2 + 1; xx < len / 2 - 0.5; xx += 1.6) { const v = new THREE.Mesh(tg, mat('#5a3d28')); v.scale.set(0.35, 0.35, 0.1); v.position.set(xx, h - 0.7, 0.2); g.add(v); }
  g.add(box(len, 0.12, 0.44, mat('#c79b68', { rough: 1 }), 0, h - 0.25, 0));
  if (opts.door) { const d = grp(opts.door, 0, 0.21); d.add(box(1.1, 2.0, 0.08, mat('#ffffff', { map: tex(128, 256, (gg, w, hh) => { gg.fillStyle = '#7a4a2a'; gg.fillRect(0, 0, w, hh); gg.fillStyle = '#e0b048';
      for (let y = 20; y < hh; y += 46) for (let x2 = 14; x2 < w; x2 += 34) { gg.beginPath(); gg.moveTo(x2, y); gg.lineTo(x2 + 10, y + 12); gg.lineTo(x2, y + 24); gg.lineTo(x2 - 10, y + 12); gg.fill(); }
      gg.fillStyle = '#2f9e8f'; gg.fillRect(0, 0, w, 10); gg.fillRect(0, hh - 10, w, 10); }) }), 0, 1.0, 0)); g.add(d); }
  return g;
}
function roshanFacade(x, z, w, h, color, wood, r) { // Hijazi-inspired coral-stone house with wooden bay windows (original simplification)
  const g = grp(x, 0, z); const stone = mat('#ffffff', { map: noiseTex(color, ['#d8cdb8', '#f6efe1', '#cbbfa8'], 11, [w / 2, h / 2], 2), rough: 0.95 });
  g.add(box(w, h, 1, stone, 0, h / 2, -0.5));
  const lat = mat('#ffffff', { map: tex(64, 128, (gg, W2, H2) => { gg.fillStyle = wood; gg.fillRect(0, 0, W2, H2); gg.strokeStyle = 'rgba(0,0,0,0.35)'; gg.lineWidth = 2;
    for (let i = -H2; i < W2 + H2; i += 8) { gg.beginPath(); gg.moveTo(i, 0); gg.lineTo(i + H2, H2); gg.stroke(); gg.beginPath(); gg.moveTo(i, H2); gg.lineTo(i + H2, 0); gg.stroke(); } }) , rough: 0.8 });
  for (let i = 0; i < Math.floor(w / 1.8); i++) { const xx = -w / 2 + 0.9 + i * 1.8; const fl = 1 + Math.floor(r() * 2);
    for (let f = 1; f <= fl; f++) { g.add(box(1.1, 1.5, 0.5, lat, xx, f * 2.1 + 0.3, 0.2)); g.add(box(1.25, 0.12, 0.6, mat(wood), xx, f * 2.1 - 0.5, 0.2)); g.add(box(1.25, 0.12, 0.6, mat(wood), xx, f * 2.1 + 1.1, 0.2)); } }
  g.add(box(w, 0.2, 1.1, mat('#e8dcc4'), 0, h + 0.1, -0.5));
  return g;
}
function awning(x, z, w, c1, c2) { const t = tex(128, 32, (g, W) => { for (let i = 0; i < 8; i++) { g.fillStyle = i % 2 ? c1 : c2; g.fillRect(i * W / 8, 0, W / 8, 32); } });
  const m = new THREE.Mesh(new THREE.PlaneGeometry(w, 1.2), mat('#ffffff', { map: t, side: THREE.DoubleSide })); m.position.set(x, 2.3, z); m.rotation.x = -1.0; m.castShadow = true; return m; }
function terraceHills(scene, r) { // Asir-inspired green terraces with small colourful houses in the distance
  const cols = ['#5aa65a', '#4f9a52', '#66b25f', '#5d9e4e'];
  for (let i = 0; i < 4; i++) { for (let j = 0; j < 6; j++) { const m = sph(1, cols[(i + j) % 4], -24 + j * 9 + r() * 3, 0, -18 - i * 6, 5 + r() * 2, 2.2 + i * 1.6 + r(), 4, { seg: 18, rough: 1 }); m.receiveShadow = true; scene.add(m); } }
  const hc = ['#f4efe6', '#e9d9c3'], band = ['#e3735e', '#2f9e8f', '#f2c14e', '#5b7bd5'];
  for (let i = 0; i < 9; i++) { const x = -16 + i * 4 + r() * 2, z = -16 - r() * 5, y = 1.5 + r() * 3; const h = grp(x, y, z);
    h.add(box(1.4, 1.6, 1.2, hc[i % 2], 0, 0.8, 0)); for (let k = 0; k < 3; k++) h.add(box(1.42, 0.1, 1.22, band[(i + k) % 4], 0, 0.4 + k * 0.45, 0)); scene.add(h); }
}
function dunes(scene, color, r) { for (let i = 0; i < 14; i++) { const m = sph(1, color, -40 + i * 6 + r() * 4, -0.4, -14 - r() * 14, 5 + r() * 4, 1.4 + r() * 1.8, 4 + r() * 3, { seg: 18, rough: 1 }); m.receiveShadow = true; scene.add(m); } }
function sandstone(scene, r, near) { // AlUla-inspired sculpted rocks (generic, not a specific landmark)
  const cols = ['#c9784a', '#b9683e', '#d48a5a', '#a85a36'];
  const rock = (x, z, s) => { const g = grp(x, 0, z); let y = 0; for (let i = 0; i < 4; i++) { const w = (1.6 - i * 0.25) * s; g.add(sph(1, cols[(((i + Math.floor(x)) % 4) + 4) % 4], (r() - 0.5) * 0.4 * s, y + w * 0.55, 0, w, w * 0.7, w * 0.85, { seg: 18, rough: 1 })); y += w * 0.95; } return g; };
  for (let i = 0; i < 7; i++) scene.add(rock(-22 + i * 7 + r() * 3, -16 - r() * 10, 2 + r() * 2));
  if (near) scene.add(rock(near[0], near[1], near[2]));
}
function coral(x, z, kind, color, r) { const g = grp(x, 0, z);
  if (kind === 0) { for (let i = 0; i < 6; i++) { const b = grp(); b.rotation.set((r() - 0.5) * 1.1, r() * TAU, (r() - 0.5) * 1.1); const c = new THREE.Mesh(new THREE.CapsuleGeometry(0.07, 0.6, 4, 8), mat(color, { rough: 0.7 })); c.position.y = 0.35; b.add(c); g.add(b); } }
  else if (kind === 1) g.add(sph(0.45, color, 0, 0.25, 0, 1, 0.6, 1, { map: tex(64, 64, (gg) => { gg.fillStyle = color; gg.fillRect(0, 0, 64, 64); gg.strokeStyle = 'rgba(0,0,0,0.2)'; gg.lineWidth = 3; for (let i = 0; i < 8; i++) { gg.beginPath(); gg.arc(32, 32, i * 5, 0, TAU); gg.stroke(); } }) }));
  else { const f = new THREE.Mesh(new THREE.CircleGeometry(0.6, 20), mat(color, { side: THREE.DoubleSide, rough: 0.8 })); f.position.y = 0.6; g.add(f); }
  return g; }

const ENVS = {
  courtyard: { sky: ['#4aa3e8', '#9fd3f7', '#e9f4fb'], ground: () => noiseTex('#e3c79a', ['#d2b183', '#ecd5ad', '#c9a476'], 2, [14, 14], 3), fog: '#dcecf5', fogR: [28, 90], sun: [8, 14, 9], exposure: 1.0 },
  garden: { sky: ['#4aa3e8', '#a7dbfa', '#eef8ff'], ground: () => noiseTex('#79c25d', ['#6ab452', '#88cf69', '#5ea64a'], 4, [16, 16], 3), fog: '#d6eef9', fogR: [25, 85], sun: [7, 13, 10] },
  playroom: { sky: ['#f6efe6', '#f6efe6', '#f6efe6'], ground: () => tex(256, 256, (g, w) => { for (let i = 0; i < 8; i++) { g.fillStyle = i % 2 ? '#d9a87a' : '#e2b386'; g.fillRect(0, i * 32, w, 32); g.fillStyle = 'rgba(90,50,20,0.25)'; g.fillRect(0, i * 32, w, 2); } }, [8, 8]), fog: '#f6efe6', fogR: [20, 60], sun: [4, 9, 7], exposure: 1.05, indoor: true },
  beach: { sky: ['#2f8fe0', '#8fd0f6', '#f3f8fb'], ground: () => noiseTex('#f0d9a4', ['#e6c98e', '#f7e6bf', '#ddbe82'], 6, [16, 16], 2), fog: '#cfe9f6', fogR: [30, 110], sun: [9, 14, 8] },
  mountain: { sky: ['#8fb7d6', '#c9dcea', '#eef3f6'], ground: () => noiseTex('#6fb85d', ['#5fa64f', '#7cc56a', '#a3d48f'], 7, [16, 16], 3), fog: '#d9e6ee', fogR: [16, 60], sun: [6, 12, 9], exposure: 0.95 },
  desert: { sky: ['#4f9fe0', '#a9d6f2', '#fbeed2'], ground: () => noiseTex('#ecc98f', ['#e0b877', '#f3d7a5', '#d9ac6a'], 8, [16, 16], 2), fog: '#f4e2c2', fogR: [30, 110], sun: [10, 14, 6] },
  souq: { sky: ['#4aa3e8', '#a3d6f5', '#f4ead8'], ground: () => noiseTex('#d8c7a8', ['#c8b592', '#e6d8bd', '#bba684'], 9, [14, 14], 3), fog: '#efe4d0', fogR: [22, 80], sun: [8, 15, 7] },
  sea: { sky: ['#0b5f9a', '#1d8cc7', '#4fb8e3'], ground: () => noiseTex('#e8d3a2', ['#d9c08a', '#f2e2bb'], 10, [14, 14], 2), fog: '#2a8fc4', fogR: [6, 34], sun: [3, 14, 4], exposure: 1.1, under: true },
  moon: { sky: ['#05060f', '#0b1230', '#1b2350'], ground: () => noiseTex('#bfc3cc', ['#a9aeb9', '#d0d4dc', '#9aa0ad'], 12, [12, 12], 6), fog: '#0b1230', fogR: [30, 120], sun: [10, 9, 6], exposure: 1.1, space: true },
  alula: { sky: ['#5c8fd6', '#f3b98a', '#ffe3b8'], ground: () => noiseTex('#e3b07a', ['#d79e66', '#eec08f', '#c98d58'], 13, [16, 16], 2), fog: '#f2c9a0', fogR: [30, 110], sun: [10, 7, 4], exposure: 1.0 },
  park: { sky: ['#4aa3e8', '#a7dbfa', '#eef8ff'], ground: () => noiseTex('#7cc45f', ['#6cb553', '#8ed06d'], 14, [16, 16], 3), fog: '#d6eef9', fogR: [25, 85], sun: [8, 13, 9] },
};
const TIMES = { day: { hemi: 1.1, sun: 2.6, sunC: '#fff3dd' }, golden: { hemi: 0.9, sun: 2.4, sunC: '#ffcf96' }, evening: { hemi: 0.55, sun: 0.9, sunC: '#ffb98a' }, night: { hemi: 0.4, sun: 0.5, sunC: '#a9c4ff' } };

export function buildEnv(scene, w) {
  const E = ENVS[w.env] || ENVS.garden, T = TIMES[w.time || 'day'], r = R(w.seed || 3), out = { colliders: [], anim: [], exposure: E.exposure ?? 1.0, w };
  const sky = w.time === 'evening' ? ['#3b4a8a', '#c98a8a', '#ffc999'] : w.time === 'night' ? ['#07102a', '#142a5a', '#2c4a7a'] : E.sky;
  scene.add(skyDome(...sky)); scene.fog = new THREE.Fog(new THREE.Color(w.time === 'night' ? '#142a5a' : E.fog), E.fogR[0], E.fogR[1]);
  const hemi = new THREE.HemisphereLight(new THREE.Color(E.under ? '#bfe9ff' : '#eaf6ff'), new THREE.Color(E.under ? '#3f7f9c' : '#c9a77f'), T.hemi * (E.indoor ? 1.15 : 1)); scene.add(hemi);
  const sun = new THREE.DirectionalLight(new THREE.Color(T.sunC), T.sun); sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048); const sc = sun.shadow.camera; sc.left = -9; sc.right = 9; sc.top = 9; sc.bottom = -9; sc.near = 1; sc.far = 60; sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.02; sun.shadow.radius = 3;
  scene.add(sun); scene.add(sun.target); out.sun = sun; out.sunDir = w.sunDir || E.sun; out.hemi = hemi;
  const rim = new THREE.DirectionalLight(new THREE.Color('#dff1ff'), 0.6); rim.position.set(-8, 6, -10); scene.add(rim);
  const fill = new THREE.DirectionalLight(new THREE.Color('#fff0e0'), 0.35); fill.position.set(-6, 4, 10); scene.add(fill);
  const g = new THREE.Mesh(new THREE.PlaneGeometry(160, 160), mat('#ffffff', { map: E.ground(), rough: 0.95 })); g.rotation.x = -Math.PI / 2; g.receiveShadow = true; scene.add(g); out.ground = g;
  const env = w.env;
  if (env === 'courtyard') { scene.add(najdiWall(16, 3.4, '#d9b07e', 0, -6, 0, { door: 2.5 })); scene.add(najdiWall(12, 3.4, '#d4a874', -8, 0, Math.PI / 2)); scene.add(najdiWall(12, 3.4, '#d4a874', 8, 0, -Math.PI / 2));
    scene.add(palm(-5.5, -4.2, 4.2, r)); scene.add(palm(5.8, -4.5, 3.8, r)); scene.add(najdiWall(30, 5.5, '#c99d6b', 0, -16, 0)); scene.add(palm(-12, -12, 5, r)); scene.add(palm(10, -13, 5.5, r));
    for (const x of [-3.5, 3.5]) scene.add(bush(x, -5.2, 0.9, '#4f9a4a', r, ['#e85d75', '#f2c14e']));
    out.colliders.push([-8, -6.2, 8, -5.8]); }
  if (env === 'garden' || env === 'park') {
    const house = grp(0, 0, -9); house.add(rbox(12, 4.5, 3, 0.15, '#f5f1ea', 0, 2.25, 0)); house.add(rbox(3, 2.2, 0.2, 0.05, '#bfe3f5', -3, 2.6, 1.55, { rough: 0.2 })); house.add(rbox(3, 2.2, 0.2, 0.05, '#bfe3f5', 3, 2.6, 1.55, { rough: 0.2 }));
    house.add(box(1.4, 2.4, 0.15, '#8a5a3a', 0, 1.2, 1.55)); for (let i = 0; i < 7; i++) house.add(box(0.12, 0.12, 2.2, '#a8774f', -4.5 + i * 1.5, 3.4, 2.6)); house.add(box(10, 0.12, 0.12, '#a8774f', 0, 3.4, 3.7));
    if (env === 'garden') scene.add(house);
    const fl = ['#ff7aa2', '#ffd54f', '#9575cd', '#ff8a65', '#ffffff'];
    for (let i = 0; i < 10; i++) scene.add(bush(-9 + i * 2 + r(), -6 - r() * 1.5, 0.8 + r() * 0.4, '#4f9a4a', r, fl));
    for (let i = 0; i < 6; i++) scene.add(tree(-14 + i * 5.6 + r() * 2, -14 - r() * 6, 1.2 + r() * 0.6, ['#58a85a', '#4e9d55', '#6bb565'][i % 3], r));
    if (env === 'park') { const path = new THREE.Mesh(new THREE.PlaneGeometry(3, 60), mat('#e8d6b0', { rough: 1 })); path.rotation.x = -Math.PI / 2; path.rotation.z = 0.25; path.position.set(3, 0.01, -6); path.receiveShadow = true; scene.add(path); }
  }
  if (env === 'playroom') {
    const wallT = tex(256, 256, (gg, W) => { gg.fillStyle = '#f7e9d7'; gg.fillRect(0, 0, W, W); gg.fillStyle = '#f2dcc2'; for (let i = 0; i < 8; i++) gg.fillRect(i * 32, 0, 14, W); });
    scene.add(box(20, 6, 0.3, mat('#ffffff', { map: wallT }), 0, 3, -4.5)); scene.add(box(0.3, 6, 14, mat('#ffffff', { map: wallT }), -7, 3, 2)); scene.add(box(0.3, 6, 14, mat('#ffffff', { map: wallT }), 7, 3, 2));
    const win = grp(2.5, 3.1, -4.3); win.add(box(2.6, 2.0, 0.1, '#bfe6ff', 0, 0, 0, { emissive: '#bfe6ff', ei: 0.35 })); win.add(box(2.8, 0.14, 0.2, '#ffffff', 0, 1.05, 0.05)); win.add(box(2.8, 0.14, 0.2, '#ffffff', 0, -1.05, 0.05)); win.add(box(0.12, 2.1, 0.2, '#ffffff', 0, 0, 0.05)); scene.add(win);
    const rug = new THREE.Mesh(new THREE.CircleGeometry(3.2, 48), mat('#ffffff', { map: tex(256, 256, (gg, W) => { const c = ['#e85d75', '#2f9e8f', '#f2c14e', '#5b7bd5', '#f6efe6']; for (let i = 6; i > 0; i--) { gg.fillStyle = c[i % 5]; gg.beginPath(); gg.arc(W / 2, W / 2, i * 21, 0, TAU); gg.fill(); } }) }));
    rug.rotation.x = -Math.PI / 2; rug.position.set(0, 0.012, 0.5); rug.receiveShadow = true; scene.add(rug);
    const shelf = grp(-4.5, 0, -4.1); for (let i = 0; i < 3; i++) shelf.add(box(2.4, 0.08, 0.5, '#c58b5a', 0, 0.6 + i * 0.7, 0)); shelf.add(box(0.08, 2.1, 0.5, '#c58b5a', -1.2, 1.05, 0)); shelf.add(box(0.08, 2.1, 0.5, '#c58b5a', 1.2, 1.05, 0));
    const tc = ['#e85d75', '#2f9e8f', '#f2c14e', '#5b7bd5']; for (let i = 0; i < 9; i++) shelf.add(rbox(0.3, 0.3, 0.3, 0.06, tc[i % 4], -0.9 + (i % 3) * 0.6 + r() * 0.2, 0.8 + Math.floor(i / 3) * 0.7, 0));
    scene.add(shelf); const lamp = new THREE.PointLight(new THREE.Color('#ffe2b8'), 6, 14, 1.6); lamp.position.set(0, 4.5, 1); scene.add(lamp);
  }
  if (env === 'beach') {
    const sea = new THREE.Mesh(new THREE.PlaneGeometry(200, 80, 60, 20), mat('#2fb3c7', { rough: 0.25, opacity: 0.92 })); sea.rotation.x = -Math.PI / 2; sea.position.set(0, 0.05, -46); scene.add(sea); out.sea = sea;
    const foam = new THREE.Mesh(new THREE.PlaneGeometry(200, 1.2), mat('#ffffff', { opacity: 0.8, rough: 0.6 })); foam.rotation.x = -Math.PI / 2; foam.position.set(0, 0.07, -6.2); scene.add(foam); out.foam = foam;
    scene.add(palm(-6, -3, 4.5, r)); scene.add(palm(7, -2, 4, r)); for (let i = 0; i < 5; i++) scene.add(sph(0.5 + r() * 0.5, '#9c8f80', -12 + i * 6 + r() * 2, 0.2, -5 - r(), 1.2, 0.6, 1, { seg: 12 }));
    const um = grp(5, 0, -1.5); { const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.04, 2.4, 8), mat("#ffffff")); pole.position.y = 1.2; um.add(pole); }
    { const cn = new THREE.Mesh(new THREE.ConeGeometry(1.4, 0.6, 12, 1, true), mat('#ffffff', { map: tex(128, 16, (gg, W) => { for (let i = 0; i < 12; i++) { gg.fillStyle = i % 2 ? '#e85d75' : '#ffffff'; gg.fillRect(i * W / 12, 0, W / 12, 16); } }), side: THREE.DoubleSide }));
      cn.position.y = 2.4; cn.castShadow = true; um.add(cn); } scene.add(um);
  }
  if (env === 'mountain') { terraceHills(scene, r); for (let i = 0; i < 5; i++) scene.add(tree(-10 + i * 5 + r() * 2, -7 - r() * 2, 0.9 + r() * 0.3, '#3f8f4a', r));
    for (let i = 0; i < 8; i++) { const c = cloud(-20 + i * 6, 6 + r() * 2, -12 - r() * 8, 1 + r(), r); scene.add(c); out.anim.push(['cloud', c, c.position.x]); }
    const fence = grp(0, 0, -3.5); for (let i = 0; i < 12; i++) fence.add(box(0.08, 0.6, 0.08, '#a8774f', -5.5 + i, 0.3, 0)); fence.add(box(11.2, 0.06, 0.06, '#a8774f', 0, 0.45, 0)); scene.add(fence); }
  if (env === 'desert') { dunes(scene, '#e9c48a', r); for (let i = 0; i < 4; i++) { const t2 = tree(-12 + i * 8 + r() * 3, -9 - r() * 4, 0.8, '#6f9a4a', r); t2.children.slice(1).forEach(c => c.scale.y *= 0.45); scene.add(t2); } scene.add(palm(-6, -6, 4, r)); }
  if (env === 'souq') { scene.add(roshanFacade(-5, -5.5, 7.5, 6.5, '#efe6d6', '#7a4e2d', r)); scene.add(roshanFacade(5, -5.8, 7.5, 7.5, '#e9dfcc', '#5d7a8a', r));
    scene.add(roshanFacade(-11, -2, 5, 6, '#f2eadb', '#8a5a3a', r)); scene.add(roshanFacade(11, -2, 5, 6, '#ece2cf', '#6b4a32', r));
    const cols = [['#e85d75', '#ffffff'], ['#2f9e8f', '#f6efe6'], ['#f2c14e', '#ffffff']]; for (let i = 0; i < 3; i++) scene.add(awning(-4 + i * 4, -3.8, 3.2, ...cols[i]));
    for (let i = 0; i < 6; i++) { const lan = sph(0.14, '#f2c14e', -6 + i * 2.4, 3.2, -3.4, 1, 1.4, 1, { emissive: '#ffcc66', ei: w.time === 'evening' || w.time === 'night' ? 1.2 : 0.2 }); scene.add(lan); } }
  if (env === 'sea') { const cc = ['#ff7f7f', '#ffb74d', '#ba68c8', '#4dd0e1', '#f06292', '#aed581'];
    for (let i = 0; i < 26; i++) { const x = -10 + r() * 20, z = -2 - r() * 10; if (Math.abs(x) < 2.2 && z > -4) continue; scene.add(coral(x, z, i % 3, cc[i % 6], r)); }
    for (let i = 0; i < 40; i++) { const b = sph(0.05 + r() * 0.04, '#e0f7ff', -6 + r() * 12, r() * 6, -1 - r() * 6, 1, 1, 1, { opacity: 0.5, shadow: false, seg: 8 }); scene.add(b); out.anim.push(['bubble', b, b.position.y, r()]); }
    for (let i = 0; i < 6; i++) { const ray = new THREE.Mesh(new THREE.PlaneGeometry(1.2, 14), new THREE.MeshBasicMaterial({ color: '#e8fbff', transparent: true, opacity: 0.07, depthWrite: false, side: THREE.DoubleSide, fog: false }));
      ray.position.set(-8 + i * 3.2, 6, -6); ray.rotation.z = 0.3; scene.add(ray); out.anim.push(['ray', ray, i]); } }
  if (env === 'moon') { for (let i = 0; i < 14; i++) { const c = new THREE.Mesh(new THREE.TorusGeometry(0.6 + r() * 1.2, 0.18, 8, 24), mat('#aab0bb', { rough: 1 })); c.rotation.x = Math.PI / 2; c.position.set(-14 + r() * 28, 0.02, -2 - r() * 18); c.scale.z = 0.4; scene.add(c); }
    const stars = new THREE.Points(new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(Array.from({ length: 1200 }, () => (r() - 0.5) * 300).map((v, i) => i % 3 === 1 ? Math.abs(v) * 0.6 + 10 : v), 3)), new THREE.PointsMaterial({ color: '#ffffff', size: 0.6, fog: false }));
    scene.add(stars); const earth = sph(6, '#3f8fd8', -30, 40, -120, 1, 1, 1, { emissive: '#1f5fa8', ei: 0.4, shadow: false }); scene.add(earth); scene.add(sph(6.05, '#5cbf6a', -30.6, 40.8, -119.5, 0.6, 0.5, 1, { emissive: '#2e7d32', ei: 0.3, opacity: 0.85, shadow: false })); }
  if (env === 'alula') { sandstone(scene, r, w.rock); dunes(scene, '#e7b07a', r); }
  if (w.rain) { const n = 500, pos = new Float32Array(n * 6), base = []; for (let i = 0; i < n; i++) base.push([(r() - 0.5) * 24, r() * 10, -8 + r() * 14]);
    const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    const lines = new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ color: '#cfe6f5', transparent: true, opacity: 0.55 })); scene.add(lines); out.rain = { lines, base, geo, win: w.rain }; }
  if (w.time === 'evening' || w.time === 'night') for (const l of w.lights || []) { const p = new THREE.PointLight(new THREE.Color(l.color || '#ffcf7a'), l.i ?? 3, 8, 1.5); p.position.set(...l.pos); scene.add(p); }
  return out;
}

export function envUpdate(E, t, S) {
  for (const [kind, o, a, b] of E.anim) {
    if (kind === 'cloud') o.position.x = a + t * 0.25;
    if (kind === 'bubble') o.position.y = (a + t * (0.5 + b * 0.5)) % 7;
    if (kind === 'ray') o.material.opacity = 0.05 + 0.03 * Math.sin(t * 0.7 + a);
  }
  if (E.sea) { const p = E.sea.geometry.attributes.position; for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i); p.setZ(i, Math.sin(x * 0.3 + t * 1.2) * 0.08 + Math.cos(y * 0.4 + t) * 0.08); } p.needsUpdate = true;
    if (E.foam) E.foam.position.z = -6.2 + Math.sin(t * 0.9) * 0.35; }
  if (E.rain) { const { base, geo, win } = E.rain, on = t >= win[0] && t < win[1], k = Math.min(1, (t - win[0]) / 1.0, (win[1] - t) / 1.0);
    const p = geo.attributes.position.array; for (let i = 0; i < base.length; i++) { const [x, y, z] = base[i], yy = ((y - t * 9) % 10 + 10) % 10;
      const vis = on && (i / base.length) < k; p[i * 6] = x; p[i * 6 + 1] = vis ? yy : -5; p[i * 6 + 2] = z; p[i * 6 + 3] = x + 0.02; p[i * 6 + 4] = vis ? yy - 0.35 : -5; p[i * 6 + 5] = z; }
    geo.attributes.position.needsUpdate = true; }
  const W = E.w;
  if (W.sunKeys) { const K = W.sunKeys; let d = K[0][1]; for (let i = 0; i < K.length - 1; i++) if (t >= K[i][0]) { const k = clamp((t - K[i][0]) / (K[i + 1][0] - K[i][0])); d = [0, 1, 2].map(j => lerp(K[i][1][j], K[i + 1][1][j], k * k * (3 - 2 * k))); }
    E.sunDir = d; }
  if (W.dim) { const K = W.dim; let v = 1; for (const [t0, t1, a, b] of K) if (t >= t0) v = t >= t1 ? b : lerp(a, b, (t - t0) / (t1 - t0)); E.hemi.intensity = v * 1.1; }
}
