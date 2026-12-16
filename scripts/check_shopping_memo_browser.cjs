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
 for(const engine of ['chromium','webkit']){
 const b=await pw[engine].launch(engine==='chromium'?{executablePath:process.env.CHROMIUM_BINARY,args:['--no-sandbox']}:{});
 try{for(const width of [320,390,1440]){
  const context=await b.newContext({viewport:{width,height:880},hasTouch:width<500,reducedMotion:'reduce'});
  try{
   const p=await context.newPage();p.setDefaultTimeout(26000);
   const errors=[],missing=[];p.on('pageerror',x=>errors.push(x.message));p.on('response',r=>{if(r.status()>=400&&!r.url().endsWith('favicon.ico'))missing.push(r.url());});
   await p.route(/^https?:\/\//,r=>r.request().url().startsWith(u)?r.continue():r.abort());
   await p.addInitScript(()=>{
     localStorage.setItem('food_cost_recipes_v1','["curry-rice","rice-tofu"]');
     if(navigator.userAgent.includes('HeadlessChrome'))return;
     Object.defineProperty(navigator,'clipboard',{value:{writeText:()=>Promise.reject(Error('denied test'))},configurable:true});
   });
   await p.goto(u+'saved/');
   const x=name=>p.locator('[data-'+name+']'), week=x('recipe-week'), memo=x('shopping-memo'), field=x('shopping-memo-text');
   const inventoryKey='food_cost_pantry_v1',weekKey='food_cost_recipe_week_v1';
   await week.locator(':scope>summary').click();await x('week-recipe').selectOption('curry-rice');await x('week-servings').selectOption('3');await x('week-save').click();
   await x('week-shop').click();A.equal(await x('shopping-mode').inputValue(),'week');
   A.match(await x('shopping-status').innerText(),/1日分の夕食/);
   await memo.locator(':scope>summary').click();await field.waitFor();
   A.match(await field.inputValue(),/^1週間の献立｜買い足しメモ/);
   A.match(await field.inputValue(),/【手持ち量を要確認】[\s\S]*パックご飯／必要 3食[\s\S]*レトルトカレー／必要 3食/);
   const rice=p.getByRole('textbox',{name:/パックご飯.*手持ち量/}),curry=p.getByRole('textbox',{name:/レトルトカレー.*手持ち量/});
   await rice.fill('1.5');await curry.fill('not numeric');
   A.match(await field.inputValue(),/【買い足す量】\n・パックご飯 1.5食/);
   A.match(await field.inputValue(),/【手持ち量を要確認】\n・レトルトカレー／必要 3食/);
   await curry.fill('3');A.doesNotMatch(await field.inputValue(),/レトルトカレー/);
   await x('shopping-shortage-only').check();A.doesNotMatch(await field.inputValue(),/レトルトカレー/);
   const before=await field.inputValue();A.ok(await field.evaluate(n=>n.readOnly));
   if(engine==='chromium')await context.grantPermissions(['clipboard-read','clipboard-write']);
   const action=x('shopping-memo-copy');A.ok((await action.boundingBox()).height>=42);
   if(width<500)await action.tap();else await action.press('Enter');
   if(engine==='chromium'){
     await p.waitForFunction(()=>document.querySelector('[data-shopping-memo-feedback]').textContent.includes('コピーしました'));
     A.equal(await p.evaluate(()=>navigator.clipboard.readText()),before);
   }else{
     await p.waitForFunction(()=>document.querySelector('[data-shopping-memo-feedback]').textContent.includes('選んだテキスト'));
     A.equal(await field.evaluate(n=>n.selectionEnd-n.selectionStart),before.length);
     A.ok(await field.evaluate(n=>document.activeElement===n));
   }
   A.deepEqual(await p.evaluate(([inv,w])=>[localStorage.getItem(inv),JSON.parse(localStorage.getItem(w))],[inventoryKey,weekKey]),[null,[['curry-rice',3],null,null,null,null,null,null]]);
   await field.scrollIntoViewIfNeeded();await p.screenshot({path:'proofs/'+engine+'-'+width+'-memo.jpg',type:'jpeg',quality:78});
   await x('shopping-shortage-only').uncheck();await rice.fill('3');A.match(await field.inputValue(),/入力した手持ち量で足ります/);
   await x('shopping-mode').selectOption('saved');
   const c=p.locator('[data-saved-recipe="curry-rice"] [data-shopping-include]');
   if(await c.isChecked())await c.uncheck();
   const tofu=p.locator('[data-saved-recipe="rice-tofu"] [data-shopping-include]');
   if(await tofu.isChecked())await tofu.uncheck();
   A.equal(await memo.isVisible(),false);
   await c.check();await p.locator('[data-saved-recipe="curry-rice"] [data-shopping-servings]').selectOption('4');
   A.match(await field.inputValue(),/^選んだ料理｜買い足しメモ/);
   A.match(await field.inputValue(),/パックご飯 1食/);
   await tofu.check();
   A.match(await field.inputValue(),/【分量を要確認】\n・だし・片栗粉・しょうゆ 適量（別途用意｜.+人前/);
   A.doesNotMatch((await field.inputValue()).split('【手持ち量を要確認】')[0],/だし・片栗粉・しょうゆ/);
   A.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
   const plain=await b.newContext({viewport:{width,height:880},javaScriptEnabled:false});
   const plainP=await plain.newPage();await plainP.goto(u+'saved/');A.equal(await plainP.locator('[data-shopping-memo]').isVisible(),false);await plain.close();
   A.deepEqual(errors,[]);A.deepEqual(missing,[]);
   const row={engine,width,liveComputedShortages:true,invalidAndUnknownNeverCountedAsShortage:true,coveredRowsOmitted:true,clipboardOrSelectedFallback:true,unchangedPantryAndPlan:true,weeklyAndSelectedModes:true,noJsHidden:true,horizontalOverflow:false};
   results.push(row);console.log(JSON.stringify(row));
  }finally{await context.close();}
 }}finally{await b.close();}
 }
 fs.writeFileSync('shopping-memo-browser.json',JSON.stringify(results,null,2));
})().catch(err=>{console.error(err);process.exitCode=1;}).finally(()=>server.close());
