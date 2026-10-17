import { expect, test, type Page } from '@playwright/test';

async function setupBenchmarkData(page: Page) {
  await page.request.post('/api/v1/auth/demo');
  const account = await (await page.request.get('/api/v1/me')).json();
  const project = account.projects[0].id;

  // Ensure dataset source, dataset, case, and snapshot exist
  const source = await (
    await page.request.post('/api/v1/data-sources', {
      data: {
        project_id: project,
        name: 'E2E Benchmark Source',
        license_text: 'Benchmark Research License',
        permission_confirmed: true,
      },
    })
  ).json();

  const dataset = await (
    await page.request.post('/api/v1/datasets', {
      data: {
        project_id: project,
        name: 'E2E Benchmark Dataset',
        source_id: source.id,
        required_sequences: ['DWI'],
      },
    })
  ).json();

  const { items: studies } = await (
    await page.request.get('/api/v1/study-library?q=SYN-001')
  ).json();
  const demoStudy = studies.find((s: { is_demo: boolean }) => s.is_demo);

  await page.request.post(`/api/v1/datasets/${dataset.id}/cases`, {
    data: { study_id: demoStudy.id, split: 'val' },
  });

  const snapshot = await (
    await page.request.post(`/api/v1/datasets/${dataset.id}/snapshots`)
  ).json();

  return { account, project, snapshot, demoStudy };
}

test('create experiment, launch batch benchmark run, inspect leaderboard and per-case drill-down', async ({
  page,
}) => {
  const { snapshot, demoStudy } = await setupBenchmarkData(page);

  await page.goto('/experiments');

  // Verify page title and badges
  await expect(page.getByRole('heading', { name: 'Experiments & Benchmark Lab' })).toBeVisible();
  await expect(page.getByTestId('leaderboard-section')).toBeVisible();

  // Click New Experiment
  await page.getByRole('button', { name: 'New experiment', exact: true }).click();

  // Fill and submit new experiment form
  await page.getByLabel('Experiment name').fill('Automated E2E Benchmark Experiment');
  await page
    .getByLabel('Objective / research question')
    .fill('Evaluate model segmentation consistency on frozen validation cohort');
  await page.getByLabel('Select frozen dataset snapshot').selectOption(snapshot.id);

  await page.getByRole('button', { name: 'Create experiment', exact: true }).click();

  // Run benchmark with fixture model
  const models = await (await page.request.get('/api/v1/models')).json();
  const fixtureModel = models.find((m: { adapter: string }) => m.adapter === 'fixture');

  await page.getByLabel('Select model version').selectOption(fixtureModel.id);
  await page.getByLabel('Evaluation purpose').selectOption('val');

  const runBtn = page.getByRole('button', { name: 'Launch benchmark run', exact: true });
  await expect(runBtn).toBeEnabled();
  await runBtn.click();

  // Active run panel should appear with aggregated metrics
  const activePanel = page.getByTestId('active-run-panel');
  await expect(activePanel).toBeVisible({ timeout: 30_000 });

  await expect(activePanel.getByText('Mean Dice')).toBeVisible();
  await expect(activePanel.getByText('Mean IoU')).toBeVisible();
  await expect(activePanel.getByText('HD95 Distance')).toBeVisible();

  // Per-case breakdown should list the demo study
  await expect(activePanel.getByText(demoStudy.study_code)).toBeVisible();
  await expect(activePanel.getByRole('link', { name: 'Workspace', exact: true })).toBeVisible();

  // Leaderboard should display the completed benchmark run
  const leaderboardTable = page.locator('.leaderboard-table');
  await expect(leaderboardTable).toContainText('Synthetic integration fixture');
  await expect(leaderboardTable).toContainText('1.0000');

  // Export benchmark JSON
  const downloadPromise = page.waitForEvent('download');
  await activePanel.getByRole('button', { name: 'Export benchmark results (JSON)' }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toContain('.json');
});
