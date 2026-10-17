import { expect, test } from '@playwright/test';

test('execute TrustMap uncertainty quantification, post-hoc calibration, reliability diagram, and StrokeLens layer switching', async ({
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

  // 3. Navigate to TrustMap panel
  const trustTab = page.getByRole('tab', { name: /TrustMap/i });
  await expect(trustTab).toBeVisible();
  await trustTab.click();

  // 4. Verify TrustMap workbench and ethics notice are rendered
  const workbench = page.getByTestId('trustmap-panel');
  await expect(workbench).toBeVisible();
  await expect(page.getByText(/Research Use Only/i).first()).toBeVisible();

  // 5. Open configuration drawer and launch calibration run
  const configBtn = page.getByRole('button', { name: /Method & Algorithm/i });
  if (await configBtn.isVisible()) {
    await configBtn.click();
  }

  const launchBtn = page.getByTestId('launch-trustmap-btn');
  if (await launchBtn.isVisible()) {
    await launchBtn.click();
  } else {
    const initialBtn = page.getByTestId('initial-launch-trustmap-btn');
    await expect(initialBtn).toBeVisible();
    await initialBtn.click();
    await page.getByTestId('launch-trustmap-btn').click();
  }

  // 6. Verify run completes and renders analysis cards
  await expect(page.getByRole('heading', { name: /Reliability Diagram/i })).toBeVisible({
    timeout: 25_000,
  });
  await expect(page.getByText(/Lesion Compartment Breakdown/i)).toBeVisible();
  await expect(page.getByText(/High-Confidence Lesion Core/i).first()).toBeVisible();
  await expect(page.getByText(/Ambiguous Penumbra Margin/i).first()).toBeVisible();
  await expect(page.getByText(/Expected Calibration Error/i)).toBeVisible();
  await expect(page.getByText(/Brier Score/i)).toBeVisible();
  await expect(page.getByText(/Optimal Scaling Temperature/i)).toBeVisible();

  // 7. Verify StrokeLens Layer Visualizer toggles
  const probLayerBtn = page.getByTestId('layer-prob-btn');
  await expect(probLayerBtn).toBeVisible();
  await probLayerBtn.click();

  const uncLayerBtn = page.getByTestId('layer-unc-btn');
  await expect(uncLayerBtn).toBeVisible();
  await uncLayerBtn.click();

  const maskLayerBtn = page.getByTestId('layer-mask-btn');
  await expect(maskLayerBtn).toBeVisible();
  await maskLayerBtn.click();
});
