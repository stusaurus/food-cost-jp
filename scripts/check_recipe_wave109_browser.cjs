const A=require('node:assert/strict'),fs=require('node:fs'),{join,resolve,extname}=require('node:path'),{createServer}=require('node:http');
const pw=require(process.env.PLAYWRIGHT_PACKAGE||'playwright'),root=resolve(process.argv[2]),prefix='/food-cost-jp/',proof=process.env.PROOF_DIR;
const cases=[
 ["pack-rice-aburi-miso-dashi-crisp", "みそ焼きごはんに、熱いだしをかけるお茶漬け", 19],
 ["rice-kiriboshi-daikon-broth-layer", "切り干し大根と焼き油揚げの混ぜごはん", 60],
 ["pasta-broccoli-stem-leaf-sizzle", "ブロッコリーの芯まで使う、レモンとチーズのパスタ", 23],
 ["retort-curry-nasu-sheet-stuffed-cheese", "焼きなすで包む、トマトとチーズのカレーグラタン", 28],
 ["oatmeal-pumpkin-milk-potage-puree", "かぼちゃとオーツを煮てつぶすミルクポタージュ", 24],
 ["granola-apple-stovetop-compote-strained-yogurt", "りんごの小鍋コンポートと水切りヨーグルトのグラノーラ", 17],
 ["bag-noodles-daikon-oroshi-simmered-shiitake", "しいたけの焼き汁で作る、おろし大根の汁少なめ袋麺", 18],
 ["cup-noodles-hijiki-carrot-sesame-blanch", "ひじきとにんじんの汁気を切って添えるカップ麺", 17],
];
const host=createServer((req,res)=>{
 const p=new URL(req.url,'http://localhost').pathname;if(!p.startsWith(prefix))return res.writeHead(404).end();
 const rel=decodeURIComponent(p.slice(prefix.length)),p0=resolve(root,rel||'.');if(!(p0===root||p0.startsWith(root+'/')))return res.writeHead(400).end();
 try{const f=fs.statSync(p0).isDirectory()?join(p0,'index.html'):p0;const d=fs.readFileSync(f);
 res.writeHead(200,{'Content-Type':{'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.json':'application/json','.css':'text/css','.webp':'image/webp','.svg':'image/svg+xml'}[extname(f)]||'application/octet-stream'}).end(d);}
 catch{res.writeHead(404).end();}
});
(async()=>{
 await new Promise(r=>host.listen(0,'127.0.0.1',r));const base='http://127.0.0.1:'+host.address().port+prefix;
 for(const eng of ['chromium','webkit']){
  const b=await pw[eng].launch(eng==='chromium'&&process.env.CHROMIUM_BINARY?{executablePath:process.env.CHROMIUM_BINARY}:{});
  try{for(const width of [320,390,1440]){
   const p=await b.newPage({viewport:{width,height:900},hasTouch:width<500});p.setDefaultTimeout(12000);
   const errors=[],missing=[]; await p.route('**/*',r=>r.request().url().startsWith(base)?r.continue():r.abort());
   p.on('pageerror',e=>errors.push(e.message));p.on('response',r=>{if(r.status()>=400&&!r.url().endsWith('favicon.ico'))missing.push(r.url());});
   await p.goto(base);const query=p.locator('[data-recipe-query]'),time=p.locator('[data-recipe-time]');
   A.equal(await p.locator('[data-recipe-total="956"]').count(),1);
   const waitCount=n=>p.locator('[data-recipe-count]').getByText(n+' / 956種類',{exact:true}).waitFor();
   for(const [id,title,mins] of cases){
    await query.fill(title);await waitCount(1);
    const c=p.locator('#recipe-'+id);await c.waitFor();
    await c.locator('.recipe-method summary').click();
    A.equal(await c.locator('.recipe-steps li').count(),3);
    await c.locator('details.recipe-servings summary').click();
    await c.locator('[data-serving-count]').selectOption('3');
    A.equal(await c.locator('[data-serving-count]').inputValue(),'3');
    const sv=c.locator('[data-recipe-save]');await sv.click();A.equal(await sv.getAttribute('aria-pressed'),'true');
    await time.selectOption('30');await waitCount(mins<=30?1:0);
    if(width===390&&proof&&id===cases[0][0])await c.screenshot({path:join(proof,eng+'-recipe.jpg'),type:'jpeg',quality:81});
    await time.selectOption('');
   }
   if(width===390){
    await p.goto(base+'saved/');await p.locator('[data-recipe-week] > summary').click(); const W=p.locator('[data-week-recipe]');await W.waitFor();
    await p.locator('[data-week-day]').selectOption('4');await W.selectOption(cases[0][0]);
    await p.locator('[data-week-servings]').selectOption('3');await p.locator('[data-week-save]').click();
    await p.reload();await p.locator('[data-recipe-week] > summary').click();await p.locator('[data-week-shop]').click();
    await p.getByText(/米みそ\s*27g/).first().waitFor();
    if(proof)await p.locator('[data-shopping-panel]').screenshot({path:join(proof,eng+'-weekly.jpg'),type:'jpeg',quality:80});
   }
   A.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
   A.deepEqual(errors,[]);A.deepEqual(missing,[]);
   console.log(eng,width,'8 exact recipes visible, authored steps, ×3, save, duration filter'+(width===390?', Friday plan and 27g reloaded':''));await p.close();
  }
  const n=await b.newPage({javaScriptEnabled:false,viewport:{width:390,height:900}});
  await n.route('**/*',r=>r.request().url().startsWith(base)?r.continue():r.abort());await n.goto(base+'recipes/');
  A.equal(await n.locator('article[data-recipe]').count(),956);await n.close();console.log(eng,'no script 956');
  }finally{await b.close();}
 }
})().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>host.close());
