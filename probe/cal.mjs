import { chromium } from 'playwright';
import fs from 'fs';
fs.mkdirSync('probe/out2', { recursive: true });
const browser = await chromium.launch();
const months = [];
for (let y = 2027, m = 5; y < 2028 || (y === 2028 && m <= 2); ) {
  months.push([y, m]); m++; if (m > 12) { m = 1; y++; }
}
const pad = n => String(n).padStart(2, '0');
// NSI
for (const lang of []) {
  const page = await browser.newPage();
  await page.goto(`https://www.nsi.bg/${lang}/calendar`, { waitUntil: 'networkidle', timeout: 90000 });
  const all = [];
  for (const [y, m] of months) {
    const ny = m === 12 ? y + 1 : y, nm = m === 12 ? 1 : m + 1;
    const res = await page.evaluate(async ([lang, s, e]) => {
      const fd = new URLSearchParams({ dateStart: s, dateEnd: e, statsId: '', catId: '' });
      const r = await fetch(`/${lang}/news/index/ajax-calendar-events`, { method: 'POST', body: fd, headers: { 'X-Requested-With': 'XMLHttpRequest' } });
      return await r.text();
    }, [lang, `${y}-${pad(m)}-01T00:00:00.000Z`, `${ny}-${pad(nm)}-01T00:00:00.000Z`]);
    try { all.push(...JSON.parse(res)); } catch { all.push({ error: res.slice(0, 300), y, m }); }
  }
  fs.writeFileSync(`probe/out2/nsi_${lang}.json`, JSON.stringify(all, null, 1));
  await page.close();
}
// Eurostat
const page = await browser.newPage();
await page.goto('https://ec.europa.eu/eurostat/web/main/news/release-calendar', { waitUntil: 'networkidle', timeout: 90000 });
const es = [];
for (const [y, m] of months) {
  const ny = m === 12 ? y + 1 : y, nm = m === 12 ? 1 : m + 1;
  const url = `https://ec.europa.eu/eurostat/o/calendars/eventsJson?theme=0&category=0&keywords=&isEuroindicator=&authorInclude=&authorExclude=&start=${y}-${pad(m)}-01T00%3A00%3A00%2B01%3A00&end=${ny}-${pad(nm)}-01T00%3A00%3A00%2B01%3A00&timeZone=Europe%2FLuxembourg`;
  await page.waitForTimeout(8000);
  let r = await page.request.get(url);
  if (r.status() === 429) { await page.waitForTimeout(60000); r = await page.request.get(url); }
  const t = await r.text();
  try { es.push(...JSON.parse(t)); } catch { es.push({ error: t.slice(0, 300), y, m }); }
}
fs.writeFileSync('probe/out2/eurostat2.json', JSON.stringify(es, null, 1));
await browser.close();
