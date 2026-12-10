import { readFile } from 'node:fs/promises';
import { expect, test, type Page } from '@playwright/test';

async function demo(page: Page) {
  await page.request.post('/api/v1/auth/demo');
  const account = await (await page.request.get('/api/v1/me')).json();
  const { items: studies } = await (
    await page.request.get('/api/v1/study-library?q=SYN-001')
  ).json();
  const study = studies.find((s: { is_demo: boolean }) => s.is_demo);
  return { account, study };
}

test('generate and inspect a physical MRI challenge variant with degradation metrics', async ({
  page,
}) => {
  const { study } = await demo(page);
  await page.goto('/lab');

  // Verify page title & badge
  await expect(page.getByRole('heading', { name: 'Model Challenge Lab' })).toBeVisible();

  // Search and select study
  await page
    .getByRole('textbox', { name: 'Search all study codes', exact: true })
    .fill(study.study_code);
  await page.locator('.study-choice-list button').filter({ hasText: study.study_code }).click();

  // Choose recipe
  await page.getByLabel('Challenge perturbation recipe').selectOption('rician_noise');

  // Generate challenge
  const generateBtn = page.getByRole('button', { name: 'Generate challenge variant', exact: true });
  await expect(generateBtn).toBeEnabled();
  await generateBtn.click();

  // Expect active challenge panel to display metrics and viewer
  const activePanel = page.getByTestId('active-challenge-panel');
  await expect(activePanel).toBeVisible({ timeout: 30_000 });

  // Degradation metrics should be rendered
  await expect(activePanel.getByText('Image degradation metrics')).toBeVisible();
  await expect(activePanel.getByText('Peak SNR (PSNR dB)')).toBeVisible();
  await expect(activePanel.getByText('Mean Absolute Error (MAE)')).toBeVisible();

  // Viewer canvas should become ready
  const canvasArea = page.getByTestId('challenge-canvas');
  await expect(canvasArea).toBeVisible();
  await expect(canvasArea).toHaveAttribute('data-ready', 'true', { timeout: 30_000 });

  // Test mode switching in viewer
  await page.getByRole('button', { name: 'Original sequence', exact: true }).click();
  await page.getByRole('button', { name: 'Blend (50 / 50)', exact: true }).click();
  await page.getByRole('button', { name: 'Challenge variant', exact: true }).click();

  // Test slice type switching
  await page.getByRole('button', { name: 'Axial', exact: true }).click();
  await page.getByRole('button', { name: 'Multiplanar', exact: true }).click();

  // Verify export button is functional and strips signed URLs
  const downloadPromise = page.waitForEvent('download');
  await page
    .getByRole('button', { name: 'Export challenge record (JSON)', exact: true })
    .first()
    .click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toContain('.json');
  const downloadedPath = await download.path();
  expect(downloadedPath).toBeTruthy();
  const exportedJson = await readFile(downloadedPath!, 'utf-8');
  expect(exportedJson).not.toContain('access=');

  // Evaluate model robustness directly on the perturbed volume
  const evalRobustnessBtn = page.getByTestId('evaluate-challenge-robustness-btn');
  await expect(evalRobustnessBtn).toBeEnabled();
  await evalRobustnessBtn.click();
  await expect(
    page.getByTestId('challenge-robustness-card').getByText('Synthetic fixture', { exact: true }),
  ).toBeVisible({ timeout: 20_000 });

  // Verify saved in history list
  await expect(page.locator('.research-list-item').first()).toContainText('DWI');
});
