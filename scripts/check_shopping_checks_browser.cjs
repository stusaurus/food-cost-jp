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
   const reset=$('[data-shopping-day-reset]'),status=$('[data-shopping-status]');
   const row=$('[data-shopping-list] > li').filter({has:p.getByRole('checkbox',{name:/^パックご飯 /})});
   const check=row.getByRole('checkbox'),amount=row.locator('input[inputmode=decimal]');
   await field.selectOption('week');
   await A.doesNotReject(()=>check.waitFor());
   A.match(await row.locator(':scope > label').first().textContent(),/パックご飯 7食/);
   const before=await data();
   await touch(check);A.equal(await check.isChecked(),true);
   // These are real selection events; the empty day excludes no recipe.
   await end.selectOption('5');
   if(process.env.BASELINE){console.log(JSON.stringify({engine,width,identicalRowsLostCheck:!(await check.isChecked()),status:await status.textContent()}));A.equal(await check.isChecked(),false);continue;}
   A.equal(await check.isChecked(),true);
   A.match(await status.textContent(),/1件確認済み/);
   await touch(reset);A.equal(await check.isChecked(),true);
   await end.selectOption('3');A.match(await row.locator(':scope > label').first().textContent(),/パックご飯 5食/);
   A.equal(await check.isChecked(),false);await touch(check);A.equal(await check.isChecked(),true);
   await touch(reset);A.equal(await check.isChecked(),false);
   await touch(check);A.equal(await check.isChecked(),true);
   await amount.fill('4.0');A.equal(await check.isChecked(),true);
   await amount.fill('6');A.equal(await check.isChecked(),false);
   A.match(await row.locator('.recipe-stock-result').textContent(),/買い足す量 1食/);
   await touch(check);await amount.fill('4');A.equal(await check.isChecked(),false);
   await touch(check);
   const firstVague=$('[data-shopping-list] > li:not([data-stock-key])').first();
   const hasVague=await firstVague.count();
   if(hasVague){
     await touch(firstVague.getByRole('checkbox'));
     await end.selectOption('5');A.equal(await firstVague.getByRole('checkbox').isChecked(),true);
     await touch(reset);A.equal(await firstVague.getByRole('checkbox').isChecked(),true);
   }
   await check.scrollIntoViewIfNeeded();
   const h=await row.locator(':scope > label').first().boundingBox();
   A.ok(h.height>=30&&h.width>=180,h);
   const shot=resolve('proofs',engine+'-'+width+'-shopping-check.jpg');
   await row.screenshot({path:shot,animations:'disabled',quality:88,type:'jpeg'});
   A.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true);
   A.deepEqual(await data(),before);
   await range.selectOption('6');await end.selectOption('6');
   A.equal(await row.count(),0);
   await touch(reset);
   A.equal(await check.isChecked(),true);
   A.deepEqual(await data(),before);
   await end.selectOption('0');A.match(await row.locator(':scope > label').first().textContent(),/パックご飯 2食/);
   await touch(check);A.equal(await check.isChecked(),true);
   await range.selectOption('5');A.equal(await row.count(),0);await end.selectOption('5');
   A.match(await row.locator(':scope > label').first().textContent(),/パックご飯 2食/);
   A.equal(await check.isChecked(),false);
   await p.reload();await field.selectOption('week');A.equal(await check.isChecked(),false);
   A.deepEqual(await data(),before);A.deepEqual(errs,[]);A.deepEqual(missing,[]);
   rows.push({engine,width,unchangedScopeKept:true,totalOrStockChangeClears:true,equalQuantityDifferentMealClears:true,noPlanOrPantryWrites:true,sessionOnly:true,keptWhenTemporarilyHidden:true,vagueRowsTested:Boolean(hasVague),labelHeight:h.height});
   console.log(JSON.stringify(rows.at(-1)));
  }finally{await c.close()}
 }}finally{await b.close()}
 }
 if(!process.env.BASELINE)fs.writeFileSync('shopping-check-'+(process.env.ENGINE||'both')+'.json',JSON.stringify(rows,null,2)+'\n');
})().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>server.close());
