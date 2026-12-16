// Props for the toon renderer: every object the stories use, built from primitives, animated as a pure function of t.
import * as THREE from '../../blocky/web/vendor/three.module.min.js';
import { mat, sph, grp, cap, TAU } from './chars.js';
import { box, rbox, tex, palm, tree } from './envs.js';

const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const lerp = (a, b, k) => a + (b - a) * k;
const smooth = k => k * k * (3 - 2 * k);
const backOut = k => { const c = 1.70158, c3 = c + 1; return 1 + c3 * (k - 1) ** 3 + c * (k - 1) ** 2; };
const keyAt = (K, t, d = 0) => { if (!K || !K.length) return d; if (t <= K[0][0]) return K[0][1]; for (let i = 0; i < K.length - 1; i++) if (t < K[i + 1][0]) return lerp(K[i][1], K[i + 1][1], smooth(clamp((t - K[i][0]) / (K[i + 1][0] - K[i][0])))); return K[K.length - 1][1]; };
const place = (m, o) => { if (o.position) m.position.copy(o.position); if (o.rotation) m.rotation.copy(o.rotation); if (o.castShadow !== undefined) m.castShadow = o.castShadow; return m; };
const stepAt = (K, t, d = 0) => { let v = d; for (const [tt, x] of K || []) if (t >= tt) v = x; return v; };

export function shapeGeo(kind, s = 0.3, depth = 0.08) {
  const sh = new THREE.Shape();
  if (kind === 'tri') { sh.moveTo(-s, -s * 0.8); sh.lineTo(s, -s * 0.8); sh.lineTo(0, s); sh.closePath(); }
  else if (kind === 'dia') { sh.moveTo(0, -s); sh.lineTo(s * 0.75, 0); sh.lineTo(0, s); sh.lineTo(-s * 0.75, 0); sh.closePath(); }
  else if (kind === 'sq') { sh.moveTo(-s, -s); sh.lineTo(s, -s); sh.lineTo(s, s); sh.lineTo(-s, s); sh.closePath(); }
  else if (kind === 'rect') { sh.moveTo(-s * 1.6, -s * 0.5); sh.lineTo(s * 1.6, -s * 0.5); sh.lineTo(s * 1.6, s * 0.5); sh.lineTo(-s * 1.6, s * 0.5); sh.closePath(); }
  else if (kind === 'circ') sh.absarc(0, 0, s, 0, TAU, false);
  else if (kind === 'half') { sh.absarc(0, s * 0.5, s * 1.3, Math.PI, TAU, false); sh.closePath(); }
  else if (kind === 'hex') { for (let i = 0; i < 6; i++) { const a = i * TAU / 6; i ? sh.lineTo(Math.cos(a) * s, Math.sin(a) * s) : sh.moveTo(Math.cos(a) * s, Math.sin(a) * s); } sh.closePath(); }
  else if (kind.startsWith('star')) { const pts = []; for (let i = 0; i < 10; i++) { const a = Math.PI / 2 + i * TAU / 10, rr = i % 2 ? s * 0.45 : s; pts.push([Math.cos(a) * rr, Math.sin(a) * rr]); }
    const side = kind === 'starL' ? -1 : kind === 'starR' ? 1 : 0;
    const keep = side === 0 ? pts : [[0, s], ...pts.filter(p => p[0] * side > 0.0001), [0, -s * 0.45 * Math.cos(Math.PI / 5) - 0.0]];
    keep.forEach((p, i) => i ? sh.lineTo(p[0], p[1]) : sh.moveTo(p[0], p[1])); sh.closePath(); }
  else if (kind === 'sail') { sh.moveTo(0, 0); sh.lineTo(s * 1.1, 0); sh.lineTo(0, s * 1.7); sh.closePath(); }
  const g = new THREE.ExtrudeGeometry(sh, { depth, bevelEnabled: true, bevelThickness: depth * 0.3, bevelSize: depth * 0.3, bevelSegments: 2, curveSegments: 18 });
  g.translate(0, 0, -depth / 2); return g;
}
function letterTex(ch, bg, fg) { return tex(256, 256, (g, w) => { g.fillStyle = bg; g.fillRect(0, 0, w, w); g.fillStyle = fg; g.font = '700 170px "Noto Kufi Arabic"'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.direction = 'rtl'; g.fillText(ch, w / 2, w / 2 + 6); }); }
const SADU = ['#b3261e', '#f5ecd7', '#1f1f1f', '#e8a33d', '#2a6f97'];
function saduTex(filled, n) { // an original Sadu-inspired band: triangles and diamonds; missing slots show as dashed outlines
  return tex(512, 256, (g, w, h) => { g.fillStyle = '#f5ecd7'; g.fillRect(0, 0, w, h); g.fillStyle = '#b3261e'; g.fillRect(0, 0, w, 26); g.fillRect(0, h - 26, w, 26);
    g.fillStyle = '#1f1f1f'; for (let x = 0; x < w; x += 32) { g.beginPath(); g.moveTo(x, 26); g.lineTo(x + 16, 46); g.lineTo(x + 32, 26); g.fill(); g.beginPath(); g.moveTo(x, h - 26); g.lineTo(x + 16, h - 46); g.lineTo(x + 32, h - 26); g.fill(); }
    const cw = w / n; for (let i = 0; i < n; i++) { const cx = cw * i + cw / 2, cy = h / 2, s = Math.min(cw, h) * 0.32, c = SADU[i % 3 === 0 ? 0 : i % 3 === 1 ? 3 : 4];
      g.beginPath(); if (i % 2) { g.moveTo(cx, cy - s); g.lineTo(cx + s * 0.8, cy); g.lineTo(cx, cy + s); g.lineTo(cx - s * 0.8, cy); } else { g.moveTo(cx - s, cy + s * 0.8); g.lineTo(cx + s, cy + s * 0.8); g.lineTo(cx, cy - s); } g.closePath();
      if (filled[i]) { g.fillStyle = c; g.fill(); g.fillStyle = '#f5ecd7'; g.beginPath(); g.arc(cx, cy + (i % 2 ? 0 : s * 0.25), s * 0.18, 0, TAU); g.fill(); }
      else { g.setLineDash([10, 8]); g.strokeStyle = '#9a8f7a'; g.lineWidth = 5; g.stroke(); g.setLineDash([]); } } });
}

export function makeProp(d, i) {
  const g = new THREE.Group(), k = d.kind, c = d.color || '#e85d75';
  const add = (m) => { g.add(m); return m; };
  if (k === 'ball') { const t = tex(128, 64, (gg, w, h) => { const cs = d.colors || ['#ff5a5f', '#ffd166', '#06aed5', '#ffffff']; for (let j = 0; j < 4; j++) { gg.fillStyle = cs[j % cs.length]; gg.fillRect(j * w / 4, 0, w / 4, h); } });
    const r = d.r || 0.22; add(sph(r, mat('#ffffff', { map: t, rough: 0.35 }), 0, r, 0)); g.userData.r = r; g.userData.roll = true; }
  else if (k === 'shape') { const m = new THREE.Mesh(shapeGeo(d.shape, d.size || 0.25, d.depth || 0.08), mat(c, { rough: 0.45 })); m.castShadow = true; if (d.flat) { m.rotation.x = -Math.PI / 2; m.position.y = (d.depth || 0.08) / 2 + 0.03; } else m.position.y = (d.size || 0.25) + 0.02; add(m); }
  else if (k === 'block') add(rbox(d.w || 0.35, d.h || 0.35, d.d || 0.35, 0.05, mat(c, { rough: 0.55 }), 0, (d.h || 0.35) / 2, 0));
  else if (k === 'table') { add(rbox(d.w || 2.4, 0.12, d.d || 1.4, 0.04, d.color || '#c58b5a', 0, d.h || 0.55, 0)); for (const [x, z] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) add(box(0.08, d.h || 0.55, 0.08, '#a8774f', x * ((d.w || 2.4) / 2 - 0.15), (d.h || 0.55) / 2, z * ((d.d || 1.4) / 2 - 0.12))); }
  else if (k === 'mat') { const m = new THREE.Mesh(new THREE.PlaneGeometry(d.w || 3, d.d || 2), mat(c, { rough: 0.95 })); m.rotation.x = -Math.PI / 2; m.position.y = 0.015; m.receiveShadow = true; add(m); }
  else if (k === 'sadu') { // loom panel standing on two posts; slots fill one by one
    const n = d.n || 6; g.userData.sadu = { n, fill: d.fill || [], last: -1 }; const panel = new THREE.Mesh(new THREE.PlaneGeometry(2.4, 1.2), mat('#ffffff', { map: saduTex([], n), rough: 0.9, side: THREE.DoubleSide }));
    panel.position.y = 1.15; panel.castShadow = true; add(panel); g.userData.panel = panel;
    for (const x of [-1.3, 1.3]) add(box(0.09, 1.9, 0.09, '#8a5a3a', x, 0.95, 0)); add(box(2.7, 0.08, 0.1, '#8a5a3a', 0, 1.8, 0)); add(box(2.7, 0.08, 0.1, '#8a5a3a', 0, 0.5, 0)); }
  else if (k === 'basket') { const pts = [[0.02, 0], [0.32, 0.02], [0.4, 0.3], [0.42, 0.36]]; const m = new THREE.Mesh(new THREE.LatheGeometry(pts.map(p => new THREE.Vector2(p[0], p[1])), 28),
      mat('#ffffff', { map: tex(128, 32, (gg, w, h) => { gg.fillStyle = d.color || '#c99a5b'; gg.fillRect(0, 0, w, h); gg.strokeStyle = 'rgba(80,50,20,0.45)'; gg.lineWidth = 3; for (let x = 0; x < w; x += 8) { gg.beginPath(); gg.moveTo(x, 0); gg.lineTo(x + 4, h); gg.stroke(); } for (let y = 4; y < h; y += 8) { gg.beginPath(); gg.moveTo(0, y); gg.lineTo(w, y); gg.stroke(); } }), side: THREE.DoubleSide, rough: 0.9 }));
    m.castShadow = true; add(m); const rim = new THREE.Mesh(new THREE.TorusGeometry(0.42, 0.03, 8, 28), mat(d.rim || '#a8774f')); rim.rotation.x = Math.PI / 2; rim.position.y = 0.36; add(rim);
    const items = []; const ic = d.item || '#6b3a1f'; for (let j = 0; j < (d.max || 10); j++) { const a = j * 2.4, rr = 0.08 + (j % 5) * 0.05; const it = sph(0.06, ic, Math.cos(a) * rr, 0.1 + Math.floor(j / 5) * 0.08, Math.sin(a) * rr, 0.8, 0.8, 1.35, { rough: 0.35 }); it.rotation.y = a; add(it); items.push(it); }
    g.userData.items = items; }
  else if (k === 'date') add(sph(0.06, d.color || '#6b3a1f', 0, 0.06, 0, 0.8, 0.8, 1.35, { rough: 0.35 }));
  else if (k === 'track') { // toy track: list of straight pieces [[x1,z1,x2,z2,appear]]
    g.userData.pieces = (d.pieces || []).map(([x1, z1, x2, z2, ap]) => { const pg = grp((x1 + x2) / 2, 0, (z1 + z2) / 2); const len = Math.hypot(x2 - x1, z2 - z1); pg.rotation.y = Math.atan2(x2 - x1, z2 - z1);
      pg.add(rbox(0.5, 0.06, len - 0.04, 0.02, '#d9a066', 0, 0.03, 0)); for (const s of [-1, 1]) pg.add(box(0.05, 0.05, len - 0.06, '#8a5a3a', s * 0.15, 0.08, 0));
      for (let z = -len / 2 + 0.12; z < len / 2; z += 0.25) pg.add(box(0.42, 0.02, 0.06, '#b07a45', 0, 0.065, z)); g.add(pg); return [pg, ap ?? -1]; }); }
  else if (k === 'train') { const cars = []; const cols = d.colors || ['#e85d75', '#2f9e8f', '#f2c14e'];
    for (let j = 0; j < (d.n || 3); j++) { const cg = grp(); const body = j === 0 ? grp(0, 0, 0, rbox(0.4, 0.3, 0.55, 0.06, cols[0], 0, 0.3, 0), rbox(0.36, 0.28, 0.24, 0.05, '#ffffff', 0, 0.55, -0.12), place(new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.07, 0.18, 10), mat('#333')), { position: new THREE.Vector3(0, 0.55, 0.16) }), sph(0.06, '#fff8c4', 0, 0.3, 0.29, 1, 1, 0.4, { emissive: '#fff3a0', ei: 0.6 }))
        : grp(0, 0, 0, rbox(0.38, 0.26, 0.48, 0.05, cols[j % cols.length], 0, 0.28, 0)); cg.add(body);
      const wh = []; for (const [x, z] of [[-0.2, 0.15], [0.2, 0.15], [-0.2, -0.15], [0.2, -0.15]]) { const w = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.08, 0.05, 14), mat('#333')); w.rotation.z = Math.PI / 2; w.position.set(x, 0.13, z); cg.add(w); wh.push(w); }
      cg.userData.wh = wh; g.add(cg); cars.push(cg); }
    g.userData.cars = cars; }
  else if (k === 'bridge') { // two banks, a deck that sags until enough supports are placed
    for (const x of [-1.38, 1.38]) add(rbox(0.6, 0.6, 1.0, 0.06, '#c9a06a', x, 0.3, 0)); const deck = grp(0, 0.62, 0); const plank = rbox(2.2, 0.06, 0.7, 0.02, '#e2b386', 0, 0, 0); deck.add(plank); add(deck);
    g.userData.deck = deck; g.userData.supports = (d.supports || []).map(([x, ap]) => { const s = grp(x, 0, 0); s.add(rbox(0.16, 0.6, 0.5, 0.03, '#2f9e8f', 0, 0.3, 0)); add(s); return [s, ap]; }); }
  else if (k === 'car') { const body = grp(); body.add(rbox(0.38, 0.16, 0.6, 0.06, c, 0, 0.17, 0)); body.add(rbox(0.3, 0.13, 0.28, 0.05, '#cfe8f5', 0, 0.3, -0.04, { rough: 0.2 }));
    if (d.solar) { body.add(box(0.32, 0.02, 0.3, '#1e3a6e', 0, 0.38, -0.04, { rough: 0.2, metal: 0.4 })); }
    add(body); const wh = []; for (const [x, z] of [[-0.21, 0.19], [0.21, 0.19], [-0.21, -0.19], [0.21, -0.19]]) { const w = new THREE.Mesh(new THREE.CylinderGeometry(0.085, 0.085, 0.06, 14), mat('#2b2b2b')); w.rotation.z = Math.PI / 2; w.position.set(x, 0.085, z); add(w); wh.push(w); }
    g.userData.wh = wh; g.userData.wr = 0.085; }
  else if (k === 'ramp') { const L = d.len || 2.4, a = (d.angle || 12) * Math.PI / 180; const r = grp(); r.rotation.x = -a; r.position.y = Math.sin(a) * L / 2 + 0.03;
    r.add(box(d.w || 0.8, 0.05, L, d.surface === 'rough' ? mat('#ffffff', { map: tex(64, 64, (gg) => { gg.fillStyle = '#7e9c5a'; gg.fillRect(0, 0, 64, 64); for (let j = 0; j < 300; j++) { gg.fillStyle = j % 2 ? '#6b8a4a' : '#93b06a'; gg.fillRect((j * 37) % 64, (j * 53) % 64, 3, 3); } }) }) : mat(d.color || '#e2b386', { rough: 0.3 }), 0, 0, 0)); add(r);
    add(box(d.w || 0.8, Math.sin(a) * L, 0.08, '#a8774f', 0, Math.sin(a) * L / 2, -Math.cos(a) * L / 2)); }
  else if (k === 'domino') { const m = rbox(0.24, 0.5, 0.07, 0.02, c, 0, 0.25, 0); add(m); add(sph(0.03, '#ffffff', 0, 0.36, 0.04, 1, 1, 0.3)); add(sph(0.03, '#ffffff', 0, 0.14, 0.04, 1, 1, 0.3)); }
  else if (k === 'flag') { add(cap(0.025, 1.1, '#c0c0c0')); g.children[0].position.y = 0.6; const cloth = new THREE.Mesh(new THREE.PlaneGeometry(0.6, 0.38, 12, 4), mat('#ffffff', { side: THREE.DoubleSide, map: tex(128, 80, (gg, w, h) => { gg.fillStyle = c; gg.fillRect(0, 0, w, h); gg.fillStyle = '#ffffff'; gg.beginPath(); gg.arc(w / 2, h / 2, 26, 0, TAU); gg.fill(); gg.fillStyle = '#3a2a20'; gg.beginPath(); gg.arc(w / 2 - 9, h / 2 - 7, 4, 0, TAU); gg.arc(w / 2 + 9, h / 2 - 7, 4, 0, TAU); gg.fill(); gg.strokeStyle = '#3a2a20'; gg.lineWidth = 4; gg.beginPath(); gg.arc(w / 2, h / 2 + 2, 13, 0.15 * Math.PI, 0.85 * Math.PI); gg.stroke(); }) }));
    cloth.position.set(0.31, 1.0, 0); add(cloth); g.userData.cloth = cloth; }
  else if (k === 'plant') { add(place(new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.17, 0.32, 18), mat(d.pot || '#c96f4a')), { position: new THREE.Vector3(0, 0.16, 0), castShadow: true })); add(sph(0.2, '#6b4a32', 0, 0.31, 0, 1, 0.2, 1));
    const st = grp(0, 0.32, 0); st.add(cap(0.02, 0.5, '#4f9a4a')); st.children[0].position.y = 0.25; for (let j = 0; j < 4; j++) { const l = grp(0, 0.12 + j * 0.1, 0); l.rotation.y = j * 2.2; l.add(sph(0.08, '#5fb55a', 0.08, 0, 0, 1.2, 0.3, 0.6)); st.add(l); }
    const fl = grp(0, 0.55, 0); for (let j = 0; j < 6; j++) { const a = j * TAU / 6; fl.add(sph(0.06, d.flower || '#ff7aa2', Math.cos(a) * 0.07, 0, Math.sin(a) * 0.07, 1, 0.35, 1)); } fl.add(sph(0.04, '#ffd54f', 0, 0.02, 0)); st.add(fl);
    add(st); g.userData.stem = st; g.userData.flower = fl; }
  else if (k === 'barrel') { const b = new THREE.Mesh(new THREE.CylinderGeometry(0.3, 0.3, 0.6, 20, 1, true), mat('#4fa3d1', { side: THREE.DoubleSide, opacity: 0.9 })); b.position.y = 0.3; add(b);
    const water = new THREE.Mesh(new THREE.CircleGeometry(0.29, 20), mat('#7fd3f7', { rough: 0.15, emissive: '#2f8fc4', ei: 0.15 })); water.rotation.x = -Math.PI / 2; add(water); g.userData.water = water;
    const fun = new THREE.Mesh(new THREE.ConeGeometry(0.34, 0.25, 20, 1, true), mat('#f2c14e', { side: THREE.DoubleSide })); fun.rotation.x = Math.PI; fun.position.y = 0.72; add(fun);
    const can = grp(0.55, 0, 0); can.add(place(new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.13, 0.24, 14), mat('#2f9e8f')), { position: new THREE.Vector3(0, 0.12, 0) })); can.add(cap(0.02, 0.18, '#2f9e8f')); can.children[1].rotation.z = -1.0; can.children[1].position.set(0.14, 0.2, 0); add(can); g.userData.can = can; }
  else if (k === 'panel') { add(box(0.05, 0.5, 0.05, '#90a4ae', 0, 0.25, 0)); const p = grp(0, 0.52, 0); p.rotation.x = -0.6; p.add(box(0.7, 0.04, 0.5, mat('#ffffff', { map: tex(64, 48, (gg, w, h) => { gg.fillStyle = '#1e3a6e'; gg.fillRect(0, 0, w, h); gg.strokeStyle = '#8fb3e0'; gg.lineWidth = 1; for (let x = 0; x < w; x += 10) { gg.beginPath(); gg.moveTo(x, 0); gg.lineTo(x, h); gg.stroke(); } for (let y = 0; y < h; y += 10) { gg.beginPath(); gg.moveTo(0, y); gg.lineTo(w, y); gg.stroke(); } }), rough: 0.2, metal: 0.3 }), 0, 0, 0)); add(p);
    const cable = cap(0.015, 0.9, '#37474f'); cable.rotation.z = Math.PI / 2; cable.position.set(0.45, 0.04, 0); add(cable); }
  else if (k === 'cardbox') add(rbox(d.w || 0.9, d.h || 0.6, d.d || 0.7, 0.03, '#c99a5b', 0, (d.h || 0.6) / 2, 0));
  else if (k === 'butterfly') { const wingT = (c1, c2) => tex(64, 64, (gg, w) => { gg.fillStyle = c1; gg.beginPath(); gg.ellipse(w / 2, w / 2, w / 2 - 2, w / 2 - 6, 0, 0, TAU); gg.fill(); gg.fillStyle = c2; gg.beginPath(); gg.arc(w / 2, w / 2, 10, 0, TAU); gg.fill(); gg.fillStyle = '#ffffff'; gg.beginPath(); gg.arc(w / 2 + 8, w / 2 - 10, 5, 0, TAU); gg.fill(); });
    const body = cap(0.02, 0.18, '#5d4037'); body.rotation.x = d.stick ? 0 : Math.PI / 2; body.position.set(0, 0, d.stick ? 0.01 : 0.09); add(body); g.userData.wings = [-1, 1].map(s => { const w = grp(0, 0, 0); const m = new THREE.Mesh(new THREE.PlaneGeometry(0.28, 0.26), mat('#ffffff', { map: wingT(d.c1 || '#ff8fb1', d.c2 || '#7c4dff'), side: THREE.DoubleSide, opacity: 0.99 })); m.rotation.x = d.stick ? 0 : -Math.PI / 2; m.position.x = s * 0.15; w.add(m); add(w); return w; });
    if (d.stick) { const s = cap(0.012, 0.7, '#a8774f'); s.position.y = -0.4; g.add(s); } }
  else if (k === 'birdhouse') { const parts = []; const base = rbox(0.6, 0.06, 0.6, 0.02, '#c58b5a', 0, 1.0, 0); const pole = box(0.08, 1.0, 0.08, '#8a5a3a', 0, 0.5, 0);
    const walls = rbox(0.5, 0.45, 0.5, 0.03, '#f2c14e', 0, 1.27, 0); const hole = sph(0.08, '#3b2416', 0, 1.3, 0.25, 1, 1, 0.2);
    const roof = grp(0, 1.5, 0, rbox(0.62, 0.05, 0.42, 0.02, '#e85d75', -0.17, 0.12, 0), rbox(0.62, 0.05, 0.42, 0.02, '#e85d75', 0.17, 0.12, 0)); roof.children[0].rotation.z = 0.65; roof.children[1].rotation.z = -0.65; roof.children[0].rotation.y = Math.PI / 2; roof.children[1].rotation.y = Math.PI / 2;
    [pole, base, walls, hole, roof].forEach(p => { add(p); parts.push(p); }); g.userData.parts = parts; }
  else if (k === 'letter') { add(rbox(0.42, 0.42, 0.1, 0.04, d.bg || '#fff6e0', 0, 0.21, 0)); const lt = letterTex(d.ch, d.bg || '#fff6e0', d.fg || '#2f5d8a'); for (const s of [1, -1]) { const f = new THREE.Mesh(new THREE.PlaneGeometry(0.36, 0.36), mat('#ffffff', { map: lt, rough: 0.5 })); f.position.set(0, 0.21, s * 0.052); if (s < 0) f.rotation.y = Math.PI; add(f); } }
  else if (k === 'litter') { const v = d.v || 0; if (v === 0) { add(cap(0.06, 0.16, mat('#7fd3f7', { opacity: 0.85, rough: 0.2 }))); g.children[0].rotation.z = Math.PI / 2; g.children[0].position.set(-0.1, 0.06, 0); add(sph(0.03, '#2f9e8f', 0.05, 0.06, 0)); }
    else if (v === 1) { const m = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 0.16, 14), mat('#e57373', { metal: 0.3, rough: 0.4 })); m.rotation.z = Math.PI / 2; m.position.y = 0.05; add(m); }
    else add(sph(0.08, '#f5f1ea', 0, 0.07, 0, 1, 0.8, 1, { rough: 1, seg: 8 })); }
  else if (k === 'bin') { const b = new THREE.Mesh(new THREE.CylinderGeometry(0.32, 0.27, 0.75, 18), mat(c, { rough: 0.5 })); b.position.y = 0.375; b.castShadow = true; add(b);
    const lid = new THREE.Mesh(new THREE.CylinderGeometry(0.34, 0.34, 0.06, 18), mat(c)); lid.position.y = 0.78; add(lid); add(sph(0.09, '#ffffff', 0, 0.45, 0.3, 1, 1, 0.2, { map: tex(64, 64, (gg) => { gg.fillStyle = '#ffffff'; gg.fillRect(0, 0, 64, 64); gg.strokeStyle = c; gg.lineWidth = 7; gg.beginPath(); gg.arc(32, 32, 18, 0.3, 5.6); gg.stroke(); }) })); }
  else if (k === 'grabber') { const s = cap(0.015, 0.7, '#f2c14e'); s.position.y = -0.0; add(s); add(sph(0.04, '#37474f', 0, -0.74, 0)); }
  else if (k === 'gift') { add(rbox(0.5, 0.4, 0.5, 0.03, c, 0, 0.2, 0)); add(box(0.08, 0.41, 0.51, d.ribbon || '#f2c14e', 0, 0.2, 0)); add(box(0.51, 0.41, 0.08, d.ribbon || '#f2c14e', 0, 0.2, 0));
    const flap = grp(0, 0.4, -0.25); flap.add(box(0.5, 0.02, 0.25, c, 0, 0, 0.125)); add(flap); g.userData.flap = flap; const bow = grp(0, 0.44, 0, sph(0.07, d.ribbon || '#f2c14e', -0.06, 0, 0, 1, 0.6, 0.5), sph(0.07, d.ribbon || '#f2c14e', 0.06, 0, 0, 1, 0.6, 0.5)); add(bow); g.userData.bow = bow;
    const tape = box(0.12, 0.42, 0.03, mat('#fff7cc', { opacity: 0.75 }), 0.15, 0.2, 0.26); add(tape); g.userData.tape = tape; }
  else if (k === 'magnet') { const u = new THREE.Mesh(new THREE.TorusGeometry(0.22, 0.08, 12, 24, Math.PI), mat('#d63a3a', { rough: 0.4 })); u.position.y = 0.5; add(u);
    for (const s of [-1, 1]) add(place(new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.08, 0.14, 14), mat('#cfd8dc', { metal: 0.6, rough: 0.3 })), { position: new THREE.Vector3(s * 0.22, 0.43, 0) }));
    add(cap(0.03, 0.4, '#8a5a3a')); g.children[g.children.length - 1].position.y = 1.0; }
  else if (k === 'bolt') { add(place(new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.035, 0.22, 10), mat('#9aa5ad', { metal: 0.7, rough: 0.35 })), { position: new THREE.Vector3(0, 0.035, 0), rotation: new THREE.Euler(0, 0, Math.PI / 2), castShadow: true }));
    add(place(new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.06, 0.04, 6), mat('#9aa5ad', { metal: 0.7, rough: 0.35 })), { position: new THREE.Vector3(0.12, 0.035, 0), rotation: new THREE.Euler(0, 0, Math.PI / 2) })); }
  else if (k === 'spoon') { add(cap(0.02, 0.3, mat('#b0bec5', { metal: 0.7, rough: 0.3 }))); g.children[0].rotation.z = Math.PI / 2; g.children[0].position.set(-0.15, 0.03, 0); add(sph(0.06, mat('#b0bec5', { metal: 0.7, rough: 0.3 }), 0.08, 0.03, 0, 1.3, 0.35, 1)); }
  else if (k === 'woodblock') add(rbox(0.22, 0.14, 0.14, 0.03, '#d9a066', 0, 0.07, 0));
  else if (k === 'doll') { add(sph(0.16, '#c98d58', 0, 0.16, 0, 1, 1, 0.9)); add(sph(0.12, '#c98d58', 0, 0.38, 0)); for (const s of [-1, 1]) add(sph(0.05, '#c98d58', s * 0.09, 0.48, 0)); add(sph(0.06, '#e8c08a', 0, 0.35, 0.1, 1, 0.8, 0.6)); for (const s of [-1, 1]) add(sph(0.015, '#1d1d1d', s * 0.045, 0.41, 0.105)); add(sph(0.03, '#e85d75', 0, 0.25, 0.12, 1.6, 0.6, 0.6)); }
  else if (k === 'ribbon') { const pts = d.points || [[0, 0], [1, 0]]; const cols = d.colors || ['#e85d75', '#f2c14e', '#2f9e8f']; const flags = [];
    for (let j = 0; j < pts.length; j++) { const [x, z] = pts[j]; const f = grp(x, 0, z); f.add(cap(0.012, 0.4, '#8a5a3a')); f.children[0].position.y = 0.2; const tri = new THREE.Mesh(shapeGeo('tri', 0.08, 0.01), mat(cols[j % cols.length])); tri.rotation.z = -Math.PI / 2; tri.position.set(0.08, 0.36, 0); f.add(tri); add(f); flags.push(f); }
    g.userData.flags = flags; g.userData.flagsT = d.show || []; }
  else if (k === 'rover') { const body = grp(0, 0.35, 0); body.add(rbox(0.9, 0.25, 1.2, 0.08, '#e9eef3', 0, 0.1, 0)); body.add(rbox(0.6, 0.3, 0.4, 0.06, '#f2c14e', 0, 0.35, -0.2)); body.add(sph(0.1, '#4fc3f7', 0, 0.38, 0.02, 1, 1, 0.5, { emissive: '#4fc3f7', ei: 0.4 }));
    body.add(box(0.7, 0.02, 0.5, '#1e3a6e', 0, 0.55, -0.25, { metal: 0.4, rough: 0.2 })); const ant = cap(0.012, 0.35, '#90a4ae'); ant.position.set(0.3, 0.6, -0.3); body.add(ant); add(body); g.userData.body = body;
    const mk = (r, w) => { const set = grp(); const wh = []; for (const [x, z] of [[-0.5, 0.4], [0.5, 0.4], [-0.5, -0.4], [0.5, -0.4]]) { const wg = new THREE.Mesh(new THREE.CylinderGeometry(r, r, w, 18), mat('#37474f', { rough: 0.8 })); wg.rotation.z = Math.PI / 2; wg.position.set(x * (1 + w), r, z); set.add(wg); wh.push(wg); } set.userData.wh = wh; set.userData.r = r; return set; };
    const small = mk(0.12, 0.08), big = mk(0.26, 0.2); add(small); add(big); g.userData.wsets = [small, big]; }
  else if (k === 'garland') { const pts = d.points || [[-1, 2, 0], [1, 2, 0]]; const n = d.n || 9, flags = []; const cols = d.colors || ['#e85d75', '#f2c14e', '#2f9e8f', '#5b7bd5'];
    for (let j = 0; j < n; j++) { const f = new THREE.Mesh(shapeGeo('tri', 0.1, 0.01), mat(cols[j % cols.length], { side: THREE.DoubleSide })); f.rotation.z = Math.PI; add(f); flags.push(f); }
    const line = new THREE.Mesh(new THREE.CylinderGeometry(0.008, 0.008, 1, 6), mat('#8a5a3a')); add(line); g.userData.garland = { flags, line, pts }; }
  else if (k === 'lantern') { const body = sph(0.13, mat(c, { emissive: d.glow || '#ffcc66', ei: 0.2, rough: 0.4 }), 0, 0.2, 0, 1, 1.4, 1); add(body); add(place(new THREE.Mesh(new THREE.ConeGeometry(0.12, 0.12, 8), mat('#d8b24a', { metal: 0.4 })), { position: new THREE.Vector3(0, 0.43, 0) })); add(cap(0.01, 0.15, '#d8b24a')); g.children[2].position.y = 0.62; g.userData.glowMat = body.material; }
  else if (k === 'stall') { add(rbox(2.0, 0.1, 0.9, 0.03, '#a8774f', 0, 0.75, 0)); for (const [x, z] of [[-0.9, -0.35], [0.9, -0.35], [-0.9, 0.35], [0.9, 0.35]]) add(box(0.08, 0.75, 0.08, '#8a5a3a', x, 0.375, z)); }
  else if (k === 'easel') { add(box(0.05, 1.5, 0.05, '#a8774f', -0.4, 0.75, -0.1)); add(box(0.05, 1.5, 0.05, '#a8774f', 0.4, 0.75, -0.1)); add(box(0.05, 1.5, 0.05, '#a8774f', 0, 0.7, -0.45));
    const paper = new THREE.Mesh(new THREE.PlaneGeometry(0.95, 0.75), mat('#ffffff', { rough: 0.95 })); paper.position.set(0, 1.15, -0.06); paper.rotation.x = -0.12; add(paper);
    const draw = d.draw || {}; const cv = document.createElement('canvas'); cv.width = 256; cv.height = 200; const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace; paper.material = mat('#ffffff', { map: t, rough: 0.95 }); g.userData.easel = { cv, t, draw, last: -1 }; }
  else if (k === 'star') { const m = new THREE.Mesh(shapeGeo(d.shape || 'star', d.size || 0.35, 0.08), mat(c, { rough: 0.35, emissive: c, ei: 0.0 })); m.position.y = (d.size || 0.35) + 0.05; m.castShadow = true; add(m); g.userData.starMat = m.material; }
  else if (k === 'rock') { const cols = ['#c9784a', '#b9683e', '#d48a5a']; let y = 0; for (let j = 0; j < 3; j++) { const w = 0.6 - j * 0.12; add(sph(w, cols[j], (j - 1) * 0.06, y + w * 0.6, 0, 1, 0.75, 0.8, { seg: 20 })); y += w * 1.05; } }
  else if (k === 'lamp') { add(box(0.12, 0.05, 0.12, '#37474f', 0, 0.025, 0)); add(cap(0.02, 0.6, '#90a4ae')); g.children[1].position.y = 0.65; const head = grp(0, 0.7, 0); head.add(place(new THREE.Mesh(new THREE.ConeGeometry(0.14, 0.2, 14, 1, true), mat('#f2c14e', { side: THREE.DoubleSide })), { rotation: new THREE.Euler(Math.PI / 2, 0, 0) })); head.add(sph(0.06, mat('#fffbe0', { emissive: '#fff3b0', ei: 1.2 }), 0, 0, 0.05)); add(head); g.userData.head = head; }
  else if (k === 'palm') add(palm(0, 0, d.h || 3.5));
  else if (k === 'tree') add(tree(0, 0, d.s || 1));
  else if (k === 'bush') { for (let j = 0; j < 4; j++) add(sph(0.38, d.color || '#4f9a4a', (j - 1.5) * 0.3, 0.32, (j % 2) * 0.15, 1, 0.85, 1, { seg: 14, rough: 0.9 })); }
  else if (k === 'paperstar') add(new THREE.Mesh(shapeGeo('star', 0.2, 0.02), mat(c)));
  else if (k === 'sparkle') { const n = d.n || 14, parts = []; const cols = d.colors || ['#ffd54f', '#ff7aa2', '#7ce3ff', '#b39ddb', '#a5d6a7'];
    for (let j = 0; j < n; j++) { const m = new THREE.Mesh(shapeGeo(j % 3 ? 'star' : 'circ', 0.06, 0.01), mat(cols[j % cols.length], { emissive: cols[j % cols.length], ei: 0.3 })); add(m); parts.push(m); } g.userData.sparkle = parts; }
  else if (k === 'wcan') { add(place(new THREE.Mesh(new THREE.CylinderGeometry(0.1, 0.12, 0.2, 14), mat(c)), { position: new THREE.Vector3(0, 0.1, 0) }));
    const sp = cap(0.018, 0.2, c); sp.rotation.x = 1.0; sp.position.set(0, 0.15, 0.15); add(sp); const hd = cap(0.015, 0.16, c); hd.rotation.x = Math.PI / 2; hd.position.set(0, 0.24, -0.02); add(hd); }
  else if (k === 'shell') add(sph(0.1, d.color || '#ffd1dc', 0, 0.04, 0, 1, 0.4, 0.8));
  else if (k === 'bench') { add(rbox(1.6, 0.08, 0.45, 0.03, '#a8774f', 0, 0.45, 0)); for (const x of [-0.65, 0.65]) add(box(0.08, 0.45, 0.4, '#6b4a32', x, 0.225, 0)); }
  else if (k === 'slide') { add(box(0.6, 1.4, 0.6, '#5b7bd5', 0, 0.7, -0.8)); const s = box(0.6, 0.06, 2.0, '#f2c14e', 0, 0.75, 0.2); s.rotation.x = 0.6; add(s); }
  if (d.scale) g.scale.setScalar(d.scale);
  g.traverse(o => { if (o.isMesh) { o.castShadow = o.castShadow !== false; o.receiveShadow = true; } });
  return g;
}

function handPos(a, hand) {
  const v = new THREE.Vector3(), h = a.arms ? (hand === 'L' ? a.arms[0].hand : a.arms[1].hand) : a.head;
  if (hand === 'both' && a.arms) { const v2 = new THREE.Vector3(); a.arms[0].hand.getWorldPosition(v); a.arms[1].hand.getWorldPosition(v2); v.add(v2).multiplyScalar(0.5); }
  else if (hand === 'mouth' && a.head) a.head.getWorldPosition(v); else h.getWorldPosition(v);
  return v;
}

export function updProp(g, t, S) {
  const d = g.userData.def; let pos = d.pos ? [...d.pos] : [0, 0, 0]; if (pos.length === 2) pos = [pos[0], 0, pos[1]];
  let s = d.scale ?? 1, vis = true, rotY = (d.rot ?? 0) * Math.PI / 180, rotX = 0, rotZ = 0;
  if (d.appear !== undefined) { const k = (t - d.appear) / 0.45; vis = k >= 0; s *= backOut(clamp(k)); }
  if (d.hide !== undefined) { const k = (t - d.hide) / 0.35; if (k >= 1) vis = false; else if (k > 0) s *= 1 - smooth(k); }
  let travelled = 0;
  if (d.moves) { let prev = pos; for (const m of d.moves) { const to = m.to.length === 2 ? [m.to[0], m.y ?? 0, m.to[1]] : m.to, t0 = m.t0 ?? (m.t - (m.dur || 0.8));
      if (t >= m.t) { travelled += Math.hypot(to[0] - prev[0], to[2] - prev[2]); prev = to; continue; }
      if (t > t0 && m.fromHand && S.actors[m.fromHand]) { const hp = handPos(S.actors[m.fromHand], m.hand || 'R'); prev = [hp.x, hp.y - 0.05, hp.z]; } // leave the hand smoothly
      if (t > t0) { const k = m.ease === 'linear' ? (t - t0) / (m.t - t0) : smooth((t - t0) / (m.t - t0)); const lift = (m.arc || 0) * Math.sin(Math.PI * k);
        travelled += Math.hypot(to[0] - prev[0], to[2] - prev[2]) * k; prev = [lerp(prev[0], to[0], k), lerp(prev[1], to[1], k) + lift, lerp(prev[2], to[2], k)];
        if (m.spin) rotZ = -m.spin * k; if (m.face) rotY = Math.atan2(to[0] - pos[0], to[2] - pos[2]); }
      break; }
    pos = prev; }
  for (const c of [d.carry, ...(d.carries || [])]) { if (!c) continue;
    if (t >= c.t0 && t <= (c.t1 ?? 1e9)) { const a = S.actors[c.who]; if (a) { const hp = handPos(a, c.hand || 'both'), o = c.off || [0, -0.06, 0.06], yw = a.root.rotation.y;
      const hand = [hp.x + Math.sin(yw) * o[2] + Math.cos(yw) * o[0], hp.y + o[1], hp.z + Math.cos(yw) * o[2] - Math.sin(yw) * o[0]], kk = smooth(clamp((t - c.t0) / 0.3));
      pos = [lerp(pos[0], hand[0], kk), lerp(pos[1], hand[1], kk), lerp(pos[2], hand[2], kk)]; rotY = yw + (c.rot ?? 0) * Math.PI / 180; } } }
  if (d.path) { // follow a polyline at constant speed between t0 and t1 (trains, cars along a track)
    const P = d.path, L = []; let tot = 0; for (let j = 0; j < P.length - 1; j++) { const l = Math.hypot(P[j + 1][0] - P[j][0], P[j + 1][1] - P[j][1]); L.push(l); tot += l; }
    const at = (dd) => { dd = Math.max(0, Math.min(tot, dd)); for (let j = 0; j < L.length; j++) { if (dd <= L[j] || j === L.length - 1) { const k = L[j] ? dd / L[j] : 0; return [lerp(P[j][0], P[j + 1][0], k), lerp(P[j][1], P[j + 1][1], k), Math.atan2(P[j + 1][0] - P[j][0], P[j + 1][1] - P[j][1])]; } dd -= L[j]; } };
    const prog = keyAt(d.progress || [[d.t0 ?? 0, 0], [d.t1 ?? 1, 1]], t) * (d.stopAt ?? 1) * tot; travelled = prog;
    if (g.userData.cars) { g.userData.cars.forEach((cg, j) => { const [x, z, yw] = at(prog - j * 0.62); cg.position.set(x - pos[0], 0, z - pos[2]); cg.rotation.y = yw; cg.userData.wh.forEach(w => w.rotation.x = prog / 0.08); }); }
    else { const [x, z, yw] = at(prog); pos = [x, pos[1], z]; rotY = yw; } }
  if (d.arcY) pos[1] += keyAt(d.arcY, t, 0);
  if (d.bob) pos[1] += Math.sin(t * 2 + (pos[0] || 0)) * 0.05;
  if (d.spin) rotY += t * d.spin;
  if (d.tilt) rotX = keyAt(d.tilt, t) * Math.PI / 180;
  if (d.roll && g.userData.r) rotX = travelled / g.userData.r;
  if (g.userData.roll && d.moves && !d.carry) { rotX = travelled / g.userData.r; }
  if (d.topple !== undefined) { const k = clamp((t - d.topple) / 0.3); rotX = 1.35 * k * k; }
  for (const w of [].concat(d.wobble ?? [])) { const k = (t - w) / 1.0; if (k > 0 && k < 1) rotZ = Math.sin(k * TAU * 3) * 0.15 * (1 - k); }
  if (d.flutter) { rotZ += Math.sin(t * 3) * 0.05; pos[1] += Math.sin(t * 2) * 0.03; }
  if (d.grow) s *= Math.max(0.001, keyAt(d.grow, t, 1));
  if (d.show) vis = vis && d.show.some(([a, b]) => t >= a && t < b);
  g.visible = vis && s > 0.001; g.position.set(pos[0], pos[1], pos[2]); g.scale.setScalar(Math.max(0.001, s));
  g.rotation.set(rotX, rotY, rotZ, 'YXZ');
  const U = g.userData;
  if (U.items) { const n = Math.round(keyAt(d.fill, t, d.fill ? d.fill[0][1] : 0)); U.items.forEach((it, j) => it.visible = j < n); }
  if (U.sadu) { const f = (d.fill || []).filter(x => t >= x).length; if (f !== U.sadu.last) { U.sadu.last = f; const filled = Array.from({ length: U.sadu.n }, (_, j) => j < (d.pre ?? 0) || (j >= (d.pre ?? 0) && j - (d.pre ?? 0) < f));
      U.panel.material.map = saduTex(filled, U.sadu.n); U.panel.material.needsUpdate = true; } }
  if (U.pieces) U.pieces.forEach(([pg, ap]) => { const k = ap < 0 ? 1 : clamp((t - ap) / 0.4); pg.visible = k > 0; pg.position.y = (1 - backOut(k)) * 0.6; });
  if (U.deck) { const ok = U.supports.filter(([s2, ap]) => t >= ap + 0.4).length, need = d.need ?? U.supports.length;
    const sag = ok >= need ? 0 : keyAt(d.sag || [[0, 0]], t, 0); U.deck.position.y = 0.62 - sag * 0.25; U.deck.rotation.z = 0; U.deck.children[0].scale.y = 1;
    U.deck.rotation.x = 0; U.deck.position.y -= (ok >= need ? 0 : 0); U.supports.forEach(([s2, ap]) => { const k = clamp((t - ap) / 0.4); s2.visible = k > 0; s2.position.y = (1 - backOut(k)) * 0.5; }); }
  if (U.wh && !d.path && d.moves) U.wh.forEach(w => w.rotation.x = travelled / (U.wr || 0.085));
  if (U.cloth) { const p = U.cloth.geometry.attributes.position; for (let j = 0; j < p.count; j++) { const x = p.getX(j) + 0.3; p.setZ(j, Math.sin(x * 9 - t * 6) * 0.04 * x * 2); } p.needsUpdate = true; U.cloth.rotation.y = 0; }
  if (U.stem) { const gr = keyAt(d.stemGrow || [[0, 1]], t, 1); U.stem.scale.set(1, Math.max(0.02, gr), 1); const b = keyAt(d.bloom || [[0, 1]], t, 1); U.flower.scale.setScalar(Math.max(0.001, b)); U.flower.rotation.y = t * 0.3; }
  if (U.water) { const lv = keyAt(d.level || [[0, 0.1]], t, 0.1); U.water.position.y = 0.02 + lv * 0.55; U.water.scale.setScalar(lv > 0.03 ? 1 : 0.001);
    if (d.pour) { const k = clamp((t - d.pour[0]) / (d.pour[1] - d.pour[0])); U.can.visible = t < d.pour[1] + 0.5; } if (d.nocan) U.can.visible = false; }
  if (U.wings) { const flap = d.fly !== undefined && t >= d.fly ? Math.sin(t * 14) * 0.9 : (d.broken !== undefined && t < d.broken ? 0 : Math.sin(t * 2.2) * 0.25);
    U.wings.forEach((w, j) => { w.rotation.z = (j ? -1 : 1) * flap; const att = d.fixAt === undefined || t >= d.fixAt || j === 0; w.visible = att || d.loose === undefined; if (!att && j === 1) { if (d.stick) { w.position.set(0.1, -0.62, 0.05); w.rotation.z = 1.4; } else { w.position.set(0.35, -0.05, 0.25); w.rotation.z = 0.2; } } else if (j === 1) w.position.set(0, 0, 0); }); }
  if (U.parts) U.parts.forEach((p, j) => { const ap = (d.build || [])[j] ?? -1, k = ap < 0 ? 1 : clamp((t - ap) / 0.4); p.visible = k > 0; p.userData.s0 = p.userData.s0 || p.scale.clone(); p.scale.copy(p.userData.s0).multiplyScalar(Math.max(0.001, backOut(k))); });
  if (U.flap) { const torn = d.torn !== undefined && t >= d.torn, fixed = d.fixAt !== undefined && t >= d.fixAt; U.flap.rotation.x = torn && !fixed ? -1.2 : 0; U.tape.visible = fixed; U.bow.visible = !torn || fixed; }
  if (U.wsets) { const big = d.swap !== undefined && t >= d.swap; U.wsets[0].visible = !big; U.wsets[1].visible = big; U.body.position.y = big ? 0.52 : 0.35;
    (big ? U.wsets[1] : U.wsets[0]).userData.wh.forEach(w => w.rotation.x = travelled / (big ? 0.26 : 0.12)); if (d.stuck && !big) { const k = keyAt(d.stuck, t, 0); U.body.rotation.z = Math.sin(t * 18) * 0.03 * k; U.body.position.y -= 0.1 * k; } }
  if (U.garland) { const G = U.garland, P = G.pts; const end = d.endKeys ? keyAt(d.endKeys.map(([tt, v]) => [tt, v[0]]), t) : P[1][0], endY = d.endKeys ? keyAt(d.endKeys.map(([tt, v]) => [tt, v[1]]), t) : P[1][1];
    const a = P[0], b = [end, endY, P[1][2]]; G.flags.forEach((f, j) => { const k = (j + 0.5) / G.flags.length, sag = 0.25 * Math.sin(Math.PI * k);
      f.position.set(lerp(a[0], b[0], k) - pos[0], lerp(a[1], b[1], k) - sag - 0.12 - pos[1], lerp(a[2], b[2], k) - pos[2]); f.rotation.y = 0; f.rotation.x = Math.sin(t * 2 + j) * 0.15; });
    const mid = [(a[0] + b[0]) / 2 - pos[0], (a[1] + b[1]) / 2 - 0.12 - pos[1], (a[2] + b[2]) / 2 - pos[2]], len = Math.hypot(b[0] - a[0], b[1] - a[1]);
    G.line.position.set(...mid); G.line.scale.set(1, len, 1); G.line.rotation.z = Math.atan2(b[1] - a[1], b[0] - a[0]) - Math.PI / 2; }
  if (U.glowMat) U.glowMat.emissiveIntensity = d.lit !== undefined && t >= d.lit ? 1.3 + Math.sin(t * 3 + pos[0]) * 0.15 : 0.15;
  if (U.easel) { const E = U.easel, strokes = E.draw.strokes || [], n = strokes.length, prog = keyAt(E.draw.keys || [[0, 0]], t, 0), q = Math.round(prog * 60);
    if (q !== E.last) { E.last = q; const g2 = E.cv.getContext('2d'); g2.fillStyle = '#ffffff'; g2.fillRect(0, 0, 256, 200); g2.lineCap = 'round'; g2.lineJoin = 'round';
      const shown = prog * n; strokes.forEach((st, j) => { const part = clamp(shown - j); if (part <= 0) return; g2.strokeStyle = st.color; g2.lineWidth = st.w || 9; g2.beginPath();
        const m = Math.max(2, Math.ceil(st.pts.length * part)); st.pts.slice(0, m).forEach((p, i2) => i2 ? g2.lineTo(p[0], p[1]) : g2.moveTo(p[0], p[1])); if (st.fill && part >= 1) { g2.closePath(); g2.fillStyle = st.fill; g2.fill(); } g2.stroke(); });
      E.t.needsUpdate = true; } }
  if (U.starMat && d.glowAt !== undefined) U.starMat.emissiveIntensity = t >= d.glowAt ? 0.35 + 0.1 * Math.sin(t * 4) : 0;
  if (U.flags && U.flagsT.length) U.flags.forEach((f, j) => { const ap = U.flagsT[j] ?? -1; const k = ap < 0 ? 1 : clamp((t - ap) / 0.35); f.visible = k > 0; f.scale.setScalar(Math.max(0.001, backOut(k))); });
  if (U.head && d.aim) { U.head.rotation.y = keyAt(d.aim, t, 0) * Math.PI / 180; }
  if (U.sparkle) { const t0 = d.at ?? 0, k = (t - t0) / (d.dur || 1.6); g.visible = k >= 0 && k <= 1; if (g.visible) U.sparkle.forEach((m, j) => { const a = j * 2.399, sp = 0.6 + (j % 5) * 0.18, r = sp * smooth(clamp(k * 1.4));
      m.position.set(Math.cos(a) * r, 0.4 + Math.sin(a * 1.7) * r * 0.6 + k * 0.3, Math.sin(a) * r * 0.4); m.rotation.z = t * 2 + j; m.scale.setScalar(Math.max(0.001, 1 - smooth(clamp((k - 0.6) / 0.4)))); }); }
}
