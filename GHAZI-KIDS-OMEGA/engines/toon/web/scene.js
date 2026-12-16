// GHAZI KIDS toon renderer: smooth stylised characters in Saudi-inspired worlds. Same spec contract as the blocky
// renderer (tracks, acts, shots, props, fx, sfx) so the factory, QC and packaging are shared.
// Deterministic: every frame is a pure function of (spec, t).
import * as THREE from '../../blocky/web/vendor/three.module.min.js';
import { build, setFace, TAU } from './chars.js';
import { buildEnv, envUpdate } from './envs.js';
import { makeProp, updProp } from './props.js';

const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const lerp = (a, b, k) => a + (b - a) * k;
const smooth = k => k * k * (3 - 2 * k);
const easeOut = k => 1 - (1 - k) ** 3;
const angLerp = (a, b, k) => { const d = ((b - a + Math.PI) % TAU + TAU) % TAU - Math.PI; return a + d * k; };
const hash = (n) => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };

export const S = { spec: null, actors: {}, props: [], colliders: [] };
window.SCENE = { load, frame, ready: false };

function load(spec, W, H) {
  S.spec = spec; S.W = W; S.H = H;
  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(1); renderer.setSize(W, H); document.body.appendChild(renderer.domElement);
  renderer.outputColorSpace = THREE.SRGBColorSpace; renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  S.renderer = renderer;
  const scene = new THREE.Scene(); S.scene = scene;
  S.camera = new THREE.PerspectiveCamera(40, W / H, 0.05, 400);
  const env = buildEnv(scene, spec.world || {}, THREE); S.env = env; S.colliders = env.colliders || [];
  renderer.toneMappingExposure = env.exposure ?? 1.0;
  for (const [id, def] of Object.entries(spec.actors || {})) { const a = build(def); a.id = id; scene.add(a.root); S.actors[id] = a; }
  S.props = (spec.props || []).map((def, i) => { const g = makeProp(def, i, THREE, S); g.userData.def = def; scene.add(g); return g; });
  // overlay canvas: only for the optional in-scene caption (never a logo or a call to action)
  S.ov = document.createElement('canvas'); S.ov.width = W; S.ov.height = H; S.og = S.ov.getContext('2d');
  window.SCENE.ready = true;
}

// ---------------------------------------------------------------- tracks
function P3(k) { return k.pos.length === 2 ? [k.pos[0], k.y ?? 0, k.pos[1]] : k.pos; }
export function trackAt(keys, t) {
  if (!keys || !keys.length) return null;
  if (t <= keys[0].t) return { p: P3(keys[0]), moving: false, i: 0, face: keys[0].face };
  for (let i = 0; i < keys.length - 1; i++) {
    const a = keys[i], b = keys[i + 1];
    if (t <= b.t) { const raw = (t - a.t) / Math.max(1e-6, b.t - a.t), e = b.ease === 'linear' ? raw : smooth(raw);
      const pa = P3(a), pb = P3(b), d = Math.hypot(pb[0] - pa[0], pb[2] - pa[2]);
      const v = d / Math.max(0.1, b.t - a.t) * (b.ease === 'linear' ? 1 : 6 * raw * (1 - raw));
      return { p: [lerp(pa[0], pb[0], e), lerp(pa[1], pb[1], e), lerp(pa[2], pb[2], e)], dir: d > 0.01 ? Math.atan2(pb[0] - pa[0], pb[2] - pa[2]) : null,
        moving: d > 0.01, speed: v, i, face: d > 0.01 ? b.face : (b.face ?? a.face), arrive: a.t, prevDir: lastDir(keys, i), run: b.run }; }
  }
  const last = keys[keys.length - 1]; return { p: P3(last), moving: false, i: keys.length - 1, face: last.face, arrive: last.t, prevDir: lastDir(keys, keys.length - 1) };
}
function lastDir(keys, i) { for (let j = i; j > 0; j--) { const a = P3(keys[j - 1]), b = P3(keys[j]); if (Math.hypot(b[0] - a[0], b[2] - a[2]) > 0.01) return Math.atan2(b[0] - a[0], b[2] - a[2]); } return null; }
export function distUpTo(keys, t) { let s = 0;
  for (let i = 0; keys && i < keys.length - 1; i++) { const a = P3(keys[i]), b = P3(keys[i + 1]), d = Math.hypot(b[0] - a[0], b[2] - a[2]), k = keys[i + 1].ease === 'linear';
    if (t >= keys[i + 1].t) s += d; else if (t > keys[i].t) { const r = (t - keys[i].t) / (keys[i + 1].t - keys[i].t); s += d * (k ? r : smooth(r)); break; } else break; }
  return s; }
function yawFor(id, t) {
  const a = S.actors[id], st = trackAt((S.spec.tracks || {})[id], t), def = a.def;
  let yaw = (def.face ?? 0) * Math.PI / 180;
  if (st && st.moving && st.dir !== null) { // turn into a new direction over ~0.3 s instead of snapping
    const into = clamp((t - st.arrive) / 0.3), from = st.prevDir ?? st.dir; yaw = angLerp(from, st.dir, smooth(into)); }
  else if (st && st.face !== undefined) { const f = st.face * Math.PI / 180, from = st.prevDir ?? f; yaw = angLerp(from, f, smooth(clamp((t - (st.arrive ?? -9)) / 0.45))); }
  else if (st && st.prevDir !== null && st.prevDir !== undefined) yaw = st.prevDir;
  return { yaw, st };
}

// ---------------------------------------------------------------- poses
const ZERO = () => ({ sL: [0, 0, 0.08], sR: [0, 0, -0.08], eL: -0.15, eR: -0.15, hL: 0, hR: 0, kL: 0, kR: 0, aL: 0, aR: 0,
  spX: 0, spY: 0, spZ: 0, hdX: 0, hdY: 0, hdZ: 0, y: 0, lean: 0 });
function blend(P, T, w) { if (w <= 0) return; for (const k in T) { if (Array.isArray(T[k])) for (let i = 0; i < 3; i++) P[k][i] = lerp(P[k][i], T[k][i], w); else P[k] = lerp(P[k], T[k], w); } }
function envW(k, dur, ramp = 0.18) { const r = Math.min(ramp / Math.max(dur, 0.01), 0.45); return smooth(clamp(k / r)) * smooth(clamp((1 - k) / r)); }
function armsTo(side, sx, sy, sz, e) { const o = {}; o['s' + side] = [sx, sy, sz]; o['e' + side] = e; return o; }

function actPose(d, k, t, act, a) { // target pose for one act at progress k (0..1); returns [pose, expr]
  const W = (x) => Math.sin(k * TAU * x);
  switch (d) {
    case 'wave': return [{ ...armsTo('R', -0.2, 0, -2.5 + W(3) * 0.35, -0.5), hdZ: 0.08 }, 'happy'];
    case 'wave2': return [{ ...armsTo('R', -0.2, 0, -2.5 + W(3) * 0.35, -0.5), ...armsTo('L', -0.2, 0, 2.5 - W(3) * 0.35, -0.5) }, 'joy'];
    case 'point': return [{ ...armsTo('R', -1.45, 0.25 * (act.side || 0), -0.1, -0.05), spY: -0.1, hdY: -0.1 }, act.expr || 'curious'];
    case 'pointUp': return [{ ...armsTo('R', -2.7, 0, -0.1, -0.05), hdX: -0.25 }, act.expr || 'curious'];
    case 'pick': case 'place': { const c = Math.sin(Math.PI * k); return [{ spX: 0.75 * c, hL: -0.55 * c, hR: -0.55 * c, kL: 0.9 * c, kR: 0.9 * c, aL: -0.35 * c, aR: -0.35 * c, y: -0.1 * c,
      sL: [-1.1 * c, 0, 0.15], sR: [-1.1 * c, 0, -0.15], eL: -0.2, eR: -0.2, hdX: -0.25 * c }, 'curious']; }
    case 'kneel': return [{ spX: 0.45, hL: -1.2, hR: -0.35, kL: 1.4, kR: 1.6, aL: -0.2, aR: 0.4, y: -0.2, sL: [-0.8, 0, 0.2], sR: [-0.8, 0, -0.2], eL: -0.6, eR: -0.6, hdX: 0.15 }, act.expr || 'curious'];
    case 'crouch': case 'hide': return [{ spX: 0.35, hL: -1.1, hR: -1.1, kL: 1.7, kR: 1.7, aL: -0.6, aR: -0.6, y: -0.2, sL: [-0.7, 0, 0.3], sR: [-0.7, 0, -0.3], eL: -1.4, eR: -1.4 }, d === 'hide' ? 'wink' : 'curious'];
    case 'carry': return [{ sL: [-0.95, 0.12, 0.05], sR: [-0.95, -0.12, -0.05], eL: -0.75, eR: -0.75, spX: -0.04 }, act.expr || 'happy'];
    case 'hold': return [{ sL: [-0.8, 0.25, 0.1], sR: [-0.8, -0.25, -0.1], eL: -0.95, eR: -0.95 }, act.expr || 'happy'];
    case 'holdR': return [{ ...armsTo('R', -1.0, 0, -0.1, -0.7) }, act.expr || 'happy'];
    case 'give': return [{ sL: [-1.35, 0.12, 0.05], sR: [-1.35, -0.12, -0.05], eL: -0.15, eR: -0.15, spX: 0.12 }, 'joy'];
    case 'push': return [{ sL: [-1.5, 0.1, 0], sR: [-1.5, -0.1, 0], eL: -0.1, eR: -0.1, spX: 0.25, hL: -0.3, kL: 0.3 }, 'determined'];
    case 'think': return [{ ...armsTo('R', -1.6, 0.35, -0.1, -2.2), ...armsTo('L', -0.5, 0.4, 0.2, -1.5), hdZ: 0.14, hdX: -0.08 }, 'think'];
    case 'clap': { const c = Math.abs(Math.sin(k * TAU * (act.n || 3))); return [{ sL: [-1.2, 0.5 * c + 0.1, 0], sR: [-1.2, -0.5 * c - 0.1, 0], eL: -0.5, eR: -0.5 }, 'joy']; }
    case 'cheer': case 'celebrate': { const b = Math.abs(Math.sin(k * TAU * 2)); return [{ sL: [-0.2, 0, 2.6], sR: [-0.2, 0, -2.6], eL: -0.3, eR: -0.3, y: 0.18 * b, kL: 0.3 * (1 - b), kR: 0.3 * (1 - b), hdX: -0.12 }, 'joy']; }
    case 'jump': { const pre = 0.22; if (k < pre) { const c = Math.sin(Math.PI * k / pre); return [{ y: -0.1 * c, kL: 0.8 * c, kR: 0.8 * c, hL: -0.4 * c, hR: -0.4 * c, aL: -0.4 * c, aR: -0.4 * c, sL: [0.5 * c, 0, 0.2], sR: [0.5 * c, 0, -0.2] }, 'determined']; }
      const k2 = (k - pre) / (1 - pre); return [{ y: (act.h ?? 0.35) * Math.sin(Math.PI * k2), sL: [-0.3, 0, 2.3], sR: [-0.3, 0, -2.3], kL: 0.4, kR: 0.4, hL: -0.3 }, 'joy']; }
    case 'laugh': { const b = Math.abs(Math.sin(k * TAU * 3)); return [{ y: 0.03 * b, spX: -0.12, hdX: -0.2, sL: [0.1, 0, 0.35], sR: [0.1, 0, -0.35], eL: -1.2, eR: -1.2 }, 'laugh']; }
    case 'surprised': { const j = Math.sin(Math.PI * clamp(k * 3)); return [{ y: 0.06 * j, spX: -0.12, sL: [-0.3, 0, 0.9], sR: [-0.3, 0, -0.9], eL: -0.9, eR: -0.9, hdX: -0.08 }, 'surprised']; }
    case 'worried': return [{ sL: [-1.4, 0.55, 0], sR: [-1.4, -0.55, 0], eL: -1.9, eR: -1.9, hdZ: W(1) * 0.06, spX: 0.05 }, 'worried'];
    case 'sad': return [{ hdX: 0.3, spX: 0.1, sL: [0, 0, 0.05], sR: [0, 0, -0.05] }, 'sad'];
    case 'nod': return [{ hdX: W(2) * 0.22 }, 'happy'];
    case 'shake': return [{ hdY: W(2.5) * 0.4 }, act.expr || 'worried'];
    case 'shrug': return [{ sL: [-0.2, 0, 0.6], sR: [-0.2, 0, -0.6], eL: -1.4, eR: -1.4, hdZ: 0.15 }, 'curious'];
    case 'proud': return [{ sL: [0.3, 0, 0.5], sR: [0.3, 0, -0.5], eL: -1.7, eR: -1.7, spX: -0.08, hdX: -0.12 }, 'proud'];
    case 'highfive': return [{ ...armsTo('R', -0.3, 0.3, -2.6, -0.1) }, 'joy'];
    case 'draw': return [{ ...armsTo('R', -1.25 + Math.sin(k * TAU * 4) * 0.15, Math.cos(k * TAU * 4) * 0.2, -0.1, -0.5), spX: 0.15, hdX: 0.15 }, 'curious'];
    case 'tap': return [{ ...armsTo('R', -1.1 + Math.abs(W(3)) * 0.25, 0, -0.1, -0.4), spX: 0.15, hdX: 0.15 }, 'curious'];
    case 'dance': { const b = W(act.beats || 4), c = Math.cos(k * TAU * (act.beats || 4)); return [{ spY: b * 0.3, spZ: c * 0.08, y: Math.abs(b) * 0.05, kL: Math.max(0, b) * 0.4, kR: Math.max(0, -b) * 0.4,
      sL: [-0.2, 0, 1.4 + b * 0.7], sR: [-0.2, 0, -1.4 + b * 0.7], eL: -0.6, eR: -0.6, hdZ: -c * 0.1 }, 'joy']; }
    case 'dance2': { const b = W(act.beats || 4); return [{ hL: b > 0 ? -0.5 * b : 0, kL: b > 0 ? 0.8 * b : 0, hR: b < 0 ? 0.5 * b : 0, kR: b < 0 ? -0.8 * b : 0, sL: [-1.4, 0, 0.3 - b * 0.3], sR: [-1.4, 0, -0.3 - b * 0.3], eL: -1.3, eR: -1.3, spY: b * 0.15 }, 'joy']; }
    case 'wrongmove': { const b = W(act.beats || 3); return [{ sL: [0, 0, 2.6], sR: [0, 0, 0.6], spZ: 0.3 * b, hdZ: -0.3 * b }, 'surprised']; }
    case 'spin': return [{ spY: TAU * easeOut(k) }, 'joy'];
    case 'tiptoe': return [{ y: 0.04, sL: [0.3, 0, 0.4], sR: [0.3, 0, -0.4], eL: -1.5, eR: -1.5, aL: 0.5, aR: 0.5 }, 'wink'];
    case 'peek': return [{ spZ: (act.side || 1) * 0.35 * Math.sin(Math.PI * k), spX: 0.15 }, 'curious'];
    case 'look': return [{}, act.expr || 'curious'];
    case 'expr': return [{}, act.expr];
    case 'stretch': return [{ sL: [-0.3, 0, 2.8], sR: [-0.3, 0, -2.8], spX: -0.15, y: 0.03 }, 'happy'];
    case 'sit': return [{ y: -0.32, hL: -1.5, hR: -1.5, kL: 1.5, kR: 1.5, sL: [-0.5, 0, 0.2], sR: [-0.5, 0, -0.2], eL: -0.9, eR: -0.9 }, act.expr || 'happy'];
    case 'sweep': return [{ sL: [-0.9 + W(2) * 0.4, 0.3, 0], sR: [-0.6 + W(2) * 0.4, -0.3, 0], eL: -0.4, eR: -0.4, spX: 0.25, spY: W(2) * 0.15 }, 'determined'];
    default: return [{}, null];
  }
}

function gazeTarget(id, a, t) {
  let tgt = null;
  for (const act of S.spec.acts || []) if (act.who === id && act.look !== undefined && t >= act.t && t <= act.t + (act.dur || 1)) tgt = act.look;
  if (tgt === null) for (const g of (S.spec.gaze || [])) if (g.who === id && t >= g.t0 && t < g.t1) tgt = g.at;
  if (tgt === 'cam') { const c = S.camera.position; return [c.x, c.y, c.z]; }
  if (typeof tgt === 'string' && S.actors[tgt]) { const o = S.actors[tgt]; return [o.root.position.x, o.root.position.y + o.height * 0.85 * o.root.scale.y, o.root.position.z]; }
  if (Array.isArray(tgt)) return tgt.length === 2 ? [tgt[0], 0.6, tgt[1]] : tgt;
  let best = null, bd = 4.5; // default: the nearest friend
  for (const [oid, o] of Object.entries(S.actors)) { if (oid === id) continue; const d = Math.hypot(o.root.position.x - a.root.position.x, o.root.position.z - a.root.position.z); if (d < bd) { bd = d; best = o; } }
  return best ? [best.root.position.x, best.root.position.y + best.height * 0.85 * best.root.scale.y, best.root.position.z] : null;
}

function updActor(id, a, t) {
  const sp = S.spec, keys = (sp.tracks || {})[id], def = a.def;
  const { yaw, st } = yawFor(id, t);
  const p = st ? st.p : [def.start?.[0] ?? 0, 0, def.start?.[1] ?? 0];
  const dist = keys ? distUpTo(keys, t) : 0, moving = st && st.moving;
  const speed = moving ? st.speed : 0, run = st && st.run;
  const amp = clamp(speed / (run ? 2.6 : 1.4)) * (moving ? 1 : 0);
  const P = ZERO(); let expr = def.expr || 'neutral';
  const seed = id.length * 1.7 + (def.seed || 0);
  if (a.kind === 'person') {
    const long = def.outfit === 'thobe' || def.outfit === 'abaya' || def.outfit === 'kaftan';
    const stride = (a.adult ? 0.75 : 0.5) * (run ? 1.3 : 1), ph = dist / stride * Math.PI;
    const sw = (long ? 0.42 : 0.55) * amp * (run ? 1.25 : 1);
    P.hL = Math.sin(ph) * sw; P.hR = -Math.sin(ph) * sw;
    P.kL = Math.max(0, Math.sin(ph + 1.3)) * 0.75 * amp; P.kR = Math.max(0, Math.sin(ph + 1.3 + Math.PI)) * 0.75 * amp;
    P.aL = -Math.max(0, Math.sin(ph + 0.6)) * 0.3 * amp; P.aR = -Math.max(0, Math.sin(ph + 0.6 + Math.PI)) * 0.3 * amp;
    P.sL = [-Math.sin(ph) * 0.5 * amp, 0, 0.1]; P.sR = [Math.sin(ph) * 0.5 * amp, 0, -0.1];
    P.eL = -0.25 - 0.3 * amp * (run ? 1.6 : 1); P.eR = P.eL;
    P.y = Math.abs(Math.cos(ph)) * 0.025 * amp; P.spY = Math.sin(ph) * 0.07 * amp; P.spX = (run ? 0.14 : 0.04) * amp;
    // idle life: breathing, weight shift, small head drift
    const idle = 1 - amp;
    P.spZ += Math.sin(t * 0.8 + seed) * 0.02 * idle; P.hdZ += Math.sin(t * 0.6 + seed * 2) * 0.03 * idle; P.hdY += Math.sin(t * 0.45 + seed) * 0.05 * idle;
    P.sL[2] += Math.sin(t * 1.9 + seed) * 0.02 * idle; P.sR[2] -= Math.sin(t * 1.9 + seed) * 0.02 * idle;
  }
  // acts, blended in and out
  let lookYaw = null;
  for (const act of sp.acts || []) {
    if (act.who !== id) continue; const dur = act.dur || 0.9, k = (t - act.t) / dur; if (k < 0 || k > 1) continue;
    const [T, e] = actPose(act.do, k, t, act, a); blend(P, T, envW(k, dur, act.ramp ?? 0.2)); if (e && k > 0.04 && k < 0.97) expr = e;
    if (act.do === 'look' && act.face !== undefined) lookYaw = act.face * Math.PI / 180;
  }
  for (const e of sp.exprs || []) if (e.who === id && t >= e.t0 && t < e.t1) expr = e.expr;
  // breathing scale + squash
  let finalYaw = lookYaw !== null ? angLerp(yaw, lookYaw, 1) : yaw;
  a.root.position.set(p[0], p[1] + (def.lift || 0), p[2]); a.root.rotation.y = finalYaw;
  if (def.scaleKeys) { let v = def.scaleKeys[0][1]; const K = def.scaleKeys; for (let i = 0; i < K.length - 1; i++) if (t >= K[i][0]) v = t >= K[i + 1][0] ? K[i + 1][1] : lerp(K[i][1], K[i + 1][1], smooth(clamp((t - K[i][0]) / (K[i + 1][0] - K[i][0])))); a.root.scale.setScalar(Math.max(0.001, v) * (def.scale || 1)); }
  else a.root.scale.setScalar(def.scale || 1);
  if (def.hidden) a.root.visible = !def.hidden.some(([t0, t1]) => t >= t0 && t < t1);
  const blink = (() => { const per = 2.6 + hash(seed) * 1.6, ph = (t + hash(seed + 1) * 3) % per; return ph < 0.14 ? Math.sin(Math.PI * ph / 0.14) : 0; })();
  // gaze: head turns toward the target (clamped), eyes do the rest
  const gt = gazeTarget(id, a, t); let gaze = [0, 0];
  if (gt && a.kind !== 'fish') {
    const dx = gt[0] - p[0], dz = gt[2] - p[2]; let rel = Math.atan2(dx, dz) - finalYaw; rel = Math.atan2(Math.sin(rel), Math.cos(rel));
    const hy = clamp(rel, -0.75, 0.75), dy = gt[1] - (p[1] + a.height * 0.85), pitch = clamp(-Math.atan2(dy, Math.hypot(dx, dz)), -0.35, 0.35);
    P.hdY += hy * 0.7; P.hdX += pitch * 0.6; gaze = [clamp((rel - hy * 0.7) * 0.03, -0.016, 0.016), clamp(-pitch * 0.03, -0.012, 0.012)];
  }
  if (a.kind === 'person') applyPerson(a, P, t);
  else if (a.kind === 'camel') { const ph = dist / 0.9 * Math.PI; a.legs4.forEach((l, i) => { const o = (i === 0 || i === 3) ? 0 : Math.PI; l.hip.rotation.x = Math.sin(ph + o) * 0.4 * amp; l.knee.rotation.x = Math.max(0, Math.sin(ph + o + 1.2)) * 0.6 * amp; });
    a.body.position.y = 0.95 + Math.abs(Math.cos(ph)) * 0.03 * amp + P.y; a.neck.rotation.x = 0.6 + Math.sin(ph) * 0.06 * amp - P.hdX * 0.5 + Math.sin(t * 0.7) * 0.03;
    a.head.rotation.y = P.hdY; a.tail.rotation.z = Math.sin(t * 2.3) * 0.25; a.body.rotation.y = P.spY; }
  else if (a.kind === 'bird') { const fl = def.flyKeys ? 1 : 0; const flap = (moving || (P.y > 0.05 && !def.perch)) ? Math.sin(t * 22) : Math.sin(t * 2) * 0.08;
    a.wings.forEach((w, i) => w.rotation.z = (i ? -1 : 1) * (0.1 + Math.max(0, flap) * 1.1)); a.head.rotation.y = P.hdY; a.head.rotation.x = P.hdX + (moving ? 0 : Math.max(0, Math.sin(t * 3.1 + seed)) * 0.25 * (hash(Math.floor(t)) > 0.5 ? 1 : 0));
    a.crest.rotation.x = Math.sin(t * 1.3) * 0.1 - (expr === 'surprised' || expr === 'joy' ? 0.5 : 0); a.body.position.y = 0.22 + P.y + (moving && !fl ? Math.abs(Math.sin(dist * 9)) * 0.06 : 0); }
  else if (a.kind === 'robot') { a.power = !(def.offUntil !== undefined && t < def.offUntil);
    const slump = a.power ? 0 : 0.35, wake = def.offUntil !== undefined ? clamp((t - def.offUntil) / 0.6) : 1;
    a.torso.rotation.x = slump * (1 - wake) + P.spX * 0.5; a.head.rotation.set(P.hdX + slump * 0.6 * (1 - wake), P.hdY, P.hdZ + P.spZ);
    a.wheel.rotation.x = dist * 6; a.torso.rotation.z = P.spZ * 0.6; a.torso.rotation.y = P.spY; a.torso.position.y = 0.12 + P.y + (a.power ? Math.sin(t * 3) * 0.008 : 0);
    a.arms.forEach((r, i) => { const s = i ? P.sR : P.sL; r.sh.rotation.set(s[0], s[1], s[2] + (a.power ? 0 : (i ? 0.2 : -0.2))); r.el.rotation.x = i ? P.eR : P.eL; });
    a.bulb.scale.setScalar(0.035 * (a.power ? 1 + Math.sin(t * 5) * 0.1 : 0.7)); }
  else if (a.kind === 'fish') { const ph = t * 7 + seed; a.tail.rotation.y = Math.sin(ph) * 0.5; a.body.rotation.y = Math.sin(ph) * 0.08; a.body.position.y = Math.sin(t * 1.5 + seed) * 0.04; }
  setFace(a, expr, t, blink, gaze);
}

function applyPerson(a, P, t) {
  a.body.position.y = P.y; a.body.rotation.set(0, 0, 0);
  a.legs[0].hip.rotation.set(P.hL, 0, 0.02); a.legs[1].hip.rotation.set(P.hR, 0, -0.02);
  a.legs[0].knee.rotation.x = P.kL; a.legs[1].knee.rotation.x = P.kR;
  a.legs[0].ankle.rotation.x = P.aL - P.hL * 0.3 - P.kL * 0.5; a.legs[1].ankle.rotation.x = P.aR - P.hR * 0.3 - P.kR * 0.5;
  a.torso.rotation.set(P.spX, P.spY, P.spZ);
  // keep the long garment roughly vertical while the torso leans, and let it swing a little with the legs
  a.skirt.rotation.set(-P.spX * 0.7 + (P.hL + P.hR) * 0.15, -P.spY * 0.5, (P.hL - P.hR) * 0.02);
  // crouching: lower the hips so feet stay on the ground
  const drop = a.legLen * (1 - Math.cos(Math.max(Math.abs(P.hL), Math.abs(P.hR)) * 0.5 + 0) ) * 0 + 0;
  a.hips.position.y = (a.adult ? 0.82 : 0.52) + drop;
  const [L, R] = a.arms;
  L.sh.rotation.set(P.sL[0], P.sL[1], P.sL[2]); R.sh.rotation.set(P.sR[0], P.sR[1], P.sR[2]);
  L.el.rotation.x = P.eL; R.el.rotation.x = P.eR;
  a.head.rotation.set(P.hdX, P.hdY, P.hdZ);
  const br = 1 + Math.sin(t * 2.0 + a.id.length) * 0.012; a.torso.scale.set(1, br, 1);
}

// ---------------------------------------------------------------- camera (framing kept from the blocky engine, simplified)
const V3 = (x, y, z) => new THREE.Vector3(x, y, z);
function fitFrame(from, look, fov, keep) {
  const f = V3(look[0] - from[0], look[1] - from[1], look[2] - from[2]), d = f.length(); f.normalize();
  const r = V3(0, 0, 0).crossVectors(f, V3(0, 1, 0)).normalize(), u = V3(0, 0, 0).crossVectors(r, f);
  const tv = Math.tan(fov * Math.PI / 360) * 0.8, th = tv * S.W / S.H;
  let need = d;
  for (const [id, a] of Object.entries(S.actors)) {
    if (keep && !keep.includes(id)) continue;
    const s = a.root.scale.x, p = a.root.position; if (s < 0.15 || !a.root.visible) continue;
    const w = keep ? 1 : clamp((6 - Math.hypot(p.x - look[0], p.z - look[2])) / 2) * clamp((s - 0.15) / 0.5);
    if (w <= 0) continue;
    const hh = a.height * s, q = V3(p.x - look[0], p.y + hh / 2 - look[1], p.z - look[2]);
    const req = Math.max((Math.abs(q.dot(r)) + 0.4 * s) / th, (Math.abs(q.dot(u)) + hh / 2 + 0.08) / tv) - q.dot(f);
    if (req > d) need = Math.max(need, d + w * (req - d));
  }
  need = Math.min(need, d * 2.4);
  return [look[0] - f.x * need, look[1] - f.y * need, look[2] - f.z * need];
}
// Occlusion: once per shot (positions at t0+0.4, so the choice never flickers) orbit the camera around its look point
// until no character that is not the subject stands between the lens and the subject.
const YAWC = new Map();
function clearYaw(sh, from, look) {
  if (YAWC.has(sh)) return YAWC.get(sh);
  const tk = sh.t0 + 0.4, subj = new Set([].concat(sh.rel || [], Array.isArray(sh.fit) ? sh.fit : [], sh.subject || []));
  const P = Object.entries(S.actors).filter(([id]) => !subj.has(id)).map(([id, a]) => { const st = trackAt((S.spec.tracks || {})[id], tk);
    const p = st ? st.p : [a.root.position.x, 0, a.root.position.z]; return [p[0], p[2], (a.height || 1) * (a.def.scale || 1)]; })
    .filter(([x, z]) => Math.hypot(x - look[0], z - look[2]) > 0.6).map(([x, z, h]) => [x, z, h, 0.6]);
  const TALL = { table: d => (d.h || 0.55) + 0.1, sadu: () => 1.85, stall: () => 0.9, easel: () => 1.5, bridge: () => 0.7, birdhouse: () => 1.6, slide: () => 1.4,
    cardbox: d => d.h || 0.6, palm: () => 3, tree: () => 2.5, bush: () => 0.7, bench: () => 0.5, rock: () => 1.5, barrel: () => 0.8 };
  for (const g of S.props) { const d = g.userData.def; if (!TALL[d.kind] || !d.pos || (d.appear ?? 0) > tk) continue;
    const r = d.kind === 'sadu' ? 0.2 : Math.min(d.w || 0.6, d.d || 0.6) / 2 + 0.15, x = d.pos[0], z = d.pos.length === 2 ? d.pos[1] : d.pos[2];
    if (Math.hypot(x - look[0], z - look[2]) > 0.5) P.push([x, z, TALL[d.kind](d), r + 0.25]); }
  // the camera's own subjects aside, tall props (tables, looms) also block: approximate with their footprint
  const blocked = (o, lift = 0) => { const dx = from[0] - look[0], dz = from[2] - look[2], c = Math.cos(o), s = Math.sin(o);
    const fx = look[0] + dx * c + dz * s, fz = look[2] - dx * s + dz * c; if (fz - look[2] < 0.2) return true;
    for (const [x, z, h, rad] of P) { const vx = fx - look[0], vz = fz - look[2], L2 = vx * vx + vz * vz || 1, u = ((x - look[0]) * vx + (z - look[2]) * vz) / L2;
      if (u < 0.05 || u > 0.97) continue; const px = look[0] + vx * u, pz = look[2] + vz * u, yLine = look[1] + (from[1] + lift - look[1]) * u;
      if (Math.hypot(x - px, z - pz) < rad && yLine < h + 0.12) return true; } return false; };
  let best = [0, 0.75]; outer: for (const lift of [0, 0.45]) for (const deg of [0, 15, -15, 30, -30, 45, -45, 60, -60]) { if (!blocked(deg * Math.PI / 180, lift)) { best = [deg * Math.PI / 180, lift]; break outer; } }
  YAWC.set(sh, best); return best;
}
function updCamera(t) {
  const shots = S.spec.shots; let sh = shots[shots.length - 1];
  for (const s of shots) if (t >= s.t0 && t < s.t1) { sh = s; break; }
  const k = sh.ease === 'linear' ? clamp((t - sh.t0) / Math.max(0.01, sh.t1 - sh.t0)) : smooth(clamp((t - sh.t0) / Math.max(0.01, sh.t1 - sh.t0)));
  const v = (a, b) => b ? [lerp(a[0], b[0], k), lerp(a[1], b[1], k), lerp(a[2], b[2], k)] : a;
  let from = sh.from && v(sh.from, sh.to), look = sh.look && v(sh.look, sh.lookTo);
  if (!from || !look) { const ps = Object.values(S.actors).filter(a => a.root.visible).map(a => a.root.position);
    const cx = ps.length ? ps.reduce((s, p) => s + p.x, 0) / ps.length : 0, cz = ps.length ? ps.reduce((s, p) => s + p.z, 0) / ps.length : 0;
    look = look || [cx, 0.68, cz]; from = from || [cx + 0.35, 0.92, cz + 2.9]; }
  if (sh.rel) { // camera placed from where the actor(s) face, fixed for the shot, following their position
    const ids = [].concat(sh.rel).filter(i => S.actors[i]), tk = sh.t0 + 0.4;
    if (ids.length) {
      const now = ids.map(i => S.actors[i].root.position), cx = now.reduce((s, p) => s + p.x, 0) / now.length, cz = now.reduce((s, p) => s + p.z, 0) / now.length;
      let dir;
      const fy = ids.map(i => yawFor(i, tk).yaw), fx = fy.reduce((s, y) => s + Math.sin(y), 0), fz = fy.reduce((s, y) => s + Math.cos(y), 0);
      if (ids.length >= 2) { const p0 = trackAt((S.spec.tracks || {})[ids[0]], tk), p1 = trackAt((S.spec.tracks || {})[ids[1]], tk);
        const a = p0 ? p0.p : [now[0].x, 0, now[0].z], b = p1 ? p1.p : [now[1].x, 0, now[1].z]; let nx = -(b[2] - a[2]), nz = b[0] - a[0]; const l = Math.hypot(nx, nz) || 1; nx /= l; nz /= l;
        if (nz < -0.05 || (Math.abs(nz) <= 0.05 && nx * fx < 0)) { nx = -nx; nz = -nz; } dir = Math.atan2(nx, nz); }
      else dir = Math.atan2(fx, fz);
      dir += (sh.ang || 0) * Math.PI / 180;
      dir = Math.atan2(Math.sin(dir), Math.cos(dir)); // sets are built with the backdrop at -z: the camera stays in front
      const maxA = (sh.maxAng ?? 72) * Math.PI / 180; if (Math.abs(dir) > maxA) dir = (dir > 0 || (dir === Math.PI && (sh.ang || 0) >= 0) ? 1 : -1) * maxA;
      const dist = sh.dist || 2.2, lh = sh.lookH ?? 0.72;
      from = [cx + Math.sin(dir) * dist, sh.h ?? 0.95, cz + Math.cos(dir) * dist]; look = [cx, lh, cz]; } }
  if (sh.follow) { const ids = [].concat(sh.follow), pts = ids.map(i => S.actors[i]?.root.position).filter(Boolean);
    if (pts.length) { const cx = pts.reduce((s, p) => s + p.x, 0) / pts.length, cz = pts.reduce((s, p) => s + p.z, 0) / pts.length, o = sh.offset || [0, 1.6, 4.5], lo = sh.lookOff || [0, 0.8, 0];
      from = [cx + o[0], o[1], cz + o[2]]; look = [cx + lo[0], lo[1], cz + lo[2]]; } }
  if (sh.avoid !== false && !sh.follow) { const [o, lift] = clearYaw(sh, from, look); if (o || lift) { const dx = from[0] - look[0], dz = from[2] - look[2], c = Math.cos(o), s = Math.sin(o);
    from = [look[0] + dx * c + dz * s, from[1] + lift, look[2] - dx * s + dz * c]; } }
  const fov = (sh.fov || 50) * (1 - (sh.push || 0) * k);
  if (sh.fit) from = fitFrame(from, look, fov, sh.fit === true ? null : [].concat(sh.fit));
  { // guard: never inside or grazing a character; back the camera off along its view line (and lift it a little)
    const minD = sh.minD ?? 0.95; for (let it = 0; it < 3; it++) { let worst = 0;
      for (const a of Object.values(S.actors)) { if (!a.root.visible) continue; const p = a.root.position, hh = (a.height || 1) * a.root.scale.y;
        const cy = Math.min(Math.max(from[1], p.y + 0.2), p.y + hh), d = Math.hypot(from[0] - p.x, from[1] - cy, from[2] - p.z); if (d < minD) worst = Math.max(worst, minD - d); }
      if (worst <= 0) break; const vx = from[0] - look[0], vy = from[1] - look[1], vz = from[2] - look[2], l = Math.hypot(vx, vy, vz) || 1;
      from = [from[0] + vx / l * (worst + 0.05), from[1] + vy / l * (worst + 0.05) + 0.08, from[2] + vz / l * (worst + 0.05)]; } }
  if (!sh.still) from = [from[0] + Math.sin(t * 0.61) * 0.03, from[1] + Math.sin(t * 0.47 + 1) * 0.02, from[2] + Math.sin(t * 0.33 + 2) * 0.02];
  S.camera.fov = fov; S.camera.updateProjectionMatrix();
  S.camera.position.set(from[0], from[1], from[2]); S.camera.lookAt(look[0], look[1], look[2]);
  if (S.env.sun) { S.env.sun.position.set(look[0] + S.env.sunDir[0], S.env.sunDir[1], look[2] + S.env.sunDir[2]); S.env.sun.target.position.set(look[0], 0, look[2]); S.env.sun.target.updateMatrixWorld(); }
}

function caption(t) {
  const g = S.og, W = S.W, H = S.H; g.clearRect(0, 0, W, H);
  for (const c of S.spec.captions || []) { if (t < c.t0 || t > c.t1) continue;
    const a = Math.min(1, (t - c.t0) / 0.3, (c.t1 - t) / 0.3); g.globalAlpha = a;
    const fs = Math.round(W * (c.size || 0.075)); g.font = `700 ${fs}px "Noto Kufi Arabic"`; g.textAlign = 'center'; g.direction = 'rtl';
    const y = H * (c.y ?? 0.2), w = g.measureText(c.text).width + fs;
    g.fillStyle = 'rgba(255,255,255,0.88)'; g.beginPath(); g.roundRect(W / 2 - w / 2, y - fs * 1.05, w, fs * 1.5, fs * 0.5); g.fill();
    g.fillStyle = c.color || '#1f3b4d'; g.fillText(c.text, W / 2, y); g.globalAlpha = 1; }
}

function renderOnly(t) {
  for (const [id, a] of Object.entries(S.actors)) updActor(id, a, t);
  S.scene.updateMatrixWorld(true);
  for (const g of S.props) updProp(g, t, S);
  envUpdate(S.env, t, S);
  updCamera(t);
  S.renderer.render(S.scene, S.camera);
}
function frame(t, q = 0.92) {
  renderOnly(t);
  if (!(S.spec.captions || []).length) return S.renderer.domElement.toDataURL('image/jpeg', q);
  caption(t); const g = document.createElement('canvas'); g.width = S.W; g.height = S.H; const c = g.getContext('2d');
  c.drawImage(S.renderer.domElement, 0, 0); c.drawImage(S.ov, 0, 0); return g.toDataURL('image/jpeg', q);
}
window.SCENE.renderOnly = renderOnly;
window.SCENE.cam = () => ({ yaw: [...YAWC.values()], cam: S.camera.position.toArray().map(v => +v.toFixed(2)), actors: Object.fromEntries(Object.entries(S.actors).map(([k, a]) => [k, a.root.position.toArray().map(v => +v.toFixed(2))])) });
