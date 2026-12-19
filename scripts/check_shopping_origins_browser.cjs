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
    const mode=$('[data-shopping-mode]');
    const row=$('[data-shopping-list] > li').filter({has:p.getByRole('checkbox',{name:/^パックご飯 /})});
    const details=row.locator('[data-shopping-origins]'),summary=details.locator('summary');
    const entries=async()=>row.locator('[data-shopping-origin-row]').evaluateAll(xs=>xs.map(x=>[x.querySelector('dt').textContent,x.querySelector('dd').textContent]));
    const click=async l=>width<500?l.tap():l.click();
    const s0=await use();
    await summary.waitFor();A.equal(await details.getAttribute('open'),null);const target=await summary.boundingBox();A.ok(target&&target.height>=44);
    await click(summary);A.notEqual(await details.getAttribute('open'),null);
    let v=await entries();A.deepEqual(v.map(x=>x[1]),['1食','1食']);A.ok(v.every(x=>x[0].endsWith('（1人前）')&&!/^(月|木)曜/.test(x[0])));A.deepEqual(await use(),s0);
    await click($('[data-recipe-week] > summary'));const day=$('[data-week-day]'),recipe=$('[data-week-recipe]'),n=$('[data-week-servings]');
    const plan=async(i,id,servings)=>{await day.selectOption(String(i));await recipe.selectOption(id);await n.selectOption(String(servings));await click($('[data-week-save]'));};
    await plan(0,'curry-rice',2);await plan(3,'rice-tofu',3);await click($('[data-week-shop]'));A.equal(await mode.inputValue(),'week');
    A.match(await row.locator(':scope > label').first().textContent(),/パックご飯 5食/);A.match(await row.locator('.recipe-stock-result').textContent(),/買い足す量 1食/);
    const before=await use();await click(summary);v=await entries();A.deepEqual(v.map(([name,q])=>[name.slice(0,3),q]),[['月曜・','2食'],['木曜・','3食']]);
    A.ok(v[0][0].endsWith('（2人前）')&&v[1][0].endsWith('（3人前）'));A.deepEqual(await use(),before);
    A.match(await $('[data-shopping-list] > li').filter({has:p.getByRole('checkbox',{name:/だし・片栗粉・しょうゆ 適量/})}).textContent(),/木曜.*3人前.*分量は作り方で確認/);
    const memo=await $('[data-shopping-memo-text]').inputValue();A.match(memo,/パックご飯 1食/);A.ok(!memo.includes('パックご飯 5食'));
    await summary.scrollIntoViewIfNeeded();const bounds=await details.boundingBox();A.ok(bounds&&bounds.x>=0&&bounds.x+bounds.width<=width+1);
    A.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true);
    await row.screenshot({path:resolve('proofs',engine+'-'+width+'-weekly-rice.png'),animations:'disabled'});
    // Explicit edit, then a reload, keep weeks/stock and derive new count instead of retaining stale details.
    await plan(3,'rice-tofu',2);A.match(await row.locator(':scope > label').first().textContent(),/パックご飯 4食/);
    A.match(await row.locator('.recipe-stock-result').textContent(),/在庫で足りる/);A.ok(!(await $('[data-shopping-memo-text]').inputValue()).includes('パックご飯 1食'));
    const existing=await use();await p.reload();await mode.selectOption('week');await summary.waitFor();A.equal(await details.getAttribute('open'),null);
    A.deepEqual((await entries()).map(x=>x[1]),['2食','2食']);A.deepEqual(await use(),existing);A.deepEqual(existing.slice(0,2),s0.slice(0,2));
    A.deepEqual(errors,[]);A.deepEqual(missing,[]);results.push({engine,width,saved:['1食','1食'],week:['月曜2食','木曜3食'],need:'1食',afterEdit:'4食で買い足しなし',stockUnchanged:true,nativeTouchTarget:target.height});console.log(JSON.stringify(results.at(-1)));
   }finally{await c.close();}
  }}finally{await b.close();}
 }
 fs.writeFileSync('shopping-origins-browser.json',JSON.stringify(results,null,2)+'\n');
})().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>server.close());
