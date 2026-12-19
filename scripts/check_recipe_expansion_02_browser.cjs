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
 try{for(const width of [320,390,1440]){
  const page=await browser.newPage({viewport:{width,height:900},hasTouch:width<500});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',r=>r.request().url().startsWith('http://127.0.0.1:')?r.continue():r.abort());
  const base='http://127.0.0.1:'+server.address().port+'/food-cost-jp/';
  await page.goto(base+'#pantry-recipes');
  const search=page.locator('[data-recipe-query]');
  await search.fill('コシャリ');
  const card=page.locator('#recipe-rice-koshari-pantry');
  await card.waitFor();
  A.equal((await page.locator('[data-recipe-count]').textContent()).trim(),'1 / 116種類');
  await card.locator('.recipe-method summary').click();
  await card.getByText(/緑レンズ豆とマカロニはそれぞれ商品表示/).waitFor();
  const calc=card.locator('details.recipe-servings');
  await calc.locator('summary').click();
  await calc.locator('[data-serving-count]').selectOption('3');
  A.match(await calc.textContent(),/乾燥緑レンズ豆 90g/);
  A.equal(await card.locator('[data-recipe-nutrient-energy]').count(),0);
  A.equal(await card.getAttribute('data-recipe-nutrient-energy'),null);
  const buy=card.locator('a[data-position="recipe_shelf"][data-affiliate="rakuten"]').first();
  await card.locator('.recipe-ingredients-panel summary').click();
  await card.getByText('別途用意する食材・価格未確認').first().waitFor();
  if(await buy.count()){
    A.match(await buy.getAttribute('href'),/^https:\/\/hb\.afl\.rakuten\.co\.jp\//);
    A.equal(await buy.getAttribute('data-shipping'),'included');
  }
  await card.locator('[data-recipe-save]').click();
  A.equal(await card.locator('[data-recipe-save]').getAttribute('aria-pressed'),'true');
  A.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  if(process.env.PROOF_DIR&&width===390)await card.screenshot({path:join(process.env.PROOF_DIR,engine+'-390-koshari.png')});
  await page.goto(base+'saved/#saved-recipes');
  const row=page.locator('[data-saved-recipe="rice-koshari-pantry"]');
  await row.waitFor();
  await row.locator('[data-shopping-servings]').selectOption('3');
  const list=page.locator('[data-shopping-list]');
  A.match(await list.textContent(),/乾燥緑レンズ豆/);
  A.match(await list.textContent(),/90g/);
  await row.getByRole('link').click();
  await page.locator('#recipe-rice-koshari-pantry').waitFor();
  await page.goto(base+'deals/#recipe-noodle-peanut-soy-dan-dan');
  const noodle=page.locator('#recipe-noodle-peanut-soy-dan-dan');
  await noodle.waitFor();
  if(await noodle.locator('.recipe-method').getAttribute('open')===null)await noodle.locator('.recipe-method summary').click();
  await noodle.getByText(/落花生を含む/).waitFor();
  // Purchase CTA comes from the same stored snapshot of a verified listing, not today's prices.
  const stable=page.locator('#recipe-oat-banana');
  const anchor=stable.locator('a[data-position="recipe_shelf"][data-affiliate="rakuten"]').first();
  A.match(await anchor.getAttribute('href'),/^https:\/\/hb\.afl\.rakuten\.co\.jp\//);
  A.equal(await anchor.getAttribute('data-shipping'),'included');
  A.deepEqual(errors,[]);
  console.log(engine,width,'search, exact serving portion, saved shopping, deep link, deals, allergen note');
  await page.close();
 }}finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>server.close());
