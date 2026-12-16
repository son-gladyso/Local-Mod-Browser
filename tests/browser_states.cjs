'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const base = new URL(process.argv[2]);
assert.equal(base.hostname, '127.0.0.1');
const artifacts = process.env.MOD_BROWSER_QA_OUTPUT;
if (artifacts) fs.mkdirSync(artifacts, {recursive: true});

async function check(browser, width, height) {
  const page = await browser.newPage({viewport: {width, height}});
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
  page.setDefaultTimeout(10000);
  const shot = async name => {
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false, name);
    if (artifacts) await page.screenshot({path: path.join(artifacts, name + '-' + width + '.png')});
  };
  let mode = 'empty';
  let release;
  const waiting = new Promise(resolve => { release = resolve; });
  const reply = (route, data) => route.fulfill({json:{ok:true,data}});
  const fail = route => route.fulfill({json:{ok:false,error:{message:'synthetic offline'}}});
  await page.route('**/*', async route => {
    const url = new URL(route.request().url());
    if (url.origin !== base.origin) return route.abort();
    if (mode === 'startup' && url.pathname === '/api/bootstrap') return fail(route);
    if (mode === 'empty' && url.pathname === '/api/games') return reply(route, []);
    if (url.pathname === '/api/mods') {
      if (mode === 'error') return fail(route);
      if (mode === 'empty') {
        await waiting;
        return reply(route, {items:[],page:1,pages:1,total:0});
      }
    }
    return route.continue();
  });

  await page.goto(base.href);
  assert.equal(new URL(page.url()).origin, base.origin);
  assert.match(await page.title(), /MOD 浏览器/);
  assert.equal(await page.locator('vite-error-overlay, nextjs-portal').count(), 0);
  await page.locator('#games button').first().waitFor({state:'attached'});
  const summary = page.locator('#resultSummary[role=status]');
  assert.match(await summary.innerText(), /正在读取/);
  assert.equal(await page.locator('#cards').getAttribute('aria-busy'), 'true');
  await shot('loading');
  release();
  await page.locator('#emptySettings').waitFor();
  assert.match(await page.locator('#emptyHelp').innerText(), /data\/sources\.json.*catalog-data\.json/);
  assert.equal(await page.locator('#emptyClear').isVisible(), false);
  await shot('first-run');
  await page.locator('#emptySettings').press('Enter');
  await page.locator('#reindex:focus').waitFor();
  mode = 'normal';
  await page.goto(new URL('/?view=browse', base).href);
  await page.locator('.card').first().waitFor();
  await page.locator('#search').fill('synthetic_no_matching_title');
  await page.locator('#emptyClear').waitFor();
  await shot('filtered');
  await page.locator('#emptyClear').press('Enter');
  await page.locator('.card').first().waitFor();
  assert.equal(await page.locator('#search').inputValue(), '');
  assert.equal(await page.locator('#search:focus').count(), 1);
  mode = 'error';
  await page.locator('#search').fill('retain-this-search');
  await page.locator('#browseProblem[role=alert]').waitFor();
  assert.equal(await page.locator('#cards').getAttribute('aria-busy'), 'false');
  assert.equal(await page.locator('.card').count(), 0);
  await shot('read-error');
  mode = 'normal';
  await page.locator('#retryBrowse').press('Enter');
  await page.locator('#emptyClear').waitFor();
  assert.equal(await page.locator('#search').inputValue(), 'retain-this-search');
  assert.equal(await page.locator('#resultSummary:focus').count(), 1);
  assert.equal(await page.locator('#browseFailure').isVisible(), false);
  mode = 'startup';
  await page.reload();
  await page.locator('#retryBrowse').waitFor();
  assert.match(await page.locator('#browseProblem').innerText(), /本地服务/);
  mode = 'normal';
  await page.locator('#retryBrowse').press('Enter');
  await page.locator('#cards[aria-busy=false]').waitFor({state:'attached'});
  assert.equal(await page.locator('#browseFailure').isVisible(), false);
  assert.deepEqual(errors, []);
  console.log(width, height, 'OK: loading, setup, keyboard, filter reset, retry, reload, no overflow or console errors');
  await page.close();
}

(async () => {
  const browser = await chromium.launch({channel:process.env.PLAYWRIGHT_CHANNEL || undefined, headless:true});
  try {
    console.log('Loopback', base.origin, browser.version());
    await check(browser, 1366, 850);
    await check(browser, 390, 844);
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
