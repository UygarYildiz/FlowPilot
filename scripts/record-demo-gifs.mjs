// FlowPilot README demo GIF'lerini kaydeder (docs/images/demo-*.gif).
//
// Kullanım (Playwright projeye bağımlılık olarak eklenmez; geçici bir klasörde kurun):
//   1. Ayrı demo veritabanını hazırlayın (flowpilot_demo_gif: alembic upgrade head + flowpilot demo reset --yes)
//      ve .claude/launch.json'daki "app-demo" yapılandırmasını :8020'de başlatın.
//   2. mkdir tmp && cd tmp && npm init -y && npm i playwright && npx playwright install chromium
//   3. node <depo>/scripts/record-demo-gifs.mjs [routing|review|approval]   -> ./videos/*.webm + *.json
//   4. Her sahne için GIF (start/end ./videos/<ad>.json'dan):
//      ffmpeg -ss <start-0.2> -to <end> -i videos/<ad>.webm -vf "fps=10,scale=900:-1:flags=lanczos,
//        mpdecimate=hi=512:lo=256:frac=0.5,split[a][b];[a]palettegen=max_colors=96:stats_mode=diff[p];
//        [b][p]paletteuse=dither=none:diff_mode=rectangle" -fps_mode vfr -loop 0 -final_delay 400 demo-<ad>.gif
// Her sahneden önce demo verisi sıfırlanır (POST /api/demo/reset).
// Records three FlowPilot demo flows as WebM videos (one per scene).
// Usage: node record.mjs [sceneName]
import { chromium } from 'playwright';
import fs from 'node:fs';
import path from 'node:path';

const BASE = 'http://localhost:8020';
const OUT = path.resolve('videos');
const W = 1440, H = 900;
const ADMIN = { email: 'yonetici@atlas-endustri.example', password: 'flowpilot-demo' };
fs.mkdirSync(OUT, { recursive: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// Visible cursor so viewers can follow clicks in the GIF.
const CURSOR_JS = `
(() => {
  if (window.__fpCursor) return; window.__fpCursor = true;
  const add = () => {
    const c = document.createElement('div');
    c.id = '__fp_cursor';
    Object.assign(c.style, {position:'fixed',left:'-100px',top:'-100px',width:'22px',height:'22px',
      marginLeft:'-11px',marginTop:'-11px',borderRadius:'50%',background:'rgba(37,99,235,0.35)',
      border:'2px solid rgba(37,99,235,0.9)',zIndex:2147483647,pointerEvents:'none',
      transition:'transform 120ms ease'});
    document.body.appendChild(c);
    document.addEventListener('mousemove', e => { c.style.left = e.clientX+'px'; c.style.top = e.clientY+'px'; }, true);
    document.addEventListener('mousedown', () => { c.style.transform = 'scale(0.6)'; }, true);
    document.addEventListener('mouseup', () => { c.style.transform = 'scale(1)'; }, true);
  };
  if (document.body) add(); else document.addEventListener('DOMContentLoaded', add);
})();`;

let mouse = { x: W / 2, y: H / 2 };
async function moveTo(page, locator, { pause = 350 } = {}) {
  await locator.scrollIntoViewIfNeeded();
  const b = await locator.boundingBox();
  if (!b) throw new Error('no bounding box');
  const x = b.x + b.width / 2, y = b.y + b.height / 2;
  await page.mouse.move(x, y, { steps: 25 });
  mouse = { x, y };
  await sleep(pause);
}
async function click(page, locator, opts) {
  await moveTo(page, locator, opts);
  await page.mouse.down(); await sleep(90); await page.mouse.up();
}
async function typeSlow(page, text) { await page.keyboard.type(text, { delay: 55 }); }
async function smoothScroll(page, dy, steps = 18) {
  for (let i = 0; i < steps; i++) { await page.mouse.wheel(0, dy / steps); await sleep(25); }
  await sleep(300);
}

async function resetDemo(request) {
  const r1 = await request.post(`${BASE}/api/auth/login`, { data: ADMIN });
  if (!r1.ok()) throw new Error('login failed ' + r1.status());
  const r2 = await request.post(`${BASE}/api/demo/reset`);
  if (!r2.ok()) throw new Error('reset failed ' + r2.status() + ' ' + await r2.text());
}

async function runScene(browser, name, fn) {
  const ctx = await browser.newContext({
    viewport: { width: W, height: H },
    deviceScaleFactor: 1,
    locale: 'tr-TR',
    recordVideo: { dir: OUT, size: { width: W, height: H } },
  });
  await ctx.addInitScript(CURSOR_JS);
  await resetDemo(ctx.request); // also leaves the admin session cookie in this context
  const page = await ctx.newPage();
  const t0 = Date.now();
  const marks = {};
  const mark = (k) => { marks[k] = (Date.now() - t0) / 1000; };
  await fn(page, mark);
  await sleep(1500);
  mark('end');
  const video = page.video();
  await ctx.close();
  const src = await video.path();
  const dst = path.join(OUT, `${name}.webm`);
  fs.renameSync(src, dst);
  fs.writeFileSync(path.join(OUT, `${name}.json`), JSON.stringify(marks));
  console.log(name, marks);
}

const scenes = {
  // 1) A complaint touching two departments is routed to both, with confidence and reasoning.
  async routing(page, mark) {
    await page.goto(BASE + '/');
    await page.getByText('SO-2026-0431: eksik teslimat ve hatalı fatura').first().waitFor();
    await page.mouse.move(W * 0.55, H * 0.35);
    await sleep(400);
    mark('start');
    await sleep(1200);
    await click(page, page.getByText('SO-2026-0431: eksik teslimat ve hatalı fatura').first());
    await page.getByRole('heading', { name: 'Yönlendirme kararı' }).waitFor();
    await sleep(1800);
    await moveTo(page, page.getByRole('heading', { name: 'Yönlendirme kararı' }), { pause: 900 });
    await moveTo(page, page.getByText('Karar gerekçesi').first(), { pause: 2500 });
  },

  // 2) The AI is unsure -> the email waits in the review queue; an admin closes it as irrelevant.
  async review(page, mark) {
    await page.goto(BASE + '/');
    await page.getByRole('link', { name: /İnceleme bekleyenler/ }).waitFor();
    await page.mouse.move(W * 0.5, H * 0.4);
    await sleep(400);
    mark('start');
    await sleep(800);
    await click(page, page.getByRole('link', { name: /İnceleme bekleyenler/ }));
    await page.getByText('Sanayi Fuarı 2027 katılımcı kayıtları açıldı').first().waitFor();
    await sleep(1400);
    await click(page, page.getByText('Sanayi Fuarı 2027 katılımcı kayıtları açıldı').first());
    await page.getByRole('heading', { name: 'Yönlendirme kararı' }).waitFor();
    await sleep(1200);
    await moveTo(page, page.getByText('Yapay zekâ bu e-postayı herhangi bir departmanla eşleştiremedi.'), { pause: 2000 });
    await click(page, page.getByRole('button', { name: 'İlgisiz olarak kapat' }).first());
    const reason = page.getByRole('textbox').last();
    await click(page, reason);
    await typeSlow(page, 'Fuar reklamı, işlem gerekmiyor');
    await sleep(500);
    await click(page, page.locator('form').getByRole('button', { name: 'İlgisiz olarak kapat' }));
    await sleep(1800);
    await click(page, page.getByRole('link', { name: /İnceleme bekleyenler/ }));
    await sleep(2200);
  },

  // 3) The procurement agent extracted a quote from a PDF; a human approves it and it lands in records.
  async approval(page, mark) {
    await page.goto(BASE + '/');
    await page.getByRole('link', { name: /Onay bekleyenler/ }).waitFor();
    await page.mouse.move(W * 0.5, H * 0.4);
    await sleep(400);
    mark('start');
    await sleep(800);
    await click(page, page.getByRole('link', { name: /Onay bekleyenler/ }));
    const subj = page.getByText('SAT-2026-031 talebiniz için fiyat teklifimiz').first();
    await subj.waitFor();
    await sleep(1200);
    await click(page, subj);
    await page.getByRole('button', { name: 'Onayla ve uygula' }).waitFor();
    await sleep(1200);
    await moveTo(page, page.getByText('teklif-ozkan-rulman-TK-2611-07.pdf').first(), { pause: 1200 });
    await moveTo(page, page.getByText('Ajan önerileri').first(), { pause: 800 });
    await moveTo(page, page.getByText('Genel toplam').first(), { pause: 1200 });
    await moveTo(page, page.getByText('RLM-32210').first(), { pause: 1400 });
    await click(page, page.getByRole('button', { name: 'Onayla ve uygula' }));
    // Some builds ask for confirmation in a dialog.
    const confirm = page.getByRole('dialog').getByRole('button', { name: /Onayla/ });
    if (await confirm.isVisible().catch(() => false)) { await sleep(600); await click(page, confirm); }
    await sleep(2200);
    await click(page, page.getByRole('link', { name: 'Kayıtlar' }));
    await page.getByText('Özkan Rulman').first().waitFor();
    await sleep(1000);
    await moveTo(page, page.getByText('Özkan Rulman').first(), { pause: 2500 });
  },
};

const only = process.argv[2];
const browser = await chromium.launch();
try {
  for (const [name, fn] of Object.entries(scenes)) {
    if (only && only !== name) continue;
    await runScene(browser, name, fn);
  }
} finally {
  await browser.close();
}
