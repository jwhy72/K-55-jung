// usage: node render.mjs beats|full|loopcheck
// beats: one frame per beat (mid-beat) -> out/beats/b_XX.png
// full : 60fps x 4 subframes (180-degree shutter) -> out/sub/s_XXXXX.png
import { createRequire } from 'module';
const { chromium } = createRequire(import.meta.url)('playwright');
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const dir = path.dirname(fileURLToPath(import.meta.url));
const mode = process.argv[2] || 'beats';
const url = 'file://' + path.join(dir, 'index.html');
const FPS = 60, SUB = 4, T = 14;
const WORKERS = 4;

async function page(browser) {
  const p = await browser.newPage({ viewport: { width: 1440, height: 1440 }, deviceScaleFactor: 1 });
  const errs = [];
  p.on('pageerror', e => errs.push(String(e)));
  p.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') errs.push(m.text()); });
  await p.goto(url);
  await p.waitForFunction(() => window.READY === true, null, { timeout: 15000 }).catch(() => {});
  if (errs.length) console.error('page errors:', errs);
  return p;
}

const browser = await chromium.launch();
if (mode === 'beats') {
  const out = path.join(dir, 'out/beats');
  fs.mkdirSync(out, { recursive: true });
  const p = await page(browser);
  const ts = process.argv[3] ? process.argv[3].split(',').map(Number) : [...Array(28)].map((_, b) => b * 0.5 + 0.3);
  for (const [i, t] of ts.entries()) {
    await p.evaluate(t => seek(t), t);
    await p.screenshot({ path: path.join(out, `b_${String(i).padStart(2, '0')}.png`) });
  }
} else if (mode === 'loopcheck') {
  const p = await page(browser);
  const shots = [];
  for (const t of [0, 14, 1 / 60, 14 + 1 / 60]) {
    await p.evaluate(t => seek(t), t);
    shots.push(await p.screenshot());
  }
  console.log('seek(0)==seek(14):', shots[0].equals(shots[1]), ' seek(1/60)==seek(14+1/60):', shots[2].equals(shots[3]));
} else {
  const out = path.join(dir, 'out/sub');
  fs.mkdirSync(out, { recursive: true });
  const total = FPS * T * SUB;
  const jobs = [...Array(total).keys()];
  let done = 0;
  const t0 = Date.now();
  await Promise.all([...Array(WORKERS)].map(async (_, w) => {
    const p = await page(browser);
    for (let n = w; n < total; n += WORKERS) {
      const f = Math.floor(n / SUB), j = n % SUB;
      const t = f / FPS + (j - (SUB - 1) / 2) * (0.5 / FPS / SUB); // 180-degree shutter centred on frame
      await p.evaluate(t => seek(t), t);
      await p.screenshot({ path: path.join(out, `s_${String(n).padStart(5, '0')}.png`) });
      if (++done % 400 === 0) console.log(`${done}/${total}  ${((Date.now() - t0) / 1000).toFixed(0)}s`);
    }
  }));
}
await browser.close();
