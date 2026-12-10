import {chromium} from '@playwright/test';
import path from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';
import fs from 'node:fs/promises';

const root = path.dirname(fileURLToPath(import.meta.url));
const stem = 'NeuroStroke_Visual_Guide_AR_Updated';
const browser = await chromium.launch({channel: 'chrome', headless: true});
try {
  const page = await browser.newPage({viewport: {width: 1280, height: 905}, deviceScaleFactor: 1.35});
  await page.emulateMedia({media: 'print'});
  await page.goto(pathToFileURL(path.join(root, `${stem}.html`)).href);
  await page.evaluate(() => document.fonts.ready);
  await page.locator('img').evaluateAll(images => Promise.all(images.map(image => image.decode())));
  const layout = await page.locator('.page').evaluateAll(pages => pages.map((element, index) => {
    const bounds = element.getBoundingClientRect();
    const footer = element.querySelector('.footer').getBoundingClientRect();
    const nodes = [...element.querySelectorAll('h1,h2,p,.cover-intro,.photo-frame,.details,.cover-grid')];
    return {page: index + 1, overflow: nodes.filter(node => {
      const rect = node.getBoundingClientRect();
      return rect.bottom > footer.top - 4 || rect.left < bounds.left + 20 || rect.right > bounds.right - 20;
    }).map(node => ({text: node.textContent.slice(0, 100), bottom: node.getBoundingClientRect().bottom - bounds.top}))};
  }));
  await fs.writeFile(path.join(root, 'layout-check-updated.json'), JSON.stringify(layout, null, 2));
  const overflowPages = layout.filter(item => item.overflow.length);
  if (layout.length !== 27 || overflowPages.length) throw new Error(JSON.stringify({pages: layout.length, overflowPages}));
  const preview = path.join(root, 'preview-updated');
  await fs.mkdir(preview, {recursive: true});
  for (const index of [0, 5, 19, 20, 21, 22, 23, 24, 25, 26]) {
    await page.locator('.page').nth(index).screenshot({path: path.join(preview, `page-${String(index + 1).padStart(2, '0')}.jpg`), type: 'jpeg', quality: 94});
  }
  await page.pdf({path: path.join(root, `${stem}.pdf`), preferCSSPageSize: true, printBackground: true, displayHeaderFooter: false});
  console.log(JSON.stringify({pages: layout.length, overflowPages, pdf: `${stem}.pdf`}));
} finally {
  await browser.close();
}
