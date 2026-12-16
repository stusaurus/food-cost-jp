const A=require('node:assert/strict'),fs=require('node:fs'),{resolve,join,extname}=require('node:path'),{createServer}=require('node:http');
const pw=require(process.env.PLAYWRIGHT_PACKAGE||'playwright'), root=resolve('repo/site'), prefix='/food-cost-jp/';
const mime={'.html':'text/html; charset=utf-8','.js':'application/javascript','.json':'application/json','.css':'text/css','.webp':'image/webp'};
const server=createServer((req,res)=>{try{
 const route=decodeURIComponent(new URL(req.url,'http://127.0.0.1').pathname);
 if(!route.startsWith(prefix))return res.writeHead(404).end();let p=resolve(root,route.slice(prefix.length));if(p!==root&&!p.startsWith(root+'/'))return res.writeHead(404).end();if(fs.statSync(p).isDirectory())p=join(p,'index.html');
 res.writeHead(200,{'Content-Type':mime[extname(p)]||'application/octet-stream'}).end(fs.readFileSync(p));
}catch{return res.writeHead(404).end();}});
(async()=>{
 await new Promise(ok=>server.listen(0,"127.0.0.1",ok));const base="http://127.0.0.1:"+server.address().port+prefix;
 // Two real tabs use the same browser-origin storage.
 const stockKey='food_cost_pantry_v1',keep='food_cost_recipes_v1',rice=JSON.stringify(['パックご飯','食','掲載食材',false]);
 for(const engine of process.env.BASELINE?['chromium']:['chromium','webkit']){
 const b=await pw[engine].launch(engine==='chromium'?{executablePath:process.env.CHROMIUM_BINARY,args:['--no-sandbox']}:{});try{
 for(const width of process.env.BASELINE?[390]:[320,390,1440]){
 const c=await b.newContext({viewport:{width,height:880},hasTouch:width<500,reducedMotion:'reduce'});
 try{
   await c.route(/^https?:\/\//g,r=>r.request().url().startsWith(base)?r.continue():r.abort());
   await c.addInitScript(([k,s,r])=>{if(localStorage.getItem(k)===null)localStorage.setItem(k,'["rice-tofu"]');if(localStorage.getItem(s)===null)localStorage.setItem(s,JSON.stringify([[r,40]]));},[keep,stockKey,rice]);
   const p=await c.newPage(),other=await c.newPage(); p.setDefaultTimeout(10000); other.setDefaultTimeout(10000);
   const errors=[]; p.on('pageerror',e=>errors.push(e.message));other.on('pageerror',e=>errors.push(e.message));
   await p.goto(base+'saved/');await other.goto(base+'saved/');
   const row=z=>z.locator('[data-shopping-list] > li').filter({has:z.getByRole('checkbox',{name:/^パックご飯 /})});
   const inp=z=>row(z).locator('input[type=text]'),res=z=>row(z).locator('.recipe-stock-result');
   const memo=p.locator('[data-shopping-memo-text]'),copy=p.locator('[data-shopping-memo-copy]'),feedback=p.locator('[data-shopping-memo-feedback]');
   const until=(page,s,v)=>page.waitForFunction(([name,text])=>[...document.querySelectorAll(name)].some(el=>el.textContent.includes(text)),[s,v]);
   const save=async z=>{await z.locator('[data-pantry-add]').scrollIntoViewIfNeeded();await z.locator('[data-pantry-save]').click();};
   const open=async z=>{const s=z.locator('details').filter({has:z.locator('[data-pantry-save]')}).last().locator(':scope > summary');if(await s.count()===1&&!(await s.locator('..').getAttribute('open')))await s.click();};
   await open(p);await open(other);
   A.match(await res(p).textContent(),/在庫で足りる/);
   await inp(other).fill('3');await save(other);
   await p.waitForFunction(()=>[...document.querySelectorAll('[data-shopping-list] input[type=text]')].some(x=>x.getAttribute('aria-label').startsWith('パックご飯 ')&&x.value==='3'));
   await inp(p).fill('0');A.match(await res(p).textContent(),/買い足す量 1食/);A.match(await memo.inputValue(),/パックご飯 1食/);
   await inp(other).fill('8');await save(other);
   await until(p,'[data-pantry-status]','別の画面で食品庫が変更されました');
   const observed={result:await res(p).textContent(),memo:await memo.inputValue(),copyDisabled:await copy.isDisabled(),draft:await inp(p).inputValue()};
   if(process.env.BASELINE){A.match(observed.result,/買い足す量 1食/);A.match(observed.memo,/パックご飯 1食/);A.equal(observed.copyDisabled,false);console.log(JSON.stringify({preExistingConflict:observed}));continue;}
   A.match(observed.result,/最新の保存済み食品庫/);A.equal(observed.memo,'');A.equal(observed.copyDisabled,true);A.equal(observed.draft,'0');
   A.match(await feedback.textContent(),/買い足しメモを一時停止/);
   A.equal(await p.evaluate(k=>JSON.parse(localStorage.getItem(k))[0][1],stockKey),80);
   const box=await p.locator('[data-shopping-memo]').boundingBox();A.ok(box.width<=width);
   await p.locator('[data-pantry-reload]').click();
   A.equal(await inp(p).inputValue(),'8');A.match(await res(p).textContent(),/在庫で足りる/);A.doesNotMatch(await memo.inputValue(),/パックご飯 1食/);
   A.equal(await copy.isDisabled(),false);A.deepEqual(errors,[]);
   console.log(JSON.stringify({engine,width,cleanSync:true,dirtyDraftPreserved:true,staleShortageHidden:true,staleMemoCleared:true,copyBlocked:true,noStockLoss:true,explicitRecovery:true}));
 }finally{await c.close();}
 }}finally{await b.close();}
 }
})().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>server.close());
