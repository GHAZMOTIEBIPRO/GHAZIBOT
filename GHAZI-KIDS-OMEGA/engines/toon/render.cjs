// Render a blocky spec to a silent H.264 MP4: headless Chromium (software WebGL) draws each frame from t,
// JPEG frames are piped into ffmpeg. Deterministic; frames can be rendered in any order.
// node engines/blocky/render.cjs <spec.json> <out.mp4> [--scale 0.6667] [--fps 30] [--from s --to s] [--stills t1,t2 --stills-dir d]
const http = require('http'), fs = require('fs'), path = require('path'), { spawn } = require('child_process');
const { chromium } = require('playwright');

const args = process.argv.slice(2), opt = k => { const i = args.indexOf('--' + k); return i >= 0 ? args[i + 1] : undefined; };
const [specPath, outPath] = args;
const spec = JSON.parse(fs.readFileSync(specPath, 'utf8'));
const FPS = +(opt('fps') || spec.fps || 30), SCALE = +(opt('scale') || 0.6667);
const W = Math.round(1080 * SCALE / 2) * 2, H = Math.round(1920 * SCALE / 2) * 2;
const WEB = path.join(__dirname, '..');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json' };

(async () => {
  const srv = http.createServer((q, r) => {
    const f = path.join(WEB, decodeURIComponent(q.url.split('?')[0]));
    if (!f.startsWith(WEB) || !fs.existsSync(f)) { r.writeHead(404); return r.end(); }
    r.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(r);
  }).listen(0, '127.0.0.1');
  await new Promise(r => srv.once('listening', r));
  const port = srv.address().port;
  const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const page = await browser.newPage({ viewport: { width: 400, height: 400 } });
  const errors = []; page.on('pageerror', e => errors.push(String(e))); page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  await page.goto(`http://127.0.0.1:${port}/toon/web/scene.html`);
  await page.waitForFunction(() => window.SCENE);
  await page.evaluate(([s, w, h]) => window.SCENE.load(s, w, h), [spec, W, H]);
  const t0 = Date.now();
  const stills = opt('stills');
  if (args.includes('--bench')) {
    const r = await page.evaluate(() => { const S = window.SCENE, n = 20; let a = performance.now();
      for (let i = 0; i < n; i++) S.frame(2 + i / 30, 0.92); const full = (performance.now() - a) / n;
      a = performance.now(); for (let i = 0; i < n; i++) S.renderOnly(2 + i / 30); const ro = (performance.now() - a) / n;
      return { ms_frame_with_jpeg: +full.toFixed(1), ms_render_only: +ro.toFixed(1) }; });
    console.log(JSON.stringify(r));
  } else if (stills) {
    const dir = opt('stills-dir'); fs.mkdirSync(dir, { recursive: true });
    for (const t of stills.split(',').map(Number)) {
      const url = await page.evaluate(t => window.SCENE.frame(t, 0.9), t);
      fs.writeFileSync(path.join(dir, `t${t.toFixed(2).padStart(6, "0")}.jpg`), Buffer.from(url.split(',')[1], 'base64'));
      if (process.env.CAMDBG) console.error(t, JSON.stringify(await page.evaluate(() => window.SCENE.cam())));
    }
  } else {
    const from = +(opt('from') || 0), to = +(opt('to') || spec.duration), n = Math.round((to - from) * FPS);
    const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-c:v', 'mjpeg', '-framerate', String(FPS), '-i', '-',
      '-vf', 'scale=1080:1920:flags=lanczos,format=yuv420p', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21', '-r', String(FPS), outPath],
      { stdio: ['pipe', 'inherit', 'inherit'] });
    for (let i = 0; i < n; i++) {
      const url = await page.evaluate(t => window.SCENE.frame(t, 0.92), from + i / FPS);
      if (!ff.stdin.write(Buffer.from(url.split(',')[1], 'base64'))) await new Promise(r => ff.stdin.once('drain', r));
    }
    ff.stdin.end(); await new Promise((res, rej) => ff.on('close', c => c === 0 ? res() : rej(new Error('ffmpeg exit ' + c))));
  }
  const secs = (Date.now() - t0) / 1000;
  console.log(JSON.stringify({ ok: errors.length === 0, errors: errors.slice(0, 5), width: W, height: H, fps: FPS, render_seconds: +secs.toFixed(1) }));
  await browser.close(); srv.close();
})().catch(e => { console.error(String(e)); process.exit(1); });
