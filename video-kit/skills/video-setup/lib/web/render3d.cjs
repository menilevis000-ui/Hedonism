// מרנדר סצנת three.js לרצף PNG ב-stdout. עם --check: בונה את הסצנה ומהדר שיידרים בלי לרנדר פריים.
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const { chromium } = require('playwright');
const spec = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const check = process.argv.includes('--check');
const home = process.env.VIDEO_KIT_HOME || path.join(os.homedir(), '.cache', 'video-kit');
const roots = { web: __dirname, fonts: path.join(__dirname, '..', 'fonts'), three: path.join(home, 'node', 'node_modules', 'three'), opentype: path.join(home, 'node', 'node_modules', 'opentype.js') };
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.svg': 'image/svg+xml', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp', '.ttf': 'font/ttf' };
const files = spec.files || {};   // שם -> נתיב. רק קבצים אלה נגישים לדף

(async () => {
  if (!fs.existsSync(roots.three)) throw new Error('three.js חסר. יש להריץ את /video-setup');
  const srv = http.createServer((q, r) => {
    const [, root, ...rest] = decodeURIComponent(q.url.split('?')[0]).split('/');
    let p;
    if (root === 'files') p = files[rest.join('/')];
    else if (roots[root]) { p = path.join(roots[root], ...rest); if (!p.startsWith(roots[root] + path.sep)) p = null; }
    if (!p || !fs.existsSync(p)) { r.writeHead(404); return r.end(); }
    r.writeHead(200, { 'content-type': mime[path.extname(p).toLowerCase()] || 'application/octet-stream' });
    fs.createReadStream(p).pipe(r);
  });
  await new Promise(k => srv.listen(0, '127.0.0.1', k));
  const b = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  try {
    const pg = await b.newPage();
    const errs = [];
    pg.on('pageerror', e => errs.push(String(e)));
    pg.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
    await pg.addInitScript(s => { window.SPEC = s; }, spec);
    await pg.goto(`http://127.0.0.1:${srv.address().port}/web/scene.html`);
    await pg.waitForFunction('window.ready || window.failed', null, { timeout: 90000 }).catch(e => { throw new Error(errs.join('\n') || String(e)); });
    const bad = await pg.evaluate('window.failed');
    if (bad || errs.length) throw new Error(bad || errs.join('\n'));
    if (check) { console.log(JSON.stringify(await pg.evaluate('window.stats'))); return; }
    const n = Math.round(spec.duration * spec.fps);
    for (let i = 0; i < n; i++) {
      const s = await pg.evaluate(t => window.frame(t), i / spec.fps);
      if (!process.stdout.write(Buffer.from(s, 'base64'))) await new Promise(k => process.stdout.once('drain', k));
      if (i % spec.fps === 0) process.stderr.write(`3D ${i}/${n}\n`);
    }
    if (errs.length) throw new Error(errs.join('\n'));
  } finally { await b.close(); srv.close(); }
})().catch(e => { console.error(String(e.message || e)); process.exitCode = 1; });
