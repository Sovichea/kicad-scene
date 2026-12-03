// Local static hosting and browser interaction evidence using installed Chrome.
import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';

const playwright = await import(process.env.PLAYWRIGHT_CORE_PATH ? pathToFileURL(process.env.PLAYWRIGHT_CORE_PATH).href : 'playwright-core');
const {chromium} = playwright;

const [url, outDir, chromePath] = process.argv.slice(2);
if (!url || !outDir || !chromePath) throw new Error('usage: node browser_test.mjs URL OUT_DIR CHROME_PATH');
await fs.mkdir(outDir, {recursive: true});

const browser = await chromium.launch({executablePath: chromePath, headless: true});
const report = {schema: 'library-browser-validation/1', url, desktop: {}, mobile: {}, console: [], errors: []};

async function download(page, selector) {
  const [item] = await Promise.all([page.waitForEvent('download'), page.click(selector)]);
  const file = await item.path();
  if (!file) throw new Error('download path is unavailable');
  return {name: item.suggestedFilename(), text: await fs.readFile(file, 'utf8')};
}

async function run(viewport, label, screenshot) {
  const context = await browser.newContext({viewport, deviceScaleFactor: 1, permissions: ['clipboard-read', 'clipboard-write']});
  const page = await context.newPage();
  const consoleErrors = [];
  page.on('console', message => { if (message.type() === 'error') consoleErrors.push(message.text()); });
  page.on('pageerror', error => consoleErrors.push(String(error)));
  await page.goto(url, {waitUntil: 'networkidle'});
  await page.waitForFunction(() => document.querySelector('#catalog-version')?.textContent && !document.querySelector('#catalog-version').textContent.includes('Loading'), null, {timeout: 30000});
  await page.waitForSelector('#results .result', {timeout: 30000});
  const initial = await page.evaluate(() => ({
    version: document.querySelector('#catalog-version')?.textContent,
    footer: document.querySelector('#footer-id')?.textContent,
    resultCount: document.querySelectorAll('#results .result').length,
    status: document.querySelector('#status')?.textContent,
    page: document.querySelector('.pager .muted')?.textContent,
    resources: performance.getEntriesByType('resource').map(entry => ({name: entry.name, transferSize: entry.transferSize, encodedBodySize: entry.encodedBodySize, decodedBodySize: entry.decodedBodySize, duration: entry.duration})),
  }));
  await page.click('#next-page');
  await page.waitForFunction(() => document.querySelector('#status')?.textContent?.startsWith('51-'), null, {timeout: 30000});
  const nextPage = await page.evaluate(() => ({
    status: document.querySelector('#status')?.textContent,
    page: document.querySelector('.pager .muted')?.textContent,
    first: document.querySelector('#results .result .id')?.textContent,
  }));
  await page.click('#prev-page');
  await page.waitForFunction(() => document.querySelector('#status')?.textContent?.startsWith('1-'), null, {timeout: 30000});
  await page.click('.tab[data-kind="footprint"]');
  await page.fill('#search', 'resistor 0603');
  await page.waitForFunction(() => document.querySelector('#results .result .id')?.textContent?.startsWith('Resistor_SMD:R_0603'), null, {timeout: 30000});
  await page.waitForTimeout(200);
  const search = await page.evaluate(() => ({
    resultCount: document.querySelectorAll('#results .result').length,
    first: [...document.querySelectorAll('#results .result .id')].slice(0, 5).map(node => node.textContent),
    status: document.querySelector('#status')?.textContent,
  }));
  await page.click('#results .result');
  await page.waitForFunction(() => document.querySelector('#detail h2')?.textContent?.startsWith('Resistor_SMD:R_0603'), null, {timeout: 30000});
  await page.waitForSelector('#preview svg', {timeout: 30000});
  const detail = await page.evaluate(() => ({
    title: document.querySelector('#detail h2')?.textContent,
    pinRows: document.querySelectorAll('#detail table tbody tr').length,
    hasSvg: !!document.querySelector('#preview svg'),
    resources: performance.getEntriesByType('resource').map(entry => ({name: entry.name, transferSize: entry.transferSize, encodedBodySize: entry.encodedBodySize, decodedBodySize: entry.decodedBodySize, duration: entry.duration})),
  }));
  const footprintExport = await download(page, '#export-native');
  await page.click('.tab[data-kind="symbol"]');
  await page.fill('#search', 'ATmega328P-P');
  await page.waitForFunction(() => document.querySelector('#results .result .id')?.textContent === 'MCU_Microchip_ATmega:ATmega328P-P', null, {timeout: 30000});
  await page.waitForTimeout(200);
  await page.click('#results .result');
  await page.waitForFunction(() => document.querySelector('#detail h2')?.textContent === 'MCU_Microchip_ATmega:ATmega328P-P', null, {timeout: 30000});
  await page.waitForSelector('#preview svg', {timeout: 30000});
  const second = await page.evaluate(() => ({
    title: document.querySelector('#detail h2')?.textContent,
    pinRows: document.querySelectorAll('#detail table tbody tr').length,
    hasSvg: !!document.querySelector('#preview svg'),
    resources: performance.getEntriesByType('resource').map(entry => ({name: entry.name, transferSize: entry.transferSize, encodedBodySize: entry.encodedBodySize, decodedBodySize: entry.decodedBodySize, duration: entry.duration})),
  }));
  const symbolExport = await download(page, '#export-native');
  await page.click('#copy-id');
  await page.waitForFunction(() => document.querySelector('#status')?.textContent?.startsWith('Copied '), null, {timeout: 30000});
  const copyStatus = await page.textContent('#status');
  await page.fill('#search', '74xx:7400');
  await page.waitForFunction(() => document.querySelector('#results .result .id')?.textContent === '74xx:7400', null, {timeout: 30000});
  await page.waitForTimeout(200);
  await page.click('#results .result');
  await page.waitForFunction(() => document.querySelector('#detail h2')?.textContent === '74xx:7400', null, {timeout: 30000});
  await page.waitForSelector('#preview svg', {timeout: 30000});
  const derived = await page.evaluate(() => ({title: document.querySelector('#detail h2')?.textContent, hasSvg: !!document.querySelector('#preview svg')}));
  const derivedExport = await download(page, '#export-native');
  await page.screenshot({path: path.join(outDir, screenshot), fullPage: true});
  await context.close();
  return {initial, nextPage, search, detail, second, derived, footprintExport, symbolExport, derivedExport, copyStatus, consoleErrors};
}

report.desktop = await run({width: 1440, height: 1000}, 'desktop', 'browser-desktop.png');
report.mobile = await run({width: 390, height: 844}, 'mobile', 'browser-mobile.png');
report.console = [...new Set([...report.desktop.consoleErrors, ...report.mobile.consoleErrors])];
report.errors = report.console.filter(text => !text.includes('favicon'));
await browser.close();

for (const view of ['desktop', 'mobile']) {
  const summarize = resources => {
    const catalog = resources.filter(entry => entry.name.includes('/catalog/'));
    return {
      requests: catalog.map(entry => ({path: new URL(entry.name).pathname, transferSize: entry.transferSize, encodedBodySize: entry.encodedBodySize, decodedBodySize: entry.decodedBodySize, duration: entry.duration})),
      transferBytes: catalog.reduce((sum, entry) => sum + (entry.transferSize || 0), 0),
      decodedBytes: catalog.reduce((sum, entry) => sum + (entry.decodedBodySize || 0), 0),
    };
  };
  report[view].initialCatalog = summarize(report[view].initial.resources);
  report[view].catalog = summarize(report[view].second.resources);
  report[view].catalogRequests = report[view].catalog.requests;
  report[view].catalogTransferBytes = report[view].catalog.transferBytes;
  report[view].catalogDecodedBytes = report[view].catalog.decodedBytes;
  delete report[view].initial.resources;
  delete report[view].detail.resources;
  delete report[view].second.resources;
}
if (!report.desktop.detail.title?.startsWith('Resistor_SMD:R_0603')) throw new Error('unexpected resistor result: ' + report.desktop.detail.title);
if (report.desktop.second.title !== 'MCU_Microchip_ATmega:ATmega328P-P') throw new Error('unexpected MCU result: ' + report.desktop.second.title);
if (!report.desktop.nextPage.status?.startsWith('51-')) throw new Error('pagination did not advance: ' + report.desktop.nextPage.status);
if (!report.desktop.copyStatus?.startsWith('Copied MCU_Microchip_ATmega:ATmega328P-P')) throw new Error('copy did not run: ' + report.desktop.copyStatus);
if (!report.desktop.footprintExport.name.endsWith('.kicad_mod') || !report.desktop.footprintExport.text.includes('(footprint ')) throw new Error('footprint export is invalid');
if (!report.desktop.symbolExport.name.endsWith('.kicad_sym') || !report.desktop.symbolExport.text.includes('(kicad_symbol_lib ') || !report.desktop.symbolExport.text.includes('(symbol "ATmega328P-P"')) throw new Error('symbol export is invalid');
if (!report.desktop.derivedExport.text.includes('(symbol "74LS00"') || !report.desktop.derivedExport.text.includes('(symbol "7400"')) throw new Error('derived symbol export is missing its base definition');
for (const view of ['desktop', 'mobile']) {
  for (const key of ['footprintExport', 'symbolExport', 'derivedExport']) {
    const item = report[view][key];
    report[view][key] = {name: item.name, bytes: item.text.length};
  }
}
await fs.writeFile(path.join(outDir, 'network-report.json'), JSON.stringify(report, null, 1) + '\n', 'utf8');
console.log(JSON.stringify({desktop: {initial: report.desktop.initial, nextPage: report.desktop.nextPage, search: report.desktop.search, detail: report.desktop.detail, second: report.desktop.second, derived: report.desktop.derived, copyStatus: report.desktop.copyStatus, exports: {footprint: report.desktop.footprintExport, symbol: report.desktop.symbolExport, derived: report.desktop.derivedExport}, catalogRequests: report.desktop.catalogRequests, transfer: report.desktop.catalogTransferBytes}, mobile: {catalogRequests: report.mobile.catalogRequests, transfer: report.mobile.catalogTransferBytes}, errors: report.errors}, null, 2));
