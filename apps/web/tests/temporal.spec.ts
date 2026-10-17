import { test, expect } from '@playwright/test';

test('execute longitudinal lesion evolution analysis, volume delta tracking, and 3D evolution map visualization', async ({
  page,
}) => {
  // 1. Authenticate with Demo session
  const authRes = await page.request.post('http://127.0.0.1:8000/api/v1/auth/demo');
  expect(authRes.ok()).toBeTruthy();

  // 2. Navigate to Comparisons page
  await page.goto('/comparisons');
  await expect(page).toHaveTitle(/NeuroStroke AI/i);

  // 3. Switch to Longitudinal Follow-up & Lesion Evolution sub-tab
  const temporalTab = page.getByRole('button', {
    name: /Longitudinal Follow-up & Lesion Evolution/i,
  });
  await expect(temporalTab).toBeVisible();
  await temporalTab.click();

  // 4. Verify Temporal Workbench renders
  await expect(page.getByTestId('temporal-workbench')).toBeVisible();
  await expect(
    page.getByRole('heading', { name: /Longitudinal Follow-up & Lesion Evolution/i }),
  ).toBeVisible();

  // 5. Open launcher if not already opened
  const launchBtn = page.getByRole('button', { name: /Launch Longitudinal Analysis/i });
  await expect(launchBtn).toBeVisible();
  await launchBtn.click();

  // 6. Fill out launcher form and submit
  const submitBtn = page.getByRole('button', { name: /Launch Longitudinal Analysis/i }).last();
  await expect(submitBtn).toBeVisible();
  await submitBtn.click();

  // 7. Verify analysis completes and displays trajectory & metrics
  await expect(page.getByText(/Evolution Trajectory/i)).toBeVisible({ timeout: 25_000 });
  await expect(page.getByText(/Progression Rate/i)).toBeVisible();
  await expect(page.getByText(/Persistent Ischemic Core/i)).toBeVisible();
  await expect(page.getByText(/Expansion \/ Contraction/i)).toBeVisible();
  await expect(page.getByText(/Volumetric Compartment Shift/i)).toBeVisible();
  await expect(page.getByText(/Spatial Overlap \(Dice Coefficient\)/i)).toBeVisible();

  // 8. Verify 3D Evolution Map section and Canvas
  await expect(page.getByRole('heading', { name: /3D Evolution Map/i })).toBeVisible();
  await expect(page.getByTestId('temporal-niivue-canvas')).toBeVisible();
  await expect(page.getByText('Persistent Core (1)')).toBeVisible();
  await expect(page.getByText('New Expansion (2)')).toBeVisible();
  await expect(page.getByText('Contraction / Clearance (3)')).toBeVisible();

  // 9. Verify Download NIfTI button is ready
  await expect(page.getByRole('link', { name: /Download NIfTI/i })).toBeVisible();

  // 10. Verify workspace direct link
  await page.goto('/workspace');
  const wsBtn = page.getByRole('link', { name: /Longitudinal Evolution \(R14\)/i });
  await expect(wsBtn).toBeVisible();
  await wsBtn.click();
  await expect(page).toHaveURL(/\/comparisons/);
});
