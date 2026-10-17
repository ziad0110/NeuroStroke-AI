import { test, expect } from '@playwright/test';

test('anatomical reference renders and remains separate from study evidence', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.request.post('/api/v1/auth/demo');
  const { items: studies } = await (
    await page.request.get('/api/v1/study-library?q=SYN-001')
  ).json();
  const study = studies.find((s: { is_demo: boolean }) => s.is_demo);
  const manifestUrl = `/api/v1/studies/${study.id}/viewer-manifest`;
  const before = await (await page.request.get(manifestUrl)).json();
  await page.goto(`/workspace/${study.id}/3d`);
  const viewer = page.getByTestId('anatomy-viewer');
  await expect(viewer).toHaveAttribute('data-ready', 'true', { timeout: 30000 });
  await expect(viewer).toHaveAttribute('dir', 'ltr');
  await expect(page.getByTestId('mri-viewer')).toHaveCount(0);
  await expect(page.getByText('MEASURED FROM SYNTHETIC MASK')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Mask overlay', exact: true })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Run demo pipeline', exact: true })).toHaveCount(0);
  await expect(page.locator('.anatomy-boundary')).toContainText('Not registered');
  await expect(
    page.getByRole('link', { name: 'CC BY-SA 4.0', exact: false }).first(),
  ).toBeVisible();
  const canvas = viewer.locator('canvas');
  const opaque = await canvas.screenshot();
  await page.getByRole('slider', { name: 'Surface opacity', exact: true }).fill('0.45');
  await expect(viewer).toHaveAttribute('data-opacity', '0.45');
  expect((await canvas.screenshot()).equals(opaque)).toBe(false);
  await page.getByRole('button', { name: 'Side view', exact: true }).click();
  const side = await canvas.screenshot();
  await page.getByRole('button', { name: 'Rotate right', exact: true }).click();
  expect((await canvas.screenshot()).equals(side)).toBe(false);
  await page.getByRole('button', { name: 'Zoom in', exact: true }).click();
  await expect(page.locator('output.anatomy-zoom')).not.toHaveText('105%');
  await page.getByRole('button', { name: 'Reset view', exact: true }).click();
  await expect(page.locator('output.anatomy-zoom')).toHaveText('105%');
  await page.getByRole('combobox', { name: 'Surface colour', exact: true }).selectOption('teal');
  await page.getByRole('combobox', { name: 'Lighting', exact: true }).selectOption('Matcap');
  await page.getByRole('slider', { name: 'Surface opacity', exact: true }).fill('1');
  await page.screenshot({
    path: '../../docs/screenshots/anatomy-integrated-dark.png',
    fullPage: true,
  });
  await page.getByRole('button', { name: 'Return to study MRI', exact: true }).click();
  await expect(page.getByTestId('mri-viewer')).toHaveAttribute('data-ready', 'true', {
    timeout: 30000,
  });
  await expect(page.getByRole('button', { name: 'Mask overlay', exact: true })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  const after = await (await page.request.get(manifestUrl)).json();
  expect(after.measurement).toEqual(before.measurement);
  expect(
    after.volumes.map((v: { sequence: string; geometry: unknown }) => [v.sequence, v.geometry]),
  ).toEqual(
    before.volumes.map((v: { sequence: string; geometry: unknown }) => [v.sequence, v.geometry]),
  );
  await page.getByRole('button', { name: 'Anatomical reference', exact: true }).click();
  await expect(page.getByTestId('anatomy-viewer')).toHaveAttribute('data-ready', 'true', {
    timeout: 30000,
  });
  await page.getByRole('button', { name: 'Toggle language', exact: true }).click();
  await page.getByRole('button', { name: 'Toggle theme', exact: true }).click();
  await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
  await expect(page.getByTestId('anatomy-viewer')).toHaveAttribute('dir', 'ltr');
  await page.screenshot({
    path: '../../docs/screenshots/anatomy-integrated-ar-light.png',
    fullPage: true,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
    true,
  );
  expect(errors).toEqual([]);
});

test('mesh failure is explicit and retry loads the same reference', async ({ page }) => {
  await page.goto('/workspace/unknown/3d');
  await expect(
    page.getByRole('heading', { name: 'Sign in to your research workspace', exact: true }),
  ).toBeVisible();
  await page.request.post('/api/v1/auth/demo');
  const { items: studies } = await (
    await page.request.get('/api/v1/study-library?q=SYN-001')
  ).json();
  const study = studies.find((s: { is_demo: boolean }) => s.is_demo);
  await page.route('**/anatomy/brain-surface-*.ply', (route) => route.abort());
  await page.goto(`/workspace/${study.id}/3d`);
  await expect(page.getByTestId('anatomy-viewer').getByRole('alert')).toContainText(
    'Could not load',
  );
  await expect(page.getByRole('button', { name: 'Zoom in', exact: true })).toBeDisabled();
  await page.unroute('**/anatomy/brain-surface-*.ply');
  await page.getByRole('button', { name: 'Try again', exact: true }).click();
  await expect(page.getByTestId('anatomy-viewer')).toHaveAttribute('data-ready', 'true', {
    timeout: 30000,
  });
  const attribution = await page.request.get('/anatomy/ATTRIBUTION.md');
  expect(attribution.status()).toBe(200);
  expect(await attribution.text()).toContain('CC BY-SA 4.0');
});
