/* Replays real weekly edits in two tabs at the same origin. Usage: node scripts/check_week_tab_conflict_browser.cjs [SITE_DIR]. */
const A=require('node:assert/strict'),fs=require('node:fs'),{resolve,join,extname}=require('node:path'),{createServer}=require('node:http');
const pw=require(process.env.PLAYWRIGHT_PACKAGE||'playwright'),root=resolve(process.argv[2]||'site'),prefix='/food-cost-jp/';
const mime={'.html':'text/html; charset=utf-8','.js':'application/javascript','.json':'application/json','.css':'text/css','.webp':'image/webp'};
const jsOverride=process.env.PANTRY_JS_OVERRIDE&&fs.readFileSync(process.env.PANTRY_JS_OVERRIDE);
const server=createServer((req,res)=>{try{
 const route=decodeURIComponent(new URL(req.url,'http://127.0.0.1').pathname);
 if(!route.startsWith(prefix))return res.writeHead(404).end();
 let p=resolve(root,route.slice(prefix.length));if(p!==root&&!p.startsWith(root+'/'))return res.writeHead(404).end();
 if(fs.statSync(p).isDirectory())p=join(p,'index.html');
 const data=jsOverride&&route===prefix+'assets/pantry-recipes.js'?jsOverride:fs.readFileSync(p);
 res.writeHead(200,{'Content-Type':mime[extname(p)]||'application/octet-stream'}).end(data);
}catch{return res.writeHead(404).end();}});
const W='food_cost_recipe_week_v1', S='food_cost_recipes_v1', P='food_cost_pantry_v1';
const keys=[W,S,P], riceKey=JSON.stringify(['パックご飯','食','掲載食材',false]);
const version=process.env.BASELINE?'before':'after';
(async()=>{
 await new Promise(ok=>server.listen(0,'127.0.0.1',ok));
 const base='http://127.0.0.1:'+server.address().port+prefix;
 for(const engine of process.env.BASELINE?['chromium']:['chromium','webkit']){
 const b=await pw[engine].launch(engine==='chromium'?{executablePath:process.env.CHROMIUM_BINARY,args:['--no-sandbox']}:{});try{
 for(const width of process.env.BASELINE?[390]:[320,390,1440]){
 const c=await b.newContext({viewport:{width,height:895},hasTouch:width<500,reducedMotion:'reduce'});
 try{
  await c.route(/^https?:\/\//g,r=>r.request().url().startsWith(base)?r.continue():r.abort());
  await c.addInitScript(([w,s,p,k])=>{
   if(localStorage.getItem(w)===null)localStorage.setItem(w,JSON.stringify([['rice-tofu',2],null,null,null,null,null,null]));
   if(localStorage.getItem(s)===null)localStorage.setItem(s,JSON.stringify(['rice-tofu','curry-rice','rice-egg']));
   if(localStorage.getItem(p)===null)localStorage.setItem(p,JSON.stringify([[k,10]]));
  },[...keys,riceKey]);
  const p=await c.newPage(),q=await c.newPage(),errors=[];
  for(const t of [p,q]){t.setDefaultTimeout(25000);t.on('pageerror',e=>errors.push(e.message));await t.goto(base+'saved/',{waitUntil:'domcontentloaded'});}
  const x=(t,s)=>t.locator('[data-'+s+']'),click=async loc=>width<500?loc.tap():loc.click();
  const stored=async t=>t.evaluate(ks=>ks.map(k=>JSON.parse(localStorage.getItem(k))),keys);
  const put=async(t,day,id,n)=>{await x(t,'week-day').selectOption(String(day));await x(t,'week-recipe').selectOption(id);await x(t,'week-servings').selectOption(String(n));await click(x(t,'week-save'));};
  const summary=async(day,text)=>p.waitForFunction(([d,s])=>[...document.querySelectorAll('[data-week-summary]')].find(e=>e.dataset.weekSummary===String(d))?.textContent.includes(s),[day,text]);
  for(const t of [p,q])await click(t.locator('[data-recipe-week] > summary'));
  await click(x(p,'week-shop'));
  const riceRow=p.locator('[data-shopping-list] > li').filter({has:p.getByRole('checkbox',{name:/^パックご飯 /})});
  const amount=async n=>A.match(await riceRow.locator(':scope > label').first().textContent(),new RegExp('パックご飯 '+n+'食'));
  const memo=x(p,'shopping-memo-text'),notice=x(p,'week-status');
  const screenshot=async name=>{if(process.env.PROOF_DIR){const block=x(p,'week-save');await block.scrollIntoViewIfNeeded();await p.screenshot({path:join(process.env.PROOF_DIR,engine+'-'+width+'-'+version+'-'+name+'.png'),animations:'disabled'});}};
  const initial=await stored(p);
  await x(p,'week-servings').selectOption('4');A.deepEqual(await stored(p),initial);
  await put(q,1,'rice-tofu',1);await summary(1,'1人前');
  A.equal(await x(p,'week-recipe').inputValue(),'rice-tofu');
  const draft=await x(p,'week-servings').inputValue();
  if(process.env.BASELINE){A.equal(draft,'2');await screenshot('other-day');console.log(JSON.stringify({engine,width,lostUnconfirmedMonday:4,fieldAfterTuesdaySave:Number(draft)}));continue;}
  A.equal(draft,'4');A.match(await notice.textContent(),/まだ保存していません/);
  await amount(3);A.match(await memo.inputValue(),/パックご飯 2食/);
  await put(q,0,'rice-tofu',5);await summary(0,'5人前');
  A.equal(await x(p,'week-servings').inputValue(),'4');
  A.match(await notice.textContent(),/別の画面で月曜の献立が変更/);
  A.equal(await x(p,'week-save').textContent(),'別の画面での変更を確認');
  await amount(6);A.match(await memo.inputValue(),/パックご飯 5食/);
  const external=await stored(p);
  await screenshot('same-day-conflict');
  await click(x(p,'week-save'));
  A.deepEqual(await stored(p),external);
  A.match(await notice.textContent(),/もう一度/);A.equal(await x(p,'week-servings').inputValue(),'4');
  await click(x(p,'week-save'));
  const saved=await stored(p);A.deepEqual(saved[0].slice(0,2),[['rice-tofu',4],['rice-tofu',1]]);
  A.deepEqual(saved.slice(1),initial.slice(1));await amount(5);
  // An explicit clear is also a pending edit, not a fallback to the old recipe.
  await x(p,'week-recipe').selectOption('');A.equal(await x(p,'week-servings').isDisabled(),true);
  await put(q,3,'curry-rice',2);await summary(3,'2人前');
  A.equal(await x(p,'week-recipe').inputValue(),'');
  A.deepEqual((await stored(p))[0][0],['rice-tofu',4]);await click(x(p,'week-save'));
  A.equal((await stored(p))[0][0],null);
  // Copy retains the selected day, including across a third-day update.
  await x(p,'week-day').selectOption('2');await click(x(p,'week-copy'));
  await put(q,4,'rice-tofu',3);await summary(4,'3人前');
  A.equal(await x(p,'week-recipe').inputValue(),'rice-tofu');A.equal(await x(p,'week-servings').inputValue(),'1');
  A.equal((await stored(p))[0][2],null);await click(x(p,'week-save'));
  const final=await stored(p);A.deepEqual(final[0][2],['rice-tofu',1]);A.deepEqual(final.slice(1),initial.slice(1));
  A.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true);
  A.ok((await x(p,'week-save').boundingBox()).height>=44);
  await p.reload({waitUntil:'domcontentloaded'});A.deepEqual(await stored(p),final);await summary(2,'1人前');A.deepEqual(errors,[]);
  console.log(JSON.stringify({engine,width,differentDayDraftKept:true,sameDayExplicitReview:true,shoppingSavedOnly:true,clearDraftKept:true,copyDraftKept:true,reload:true,storageKeysUnchanged:true}));
 }finally{await c.close();}
 }}finally{await b.close();}
 }
})().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>server.close());
