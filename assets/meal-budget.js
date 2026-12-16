/* An explicitly scoped, non-persisted one-dish price shortlist for the weekly planner. */
(()=>{
'use strict';
const panel=document.querySelector('[data-meal-budget]');
if(!panel||!('fetch' in window))return;
const q=name=>panel.querySelector('[data-budget-'+name+']');
const limit=q('limit'),servings=q('servings'),mode=q('mode'),partial=q('partial'),run=q('run'),status=q('status'),results=q('results');
if(![limit,servings,mode,partial,run,status,results].every(Boolean))return;
const id=/^[a-z0-9][a-z0-9-]{0,79}$/;
const day=86400000, yen=x=>new Intl.NumberFormat('ja-JP').format(x)+'円';
const catalog=new Map([...document.querySelectorAll('[data-saved-recipe]')].map(e=>[e.dataset.savedRecipe,e.querySelector('b')?.textContent]));
let pending=0;
const setMessage=text=>{status.textContent=text;};
const clear=()=>{pending++;results.replaceChildren();run.disabled=false;results.removeAttribute('aria-busy');};
function decode(data){
  if(data?.v!==1||typeof data.observed!=='string'||!/^\d{4}-\d\d-\d\dT.*(?:Z|[+-]\d\d:\d\d)$/.test(data.observed)||
    !Array.isArray(data.rows)||!Number.isInteger(data.total)||data.total<0||data.total>10000||data.rows.length>data.total)throw Error('bad quote catalog');
  const stamp=Date.parse(data.observed);
  if(!Number.isFinite(stamp))throw Error('bad quote time');
  const seen=new Set();
  const money=x=>Number.isSafeInteger(x)&&x>0&&x<=10000000;
  const rows=data.rows.filter(row=>{
    if(!Array.isArray(row)||row.length!==3||typeof row[0]!=='string'||!id.test(row[0])||!catalog.get(row[0])||seen.has(row[0])||
      typeof row[1]!=='boolean'||!Array.isArray(row[2])||row[2].length!==6||
      !row[2].every(v=>Array.isArray(v)&&v.length===2&&v.every(money)&&v[1]>=v[0]))throw Error('bad quote');
    seen.add(row[0]);return true;
  });
  return {stamp,rows,total:data.total};
}
const checkedAt=t=>new Intl.DateTimeFormat('ja-JP',{year:'numeric',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',timeZone:'Asia/Tokyo'}).format(t)+' JST';
function add(parent,tag,message){const e=document.createElement(tag);e.textContent=message;parent.append(e);return e;}
async function show(){
  clear();
  const iteration=pending;
  const raw=limit.value.normalize('NFKC').trim(),n=Number(servings.value),cost=mode.value==='buy'?1:0;
  if(!/^\d{1,5}$/.test(raw)||Number(raw)<1||Number(raw)>50000||!Number.isInteger(n)||n<1||n>6){
    limit.setAttribute('aria-invalid','true');setMessage('1〜50,000円の整数を入力してください。');limit.focus();return;
  }
  limit.setAttribute('aria-invalid','false');
  run.disabled=true;results.setAttribute('aria-busy','true');setMessage('掲載食材の価格を確認しています。');
  try{
    const url=new URL('../recipes/budget-v1.json',window.location.href);
    const r=await fetch(url,{cache:'no-store',redirect:'error'});
    if(!r.ok)throw Error('quote unavailable');
    const d=decode(await r.json());
    if(iteration!==pending)return;
    const stamp=checkedAt(d.stamp);
    if(d.stamp>Date.now()+300000||Date.now()-d.stamp>7*day){
      setMessage('価格確認：'+stamp+'。7日以内の価格を確認できないため、予算候補は表示しません。');return;
    }
    const fits=d.rows.filter(row=>row[2][n-1][cost]<=Number(raw)&&(partial.checked||!row[1]));
    fits.sort((a,b)=>Number(a[1])-Number(b[1])||a[2][n-1][cost]-b[2][n-1][cost]||a[0].localeCompare(b[0]));
    const unpriced=d.total-d.rows.length;
    const excluded=d.rows.filter(row=>row[1]).length;
    setMessage('価格確認：'+stamp+'。'+(fits.length?fits.length+'件中'+Math.min(8,fits.length)+'件を表示。':'この条件で表示できる候補はありません。')+
      (unpriced?' 掲載食材の価格未確認：'+unpriced+'品は対象外。':'')+
      (!partial.checked&&excluded?' 別途食材が必要な'+excluded+'品は初期設定で非表示。':''));
    for(const [slug,extras,quotes] of fits.slice(0,8)){
      const [used,buy]=quotes[n-1],li=add(results,'li','');li.dataset.budgetRecipe=slug;
      add(li,'strong',catalog.get(slug));
      const price=add(li,'span',cost?'掲載食材の購入額 '+yen(buy):'掲載食材の使用分 '+yen(used));price.className='meal-budget-price';
      add(li,'small',(cost?'使う分の費用 '+yen(used):'必要セットの購入額 '+yen(buy))+' ／ '+n+'人前');
      if(extras){const note=add(li,'b','別途食材の費用は未確認。料理全体が予算内とは限りません。');note.className='meal-budget-unknown';}
      const link=add(li,'a','材料・作り方を見る →');link.href='../recipes/#recipe-'+slug;
      const plan=add(li,'button','料理を保存して献立に入力');
      plan.type='button';plan.dataset.budgetPlan=slug;
      plan.setAttribute('aria-label',catalog.get(slug)+' '+n+'人前を料理リストに保存して献立に入力');
      plan.addEventListener('click',()=>{
        if(iteration!==pending||!plan.isConnected)return;
        const request=new CustomEvent('food-cost:budget-week-draft',{cancelable:true,detail:{id:slug,servings:n}});
        if(panel.dispatchEvent(request))setMessage('献立に入力できませんでした。ブラウザの保存設定を確認するか、「材料・作り方を見る」を開いてください。');
      });
    }
  }catch(_){if(iteration===pending)setMessage('価格データを読み込めませんでした。もう一度「候補を確認」を押してください。');}
  finally{if(iteration===pending){run.disabled=false;results.removeAttribute('aria-busy');}}
}
for(const control of [limit,servings,mode,partial])control.addEventListener(control===limit?'input':'change',()=>{
  clear();limit.removeAttribute('aria-invalid');setMessage('条件が変わりました。「候補を確認」で検索できます。');
});
panel.hidden=false;run.addEventListener('click',show);
limit.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.isComposing&&!run.disabled){e.preventDefault();show();}});
})();
