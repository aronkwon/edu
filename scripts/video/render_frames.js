// 강의 화면을 단계별 JPEG 프레임으로 찍는다.  node render_frames.js job.json
// job: {page, width, height, fade, out, scenes:[{crumb,id,title,html,cover,foot,right,steps,fade?,name?}], only:[[scene,step],...]}
// 크롬: CHROME_PATH 환경변수, 없으면 @sparticuz/chromium
const path = require('path'), fs = require('fs');
const puppeteer = require('puppeteer-core');
(async () => {
  const job = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  let exe = process.env.CHROME_PATH, args = [];
  if (!exe) { const c = require('@sparticuz/chromium').default; exe = await c.executablePath(); args = c.args; }
  const browser = await puppeteer.launch({ executablePath: exe, args, headless: true,
    defaultViewport: { width: job.width, height: job.height, deviceScaleFactor: 1 } });
  const page = await browser.newPage();
  page.on('pageerror', e => { console.error('PAGE ERROR', e.message); process.exitCode = 1; });
  await page.goto('file://' + path.resolve(job.page), { waitUntil: 'load' });
  await page.evaluate(() => document.fonts.ready);
  const only = job.only ? new Set(job.only.map(x => x.join(':'))) : null;
  let n = 0;
  for (let si = 0; si < job.scenes.length; si++) {
    const sc = job.scenes[si];
    await page.evaluate(o => setScene(o), sc);
    await page.evaluate(() => document.fonts.ready);
    for (let st = 1; st <= sc.steps; st++) {
      if (only && !only.has(`${si}:${st}`)) continue;
      const F = sc.fade ?? job.fade;
      for (let f = 0; f <= F; f++) {
        await page.evaluate((a, b) => setStep(a, b), st, F ? f / F : 1);
        await page.screenshot({ path: path.join(job.out, `${sc.name ?? si}_${st}_${String(f).padStart(2, '0')}.jpg`), type: 'jpeg', quality: 92 });
        n++;
      }
    }
  }
  console.log(`frames ${n}`);
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
