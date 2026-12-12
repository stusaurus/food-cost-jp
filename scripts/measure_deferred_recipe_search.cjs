const A=require('node:assert/strict'),{join}=require('node:path'),{readFileSync}=require('node:fs'),{createServer}=require('node:http'),{gzipSync}=require('node:zlib');
const pw=require(process.env.PLAYWRIGHT_PACKAGE||'playwright');
const root=process.argv[2]||join(__dirname,'..','site');
const engine=process.env.ENGINE||'chromium',perf=process.env.PERF_ONLY==='1';
const total=Number(readFileSync(join(root,'index.html'),'utf8').match(/data-recipe-total="(\d+)"/)?.[1]);
A.ok(total>5,'generate the snapshot before running this check');
const server=createServer((req,res)=>{
 const q=new URL(req.url,'http://localhost').pathname;
 const p=q.replace(/^\/food-cost-jp\//,'');
 if(!q.startsWith('/food-cost-jp/')||p.includes('..'))return res.writeHead(404).end();
 const f=p.endsWith('/')?p+'index.html':p||'index.html',ext=f.split('.').at(-1);
 const mime={html:'text/html; charset=utf-8',js:'text/javascript; charset=utf-8',css:'text/css; charset=utf-8',webp:'image/webp',json:'application/json'};
 try{const b=readFileSync(join(root,f));const z=ext==='html'?gzipSync(b,{level:6}):b;
 res.writeHead(200,{'Content-Type':mime[ext]||'application/octet-stream',...(ext==='html'?{'Content-Encoding':'gzip'}:{}),'Content-Length':z.length,'Cache-Control':'no-store'});res.end(z);}
 catch{return res.writeHead(404).end();}
});
(async()=>{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 let browser;
 const base='http://127.0.0.1:'+server.address().port+'/food-cost-jp/';
 const all='#pantry-recipes article[data-recipe]',one='#recipe-rice-koshari-pantry';
 try{
  const result={};
  for(const [query,label] of [['コシャリ','one'],['存在しない料理１２３','none']]){
   const records=[];
   for(let i=0;i<(perf?7:1);i++){
    browser=await pw[engine].launch();
    const page=await browser.newPage({viewport:{width:390,height:900},hasTouch:true});
    const error=[];page.on('pageerror',e=>error.push(e.message));
    const requests=[];await page.route('**/*',r=>{
     const u=r.request().url();if(!u.startsWith(base))return r.abort();
     if(u===base+'recipes/')requests.push(r.request().resourceType());
     return r.continue();
    });
    await page.goto(base+'#pantry-recipes');
    await page.locator('[data-recipe-count]').getByText(`全${total}種類`).waitFor();
    const record=await page.evaluate(async ([q,selector,n])=>{
      const input=document.querySelector('[data-recipe-query]'),count=document.querySelector('[data-recipe-count]');
      const expected=(q==='コシャリ'?'1':'0')+' / '+n+'種類';
      const start=performance.now();
      const settled=new Promise(resolve=>{
        const o=new MutationObserver(()=>{if(count.textContent===expected){o.disconnect();resolve();}});
        o.observe(count,{childList:true,characterData:true,subtree:true});
      });
      input.value=q;input.dispatchEvent(new Event('input'));
      await settled;
      const update=performance.now()-start;
      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
      return {update,displayFrame:performance.now()-start,attached:document.querySelectorAll(selector).length};
    },[query,all,total]);
    A.equal(await page.locator('[data-recipe-no-results]').isVisible(),label==='none');
    A.deepEqual(requests,['fetch']); A.deepEqual(error,[]);
    records.push(record);
    if(!perf){
     A.equal(record.attached,label==='one'?4:3);
     const queryBox=page.locator('[data-recipe-query]');
     await queryBox.fill('コシャリ');
     const card=page.locator(one);await card.waitFor();
     await card.locator('.recipe-servings summary').click();
     await card.locator('[data-serving-count]').selectOption('3');
     await card.locator('[data-recipe-save]').click();
     await queryBox.fill('なめことしょうがのあん');
     await page.locator('#recipe-bag-noodles-crisp-nameko-glaze').waitFor();
     await queryBox.fill('コシャリ');
     A.match(await card.locator('[data-serving-output]').textContent(),/乾燥緑レンズ豆 90g/);
     A.equal(await card.locator('[data-recipe-save]').getAttribute('aria-pressed'),'true');
     A.equal(await page.locator(all).count(),5);
     await page.evaluate(()=>{location.hash='recipe-oat-savoury-dashi-egg-custard';});
     await page.waitForFunction(()=>{
       const c=document.getElementById('recipe-oat-savoury-dashi-egg-custard');
       return c&&!c.hidden&&c.querySelector('.recipe-method').open;
     },null,{timeout:10000});
     A.equal(await page.locator(all).count(),total);
     A.deepEqual(requests,['fetch']);A.deepEqual(error,[]);
    }
    await browser.close();
   }
   result[label]=records;
  }
  if(!perf){
   for(const flaw of ['404','revision','unsafe']){
    browser=await pw[engine].launch();
    const page=await browser.newPage();
    await page.route('**/*',r=>!r.request().url().startsWith(base)?r.abort():r.continue());
    await page.route(base+'recipes/',r=>{
      if(flaw==='404')return r.fulfill({status:404,body:''});
      const html=readFileSync(join(root,'recipes','index.html'),'utf8');
      const broken=flaw==='revision'?html.replace(/data-recipe-revision="[^"]+"/,'data-recipe-revision="wrong"'):
        html.replace(/(<article class="recipe-card" id="recipe-rice-koshari-pantry"[^>]*>)/,'$1<a href="mailto:unusable@example.invalid">unsafe</a>');
      A.notEqual(broken,html);
      return r.fulfill({status:200,contentType:'text/html',body:broken});
    });
    await page.goto(base);
    await page.locator('[data-recipe-query]').fill('コシャリ');
    await page.getByText('検索結果を表示できませんでした').waitFor();
    A.equal(await page.locator(all).count(),3);
    A.equal(await page.locator('[data-recipe-no-results]').isVisible(),false);
    A.equal(await page.getByRole('link',{name:/レシピ一覧を別ページで見る/}).evaluate(el=>el.href),base+'recipes/');
    await browser.close();
   }
  }
  console.log(JSON.stringify({engine,result},null,2));
 }finally{await browser?.close();await new Promise(r=>server.close(r));}
})().catch(e=>{console.error(e);process.exitCode=1});
