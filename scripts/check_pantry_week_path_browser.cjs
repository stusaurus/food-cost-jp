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
   await p.goto(u+'saved/');
   const x=name=>p.locator('[data-'+name+']');
   const add=async(name,unit,kind,n)=>{
    const v=JSON.stringify([name,unit,kind,false]);
    await x('pantry-material').selectOption(v);await x('pantry-amount').fill(String(n));await x('pantry-add').click();return v;
   };
   const jump=x('pantry-finder-jump');A.equal(await jump.isVisible(),true);A.ok((await jump.boundingBox()).height>=44);
   await jump.focus();await jump.press('Enter');await p.waitForURL('**/saved/#pantry-finder');
   A.match(await x('pantry-finder-status').innerText(),/登録して保存/);
   A.equal(await x('pantry-finder-focus').isDisabled(),true);
   const milk=await add('牛乳','ml','別途用意',150);
   for(const row of [
    ['オートミール','g','掲載食材',120],['かぼちゃ','g','別途用意',250],
    ['グラノーラ','g','掲載食材',100],['りんご','g','別途用意',180],
   ])await add(...row);
   A.equal(await x('pantry-finder-focus').isDisabled(),true);
   await x('pantry-save').click();await x('pantry-finder-focus').selectOption(milk);
   const one=x('pantry-finder-results').locator('li').filter({has:p.locator('a[href="../#recipe-oat-pumpkin"]')});
   const other=x('pantry-finder-results').locator('li').filter({has:p.locator('a[href="../#recipe-granola-apple"]')});
   await one.waitFor();await other.waitFor();
   A.match(await one.innerText(),/全登録材料が足りる[\s\S]*牛乳 150mlを使い切る目安/);
   A.match(await other.innerText(),/150mlを使い切る/);
   await add('牛乳','ml','別途用意',190);A.match(await one.innerText(),/150mlを使い切る/);
   await x('pantry-save').click();A.match(await one.innerText(),/150ml使い、40ml残る/);
   await p.locator('#pantry-finder').scrollIntoViewIfNeeded();
   A.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
   await p.screenshot({path:'proofs/'+engine+'-'+width+'-use-up.jpg',type:'jpeg',quality:86});
   await x('pantry-finder-mode').selectOption('near');await x('pantry-finder-servings').selectOption('2');
   A.match(await one.innerText(),/牛乳：必要 300ml、あと 110ml必要/);
   // Save from the pantry without committing a meal or changing the pantry.
   const snapshot=()=>p.evaluate(()=>['food_cost_recipes_v1','food_cost_recipe_week_v1','food_cost_pantry_v1'].map(k=>localStorage.getItem(k)));
   const before=await snapshot();A.equal(before[1],null);
   const action=one.locator('[data-pantry-plan="oat-pumpkin"]');
   A.match(await action.getAttribute('aria-label'),/届いたら作るリストに保存/);
   if(width<500)await action.tap();else await action.press('Enter');
   const afterSave=await snapshot();A.deepEqual(JSON.parse(afterSave[0]),['oat-pumpkin']);
   A.equal(afterSave[1],before[1]);A.equal(afterSave[2],before[2]);
   A.match(await x('pantry-finder-action').innerText(),/を保存しました/);
   A.equal(await action.getAttribute('data-recipe-kept'),'true');
   A.ok(await action.evaluate(el=>document.activeElement===el));
   A.ok((await action.boundingBox()).height>=44);
   await action.press('Enter');
   A.equal(await x('week-recipe').inputValue(),'oat-pumpkin');
   A.equal(await x('week-servings').inputValue(),'2');
   A.match(await x('week-status').innerText(),/まだ保存していません/);
   A.equal((await snapshot())[1],null);A.equal((await snapshot())[2],before[2]);
   // Explicit save commits to the selected calendar, using the original editor.
   await x('week-day').selectOption('3');await x('week-save').click();
   const planned=await snapshot();A.deepEqual(JSON.parse(planned[1]),[null,null,null,['oat-pumpkin',2],null,null,null]);
   A.equal(planned[2],before[2]);A.match(await x('week-status').innerText(),/木曜日の献立を保存/);
   await p.screenshot({path:'proofs/'+engine+'-'+width+'-week.jpg',type:'jpeg',quality:86});
   const link=one.locator('a[href="../#recipe-oat-pumpkin"]');A.ok((await link.boundingBox()).height>=44);
   await link.press('Enter');await p.waitForURL('**/#recipe-oat-pumpkin');
   await p.locator('#recipe-oat-pumpkin').waitFor({state:'visible'});
   await p.goto(u+'saved/#pantry-finder');
   A.match(await x('pantry-finder-focus').locator('option').filter({hasText:'牛乳 190ml'}).innerText(),/190ml/);
   await add('牛乳','ml','別途用意',0);await x('pantry-save').click();
   A.equal(await x('pantry-finder-focus').locator('option').filter({hasText:'牛乳'}).count(),0);
   A.deepEqual(errors,[]);A.deepEqual(missing,[]);
   const row={engine,width,savesIdOnly:true,weeklyDraftUsesTwoServings:true,explicitThursdayCommit:true,confirmedOnly:true,inStock150ThenRemaining40:true,multiplyingByTwoShort110:true,realRecipeAnchor:true,zeroStockRemoved:true,horizontalOverflow:false};
   results.push(row);console.log(JSON.stringify(row));
  }finally{await context.close();}
 }}finally{await b.close();}
 }
 fs.writeFileSync('browser-proof.json',JSON.stringify(results,null,2));
})().catch(err=>{console.error(err);process.exitCode=1;}).finally(()=>server.close());
