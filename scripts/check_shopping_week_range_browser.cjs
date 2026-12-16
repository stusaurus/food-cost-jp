const A=require('node:assert/strict'),fs=require('node:fs'),{resolve,join,extname}=require('node:path'),{createServer}=require('node:http');
const pw=require(process.env.PLAYWRIGHT_PACKAGE||'playwright'), root=resolve('repo/site'), prefix='/food-cost-jp/';
const mime={'.html':'text/html; charset=utf-8','.js':'application/javascript','.json':'application/json','.css':'text/css','.webp':'image/webp'};
const server=createServer((req,res)=>{try{
 const route=decodeURIComponent(new URL(req.url,'http://127.0.0.1').pathname);
 if(!route.startsWith(prefix))return res.writeHead(404).end();let p=resolve(root,route.slice(prefix.length));if(p!==root&&!p.startsWith(root+'/'))return res.writeHead(404).end();if(fs.statSync(p).isDirectory())p=join(p,'index.html');
 res.writeHead(200,{'Content-Type':mime[extname(p)]||'application/octet-stream'}).end(fs.readFileSync(p));
}catch{return res.writeHead(404).end();}});
(async()=>{
 await new Promise(ok=>server.listen(0,'127.0.0.1',ok));const base='http://127.0.0.1:'+server.address().port+prefix;
 const key=JSON.stringify(['パックご飯','食','掲載食材',false]),weekKey='food_cost_recipe_week_v1',stockKey='food_cost_pantry_v1',kept='food_cost_recipes_v1';
 const results=[];
 for(const engine of ['chromium','webkit']){
  const b=await pw[engine].launch(engine==='chromium'?{executablePath:process.env.CHROMIUM_BINARY,args:['--no-sandbox']}:{});
  try{for(const width of [320,390,1440]){
   const c=await b.newContext({viewport:{width,height:920},hasTouch:width<500,reducedMotion:'reduce'});
   try{
    const p=await c.newPage();p.setDefaultTimeout(25000);
    const errors=[],missing=[];p.on('pageerror',e=>errors.push(e.message));p.on('response',r=>{if(r.status()>=400&&!r.url().endsWith('/favicon.ico'))missing.push(r.url());});
    await p.route(/^https?:\/\//g,r=>r.request().url().startsWith(base)?r.continue():r.abort());
    await p.addInitScript(([k,kept,st,w])=>{if(localStorage.getItem(kept)===null)localStorage.setItem(kept,'["curry-rice","rice-tofu"]');if(localStorage.getItem(st)===null)localStorage.setItem(st,JSON.stringify([[k,40]]));},[key,kept,stockKey,weekKey]);
    await p.goto(base+'saved/');
    const $=s=>p.locator(s),use=()=>p.evaluate(ks=>ks.map(k=>localStorage.getItem(k)),[kept,stockKey,weekKey]);
    const mode=$('[data-shopping-mode]'),range=$('[data-shopping-day-range]'),start=$('[data-shopping-day-start]'),end=$('[data-shopping-day-end]');
    const memo=$('[data-shopping-memo-text]'),status=$('[data-shopping-status]');
    const row=$('[data-shopping-list] > li').filter({has:p.getByRole('checkbox',{name:/^パックご飯 /})});
    const click=async l=>width<500?l.tap():l.click();
    const origins=()=>row.locator('[data-shopping-origin-row] dt').allTextContents();
    const needs=async qty=>A.match(await row.locator(':scope > label').first().textContent(),new RegExp('パックご飯 '+qty+'食'));
    await range.waitFor({state:'hidden'});await click($('[data-recipe-week] > summary'));
    const day=$('[data-week-day]'),recipe=$('[data-week-recipe]'),n=$('[data-week-servings]');
    const plan=async(i,id,servings)=>{await day.selectOption(String(i));await recipe.selectOption(id);await n.selectOption(String(servings));await click($('[data-week-save]'));};
    await plan(0,'curry-rice',2);await plan(3,'rice-tofu',3);await plan(5,'rice-tofu',2);await click($('[data-week-shop]'));
    A.equal(await mode.inputValue(),'week');A.equal(await start.inputValue(),'0');A.equal(await end.inputValue(),'6');await needs(7);
    A.match(await row.locator('.recipe-stock-result').textContent(),/買い足す量 3食/);
    const before=await use();
    await start.selectOption('3');await end.selectOption('5');await needs(5);
    A.deepEqual((await origins()).map(a=>a.slice(0,3)),['木曜・','土曜・']);
    A.match(await row.locator('.recipe-stock-result').textContent(),/買い足す量 1食/);
    A.match(await memo.inputValue(),/^木曜〜土曜の献立｜買い足しメモ/);
    A.match(await memo.inputValue(),/パックご飯 1食/);A.ok(!(await memo.inputValue()).includes('月曜・'));
    A.match(await status.textContent(),/^木曜〜土曜｜2日分の夕食/);
    A.deepEqual(await use(),before);
    await range.scrollIntoViewIfNeeded();const [h1,h2]=await Promise.all([start.boundingBox(),end.boundingBox()]);
    A.ok(h1.height>=44&&h2.height>=44);
    await range.screenshot({path:resolve('proofs',engine+'-'+width+'-week-range.png'),animations:'disabled'});
    await end.selectOption('3');await needs(3);A.match(await status.textContent(),/^木曜｜1日分の夕食/);A.match(await row.locator('.recipe-stock-result').textContent(),/在庫で足りる/);
    await start.selectOption('5');A.equal(await start.getAttribute('aria-invalid'),'true');
    A.match(await status.textContent(),/終了曜日は開始曜日と同じか、その後/);
    A.equal(await $('[data-shopping-list] > li').count(),0);A.equal(await memo.inputValue(),'');A.equal(await $('[data-shopping-memo-copy]').isDisabled(),true);
    await start.selectOption('1');await end.selectOption('2');
    A.equal(await end.getAttribute('aria-invalid'),'false');A.match(await status.textContent(),/選んだ曜日に集計できる料理がありません/);
    await click($('[data-shopping-day-reset]'));await needs(7);
    A.equal(await start.inputValue(),'0');A.equal(await end.inputValue(),'6');
    await mode.selectOption('saved');await range.waitFor({state:'hidden'});await needs(2);
    await mode.selectOption('week');await click($('[data-week-shop]'));await needs(7);A.deepEqual(await use(),before);
    A.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true);
    await p.reload();await mode.selectOption('week');await range.waitFor();A.equal(await start.inputValue(),'0');A.equal(await end.inputValue(),'6');await needs(7);
    A.deepEqual(await use(),before);
    A.deepEqual(errors,[]);A.deepEqual(missing,[]);
    results.push({engine,width,original:7,range:'木〜土',subtotal:5,buy:1,single:3,unknownDaysEmpty:true,invalidOrderClearsMemo:true,pantryAndWeekUnchanged:true,tapHeight:h1.height});
    console.log(JSON.stringify(results.at(-1)));
   }finally{await c.close();}
  }}finally{await b.close();}
 }
 fs.writeFileSync('shopping-week-range-browser.json',JSON.stringify(results,null,2)+'\n');
})().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>server.close());
