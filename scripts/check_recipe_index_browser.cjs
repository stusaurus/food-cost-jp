const A=require('node:assert/strict'),fs=require('node:fs'),{join}=require('node:path'),{createServer}=require('node:http');
const pw=require(process.env.PLAYWRIGHT_PACKAGE||'playwright');
const root=process.argv[2]||'site',prefix='/food-cost-jp/';
const count=Number(fs.readFileSync(join(root,'index.html'),'utf8').match(/data-recipe-total="(\d+)"/)[1]);
const host=createServer((req,res)=>{
 const path=new URL(req.url,'http://localhost').pathname;if(!path.startsWith(prefix))return res.writeHead(404).end();
 let rel=path.slice(prefix.length);if(!rel||rel.endsWith('/'))rel+='index.html';
 const mime={html:'text/html; charset=utf-8',js:'text/javascript; charset=utf-8',json:'application/json',css:'text/css; charset=utf-8',webp:'image/webp'};
 try{return res.writeHead(200,{'Content-Type':mime[rel.split('.').at(-1)]||'application/octet-stream'}).end(fs.readFileSync(join(root,rel)));}
 catch{return res.writeHead(404).end();}
});
(async()=>{
 await new Promise(done=>host.listen(0,'127.0.0.1',done));
 const base='http://127.0.0.1:'+host.address().port+prefix,engine=process.env.ENGINE||'chromium';
 const browsers=[];
 const koshari='rice-koshari-pantry';
 async function page(width,options={}){
  const browser=await pw[engine].launch();browsers.push(browser);
  const p=await browser.newPage({viewport:{width,height:900},hasTouch:width<500,...options});
  await p.route('**/*',r=>r.request().url().startsWith(base)?r.continue():r.abort());
  return [p,browser];
 }
 async function result(p,n){await p.locator('[data-recipe-count]').getByText(`${n} / ${count}種類`,{exact:true}).waitFor();}
 try{
 for(const width of [320,390,1440]){
  const [p,browser]=await page(width);p.setDefaultTimeout(15000);
  const urls=[],errors=[];p.on('pageerror',e=>errors.push(e.message));
  p.on('request',r=>{if(r.resourceType()==='fetch')urls.push(new URL(r.url()).pathname);});
  await p.goto(base);const q=p.locator('[data-recipe-query]');
  await q.waitFor();A.deepEqual(urls,[]);
  let release,started;
  const parked=new Promise(ok=>{release=ok;});
  const observed=new Promise(ok=>{started=ok;});
  await p.route('**/recipes/search-v1-*/'+koshari+'.json',async r=>{started();await parked;await r.fallback();});
  await q.fill('コシャリ');await observed;
  await q.fill('存在しない料理１２３');await result(p,0);
  const late=p.waitForResponse(r=>r.url().endsWith(koshari+'.json'));release();await late;
  await p.locator('[data-recipe-no-results]').waitFor();
  A.equal(await p.locator('#recipe-'+koshari).count(),0);
  A.deepEqual(urls.map(s=>s.split('/').at(-1)),['index.json',koshari+'.json']);
  await q.fill('コシャリ');await result(p,1);
  const card=p.locator('#recipe-'+koshari);
  await card.locator('.recipe-method summary').click();
  await card.locator('.recipe-ingredients-panel summary').click();
  const market=card.locator('a.recipe-category').first();
  A.equal(await market.getAttribute('href'),base+'categories/rice/');
  await card.locator('details.recipe-servings summary').click();
  await card.locator('[data-serving-count]').selectOption('3');
  A.match(await card.locator('[data-serving-output]').textContent(),/乾燥緑レンズ豆 90g/);
  await card.locator('[data-recipe-save]').click();
  const pack=p.waitForResponse(r=>r.url().endsWith('/bucket-pack-rice.json'));
  await q.fill('パックご飯');await pack;
  await p.waitForFunction(()=>!document.querySelector('.recipe-library').hasAttribute('aria-busy'));
  A.equal(urls.filter(s=>s==='/food-cost-jp/recipes/').length,0);
  const all=new Set([...fs.readFileSync(join(root,'recipes/index.html'),'utf8').matchAll(/<article class="recipe-card"[^>]+data-recipe="([^"]+)"[^>]+data-recipe-keywords="([^"]+)"/g)].filter(m=>m[2].includes('パックご飯')).map(m=>m[1]));
  const actual=await p.locator('#pantry-recipes article.recipe-card:not([hidden])').evaluateAll(e=>e.map(n=>n.dataset.recipe));
  A.ok(actual.length>8);A.deepEqual(new Set(actual),all);A.equal(actual.length,all.size);
  if(width===390&&process.env.PROOF_DIR)await p.screenshot({path:join(process.env.PROOF_DIR,engine+'-390-pack-rice-results.png')});
  const full=p.waitForResponse(r=>r.url()===base+'recipes/');
  await q.fill('卵');await full;
  await p.waitForFunction(()=>!document.querySelector('.recipe-library').hasAttribute('aria-busy'));
  A.equal(urls.filter(s=>s==='/food-cost-jp/recipes/').length,1);
  A.ok((await p.locator('[data-recipe-count]').textContent()).match(/^\d+ \/ \d+種類$/));
  await q.fill('コシャリ');await result(p,1);
  A.equal(await card.locator('[data-serving-count]').inputValue(),'3');
  A.equal(await card.locator('[data-recipe-save]').getAttribute('aria-pressed'),'true');
  A.equal(await card.locator('.recipe-method').getAttribute('open'),'');
  A.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  A.deepEqual(errors,[]);
  if(width===390&&process.env.PROOF_DIR)await card.screenshot({path:join(process.env.PROOF_DIR,engine+'-390-narrow-result.png')});
  await browser.close();
 }
 for(const scenario of ['stale','duplicate','broken-markup','superseded']){
  const [p,browser]=await page(390);p.setDefaultTimeout(15000);
  const paths=[];p.on('request',r=>{if(r.resourceType()==='fetch')paths.push(new URL(r.url()).pathname);});
  let notify,go;
  const observed=new Promise(r=>{notify=r;});const paused=new Promise(r=>{go=r;});
  await p.route('**/recipes/search-v1-*/bucket-pack-rice.json',async r=>{
   notify();
   if(scenario==='superseded'){await paused;await r.fallback();return;}
   const fetched=await r.fetch(), payload=await fetched.json();
   if(scenario==='stale')payload.revision='outdated';
   if(scenario==='duplicate')payload.cards[1][0]=payload.cards[0][0];
   if(scenario==='broken-markup')payload.cards[0][1]='<article class="recipe-card" id="wrong"></article>';
   await r.fulfill({json:payload});
  });
  await p.goto(base+'deals/');const query=p.locator('[data-recipe-query]');
  await query.fill('パックご飯');await observed;
  if(scenario==='superseded'){
   await query.fill('コシャリ');await result(p,1);
   const late=p.waitForResponse(r=>r.url().endsWith('/bucket-pack-rice.json'));go();await late;
   await result(p,1);A.equal(await p.locator('#pantry-recipes article:not([hidden])').count(),1);
   A.equal(paths.filter(s=>s==='/food-cost-jp/recipes/').length,0);
  }else{
   await p.waitForFunction(()=>!document.querySelector('.recipe-library').hasAttribute('aria-busy'));
   A.equal(paths.filter(s=>s==='/food-cost-jp/recipes/').length,1);
   A.ok(await p.locator('#pantry-recipes article:not([hidden])').count()>8);
   A.equal(await p.locator('#wrong').count(),0);
  }
  await browser.close();
 }
 for(const failure of ['stale-index','broken-fragment','both-unavailable']){
  const [p,browser]=await page(390);p.setDefaultTimeout(12000);
  if(failure==='stale-index')await p.route('**/recipes/search-v1-*/index.json',r=>r.fulfill({json:{v:1,revision:'outdated',rows:[]}}));
  if(failure==='broken-fragment')await p.route('**/recipes/search-v1-*/'+koshari+'.json',r=>r.fulfill({json:{v:1,revision:'outdated',id:koshari,card:'invalid'}}));
  if(failure==='both-unavailable'){
   await p.route('**/recipes/search-v1-*/index.json',r=>r.abort());
   await p.route(base+'recipes/',r=>r.abort());
  }
  await p.goto(base+'deals/');
  const q=p.locator('[data-recipe-query]');await q.fill('コシャリ');
  if(failure==='both-unavailable'){
   await p.getByText('検索結果を表示できませんでした').waitFor();
   A.equal(await p.locator('[data-recipe-no-results]').isVisible(),false);
   A.equal(await p.getByRole('link',{name:'レシピ一覧を別ページで見る'}).getAttribute('href'),'../recipes/');
  }else{
   await result(p,1);await p.locator('#recipe-'+koshari).waitFor();
  }
  await browser.close();
 }
 }finally{await Promise.all(browsers.map(browser=>browser.close().catch(()=>{})));}
 console.log(engine,'320/390/1440: no startup fetch, narrow/no-result/category pack/full catalogue, stale or broken category fallback and superseded guard, state preserved, and independent full fallback');
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>host.close());
