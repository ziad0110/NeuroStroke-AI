import {chromium} from '@playwright/test';
import path from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';
import fs from 'node:fs/promises';

const root = path.dirname(fileURLToPath(import.meta.url));
const stem = 'Supervisor_Dataset_Selection_AR';
const browser = await chromium.launch({channel: 'chrome', headless: true});
try {
  const page = await browser.newPage({viewport: {width: 1280, height: 905}, deviceScaleFactor: 1.2});
  const browserErrors = [];
  page.on('pageerror', error => browserErrors.push(String(error)));
  await page.emulateMedia({media: 'print'});
  await page.goto(pathToFileURL(path.join(root, `${stem}.html`)).href);
  await page.evaluate(() => document.fonts.ready);
  await page.locator('img').evaluateAll(images => Promise.all(images.map(image => image.decode())));
  const layout = await page.locator('.page').evaluateAll(pages => pages.map((element, index) => {
    const bounds = element.getBoundingClientRect();
    const footer = element.querySelector('.footer').getBoundingClientRect();
    const nodes = [...element.querySelectorAll('h1,h2,h3,p,table,figure,.card,.note,.identity,.class-meta,li')];
    return {page: index + 1, direction: getComputedStyle(element).direction,
      overflow: nodes.filter(node => {
        const rect = node.getBoundingClientRect();
        return rect.bottom > footer.top - 5 || rect.left < bounds.left + 20 || rect.right > bounds.right - 20;
      }).map(node => ({text: node.textContent.slice(0, 95), bottom: node.getBoundingClientRect().bottom - bounds.top}))};
  }));
  await fs.writeFile(path.join(root, 'supervisor-layout-check.json'), JSON.stringify({layout, browserErrors}, null, 2));
  const bad = layout.filter(item => item.overflow.length || item.direction !== 'rtl');
  if (layout.length !== 12 || bad.length || browserErrors.length) throw new Error(JSON.stringify({pages: layout.length, bad, browserErrors}));
  const preview = path.join(root, 'supervisor-preview');
  await fs.mkdir(preview, {recursive: true});
  for (let index = 0; index < layout.length; index++) {
    await page.locator('.page').nth(index).screenshot({path: path.join(preview, `page-${String(index + 1).padStart(2, '0')}.jpg`), type: 'jpeg', quality: 94});
  }
  await page.pdf({path: path.join(root, `${stem}.pdf`), preferCSSPageSize: true, printBackground: true, displayHeaderFooter: false});
  console.log(JSON.stringify({pages: layout.length, overflowPages: [], direction: 'rtl', pdf: `${stem}.pdf`}));
} finally {
  await browser.close();
}
