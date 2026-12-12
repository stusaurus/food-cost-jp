const A=require('node:assert/strict'), fs=require('node:fs'), {resolve,extname}=require('node:path'),{createServer}=require('node:http');
const PW=require(process.env.PLAYWRIGHT_PACKAGE||'playwright'), fixture=resolve('repo/site'), prefix='/food-cost-jp/', engine=process.env.ENGINE||'chromium';
const sizes=(process.env.FOOD_QA_WIDTHS||'320,390,1440').split(',').map(Number);
const mime={'.html':'text/html; charset=utf-8','.js':'application/javascript','.json':'application/json','.css':'text/css','.webp':'image/webp'};
const server=createServer((req,res)=>{
 try{const u=new URL(req.url,'http://127.0.0.1');if(!u.pathname.startsWith(prefix))return res.writeHead(404).end();
  let f=resolve(fixture,decodeURIComponent(u.pathname.slice(prefix.length)));if(f!==fixture&&!f.startsWith(fixture+'/'))return res.writeHead(404).end();
  if(fs.statSync(f).isDirectory())f=resolve(f,'index.html');
  res.writeHead(200,{'Content-Type':mime[extname(f)]||'application/octet-stream','Cache-Control':'no-store'}).end(fs.readFileSync(f));
 }catch{return res.writeHead(404).end();}
});
const WK='food_cost_recipe_week_v1', SK='food_cost_recipes_v1', ST='food_cost_pantry_v1';
const saved=[['curry-rice',2],null,['rice-tofu',3],null,null,null,null];
const seed={[WK]:JSON.stringify(saved),[SK]:'["curry-rice","rice-tofu"]',[ST]:'[]'};
(async()=>{
 await new Promise(ok=>server.listen(0,'127.0.0.1',ok));
 const base='http://127.0.0.1:'+server.address().port+prefix;
 const b=await PW[engine].launch(engine==='chromium'?{executablePath:process.env.CHROMIUM_BINARY,args:['--no-sandbox']}:{});
 const rows=[];
 try{for(const width of sizes){
  const c=await b.newContext({viewport:{width,height:900},hasTouch:width<500,reducedMotion:'reduce'});
  try{
   // Deterministic clipboard outcome at the actual browser API boundary; no public send.
   await c.addInitScript(()=>{
    window.memoClipboardCalls=[];
    window.memoClipboardDeny=false;
    Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async text=>{
      window.memoClipboardCalls.push(text);
      if(window.memoClipboardDeny)throw Error('denied by user agent');
    }}});
   });
   const p=await c.newPage(), writer=await c.newPage(), errors=[],missing=[];
   p.setDefaultTimeout(22000);
   await c.route(/^https?:\/\//,r=>r.request().url().startsWith(base)?r.continue():r.abort());
   p.on('pageerror',e=>errors.push(e.message));
   p.on('response',r=>{if(r.status()>=400&&!r.url().endsWith('/favicon.ico'))missing.push(r.url())});
   const memo=p.locator('[data-week-memo]'), field=memo.locator('textarea'), copy=memo.locator('[data-week-memo-copy]'),status=memo.locator('[data-week-memo-status]');
   const click=async el=>{if(width<500)await el.tap();else await el.press('Enter');};
   const wk=p.locator('[data-recipe-week]'),launch=()=>click(wk.locator('summary').first());
   const ready=()=>p.goto(base+'saved/',{waitUntil:'domcontentloaded'});
   const state=()=>p.evaluate(keys=>Object.fromEntries(keys.map(k=>[k,localStorage.getItem(k)])),[WK,SK,ST]);
   await ready();await launch();A.equal(await memo.isVisible(),false);
   await p.evaluate(data=>{for(const [k,v] of Object.entries(data))localStorage.setItem(k,v)},seed);
   await p.reload({waitUntil:'domcontentloaded'});await launch();A.equal(await memo.isVisible(),true);
   await click(memo.locator('summary'));A.equal(await field.getAttribute('readonly'),'');A.equal(await copy.isEnabled(),true);
   const lines=(await field.inputValue()).split('\n');
   A.equal(lines.length,8);A.match(lines[0],/保存済み/);
   A.match(lines[1],/^月曜：.*（2人前）$/);A.equal(lines[2],'火曜：未定');A.match(lines[3],/^水曜：.*（3人前）$/);A.equal(lines.at(-1),'日曜：未定');
   A.equal(await p.evaluate(()=>window.memoClipboardCalls.length),0);
   const box=await copy.boundingBox();A.ok(box.height>=43.9&&box.x>=0&&box.x+box.width<=width);
   const ws=p.locator('[data-week-servings]');await ws.selectOption('6');A.equal(await field.inputValue(),lines.join('\n'));
   await click(copy);await status.getByText('保存済みの献立をコピーしました。',{exact:true}).waitFor();
   A.deepEqual(await p.evaluate(()=>window.memoClipboardCalls),[lines.join('\n')]); A.deepEqual(await state(),seed);
   if(width===390)await memo.screenshot({path:resolve('proofs',engine+'-390-week-memo.png'),animations:'disabled'});
   await p.evaluate(()=>window.memoClipboardDeny=true);await click(copy);
   await status.getByText(/端末のコピー操作/).waitFor();
   A.equal(await field.evaluate(f=>document.activeElement===f&&f.selectionStart===0&&f.selectionEnd===f.value.length),true);
   A.deepEqual(await state(),seed);
   await writer.goto(base+'saved/',{waitUntil:'domcontentloaded'});
   const update=async s=>writer.evaluate(([key,raw])=>localStorage.setItem(key,raw),[WK,s]);
   const external=[['curry-rice',4],null,['rice-tofu',3],null,null,['retired-dish',2],null];
   await update(JSON.stringify(external));
   await p.waitForFunction(()=>document.querySelector('[data-week-memo] textarea').value.includes('月曜：')&&document.querySelector('[data-week-memo] textarea').value.split('\n')[1].endsWith('（4人前）'));
   A.ok((await field.inputValue()).includes('土曜：現在の一覧にない料理（2人前）'));
   A.ok(!(await field.inputValue()).includes('retired-dish'));A.equal(await ws.inputValue(),'6');
   await update('{invalid');await status.getByText(/読み込めないため/).waitFor();A.equal(await field.inputValue(),'');A.equal(await copy.isEnabled(),false);
   await update(JSON.stringify(Array(7).fill(null)));
   await status.getByText('保存済みの献立がありません。',{exact:true}).waitFor();A.equal(await copy.isEnabled(),false);
   await click(memo.locator('summary'));await memo.waitFor({state:'hidden'});
   A.equal(await p.evaluate(()=>window.memoClipboardCalls.length),2);
   const result={engine,width,liveSitePath:true,sevenDaysAndServings:true,noDraftLeak:true,readonly:true,copyOnlyByClick:true,clipboardDenySelectsText:true,externalEditAndMalformedClear:true,unchangedOtherStorage:true};
   const final=await state();A.equal(final[SK],seed[SK]);A.equal(final[ST],seed[ST]);A.deepEqual(JSON.parse(final[WK]),Array(7).fill(null));
   A.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
   A.deepEqual(errors,[]);A.deepEqual(missing,[]);rows.push(result);console.log(JSON.stringify(result));
  }finally{await c.close()}
 }}finally{await b.close()}
 fs.writeFileSync('week-memo-'+engine+'.json',JSON.stringify(rows,null,2)+'\n');
})().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>server.close());
