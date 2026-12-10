import { expect, test } from '@playwright/test';

test('patient companion checks BE-FAST, enforces nutrition/exercise safety alerts, and previews scans', async ({
  page,
}) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));

  await page.goto('/patient');
  await expect(
    page.getByRole('heading', {
      name: 'Your simple daily companion for stroke recovery & prevention',
    }),
  ).toBeVisible();

  // 1) Public BE-FAST check triggers urgent emergency alert without login
  await page.getByLabel('Face drooping or numbness on one side').check();
  await expect(page.locator('main [role="alert"]').first()).toContainText('EMERGENCY ALERT');

  // 2) Safe Nutrition & Exercise enforces Warfarin + Dysphagia + Seated-only safety guards
  await page.getByRole('tab', { name: /Safe Nutrition & Exercise/ }).click();
  await page.getByLabel('Difficulty swallowing / coughing with food').check();
  await page.getByLabel('Taking Warfarin (blood thinner)').check();
  await page.getByLabel('Current mobility level').selectOption('seated_only');

  await expect(page.getByText('Swallowing Safety Warning (Dysphagia)')).toBeVisible();
  await expect(page.getByText('Warfarin & Vitamin-K Interaction Alert')).toBeVisible();
  await expect(page.getByText('Fall Prevention During Rehabilitation')).toBeVisible();
  await expect(page.getByText('Light Guided Walk on Flat Surface')).toHaveCount(0);

  // 3) Daily Care medication checklist + BP high alert
  await page.getByRole('tab', { name: /Meds & Blood Pressure/ }).click();
  await page.getByLabel('Blood thinner / Aspirin (Morning)').check();
  await page.getByLabel('Systolic (Top)').fill('185');
  await page.getByLabel('Diastolic (Bottom)').fill('122');
  await page.getByRole('button', { name: 'Log BP' }).click();
  await expect(page.getByText('Hypertensive crisis')).toBeVisible();

  // 4) My Scans & Reports one-click demo preview loads patient-friendly summaries + RRE-90
  await page.getByRole('tab', { name: /My Scans & Reports/ }).click();
  await page.getByRole('button', { name: 'Open demo patient preview' }).click();
  await expect(page.getByText(/90-day preventive risk \(RRE-90\)/).first()).toBeVisible({
    timeout: 15000,
  });

  // 5) Mobile viewport has no horizontal overflow
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
    true,
  );
  expect(errors).toEqual([]);
});
