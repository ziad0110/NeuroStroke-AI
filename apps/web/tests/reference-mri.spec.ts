import { test, expect } from '@playwright/test';
import { createHash } from 'node:crypto';

test('human MRI reference supports cuts, magnification and slices without study evidence', async ({
  page,
}) => {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.request.post('/api/v1/auth/demo');
  const metadata = await (await page.request.get('/anatomy/mni-reference.json')).json();
  expect(metadata.shape).toEqual([193, 229, 193]);
  expect(metadata.spacing_mm).toEqual([1, 1, 1]);
  expect(metadata.registered_to_study).toBe(false);
  expect(metadata.used_for_measurements).toBe(false);
  const bytes = await (await page.request.get(metadata.volume_url)).body();
  expect(createHash('sha256').update(bytes).digest('hex')).toBe(metadata.sha256);
  const licence = await page.request.get('/anatomy/MNI-COPYING.txt');
  expect(await licence.text()).toContain('McGill University');
  await page.goto('/anatomy');
  const viewer = page.getByTestId('reference-mri-viewer');
  await expect(viewer).toHaveAttribute('data-ready', 'true', { timeout: 30000 });
  await expect(page.getByTestId('mri-viewer')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Mask overlay', exact: true })).toHaveCount(0);
  await expect(page.locator('.reference-notes')).toContainText('not an individual patient');
  const canvas = viewer.locator('canvas');
  const whole = await canvas.screenshot();
  await page.screenshot({ path: '../../docs/screenshots/mri-reference-whole.png', fullPage: true });
  await page.getByRole('button', { name: 'Cut into the brain', exact: true }).click();
  await expect(viewer).toHaveAttribute('data-mode', 'cutaway');
  const cut = await canvas.screenshot();
  expect(cut.equals(whole)).toBe(false);
  await page.getByRole('slider', { name: 'Cut depth', exact: true }).fill('-20');
  await expect(viewer).toHaveAttribute('data-depth', '-20');
  expect((await canvas.screenshot()).equals(cut)).toBe(false);
  await page.getByRole('combobox', { name: 'Cut direction', exact: true }).selectOption('sagittal');
  await page.getByRole('slider', { name: 'Magnification', exact: true }).fill('1.65');
  await expect(viewer).toHaveAttribute('data-zoom', '1.65');
  await page.screenshot({
    path: '../../docs/screenshots/mri-reference-inside.png',
    fullPage: true,
  });
  await page.getByRole('button', { name: 'Reset view', exact: true }).click();
  await expect(viewer).toHaveAttribute('data-zoom', '1.15');
  await expect(viewer).toHaveAttribute('data-depth', '0');
  await page.getByRole('button', { name: 'Axial', exact: true }).click();
  await expect(viewer).toHaveAttribute('data-mode', 'axial');
  const slice = await canvas.screenshot();
  await page.getByRole('slider', { name: 'Slice position', exact: true }).fill('65');
  await expect(page.getByRole('slider', { name: 'Slice position', exact: true })).toHaveValue('65');
  await expect(page.locator('.reference-notes > code')).not.toContainText('18.0]');
  expect((await canvas.screenshot()).equals(slice)).toBe(false);
  await page.getByRole('button', { name: 'Toggle language', exact: true }).click();
  await page.getByRole('button', { name: 'Toggle theme', exact: true }).click();
  await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');
  await expect(viewer).toHaveAttribute('dir', 'ltr');
  await page.screenshot({
    path: '../../docs/screenshots/mri-reference-slice-ar.png',
    fullPage: true,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
    true,
  );
  expect(errors).toEqual([]);
});

test('corrupted anatomical MRI is rejected and a fresh canvas can retry', async ({ page }) => {
  await page.route('**/anatomy/mni-t1-brain-*.nii.gz', (route) =>
    route.fulfill({ status: 200, body: 'corrupt reference' }),
  );
  await page.goto('/anatomy');
  const viewer = page.getByTestId('reference-mri-viewer');
  await expect(viewer.getByRole('alert')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Zoom in', exact: true })).toBeDisabled();
  await page.unroute('**/anatomy/mni-t1-brain-*.nii.gz');
  await page.getByRole('button', { name: 'Try again', exact: true }).click();
  await expect(viewer).toHaveAttribute('data-ready', 'true', { timeout: 30000 });
});
