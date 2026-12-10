import { chromium } from '@playwright/test';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';
import fs from 'node:fs/promises';

const root = path.dirname(fileURLToPath(import.meta.url));
const browser = await chromium.launch({ channel: 'chrome', headless: true });
const page = await browser.newPage({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1.5 });
const errors = [];
page.on('pageerror', (error) => errors.push(error.message));
await page.goto(pathToFileURL(path.join(root, 'Basira_Progress_AR.html')).href);
await page.evaluate(() => document.fonts.ready);
await page.locator('img').evaluateAll(async (images) => {
  await Promise.all(images.map((image) => image.decode()));
});
await page.locator('#controls').evaluate((element) => { element.style.display = 'none'; });

const layout = await page.locator('.slide').evaluateAll((slides) => slides.map((slide, index) => {
  const bounds = slide.getBoundingClientRect();
  const footer = slide.querySelector('.slide-footer').getBoundingClientRect();
  const body = slide.querySelector('.body').getBoundingClientRect();
  const overflow = [];
  for (const node of slide.querySelectorAll('.body p,.body h1,.body h3,.body li,.body .deliverable,.header-title,.subtitle')) {
    if (getComputedStyle(node).display === 'none') continue;
    const rect = node.getBoundingClientRect();
    if (rect.bottom > footer.top - 7 || rect.left < bounds.left + 30 || rect.right > bounds.right - 30) {
      overflow.push({ tag: node.tagName, text: node.textContent.slice(0, 90), bottom: rect.bottom - bounds.top });
    }
  }
  return { slide: index + 1, title: slide.querySelector('.header-title').textContent,
    bodyBottom: body.bottom - bounds.top, footerTop: footer.top - bounds.top, overflow };
}));
await fs.mkdir(path.join(root, 'rendered'), { recursive: true });
const slides = page.locator('.slide');
for (let index = 0; index < await slides.count(); index += 1) {
  await slides.nth(index).screenshot({
    path: path.join(root, 'rendered', `slide-${String(index + 1).padStart(2, '0')}.jpg`),
    type: 'jpeg', quality: 93, animations: 'disabled',
  });
}
await page.pdf({ path: path.join(root, 'Basira_Progress_AR.pdf'), printBackground: true,
  preferCSSPageSize: true, displayHeaderFooter: false });

const briefPath = path.join(root, 'Basira_Public_Use_Plan_AR.html');
try {
  await fs.access(briefPath);
  await page.goto(pathToFileURL(briefPath).href);
  await page.evaluate(() => document.fonts.ready);
  const briefLayout = await page.locator('.page').evaluateAll((pages) => pages.map((page, index) => {
    const footer = page.querySelector('.footer').getBoundingClientRect();
    return { page: index + 1, overflow: [...page.querySelectorAll('p,li,table,h1,h2')].filter((element) => element.getBoundingClientRect().bottom > footer.top - 8).map((element) => element.textContent.slice(0, 85)) };
  }));
  await fs.writeFile(path.join(root, 'brief-layout-check.json'), JSON.stringify(briefLayout, null, 2));
  console.log(JSON.stringify({ briefLayout }, null, 2));
  await page.pdf({ path: path.join(root, 'Basira_Public_Use_Plan_AR.pdf'), printBackground: true,
    preferCSSPageSize: true, displayHeaderFooter: false });
} catch (error) {
  if (error.code !== 'ENOENT') throw error;
}

await fs.writeFile(path.join(root, 'layout-check.json'), JSON.stringify({ layout, browserErrors: errors }, null, 2));
console.log(JSON.stringify({ slides: layout.length, browserErrors: errors,
  overflowSlides: layout.filter((item) => item.overflow.length > 0) }, null, 2));
await browser.close();
