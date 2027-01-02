// Opens the page and waits until the room is drawn. node open-page.cjs <folder with node_modules> <address>
const { chromium } = require(require.resolve('playwright-core', { paths: [process.argv[2]] }));
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME || '/usr/bin/google-chrome', args: ['--enable-unsafe-swiftshader', '--use-angle=swiftshader'] });
  const page = await browser.newPage({ viewport: { width: 640, height: 480 } });
  const errors = []; page.on('pageerror', e => errors.push(e.message));
  await page.goto(process.argv[3]);
  // The page removes #wait once the room is there, and writes what went wrong into it otherwise.
  const state = await page.waitForFunction(() => {
    const wait = document.querySelector('#wait');
    return !wait ? 'open' : /could not/.test(wait.textContent) ? wait.textContent : '';
  }, null, { timeout: 180000 }).then(s => s.jsonValue());
  await page.waitForTimeout(3000);
  await browser.close();
  if (state !== 'open') errors.unshift(state);
  if (errors.length) throw new Error(errors.join('\n'));
  console.log('The room opens');
})().catch(e => { console.error(e.message); process.exit(1); });
