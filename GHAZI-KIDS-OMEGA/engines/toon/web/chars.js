// GHAZI KIDS toon characters: smooth stylised kids, adults and creatures built from primitives (Three.js, MIT).
// Every joint is a Group the animator rotates; faces are separate meshes (eyes, iris, lids, brows, mouth shapes)
// so expressions are real geometry, not painted textures. Deterministic: no randomness without a seed.
import * as THREE from '../../blocky/web/vendor/three.module.min.js';

export const TAU = Math.PI * 2;
const MATS = {};
export function mat(color, o = {}) {
  const key = color + JSON.stringify(o);
  if (MATS[key] && !o.map) return MATS[key];
  const m = new THREE.MeshStandardMaterial({ color: new THREE.Color(color), roughness: o.rough ?? 0.62, metalness: o.metal ?? 0,
    map: o.map || null, transparent: !!o.opacity && o.opacity < 1, opacity: o.opacity ?? 1, side: o.side ?? THREE.FrontSide,
    emissive: new THREE.Color(o.emissive || '#000000'), emissiveIntensity: o.ei ?? 1, depthWrite: o.depthWrite ?? true });
  if (!o.map) MATS[key] = m; return m;
}
const GEO = {};
const sphG = (seg = 28) => GEO['s' + seg] || (GEO['s' + seg] = new THREE.SphereGeometry(1, seg, Math.round(seg * 0.75)));
export function sph(r, color, x = 0, y = 0, z = 0, sx = 1, sy = 1, sz = 1, o) {
  const m = new THREE.Mesh(sphG(o?.seg || 28), color.isMaterial ? color : mat(color, o));
  m.scale.set(r * sx, r * sy, r * sz); m.position.set(x, y, z); m.castShadow = o?.shadow !== false; return m;
}
export function cap(r, len, color, o) { // joint at the top end: hangs down from the parent's origin
  const k = 'c' + r + '_' + len; const g = GEO[k] || (GEO[k] = new THREE.CapsuleGeometry(r, len, 6, 18));
  const m = new THREE.Mesh(g, color.isMaterial ? color : mat(color, o)); m.position.y = -len / 2; m.castShadow = true; return m;
}
export function grp(x = 0, y = 0, z = 0, ...kids) { const g = new THREE.Group(); g.position.set(x, y, z); kids.forEach(k => g.add(k)); return g; }
function lathe(pts, color, o = {}) {
  const g = new THREE.LatheGeometry(pts.map(p => new THREE.Vector2(p[0], p[1])), 40, o.phiStart ?? Math.PI, o.phiLength ?? TAU);
  const m = new THREE.Mesh(g, color.isMaterial ? color : mat(color, { ...o, side: o.side ?? THREE.DoubleSide })); m.castShadow = true; return m;
}
function canvasTex(w, h, draw, rep) {
  const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
  if (rep) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(rep[0], rep[1]); } return t;
}
// ---------------------------------------------------------------- fabric textures (original patterns)
const TEX = {};
function checkTex(a, b) { // shemagh-style check: original simple houndstooth-like grid
  return TEX['chk' + a + b] || (TEX['chk' + a + b] = canvasTex(256, 256, (g, w) => {
    g.fillStyle = a; g.fillRect(0, 0, w, w); g.fillStyle = b;
    for (let i = 0; i < 8; i++) for (let j = 0; j < 8; j++) if ((i + j) % 2 === 0) g.fillRect(i * 32 + 4, j * 32 + 4, 24, 24);
    g.fillStyle = a; for (let i = 0; i < 8; i++) for (let j = 0; j < 8; j++) if ((i + j) % 2 === 0) { g.beginPath(); g.arc(i * 32 + 16, j * 32 + 16, 5, 0, TAU); g.fill(); }
  }, [3, 2]));
}
function embroideredTex(base, band, accent, gold, opening) { // kaftan: hem band + diamond motifs + front opening
  return canvasTex(512, 512, (g, w, h) => {
    g.fillStyle = base; g.fillRect(0, 0, w, h);
    const diamonds = (y0, y1, step) => { for (let x = 0; x < w; x += step) { const cx = x + step / 2, cy = (y0 + y1) / 2, rx = step / 2 - 2, ry = (y1 - y0) / 2 - 2;
      g.fillStyle = accent; g.beginPath(); g.moveTo(cx, cy - ry); g.lineTo(cx + rx, cy); g.lineTo(cx, cy + ry); g.lineTo(cx - rx, cy); g.closePath(); g.fill();
      g.fillStyle = band; g.beginPath(); g.moveTo(cx, cy - ry / 2); g.lineTo(cx + rx / 2, cy); g.lineTo(cx, cy + ry / 2); g.lineTo(cx - rx / 2, cy); g.closePath(); g.fill(); } };
    // lathe v=0 is the hem (first point), v=1 the top
    g.fillStyle = gold; g.fillRect(0, h - 14, w, 6); g.fillRect(0, h - 70, w, 5);
    g.fillStyle = band; g.fillRect(0, h - 64, w, 50); diamonds(h - 64, h - 14, 32);
    g.fillStyle = '#d6336c'; g.fillRect(0, h - 8, w, 8);
    if (opening) { const c0 = w / 2 - 30; g.fillStyle = opening; g.fillRect(c0, 0, 60, h - 70); g.fillStyle = gold; g.fillRect(c0 - 6, 0, 6, h); g.fillRect(c0 + 60, 0, 6, h);
      g.fillStyle = band; g.fillRect(c0 - 30, 0, 24, h - 70); g.fillRect(c0 + 66, 0, 24, h - 70);
      for (let y = 0; y < h - 80; y += 26) { g.fillStyle = accent; g.fillRect(c0 - 24, y + 6, 12, 12); g.fillRect(c0 + 72, y + 6, 12, 12); } }
  });
}
function floralTex(base, a, b) {
  return TEX['fl' + base + a] || (TEX['fl' + base + a] = canvasTex(256, 256, (g, w) => {
    g.fillStyle = base; g.fillRect(0, 0, w, w);
    const fl = (x, y, c) => { g.fillStyle = c; for (let i = 0; i < 5; i++) { const an = i * TAU / 5; g.beginPath(); g.arc(x + Math.cos(an) * 7, y + Math.sin(an) * 7, 6, 0, TAU); g.fill(); }
      g.fillStyle = '#ffe08a'; g.beginPath(); g.arc(x, y, 4, 0, TAU); g.fill(); };
    for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) fl(i * 64 + 32 + (j % 2) * 20, j * 64 + 30, (i + j) % 2 ? a : b);
  }, [3, 2]));
}

// ---------------------------------------------------------------- face kit
function eye(side, iris, lashes, skin) {
  const g = grp(side * 0.098, 0.285, 0.222); g.rotation.set(-0.08, side * 0.34, 0);
  const white = sph(0.066, '#fbfbfb', 0, 0, 0, 0.82, 1, 0.42, { rough: 0.25, shadow: false });
  const pupilG = grp(0, 0, 0.026);
  const ir = new THREE.Mesh(new THREE.CircleGeometry(0.044, 28), mat(iris, { rough: 0.3 }));
  const pu = new THREE.Mesh(new THREE.CircleGeometry(0.024, 20), mat('#120a08', { rough: 0.2 })); pu.position.z = 0.001;
  const h1 = new THREE.Mesh(new THREE.CircleGeometry(0.013, 14), mat('#ffffff', { emissive: '#ffffff', ei: 0.6 })); h1.position.set(0.016, 0.018, 0.002);
  const h2 = new THREE.Mesh(new THREE.CircleGeometry(0.006, 10), mat('#ffffff', { emissive: '#ffffff', ei: 0.6 })); h2.position.set(-0.014, -0.014, 0.002);
  pupilG.add(ir, pu, h1, h2);
  const lid = sph(0.069, skin, 0, 0, 0.002, 0.86, 1.02, 0.47, { shadow: false }); // upper lid: closes by moving down over the eye
  const lidClip = grp(0, 0, 0, lid); lid.position.y = 0.13;
  const ball = grp(0, 0, 0, white, pupilG);
  const line = new THREE.Mesh(new THREE.TorusGeometry(0.058, 0.0075, 6, 22, Math.PI * 0.9), mat('#24150f'));
  line.rotation.z = Math.PI * 0.05; line.position.z = 0.012; line.scale.set(0.95, 1.08, 1);
  const lineG = grp(0, 0.004, 0, line);
  if (lashes) for (let i = 0; i < 2; i++) { const l = cap(0.006, 0.03, '#24150f'); l.position.y = 0.015; const lg = grp(side * (0.04 + i * 0.012), 0.05 - i * 0.012, 0.012, l); lg.rotation.z = -side * (0.9 + i * 0.4); lineG.add(lg); }
  g.add(ball, lidClip, lineG);
  return { g, pupil: pupilG, lid, line: lineG, white };
}
function mouthKit() {
  const g = grp(0, 0.138, 0.252); g.rotation.x = 0.42;
  const ink = mat('#5a2328', { rough: 0.4 });
  const smile = new THREE.Mesh(new THREE.TorusGeometry(0.05, 0.011, 8, 24, Math.PI), ink); smile.rotation.z = Math.PI; smile.scale.y = 0.75;
  const open = grp(); { const d = new THREE.Mesh(new THREE.CircleGeometry(0.062, 28, Math.PI, Math.PI), mat('#7d2533', { rough: 0.5 }));
    const teeth = new THREE.Mesh(new THREE.PlaneGeometry(0.09, 0.016), mat('#ffffff', { rough: 0.3 })); teeth.position.set(0, -0.008, 0.001);
    const tongue = new THREE.Mesh(new THREE.CircleGeometry(0.03, 18, 0, Math.PI), mat('#e8707e')); tongue.position.set(0, -0.058, 0.001); tongue.scale.y = 0.7;
    open.add(d, teeth, tongue); open.scale.y = 0.85; }
  const oh = grp(); { const d = new THREE.Mesh(new THREE.CircleGeometry(0.028, 22), mat('#7d2533')); d.scale.y = 1.35;
    const r = new THREE.Mesh(new THREE.TorusGeometry(0.029, 0.007, 6, 22), ink); r.scale.y = 1.35; oh.add(d, r); }
  const flat = cap(0.009, 0.045, ink); flat.rotation.z = Math.PI / 2; flat.position.set(0, 0, 0);
  const frown = new THREE.Mesh(new THREE.TorusGeometry(0.04, 0.01, 8, 20, Math.PI), ink); frown.position.y = -0.03; frown.scale.y = 0.6;
  const shapes = { smile, open, oh, flat, frown }; Object.values(shapes).forEach(s => g.add(s));
  return { g, shapes };
}
const EXPR = { // brows: [lift, tilt]; eye: [open 0..1, squint]; mouth
  neutral: { brow: [0, 0], open: 1, mouth: 'smile', ms: 0.65 },
  happy: { brow: [0.012, 0.08], open: 0.92, mouth: 'smile', ms: 1 },
  laugh: { brow: [0.02, 0.1], open: 0.18, mouth: 'open', ms: 1 },
  joy: { brow: [0.02, 0.06], open: 0.9, mouth: 'open', ms: 0.9 },
  surprised: { brow: [0.03, 0], open: 1.15, mouth: 'oh', ms: 1 },
  worried: { brow: [0.012, -0.32], open: 1, mouth: 'frown', ms: 0.8 },
  sad: { brow: [0.006, -0.3], open: 0.75, mouth: 'frown', ms: 1 },
  think: { brow: [0.016, 0.22], open: 0.85, mouth: 'flat', ms: 1, look: [0.012, 0.014] },
  determined: { brow: [-0.006, 0.3], open: 0.85, mouth: 'flat', ms: 1 },
  proud: { brow: [0.01, 0.1], open: 0.45, mouth: 'smile', ms: 1.1 },
  wink: { brow: [0.01, 0.08], open: 1, mouth: 'smile', ms: 1.1, wink: true },
  sleepy: { brow: [-0.004, 0], open: 0.1, mouth: 'flat', ms: 0.8 },
  curious: { brow: [0.02, 0.14], open: 1.05, mouth: 'smile', ms: 0.5 },
};
export const EXPRS = Object.keys(EXPR);

// ---------------------------------------------------------------- kid / adult builder
export function person(def) {
  const P = { skin: '#e8b48f', hair: '#2a1a12', iris: '#5a3420', ...def.look };
  const adult = def.adult, H = adult ? 1.0 : 1.0;
  const root = new THREE.Group(), body = grp(), hips = grp(0, adult ? 0.82 : 0.52, 0);
  root.add(body); body.add(hips);
  const legLen = adult ? 0.78 : 0.48, th = legLen / 2;
  const legC = P.legs || P.skin, shoe = P.shoes || '#f4f4f4';
  const legs = [-1, 1].map(s => {
    const hip = grp(s * 0.085, 0, 0); hip.add(cap(adult ? 0.075 : 0.064, th - 0.06, legC));
    const knee = grp(0, -th, 0); knee.add(cap(adult ? 0.065 : 0.056, th - 0.07, legC)); hip.add(knee);
    const ankle = grp(0, -th + 0.005, 0); const sh = sph(0.07, shoe, 0, -0.012, 0.045, 1.05, 0.62, 1.55, { rough: 0.45 });
    ankle.add(sh); if (P.shoeTrim) ankle.add(sph(0.071, P.shoeTrim, 0, -0.04, 0.045, 1.06, 0.22, 1.56)); knee.add(ankle);
    hips.add(hip); return { hip, knee, ankle };
  });
  const torso = grp(); hips.add(torso);
  const outfit = def.outfit || 'play';
  const top = P.top || '#f2f2f2', topMat = P.topPattern === 'floral' ? mat('#ffffff', { map: floralTex(top, '#f9a8c9', '#b9a6f5') }) : mat(top, { rough: 0.7 });
  const shoulderY = adult ? 0.56 : 0.4, sw = adult ? 0.23 : 0.19;
  torso.add(sph(0.155, topMat, 0, 0.03, 0, adult ? 1.25 : 1.05, 0.7, 0.9));
  torso.add(lathe([[0.15, 0.0], [0.165, 0.12], [0.17, shoulderY - 0.1], [0.14, shoulderY], [0.06, shoulderY + 0.05]].map(p => [p[0] * (adult ? 1.25 : 1), p[1]]), topMat));
  const skirt = grp(); torso.add(skirt);
  if (outfit === 'thobe') { // long white garment to the ankles; legs move inside it
    skirt.add(lathe([[0.215, -legLen + 0.07], [0.2, -legLen * 0.5], [0.17, 0.02], [0.165, 0.1]].map(p => [p[0] * (adult ? 1.2 : 1), p[1]]), mat(top, { rough: 0.72 })));
    torso.add(grp(0.0, shoulderY - 0.13, 0.163, sph(0.012, '#dcdcdc'), grp(0, -0.06, 0, sph(0.012, '#dcdcdc'))));
    torso.add(lathe([[0.06, shoulderY + 0.03], [0.068, shoulderY + 0.09]], mat(top)));
  } else if (outfit === 'kaftan') { // inner cream dress + open embroidered kaftan, gold belt with tassels
    const k = P.kaftan || '#1f5a3a';
    skirt.add(lathe([[0.19, -legLen + 0.1], [0.17, -0.2], [0.16, 0.05]], mat(P.inner || '#f3e9d2', { rough: 0.75 })));
    const tex = embroideredTex(k, P.band || '#e9b949', P.accent || '#c2185b', '#d8b24a', P.inner || '#f3e9d2');
    skirt.add(lathe([[0.27, -legLen * 0.62], [0.22, -0.18], [0.175, 0.06], [0.17, shoulderY - 0.05]], mat('#ffffff', { map: tex, rough: 0.7 })));
    const belt = new THREE.Mesh(new THREE.TorusGeometry(0.172, 0.014, 8, 30), mat('#d8b24a', { rough: 0.35, metal: 0.3 }));
    belt.rotation.x = Math.PI / 2; belt.position.y = 0.1; torso.add(belt);
    for (const s of [-1, 1]) { const tas = cap(0.012, 0.16, '#d8b24a'); const tg = grp(s * 0.03, 0.09, 0.17, tas, sph(0.022, '#d8b24a', 0, -0.2, 0, 1, 1.6, 1)); torso.add(tg); }
  } else if (outfit === 'abaya') {
    skirt.add(lathe([[0.25, -legLen + 0.06], [0.22, -0.3], [0.2, 0.06], [0.19, shoulderY - 0.05]], mat(P.top || '#2b2b33', { rough: 0.8 })));
  } else if (outfit === 'tunic') {
    skirt.add(lathe([[0.23, -0.26], [0.19, -0.05], [0.165, 0.08]], topMat));
  } else if (outfit === 'space') {
    torso.add(sph(0.11, '#cfd8e3', 0, 0.26, 0.12, 1.1, 0.8, 0.5)); torso.add(sph(0.03, '#4fc3f7', -0.04, 0.27, 0.17, 1, 1, 0.5, { emissive: '#4fc3f7', ei: 0.5 }));
  } else { // play: shirt + shorts/trousers on the legs
    torso.add(lathe([[0.17, -0.12], [0.165, 0.02]], mat(P.pants || '#3f6fb5', { rough: 0.8 })));
  }
  if (P.vest) torso.add(lathe([[0.176, 0.02], [0.18, shoulderY - 0.12], [0.1, shoulderY + 0.01]], mat(P.vest, { rough: 0.8 }), { phiStart: Math.PI * 1.15, phiLength: Math.PI * 1.7 }));
  // arms
  const sleeve = outfit === 'kaftan' ? (P.kaftan || '#1f5a3a') : top;
  const arms = [1, -1].map(s => {
    const sh = grp(s * sw, shoulderY - 0.03, 0); sh.add(sph(0.062, sleeve, 0, 0, 0, 1, 1, 1));
    sh.add(cap(adult ? 0.06 : 0.05, adult ? 0.19 : 0.14, sleeve));
    const el = grp(0, adult ? -0.26 : -0.2, 0); sh.add(el);
    const fore = P.shortSleeve ? P.skin : sleeve;
    el.add(cap(adult ? 0.052 : 0.044, adult ? 0.17 : 0.12, fore));
    if (outfit === 'kaftan') { const cuff = lathe([[0.1, -0.2], [0.07, -0.1], [0.05, 0.0]], mat('#ffffff', { map: embroideredTex(P.kaftan || '#1f5a3a', P.band || '#e9b949', P.accent || '#c2185b', '#d8b24a') })); el.add(cuff); }
    const hand = grp(0, adult ? -0.25 : -0.185, 0);
    hand.add(sph(0.052, P.skin, 0, -0.02, 0.005, 0.9, 1.05, 0.75)); hand.add(sph(0.022, P.skin, -s * 0.042, -0.01, 0.03, 1, 1.4, 1));
    if (outfit === 'space') hand.children.forEach(c => c.material = mat('#e7edf3'));
    el.add(hand); torso.add(sh); return { sh, el, hand };
  });
  // head
  const neck = grp(0, shoulderY + 0.02, 0); torso.add(neck); neck.add(cap(0.05, 0.03, P.skin)); neck.children[0].position.y = 0.03;
  const head = grp(0, 0.06, 0); neck.add(head);
  const face = grp(); head.add(face); if (adult) face.scale.setScalar(0.82);
  const skull = sph(0.27, P.skin, 0, 0.25, 0, 1, 0.97, 0.98, { rough: 0.55 }); face.add(skull);
  face.add(sph(0.24, P.skin, 0, 0.165, 0.035, 0.95, 0.75, 0.95, { rough: 0.55 })); // jaw / cheeks volume
  for (const s of [-1, 1]) { face.add(sph(0.058, P.skin, s * 0.262, 0.24, 0, 0.6, 1, 0.85)); face.add(sph(0.045, '#ff8f9e', s * 0.15, 0.175, 0.205, 1, 0.62, 0.3, { opacity: 0.35, shadow: false, depthWrite: false })); }
  face.add(sph(0.03, P.skin, 0, 0.215, 0.262, 1.05, 0.8, 0.85, { rough: 0.55 }));
  const eyes = [eye(-1, P.iris, def.lashes, P.skin), eye(1, P.iris, def.lashes, P.skin)]; eyes.forEach(e => face.add(e.g));
  const brows = [-1, 1].map(s => { const b = cap(0.0125, 0.075, P.brow || P.hair); b.rotation.z = Math.PI / 2; b.position.y = 0; const g = grp(s * 0.1, 0.372, 0.236, b); g.rotation.y = s * 0.3; face.add(g); return g; });
  const mouth = mouthKit(); face.add(mouth.g);
  // hair
  const hairM = mat(P.hair, { rough: 0.85 });
  const curl = (x, y, z, r) => face.add(sph(r, hairM, x, y, z, 1, 0.92, 1, { seg: 16 }));
  const R = (() => { let a = (def.seed || 7) >>> 0; return () => { a = (a + 0x6D2B79F5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; })();
  const style = def.hair || 'curlyShort';
  if (style === 'curlyShort' || style === 'curlyLong') {
    const n = style === 'curlyLong' ? 70 : 46;
    for (let i = 0; i < (def.ghutra ? 0 : n); i++) { const u = R(), v = R(); const th2 = Math.acos(1 - v * (style === 'curlyLong' ? 1.25 : 0.95)), ph = u * TAU;
      const x = Math.sin(th2) * Math.sin(ph), y = Math.cos(th2), z = Math.sin(th2) * Math.cos(ph);
      if (z > 0.35 && y < 0.62) continue; // keep the face open
      curl(x * 0.27, 0.25 + y * 0.27, z * 0.27, 0.075 + R() * 0.03); }
    if (!def.ghutra) for (let i = 0; i < 6; i++) curl(-0.13 + i * 0.05, 0.47 + Math.sin(i * 1.7) * 0.012, 0.15 + Math.cos(i) * 0.01, 0.06);
    if (style === 'curlyLong') { curl(0, 0.2, -0.27, 0.12); for (let i = 0; i < 7; i++) curl(Math.cos(i) * 0.08, 0.2 + Math.sin(i * 2) * 0.06, -0.33 - (i % 2) * 0.03, 0.065); // bun
      for (const s of [-1, 1]) for (let i = 0; i < 3; i++) curl(s * 0.25, 0.18 - i * 0.07, 0.08 - i * 0.02, 0.05); }
  } else if (style === 'hijab') {
    face.add(sph(0.3, P.scarf || '#6d4c8a', 0, 0.26, -0.02, 1.02, 1.02, 1.0, { rough: 0.8 }));
    face.add(lathe([[0.28, -0.12], [0.24, 0.05], [0.25, 0.2]], mat(P.scarf || '#6d4c8a', { rough: 0.8 }), { phiStart: Math.PI * 0.3, phiLength: Math.PI * 1.4 }));
    skull.scale.multiplyScalar(0.985);
  } else if (style === 'short') {
    face.add(sph(0.282, hairM, 0, 0.27, -0.02, 1, 0.95, 1)); skull.position.z = 0.005;
  }
  if (def.clip) { const c = grp(0.17, 0.44, 0.13); c.rotation.set(0.3, 0.5, -0.2);
    for (let i = 0; i < 5; i++) { const a = i * TAU / 5; c.add(sph(0.032, def.clip, Math.cos(a) * 0.035, Math.sin(a) * 0.035, 0, 1, 1, 0.45, { rough: 0.3 })); }
    c.add(sph(0.02, '#fff4f8', 0, 0, 0.01, 1, 1, 0.7, { rough: 0.15, metal: 0.2 })); face.add(c); }
  if (def.ghutra) { // shemagh + agal: the face stays open, cloth drapes over the shoulders
    const chk = mat('#ffffff', { map: checkTex('#ffffff', def.ghutra), rough: 0.8, side: THREE.DoubleSide });
    { const cp = new THREE.Mesh(new THREE.SphereGeometry(0.3, 32, 14, 0, TAU, 0, Math.PI * 0.44), chk); cp.position.set(0, 0.27, -0.01); cp.scale.set(1.04, 1, 1.06); cp.castShadow = true; face.add(cp); }
    face.add(lathe([[0.38, -0.15], [0.345, -0.02], [0.322, 0.14], [0.305, 0.28], [0.3, 0.35]], chk, { phiStart: Math.PI * 0.36, phiLength: Math.PI * 1.28 }));
    for (const dy of [0, 0.045]) { const a = new THREE.Mesh(new THREE.TorusGeometry(0.255, 0.02, 10, 40), mat('#1b1b1f', { rough: 0.5 })); a.rotation.x = Math.PI / 2 - 0.12; a.position.set(0, 0.49 + dy, -0.02); face.add(a); }
    for (let i = 0; i < 5; i++) curl(-0.1 + i * 0.05, 0.385, 0.225, 0.048);
  }
  if (def.helmet) { const hm = sph(0.38, '#dff4ff', 0, 0.25, 0.01, 1, 1, 1, { opacity: 0.25, rough: 0.05, depthWrite: false, shadow: false }); face.add(hm);
    const ring = new THREE.Mesh(new THREE.TorusGeometry(0.2, 0.04, 10, 30), mat('#cfd8e3')); ring.rotation.x = Math.PI / 2; ring.position.y = -0.04; face.add(ring); }
  root.traverse(o => { if (o.isMesh) o.receiveShadow = false; });
  const height = (adult ? 0.82 : 0.52) + shoulderY + 0.1 + (adult ? 0.45 : 0.55);
  return { kind: 'person', root, body, hips, torso, skirt, legs, arms, neck, head, eyes, brows, mouth, height, adult, def, legLen };
}

// ---------------------------------------------------------------- creatures
export function camel(def) {
  const C = def.color || '#d9a866', root = new THREE.Group(), body = grp(0, 0.95, 0); root.add(body);
  body.add(sph(0.42, C, 0, 0, 0, 0.85, 0.62, 1.25)); body.add(sph(0.26, C, 0, 0.27, -0.05, 1, 0.9, 1.1));
  body.add(sph(0.06, '#f6e6c8', 0, 0.3, 0.42, 1, 1, 0.3, { shadow: false })); // saddle blanket spot
  const blanket = sph(0.36, def.blanket || '#c2185b', 0, 0.12, 0.05, 0.95, 0.35, 0.9); body.add(blanket);
  const neckG = grp(0, 0.1, 0.42); body.add(neckG); const nk = cap(0.11, 0.45, C); nk.position.y = 0.25; neckG.add(nk); neckG.rotation.x = 0.6;
  const head = grp(0, 0.55, 0.05); neckG.add(head);
  const hd = grp(); hd.rotation.x = -0.6; head.add(hd);
  hd.add(sph(0.17, C, 0, 0.02, 0.05, 0.9, 0.85, 1.25)); hd.add(sph(0.11, '#e8c08a', 0, -0.04, 0.22, 1, 0.8, 0.9));
  for (const s of [-1, 1]) hd.add(sph(0.045, C, s * 0.13, 0.13, -0.04, 0.6, 1.2, 0.7));
  const eyes = [-1, 1].map(s => { const e = eye(s, '#3b2416', true, C); e.g.position.set(s * 0.09, 0.07, 0.15); e.g.scale.setScalar(0.85); hd.add(e.g); return e; });
  const mouth = mouthKit(); mouth.g.position.set(0, -0.08, 0.31); mouth.g.scale.setScalar(0.8); hd.add(mouth.g);
  const legs = [[-0.2, 0.32], [0.2, 0.32], [-0.2, -0.32], [0.2, -0.32]].map(([x, z]) => {
    const h = grp(x, -0.12, z); h.add(cap(0.075, 0.3, C)); const k = grp(0, -0.42, 0); k.add(cap(0.06, 0.32, C)); k.add(sph(0.08, '#b9875a', 0, -0.44, 0.02, 1.1, 0.5, 1.3)); h.add(k); body.add(h); return { hip: h, knee: k }; });
  const tail = grp(0, 0.05, -0.5); tail.add(cap(0.03, 0.25, C)); tail.rotation.x = 0.4; body.add(tail);
  return { kind: 'camel', root, body, head, neck: neckG, eyes, mouth, legs4: legs, tail, height: 1.7, def };
}
export function bird(def) { // hoopoe-inspired: crest fan, striped wings, long thin beak
  const C = def.color || '#e9a56b', root = new THREE.Group(), body = grp(0, 0.22, 0); root.add(body);
  body.add(sph(0.12, C, 0, 0, 0, 0.85, 0.85, 1.2)); const head = grp(0, 0.12, 0.1); body.add(head);
  head.add(sph(0.08, C)); const bk = cap(0.012, 0.12, '#3a2a22'); bk.rotation.x = Math.PI / 2 + 0.25; bk.position.set(0, -0.01, 0.13); head.add(bk);
  const crest = grp(0, 0.06, -0.02); for (let i = 0; i < 6; i++) { const f = grp(); f.rotation.x = -0.9 + i * 0.32; const fe = sph(0.06, C, 0, 0.06, 0, 0.3, 1, 0.5); f.add(fe); f.add(sph(0.015, '#1d1d1d', 0, 0.115, 0, 0.6, 1, 0.5)); crest.add(f); } head.add(crest);
  const eyes = [-1, 1].map(s => { const e = eye(s, '#1d1d1d', false, C); e.g.position.set(s * 0.05, 0.02, 0.055); e.g.rotation.y = s * 0.9; e.g.scale.setScalar(0.42); head.add(e.g); return e; });
  const wings = [-1, 1].map(s => { const w = grp(s * 0.09, 0.03, 0); const m = sph(0.1, '#ffffff', s * 0.02, -0.02, -0.04, 0.25, 0.7, 1.2, { map: TEX.wing || (TEX.wing = canvasTex(64, 64, (g) => { g.fillStyle = '#1d1d1d'; g.fillRect(0, 0, 64, 64); g.fillStyle = '#f5f0e6'; for (let i = 0; i < 64; i += 16) g.fillRect(0, i, 64, 7); })) }); w.add(m); body.add(w); return w; });
  const tail = grp(0, 0.02, -0.14); tail.add(sph(0.06, '#1d1d1d', 0, 0, -0.06, 0.5, 0.25, 1.1)); body.add(tail);
  const legs = [-1, 1].map(s => { const l = grp(s * 0.04, -0.08, 0.02); l.add(cap(0.01, 0.1, '#5a4a3a')); body.add(l); return l; });
  return { kind: 'bird', root, body, head, crest, wings, eyes, tail, legsB: legs, height: 0.45, def };
}
export function robot(def) { // Wameed: rounded helper robot with a screen face
  const C = def.color || '#e9f3f6', A = def.accent || '#26a69a', root = new THREE.Group(), body = grp(0, 0.2, 0); root.add(body);
  const wheel = new THREE.Mesh(new THREE.TorusGeometry(0.1, 0.045, 10, 24), mat('#37474f')); wheel.rotation.y = Math.PI / 2; const wg = grp(0, -0.06, 0, wheel); body.add(wg);
  const torso = grp(0, 0.12, 0); body.add(torso); torso.add(sph(0.2, C, 0, 0.12, 0, 1, 1.05, 0.9, { rough: 0.35 })); torso.add(sph(0.08, A, 0, 0.12, 0.17, 1, 1, 0.35, { rough: 0.3 }));
  const head = grp(0, 0.36, 0); torso.add(head); head.add(sph(0.2, C, 0, 0.12, 0, 1.15, 0.92, 0.95, { rough: 0.3 }));
  const screen = sph(0.17, '#123040', 0, 0.12, 0.05, 1.05, 0.75, 0.8, { rough: 0.2 }); head.add(screen);
  const glow = mat('#7ff7ff', { emissive: '#4ff0ff', ei: 1.2 });
  const eyesR = [-1, 1].map(s => { const e = sph(0.035, glow, s * 0.07, 0.14, 0.19, 0.8, 1.2, 0.3, { shadow: false }); head.add(e); return e; });
  const smile = new THREE.Mesh(new THREE.TorusGeometry(0.045, 0.01, 6, 18, Math.PI), glow); smile.rotation.z = Math.PI; smile.position.set(0, 0.075, 0.2); head.add(smile);
  const ant = grp(0, 0.3, 0); ant.add(cap(0.012, 0.1, '#90a4ae')); ant.children[0].position.y = 0.05; const bulb = sph(0.035, glow, 0, 0.13, 0); ant.add(bulb); head.add(ant);
  const arms = [1, -1].map(s => { const sh = grp(s * 0.22, 0.17, 0); sh.add(cap(0.035, 0.12, A)); const el = grp(0, -0.17, 0); el.add(cap(0.03, 0.1, C)); const hand = grp(0, -0.15, 0); hand.add(sph(0.045, A)); el.add(hand); sh.add(el); torso.add(sh); return { sh, el, hand }; });
  if (def.panel) { const p = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.02, 0.22), mat('#1e3a6e', { rough: 0.25, metal: 0.4 })); p.position.set(0, 0.36, -0.12); p.rotation.x = -0.5; torso.add(p); }
  return { kind: 'robot', root, body, torso, head, arms, eyesR, smile, bulb, glow, wheel: wg, height: 0.95, def };
}
export function fish(def) {
  const C = def.color || '#ff8a3d', root = new THREE.Group(), body = grp(); root.add(body);
  body.add(sph(0.16, C, 0, 0, 0, 0.6, 0.85, 1.2, { rough: 0.35 })); body.add(sph(0.1, def.belly || '#ffe0b2', 0, -0.05, 0.04, 0.55, 0.6, 1));
  if (def.stripe) for (const z of [0.05, -0.08]) body.add(sph(0.13, def.stripe, 0, 0, z, 0.62, 0.9, 0.15));
  const tail = grp(0, 0, -0.18); const tf = sph(0.1, C, 0, 0, -0.07, 0.12, 0.9, 0.8); tail.add(tf); body.add(tail);
  body.add(sph(0.06, C, 0, 0.13, -0.02, 0.1, 0.6, 1));
  const eyes = [-1, 1].map(s => { const e = eye(s, '#1d1d1d', false, C); e.g.position.set(s * 0.07, 0.04, 0.1); e.g.rotation.y = s * 1.1; e.g.scale.setScalar(0.55); body.add(e.g); return e; });
  return { kind: 'fish', root, body, tail, eyes, height: 0.3, def };
}
export function build(def) {
  if (def.type === 'camel') return camel(def);
  if (def.type === 'bird') return bird(def);
  if (def.type === 'robot') return robot(def);
  if (def.type === 'fish') return fish(def);
  return person(def);
}

// ---------------------------------------------------------------- expression + gaze
export function setFace(a, expr, t, blinkK, gaze) {
  const E = EXPR[expr] || EXPR.neutral;
  if (a.kind === 'robot') { const on = a.power !== false; a.glow.emissiveIntensity = on ? 1.2 : 0.0; a.glow.color.set(on ? '#7ff7ff' : '#2a4a55');
    const o = on ? Math.max(0.12, Math.min(E.open, 1.1)) * (1 - blinkK) + 0.08 : 0.25; a.eyesR.forEach(e => e.scale.y = 0.042 * o);
    a.smile.visible = on && E.mouth !== 'frown'; return; }
  if (!a.eyes) return;
  a.eyes.forEach((e, i) => {
    let open = E.open * (1 - blinkK); if (E.wink && i === 1) open = 0.08;
    open = Math.max(0.04, Math.min(1.15, open));
    e.lid.position.y = 0.012 + 0.118 * Math.min(1, open); // lid slides down over the eye
    e.white.scale.y = 0.066 * Math.min(1.1, 0.6 + 0.4 * open + (open > 1 ? 0.1 : 0));
    const lk = E.look || [0, 0];
    if (gaze) e.pupil.position.set(Math.max(-0.016, Math.min(0.016, gaze[0] + lk[0])), Math.max(-0.012, Math.min(0.014, gaze[1] + lk[1])), 0.026);
    e.line.position.y = 0.004 - (1 - Math.min(1, open)) * 0.058; e.line.scale.y = open < 0.3 ? -0.5 : 1;
  });
  if (a.brows) a.brows.forEach((b, i) => { const s = i ? 1 : -1; b.position.y = 0.372 + E.brow[0]; b.rotation.z = -s * E.brow[1]; });
  if (a.mouth) { const sh = a.mouth.shapes; for (const [k, m] of Object.entries(sh)) m.visible = k === E.mouth; const m = sh[E.mouth]; m.scale.x = E.ms; }
}
