import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { chromium } from 'playwright-core';

const base = new URL('../', import.meta.url);
const fixture = JSON.parse(await readFile(new URL('data/demo.json', base), 'utf8'));
const opening = JSON.parse(await readFile(new URL('build/site/opening.json', base), 'utf8')).entries;
const directory = process.argv[2] || '.evidence/browser';
const browsers = [
  process.env.CHROME_BIN,
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/usr/bin/google-chrome',
  '/usr/bin/chromium',
];
const executablePath = browsers.find(path => path && existsSync(path));
const started = performance.now();
const steps = [];
const errors = [];
let browser;
let port;
await mkdir(directory, { recursive: true });
const server = spawn(process.env.PYTHON || 'python3', [
  '-u', '-m', 'http.server', '0', '--bind', '127.0.0.1', '--directory', 'build/site',
], { cwd: base, stdio: ['ignore', 'pipe', 'pipe'] });

async function capture(label, operation) {
  const time = performance.now();
  await operation();
  steps.push({ label, pass: true, milliseconds: Math.round(performance.now() - time) });
  console.log('Browser check passed: ' + label);
}

async function expectText(page, selector, value) {
  await page.waitForFunction(([selector, value]) => document.querySelector(selector)?.textContent.includes(value), [selector, value]);
}

async function importMoves(page, value) {
  await page.locator('#import-button').click();
  await page.locator('#import-text').fill(value);
  await page.getByRole('button', { name: 'Load position' }).click();
}

async function noOverflow(page) {
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
}

async function measureMobileBudget(page, context) {
  const session = await context.newCDPSession(page);
  const cases = [{ moves: '2', score: 1 }, { moves: fixture.moves, score: 2 }, { moves: '44', score: 2 }];
  const samples = [];
  for (const rate of [1, 4]) {
    await session.send('Emulation.setCPUThrottlingRate', { rate });
    for (const profile of ['solver', 'analysis']) {
      const rows = await page.evaluate(async ({ cases, profile }) => {
        const engine = new Worker('./engine.js', { type: 'module' });
        const rows = [];
        try {
          for (const { moves } of cases) {
            const start = performance.now();
            const answer = await new Promise((resolve, reject) => {
              engine.onmessage = event => event.data.error ? reject(new Error(event.data.error)) : resolve(event.data.answer);
              engine.onerror = reject;
              engine.postMessage({ id: rows.length + 1, profile, moves });
            });
            rows.push({ moves, elapsed_ms: performance.now() - start, answer });
          }
          return rows;
        } finally {
          engine.terminate();
        }
      }, { cases, profile });
      for (const [i, row] of rows.entries()) {
        assert(row.answer.lo <= cases[i].score && row.answer.hi >= cases[i].score);
        samples.push({ rate, profile, ...row });
      }
    }
  }
  await session.detach();
  return { environment: 'Chrome mobile emulation', viewport: [390, 844], samples };
}

try {
  port = await new Promise((resolve, reject) => {
    const timeout = setTimeout(() => reject(new Error('local server did not start')), 10_000);
    server.stdout.on('data', bytes => {
      const found = /port (\d+)/.exec(bytes.toString());
      if (found) {
        clearTimeout(timeout);
        resolve(Number(found[1]));
      }
    });
    server.on('error', reject);
    server.on('exit', code => reject(new Error(`local server exited ${code}`)));
  });
  browser = await chromium.launch({ executablePath, headless: true });
  const desktop = await browser.newContext({ viewport: { width: 1440, height: 1100 }, acceptDownloads: true });
  const page = await desktop.newPage();
  page.on('pageerror', error => errors.push(error.message));
  const origin = `http://127.0.0.1:${port}`;
  await page.goto(origin);
  await capture('keyboard play as Ruby', async () => {
    await page.locator('.column[data-column="4"]').focus();
    await page.keyboard.press('ArrowRight');
    assert.equal(await page.locator(':focus').getAttribute('data-column'), '5');
    await page.keyboard.press('Enter');
    await expectText(page, '#move-count', 'Move 2');
    assert.equal(await page.locator('.column[data-column="5"] .first').count(), 1);
  });
  await capture('branch, export, reload, and keep both futures', async () => {
    await page.locator('#start').click();
    await page.locator('#resume').click();
    await page.keyboard.press('1');
    await expectText(page, '#move-count', 'Move 2');
    await page.locator('#start').click();
    assert.equal(await page.locator('#branches button').count(), 2);
    const downloaded = page.waitForEvent('download');
    await page.locator('#export').click();
    const file = await downloaded;
    const game = JSON.parse(await readFile(await file.path(), 'utf8'));
    assert(game.nodes.includes('1') && game.nodes.includes('5'));
    await page.reload();
    assert.equal(await page.locator('#branches button').count(), 2);
  });
  await capture('play second and inspect every certified opening reply', async () => {
    await page.locator('#level').selectOption('solver');
    await page.locator('#amber').click();
    await page.locator('#new-button').click();
    await expectText(page, '#move-count', 'Move 1');
    await expectText(page, '#analysis-text', 'proved optimal');
    assert.equal(await page.locator('.column[data-column="4"] .first').count(), 1);
    await page.keyboard.press('3');
    await expectText(page, '#move-count', 'Move 3');
    for (const moves of '1234567') {
      assert(opening[moves], `Missing certificate for first drop ${moves}`);
      await importMoves(page, moves);
      await page.locator('#analyze').click();
      await expectText(page, '#analysis-status', 'Exact value');
      await expectText(page, '#analysis-text', `Optimal column ${opening[moves].candidate}`);
      await expectText(page, '#analysis-text', 'Opening certificate');
    }
    await page.locator('#proof-button').click();
    await expectText(page, '#proof-position', '7');
    await page.getByRole('button', { name: `Column ${opening['7'].candidate}`, exact: true }).click();
    await expectText(page, '#proof-position', `7${opening['7'].candidate}`);
    await page.keyboard.press('Escape');
  });
  await capture('reject a post-terminal move and recover', async () => {
    await importMoves(page, '12121212');
    await expectText(page, '#import-error', 'follows a win');
    await page.locator('#import-text').fill(fixture.moves);
    await page.getByRole('button', { name: 'Load position' }).click();
    await expectText(page, '#move-count', 'Move 28');
    await expectText(page, '#turn', 'Reviewing');
  });
  await capture('resolve the midgame and step its proof', async () => {
    await page.locator('#analyze').click();
    await expectText(page, '#analysis-status', 'Exact value');
    await expectText(page, '#analysis-text', 'Optimal column 6');
    await expectText(page, '#analysis-text', 'Win in 13 plies');
    await page.screenshot({ path: `${directory}/desktop.png`, fullPage: true });
    await page.locator('#proof-button').click();
    await page.locator('#proof-choices button').first().click();
    await expectText(page, '#proof-position', fixture.moves + '6');
    await page.locator('#proof-back').click();
    assert.equal(await page.locator('#proof-position').textContent(), fixture.moves);
    await page.keyboard.press('Escape');
    const nativeReceipt = `${directory}/query-receipt.json`;
    const python = process.env.PYTHON || 'python3';
    const collect = spawnSync(python, ['tools/query_receipt.py', 'collect', fixture.moves, nativeReceipt],
                              { cwd: base, encoding: 'utf8', timeout: 30000 });
    assert.equal(collect.status, 0, collect.stderr);
    const explain = spawnSync(python, ['tools/query_receipt.py', 'explain', nativeReceipt],
                              { cwd: base, encoding: 'utf8', timeout: 30000 });
    assert.equal(explain.status, 0, explain.stderr);
    const report = JSON.parse(explain.stdout);
    await writeFile(`${directory}/query-explanation.json`, explain.stdout);
    await page.locator('#query-report-button').click();
    await expectText(page, '#query-report-dialog', 'not independently verified in this browser');
    await page.locator('#query-report-text').fill(explain.stdout);
    await page.getByRole('button', { name: 'Inspect report', exact: true }).click();
    await expectText(page, '#query-report-summary', 'Column 6: recorded optimal claim');
    assert.equal(await page.locator('#query-report-rows li').count(), report.alternatives.length+1);
    await expectText(page, '#query-report-rows', 'Root: 2 to 2');
    const wrong = { ...report, moves:'4' };
    await page.locator('#query-report-text').fill(JSON.stringify(wrong));
    await page.getByRole('button', { name: 'Inspect report', exact: true }).click();
    await expectText(page, '#query-report-error', 'different witness');
    assert.equal(await page.locator('#query-report-rows li').count(),0);
    const tampered = structuredClone(report);
    tampered.root.range = [3,3];
    await page.locator('#query-report-text').fill(JSON.stringify(tampered));
    await page.getByRole('button', { name: 'Inspect report', exact: true }).click();
    await expectText(page, '#query-report-error', 'Threshold does not match');
    await page.locator('#query-report-close').click();

  });
  await capture('cancel a worker and recover with a bounded reply', async () => {
    await importMoves(page, '44');
    await page.locator('#analyze').click();
    await expectText(page, '#analysis-status', 'Searching');
    await page.locator('#analyze').click();
    await expectText(page, '#analysis-status', 'Ready');
    await page.locator('#analyze').click();
    await expectText(page, '#analysis-status', 'Bounded');
  });
  await capture('reject a terminal board drop and resize cleanly', async () => {
    await importMoves(page, '1212121');
    await expectText(page, '#turn', 'Ruby wins');
    await page.keyboard.press('7');
    await expectText(page, '#move-count', 'Move 7');
    await page.setViewportSize({ width: 760, height: 850 });
    await noOverflow(page);
    await page.setViewportSize({ width: 360, height: 800 });
    await noOverflow(page);
  });
  await capture('resume a pending analysis on the engine turn', async () => {
    const controlled = await browser.newContext();
    try {
      // Keep the analysis deliberately outstanding. Bot searches use the real worker.
      await controlled.addInitScript(() => {
        const NativeWorker = window.Worker;
        window.workerProfiles = [];
        window.Worker = class extends NativeWorker {
          postMessage(message, ...rest) {
            window.workerProfiles.push(message.profile);
            if (message.profile === 'analysis') return;
            return super.postMessage(message, ...rest);
          }
        };
      });
      const review = await controlled.newPage();
      await review.goto(origin);
      await importMoves(review, '4');
      await review.locator('#analyze').click();
      await expectText(review, '#analysis-status', 'Searching');
      await review.locator('#resume').click();
      assert.deepEqual(await review.evaluate(() => window.workerProfiles), ['analysis', 'club']);
      await expectText(review, '#move-count', 'Move 2');
      // Human turn: keep the analysis until a real move supersedes it.
      await importMoves(review, '');
      await review.locator('#analyze').click();
      await review.locator('#resume').click();
      assert.deepEqual(await review.evaluate(() => window.workerProfiles), ['analysis', 'club', 'analysis']);
      await expectText(review, '#analysis-status', 'Searching');
      await review.keyboard.press('4');
      assert.deepEqual(await review.evaluate(() => window.workerProfiles), ['analysis', 'club', 'analysis', 'club']);
      await expectText(review, '#move-count', 'Move 2');
    } finally {
      await controlled.close();
    }
  });
  const phone = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  const mobile = await phone.newPage();
  mobile.on('pageerror', error => errors.push(error.message));
  await mobile.goto(origin);
  await capture('tap, confirm reply, and inspect a mobile layout', async () => {
    await mobile.locator('.column[data-column="4"]').tap();
    await expectText(mobile, '#move-count', 'Move 2');
    await mobile.locator('.column[data-column="4"]').tap();
    await expectText(mobile, '#move-count', 'Move 4');
    await noOverflow(mobile);
    await mobile.screenshot({ path: `${directory}/mobile.png`, fullPage: true });
  });
  const mobileBudget = await measureMobileBudget(mobile, phone);
  await writeFile(`${directory}/mobile-budget.json`, JSON.stringify(mobileBudget, null, 2) + '\n');
  assert.deepEqual(errors, []);
  await writeFile(`${directory}/browser.json`, JSON.stringify({
    schema: 1, passed: true, engine: browser.version(), platform: process.platform, arch: process.arch,
    desktop: [1440, 1100], mobile: [390, 844], errors, steps,
    milliseconds: Math.round(performance.now() - started),
  }, null, 2) + '\n');
} finally {
  await browser?.close();
  server.kill('SIGTERM');
}
