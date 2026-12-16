const assert=require('node:assert/strict'), fs=require('node:fs'), {resolve,join,extname}=require('node:path'),{createServer}=require('node:http');
const PW=require(process.env.PLAYWRIGHT_PACKAGE||'playwright'), fixture=resolve('repo/site'), prefix='/food-cost-jp/', engine=process.env.ENGINE||'chromium';
const mime={'.html':'text/html; charset=utf-8','.js':'application/javascript','.json':'application/json','.css':'text/css','.webp':'image/webp'};
const server=createServer((req,res)=>{
 try{const u=new URL(req.url,'http://127.0.0.1');if(!u.pathname.startsWith(prefix))return res.writeHead(404).end();
  let f=resolve(fixture,decodeURIComponent(u.pathname.slice(prefix.length)));if(f!==fixture&&!f.startsWith(fixture+'/'))return res.writeHead(404).end();
  if(fs.statSync(f).isDirectory())f=join(f,'index.html');
  res.writeHead(200,{'Content-Type':mime[extname(f)]||'application/octet-stream'}).end(fs.readFileSync(f));
 }catch{return res.writeHead(404).end();}
});
const WK='food_cost_recipe_week_v1', SK='food_cost_recipes_v1', ST='food_cost_pantry_v1';
const seed={[WK]:JSON.stringify([['curry-rice',2],null,null,['rice-tofu',3],null,['rice-tofu',6],null]),[SK]:'["curry-rice","rice-tofu"]',[ST]:'[]'};
(async()=>{
 await new Promise(ok=>server.listen(0,'127.0.0.1',ok));
 const base='http://127.0.0.1:'+server.address().port+prefix;
 const b=await PW[engine].launch(engine==='chromium'?{executablePath:process.env.CHROMIUM_BINARY,args:['--no-sandbox']}:{}),rows=[];
 const ready=(p,f)=>p.goto(base+f,{waitUntil:'domcontentloaded'});
 try{for(const width of [320,390,1440]){
  const c=await b.newContext({viewport:{width,height:920},hasTouch:width<500,reducedMotion:'reduce'}), p=await c.newPage(),errors=[],missing=[];
  try{
   p.setDefaultTimeout(25000);
   await p.route(/^https?:\/\//,r=>r.request().url().startsWith(base)?r.continue():r.abort());
   p.on('pageerror',e=>errors.push(e.message));p.on('response',r=>{if(r.status()>=400&&!r.url().endsWith('/favicon.ico'))missing.push(r.url())});
   const state=()=>p.evaluate(keys=>Object.fromEntries(keys.map(k=>[k,localStorage.getItem(k)])),[WK,SK,ST]);
   const day=p.locator('[data-week-day]'), panel=p.locator('[data-recipe-week]'),cook=p.locator('[data-week-cook]'), link=cook.locator('a');
   const choose=async(d)=>{
    if(width<500)await p.locator('[data-week-jump="'+d+'"]').tap();
    else await p.locator('[data-week-jump="'+d+'"]').press('Enter');
   };
   await ready(p,'saved/'); await p.evaluate(seed=>{for(const [k,v] of Object.entries(seed))localStorage.setItem(k,v)},seed);await p.reload({waitUntil:'domcontentloaded'});
   await panel.locator('summary').first().click();
   Aeq(await day.inputValue(),'0');assert.match(await cook.innerText(),/月曜の保存済み.*\n.*2人前の作り方/s);
   await choose(1);assert.equal(await cook.isVisible(),false);assert.equal(await link.getAttribute('href'),null);
   await choose(3);Aeq(await day.inputValue(),'3');assert.match(await cook.innerText(),/木曜の保存済み.*\n.*3人前の作り方/s);
   const href=new URL(await link.getAttribute('href'));Aeq(href.pathname,prefix+'recipes/');Aeq(href.search,'?servings=3');Aeq(href.hash,'#recipe-rice-tofu');
   const box=await link.boundingBox();assert.ok(box.height>=43.9);assert.ok(box.x>=0&&box.x+box.width<=width);
   await p.locator('[data-week-servings]').selectOption('4');
   assert.match(await p.locator('[data-week-status]').innerText(),/まだ保存していません/);Aeq(await link.getAttribute('href'),href.href);
   if(width===390)await cook.screenshot({path:resolve('proofs',engine+'-390-week-launch.png'),animations:'disabled'});
   Aeq(await state(),seed);
   if(width<500)await link.tap();else await link.press('Enter');
   await p.waitForURL(href.href,{waitUntil:'domcontentloaded'});const card=p.locator('#recipe-rice-tofu');
   const servings=card.locator('details[data-recipe-servings]'),select=servings.locator('[data-serving-count]'),out=servings.locator('[data-serving-output]');
   await out.getByRole('heading',{name:'3人前の材料'}).waitFor();
   assert.match(await out.innerText(),/パックご飯\s+3食/);
   Aeq(await select.inputValue(),'3');Aeq(await card.locator('details.recipe-method').getAttribute('open'),'');
   Aeq(await card.locator('details.recipe-ingredients-panel').getAttribute('open'),'');Aeq(await state(),seed);
   if(width===390)await servings.screenshot({path:resolve('proofs',engine+'-390-recipe-scale.png'),animations:'disabled'});
   await select.selectOption('5');Aeq(await select.inputValue(),'5');
   await p.evaluate(()=>{location.hash='recipe-curry-rice'});await p.waitForURL(/#recipe-curry-rice$/);
   Aeq(await p.locator('#recipe-curry-rice [data-serving-count]').inputValue(),'1');
   await p.evaluate(()=>{location.hash='recipe-rice-tofu'});await p.waitForURL(/#recipe-rice-tofu$/);Aeq(await select.inputValue(),'5');
   assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
   await ready(p,'recipes/?servings=9&servings=3#recipe-rice-tofu');
   Aeq(await select.inputValue(),'1');Aeq(await servings.getAttribute('open'),null);
   await ready(p,'recipes/#recipe-rice-tofu');
   Aeq(await select.inputValue(),'1');Aeq(await servings.getAttribute('open'),null);
   Aeq(await card.locator('details.recipe-method').getAttribute('open'),'');Aeq(await state(),seed);
   await ready(p,'saved/');await panel.locator('summary').first().click();await choose(5);
   assert.match(await cook.innerText(),/土曜の保存済み.*6人前の作り方/s);
   Aeq(new URL(await link.getAttribute('href')).search,'?servings=6');
   Aeq(await state(),seed);Aeq(errors,[]);Aeq(missing,[]);
   const result={width,engine,savedNotDraft:true,blankDayNoLink:true,deepLinkScalesMaterials:true,invalidAndOldUrlsUnchanged:true,manualScalingPersistsAcrossHash:true,noWrites:true};
   rows.push(result);console.log(JSON.stringify(result));
  }finally{await c.close()}
 }}finally{await b.close()}
 fs.writeFileSync('week-to-recipe-'+engine+'.json',JSON.stringify(rows,null,2)+'\n');
})().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>server.close());
function Aeq(a,b){assert.deepEqual(a,b)}
