const A=require('node:assert/strict'),{join}=require('node:path'),{readFileSync}=require('node:fs'),{createServer}=require('node:http'),{gzipSync}=require('node:zlib');
const pw=require(process.env.PLAYWRIGHT_PACKAGE),root=process.argv[2],path='/food-cost-jp/';
const latency=150,rate=200_000,quantum=4000,samples=3,cache=new Map();
const all=gzipSync(readFileSync(join(root,'recipes/index.html')),{level:6}).length;
const total=Number(readFileSync(join(root,'index.html'),'utf8').match(/data-recipe-total="(\d+)"/)?.[1]);
let reads=0;
const serve=createServer((req,res)=>{
 const p=new URL(req.url,'http://localhost').pathname;if(!p.startsWith(path))return res.writeHead(404).end();
 const inPath=p.slice(path.length),rel=inPath&&(inPath.endsWith('/')?inPath+'index.html':inPath)||'index.html';
 try {
  const ext=rel.split('.').at(-1),types={html:'text/html; charset=utf-8',js:'application/javascript',css:'text/css',webp:'image/webp',avif:'image/avif',png:'image/png'};
  if(!cache.has(rel)){const raw=readFileSync(join(root,rel));cache.set(rel,ext==='html'?gzipSync(raw,{level:6}):raw)}
  const b=cache.get(rel),send=()=>res.writeHead(200,{'Content-Type':types[ext]||'application/octet-stream',...(ext==='html'?{'Content-Encoding':'gzip'}:{}),'Content-Length':b.length,'Cache-Control':'no-store'});
  if(inPath!=='recipes/'){send().end(b);return;}
  reads++;setTimeout(()=>{send();let n=0;const chunk=()=>{
   if(res.destroyed)return;
   const a=b.subarray(n,n+quantum);n+=a.length;
   if(n===b.length){res.end(a);return;}res.write(a);setTimeout(chunk,1000*quantum/rate);
  };chunk();},latency);
 }catch{return res.writeHead(404).end();}
});
(async()=>{
 await new Promise(r=>serve.listen(0,'127.0.0.1',r));
 const base='http://127.0.0.1:'+serve.address().port+path,os=[];
 for(const [label,q,expected] of [['one','コシャリ',1],['none','存在しない料理１２３',0]]){
  for(let i=0;i<samples;i++){
   const browser=await pw.chromium.launch();
   try{
    const p=await browser.newPage({viewport:{width:390,height:900},hasTouch:true});
    await p.route('**/*',r=>r.request().url().startsWith(base)?r.continue():r.abort());
    await p.goto(base+'#pantry-recipes');
    await p.locator('[data-recipe-count]').getByText('全'+total+'種類').waitFor();
    const bef=reads;
    const t=await p.evaluate(async ([q,n,total])=>{
     const input=document.querySelector('[data-recipe-query]'),count=document.querySelector('[data-recipe-count]');
     const s=performance.now();
     const u=new Promise(resolve=>{
      const observer=new MutationObserver(()=>{if(count.textContent===n+' / '+total+'種類'){observer.disconnect();resolve(performance.now()-s);}});
      observer.observe(count,{subtree:true,childList:true,characterData:true});
     });
     input.value=q;input.dispatchEvent(new Event('input'));
     const update=await u;
     await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
     return {update,afterTwoRAF:performance.now()-s,attached:document.querySelectorAll('#pantry-recipes article[data-recipe]').length};
    },[q,expected,total]);
    A.equal(reads-bef,1);
    A.equal(t.attached,3+expected);
    A.equal(await p.locator('[data-recipe-no-results]').isVisible(),expected===0);
    os.push({label,...t});
   }finally{await browser.close();}
  }
 }
 const summarize=k=>{const r=os.filter(o=>o.label===k).map(x=>x.afterTwoRAF).sort((a,b)=>a-b);return {min:r[0],median:r[1],max:r[2]}};
 console.log(JSON.stringify({total,viewport:390,gzipBytes:all,configuredCatalogueRTTms:latency,configuredBytesPerSecond:rate,samples:os,summary:{one:summarize('one'),none:summarize('none')}},null,2));
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>serve.close());
