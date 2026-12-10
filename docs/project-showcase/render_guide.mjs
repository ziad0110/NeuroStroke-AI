import {chromium} from '@playwright/test';
import path from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
import fs from 'node:fs/promises';
const root=path.dirname(fileURLToPath(import.meta.url));
const browser=await chromium.launch({channel:'chrome',headless:true});
const page=await browser.newPage({viewport:{width:1280,height:905},deviceScaleFactor:1.35});
await page.goto(pathToFileURL(path.join(root,'NeuroStroke_Visual_Guide_AR.html')).href);
await page.evaluate(()=>document.fonts.ready);
await page.locator('img').evaluateAll(images=>Promise.all(images.map(image=>image.decode())));
const layout=await page.locator('.page').evaluateAll(pages=>pages.map((page,index)=>{
  const bounds=page.getBoundingClientRect();const footer=page.querySelector('.footer').getBoundingClientRect();
  return {page:index+1,overflow:[...page.querySelectorAll('h1,h2,p,.cover-intro')].filter(node=>{
    const rect=node.getBoundingClientRect();return rect.bottom>footer.top-6 || rect.left<bounds.left+25 || rect.right>bounds.right-25;
  }).map(node=>({text:node.textContent.slice(0,110),bottom:node.getBoundingClientRect().bottom-bounds.top}))};
}));
await fs.mkdir(path.join(root,'preview'),{recursive:true});
for(const index of [0,4,5,6,10,14,18]){
 await page.locator('.page').nth(index).screenshot({path:path.join(root,'preview',`page-${String(index+1).padStart(2,'0')}.jpg`),type:'jpeg',quality:94});
}
await page.pdf({path:path.join(root,'NeuroStroke_Visual_Guide_AR.pdf'),preferCSSPageSize:true,printBackground:true,displayHeaderFooter:false});
await fs.writeFile(path.join(root,'layout-check.json'),JSON.stringify(layout,null,2));
console.log(JSON.stringify({pages:layout.length,overflowPages:layout.filter(item=>item.overflow.length)},null,2));
await browser.close();
