import { createServer } from 'node:http';
import { readFile, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import { chromium } from 'playwright';

const taskRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const taskFolder = path.join(taskRoot, 'assets/anatomy/z-anatomy-brain');
const routes = {
  '/niivue.js': [
    path.join(taskRoot, 'node_modules/@niivue/niivue/dist/index.js'),
    'text/javascript',
  ],
  '/brain.ply': [path.join(taskFolder, 'brain-surface.ply'), 'application/octet-stream'],
};
const html = `<!doctype html><html lang="en"><meta charset="utf-8"><title>NeuroStroke — Anatomical reference preview</title><style>
*{box-sizing:border-box}body{margin:0;background:#090e17;color:#e8eef6;font-family:Arial,sans-serif}header{height:82px;padding:24px 32px;border-bottom:1px solid #243143;display:flex;justify-content:space-between;align-items:center}h1{font-size:20px;margin:0}header span{font-size:11px;color:#edb55b;letter-spacing:1px}canvas{width:100%;height:720px;display:block}footer{height:90px;padding:18px 32px;border-top:1px solid #243143;font-size:11px;line-height:1.9;color:#8c9cb2}footer strong{color:#36cfbf;font-weight:400}
</style><header><h1>NeuroStroke AI / Anatomical Reference</h1><span>GENERAL REFERENCE · NOT A STUDY RESULT</span></header><canvas id="brain" width="1120" height="720"></canvas><footer><strong>Z-Anatomy / BodyParts3D / DBCLS · Brain Project / Itay Inbar · CC BY-SA 4.0</strong><br>Cortex, cerebellum and brainstem · Derived display surface · Not registered to MRI · Research / educational use</footer><script type="module">
import {Niivue,SLICE_TYPE} from '/niivue.js';
try {
const nv = new Niivue({backColor:[0.035,0.055,0.09,1],show3Dcrosshair:false,crosshairWidth:0,isOrientCube:false,isOrientationTextVisible:false});
await nv.attachToCanvas(document.getElementById('brain'));
await nv.loadMeshes([{url:'/brain.ply',name:'brain-reference.ply',rgba255:[154,188,212,255]}]);
nv.setSliceType(SLICE_TYPE.RENDER);nv.setRenderAzimuthElevation(270,15);nv.setScale(1.1);nv.drawScene();
await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
window.previewReady=true;
} catch(error){window.previewError=String(error);}
</script></html>`;

const server = createServer(async (request, response) => {
  const target = new URL(request.url, 'http://127.0.0.1').pathname;
  if (target === '/') {
    response.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
    response.end(html);
    return;
  }
  if (!routes[target]) {
    response.writeHead(404);
    response.end();
    return;
  }
  try {
    const [file, type] = routes[target];
    const content = await readFile(file);
    response.writeHead(200, { 'Content-Type': type });
    response.end(content);
  } catch {
    response.writeHead(500);
    response.end('Asset unavailable');
  }
});
await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
let browser;
try {
  browser = await chromium.launch({
    channel: 'chrome',
    headless: true,
    args: ['--enable-unsafe-swiftshader'],
  });
  const page = await browser.newPage({
    viewport: { width: 1120, height: 892 },
    deviceScaleFactor: 1,
  });
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.goto(`http://127.0.0.1:${server.address().port}/`);
  await page.waitForFunction(() => window.previewReady || window.previewError, null, {
    timeout: 30_000,
  });
  const failure = await page.evaluate(() => window.previewError);
  if (failure || errors.length) throw new Error(failure || errors.join('\n'));
  const destination = path.join(taskFolder, 'preview.png');
  await page.screenshot({ path: destination, fullPage: true });
  await writeFile(
    path.join(taskFolder, 'PREVIEW-CHECK.json'),
    JSON.stringify(
      {
        renderer: '@niivue/niivue 0.69.0',
        browser: await browser.version(),
        loaded: true,
        javascript_errors: errors,
        image: 'preview.png',
        clinical_or_registration_validation: false,
      },
      null,
      2,
    ) + '\n',
  );
  process.stdout.write(`Anatomical mesh rendered successfully. Preview: ${destination}\n`);
} finally {
  await browser?.close();
  await new Promise((resolve) => server.close(resolve));
}
