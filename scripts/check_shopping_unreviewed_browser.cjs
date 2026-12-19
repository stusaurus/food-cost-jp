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
 await new Promise(done=>server.listen(0,'127.0.0.1',done));
 const base='http://127.0.0.1:'+server.address().port+prefix;
 const saved='food_cost_recipes_v1',week='food_cost_recipe_week_v1',stock='food_cost_pantry_v1';
 const riceKey=JSON.stringify(['パックご飯','食','掲載食材',false]),rows=[];
 const engines=process.env.ENGINE?[process.env.ENGINE]:['chromium','webkit'];
 for(const engine of engines){
 const b=await pw[engine].launch(engine==='chromium'?{executablePath:process.env.CHROMIUM_BINARY,args:['--no-sandbox']}:{});
 try{for(const width of process.env.WIDTH?[Number(process.env.WIDTH)]:[320,390,1440]){
  const c=await b.newContext({viewport:{width,height:920},hasTouch:width<500,reducedMotion:'reduce'});
  try{
   const errs=[],missing=[],p=await c.newPage();p.setDefaultTimeout(35000);p.on('pageerror',err=>errs.push(err.message));p.on('response',res=>{if(res.status()>=400&&!res.url().endsWith('/favicon.ico'))missing.push(res.url());});
   await p.route(/^https?:\/\//,r=>r.request().url().startsWith(base)?r.continue():r.abort());
   await p.addInitScript(([saved,week,stock,riceKey])=>{
    if(!localStorage.getItem(saved))localStorage.setItem(saved,'["curry-rice","rice-tofu"]');
    if(!localStorage.getItem(week))localStorage.setItem(week,JSON.stringify([['curry-rice',2],null,null,['rice-tofu',3],null,['rice-tofu',2],null]));
    if(!localStorage.getItem(stock))localStorage.setItem(stock,JSON.stringify([[riceKey,40]]));
   },[saved,week,stock,riceKey]);
   await p.goto(base+'saved/');
   const $=s=>p.locator(s),touch=async l=>width<500?l.tap():l.click();
   const data=()=>p.evaluate(()=>Object.fromEntries(Object.entries(localStorage)));
   const field=$('[data-shopping-mode]'),range=$('[data-shopping-day-start]'),end=$('[data-shopping-day-end]');
   const label=$('[data-shopping-unreviewed-only]'),short=$('[data-shopping-shortage-only]');
   const status=$('[data-shopping-status]'),memo=$('[data-shopping-memo-text]'),list=$('[data-shopping-list]');
   const empty=$('[data-shopping-review-empty]'),stockEmpty=$('[data-shopping-stock-empty]');
   const rr=list.locator('li[data-stock-key]').filter({has: p.locator('small', {hasText:'掲載食材'})});
   const rice=list.locator('li').filter({has: p.locator('input[aria-label^="パックご飯 "]')});
   const rcheck=rice.locator('[data-shopping-review]');
   const isVisible=()=>list.locator(':scope > li:not([hidden])');
   const assertRound=async()=>A.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true);
   await field.selectOption('week');
   if(process.env.BASELINE){A.equal(await label.count(),0);console.log(engine,width,'no unreviewed control in baseline');continue}
   await label.waitFor();
   await A.doesNotReject(()=>rcheck.waitFor());
   const before=await data(), beforeMemo=await memo.inputValue();
   const total=await isVisible().count();A.ok(total>=3&&await rr.count()>0);
   const labelBox=await label.locator('..').boundingBox();A.ok(labelBox.width>=120&&labelBox.height>=27,labelBox);
   await touch(label);A.equal(await label.isChecked(),true);
   A.equal(await isVisible().count(),total);
   await rcheck.focus();await rcheck.press('Space');
   A.equal(await rcheck.isChecked(),true);A.equal(await rice.isVisible(),false);
   A.equal(await isVisible().count(),total-1);
   A.equal(await p.evaluate(()=>document.activeElement?.hasAttribute('data-shopping-review')),true);
   A.match(await status.textContent(),new RegExp('未確認 '+(total-1)+'件表示'));
   A.equal(await memo.inputValue(),beforeMemo);A.deepEqual(await data(),before);
   if(width===390){
    await label.scrollIntoViewIfNeeded();
    await label.locator('../..').screenshot({path:resolve('proofs',engine+'-390-filters.jpg'),quality:90,animations:'disabled'});
   }
   await touch(short);A.equal(await rice.isVisible(),false);
   await touch(short);A.equal(await isVisible().count(),total-1);A.equal(await stockEmpty.isVisible(),false);
   // Temporarily omitting a day with no recipe retains the checked row state.
   await end.selectOption('5');A.equal(await rcheck.isChecked(),true);A.equal(await rice.isVisible(),false);
   // A genuinely different requirement must reappear even while filtered.
   await end.selectOption('3');A.equal(await rcheck.isChecked(),false);A.equal(await rice.isVisible(),true);
   A.notEqual(await memo.inputValue(),beforeMemo);
   await end.selectOption('6');A.equal(await rice.isVisible(),true);
   let active=isVisible().locator('[data-shopping-review]').first();
   for(let i=0;i<total;i++){await active.focus();await active.press('Space')}
   A.equal(await isVisible().count(),0);A.equal(await empty.isVisible(),true);A.equal(await stockEmpty.isVisible(),false);
   A.equal(await p.evaluate(()=>document.activeElement?.hasAttribute('data-shopping-unreviewed-only')),true);
   A.equal(await memo.inputValue(),beforeMemo);A.deepEqual(await data(),before);
   await label.press('Space');A.equal(await isVisible().count(),total);A.equal(await empty.isVisible(),false);
   // Even while filtering, unknown stock remains visible until reviewed.
   await touch(short);A.ok(await isVisible().count()>0);
   A.ok(await isVisible().locator('input[aria-label]').count()>0);
   await touch(short);await touch(label);A.equal(await isVisible().count(),0);
   await range.selectOption('6');await end.selectOption('6');A.equal(await label.isDisabled(),true);
   A.equal(await empty.isVisible(),false);A.equal(await stockEmpty.isVisible(),false);
   await p.reload();await field.selectOption('week');
   A.equal(await label.isChecked(),false);A.equal(await isVisible().count(),total);
   A.deepEqual(await data(),before);await assertRound();A.deepEqual(errs,[]);A.deepEqual(missing,[]);
   const item={engine,width,combinedModes:true,focusContinues:true,oldChecksAndNewRequirements:true,distinctEmptyStates:true,copyMemoUntouched:true,noPlanStockWrites:true,reloadResetsView:true,label:{w:Math.round(labelBox.width),h:Math.round(labelBox.height)}};
   rows.push(item);console.log(JSON.stringify(item));
  }finally{await c.close()}
 }}finally{await b.close()}
 }
 if(!process.env.BASELINE)fs.writeFileSync('shopping-unreviewed-'+(process.env.ENGINE||'both')+'.json',JSON.stringify(rows,null,2)+'\n');
})().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>server.close());
