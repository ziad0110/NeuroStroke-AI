import {chromium} from '@playwright/test';
import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
const root=path.dirname(fileURLToPath(import.meta.url));
const browser=await chromium.launch({channel:'chrome',headless:true});
const page=await browser.newPage({viewport:{width:1600,height:900},deviceScaleFactor:1.5});
await page.goto(pathToFileURL(path.join(root,'Future_Interface_Concepts_AR.html')).href);
await page.evaluate(()=>document.fonts.ready);
await page.locator('img').evaluateAll(images=>Promise.all(images.map(image=>image.decode())));
await page.evaluate(()=>fitScans());
const screens=JSON.parse(await fs.readFile(path.join(root,'concepts.json'),'utf8'));
const layout=[];
for(const screen of screens){
 const element=page.locator('#'+screen.key);
 layout.push(await element.evaluate(element=>{
  const r=element.getBoundingClientRect();const ribbon=element.querySelector('.concept-ribbon').getBoundingClientRect();
  return {screen:element.id,overflow:[...element.querySelectorAll('.app-body h1,.app-body h2,.app-body h3,.app-body p,.app-body .card,.app-body .viewer-card,.app-body .volume-card,.app-body .review-viewer,.app-body .report-sheet')].filter(node=>{
   const b=node.getBoundingClientRect();return b.bottom>ribbon.top-5 || b.left<r.left+10 || b.right>r.right-10;
  }).map(node=>node.textContent.slice(0,90))};
 }));
 await element.screenshot({path:path.join(root,'..','assets',screen.filename),animations:'disabled'});
}
await fs.writeFile(path.join(root,'layout-check.json'),JSON.stringify(layout,null,2));
console.log(JSON.stringify({screens:screens.length,overflow:layout.filter(item=>item.overflow.length)},null,2));
await browser.close();
