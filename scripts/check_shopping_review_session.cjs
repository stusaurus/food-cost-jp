const A=require('node:assert/strict'),fs=require('node:fs'),{resolve,join,extname}=require('node:path'),{createServer}=require('node:http');
const pw=require(process.env.PLAYWRIGHT_PACKAGE||'playwright'),root=resolve('repo/site'),prefix='/food-cost-jp/';
const mime={'.html':'text/html; charset=utf-8','.js':'application/javascript','.json':'application/json','.css':'text/css','.webp':'image/webp'};
const server=createServer((req,res)=>{try{
 const route=decodeURIComponent(new URL(req.url,'http://127.0.0.1').pathname);
 if(!route.startsWith(prefix))return res.writeHead(404).end();let p=resolve(root,route.slice(prefix.length));
 if(p!==root&&!p.startsWith(root+'/'))return res.writeHead(404).end();
 if(fs.statSync(p).isDirectory())p=join(p,'index.html');
 res.writeHead(200,{'Content-Type':mime[extname(p)]||'application/octet-stream'}).end(fs.readFileSync(p));
}catch{return res.writeHead(404).end();}});
(async()=>{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 const base='http://127.0.0.1:'+server.address().port+prefix;
 const week='food_cost_recipe_week_v1',saved='food_cost_recipes_v1',stock='food_cost_pantry_v1',review='food_cost_shopping_review_session_v1';
 const riceKey=JSON.stringify(['パックご飯','食','掲載食材',false]),rows=[];
 for(const engine of process.env.ENGINE?[process.env.ENGINE]:['chromium','webkit']){
 const b=await pw[engine].launch(engine==='chromium'?{executablePath:process.env.CHROMIUM_BINARY,args:['--no-sandbox']}:{});
 try{for(const width of [320,390,1440]){
  const c=await b.newContext({viewport:{width,height:920},hasTouch:width<500,reducedMotion:'reduce'});
  try{
   const errs=[],missing=[];
   const init=async(p)=>{
    p.setDefaultTimeout(20000);p.on('pageerror',err=>errs.push(err.message));p.on('response',res=>{if(res.status()>=400&&!res.url().endsWith('/favicon.ico'))missing.push(res.url())});
    await p.route(/^https?:\/\//,r=>r.request().url().startsWith(base)?r.continue():r.abort());
    await p.addInitScript(([saved,week,stock,riceKey])=>{
     localStorage.setItem(saved,localStorage.getItem(saved)||'["curry-rice","rice-tofu"]');
     localStorage.setItem(week,localStorage.getItem(week)||JSON.stringify([['curry-rice',2],null,null,['rice-tofu',3],null,['rice-tofu',2],null]));
     localStorage.setItem(stock,localStorage.getItem(stock)||JSON.stringify([[riceKey,40]]));
    },[saved,week,stock,riceKey]);
   };
   const p=await c.newPage();await init(p);await p.goto(base+'saved/',{waitUntil:'domcontentloaded'});
   const field=p.locator('[data-shopping-mode]'),list=p.locator('[data-shopping-list]');
   const check=(where=list)=>where.locator('input[data-shopping-review][aria-label^="パックご飯 "]').first();
   const data=()=>p.evaluate(()=>Object.fromEntries(Object.entries(localStorage)));
   const raw=()=>p.evaluate(key=>JSON.parse(sessionStorage.getItem(key)||'null'),review);
   const memo=()=>p.locator('[data-shopping-memo-text]').inputValue();
   const reload=async()=>{await p.reload({waitUntil:'domcontentloaded'});await field.selectOption('week');await check().waitFor()};
   const toggle=()=>width<500?check().tap():check().click();
   await field.selectOption('week');const before=await data(),text=await memo();
   A.match(await p.locator('[data-shopping-panel]').innerText(),/確認チェックは購入の記録ではありません。同じタブで当日に開き直したとき/);
   A.equal(await check().isChecked(),false);await toggle();
   A.equal(await check().isChecked(),true);A.equal((await raw()).rows.length,1);A.match((await raw()).rows[0][0],/^w:/);
   A.equal(await memo(),text);A.deepEqual(await data(),before);
   await reload();A.equal(await check().isChecked(),true);A.equal(await memo(),text);
   await p.goto(base+'categories/rice/',{waitUntil:'domcontentloaded'});
   await p.goto(base+'saved/',{waitUntil:'domcontentloaded'});await field.selectOption('week');
   A.equal(await check().isChecked(),true);
   const other=await c.newPage();await init(other);await other.goto(base+'saved/',{waitUntil:'domcontentloaded'});
   await other.locator('[data-shopping-mode]').selectOption('week');
   A.equal(await check(other.locator('[data-shopping-list]')).isChecked(),false);await other.close();
   // Quantity change invalidates the check; reverting and reloading must not resurrect it.
   const end=p.locator('[data-shopping-day-end]');
   await end.selectOption('3');A.equal(await check().isChecked(),false);
   await end.selectOption('6');A.equal(await check().isChecked(),false);await reload();A.equal(await check().isChecked(),false);
   await toggle();
   const stockInput=list.locator('input[aria-label^="パックご飯 掲載食材の手持ち量"]');
   await stockInput.fill('1');A.equal(await check().isChecked(),false);A.equal(await raw(),null);
   await reload();A.equal(await check().isChecked(),false);
   await toggle();const old=await raw();await p.evaluate(([key,v])=>sessionStorage.setItem(key,JSON.stringify(v)),[review,{...old,day:'1999-1-1'}]);
   await reload();A.equal(await check().isChecked(),false);
   await p.evaluate(key=>sessionStorage.setItem(key,'!bad json'),review);
   await reload();A.equal(await check().isChecked(),false);await toggle();A.equal(await check().isChecked(),true);
   await p.locator('[data-shopping-unreviewed-only]').check();A.equal(await check().isVisible(),false);A.equal(await memo(),text);
   await reload();A.equal(await p.locator('[data-shopping-unreviewed-only]').isChecked(),false);A.equal(await check().isChecked(),true);
   A.deepEqual(await data(),before);A.deepEqual(errs,[]);A.deepEqual(missing,[]);
   A.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
   if(width===390){
    const line=check().locator('..').locator('..');await line.scrollIntoViewIfNeeded();
    await line.screenshot({path:resolve('proofs',engine+'-390-check-restored.png'),animations:'disabled'});
   }
   const result={engine,width,sameTabRestore:true,separateTabClean:true,amountAndStockInvalidate:true,expiredAndMalformedIgnored:true,filterResetsButCheckRestores:true,neverWritesStockPlanOrPurchase:true};
   rows.push(result);console.log(JSON.stringify(result));
  } finally {await c.close()}
 }} finally {await b.close()}
 }
 fs.writeFileSync('session-proof-'+(process.env.ENGINE||'both')+'.json',JSON.stringify(rows,null,2)+'\n');
})().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>server.close());
