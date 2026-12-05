// E2E: every dashboard section renders without a JS error; screenshots key pages.
// Usage: node tests/e2e_dashboard.cjs http://127.0.0.1:8080 <outdir>
const { chromium } = require('playwright');
const base = process.argv[2] || 'http://127.0.0.1:8080';
const out = process.argv[3] || '.';
const sections = ['overview','trends','ideas','characters','stories','animation','editor','audio','scenes','queue',
  'approvals','schedule','analytics','money','qc','safety','licenses','errors','agents','settings'];
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  let failed = 0;
  for (const s of sections) {
    await page.goto(`${base}/#${s}`);
    await page.waitForTimeout(400);
    await page.waitForLoadState('networkidle');
    const h2 = await page.locator('main h2').first().textContent().catch(() => null);
    const ok = !!h2 && !(await page.locator('main .pill.bad').filter({ hasText: 'Error' }).count());
    if (!ok) failed++;
    console.log(`${ok ? 'PASS' : 'FAIL'} ${s}: ${h2}`);
    if (['overview','approvals','characters','qc'].includes(s)) await page.screenshot({ path: `${out}/dash_${s}.png`, fullPage: false });
  }
  const mobile = await browser.newPage({ viewport: { width: 390, height: 844 } });
  await mobile.goto(`${base}/#approvals`); await mobile.waitForTimeout(800);
  await mobile.screenshot({ path: `${out}/dash_mobile_approvals.png` });
  const jsErrors = errors.slice();  // checked before the deliberate 403 probe below
  // a write without the admin token must be refused
  const r = await page.evaluate(async () => (await fetch('/api/control', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({action:'PAUSE'})})).status);
  console.log(`${r === 401 || r === 403 ? 'PASS' : 'FAIL'} unauthenticated control write refused (${r})`);
  if (!(r === 401 || r === 403)) failed++;
  console.log(jsErrors.length ? 'JS errors: ' + jsErrors.join(' | ') : 'no JS errors');
  await browser.close();
  process.exit(failed || jsErrors.length ? 1 : 0);
})();
