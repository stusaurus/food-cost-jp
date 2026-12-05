const fs=require('node:fs'),http=require('node:http'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const output='pack-size-evidence', root=path.resolve('site');
const yen = value => '¥'+value.toLocaleString('ja-JP', { maximumFractionDigits: 1 });

async function checkBoxSizes(page, categoryUrl, catalog, width, indexable) {
 const category = await page.goto(categoryUrl, {waitUntil:'domcontentloaded'});
 assert.equal(category.status(),200);
 const entry = page.locator('.intent-card[href$="/pack-rice-24-servings-cost/#pack-rice-planner"]');
 if (indexable) {
  assert.equal(await entry.count(),1);
  await entry.click();
  await page.waitForURL('**/pack-rice-24-servings-cost/#pack-rice-planner');
 } else {
  assert.equal(await entry.count(),0,'sparse guides stay off the category intent cards');
  const hiddenGuide=new URL('../../guides/pack-rice-24-servings-cost/#pack-rice-planner',categoryUrl);
  await page.goto(hiddenGuide.href,{waitUntil:'domcontentloaded'});
 }
 const planner = page.locator('#pack-rice-planner');
 await planner.locator('[data-rice-size-summary]').waitFor();
 const weight = planner.locator('[data-rice-planner-weight]');
 const stock = planner.locator('[data-rice-stock-input]');
 const validOffers = catalog.included.filter(x => x.shipping_status === 'included');
 const invalidOffers = new Set(catalog.shipping_unknown.map(x => x.id));
 const selectedWeight = Number(await weight.inputValue());
 const checkRows = async (grams, daily, stockMeals) => {
  const best = new Map();
  for (const item of validOffers) {
   const {count, unit_weight_g} = item.quantity;
   if (unit_weight_g === grams && (!best.has(count) || item.price < best.get(count).price)) {
    best.set(count,item);
   }
  }
  assert.equal(await planner.locator('[data-rice-box-size]').count(),best.size);
  for (const [count,item] of best) {
   const card = planner.locator('[data-rice-box-size="'+count+'"]');
   const required = daily*30;
   const boxes = Math.ceil((required-stockMeals)/count);
   for (const [field,value] of Object.entries({
    boxes:boxes+'箱', total:yen(boxes*item.price), left:(stockMeals+boxes*count-required)+'食',
    unit:yen(item.price/count)
   })) assert.equal(await card.locator('[data-rice-size-'+field+']').innerText(),value);
   const link = card.locator('a');
   assert.equal(await link.getAttribute('href'),item.url);
   assert.equal(await link.getAttribute('data-product-id'),item.id);
   assert(!invalidOffers.has(item.id));
   assert.match(await link.getAttribute('rel'),/sponsored/);
  }
 };

 await checkRows(selectedWeight,1,0);
 await stock.fill('10');
 await checkRows(selectedWeight,1,10);
 const purchase = planner.locator('[data-rice-size-offers] a').first();
 const destination = await purchase.getAttribute('href');
 await purchase.evaluate(link => link.addEventListener('click', event => {
  event.preventDefault();
  link.dataset.checkedDestination = event.currentTarget.href;
 }, {once:true}));
 await purchase.click();
 assert.equal(await purchase.getAttribute('data-checked-destination'),destination);
 await planner.locator('[data-rice-meal-choice="2"]').click();
 await checkRows(selectedWeight,2,10);
 const otherWeight = await weight.locator('option').evaluateAll(
  (list, current) => list.find(option => Number(option.value) !== current)?.value,selectedWeight
 );
 if (otherWeight) {
  await weight.selectOption(otherWeight);
  await checkRows(Number(otherWeight),2,10);
 }
 await stock.fill('62');
 assert.match(await planner.locator('[data-rice-size-summary]').innerText(),/0箱・支払総額 ¥0・30日後の余り 2食/);
 assert.equal(await planner.locator('[data-rice-size-offers] a').count(),0);
 await stock.fill('-1');
 assert.equal(await planner.locator('[data-rice-size-results]').isVisible(),false);

 await planner.locator('[data-rice-meal-choice="1"]').click();
 await weight.selectOption(String(selectedWeight));
 await stock.fill('10');
 await planner.locator('.rice-planner-body').first().screenshot({path:output+'/'+width+'-box-compare.png'});
 const detailToggle=planner.locator('[data-rice-offer-details] summary');
 if (await detailToggle.count()) await detailToggle.click();
}

(async()=>{
 fs.mkdirSync(output,{recursive:true});
 const snapshot=JSON.parse(fs.readFileSync('site/data/products.json'));
 // Shipping-confirmed inventory can legitimately offer fewer than three 24-pack choices.
 const catalog=snapshot.categories['pack-rice'];
 const exact24=catalog.included.filter(x=>x.quantity.count===24).sort((a,b)=>a.unit_prices.per_serving-b.unit_prices.per_serving||a.price-b.price);
 const expected=exact24.slice(0,3);
 const server=http.createServer((req,res)=>{
  const pathname=new URL(req.url,'http://localhost').pathname.replace(/^\/food-cost-jp\//,'');
  const resolved=path.resolve(root,pathname);
  const file=pathname.endsWith('/')?path.join(resolved,'index.html'):resolved;
  if(!file.startsWith(root+path.sep)||!fs.existsSync(file)){res.writeHead(404);res.end();return;}
  res.setHeader('Content-Type',file.endsWith('.html')?'text/html; charset=utf-8':file.endsWith('.js')?'application/javascript':file.endsWith('.css')?'text/css':file.endsWith('.svg')?'image/svg+xml':'image/webp');res.end(fs.readFileSync(file));
 });
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 const url='http://127.0.0.1:'+server.address().port+'/food-cost-jp/guides/pack-rice-24-servings-cost/';
 const executablePath=process.env.CHROMIUM_EXECUTABLE_PATH || chromium.executablePath();
 const browser=await chromium.launch({executablePath});const results=[];
 try{
  for(const width of [320,390,1440]){
   const context=await browser.newContext({viewport:{width,height:900},locale:'ja-JP'});
   await context.route(/google-analytics\.com|googletagmanager\.com|analytics\.google\.com/,r=>r.abort());
   const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
   const response=await page.goto(url+'?test=1',{waitUntil:'domcontentloaded'});assert.equal(response.status(),200);
   const cards=page.locator('.podium-card');
   const canonical=await page.locator('link[rel=canonical]').getAttribute('href');assert.equal(canonical,'https://stusaurus.github.io/food-cost-jp/guides/pack-rice-24-servings-cost/');
   assert.equal(await page.locator('h1').count(),1);
   const robots=await page.locator('meta[name=robots]').getAttribute('content');
   assert.equal(robots,expected.length<3?'noindex,follow':'index,follow');
   if (!expected.length) {
    assert.equal(await cards.count(),0);
    assert.equal(await page.locator('[data-rice-planner-product], [data-rice-planner-buy]').count(),0);
    if (catalog.included.length) {
     await checkBoxSizes(page,new URL('../../categories/pack-rice/',url).href+'?test=1',catalog,width,expected.length>=3);
     assert.equal(await page.locator('[data-rice-box-size="24"]').count(),0);
     const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2);
     assert(!overflow);assert.deepEqual(errors,[]);
     results.push({width,status:200,overflow,errors,cards:0,canonical,otherBoxSizesOnly:true,priced24Offers:0});
     await context.close();continue;
    }
    const fallback=page.locator('[data-rice-quantity-only]');
    assert.equal(await fallback.count(),1);
    assert.equal(await fallback.locator('a, [data-rice-planner-buy]').count(),0);
    assert.equal(await fallback.locator('[data-rice-quantity-boxes]').innerText(),'2箱');
    await fallback.locator('[data-rice-quantity-stock]').fill('30');
    assert.equal(await fallback.locator('[data-rice-quantity-shortage]').innerText(),'0食');
    assert.equal(await fallback.locator('[data-rice-quantity-boxes]').innerText(),'0箱');
    assert.equal(await fallback.locator('[data-rice-quantity-leftover]').innerText(),'0食');
    const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2);
    assert(!overflow);assert.deepEqual(errors,[]);
    await fallback.screenshot({path:output+'/'+width+'-quantity-only.png'});
    results.push({width,status:200,overflow,errors,cards:0,canonical,quantityOnly:true,purchaseLinks:0});
    await context.close();continue;
   }
   await checkBoxSizes(page,new URL('../../categories/pack-rice/',url).href+'?test=1',catalog,width,expected.length>=3);
   await page.locator('[data-rice-stock-input]').fill('0');
   assert.equal(await cards.count(),expected.length);
   for(let i=0;i<expected.length;i++){
    const text=await cards.nth(i).locator('.podium-size-comparison').innerText();
    assert(text.includes('1食 '+expected[i].quantity.unit_weight_g+'g'));
    const anchor=cards.nth(i).locator('a[data-affiliate=rakuten]');
    assert.equal(await anchor.getAttribute('href'),expected[i].url);
    assert((await anchor.getAttribute('rel')).includes('sponsored'));
   }
   assert.equal(await page.locator('h1').count(),1);
   const planner=page.locator('[data-rice-planner]');assert.equal(await planner.count(),1);
   const input=planner.locator('#rice-meals-day'),selected=planner.locator('[data-rice-planner-product]');
   assert.equal(await planner.locator('[data-rice-days]').innerText(),'24日');
   assert.equal(await planner.locator('[data-rice-boxes]').innerText(),'2箱');
   assert.equal(await planner.locator('[data-rice-purchase]').innerText(), '¥'+(2*expected[0].price).toLocaleString('ja-JP'));
   const buy=planner.locator('[data-rice-planner-buy]');
   assert.equal(await buy.getAttribute('href'),expected[0].url);
   assert.equal(await buy.getAttribute('data-product-id'),expected[0].id);
   await input.fill('2');
   assert.equal(await planner.locator('[data-rice-days]').innerText(),'12日');
   assert.equal(await planner.locator('[data-rice-boxes]').innerText(),'3箱');
   assert.equal(await planner.locator('[data-rice-purchase]').innerText(), '¥'+(3*expected[0].price).toLocaleString('ja-JP'));
   assert.equal(await selected.locator('option').count(),exact24.length);
   if (expected.length>1) {
    await selected.selectOption('1');
    assert.equal(await buy.getAttribute('href'),expected[1].url);
    assert.equal(await buy.getAttribute('data-product-id'),expected[1].id);
    assert.equal(await buy.getAttribute('data-rank'),'2');
    assert.equal(await planner.locator('[data-rice-purchase]').innerText(), '¥'+(3*expected[1].price).toLocaleString('ja-JP'));
   }
   await input.fill('0');
   assert.equal(await planner.locator('[data-rice-planner-results]').isVisible(),false);
   assert.equal(await planner.locator('[data-rice-planner-error]').isVisible(),true);
   await input.fill('1');
   await selected.selectOption('0');
   const stock=planner.locator('[data-rice-stock-input]');
   await stock.fill('30');
   assert.equal(await planner.locator('[data-rice-shortage]').innerText(),'0食');
   assert.equal(await planner.locator('[data-rice-boxes]').innerText(),'0箱');
   assert.equal(await planner.locator('[data-rice-purchase]').innerText(),'¥0');
   assert((await planner.locator('[data-rice-recommendation]').innerText()).includes('今は買い足し不要'));
   assert.equal(await buy.isVisible(),false);
   await planner.screenshot({path:output+'/'+width+'-stock-no-buy.png'});
   await stock.fill('10');
   assert.equal(await planner.locator('[data-rice-shortage]').innerText(),'20食');
   assert.equal(await planner.locator('[data-rice-boxes]').innerText(),'1箱');
   assert.equal(await planner.locator('[data-rice-purchase]').innerText(), '¥'+expected[0].price.toLocaleString('ja-JP'));
   assert.equal(await buy.isVisible(),true);
   await stock.fill('-1');
   assert.equal(await planner.locator('[data-rice-planner-results]').isVisible(),false);
   assert.equal(await buy.isVisible(),false);
   await stock.fill('0');
   assert.equal(await planner.locator('[data-rice-planner-results]').isVisible(),true);
   assert.equal(await planner.locator('[data-rice-planner-error]').isVisible(),false);
   await planner.scrollIntoViewIfNeeded();
   await page.waitForFunction(() => {
     const memo = document.querySelector('.saved-fab');
     return !memo || memo.classList.contains('rice-planner-occluded');
   });
   const floatingMemo = page.locator('.saved-fab');
   if (await floatingMemo.count()) assert.equal(await floatingMemo.isVisible(), false);
   await planner.screenshot({path:output+'/'+width+'-planner.png'});
   const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2);assert(!overflow);assert.deepEqual(errors,[]);
   await cards.first().scrollIntoViewIfNeeded();await page.screenshot({path:output+'/'+width+'.png'});
   results.push({width,status:200,overflow,errors,cards:expected.length,canonical,purchaseLinksUnchanged:true,plannerInteractive:true,stockNoBuyTested:true,boxSizeComparisonTested:true,boxSizeScreenshot:width+'-box-compare.png',stockNoBuyScreenshot:width+'-stock-no-buy.png',plannerScreenshot:width+'-planner.png'});await context.close();
  }
  const {default:lighthouse}=await import(process.env.LIGHTHOUSE_MODULE||'lighthouse');
  const {launch}=await import(process.env.CHROME_LAUNCHER_MODULE||'chrome-launcher');
  const chrome=await launch({chromePath:executablePath,chromeFlags:['--headless','--no-sandbox']});
  try{
   for(const mode of ['mobile','desktop']){
    const settings=mode==='desktop'?{formFactor:'desktop',screenEmulation:{mobile:false,width:1440,height:900,deviceScaleFactor:1,disabled:false}}:{};
    const r=await lighthouse(url+'?test=1',{port:chrome.port,logLevel:'error',output:'json',onlyCategories:['performance','accessibility','best-practices','seo'],blockedUrlPatterns:['*google-analytics.com*','*googletagmanager.com*'],...settings});
    fs.writeFileSync(output+'/lighthouse-'+mode+'.json',r.report);
    const seo=r.lhr.categories.seo;
    // The product intentionally noindexes guide pages with fewer than three verified candidates.
    const refs=seo.auditRefs.filter(a=>a.weight>0 && (expected.length>=3 || a.id!=='is-crawlable'))
      .filter(a=>typeof r.lhr.audits[a.id]?.score==='number');
    assert(refs.length>0);
    const applicableSeo=refs.reduce((s,a)=>s+a.weight*r.lhr.audits[a.id].score,0)/refs.reduce((s,a)=>s+a.weight,0);
    results.push({lighthouse:mode,scores:Object.fromEntries(Object.entries(r.lhr.categories).map(([k,v])=>[k,v.score])),applicableSeo,intentionallyNoindex:expected.length<3});
    assert((expected.length>=3?seo.score:applicableSeo)>=.9);
    assert(r.lhr.categories.accessibility.score>=.9);
   }
  }finally{await chrome.kill();}
  fs.writeFileSync(output+'/report.json',JSON.stringify({snapshotGeneratedAt:snapshot.generated_at,results},null,2));console.log(JSON.stringify(results));
 }finally{await browser.close();server.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
