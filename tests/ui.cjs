// Optional UI check. Requires Playwright and a local Chromium installation.
const { chromium } = require('playwright');
const { pathToFileURL } = require('node:url');
const path = require('node:path');
const assert = require('node:assert/strict');
const fs = require('node:fs');
(async () => {
  const browser = await chromium.launch({executablePath: process.env.CHROME || undefined});
  try {
    const page = await browser.newPage({viewport:{width:1280,height:828}});
    const errors = [];
    page.on('pageerror', error => errors.push(String(error)));
    await page.goto(process.env.SITE || pathToFileURL(path.resolve('docs/index.html')).href);
    await page.locator('#tree .node').first().waitFor({timeout:12000});
    assert.equal(await page.locator('tr.pair').count(),2);
    assert.deepEqual(await page.locator('tr.pair th').allTextContents(),['4','6']);
    const out=process.env.CAPTURE;
    if (out) {
      fs.mkdirSync(out, {recursive:true});
      await page.screenshot({path:path.join(out,'desktop.png')});
    }
    const checks = await page.evaluate(() => {
      const results={};
      for(const [name,items] of Object.entries(window.BRANCHPROOF.traces)){
        let hits=0,cert=0,leaves=0;
        results[name] = items.map((actions,i)=>{
          const t=window.BRANCHPROOF.tasks[i];
          const tree=expand(t,actions);
          hits+=tree.hit; cert+=tree.cert;
          if(tree.nodes.length!==Object.keys(actions).length)throw Error('Unreachable path');
          let spend=0;
          const regions=tree.nodes.filter(n=>!n.children.length);
          for(const leaf of regions){
            leaves+=leaf.s.length;
            spend+=leaf.s.length*(t.budget-leaf.b);
          }
          const best=solve(t,root,t.budget);
          if(name==='oracle' && (tree.cert!==best.v || spend!==best.c))throw Error('Oracle mismatch');
          return [tree.hit,tree.cert,spend,tree.nodes.map(n=>[n.path,n.s,n.b,n.a])];
        });
        const s=window.BRANCHPROOF.report.strategies[name].total;
        if(hits!==s.hit||cert!==s.certified||leaves!==s.n)throw Error('Summary mismatch');
      }
      return results;
    });
    if(process.env.AUDIT){
      const reference=JSON.parse(fs.readFileSync(process.env.AUDIT)).trees;
      for(const [key,trees] of Object.entries(reference)){
        const expected=trees.map(t=>[t.count.hit,t.count.certified,t.count.paid,
          t.nodes.map(n=>[n.path,n.rows,n.remaining,n.action])]);
        assert.deepEqual(checks[key],expected);
      }
    }
    await page.locator('.node').first().click();
    assert.match(await page.locator('#explain').innerText(),/T3/);
    await page.selectOption('#strategy','oracle');
    assert.match(await page.locator('#scores').innerText(),/可证 8/);
    await page.click('#play');
    await page.click('[data-a="3"]');
    assert.equal(await page.locator('#game .buttons:not(.answers) button:enabled').count(),0);
    const label=await page.locator('tbody tr:not(.dim) .answer').first().textContent();
    await page.click('[data-a="'+label+'"]');
    assert.match(await page.locator('#explain').innerText(),/有据命中/);
    await page.click('#reset');
    await page.click('[data-a="?"]');
    assert.match(await page.locator('#explain').innerText(),/已放弃/);
    await page.click('#replay');
    await page.click('#next');
    await page.locator('#chart button').nth(1).click();
    await page.selectOption('#cueModel','qwen-1.5b');
    await page.selectOption('#cueTask','1');
    assert.match(await page.locator('#cueComment').innerText(),/30 张/);
    await page.reload();
    for(const width of [1440,910,768,390,340]){
      await page.setViewportSize({width,height:880});
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
      if(out && width===390)await page.screenshot({path:path.join(out,'mobile.png'),fullPage:true});
    }
    assert.deepEqual(errors,[]);
    console.log('PASS: all 768 trees, replay, controls, challenge, cross-checks and 5 viewports');
  } finally {
    await browser.close();
  }
})().catch(e=>{console.error(e);process.exitCode=1});
