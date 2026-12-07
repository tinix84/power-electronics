// Usage: node scripts/check_browser.cjs [absolute playwright module path]
const { chromium } = require(process.argv[2] || 'playwright');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const assert = require('node:assert/strict');
const foundationsOnly = process.argv.includes('--foundations');
const root = path.resolve(__dirname, '../_site');
const server = http.createServer((req, res) => {
  const name = decodeURIComponent(new URL(req.url, 'http://localhost').pathname).replace(/^\/power-electronics\//, '');
  const file = path.resolve(root, name || 'index.html');
  if (!file.startsWith(root + path.sep) || !fs.existsSync(file)) { res.writeHead(404); res.end(); return; }
  res.setHeader('Content-Type', file.endsWith('.js') ? 'application/javascript' : file.endsWith('.css') ? 'text/css' : file.endsWith('.svg') ? 'image/svg+xml' : file.endsWith('.json') ? 'application/json' : 'text/html');
  fs.createReadStream(file).pipe(res);
});

// Every course page carries the site's header, fonts and colours (editorial style).
async function checkEditorial(page, file) {
  const style = await page.evaluate(() => {
    const headers = document.querySelectorAll('header.site-header');
    const current = document.querySelector('header.site-header .primary-nav a[aria-current="page"]');
    const h1 = document.querySelector('h1');
    return {
      headers: headers.length,
      wordmark: document.querySelector('header.site-header a.wordmark')?.textContent.trim(),
      current: current?.textContent.trim(),
      // Quarto rewrites book links to absolute URLs, so compare the path.
      currentHref: current && new URL(current.getAttribute('href'), location.href).pathname,
      body: getComputedStyle(document.body).fontFamily,
      h1: h1 ? getComputedStyle(h1).fontFamily : null,
      background: getComputedStyle(document.body).backgroundColor,
      clearSans: document.fonts.check('16px "Clear Sans"'),
      grotesk: document.fonts.check('700 16px "Schibsted Grotesk"'),
    };
  });
  assert.equal(style.headers, 1, `${file}: one site header`);
  assert.equal(style.wordmark, 'RT', `${file}: RT wordmark`);
  assert.equal(style.current, 'Courses', `${file}: Courses is the current page`);
  assert.equal(style.currentHref, '/power-electronics/', `${file}: Courses links to the course home`);
  assert.match(style.body, /^"?Clear Sans/, `${file}: body font`);
  if (style.h1 !== null) assert.match(style.h1, /^"?Schibsted Grotesk/, `${file}: heading font`);
  assert.equal(style.background, 'rgb(251, 251, 249)', `${file}: paper ground`);
  assert.ok(style.clearSans && style.grotesk, `${file}: editorial fonts load`);
}

(async () => {
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const base = `http://127.0.0.1:${server.address().port}/power-electronics/`;
  const browser = await chromium.launch({channel: 'chrome'});
  try {
    const context = await browser.newContext();
    const page = await context.newPage();
    const remote = [];
    await context.route('https://**/*', route => {
      remote.push(route.request().url());
      // Test the consent boundary without recording artificial GA visits.
      return route.fulfill({contentType: 'application/javascript', body: 'window.analyticsTestLoaded = true;'});
    });
    await page.goto(base);
    await page.locator('#analytics-panel').waitFor({state: 'visible'});
    assert.equal(remote.length, 0, 'No remote requests before consent');
    await page.getByRole('button', {name: 'Reject analytics', exact: true}).click();
    await page.reload();
    assert.equal(await page.locator('#analytics-panel').isVisible(), false);
    assert.equal(remote.length, 0, 'No remote requests after rejection');
    await page.getByRole('button', {name: 'Analytics settings', exact: true}).click();
    await page.getByRole('button', {name: 'Accept analytics', exact: true}).click();
    await page.waitForFunction(() => window.analyticsTestLoaded);
    assert.equal(remote.length, 1);
    assert.match(remote[0], /gtag\/js\?id=G-H0BY8YR2Q8/);
    const config = await page.evaluate(() => Array.from(dataLayer.find(item => item[0] === 'config')));
    assert.equal(config[2].allow_google_signals, false);
    assert.equal(config[2].allow_ad_personalization_signals, false);
    assert.equal(config[2].cookie_path, '/power-electronics/');
    await page.evaluate(() => { document.cookie = 'pe_course_ga=test; Path=/power-electronics/'; });
    await page.getByRole('button', {name: 'Analytics settings', exact: true}).click();
    await Promise.all([
      page.waitForEvent('load'),
      page.getByRole('button', {name: 'Reject analytics', exact: true}).click()
    ]);
    assert.equal(remote.length, 1, 'Withdrawal reload must not load Google');
    assert.equal(await page.evaluate(() => document.cookie.includes('pe_course')), false);
    const foundationManifest = JSON.parse(fs.readFileSync(path.resolve(root, '../content/power-electronics-foundations/foundation-pages.json'), 'utf8'));
    const foundationFiles = foundationManifest.map(entry => 'power-electronics-foundations/' + entry.file);
    const files = foundationsOnly ? ['index.html', 'power-electronics-foundations/foundations.html', ...foundationFiles] : ['index.html', 'privacy.html', 'figures.html', 'power-electronics-foundations/foundations.html', 'power-electronics-foundations/transformer-characterization.html', 'lesson-01-buck/lesson-01.html', 'lesson-02-boost/lesson-02.html', 'lesson-magnetics/appendix-area-product.html', 'lesson-converter-tolerances/exercise.html', 'lesson-control/lesson-control.html', ...foundationFiles];
    for (const width of [1440, 390]) {
      await page.setViewportSize({width, height: 900});
      for (const file of files) {
        await page.goto(base + file);
        await page.locator('#analytics-settings').waitFor();
        await page.evaluate(() => document.fonts.ready);
        const result = await page.evaluate(() => ({
          overflow: document.documentElement.scrollWidth > innerWidth + 2,
          wide: [...document.querySelectorAll('main *')].filter(element => element.getBoundingClientRect().right > innerWidth + 2 && getComputedStyle(element).overflowX !== 'auto').slice(0, 8).map(element => ({tag: element.tagName, class: element.className, text: element.textContent.slice(0, 100)})),
          broken: [...document.images].filter(image => !image.complete || image.naturalWidth === 0).length
        }));
        assert.equal(result.overflow, false, `${file} overflows at ${width}px: ${JSON.stringify(result.wide)}`);
        assert.equal(result.broken, 0, `${file} has broken figures at ${width}px`);
        await checkEditorial(page, file);
        if (file === 'lesson-converter-tolerances/exercise.html') {
          assert.ok(await page.getByRole('heading', {name: /Part H/}).count());
          assert.equal(await page.locator('.worked-plot, a[href*="solutions"]').count(), 0);
          assert.ok(!(await page.locator('main').innerText()).includes('27.3888'));
        }
        if (file === 'figures.html') {
          assert.equal(await page.locator('.figure-card').count(), 26);
          const figureResult = await page.evaluate(async () => {
            const manifest = await (await fetch('circuit-figures/manifest.json')).json();
            const combined = await (await fetch('circuit-figures/combined.json')).json();
            const problems = [];
            for (const entry of manifest.figures) {
              const response = await fetch('circuit-figures/' + entry.stem + '.svg');
              const svg = new DOMParser().parseFromString(await response.text(), 'image/svg+xml');
              const ids = new Set([...svg.querySelectorAll('[id]')].map(e => e.id));
              if (svg.querySelector('parsererror')) problems.push(entry.stem + ': XML parse error');
              const drawing = [...svg.documentElement.children].find(e => e.localName === 'g');
              if (!drawing || drawing.children.length !== entry.components) problems.push(entry.stem + ': incomplete components');
              for (const use of svg.querySelectorAll('use')) {
                const href = use.getAttribute('href') || use.getAttributeNS('http://www.w3.org/1999/xlink', 'href');
                if (!href || !href.startsWith('#') || !ids.has(href.slice(1))) problems.push(entry.stem + ': missing symbol');
              }
            }
            return {groups: combined.components.length, figures: manifest.figures.length, problems};
          });
          assert.equal(figureResult.groups, 26);
          assert.equal(figureResult.figures, 26);
          assert.deepEqual(figureResult.problems, []);
        }
        if (file === 'lesson-02-boost/lesson-02.html') {
          // The full design lesson. Exercise answers and solution companions stay withheld.
          assert.equal(await page.locator('main h1').count(), 1);
          assert.equal(await page.locator('a[href*="solution"]').count(), 0, 'No link to a withheld solution');
          const text = await page.locator('main').innerText();
          for (const withheld of ['43.75', '17.42', '16.05']) assert.ok(!text.includes(withheld));
        }
        if (file.includes('/') && !foundationFiles.includes(file)) {
          assert.ok(await page.locator('.katex').count() > 0, `${file} must use textbook math`);
          assert.equal(await page.locator('img.math').count(), 0, `${file} must not retain math images`);
        }
        if (foundationFiles.includes(file)) {
          assert.equal(await page.locator('main h1').count(), 1, `${file}: one page title`);
          assert.equal(await page.locator('img.math').count(), 0, `${file}: use textbook math`);
          assert.equal(await page.locator('main footer a[href="foundations.html"]').count(), 1);
          const index = foundationFiles.indexOf(file);
          if (index > 1) assert.equal(await page.locator('.foundation-pager a[rel="prev"]').getAttribute('href'), foundationManifest[index - 1].file);
          if (index > 0 && index < foundationFiles.length - 1) assert.equal(await page.locator('.foundation-pager a[rel="next"]').getAttribute('href'), foundationManifest[index + 1].file);
        }
        if (file.endsWith('foundations.html')) {
          assert.equal(await page.locator('img[alt^="Figure 61."]').count(), 1);
          assert.equal(await page.locator('img[alt^="Figure 62."]').count(), 1);
        }
        if (width === 390 && file.endsWith('foundations.html')) {
          await page.locator('.chapter-toggle-label').click();
          assert.equal(await page.locator('nav[aria-label="Chapter contents"]').isVisible(), true);
          await page.locator('nav a[href="#14-are-linear-regulators-dead-no-choose-the-architecture"]').click();
          assert.equal(await page.locator('nav[aria-label="Chapter contents"]').isVisible(), false);
        }
      }
    }
    assert.equal(remote.length, 1, 'Rejected state persists across course pages');
    await page.goto(base + 'power-electronics-foundations/chapter-02-04.html');
    await page.getByRole('link', {name: 'Next:', exact: false}).click();
    assert.ok(page.url().endsWith('/chapter-02-05.html'), 'Next opens a separate topic');
    await page.getByRole('link', {name: 'Previous:', exact: false}).click();
    assert.ok(page.url().endsWith('/chapter-02-04.html'), 'Previous returns to the topic');
    await page.setViewportSize({width: 390, height: 844});
    await page.locator('.chapter-toggle-label').click();
    await page.locator('nav[aria-label="Chapter contents"] a[href="chapter-01.html"]').click();
    assert.ok(page.url().endsWith('/chapter-01.html'));
    assert.equal(await page.locator('nav[aria-label="Chapter contents"]').isVisible(), false);
    // ADR-0032: the old foundations URLs open the renamed pages and keep the anchor.
    if (!foundationsOnly) {
      await page.goto(base + 'power-electronics-recap/chapter-02-04.html');
      await page.waitForURL(/power-electronics-foundations\/chapter-02-04\.html$/);
      const anchor = await page.evaluate(() => document.querySelector('main h1[id], main h2[id], main h3[id]').id);
      await page.goto(base + 'power-electronics-recap/recap.html#' + anchor);
      await page.waitForURL(new RegExp('power-electronics-foundations/foundations\\.html#' + anchor + '$'));
    }
    if (process.env.PREVIEW_DIR) {
      fs.mkdirSync(process.env.PREVIEW_DIR, {recursive: true});
      await page.setViewportSize({width: 1440, height: 1000});
      await page.goto(base + 'power-electronics-foundations/chapter-02-04.html');
      await page.evaluate(() => document.fonts.ready);
      await page.waitForTimeout(600);
      await page.screenshot({path: path.join(process.env.PREVIEW_DIR, 'reading-desktop.png')});
      await page.setViewportSize({width: 390, height: 844});
      await page.waitForTimeout(300);
      await page.screenshot({path: path.join(process.env.PREVIEW_DIR, 'reading-mobile.png')});
    }
    const bookManifest = path.resolve(root, '../content/quarto-book/release-manifest.json');
    if (!foundationsOnly && fs.existsSync(bookManifest)) {
      const release = JSON.parse(fs.readFileSync(bookManifest, 'utf8'));
      const newLessonPrefixes = ['lesson-03-buck-boost/', 'lesson-four-switch-buck-boost/', 'lesson-capacitors/'];
      const newLessonPages = release.files.map(entry => entry.path).filter(file => file.endsWith('.html') && newLessonPrefixes.some(prefix => file.startsWith(prefix)));
      assert.ok(newLessonPages.length >= 40, 'The three complete lessons must be published');
      assert.equal(release.files.some(entry => /lesson-(?:03|four-switch|capacitors)-solutions|\.(?:md|qmd|py|ipynb|pdf)$/.test(entry.path)), false, 'Withheld companions and source documents must remain private');
      await page.goto(base);
      for (const entry of ['lesson-03-buck-boost/lesson-03.html', 'lesson-four-switch-buck-boost/lesson-four-switch.html', 'lesson-capacitors/lesson-capacitors.html']) {
        assert.equal(await page.locator(`a.course-card[href="quarto-book/${entry}"]`).count(), 1);
      }
      for (const width of [1440,390]) {
        await page.setViewportSize({width,height:1000});
        for (const file of ['index.html','power-electronics-foundations/chapter-01.html','power-electronics-foundations/chapter-19-09.html','power-electronics-foundations/chapter-19-12.html','power-electronics-foundations/chapter-19-13.html','power-electronics-foundations/chapter-19-14.html', ...newLessonPages]) {
          assert.equal((await page.goto(base+'quarto-book/'+file)).status(),200);
          await page.evaluate(async () => { await document.fonts.ready; await Promise.all([...document.querySelectorAll('main img')].map(i=>i.decode())); });
          assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2),false,file+' overflows');
          assert.equal(await page.locator('.katex-error').count(),0);
          assert.equal(await page.evaluate(()=>[...document.querySelectorAll('span.math')].filter(e=>!e.querySelector('.katex')).length),0);
          await checkEditorial(page, 'quarto-book/'+file);
          // The site has light mode only, so the book has no dark mode.
          assert.equal(await page.locator('.quarto-color-scheme-toggle').count(),0,file+' has a dark-mode toggle');
          assert.equal(await page.locator('link[href*="-dark"]').count(),0,file+' links a dark stylesheet');
        }
      }
      await page.setViewportSize({width:1440,height:1000});
      await page.locator('#quarto-search button').first().click();
      await page.locator('input.aa-Input:visible').fill('LED');
      await page.locator('.aa-Item').first().waitFor();
      await page.keyboard.press('Escape');
      // A dark preference saved by the old book must not darken the new one.
      await page.evaluate(()=>localStorage.setItem('quarto-color-scheme','alternate'));
      await page.reload();
      assert.equal(await page.evaluate(()=>document.body.classList.contains('quarto-dark')),false,'A saved dark preference must not apply');
      assert.equal(remote.length,1,'The book needs no remote reading dependencies');
      // On a phone the book's contents panel opens below its toolbar, and the
      // toolbar's button stays visible to close it again.
      await page.setViewportSize({width:375,height:812});
      await page.goto(base+'quarto-book/lesson-01-buck/lesson-01.html');
      await page.getByRole('button',{name:'Toggle sidebar navigation'}).click();
      await page.locator('#quarto-sidebar.show').waitFor();
      await page.waitForTimeout(400);
      const contents = await page.evaluate(()=>{
        const toggle=document.querySelector('.quarto-btn-toggle').getBoundingClientRect();
        const hit=document.elementFromPoint(toggle.left+toggle.width/2,toggle.top+toggle.height/2);
        return {toolbarBottom:document.querySelector('#quarto-header').getBoundingClientRect().bottom,sidebarTop:document.querySelector('#quarto-sidebar').getBoundingClientRect().top,toggleVisible:!!hit?.closest('.quarto-btn-toggle')};
      });
      assert.ok(contents.toggleVisible,'The contents button is covered by the open contents panel');
      assert.ok(contents.sidebarTop>=contents.toolbarBottom-1,`The contents panel (top ${contents.sidebarTop}) covers the toolbar (bottom ${contents.toolbarBottom})`);
      // Representative pages of each kind at phone, tablet and desktop widths.
      for (const width of [320,375,768,1440]) {
        await page.setViewportSize({width,height:900});
        for (const file of ['index.html','exercises.html','privacy.html','figures.html','power-electronics-foundations/chapter-02-04.html','lesson-01-buck/lesson-01.html','quarto-book/index.html','quarto-book/lesson-01-buck/lesson-01.html']) {
          await page.goto(base+file);
          await page.evaluate(()=>document.fonts.ready);
          assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2),false,`${file} overflows at ${width}px`);
          await checkEditorial(page, file);
          const header = await page.evaluate(()=>{
            const box=document.querySelector('header.site-header').getBoundingClientRect();
            const sidebar=document.querySelector('#quarto-sidebar');
            const side=sidebar && getComputedStyle(sidebar).display!=='none' ? sidebar.getBoundingClientRect() : null;
            return {top:box.top,bottom:box.bottom,sidebarTop:side?side.top:null};
          });
          assert.ok(header.top>=0 && header.top<2,`${file}: header at the top at ${width}px`);
          if (header.sidebarTop!==null) assert.ok(header.sidebarTop>=header.bottom-1,`${file}: the book sidebar overlaps the header at ${width}px`);
        }
      }
    }
    console.log(`PASS: consent, ${files.length} pages, chapter sequence, figures, desktop and mobile${foundationsOnly ? ' (foundation scope)' : ''}.`);
  } finally {
    await browser.close();
    server.close();
  }
})().catch(error => { console.error(error); server.close(); process.exitCode = 1; });
