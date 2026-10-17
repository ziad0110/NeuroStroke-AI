import { test, expect } from '@playwright/test';
import { readFile } from 'node:fs/promises';
test('synthetic study can be explored, compared, exported and switched to RTL', async ({
  page,
}) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto('/login');
  await page.getByRole('button', { name: 'Enter synthetic demo' }).click();
  await expect(page).toHaveURL(/dashboard/);
  await expect(page.getByRole('heading', { name: 'Overview', exact: true })).toBeVisible();
  await page.getByRole('link', { name: 'Open workspace', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'SYN-001', exact: true })).toBeVisible();
  await expect(page.getByTestId('mri-viewer')).toHaveAttribute('data-ready', 'true', {
    timeout: 30000,
  });
  await page.getByRole('button', { name: 'Brain anatomy · 3D', exact: true }).click();
  await expect(page.getByTestId('anatomy-viewer')).toHaveAttribute('data-ready', 'true', {
    timeout: 30000,
  });
  await page.getByRole('button', { name: 'Zoom in', exact: true }).click();
  await page.evaluate(
    () =>
      new Promise<void>((resolve) =>
        requestAnimationFrame(() => requestAnimationFrame(() => resolve())),
      ),
  );
  await page.screenshot({ path: '../../docs/screenshots/workspace-3d.png', fullPage: true });
  await page.getByRole('button', { name: 'Return to study MRI', exact: true }).click();
  await expect(page.getByTestId('mri-viewer')).toHaveAttribute('data-ready', 'true', {
    timeout: 30000,
  });
  await page.getByRole('button', { name: 'Multiplanar', exact: true }).click();
  await page.getByRole('button', { name: 'Axial', exact: true }).click();
  await expect(page.getByTestId('mri-viewer').locator('canvas').first()).toBeVisible();
  await expect(page.getByText('MEASURED FROM SYNTHETIC MASK')).toBeVisible();
  await page.screenshot({ path: '../../docs/screenshots/workspace-dark.png', fullPage: true });
  await page.getByRole('button', { name: 'Mask overlay', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Mask overlay', exact: true })).toHaveAttribute(
    'aria-pressed',
    'false',
  );
  await page.keyboard.press('m');
  await expect(page.getByRole('button', { name: 'Mask overlay', exact: true })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  await page.getByRole('button', { name: 'Compare', exact: true }).click();
  await expect(page.getByRole('slider', { name: 'Comparison divider' })).toBeVisible();
  await page.getByRole('slider', { name: 'Comparison divider' }).fill('30');
  await page.getByRole('button', { name: 'Sagittal', exact: true }).click();
  await page.getByRole('button', { name: 'Zoom in', exact: true }).click();
  await page.getByRole('button', { name: 'Reset view', exact: true }).click();
  await page.getByRole('button', { name: 'ADC', exact: true }).click();
  await expect(page.getByTestId('mri-viewer')).toHaveAttribute('data-ready', 'true', {
    timeout: 30000,
  });
  await page.getByRole('tab', { name: 'TrustMap', exact: true }).click();
  await expect(
    page.getByText('No probability map or validated uncertainty method has been supplied.', {
      exact: false,
    }),
  ).toBeVisible();
  await page.getByRole('tab', { name: 'Model Challenge Lab', exact: true }).click();
  await page.getByRole('button', { name: 'Apply preview', exact: true }).click();
  const downloaded = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export evidence', exact: true }).click();
  const file = await downloaded;
  expect(file.suggestedFilename()).toBe('SYN-001-evidence.json');
  const evidence = await readFile((await file.path())!, 'utf8');
  expect(evidence).not.toContain('access=');
  expect(JSON.parse(evidence).ai_prediction).toBeNull();
  expect(JSON.parse(evidence).perturbation_preview.seed).toBe(42);
  await page.getByRole('button', { name: 'Run demo pipeline', exact: true }).click();
  await expect(
    page
      .locator('p[role="status"]')
      .filter({ hasText: 'Dry run complete. No AI result was produced.' }),
  ).toBeVisible({ timeout: 15000 });
  await page.getByRole('button', { name: 'Toggle language', exact: true }).click();
  await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');
  await expect(page.getByTestId('mri-viewer')).toHaveAttribute('dir', 'ltr');
  await page.getByRole('tab', { name: 'بصمة الآفة', exact: true }).click();
  await page.getByRole('button', { name: 'Toggle theme', exact: true }).click();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
  await page.screenshot({ path: '../../docs/screenshots/workspace-ar-light.png', fullPage: true });
  expect(errors).toEqual([]);
});
test('unauthenticated views, upload rejection and navigation are honest', async ({ page }) => {
  await page.goto('/studies');
  await expect(
    page.getByRole('heading', { name: 'Sign in to your research workspace' }),
  ).toBeVisible();
  await page.goto('/login');
  await page.getByRole('button', { name: 'Enter synthetic demo' }).click();
  await expect(page).toHaveURL(/dashboard/);
  await page.goto('/studies/new');
  await page.getByRole('textbox', { name: 'Study code', exact: true }).fill(`TEST-${Date.now()}`);
  await page.getByRole('textbox', { name: 'Subject code', exact: true }).fill('PHANTOM-TEST');
  await page.getByLabel('DWI NIfTI', { exact: true }).setInputFiles({
    name: 'invalid.nii',
    mimeType: 'application/octet-stream',
    buffer: Buffer.from('not nifti'),
  });
  await page.getByRole('checkbox').check();
  await page.getByRole('button', { name: 'Upload selected sequences', exact: true }).click();
  await expect(page.locator('main [role=alert]')).toContainText('NIfTI');
  for (const path of [
    '/datasets',
    '/models',
    '/experiments',
    '/lab/challenge',
    '/lab/evaluations',
    '/annotations',
    '/comparisons',
    '/reports',
    '/settings',
  ]) {
    await page.goto(path);
    await expect(page.getByRole('heading').first()).toBeVisible();
    await expect(page.getByRole('heading', { name: '404', exact: true })).toHaveCount(0);
  }
  await page.goto('/admin');
  await expect(page.locator('main [role=alert]')).toContainText('Access restricted');
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/studies');
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
    true,
  );
});
