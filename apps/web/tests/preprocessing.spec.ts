import { expect, test } from '@playwright/test';

test('execute preprocessing pipeline, verify inverse coordinate transform tracking, QC metrics, and map mask to native grid', async ({
  page,
}) => {
  // 1. Authenticate via demo sign-in and retrieve demo study
  await page.goto('/login');
  await page.getByRole('button', { name: 'Enter synthetic demo' }).click();
  await expect(page).toHaveURL(/dashboard/);

  const { items: studies } = await (
    await page.request.get('/api/v1/study-library?q=SYN-001')
  ).json();
  const demoStudy = studies.find((s: { is_demo: boolean }) => s.is_demo);
  expect(demoStudy).toBeTruthy();

  // 2. Open Stroke Intelligence Workspace
  await page.goto(`/workspace/${demoStudy.id}`);
  await expect(page.getByRole('heading', { name: demoStudy.study_code })).toBeVisible({
    timeout: 15_000,
  });

  // 3. Navigate to Preprocessing Pipeline panel
  const prepTab = page.getByRole('tab', { name: /Preprocessing Pipeline/i });
  await expect(prepTab).toBeVisible();
  await prepTab.click();

  // 4. Verify workbench and form are rendered
  const workbench = page.getByTestId('preprocessing-workbench');
  await expect(workbench).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Run Preprocessing Pipeline' })).toBeVisible();

  // 5. Submit preprocessing execution
  const runBtn = page.getByTestId('run-preprocessing-button');
  await expect(runBtn).toBeVisible();
  await runBtn.click();

  // 6. Verify pipeline completes and displays verified geometric integrity badge
  await expect(page.getByText('Verified Geometry (<10⁻⁴ mm error)').first()).toBeVisible({
    timeout: 20_000,
  });
  await expect(page.getByText('Native Acquisition Grid')).toBeVisible();
  await expect(page.getByText('Preprocessed Grid')).toBeVisible();
  await expect(page.getByText('Max Corner Roundtrip Error')).toBeVisible();
  await expect(page.getByText('Quality Control & Signal Statistics')).toBeVisible();

  // 7. Verify inverse map mask button is operational
  const mapBackBtn = page.getByRole('button', { name: 'Map Prediction Mask to Native Grid' });
  await expect(mapBackBtn).toBeVisible();
  await mapBackBtn.click();

  // 8. Verify mapping confirmation with native voxel count
  await expect(page.getByText(/Mask mapped to native grid successfully/i)).toBeVisible({
    timeout: 15_000,
  });
});
