// Render with Playwright.
//   node render.cjs beats  <html> <outdir>          one frame per beat (+ contact sheet input)
//   node render.cjs full   <html> <outdir> [fps=60] [sub=4] [workers=4]
//   node render.cjs check  <html> <outdir>          loop + statelessness checks
const { chromium } = require("playwright");
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");

const [mode, htmlPath, outDir, fpsArg, subArg, workersArg] = process.argv.slice(2);
const FPS = Number(fpsArg || 60), SUB = Number(subArg || 4), WORKERS = Number(workersArg || 4);
fs.mkdirSync(outDir, { recursive: true });
const url = pathToFileURL(path.resolve(htmlPath)).href;

async function openPage(browser) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1440 }, deviceScaleFactor: 1 });
  await page.goto(url);
  const fontOk = await page.evaluate(() => window.ready);
  if (!fontOk) throw new Error("Geist did not load");
  return page;
}
async function shot(page, t, file) {
  await page.evaluate(tt => window.seek(tt), t);
  await page.screenshot({ path: file, clip: { x: 0, y: 0, width: 1440, height: 1440 } });
}

(async () => {
const browser = await chromium.launch();
try {
  if (mode === "beats") {
    const page = await openPage(browser);
    const T = await page.evaluate(() => Array.from({ length: 28 }, (_, b) => window.T(b)));
    for (let b = 0; b < 28; b++) {
      // a hair after the beat so the beat's event has visibly started
      await shot(page, T[b] + 0.12, path.join(outDir, `beat_${String(b).padStart(2, "0")}.png`));
      await shot(page, T[b] + 0.30, path.join(outDir, `late_${String(b).padStart(2, "0")}.png`));
    }
    console.log("beat frames:", 28);
  } else if (mode === "check") {
    const page = await openPage(browser);
    const L = await page.evaluate(() => window.LOOP);
    await shot(page, 0, path.join(outDir, "t0.png"));
    await shot(page, L, path.join(outDir, "tL.png"));
    // statelessness: jump around, then re-seek the same time
    await shot(page, 6.3, path.join(outDir, "a_fresh.png"));
    for (const t of [11.1, 2.2, 13.9, 0.4, 8.8]) await page.evaluate(tt => window.seek(tt), t);
    await shot(page, 6.3, path.join(outDir, "a_after_jumps.png"));
    // velocity continuity across the seam: last frame vs first frame cursor/shape numbers
    const probe = await page.evaluate(L => {
      const read = t => { window.seek(t); const c = document.getElementById("cursor").style.transform; const s = document.getElementById("shape").style; return c + "|" + s.width + "|" + s.height + "|" + document.getElementById("cam").style.transform; };
      return { before: read(L - 1 / 60), wrapBefore: read(-1 / 60), atL: read(L), at0: read(0) };
    }, L);
    console.log(JSON.stringify(probe, null, 1));
  } else if (mode === "full") {
    const L = await (async () => { const p = await openPage(browser); const v = await p.evaluate(() => window.LOOP); await p.close(); return v; })();
    const nFrames = Math.round(L * FPS);
    const total = nFrames * SUB;
    const shutter = 0.5 / FPS;                       // 180-degree shutter
    const times = [];
    for (let f = 0; f < nFrames; f++)
      for (let j = 0; j < SUB; j++) times.push(f / FPS + ((j + 0.5) / SUB - 0.5) * shutter);
    const pages = await Promise.all(Array.from({ length: WORKERS }, () => openPage(browser)));
    let done = 0;
    const t0 = Date.now();
    await Promise.all(pages.map(async (page, w) => {
      for (let i = w; i < total; i += WORKERS) {
        await shot(page, times[i], path.join(outDir, `${String(i).padStart(6, "0")}.png`));
        if (++done % 240 === 0) console.log(`${done}/${total} subframes, ${((Date.now() - t0) / 1000).toFixed(0)}s`);
      }
    }));
    console.log(`rendered ${total} subframes (${nFrames} frames x ${SUB}) for loop ${L.toFixed(4)}s`);
  }
} finally {
  await browser.close();
}
})().catch(e => { console.error(e); process.exit(1); });
