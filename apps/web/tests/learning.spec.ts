import { expect, test } from '@playwright/test';

test('guide explains features without a session, searches both languages and preserves display mode', async ({
  page,
}) => {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.goto('/guide');
  await expect(page.getByRole('heading', { name: 'Start here', exact: true })).toBeVisible();
  const modes = page.getByRole('group', { name: 'Tool display mode' });
  await expect(modes.getByRole('button', { name: 'Simple', exact: true })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  await expect(page.getByRole('link', { name: 'Models', exact: true })).toBeHidden();
  await page.getByLabel('Search features').fill('Lesion DNA');
  await expect(page.locator('.learning-feature')).toHaveCount(1);
  await expect(page.locator('.learning-feature')).toContainText('not a genetic test');
  await page.getByLabel('Search features').fill('not-a-feature');
  await expect(page.getByText('No matching feature.', { exact: false })).toBeVisible();
  await page.getByRole('button', { name: 'Show all features' }).click();
  await expect(page.locator('.learning-feature')).toHaveCount(15);
  await modes.getByRole('button', { name: 'Advanced', exact: true }).click();
  await expect(page.getByRole('link', { name: 'Models', exact: true })).toBeVisible();
  await page.reload();
  await expect(modes.getByRole('button', { name: 'Advanced', exact: true })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  await page.getByRole('button', { name: 'Toggle language', exact: true }).click();
  await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');
  await expect(page.getByRole('heading', { name: 'ابدأ هنا', exact: true })).toBeVisible();
  await page.getByLabel('ابحث في الميزات').fill('التشويش');
  await expect(page.locator('#feature-challenge')).toBeVisible();
  await page.getByLabel('ابحث في الميزات').fill('');
  await page
    .getByRole('group', { name: 'طريقة عرض الأدوات' })
    .getByRole('button', { name: 'مبسّط', exact: true })
    .click();
  await page.screenshot({ path: '../../docs/screenshots/guide-ar-desktop.png', fullPage: true });
  await page.screenshot({ path: '../../docs/screenshots/guide-ar-desktop-fold.png' });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({
    path: '../../docs/screenshots/guide-ar-mobile.png',
    fullPage: true,
    animations: 'disabled',
  });
  await page.screenshot({
    path: '../../docs/screenshots/guide-ar-mobile-fold.png',
    animations: 'disabled',
  });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
    true,
  );
  expect(errors).toEqual([]);
});

test('sample tour operates the actual viewer without submitting jobs or saving results', async ({
  page,
}) => {
  await page.goto('/guide');
  await page.getByRole('link', { name: 'Sign in to try the sample', exact: true }).click();
  await expect(page).toHaveURL(/login\?next=guide/);
  await page.getByRole('button', { name: 'Enter synthetic demo', exact: true }).click();
  await expect(page).toHaveURL(/\/guide$/);
  const mutations: string[] = [];
  page.on('request', (request) => {
    if (
      request.url().includes('/api/') &&
      ['POST', 'PUT', 'PATCH', 'DELETE'].includes(request.method())
    )
      mutations.push(request.url());
  });
  await page.getByRole('link', { name: 'Start the synthetic sample tour', exact: true }).click();
  const tour = page.getByTestId('workspace-tour');
  await expect(tour.getByRole('heading', { name: 'Start with the original image' })).toBeVisible();
  await expect(page.getByTestId('mri-viewer')).toHaveAttribute('data-ready', 'true', {
    timeout: 30_000,
  });
  const overlay = page.getByRole('button', { name: 'Mask overlay', exact: true });
  await expect(overlay).toHaveAttribute('aria-pressed', 'false');
  await tour.getByRole('button', { name: 'Next', exact: true }).click();
  await expect(overlay).toHaveAttribute('aria-pressed', 'true');
  await expect(tour).toContainText('not model confidence');
  await tour.getByRole('button', { name: 'Next', exact: true }).click();
  await expect(page.getByRole('slider', { name: 'Comparison divider' })).toBeVisible();
  await page.getByRole('slider', { name: 'Comparison divider' }).fill('35');
  await tour.getByRole('button', { name: 'Next', exact: true }).click();
  await expect(page.getByRole('slider', { name: 'Comparison divider' })).toHaveCount(0);
  await expect(page.getByRole('tab', { name: 'Lesion DNA', exact: true })).toHaveAttribute(
    'aria-selected',
    'true',
  );
  await page
    .getByRole('button', { name: 'Explain Volume / connected components', exact: true })
    .first()
    .click();
  await expect(page.getByRole('dialog')).toContainText('not automatically a count of strokes');
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await tour.getByRole('button', { name: 'Next', exact: true }).click();
  await expect(tour.getByRole('link', { name: 'Open reports' })).toHaveAttribute(
    'href',
    '/reports',
  );
  await tour.getByRole('button', { name: 'Finish tour', exact: true }).click();
  await expect(tour).toHaveCount(0);
  await expect(page).not.toHaveURL(/tour=1/);
  await page.getByRole('button', { name: 'Start guided tour', exact: true }).click();
  await expect(overlay).toHaveAttribute('aria-pressed', 'false');
  await tour.getByRole('button', { name: 'Close tour', exact: true }).click();
  expect(mutations).toEqual([]);
});

test('simple mode retains advanced pages, contextual explanations and server permissions', async ({
  page,
}) => {
  await page.request.post('/api/v1/auth/demo');
  await page.goto('/models');
  await expect(page.getByRole('link', { name: 'Models', exact: true })).toBeVisible();
  await expect(page.locator('.advanced-navigation')).toHaveAttribute('open', '');
  await expect(page.locator('.feature-help')).toHaveAttribute('open', '');
  await expect(page.locator('.feature-help')).toContainText(
    'Training happens outside this application',
  );
  await page
    .getByRole('group', { name: 'Tool display mode' })
    .getByRole('button', { name: 'Advanced', exact: true })
    .click();
  await expect(page.locator('.advanced-navigation')).toHaveCount(0);
  await expect(page.locator('.feature-help')).not.toHaveAttribute('open', '');
  await page.locator('.feature-help summary').click();
  await expect(page.locator('.feature-help')).toHaveAttribute('open', '');
  await page.goto('/admin');
  await expect(page.locator('main [role=alert]')).toContainText('Access restricted');
});

test('missing demo sample does not fall back to a real study', async ({ page }) => {
  await page.request.post('/api/v1/auth/demo');
  await page.route('**/api/v1/overview?*', (route) =>
    route.fulfill({ json: { demo_study_id: null } }),
  );
  await page.goto('/guide');
  await expect(
    page.getByText('This project has no synthetic sample.', { exact: false }),
  ).toBeVisible();
  await expect(page.getByRole('link', { name: 'Start the synthetic sample tour' })).toHaveCount(0);
  await expect(page.getByRole('link', { name: 'Open brain explorer', exact: true })).toBeVisible();
});
