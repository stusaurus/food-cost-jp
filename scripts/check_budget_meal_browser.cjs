const A=require('node:assert/strict'),{join}=require('node:path'),{readFileSync}=require('node:fs'),{createServer}=require('node:http');
const pw=require(process.env.PLAYWRIGHT_PACKAGE||'playwright'),engine=process.env.ENGINE||'chromium',width=Number(process.env.ONLY_WIDTH||390);
const root=join(__dirname,'..','site'),prefix='/food-cost-jp/';
const server=createServer((req,res)=>{
 const q=new URL(req.url,'http://localhost').pathname;
 const p=q.replace(/^\/food-cost-jp\//,'');
 if(!q.startsWith(prefix)||p.includes('..'))return res.writeHead(404).end();
 const f=p.endsWith('/')?p+'index.html':p||'index.html',ext=f.split('.').at(-1);
 const mime={html:'text/html; charset=utf-8',js:'text/javascript; charset=utf-8',css:'text/css; charset=utf-8',webp:'image/webp',json:'application/json'};
 try{const b=readFileSync(join(root,f));res.writeHead(200,{'Content-Type':mime[ext]||'application/octet-stream'});res.end(b);}
 catch{return res.writeHead(404).end();}
});
(async()=>{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 const b=await pw[engine].launch();
 try{
  const p=await b.newPage({viewport:{width,height:920},hasTouch:width<500});
  const base='http://127.0.0.1:'+server.address().port+prefix,err=[];
  p.on('pageerror',e=>err.push(e.message));
  await p.route('**/*',r=>r.request().url().startsWith(base)?r.continue():r.abort());
  const data=JSON.parse(readFileSync(join(root,'recipes/budget-v1.json')));
  const expected=data.rows.find(r=>r[0]==='curry-rice');
  A.ok(expected&&!expected[1]&&data.total===340);
  const checked=Date.parse(data.observed);
  await p.addInitScript(ts=>{Date.now=()=>ts+3*86400000;},checked);
  await p.goto(base+'saved/');
  const week=p.locator('[data-recipe-week]'),budget=p.locator('[data-meal-budget]'),q=n=>budget.locator('[data-budget-'+n+']');
  await week.locator(':scope>summary').click();await budget.locator(':scope>summary').click();
  for(const control of [q('limit'),q('servings'),q('mode'),q('run')]){
   await control.waitFor();const r=await control.boundingBox();A.ok(r.height>=44&&r.x+r.width<=width+1);
  }
  const run=async()=>{await q('run').click();await p.waitForFunction(()=>!document.querySelector('[data-budget-run]').disabled);};
  const row=slug=>budget.locator('[data-budget-recipe="'+slug+'"]');
  const yen=x=>new Intl.NumberFormat('ja-JP').format(x)+'円';
  const storage=()=>p.evaluate(()=>Object.fromEntries(Object.entries(localStorage).filter(([k])=>k.startsWith('food_cost_'))));
  const start=await storage();
  await q('servings').selectOption('2');await q('limit').fill(String(expected[2][1][0]-1));await run();A.equal(await row('curry-rice').count(),0);
  await q('limit').fill(String(expected[2][1][0]));await run();A.equal(await row('curry-rice').count(),1);
  A.match(await row('curry-rice').innerText(),new RegExp('掲載食材の使用分 '+yen(expected[2][1][0])+'[\\s\\S]*必要セットの購入額 '+yen(expected[2][1][1])));
  A.match(await q('status').innerText(),/JST/);
  A.equal(await budget.locator('.meal-budget-unknown').count(),0);
  if(process.env.PROOF_DIR){await budget.screenshot({path:join(process.env.PROOF_DIR,engine+'-'+width+'-budget.png'),animations:'disabled'});}
  await q('partial').check();await run();
  A.ok(await budget.locator('.meal-budget-unknown').count()>0);
  A.match(await budget.locator('.meal-budget-unknown').first().innerText(),/料理全体が予算内とは限りません/);
  await q('partial').uncheck();await q('mode').selectOption('buy');
  await q('limit').fill(String(expected[2][1][1]-1));await run();A.equal(await row('curry-rice').count(),0);
  await q('limit').fill(String(expected[2][1][1]));await run();
  A.match(await row('curry-rice').innerText(),new RegExp('掲載食材の購入額 '+yen(expected[2][1][1])));
  A.deepEqual(await storage(),start);
  await q('limit').fill('0');await run();A.match(await q('status').innerText(),/整数を入力/);
  await q('limit').fill(String(expected[2][1][1]));await q('mode').selectOption('used');
  const api='**/recipes/budget-v1.json';
  const stale=r=>r.fulfill({json:{...data,observed:new Date(checked-14*86400000).toISOString()}});
  await p.route(api,stale);await run();A.match(await q('status').innerText(),/7日以内の価格を確認できない/);
  A.equal(await q('results').locator('li').count(),0);await p.unroute(api,stale);
  const broken=r=>r.fulfill({status:503,body:'unavailable'});
  await p.route(api,broken);await run();A.match(await q('status').innerText(),/読み込めません/);
  await p.unroute(api,broken);await run();
  const dest=row('curry-rice').getByRole('link');await dest.click();A.ok(p.url().endsWith('/recipes/#recipe-curry-rice'));
  const saveRecipe=p.locator('#recipe-curry-rice [data-recipe-save]');
  await saveRecipe.waitFor({state:'visible'});await saveRecipe.click();
  await p.waitForFunction(()=>document.querySelector('#recipe-curry-rice [data-recipe-save]')?.getAttribute('aria-pressed')==='true',null,{timeout:8000});
  await p.goBack({waitUntil:'domcontentloaded'});await p.locator('[data-recipe-week]').waitFor();
  A.equal(await p.locator('[data-week-tally]').textContent(),'0 / 7日');
  const plan=p.locator('[data-recipe-week]');if(await plan.getAttribute('open')===null)await plan.locator(':scope>summary').click();
  await plan.locator('[data-week-recipe]').selectOption('curry-rice');await plan.locator('[data-week-servings]').selectOption('2');await plan.locator('[data-week-save]').click();
  A.match(await plan.locator('[data-week-summary="0"]').textContent(),/おうちカレーライス.*2人前/);
  A.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  const plain=await b.newPage({viewport:{width,height:900},javaScriptEnabled:false});
  await plain.goto(base+'saved/');A.equal(await plain.locator('[data-meal-budget]').isVisible(),false);await plain.close();
  A.deepEqual(err,[]);
  console.log(engine,width,'budget caps, portions, full/partial, stale/unavailable fail closed, recipe and no writes, no-JS; prices and source date retained');
 }finally{await b.close();server.close()}
})().catch(e=>{console.error(e);process.exit(1)});
