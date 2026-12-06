const fs = require('node:fs');
const assert = require('node:assert/strict');
const { chromium, webkit } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

const report = JSON.parse(fs.readFileSync('pantry-candidate-report.json','utf8'));
const cid = process.argv[2] || 'dried-wakame';
const config = {'dried-wakame':{title:'乾燥わかめ',threshold:100,preview:'wakame-preview.html',output:'wakame-browser-evidence'},
 'dry-udon':{title:'乾燥うどん',threshold:1000,preview:'dry-udon-preview.html',output:'dry-udon-browser-evidence'},
 'cake-flour':{title:'薄力粉',threshold:1000,preview:'cake-flour-preview.html',output:'cake-flour-browser-evidence'},
 'dry-somen':{title:'乾燥そうめん',threshold:1000,preview:'dry-somen-preview.html',output:'dry-somen-browser-evidence'}}[cid];
assert(config,'unknown pantry category');
const data = report.candidates[cid];
const included = data.included_candidates;
const other = data.other_candidates;
assert(data.minimum_candidate_count_met);
assert.equal(data.audit.fetch_errors, 0);
// A new category must exercise the expanded ranking. Existing categories may
// legitimately have exactly three qualifying offers after a live price refresh.
assert(included.length >= (cid === 'dry-somen' ? 4 : 3), 'need live data for ranking');
const html = fs.readFileSync(config.preview,'utf8');
const expected = new Map([...included,...other].map(x=>[x.id,x]));
const output = config.output;
fs.mkdirSync(output,{recursive:true});
const url = 'http://127.0.0.1/food-cost-jp/categories/'+cid+'/';
const results = [];

async function check(engine, name) {
 const browser = await engine.launch();
 try {
  for (const width of [320,390,1440]) {
   const context = await browser.newContext({viewport:{width,height:900},locale:'ja-JP'});
   const page = await context.newPage(), errors = [];
   page.on('pageerror',e=>errors.push(e.message));
   await page.addInitScript(()=>{window.testEvents=[];window.gtag=(...args)=>window.testEvents.push(args)});
   await context.route('**/*',async route=>{
    const u = new URL(route.request().url());
    if (u.origin === new URL(url).origin && u.pathname === new URL(url).pathname)
     return route.fulfill({contentType:'text/html; charset=utf-8',body:html});
    // External product photos may load; analytics and purchase navigation cannot.
    if (route.request().resourceType()==='image' && u.protocol==='https:' &&
        u.hostname==='thumbnail.image.rakuten.co.jp') return route.continue();
    return route.abort();
   });
   try {
    await page.goto(url+'?test=1',{waitUntil:'domcontentloaded'});
    assert.match(await page.locator('h1').innerText(),new RegExp(config.title));
    assert.equal(await page.locator('meta[name="robots"]').getAttribute('content'),'index,follow');
    const top = page.locator('.podium-card');
    assert.equal(await top.count(),3);
    const links = await page.locator('a[data-affiliate]').evaluateAll(els=>els.map(a=>({
      id:a.dataset.productId,href:a.href,metric:a.dataset.metric,unit:Number(a.dataset.unitPrice),
      shipping:a.dataset.shipping,affiliate:a.dataset.affiliate,rel:a.rel
    })));
    assert(links.length>=expected.size);
    const seen = new Set();
    for(const a of links){
     const item=expected.get(a.id);
     assert(item,'unexpected listing '+a.id);
     seen.add(a.id);
     assert.equal(a.href,item.url);
     assert.equal(a.affiliate,'rakuten');
     assert.equal(a.metric,'per_100g');
     assert(Math.abs(a.unit-item.unit_prices.per_100g)<0.11);
     assert.equal(a.shipping,item.shipping_status);
     assert.match(a.rel,/sponsored/);
     const link=new URL(a.href),target=new URL(link.searchParams.get('pc'));
     assert.equal(link.hostname,'hb.afl.rakuten.co.jp');
     assert.equal(target.hostname,'item.rakuten.co.jp');
     assert.equal(target.protocol,'https:');
    }
    assert.equal(seen.size,expected.size);
    for(let i=0;i<3;i++){
     assert.equal(await top.nth(i).locator('a[data-affiliate]').getAttribute('data-product-id'),included[i].id);
    }
    if (included.length > 3) {
    await page.locator('.after-top3 .more-products summary').first().click();
    const table=page.locator('.after-top3 .more-products [data-comparison]').first();
    const rows=table.locator('tbody tr');
    assert.equal(await rows.count(),included.length-3);
    const filter=table.locator('[data-filter]');
    for(const size of ['small','large']){
     await filter.selectOption(size);
     const visible=await rows.evaluateAll(rs=>rs.filter(r=>!r.hidden).map(r=>r.dataset.bucket));
     assert(visible.every(b=>b===size));
     assert.equal(visible.length,included.slice(3).filter(x=>(x.quantity.total_weight_g<=config.threshold?'small':'large')===size).length);
    }
    await filter.selectOption('all');
    await table.locator('[data-sort]').selectOption('price');
    const prices=await rows.evaluateAll(rs=>rs.map(r=>Number(r.dataset.price)));
    assert.deepEqual(prices,[...prices].sort((a,b)=>a-b));
    await table.locator('[data-search]').fill('NO_MATCH_99321');
    await table.locator('[data-search]').dispatchEvent('change');
    assert.equal(await rows.evaluateAll(rs=>rs.filter(r=>!r.hidden).length),0);
    await table.locator('[data-search]').fill('');
    await table.locator('[data-search]').dispatchEvent('change');
    } else {
     assert.equal(await page.locator('.after-top3 .more-products').count(),0,'no expanded ranking for exactly three offers');
    }
    await page.evaluate(()=>window.scrollTo(0,0));
    await top.nth(0).locator('[data-save-product]').click();
    await top.nth(0).locator('[data-compare-product]').click();
    await top.nth(1).locator('[data-compare-product]').click();
    const stored=await page.evaluate(()=>({
      saved:JSON.parse(localStorage.getItem('food_cost_saved_v1')),
      compared:JSON.parse(localStorage.getItem('food_cost_compare_v1'))
    }));
    assert.equal(stored.saved[0].id,included[0].id);
    assert.deepEqual(stored.compared.map(x=>x.id),included.slice(0,2).map(x=>x.id));
    assert(stored.compared.every(x=>x.category===cid));
    await page.locator('[data-open-compare]').first().click();
    assert(await page.locator('[data-compare-modal]').isVisible());
    await page.keyboard.press('Escape');
    assert(!(await page.locator('[data-compare-modal]').isVisible()));
    const purchase=top.first().locator('a[data-affiliate]');
    await purchase.evaluate(a=>a.addEventListener('click',e=>e.preventDefault(),{once:true}));
    await purchase.click();
    const click=await page.evaluate(()=>window.testEvents.find(e=>e[1]==='affiliate_click'));
    assert(click && click[2].category_id===cid && click[2].operator_test==='1');
    assert.equal(click[2].product_id,included[0].id);
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    assert.deepEqual(errors,[]);
    await page.evaluate(()=>window.scrollTo(0,0));
    await page.screenshot({path:output+'/'+name+'-'+width+'.png',animations:'disabled'});
    const photos=await top.locator('img').evaluateAll(imgs=>({total:imgs.length,loaded:imgs.filter(i=>i.naturalWidth>0).length}));
    results.push({category:cid,browser:name,width,included:included.length,other:other.length,links:seen.size,expandedRankingTested:included.length>3,photos,passed:true});
    console.log('PANTRY_BROWSER',JSON.stringify(results.at(-1)));
   } finally {await context.close();}
  }
 } finally {await browser.close();}
}
(async()=>{
 try {
  await check(chromium,'chromium');
  await check(webkit,'webkit');
 } finally {
  fs.writeFileSync(output+'/results.json',JSON.stringify(results,null,2));
 }
})().catch(e=>{console.error(e);process.exitCode=1});
