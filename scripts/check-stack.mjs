import assert from 'node:assert/strict';
const base = process.env.API_URL || 'http://127.0.0.1:8000/api/v1';
const health = await (await fetch(`${base}/health`)).json();
if (process.env.CHECK_DOCKER_STACK === 'true' || process.env.CI) {
  assert.equal(health.database, 'postgresql');
  assert.equal(health.storage, 's3');
  assert.equal(health.jobs, 'celery');
} else {
  assert.ok(['postgresql', 'sqlite'].includes(health.database));
  assert.ok(['s3', 'local'].includes(health.storage));
  assert.ok(['celery', 'thread'].includes(health.jobs));
}
const login = await fetch(`${base}/auth/demo`, { method: 'POST' });
assert.equal(login.status, 200);
const cookie = login.headers.get('set-cookie').split(';')[0];
const request = (url, init = {}) => fetch(`${base}${url}`, {
  ...init, headers: { Cookie: cookie, 'Content-Type': 'application/json', ...init.headers },
});
const study = (await (await request('/studies')).json()).find((s) => s.is_demo);
const models = await (await request('/models')).json();
const fixture = models.find((m) => m.adapter === 'fixture');
const manifest = await (await request(`/studies/${study.id}/viewer-manifest`)).json();
assert.equal((await fetch('http://127.0.0.1:8000' + manifest.volumes[0].url)).status, 200);
const queued = await request('/inference-jobs', { method: 'POST',
  headers: { 'Idempotency-Key': crypto.randomUUID() },
  body: JSON.stringify({ study_id: study.id, model_version_id: fixture.id }),
});
assert.equal(queued.status, 202);
const id = (await queued.json()).job_id;
let job;
for (let attempt = 0; attempt < 60; attempt++) {
  job = await (await request(`/inference-jobs/${id}`)).json();
  if (['completed', 'failed'].includes(job.status)) break;
  await new Promise((resolve) => setTimeout(resolve, 1000));
}
assert.equal(job.status, 'completed', job.error_code);
const pred = await (await request(`/predictions/${job.prediction_id}`)).json();
assert.equal(pred.source, 'synthetic_fixture');
assert.ok(pred.mask_asset_id);
const ready = await fetch(`${base}/ready`);
assert.equal(ready.status, 200);

// Scientific Research Subsystems Verification (R11, R13, R14, R17, R18)
const challenges = await (await request(`/studies/${study.id}/challenges`)).json();
assert.ok(Array.isArray(challenges), 'Challenges check failed');

const experiments = await (await request(`/experiments?project_id=${study.project_id}`)).json();
assert.ok(Array.isArray(experiments), 'Experiments check failed');

const preprocessed = await (await request(`/studies/${study.id}/preprocessing`)).json();
assert.ok(Array.isArray(preprocessed), 'Preprocessing check failed');

const trustmaps = await (await request(`/studies/${study.id}/trustmap`)).json();
assert.ok(Array.isArray(trustmaps), 'TrustMap check failed');

const temporal = await (await request('/temporal-analyses')).json();
assert.ok(Array.isArray(temporal), 'Temporal analyses check failed');

console.log(
  `Full Stack Integration Passed: DB=${health.database}, Storage=${health.storage}, Jobs=${health.jobs}, Scientific Modules Verified.`
);
