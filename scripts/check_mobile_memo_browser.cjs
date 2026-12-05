const A=require('node:assert/strict'),{join}=require('node:path'),{readFileSync}=require('node:fs'),{createServer}=require('node:http');
const pw=require(process.env.PLAYWRIGHT_PACKAGE||'playwright');
const root=join(__dirname,'..','site');
const server=createServer((req,res)=>{
 const url=new URL(req.url,'http://localhost');
 const q=url.pathname;
 const p=q.replace(/^\/food-cost-jp\//,'');
 if(!q.startsWith('/food-cost-jp/')||p.includes('..'))return res.writeHead(404).end();
 const f=p.endsWith('/')?p+'index.html':p||'index.html',ext=f.split('.').at(-1);
 const mime={html:'text/html; charset=utf-8',js:'text/javascript; charset=utf-8',css:'text/css; charset=utf-8',webp:'image/webp',json:'application/json'};
 try{const b=readFileSync(join(process.env.BEFORE_DIR && url.searchParams.has('before') ? process.env.BEFORE_DIR : root,f));res.writeHead(200,{'Content-Type':mime[ext]||'application/octet-stream'});res.end(b);}
 catch{return res.writeHead(404).end();}
});
(async()=>{
 const engine=process.env.ENGINE||'chromium';
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 const browser=await pw[engine].launch();
 const base='http://127.0.0.1:'+server.address().port+'/food-cost-jp/';
 try{
  for(const width of process.env.ONLY_WIDTH ? [Number(process.env.ONLY_WIDTH)] : [320,390,1440]){
   const page=await browser.newPage({viewport:{width,height:844},hasTouch:width<500});
   const failures=[];page.on('pageerror',e=>failures.push(e.message));
   await page.route('**/*',r=>r.request().url().startsWith(base)?r.continue():r.abort());
   for(const route of ['', 'deals/', 'categories/pack-rice/', 'categories/retort-curry/', 'guides/pack-rice-24-servings-cost/', 'guides/pasta-500g-cost/', 'guides/oatmeal-1kg-cost/']){
    await page.goto(base+route);
    const memo=page.locator('[data-open-saved-mobile]'),fab=page.locator('.saved-fab');
    const openDesktop=async()=>{
     if(route==='guides/pack-rice-24-servings-cost/' && await page.locator('#pack-rice-planner').count())
      await page.evaluate(()=>window.scrollTo({top:document.documentElement.scrollHeight,behavior:'instant'}));
     await fab.waitFor({state:'visible'});
    };
    if(width<760) A.equal(await fab.isVisible(),false,route);else await openDesktop();
    const target=page.locator('[data-save-product]').first();
    if(await target.count()){
     if(await target.getAttribute('aria-pressed')!=='true')await target.click();
     A.equal(await target.getAttribute('aria-pressed'),'true');
    }
    if(width<760){
     A.ok((await memo.boundingBox()).height>=44);
     if(await target.count())A.match(await memo.locator('[data-saved-count]').textContent(),/^[1-9][0-9]*$/);
     A.equal(new URL(await memo.getAttribute('href'),base+route).pathname,'/food-cost-jp/saved/');
     await memo.click();
    }else{await openDesktop();await fab.click();}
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
    if(route.startsWith('guides/')){
     const buy=page.locator('main .podium-card a[data-affiliate][href^="https://"]').first();
     if(await buy.count()){
      A.match(await buy.getAttribute('rel'),/sponsored/);
      await buy.click({trial:true});
     }
     if(width===390 && process.env.PROOF_DIR && route==='guides/pasta-500g-cost/'){
      await page.locator('[data-toast]').waitFor({state:'hidden'});
      const sh=tag=>page.screenshot({path:join(process.env.PROOF_DIR,engine+'-guide-'+tag+'-390.png')});
      const claim=async (expectOverlap)=>{
       const result=await page.evaluate((expectOverlap)=>{
        const button=document.querySelector('.saved-fab'),b=button.getBoundingClientRect();
        const r=document.createRange();
        const ts=Array.from(document.querySelectorAll('.podium-name')).filter(x=>x.textContent.length>8);
        const target=ts.find(x=>{r.selectNodeContents(x);return [...r.getClientRects()].some(z=>z.right>innerWidth-111)})||ts[0];
        if(!target)return null;
        r.selectNodeContents(target);
        const line=[...r.getClientRects()].find(z=>z.right>innerWidth-111)||r.getBoundingClientRect();
        const y=expectOverlap?b.top+b.height*.5:innerHeight-36;
        window.scrollBy({top:line.top+line.height*.5-y,behavior:'instant'});
        r.selectNodeContents(target);
        return {visible:!!button.getClientRects().length, overlap:[...r.getClientRects()].some(z=>z.bottom>b.top&&z.top<b.bottom&&z.right>b.left&&z.left<b.right), name:target.textContent};
       },expectOverlap);
       A.ok(result?.name,'need a real product label');
       A.equal(result.visible,expectOverlap);
       A.equal(result.overlap,expectOverlap);
      };
      await claim(false);await sh('after');
      if(process.env.BEFORE_DIR){
       await page.goto(base+route+'?before');await claim(true);await sh('before');
      }
     }
    }
    if(route.startsWith('categories/')){
     const jump=page.locator('.category-navigation a[href="#included"]');
     if(width<760){
      await jump.click();
      await page.waitForFunction(()=>{
       const n=document.querySelector('.category-navigation').getBoundingClientRect();
       const b=document.querySelector('#included').getBoundingClientRect();
       return window.scrollY>0&&b.top>=n.bottom-1&&b.top<120;
      },{},{timeout:5000});
      const b=await memo.boundingBox();A.ok(b.x>=0&&b.x+b.width<=width&&b.y>=0&&b.y+b.height<88);
      await memo.click(); A.ok(await dialog.isVisible());await page.keyboard.press('Escape');
     }
     const buy=page.locator('#included a[data-affiliate][href^="https://"]').first();
     A.match(await buy.getAttribute('rel'),/sponsored/);
     A.match(await buy.getAttribute('href'),/^https:\/\//);
     await buy.click({trial:true});
     if(width===390&&process.env.PROOF_DIR&&route.includes('pack-rice')){
      const name=page.locator('#included .podium-card .podium-name').first();
      A.ok(await name.isVisible());
      await page.evaluate(()=>document.querySelector('#included').scrollIntoView({behavior:'instant'}));
      await page.screenshot({path:join(process.env.PROOF_DIR,engine+'-category-after-390.png')});
      if(process.env.BEFORE_DIR){
       await page.goto(base+route+'?before');
       await page.evaluate(()=>document.querySelector('#included').scrollIntoView({behavior:'instant'}));
       await page.screenshot({path:join(process.env.PROOF_DIR,engine+'-category-before-390.png')});
      }
     }
    }
   }
   A.deepEqual(failures,[]);
   await page.close();
   console.log(engine,width,'inline mobile / desktop drawer, count and storage, restored focus, category sticky menu, editorial guides, and merchant targets');
  }
  if(!process.env.ONLY_WIDTH || Number(process.env.ONLY_WIDTH)===390){
   const jsFree=await pw[engine].launch();
   try{
    const page=await jsFree.newPage({javaScriptEnabled:false,viewport:{width:390,height:844}});
    await page.route('**/*',r=>{
     const url=r.request().url();
     if(url.startsWith(base))return r.continue();
     if(url==='https://stusaurus.github.io/food-cost-jp/saved/'&&r.request().isNavigationRequest()){
      return r.fulfill({status:200,contentType:'text/html; charset=utf-8',body:readFileSync(join(root,'saved','index.html'))});
     }
     return r.abort();
    });
    for(const route of ['', 'categories/pack-rice/', 'guides/pasta-500g-cost/']){
     await page.goto(base+route);const link=page.locator('[data-open-saved-mobile]');
     const href=new URL(await link.getAttribute('href'),base+route).href;
     await Promise.all([page.waitForURL(href),link.click()]);
     A.match(await page.title(),/買い物メモ/);
    }
    await page.close();
    console.log(engine,'no-JS saved URL navigation preserved');
   }finally{await jsFree.close();}
  }
 }finally{await browser.close();server.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
