const base = process.env.WEB_URL || 'http://127.0.0.1:3000';
const deadline = Date.now() + 30_000;
let ready = false;
while (Date.now() < deadline) {
  const probes = await Promise.allSettled(['/', '/api/v1/ready'].map(async (path) => {
    const response = await fetch(base + path, { signal: AbortSignal.timeout(2000) });
    if (!response.ok) throw new Error('Not ready');
  }));
  if (probes.every((probe) => probe.status === 'fulfilled')) { ready = true; break; }
  await new Promise((resolve) => setTimeout(resolve, 500));
}
if (!ready) throw new Error('Start API and web before browser tests; readiness did not pass within 30 seconds');
console.log('Web, API, storage and worker readiness verified');
