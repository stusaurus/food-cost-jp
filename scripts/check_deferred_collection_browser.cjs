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
 const engine=process.env.ENGINE||'chromium';
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 const browser=await pw[engine].launch();
 const base='http://127.0.0.1:'+server.address().port+'/food-cost-jp/';
 try{for(const width of [320,390,1440]){
  const page=await browser.newPage({viewport:{width,height:900},hasTouch:width<500});
  const requests=[],errors=[];page.on('pageerror',e=>errors.push(e.message));
  page.on('request',e=>{if(e.url()===base+'recipes/')requests.push(e.resourceType());});
  await page.route('**/*',r=>r.request().url().startsWith(base)?r.continue():r.abort());
  await page.goto(base+'#pantry-recipes');
  const count=page.locator('[data-recipe-count]');
  await count.getByText('全124種類').waitFor();
  A.equal(await page.locator('#pantry-recipes article[data-recipe]').count(),3);
  A.deepEqual(requests,[]);
  const search=page.locator('[data-recipe-query]');
  await search.fill('コシャリ');
  const card=page.locator('#recipe-rice-koshari-pantry');
  await card.waitFor();
  A.equal((await count.textContent()).trim(),'1 / 124種類');
  A.deepEqual(requests,['fetch']);
  const link=card.getByRole('link',{name:'売り場で比較',exact:false}).first();
  await card.locator('.recipe-ingredients-panel summary').click();
  A.equal(await link.getAttribute('href'),base+'categories/rice/');
  await card.locator('[data-recipe-save]').click();
  A.equal(await card.locator('[data-recipe-save]').getAttribute('aria-pressed'),'true');
  const panel=card.locator('details.recipe-servings');
  await panel.locator('summary').click();
  await panel.locator('select').selectOption('3');
  A.match(await panel.textContent(),/乾燥緑レンズ豆 90g/);
  A.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await page.goto(base+'saved/#saved-recipes');
  const row=page.locator('[data-saved-recipe="rice-koshari-pantry"]');
  await row.waitFor();
  await row.getByRole('link').click();
  await page.waitForURL('**/recipes/#recipe-rice-koshari-pantry');
  await page.locator('#recipe-rice-koshari-pantry .recipe-method[open]').waitFor();
  await page.goto(base+'#pantry-recipes');
  await page.locator('[data-recipe-query]').fill('白菜と豚肉の重ね蒸し');
  const winter=page.locator('#recipe-curry-layered-napa-pork-steam');
  await winter.waitFor();A.equal((await count.textContent()).trim(),'1 / 124種類');
  await winter.locator('.recipe-method summary').click();
  await winter.getByText(/75℃で1分以上/).waitFor();
  const wpanel=winter.locator('details.recipe-servings');
  await wpanel.locator('summary').click();await wpanel.locator('select').selectOption('3');
  A.match(await wpanel.textContent(),/豚薄切り肉 270g/);
  A.match(await wpanel.textContent(),/白菜 690g/);
  A.equal(await winter.getAttribute('data-recipe-nutrient-energy'),null);
  if(process.env.PROOF_DIR&&width===390)await winter.screenshot({path:join(process.env.PROOF_DIR,engine+'-390-winter-steam.png')});
  await page.goto(base+'deals/#recipe-noodle-peanut-soy-dan-dan');
  await page.locator('#recipe-noodle-peanut-soy-dan-dan .recipe-method[open]').waitFor();
  const buy=page.locator('#recipe-oat-banana a.recipe-buy').first();
  A.match(await buy.getAttribute('href'),/^https:\/\/hb\.afl\.rakuten\.co\.jp\//);
  A.deepEqual(errors,[]);
  if(width===390){
   if(process.env.PROOF_DIR)await page.locator('#recipe-noodle-peanut-soy-dan-dan').screenshot({path:join(process.env.PROOF_DIR,engine+'-390-deep-link.png')});
   let drop=true;
   await page.route(base+'recipes/',r=>drop?r.abort():r.fallback());
   await page.goto(base+'#pantry-recipes');
   await page.locator('details.recipe-library > summary').click();
   await page.getByText('料理一覧を読み込めませんでした。',{exact:false}).waitFor();
   A.equal(await page.getByRole('link',{name:'レシピ一覧を別ページで見る'}).getAttribute('href'),'recipes/');
   drop=false;await page.locator('details.recipe-library > summary').click();await page.locator('details.recipe-library > summary').click();
   await page.locator('#recipe-rice-koshari-pantry').waitFor();
  }
  await page.close();
  console.log(engine,width,'startup 3 cards and zero library requests; filter and query deep links, saving, recalculation, offer anchor');
 }
 const offline=await browser.newPage({javaScriptEnabled:false,viewport:{width:390,height:900}});
 await offline.route('**/*',r=>r.request().url().startsWith(base)?r.continue():r.abort());
 await offline.goto(base);await offline.getByRole('link',{name:'レシピ一覧を別ページで見る'}).click();
 A.equal(await offline.locator('#pantry-recipes [data-recipe]').count(),124);
 if(await offline.locator('details.recipe-library').getAttribute('open')===null)await offline.locator('details.recipe-library > summary').click();
 const p=offline.locator('#recipe-rice-koshari-pantry .recipe-method');await p.locator('summary').click();
 await p.getByText(/緑レンズ豆とマカロニ/).waitFor();
 await offline.close();console.log(engine,'no-JS fallback contains all recipes and opens their methods');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>server.close());
