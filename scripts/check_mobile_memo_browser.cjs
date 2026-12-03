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
 try{
  for(const width of [320,390,1440]){
   const page=await browser.newPage({viewport:{width,height:844},hasTouch:width<500});
   const failures=[];page.on('pageerror',e=>failures.push(e.message));
   await page.route('**/*',r=>r.request().url().startsWith(base)?r.continue():r.abort());
   for(const route of ['', 'deals/']){
    await page.goto(base+route);
    const memo=page.locator('[data-open-saved-mobile]'),fab=page.locator('.saved-fab');
    A.equal(await fab.isVisible(),width>=760);
    const target=page.locator('[data-save-product]').first();
    if(await target.count()){
     if(await target.getAttribute('aria-pressed')!=='true')await target.click();
     A.equal(await target.getAttribute('aria-pressed'),'true');
    }
    if(width<760){
     A.ok((await memo.boundingBox()).height>=44);
     if(await target.count())A.match(await memo.locator('[data-saved-count]').textContent(),/^[1-9][0-9]*$/);
     A.equal(new URL(await memo.getAttribute('href'),base).pathname,'/food-cost-jp/saved/');
     await memo.click();
    }else await fab.click();
    const dialog=page.getByRole('dialog',{name:'買い物メモ'});
    A.ok(await dialog.isVisible());
    const item=dialog.locator('.saved-item');
    if(await target.count())A.ok(await item.count()>0);
    await page.keyboard.press('Escape');
    A.equal(await dialog.isVisible(),false);
    A.equal(await (width<760?memo:fab).evaluate(a=>a===document.activeElement),true);
    A.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    if(width<760){
     const compare=page.locator('[data-compare-product]').first();
     if(await compare.count()){
      await compare.click();
      const remove=page.locator('[data-remove-compare]');
      await (await remove.isVisible()?remove:page.locator('[data-clear-compare]')).click();
      A.ok(await memo.evaluate(el=>el===document.activeElement));
     }
    }
    if(width===390&&process.env.PROOF_DIR){
     const shot=route?'deals':'home';await memo.scrollIntoViewIfNeeded();
     await memo.locator('..').screenshot({path:join(process.env.PROOF_DIR,engine+'-'+shot+'-390.png')});
    }
   }
   await page.goto(base+'categories/pack-rice/');
   A.ok(await page.locator('.saved-fab').isVisible());
   A.deepEqual(failures,[]);
   await page.close();
   console.log(engine,width,'inline mobile / desktop drawer, count and storage, restored focus, unchanged category');
  }
  const page=await browser.newPage({javaScriptEnabled:false,viewport:{width:390,height:844}});
  await page.route('**/*',r=>r.request().url().startsWith(base)?r.continue():r.fulfill({status:200,contentType:'text/html',body:'<title>saved fallback</title>'}));
  await page.goto(base);const link=page.locator('[data-open-saved-mobile]');
  const href=await link.getAttribute('href');
  await Promise.all([page.waitForURL(href),link.click()]);
  A.equal(await page.title(),'saved fallback');
  await page.close();
  console.log(engine,'no-JS saved URL navigation preserved');
 }finally{await browser.close();server.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
