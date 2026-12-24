import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import { chromium } from 'playwright-core';

const appUrl = process.env.THERMOGUARD_FRONTEND_URL ?? 'http://127.0.0.1:5174';
const screenshotDir = process.env.THERMOGUARD_SCREENSHOT_DIR ?? 'D:\\Thermoguard AI\\.phase15-validation\\screenshots';
const desktop = { width: 1440, height: 1000 };
const mobile = { width: 390, height: 844 };

test('real dashboard pages and primary interactions', { timeout: 120_000 }, async () => {
  await fs.mkdir(screenshotDir, { recursive: true });
  const browser = await chromium.launch({
    executablePath: process.env.CHROME_PATH ?? 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    headless: true,
    args: ['--no-sandbox'],
  });
  const page = await browser.newPage({ viewport: desktop });
  const pageErrors = [];
  const failedRequests = [];
  const httpErrors = [];
  const initialApiRequests = [];
  let captureInitialApiRequests = true;
  page.on('pageerror', error => pageErrors.push(error.message));
  page.on('request', request => {
    if (captureInitialApiRequests && request.url().includes('/api/v1/')) initialApiRequests.push(request.url());
  });
  page.on('requestfailed', request => failedRequests.push(`${request.url()} ${request.failure()?.errorText}`));
  page.on('response', response => {
    if (response.status() >= 400) httpErrors.push({ status: response.status(), url: response.url() });
  });
  try {
    const initialLoadStart = performance.now();
    const response = await page.goto(appUrl, { waitUntil: 'networkidle' });
    const initialLoadMs = Number((performance.now() - initialLoadStart).toFixed(1));
    captureInitialApiRequests = false;
    assert.equal(response.status(), 200);
    assert.ok(initialApiRequests.length <= 10, `initial overview should not fetch every page's reports (${initialApiRequests.length} requests)`);
    await page.getByRole('heading', { name: 'Energy system overview' }).waitFor();
    assert.doesNotMatch(await page.locator('#root').innerText(), /Synthetic scenario KPIs|Scenario energy comparison|DIGITAL_TWIN_SYNTHETIC/);
    assert.match(await page.locator('.metric-grid').first().innerText(), /Unavailable/);
    assert.match(await page.locator('#root').innerText(), /Latest stored/);
    await page.getByText('API/database health: ok / ok').waitFor();
    await page.screenshot({ path: `${screenshotDir}\\overview-desktop.png`, fullPage: true });
    const transitionMs = {};
    const navigate = async (label, heading) => {
      const start = performance.now();
      await page.locator('.sidebar nav').getByRole('button', { name: label, exact: true }).click();
      await page.getByRole('heading', { name: heading }).waitFor();
      transitionMs[label] = Number((performance.now() - start).toFixed(1));
    };

    await navigate('SteamGuard', 'Anomalies & sensor health');
    await page.getByText('Candidate detections are not confirmed failures.', { exact: false }).waitFor();
    assert.match(await page.locator('#root').innerText(), /Candidate detections are not confirmed failures\./);
    const steamIntroSelect = page.locator('.page-intro select');
    await steamIntroSelect.selectOption('completed');
    await page.getByText('REAL_MEASURED', { exact: false }).first().waitFor();
    const steamFilterPanel = page.locator('.panel').filter({ hasText: 'Event filters' });
    const steamSeriesSelect = steamFilterPanel.locator('select').first();
    await steamSeriesSelect.waitFor();
    const steamSignalOptions = await steamSeriesSelect.locator('option').evaluateAll(options => options.map(option => option.value).filter(value => value && value !== 'all'));
    if (steamSignalOptions.length > 0) {
      await steamSeriesSelect.selectOption(steamSignalOptions[0]);
      await page.locator('.panel').filter({ hasText: 'Selected operational signal' }).waitFor();
    } else {
      assert.equal(await steamSeriesSelect.inputValue(), 'all');
      await page.getByText('Select a signal to chart').waitFor();
    }
    await page.locator('input[type="date"]').nth(1).fill('2000-01-01');
    await page.getByText('No events returned').first().waitFor();
    await page.locator('input[type="date"]').nth(1).fill('');
    const eventRow = page.locator('.tables-grid tbody tr').first();
    if (await eventRow.count()) {
      await eventRow.click();
      await page.getByText('Method:', { exact: false }).first().waitFor();
    }
    await page.screenshot({ path: `${screenshotDir}\\steamguard-desktop.png`, fullPage: true });

    await navigate('ThermoSync', 'Heat source-to-load matching');
    await page.getByRole('heading', { name: 'Measured inventory' }).waitFor();
    await page.getByText('No verified measured heat sources').waitFor();
    await page.getByText('No verified measured thermal loads').waitFor();
    await page.getByText('Plant recovery potential').waitFor();
    assert.doesNotMatch(await page.locator('#root').innerText(), /DIGITAL_TWIN_SYNTHETIC|Illustrative heat source|Scenario recoverable power/);
    await page.screenshot({ path: `${screenshotDir}\\thermosync-desktop.png`, fullPage: true });

    await navigate('Demand forecasting', 'Thermal demand forecasting');
    await page.getByText('INSUFFICIENT_VERIFIED_TARGET').first().waitFor();
    await page.getByText('MODEL_PREDICTION_AVAILABLE', { exact: false }).waitFor().catch(() => {});
    assert.doesNotMatch(await page.locator('#root').innerText(), /LBNL simulated boiler benchmark|SIMULATED_BENCHMARK/);
    const sourceModelSelector = page.getByRole('combobox', { name: 'Source forecast dataset and model' });
    assert.equal(await sourceModelSelector.locator('option[value="openml_steam_output_flow_1step"]').count(), 1);
    assert.equal(await sourceModelSelector.locator('option[value="uci_electricity_usage_1step"]').count(), 1);
    const uciInferenceRequest = page.waitForRequest(request => request.url().includes('/models/forecast/uci_electricity_usage_1step/next?horizon_minutes=15'));
    await sourceModelSelector.selectOption('uci_electricity_usage_1step');
    await uciInferenceRequest;
    const openmlInferenceRequest = page.waitForRequest(request => request.url().includes('/models/forecast/openml_steam_output_flow_1step/next?horizon_minutes=1'));
    await sourceModelSelector.selectOption('openml_steam_output_flow_1step');
    await openmlInferenceRequest;
    assert.match(await page.locator('#root').innerText(), /This source series is not plant steam demand or thermal demand/);
    await page.screenshot({ path: `${screenshotDir}\\forecasting-desktop.png`, fullPage: true });

    await navigate('Optimisation', 'Joint thermal optimisation');
    await page.getByRole('heading', { name: 'Real-measured optimisation' }).waitFor();
    assert.equal(await page.getByRole('button', { name: 'Run measured optimisation' }).isDisabled(), true);
    await page.getByText('Measured optimisation unavailable').waitFor();
    assert.doesNotMatch(await page.locator('#root').innerText(), /Run synthetic scenario|Scenario comparison|Recovery-enabled external/);
    await page.screenshot({ path: `${screenshotDir}\\optimisation-desktop.png`, fullPage: true });

    await navigate('Data quality', 'Data quality & provenance');
    const dataSelectors = page.locator('.panel').filter({ hasText: 'Inspect a verified variable' }).locator('select');
    await dataSelectors.nth(0).selectOption('uci_steel');
    await dataSelectors.nth(1).selectOption('electricity_energy_consumption');
    await page.getByText('Industrial electricity consumption', { exact: false }).waitFor();
    await page.screenshot({ path: `${screenshotDir}\\data-quality-desktop.png`, fullPage: true });

    await navigate('Performance', 'Performance monitoring');
    await page.getByText('HISTORICAL BENCHMARK', { exact: false }).first().waitFor();
    await page.getByText('318.4 ms', { exact: false }).waitFor();
    await page.getByText('LIVE MEASUREMENT UNAVAILABLE', { exact: false }).waitFor();
    await page.getByText('Cached bundles', { exact: false }).waitFor().catch(() => {});
    await page.getByText('Model cache:', { exact: false }).waitFor();
    await page.waitForFunction(() => document.querySelectorAll('.chart-wrap .recharts-bar-rectangle').length >= 12);
    await page.screenshot({ path: `${screenshotDir}\\performance-desktop.png`, fullPage: true });

    await navigate('AI Copilot', 'ThermoGuard Copilot');
    await page.locator('#copilot-question').fill('List the audited datasets and provenance');
    await page.getByRole('button', { name: 'Ask Copilot' }).click();
    await page.locator('code').filter({ hasText: 'zenodo_ies' }).waitFor();
    await page.waitForFunction(() => [...document.querySelectorAll('form button')].some(button => button.textContent.includes('Ask Copilot') && !button.disabled));
    assert.equal(await page.locator('.whatif-toggle').count(), 0, 'synthetic what-if controls must not be present');
    assert.doesNotMatch(await page.locator('#root').innerText(), /DIGITAL_TWIN_SYNTHETIC|SYNTHETIC_WHAT_IF/);
    await page.screenshot({ path: `${screenshotDir}\\copilot-desktop.png`, fullPage: true });

    await navigate('Digital twin', 'Historical measured source records');
    assert.match(await page.locator('#root').innerText(), /not connected-plant telemetry|not customer-plant assets/i);
    await page.getByText('No verified live plant telemetry connection', { exact: false }).waitFor();
    assert.doesNotMatch(await page.locator('#root').innerText(), /DIGITAL_TWIN_SYNTHETIC|Synthetic scenario|modeled/);
    await page.screenshot({ path: `${screenshotDir}\\digital-twin-desktop.png`, fullPage: true });

    await page.getByRole('button', { name: 'Refresh reports' }).click();
    await page.getByRole('heading', { name: 'Historical measured source records' }).waitFor();

    await page.setViewportSize(mobile);
    await page.locator('.sidebar nav .nav-item').nth(6).click();
    await page.getByRole('heading', { name: 'Performance monitoring' }).waitFor();
    await page.waitForFunction(() => document.querySelectorAll('.chart-wrap .recharts-bar-rectangle').length >= 12);
    const performanceMobileWidth = await page.evaluate(() => ({ innerWidth: window.innerWidth, scrollWidth: document.documentElement.scrollWidth }));
    assert.ok(performanceMobileWidth.scrollWidth <= performanceMobileWidth.innerWidth, `mobile Performance horizontal overflow: ${JSON.stringify(performanceMobileWidth)}`);
    await page.screenshot({ path: `${screenshotDir}\\performance-mobile.png`, fullPage: true });
    const mobileNavStart = performance.now();
    await page.locator('.sidebar nav .nav-item').first().click();
    await page.getByRole('heading', { name: 'Energy system overview' }).waitFor();
    transitionMs['System overview mobile'] = Number((performance.now() - mobileNavStart).toFixed(1));
    const widthCheck = await page.evaluate(() => ({ innerWidth: window.innerWidth, scrollWidth: document.documentElement.scrollWidth }));
    const overflowElements = await page.evaluate(() =>
      [...document.querySelectorAll('body *')]
        .map(el => {
          const r = el.getBoundingClientRect();
          return {
            tag: el.tagName,
            className: typeof el.className === 'string' ? el.className : '',
            left: Math.round(r.left),
            right: Math.round(r.right),
            width: Math.round(r.width),
            scrollWidth: el.scrollWidth,
            text: (el.innerText || '').slice(0, 70)
          };
        })
        .filter(el => el.right > window.innerWidth + 1 && el.width > 0)
        .sort((a, b) => b.right - a.right)
        .slice(0, 15)
    );
    console.log('SYSTEM OVERVIEW MOBILE OVERFLOW:', JSON.stringify(overflowElements, null, 2));
    assert.ok(widthCheck.scrollWidth <= widthCheck.innerWidth, `mobile horizontal overflow: ${JSON.stringify(widthCheck)}`);
    await page.screenshot({ path: `${screenshotDir}\\overview-mobile.png`, fullPage: true });

    assert.deepEqual(pageErrors, [], `uncaught page errors: ${pageErrors.join('; ')}`);
    assert.deepEqual(failedRequests, [], `failed network requests: ${failedRequests.join('; ')}`);
    const unexpected = httpErrors.filter(item => item.status !== 503 && !item.url.endsWith('/favicon.ico'));
    assert.deepEqual(unexpected, [], `unexpected HTTP errors: ${JSON.stringify(unexpected)}`);
    console.log(JSON.stringify({ pages: 9, initialLoadMs, initialApiRequestCount: initialApiRequests.length, viewport: desktop, mobile: widthCheck, performanceMobile: performanceMobileWidth, transitionMs, expectedApiErrors: httpErrors.filter(x => x.status === 503), screenshots: screenshotDir }, null, 2));
  } finally {
    await browser.close();
  }
});
