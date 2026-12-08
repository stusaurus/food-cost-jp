const A=require('node:assert/strict'), fs=require('node:fs'),{createServer}=require('node:http'),{resolve,join,extname}=require('node:path');
const pw=require(process.env.PLAYWRIGHT_PACKAGE||'playwright'), root=resolve('repo/site'), prefix='/food-cost-jp/';
const MIME={'.html':'text/html; charset=utf-8','.js':'application/javascript; charset=utf-8','.css':'text/css','.webp':'image/webp','.json':'application/json'};
const server=createServer((req,res)=>{
 try{
  const route=decodeURIComponent(new URL(req.url,'http://127.0.0.1').pathname);
  if(!route.startsWith(prefix))return res.writeHead(404).end();
  let p=resolve(root,route.slice(prefix.length));
  if(p!==root&&!p.startsWith(root+'/'))return res.writeHead(404).end();
  if(fs.statSync(p).isDirectory())p=join(p,'index.html');
  res.writeHead(200,{'Content-Type':MIME[extname(p)]||'application/octet-stream'});
  return res.end(fs.readFileSync(p));
 }catch{return res.writeHead(404).end();}
});
(async()=>{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 const u='http://127.0.0.1:'+server.address().port+prefix, results=[];
 const quote=JSON.parse(fs.readFileSync(join(root,'recipes/budget-v1.json'))),stamp=Date.parse(quote.observed);
 const expected=quote.rows.find(r=>r[0]==='curry-rice');A.ok(quote.total===1000&&expected&&!expected[1]);
 const cut=expected[2][1][0];
 for(const engine of ['chromium','webkit']){
 const b=await pw[engine].launch(engine==='chromium'?{executablePath:process.env.CHROMIUM_BINARY,args:['--no-sandbox']}:{});
 try{for(const width of [320,390,1440]){
  const context=await b.newContext({viewport:{width,height:880},hasTouch:width<500,reducedMotion:'reduce'});
  try{
   const p=await context.newPage();p.setDefaultTimeout(26000);
   const errors=[],missing=[];p.on('pageerror',x=>errors.push(x.message));p.on('response',r=>{if(r.status()>=400&&!r.url().endsWith('favicon.ico'))missing.push(r.url());});
   await p.route(/^https?:\/\//,r=>r.request().url().startsWith(u)?r.continue():r.abort());
   await p.addInitScript(time=>{Date.now=()=>time+3*86400000;},stamp);
   await p.goto(u+'saved/');
   const x=name=>p.locator('[data-'+name+']'),week=x('recipe-week'),budget=x('meal-budget'),candidate=budget.locator('[data-budget-recipe="curry-rice"]');
   const savedKey='food_cost_recipes_v1',weekKey='food_cost_recipe_week_v1',inventoryKey='food_cost_pantry_v1';
   const snapshot=()=>p.evaluate(keys=>keys.map(k=>localStorage.getItem(k)),[savedKey,weekKey,inventoryKey]);
   await week.locator(':scope>summary').click();await budget.locator(':scope>summary').click();
   await x('budget-servings').selectOption('2');
   const run=async()=>{await x('budget-run').click();await p.waitForFunction(()=>!document.querySelector('[data-budget-run]').disabled);};
   await x('budget-limit').fill(String(cut-1));await run();A.equal(await candidate.count(),0);
   await x('budget-limit').fill(String(cut));await run();await candidate.waitFor();
   A.match(await x('budget-status').innerText(),/JST/);
   A.match(await candidate.innerText(),new RegExp('掲載食材の使用分 '+cut+'円[\\s\\S]*／ 2人前'));
   const initial=await snapshot();A.deepEqual(initial,[null,null,null]);
   const action=candidate.locator('[data-budget-plan="curry-rice"]');
   A.match(await action.getAttribute('aria-label'),/2人前.*保存して献立に入力/);A.ok((await action.boundingBox()).height>=44);
   await candidate.scrollIntoViewIfNeeded();
   await p.screenshot({path:'proofs/'+engine+'-'+width+'-quote.jpg',type:'jpeg',quality:78});
   if(width<500)await action.tap();else await action.press('Enter');
   A.equal(await x('week-recipe').inputValue(),'curry-rice');A.equal(await x('week-servings').inputValue(),'2');
   A.ok(await x('week-day').evaluate(el=>document.activeElement===el));
   A.match(await x('week-status').innerText(),/まだ保存していません/);
   A.deepEqual(await snapshot(),['["curry-rice"]',null,null]);
   await x('week-day').selectOption('3');await x('week-save').click();
   const committed=await snapshot();A.deepEqual(JSON.parse(committed[1]),[null,null,null,['curry-rice',2],null,null,null]);
   A.equal(committed[2],null);A.match(await x('week-status').innerText(),/木曜日の献立を保存/);
   await x('week-shop').click();A.equal(await x('shopping-mode').inputValue(),'week');
   A.match(await x('shopping-status').innerText(),/1日分の夕食/);
   await x('week-day').selectOption('3');
   await action.press('Enter');A.equal(await x('week-day').inputValue(),'0');A.deepEqual(await snapshot(),committed);
   await x('budget-servings').selectOption('3');A.equal(await action.count(),0);A.match(await x('budget-status').innerText(),/条件が変わりました/);
   const expired='**/recipes/budget-v1.json';
   const stale=r=>r.fulfill({json:{...quote,observed:new Date(stamp-15*86400000).toISOString()}});
   await p.route(expired,stale);await run();A.equal(await x('budget-plan').count(),0);A.match(await x('budget-status').innerText(),/7日以内の価格を確認できない/);await p.unroute(expired,stale);
   await x('week-day').selectOption('3');
   A.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
   await p.screenshot({path:'proofs/'+engine+'-'+width+'-week.jpg',type:'jpeg',quality:78});
   const plain=await b.newContext({viewport:{width,height:880},javaScriptEnabled:false});
   const staticPage=await plain.newPage();await staticPage.goto(u+'saved/');A.equal(await staticPage.locator('[data-meal-budget]').isVisible(),false);await plain.close();
   A.deepEqual(errors,[]);A.deepEqual(missing,[]);
   const row={engine,width,onlyExplicitSavedRecipeInitially:true,editorUsesQuotedPortions:true,weekdayRequiresConfirm:true,shoppingUsesSavedWeek:true,noDuplicateOrOverwrite:true,staleFailsClosed:true,resetInvalidatesQuote:true,noJsHidden:true,horizontalOverflow:false};
   results.push(row);console.log(JSON.stringify(row));
  }finally{await context.close();}
 }}finally{await b.close();}
 }
 fs.writeFileSync('budget-week-browser.json',JSON.stringify(results,null,2));
})().catch(err=>{console.error(err);process.exitCode=1;}).finally(()=>server.close());
