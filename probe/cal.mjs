import { chromium } from 'playwright';
import fs from 'fs';
const targets = [
  ['nsi_en', 'https://www.nsi.bg/en/calendar'],
  ['nsi_bg', 'https://www.nsi.bg/bg/calendar'],
  ['es_euroind', 'https://ec.europa.eu/eurostat/news/euro-indicators/release-calendar'],
  ['es_main', 'https://ec.europa.eu/eurostat/web/main/news/release-calendar'],
  ['oil', 'https://energy.ec.europa.eu/data-and-analysis/weekly-oil-bulletin_en'],
  ['kzp', 'https://kolkostruva.bg/opendata'],
];
fs.mkdirSync('probe/out', { recursive: true });
const browser = await chromium.launch();
for (const [name, url] of targets) {
  const page = await browser.newPage();
  const caps = [];
  page.on('response', async r => {
    const ct = r.headers()['content-type'] || '';
    if (/json|calendar|xml|text\/plain/.test(ct) || /ical|ics|calendar|api/i.test(r.url())) {
      try { const b = await r.text(); caps.push({ url: r.url(), ct, len: b.length, body: b.slice(0, 400000) }); } catch {}
    }
  });
  try {
    await page.goto(url, { waitUntil: 'networkidle', timeout: 90000 });
    await page.waitForTimeout(5000);
    fs.writeFileSync(`probe/out/${name}.txt`, await page.innerText('body'));
    fs.writeFileSync(`probe/out/${name}.html`, await page.content());
  } catch (e) { fs.writeFileSync(`probe/out/${name}.err`, String(e)); }
  fs.writeFileSync(`probe/out/${name}.net.json`, JSON.stringify(caps, null, 1));
  await page.close();
}
await browser.close();
