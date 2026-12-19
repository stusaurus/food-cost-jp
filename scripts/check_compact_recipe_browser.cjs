const A=require('node:assert/strict'),{join}=require('node:path'),{readFileSync}=require('node:fs'),{createServer}=require('node:http');
const pw=require(process.env.PLAYWRIGHT_PACKAGE||'playwright');
const root=join(__dirname,'..','site');
const server=createServer((req,res)=>{
 const q=new URL(req.url,'http://localhost').pathname;
 const p=q.replace(/^\/food-cost-jp\//,'');
 if(!q.startsWith('/food-cost-jp/')||p.includes('..'))return res.writeHead(404).end();
 const f=p.endsWith('/')?p+'index.html':p||'index.html',ext=f.split('.').at(-1);
 const mime={html:'text/html; charset=utf-8',js:'text/javascript; charset=utf-8',css:'text/css; charset=utf-8',webp:'image/webp',json:'application/json'};
 try{const b=readFileSync(join(root,f));res.writeHead(200,{'Content-Type':mime[ext]||'application/octet-stream'});res.end(b);}
 catch{return res.writeHead(404).end();}
});
(async()=>{
 const eng=process.env.ENGINE||'chromium';await new Promise(r=>server.listen(0,'127.0.0.1',r));
 const b=await pw[eng].launch();
 try{for(const width of [320,390,1440]){
  const p=await b.newPage({viewport:{width,height:900},hasTouch:width<500});const errors=[];p.on('pageerror',e=>errors.push(e.message));
  await p.route('**/*',r=>r.request().url().includes('127.0.0.1:')?r.continue():r.abort());
  const base='http://127.0.0.1:'+server.address().port+'/food-cost-jp/';
  for(const path of ['', 'deals/']){
   await p.goto(base+path+'#recipe-oat-banana');await p.locator('#recipe-oat-banana').waitFor();
   const article=p.locator('#recipe-oat-banana'),panel=article.locator('details.recipe-servings'),output=panel.locator('[data-serving-output]');
   A.equal(await p.locator('[data-serving-output] h4').count(),0);
   await panel.locator('summary').click();
   await output.getByRole('heading',{name:'1人前の材料'}).waitFor();
   await panel.locator('select').selectOption('4');
   await output.getByRole('heading',{name:'4人前の材料'}).waitFor();
   const payload=JSON.parse(await panel.getAttribute('data-recipe-servings')),want=payload.p[3];A.equal(payload.v,1);
   for(const row of want[0])A.ok((await output.textContent()).includes(payload.t[row[0]]+' '+payload.t[row[1]]));
   A.ok((await output.textContent()).includes(payload.t[want[1]]||'合計は表示しません'));
   A.equal(await p.locator('[data-serving-output] h4').count(),want[3].length?2:1);
   A.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true);
   const link=article.locator('a[data-position="recipe_shelf"][data-affiliate="rakuten"]').first();
   A.match(await link.getAttribute('href'),/^https:\/\/hb\.afl\.rakuten\.co\.jp\//);
   A.equal(await link.getAttribute('data-shipping'),'included');
   if(!path){
    const save=article.locator('[data-recipe-save]');await save.click();
    A.equal(await save.getAttribute('aria-pressed'),'true');
    if(process.env.PROOF_DIR)await output.screenshot({path:join(process.env.PROOF_DIR,eng+'-'+width+'-four-servings.png')});
   }
  }
  await p.goto(base+'saved/#saved-recipes');
  const row=p.locator('[data-saved-recipe="oat-banana"]');await row.waitFor();
  await row.locator('[data-shopping-servings]').selectOption('3');
  A.match(await p.locator('[data-shopping-list]').textContent(),/バナナ/);
  A.deepEqual(errors,[]);await p.close();
  console.log(eng,width,'home + offers, lazy materialization, exact amounts/nutrient state, affiliate and saved shopping');
 }}finally{await b.close();}
})().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>server.close());
