import { cp, access } from 'node:fs/promises';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';
const taskRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const taskWeb = path.join(taskRoot, 'apps', 'web');
const taskStandalone = path.join(taskWeb, '.next', 'standalone', 'apps', 'web');
const taskServer = path.join(taskStandalone, 'server.js');
try {
  await access(taskServer);
} catch {
  throw new Error('Build the web app first: npm run build');
}
await cp(path.join(taskWeb, '.next', 'static'), path.join(taskStandalone, '.next', 'static'), {
  recursive: true,
});
await cp(path.join(taskWeb, 'public'), path.join(taskStandalone, 'public'), { recursive: true });
// Next standalone reads HOSTNAME. Bind the local preview to loopback by default.
process.env.HOSTNAME = process.env.NEUROSTROKE_HOST || '127.0.0.1';
await import(pathToFileURL(taskServer).href);
