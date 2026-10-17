import { expect, test, type Page } from '@playwright/test';
import { gunzipSync, gzipSync } from 'node:zlib';
import { createHash } from 'node:crypto';

async function demo(page: Page) {
  await page.request.post('/api/v1/auth/demo');
  const account = await (await page.request.get('/api/v1/me')).json();
  const { items: studies } = await (
    await page.request.get('/api/v1/study-library?q=SYN-001')
  ).json();
  const study = studies.find((s: { is_demo: boolean }) => s.is_demo);
  return { account, study };
}
async function drawingStroke(page: Page) {
  const area = page.getByTestId('annotation-canvas');
  await expect(area).toHaveAttribute('data-ready', 'true');
  await page.getByRole('button', { name: 'Draw lesion label', exact: true }).click();
  const box = (await area.locator('canvas').boundingBox())!;
  await page.mouse.move(box.x + box.width * 0.46, box.y + box.height * 0.48);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.54, box.y + box.height * 0.53, { steps: 9 });
  await page.mouse.up();
  await expect(page.getByText('Unsaved edits', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Undo', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Redo', exact: true })).toBeEnabled();
  await page.getByRole('button', { name: 'Redo', exact: true }).click();
}

test('curate and freeze a dataset with a reproducible private-data manifest', async ({ page }) => {
  const { study } = await demo(page);
  const stamp = Date.now();
  await page.goto('/datasets');
  await page
    .getByRole('textbox', { name: 'Source name', exact: true })
    .fill(`TEST-SOURCE-${stamp}`);
  await page
    .getByRole('textbox', { name: 'Licence and permitted research use', exact: true })
    .fill('Locally generated synthetic phantom for browser tests');
  await page.getByRole('checkbox', { name: /I confirm permission/ }).check();
  await page.getByRole('button', { name: 'Register data source', exact: true }).click();
  await expect(page.getByRole('combobox', { name: 'Data source', exact: true })).toContainText(
    `TEST-SOURCE-${stamp}`,
  );
  await page
    .getByRole('combobox', { name: 'Data source', exact: true })
    .selectOption({ label: `TEST-SOURCE-${stamp}` });
  await page
    .getByRole('textbox', { name: 'Dataset name', exact: true })
    .fill(`TEST-DATASET-${stamp}`);
  await page.getByRole('button', { name: 'Create dataset', exact: true }).click();
  const card = page
    .locator('.model-card')
    .filter({ has: page.getByRole('heading', { name: `TEST-DATASET-${stamp}`, exact: true }) });
  await card.getByRole('link', { name: 'Details', exact: true }).click();
  await page
    .getByRole('textbox', { name: 'Search all study codes', exact: true })
    .fill(study.study_code);
  await page.locator('.study-choice-list button').filter({ hasText: study.study_code }).click();
  await page.getByRole('combobox', { name: 'Subject split', exact: true }).selectOption('test');
  await page.getByRole('button', { name: 'Add study to dataset', exact: true }).click();
  await expect(page.locator('tbody')).toContainText(study.study_code);
  await page.getByRole('button', { name: 'Freeze snapshot', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Add study to dataset', exact: true })).toHaveCount(
    0,
  );
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export snapshot manifest', exact: true }).click();
  const chunks: Buffer[] = [];
  for await (const chunk of (await (await download).createReadStream())!)
    chunks.push(Buffer.from(chunk));
  const body = Buffer.concat(chunks).toString();
  const snapshot = JSON.parse(body);
  expect(snapshot.manifest.cases[0].study_id).toBe(study.id);
  expect(snapshot.manifest.cases[0].split).toBe('test');
  expect(snapshot.sha256).toMatch(/^[a-f0-9]{64}$/);
  expect(body).not.toContain('access=');
});

test('author a mask, undo and redo, save a version and submit it for independent review', async ({
  page,
}) => {
  const errors: string[] = [];
  page.on('pageerror', (err) => errors.push(err.message));
  const { study } = await demo(page);
  await page.goto('/annotations');
  await page
    .getByRole('textbox', { name: 'Search all study codes', exact: true })
    .fill(study.study_code);
  await page.locator('.study-choice-list button').filter({ hasText: study.study_code }).click();
  await page
    .getByRole('textbox', { name: 'Task title', exact: true })
    .fill(`TEST-EDIT-${Date.now()}`);
  await page.getByRole('button', { name: 'Create annotation task', exact: true }).click();
  await expect(page).toHaveURL(/\/annotations\/[a-f0-9-]+$/);
  await drawingStroke(page);
  await page.getByRole('button', { name: 'Save new draft version', exact: true }).click();
  await expect(page.locator('tbody')).toContainText('draft');
  const taskId = page.url().split('/').pop();
  const task = await (await page.request.get(`/api/v1/annotations/${taskId}`)).json();
  expect(task.revision).toBe(1);
  expect(task.measurement.voxel_count).toBeGreaterThan(0);
  const original = await (
    await page.request.get(`/api/v1/studies/${study.id}/viewer-manifest`)
  ).json();
  expect(task.head.mask_asset_id).not.toBe(original.mask.id);
  await page
    .getByRole('button', { name: 'Submit current version for review', exact: true })
    .click();
  await expect(
    page.getByText('Submitted · editing locked until review', { exact: true }),
  ).toBeVisible();
  await expect(page.getByRole('button', { name: 'Draw lesion label', exact: true })).toBeDisabled();
  await expect(
    page.getByRole('button', { name: 'Approve reference version', exact: true }),
  ).toHaveCount(0);
  await page.reload();
  await expect(page.getByTestId('annotation-canvas')).toHaveAttribute('data-ready', 'true');
  await expect(page.locator('tbody')).toContainText('submitted');
  await page.getByRole('button', { name: 'Toggle language', exact: true }).click();
  await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');
  await expect(page.getByTestId('annotation-canvas')).toHaveAttribute('dir', 'ltr');
  expect(errors).toEqual([]);
});

test('NIfTI drawing roundtrip preserves a permuted and flipped native voxel grid', async ({
  page,
}) => {
  const { account, study } = await demo(page);
  const manifest = await (
    await page.request.get(`/api/v1/studies/${study.id}/viewer-manifest`)
  ).json();
  function permute(content: Buffer) {
    const data = Buffer.from(gunzipSync(content));
    data.writeInt16LE(0, 252);
    data.writeInt16LE(1, 254);
    const rows = [
      [0, -2, 0, 112],
      [2, 0, 0, -96],
      [0, 0, -2.5, 80],
    ];
    rows.flat().forEach((value, index) => data.writeFloatLE(value, 280 + index * 4));
    return { raw: data, gz: gzipSync(data) };
  }
  const dwi = permute(
    await (
      await page.request.get(
        manifest.volumes.find((v: { sequence: string }) => v.sequence === 'DWI').url,
      )
    ).body(),
  );
  const mask = permute(await (await page.request.get(manifest.mask.url)).body());
  const created = await page.request.post('/api/v1/studies', {
    data: {
      project_id: account.projects[0].id,
      study_code: `TEST-FLIPPED-${Date.now()}`,
      subject_code: 'FLIPPED-PHANTOM',
      deidentified_confirmed: true,
    },
  });
  expect(created.status()).toBe(201);
  const target = await created.json();
  const upload = await (
    await page.request.post('/api/v1/uploads/init', {
      data: { study_id: target.id, sequence: 'DWI', filename: 'flipped.nii.gz' },
    })
  ).json();
  expect(
    (
      await page.request.post(`/api/v1/uploads/complete?upload_id=${upload.upload_id}`, {
        multipart: {
          file: { name: 'flipped.nii.gz', mimeType: 'application/octet-stream', buffer: dwi.gz },
        },
      })
    ).ok(),
  ).toBeTruthy();
  const first = await (
    await page.request.post('/api/v1/annotations', {
      data: { study_id: target.id, title: 'Grid test source' },
    })
  ).json();
  const saved = await page.request.post(`/api/v1/annotations/${first.id}/versions`, {
    multipart: {
      expected_revision: '0',
      method: 'manual',
      file: { name: 'mask.nii.gz', mimeType: 'application/octet-stream', buffer: mask.gz },
    },
  });
  expect(saved.status()).toBe(201);
  const initial = await saved.json();
  const second = await (
    await page.request.post('/api/v1/annotations', {
      data: {
        study_id: target.id,
        title: 'Grid test roundtrip',
        initial_mask_asset_id: initial.mask_asset_id,
      },
    })
  ).json();
  await page.goto(`/annotations/${second.id}`);
  await expect(page.getByTestId('annotation-canvas')).toHaveAttribute('data-ready', 'true');
  await page.getByRole('button', { name: 'Save new draft version', exact: true }).click();
  await expect(page.locator('tbody')).toContainText('draft');
  const result = await (await page.request.get(`/api/v1/annotations/${second.id}`)).json();
  expect(result.revision).toBe(1);
  const output = gunzipSync(await (await page.request.get(result.drawing.url)).body());
  // The server stores validated float32 NIfTI; compare every native-order label, not screen pixels.
  const startIn = Math.round(mask.raw.readFloatLE(108));
  const startOut = Math.round(output.readFloatLE(108));
  const count = [42, 44, 46]
    .map((offset) => mask.raw.readInt16LE(offset))
    .reduce((a, b) => a * b, 1);
  expect(
    output
      .subarray(startOut, startOut + count * 4)
      .equals(mask.raw.subarray(startIn, startIn + count * 4)),
  ).toBe(true);
  expect(result.reference.geometry.affine).toEqual([
    [0, -2, 0, 112],
    [2, 0, 0, -96],
    [0, 0, -2.5, 80],
    [0, 0, 0, 1],
  ]);
});

test('save a mask comparison, focus a lesion component and download an Arabic research PDF', async ({
  page,
}) => {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  const { study } = await demo(page);
  const masks = await (await page.request.get(`/api/v1/studies/${study.id}/masks`)).json();
  const original = masks.find((m: { purpose: string }) => m.purpose === 'mask');
  const edited = masks.find((m: { purpose: string }) => m.purpose === 'annotation_mask');
  expect(edited).toBeTruthy();
  await page.goto('/comparisons');
  await page
    .getByRole('textbox', { name: 'Search all study codes', exact: true })
    .fill(study.study_code);
  await page.locator('.study-choice-list button').filter({ hasText: study.study_code }).click();
  await page.getByRole('combobox', { name: 'First mask', exact: true }).selectOption(original.id);
  await page.getByRole('combobox', { name: 'Second mask', exact: true }).selectOption(edited.id);
  await page.getByRole('button', { name: 'Compute and save agreement', exact: true }).click();
  await page.getByRole('link', { name: 'View saved result', exact: true }).click();
  await expect(page.getByTestId('comparison-canvas')).toHaveAttribute('data-ready', 'true');
  const comparisonId = page.url().split('/').pop();
  const comparison = await (await page.request.get(`/api/v1/comparisons/${comparisonId}`)).json();
  expect(comparison.result.dice).toBeGreaterThanOrEqual(0);
  expect(comparison.result.dice).toBeLessThan(1);
  await page.getByRole('button', { name: 'First mask · Amber', exact: true }).click();
  await expect(
    page.getByRole('button', { name: 'First mask · Amber', exact: true }),
  ).toHaveAttribute('aria-pressed', 'false');
  await page.screenshot({ path: '../../docs/screenshots/mask-comparison.png', fullPage: true });
  await page.goto(`/workspace/${study.id}?mask_asset_id=${edited.id}`);
  await expect(page.getByTestId('mri-viewer')).toHaveAttribute('data-ready', 'true');
  await page.getByText('Shape profile and components', { exact: true }).click();
  await page.getByRole('button', { name: 'Focus this component', exact: true }).first().click();
  await expect(page.locator('.view-tabs button[aria-pressed="true"]')).toContainText('Multiplanar');
  await page.goto('/reports');
  await page
    .getByRole('textbox', { name: 'Search all study codes', exact: true })
    .fill(study.study_code);
  await page.locator('.study-choice-list button').filter({ hasText: study.study_code }).click();
  await page
    .getByRole('combobox', { name: 'Mask / prediction version', exact: true })
    .selectOption(edited.id);
  await page.getByRole('combobox', { name: 'Report language', exact: true }).selectOption('ar');
  await page.getByRole('button', { name: 'Generate and save research PDF', exact: true }).click();
  await page.getByRole('link', { name: 'View saved result', exact: true }).click();
  await expect(page).toHaveURL(/\/reports\/[a-f0-9-]+$/);
  const reportId = page.url().split('/').pop();
  const record = await (await page.request.get(`/api/v1/reports/${reportId}`)).json();
  expect(record.language).toBe('ar');
  expect(record.record.measurement.mask_asset_id).toBe(edited.id);
  expect(JSON.stringify(record)).not.toContain('access=');
  const download = page.waitForEvent('download');
  await page.getByRole('link', { name: 'Download research PDF', exact: true }).click();
  const chunks: Buffer[] = [];
  for await (const chunk of (await (await download).createReadStream())!)
    chunks.push(Buffer.from(chunk));
  const pdf = Buffer.concat(chunks);
  expect(pdf.subarray(0, 5).toString()).toBe('%PDF-');
  expect(createHash('sha256').update(pdf).digest('hex')).toBe(record.sha256);
  expect(errors).toEqual([]);
});
