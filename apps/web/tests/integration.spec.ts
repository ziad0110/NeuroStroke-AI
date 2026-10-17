import { test, expect } from '@playwright/test';

test('fixture output is persisted, selected and exported with honest provenance', async ({
  page,
}) => {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.request.post('/api/v1/auth/demo');
  const { items: studies } = await (
    await page.request.get('/api/v1/study-library?q=SYN-001')
  ).json();
  const study = studies.find((s: { is_demo: boolean }) => s.is_demo);
  const models = await (await page.request.get('/api/v1/models')).json();
  const fixture = models.find((m: { adapter: string }) => m.adapter === 'fixture');
  await page.goto(`/workspace/${study.id}`);
  await expect(page.getByTestId('mri-viewer')).toHaveAttribute('data-ready', 'true');
  await page.getByRole('combobox', { name: 'Model version', exact: true }).selectOption(fixture.id);
  const run = page.getByRole('button', { name: 'Run selected adapter', exact: true });
  await expect(run).toBeEnabled();
  await run.click();
  await expect(
    page.getByRole('combobox', { name: 'Mask / prediction version', exact: true }),
  ).not.toHaveValue('', { timeout: 30000 });
  await expect(page.getByTestId('mri-viewer')).toHaveAttribute('data-ready', 'true');
  await expect(page.locator('.viewer-footnote')).toContainText('Synthetic integration fixture');
  await expect(page.locator('.dna-content')).toContainText('Measured from versioned mask');
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export evidence', exact: true }).click();
  const stream = await (await download).createReadStream();
  const chunks = [];
  for await (const chunk of stream!) chunks.push(Buffer.from(chunk));
  const record = JSON.parse(Buffer.concat(chunks).toString());
  expect(record.ai_prediction).toBeNull();
  expect(record.selected_prediction.source).toBe('synthetic_fixture');
  expect(record.selected_prediction.provenance.adapter).toBe('fixture-v1');
  expect(record.selected_mask.id).toBe(record.measurement.mask_asset_id);
  expect(JSON.stringify(record)).not.toContain('access=');
  await page.getByText(/Job history/).click();
  await expect(page.locator('.job-row').first()).toContainText('completed');
  await page.reload();
  await page.getByText(/Job history/).click();
  await expect(page.locator('.job-row').first()).toContainText('Synthetic integration fixture');
  expect(errors).toEqual([]);
});

test('three sequences upload into one study and stay immutable in the append form', async ({
  page,
}) => {
  await page.request.post('/api/v1/auth/demo');
  const { items: studies } = await (
    await page.request.get('/api/v1/study-library?q=SYN-001')
  ).json();
  const demo = studies.find((s: { is_demo: boolean }) => s.is_demo);
  const manifest = await (
    await page.request.get(`/api/v1/studies/${demo.id}/viewer-manifest`)
  ).json();
  const samples: Record<string, Buffer> = {};
  for (const volume of manifest.volumes)
    samples[volume.sequence] = await (await page.request.get(volume.url)).body();
  await page.goto('/studies/new');
  const code = `TEST-BATCH-${Date.now()}`;
  await page.getByRole('textbox', { name: 'Study code', exact: true }).fill(code);
  await page.getByRole('textbox', { name: 'Subject code', exact: true }).fill('BATCH-PHANTOM');
  for (const seq of ['DWI', 'ADC', 'FLAIR']) {
    await page.getByLabel(`${seq} NIfTI`, { exact: true }).setInputFiles({
      name: `${seq}.nii.gz`,
      mimeType: 'application/octet-stream',
      buffer: samples[seq],
    });
  }
  await page.getByRole('checkbox').check();
  await page.getByRole('button', { name: 'Upload selected sequences', exact: true }).click();
  await expect(page).toHaveURL(/\/workspace\/[a-f0-9-]+$/, { timeout: 30000 });
  const id = page.url().split('/').pop();
  const registered = await (await page.request.get(`/api/v1/studies/${id}`)).json();
  expect(registered.study_code).toBe(code);
  expect(registered.sequences.sort()).toEqual(['ADC', 'DWI', 'FLAIR']);
  expect(registered.qc_status).toBe('file_valid');
  await page.goto(`/studies/${id}`);
  for (const seq of ['DWI', 'ADC', 'FLAIR'])
    await expect(page.getByLabel(`${seq} NIfTI`, { exact: true })).toBeDisabled();
});

test('MRI loads fresh access links and survives repeated sequence changes', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.request.post('/api/v1/auth/demo');
  const { items: studies } = await (
    await page.request.get('/api/v1/study-library?q=SYN-001')
  ).json();
  const demo = studies.find((s: { is_demo: boolean }) => s.is_demo);
  let first = true;
  await page.route(`**/studies/${demo.id}/viewer-manifest`, async (route) => {
    if (!first) {
      await route.continue();
      return;
    }
    first = false;
    const response = await route.fetch();
    const body = await response.json();
    for (const volume of body.volumes)
      volume.url = volume.url.replace('access=', 'access=expired-');
    await route.fulfill({ response, json: body });
  });
  await page.goto(`/workspace/${demo.id}`);
  await expect(page.getByTestId('mri-viewer')).toHaveAttribute('data-ready', 'true');
  for (const seq of ['ADC', 'FLAIR', 'DWI', 'ADC', 'FLAIR', 'DWI']) {
    await page.getByRole('button', { name: seq, exact: true }).click();
    await expect(page.getByTestId('mri-viewer')).toHaveAttribute('data-ready', 'true');
    await expect(page.locator('.volume-caption')).toContainText(seq);
  }
  expect(errors).toEqual([]);
});
