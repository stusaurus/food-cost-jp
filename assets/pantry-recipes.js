/* Persist recipe IDs and explicitly saved pantry amounts; never offer prices or URLs. */
(()=>{
'use strict';
const KEY='food_cost_recipes_v1';
const valid=id=>typeof id==='string'&&/^[a-z0-9][a-z0-9-]{0,79}$/.test(id);
const read=()=>{
  try {const list=JSON.parse(localStorage.getItem(KEY)||'[]');return Array.isArray(list)?[...new Set(list.filter(valid))].slice(0,1000):[]}
  catch(_){return []}
};
const write=ids=>{
  try{const raw=JSON.stringify(ids);localStorage.setItem(KEY,raw);return localStorage.getItem(KEY)===raw}catch(_){return false}
};
const buttons=[...document.querySelectorAll('[data-recipe-save]')];
const rows=[...document.querySelectorAll('[data-saved-recipe]')];
const statuses=[...document.querySelectorAll('[data-recipe-status]')];
const status=message=>statuses.forEach(el=>el.textContent=message);
let saved=read();
const shoppingPanel=document.querySelector('[data-shopping-panel]');
const shoppingList=shoppingPanel?.querySelector('[data-shopping-list]');
const shoppingStatus=shoppingPanel?.querySelector('[data-shopping-status]');
const shoppingMemo=shoppingPanel?.querySelector('[data-shopping-memo]');
const memoField=shoppingMemo?.querySelector('[data-shopping-memo-text]');
const memoCopy=shoppingMemo?.querySelector('[data-shopping-memo-copy]');
const memoFeedback=shoppingMemo?.querySelector('[data-shopping-memo-feedback]');
// Review is not purchase or inventory. Store only the current tab's
// exact list checks, and discard them on restoration on a different day.
const REVIEW_KEY='food_cost_shopping_review_session_v1';
const reviewSessionDay=(()=>{
  const date=new Date();return [date.getFullYear(),date.getMonth()+1,date.getDate()].join('-');
})();
const readShoppingReviews=()=>{
  if(!shoppingPanel)return new Map();
  try{
    const raw=sessionStorage.getItem(REVIEW_KEY);
    if(!raw||raw.length>750000)return new Map();
    const entry=JSON.parse(raw);
    if(entry?.v!==1||entry.day!==reviewSessionDay||!Array.isArray(entry.rows)||entry.rows.length>500)return new Map();
    return new Map(entry.rows.filter(pair=>Array.isArray(pair)&&pair.length===2&&
      typeof pair[0]==='string'&&pair[0].length<=512&&/^[sw]:/.test(pair[0])&&
      typeof pair[1]==='string'&&pair[1].length<=4096));
  }catch(_){return new Map()}
};
const shoppingReviewed=readShoppingReviews();
let reviewSaveQueued=false;
function writeShoppingReviews(){
  if(!shoppingPanel)return;
  try{
    const data=JSON.stringify({v:1,day:reviewSessionDay,rows:[...shoppingReviewed].slice(-500)});
    if(data.length>750000)throw Error('review list too large');
    if(shoppingReviewed.size)sessionStorage.setItem(REVIEW_KEY,data);
    else sessionStorage.removeItem(REVIEW_KEY);
  }catch(_){
    // Don't leave an earlier stored check behind after a failed replacement.
    try{sessionStorage.removeItem(REVIEW_KEY)}catch(_){}
  }
}
function forgetShoppingReview(key){
  if(!shoppingReviewed.delete(key)||reviewSaveQueued)return;
  reviewSaveQueued=true;
  queueMicrotask(()=>{reviewSaveQueued=false;writeShoppingReviews()});
}
let shoppingBaseStatus='';
function updateShoppingProgress(){
  if(!shoppingStatus||!shoppingList)return;
  const rows=[...shoppingList.children].filter(r=>!shortageOnly?.checked||r.dataset.stockState!=='enough');
  const checked=rows.filter(r=>r.querySelector('[data-shopping-review]')?.checked).length;
  const next=shoppingBaseStatus+(unreviewedOnly?.checked&&rows.length?'｜未確認 '+(rows.length-checked)+'件表示':checked?'｜'+checked+'件確認済み':'');
  if(shoppingStatus.textContent!==next)shoppingStatus.textContent=next;
}
memoCopy?.addEventListener('click',async()=>{
  const value=memoField?.value;
  if(!value||stockConflict)return;
  try{
    if(!navigator.clipboard?.writeText)throw Error('no clipboard API');
    await navigator.clipboard.writeText(value);
    if(memoField.value===value) memoFeedback.textContent='買い足しメモをコピーしました。';
  }catch(_){
    if(memoField.value!==value)return;
    memoField.focus();memoField.select();
    memoFeedback.textContent='自動でコピーできませんでした。選んだテキストを端末のコピー操作でコピーしてください。';
  }
});
const shoppingRows=rows.filter(row=>row.hasAttribute('data-shopping-materials'));
const WEEK_KEY='food_cost_recipe_week_v1';
const weekPanel=document.querySelector('[data-recipe-week]');
const weekDay=weekPanel?.querySelector('[data-week-day]');
const weekRecipe=weekPanel?.querySelector('[data-week-recipe]');
const weekServing=weekPanel?.querySelector('[data-week-servings]');
const weekStatus=weekPanel?.querySelector('[data-week-status]');
const weekSave=weekPanel?.querySelector('[data-week-save]');
const weekCopy=weekPanel?.querySelector('[data-week-copy]');
const weekCook=weekPanel?.querySelector('[data-week-cook]');
const weekMemo=weekPanel?.querySelector('[data-week-memo]');
const weekMemoField=weekMemo?.querySelector('textarea');
const weekMemoCopy=weekMemo?.querySelector('[data-week-memo-copy]');
const weekMemoStatus=weekMemo?.querySelector('[data-week-memo-status]');
function drawWeekMemo(){
  if(!weekMemoField||!weekMemoCopy||!weekMemoStatus)return '';
  let savedSlots=null;
  try{savedSlots=readWeek()}catch(_){}
  const value=savedSlots?.some(Boolean)?[
    '1週間の夕食メモ（保存済み）',
    ...savedSlots.map((slot,i)=>weekDays[i]+'曜：'+(slot?
      weekTitle(slot[0]).replace(/[\r\n\t]+/g,' ').trim()+'（'+slot[1]+'人前）':'未定'))
  ].join('\n'):'';
  if(weekMemoField.value!==value){weekMemoField.value=value;weekMemoStatus.textContent='';}
  weekMemo.hidden=!value&&!weekMemo.open;
  weekMemoField.hidden=weekMemoCopy.hidden=!value;
  weekMemoCopy.disabled=!value;
  if(!value)weekMemoStatus.textContent=savedSlots?'保存済みの献立がありません。':'保存した献立を読み込めないため、コピーできません。';
  return value;
}
weekMemo?.addEventListener('toggle',drawWeekMemo);
weekMemoCopy?.addEventListener('click',async()=>{
  const requested=drawWeekMemo();
  if(!requested)return;
  try{
    if(!navigator.clipboard?.writeText)throw Error('no clipboard API');
    await navigator.clipboard.writeText(requested);
    if(drawWeekMemo()===requested)weekMemoStatus.textContent='保存済みの献立をコピーしました。';
  }catch(_){
    if(drawWeekMemo()!==requested)return;
    weekMemoField.focus();weekMemoField.select();
    weekMemoStatus.textContent='自動でコピーできませんでした。選んだテキストを端末のコピー操作でコピーしてください。';
  }
});
function drawWeekCook(slot,day){
  if(!weekCook)return;
  weekCook.hidden=true;
  const link=weekCook.querySelector('a'),label=weekCook.querySelector('span');
  link.removeAttribute('href');label.textContent='';
  if(!slot||!Number.isInteger(slot[1])||slot[1]<1||slot[1]>6)return;
  const original=weekCatalog.get(slot[0])?.querySelector('a[href]');
  if(!original)return;
  const target=new URL(original.href,location.href);
  if(target.origin!==location.origin||target.hash!=='#recipe-'+slot[0])return;
  target.searchParams.set('servings',String(slot[1]));
  label.textContent=weekDays[day]+'曜の保存済み：'+weekTitle(slot[0]);
  link.href=target.href;
  link.textContent=slot[1]+'人前の作り方を開く →';
  weekCook.hidden=false;
}
const shoppingMode=shoppingPanel?.querySelector('[data-shopping-mode]');
const shoppingDays=shoppingPanel?.querySelector('[data-shopping-day-range]');
const shoppingStart=shoppingDays?.querySelector('[data-shopping-day-start]');
const shoppingEnd=shoppingDays?.querySelector('[data-shopping-day-end]');
function resetShoppingDays(){
  if(shoppingStart)shoppingStart.value='0';
  if(shoppingEnd)shoppingEnd.value='6';
}
function shoppingRange(){
  if(!shoppingStart||!shoppingEnd)return {start:0,end:6,label:'1週間'};
  if(!/^[0-6]$/.test(shoppingStart.value)||!/^[0-6]$/.test(shoppingEnd.value))return null;
  const start=Number(shoppingStart.value),end=Number(shoppingEnd.value);
  if(start>end)return null;
  const label=start===0&&end===6?'1週間':start===end?weekDays[start]+'曜':weekDays[start]+'曜〜'+weekDays[end]+'曜';
  return {start,end,label};
}

const weekCatalog=new Map(weekPanel?shoppingRows.map(r=>[r.dataset.savedRecipe,r]):[]);
function readWeek(){
  const raw=localStorage.getItem(WEEK_KEY);
  const list=raw===null?Array(7).fill(null):JSON.parse(raw);
  if(!Array.isArray(list)||list.length!==7)throw Error('invalid meal week');
  return list.map(slot=>{
    if(slot===null)return null;
    if(!Array.isArray(slot)||slot.length!==2||!valid(slot[0])||!Number.isInteger(slot[1])||slot[1]<1||slot[1]>6)throw Error('invalid slot');
    return slot;
  });
}
let week=Array(7).fill(null),weekDraft=null;
const weekMessage=text=>{if(weekStatus)weekStatus.textContent=text};
const weekTitle=id=>weekCatalog.get(id)?.querySelector('b')?.textContent||'現在の一覧にない料理';
function refreshWeek(){
  try{week=readWeek();return true}catch(_){weekMessage('保存した献立を読み込めません。ブラウザの保存設定をご確認ください。');return false}
}
const weekDays='月火水木金土日';
function weekPrevious(day,slots=week){
  if(!Number.isInteger(day)||day<1||day>6)return null;
  const previous=slots[day-1];
  return previous&&saved.includes(previous[0])&&weekCatalog.has(previous[0])?previous:null;
}

const regularSeasonings=/^(?:水|.+油|.+だし|食塩|砂糖|こしょう|.+しょうゆ|しょうゆ|みりん|酒|米酢|酢)(?:[（(].*[）)])?$/;
function drawWeekReuse(){
  const panel=weekPanel?.querySelector('[data-week-reuse]'),list=panel?.querySelector('ul');
  if(!list)return;
  const grouped=new Map();
  week.forEach((slot,day)=>{
    if(!slot)return;
    const row=weekCatalog.get(slot[0]);if(!row)return;
    let materials;
    try{materials=JSON.parse(row.dataset.shoppingMaterials)}catch(_){return}
    if(!Array.isArray(materials))return;
    for(const [label,quantity,kind] of materials.filter(item=>Array.isArray(item)&&item.length===3&&item.every(value=>typeof value==='string'))){
      const parsed=parseShoppingQuantity(quantity);
      if(!parsed||parsed.prefix||regularSeasonings.test(label))continue;
      const key=JSON.stringify([label,parsed.unit,kind]);
      if(!grouped.has(key))grouped.set(key,{label,unit:parsed.unit,days:new Map()});
      const days=grouped.get(key).days;
      days.set(day,(days.get(day)||0)+parsed.value*slot[1]);
    }
  });
  const display=[...grouped.values()].filter(x=>x.days.size>=2)
    .sort((a,b)=>b.days.size-a.days.size||a.label.localeCompare(b.label,'ja')).slice(0,6);
  list.replaceChildren();
  for(const item of display){
    const element=document.createElement('li'),title=document.createElement('strong'),usage=document.createElement('span');
    const total=[...item.days.values()].reduce((a,b)=>a+b,0);
    title.textContent=item.label+'　合計 '+total/10+item.unit;
    usage.textContent=[...item.days].map(([day,amount])=>weekDays[day]+'曜 '+amount/10+item.unit).join('・');
    element.append(title,usage);list.append(element);
  }
  panel.hidden=!display.length;
}
const slotRevision=slot=>JSON.stringify(slot??null);
function stageWeekInputs(id,servings,kind){
  const day=Number(weekDay.value),sameDay=weekDraft?.day===day;
  weekDraft={id,servings:Number(servings),kind,day,base:sameDay?weekDraft.base:slotRevision(week[day])};
  return weekDraft;
}
function weekDraftMessage(){
  if(!weekDraft)return;
  const i=weekDraft.day,slot=week[i];
  if(slotRevision(slot)!==weekDraft.base){
    const current=slot?'「'+weekTitle(slot[0])+'」'+slot[1]+'人前':'未定';
    weekMessage('別の画面で'+weekDays[i]+'曜の献立が変更されました。保存済みは'+current+'。入力は残っています。');
    return;
  }
  const next=weekDraft.id?'「'+weekTitle(weekDraft.id)+'」'+weekDraft.servings+'人前':'未定に戻す';
  const replace=slot?'保存すると、'+weekDays[i]+'曜の献立を入れ替えます。':'曜日と人数を選んでから保存してください。';
  weekMessage(next+'で入力中です。まだ保存していません。'+replace);
}
function switchWeekDay(){
  const day=Number(weekDay.value);
  let cleared=false;
  if(weekDraft&&weekDraft.day!==day){
    if(weekDraft.kind==='prepared') stageWeekInputs(weekDraft.id,weekDraft.servings,'prepared');
    else{weekDraft=null;cleared=true;}
  }
  drawWeek();
  if(cleared)weekMessage('曜日を切り替えたため、直前の未保存の入力を取り消しました。');
  else if(weekDraft)weekDraftMessage();
  else weekMessage('');
}
function prepareWeekRecipe(row,servings){
  const id=row.dataset.savedRecipe;
  if(!weekPanel||!weekCatalog.has(id)||!read().includes(id)||!refreshWeek())return;
  const current=Number(weekDay.value);
  if(week[current]){
    const free=week.findIndex(slot=>!slot);
    if(free>=0)weekDay.value=String(free);
  }
  const n=Number(servings??row.querySelector('[data-shopping-servings]')?.value);
  stageWeekInputs(id,Number.isInteger(n)&&n>=1&&n<=6?n:1,'prepared');
  weekPanel.open=true;drawWeek();weekDraftMessage();weekDay.focus();
  return true;
}
function drawWeek(){
  if(!weekDay||!weekRecipe||!weekServing||!weekPanel)return;
  const slot=week[Number(weekDay.value)];
  const ids=[...new Set([...saved.filter(id=>weekCatalog.has(id)),...(slot?[slot[0]]:[])])];
  const options=new Map([['','未定（この曜日を空ける）']]);
  ids.forEach(id=>options.set(id,weekTitle(id)));
  const fragment=document.createDocumentFragment();
  for(const [id,title] of options){
    const el=document.createElement('option');el.value=id;el.textContent=title;fragment.append(el);
  }
  weekRecipe.replaceChildren(fragment);
  if(weekDraft?.id&&!saved.includes(weekDraft.id)&&weekDraft.id!==slot?.[0]){
    weekDraft=null;weekMessage('保存リストから外れたため、献立への入力を取り消しました。');
  }
  weekRecipe.value=weekDraft?weekDraft.id:slot?.[0]||'';weekServing.value=String(weekDraft?.servings||slot?.[1]||1);
  const empty=!ids.length;
  weekRecipe.disabled=empty;weekServing.disabled=empty||!weekRecipe.value;
  if(weekSave){
    weekSave.disabled=empty;
    const conflict=weekDraft&&slotRevision(slot)!==weekDraft.base;
    weekSave.textContent=conflict?'別の画面での変更を確認':slot&&weekDraft?'この曜日を入れ替えて保存':'この曜日を保存';
  }
  if(weekCopy)weekCopy.disabled=!weekPrevious(Number(weekDay.value));
  weekPanel.querySelector('[data-week-tally]').textContent=week.filter(Boolean).length+' / 7日';
  weekPanel.querySelector('[data-week-shop]').hidden=!week.some(Boolean);
  drawWeekReuse();
  drawWeekCook(slot,Number(weekDay.value));
  drawWeekMemo();
  weekPanel.querySelectorAll('[data-week-summary]').forEach(el=>{
    const item=week[Number(el.dataset.weekSummary)];
    el.textContent=item?weekTitle(item[0])+' · '+item[1]+'人前':'未定';
    el.parentElement.setAttribute('aria-current',el.dataset.weekSummary===weekDay.value?'true':'false');
  });
}
function initWeek(){
  if(!weekDay||!weekRecipe||!weekServing||!weekSave)return;
  weekPanel.hidden=false;
  if(shoppingMode)shoppingMode.closest('[data-shopping-mode-wrap]').hidden=false;
  refreshWeek();
  weekDay.addEventListener('change',switchWeekDay);
  weekRecipe.addEventListener('change',()=>{
    stageWeekInputs(weekRecipe.value,weekServing.value,'manual');drawWeek();weekDraftMessage();
  });
  weekServing.addEventListener('change',()=>{
    stageWeekInputs(weekRecipe.value,weekServing.value,weekDraft?.kind||'manual');drawWeek();weekDraftMessage();
  });
  weekPanel.querySelectorAll('[data-week-jump]').forEach(button=>button.addEventListener('click',()=>{
    weekDay.value=button.dataset.weekJump;switchWeekDay();(weekRecipe.disabled?weekDay:weekRecipe).focus();
  }));
  weekCopy?.addEventListener('click',()=>{
    const day=Number(weekDay.value);let latest;
    try{latest=readWeek()}catch(_){weekMessage('前日の献立を読み込めません。');return}
    const previous=weekPrevious(day,latest);
    if(!previous||![...weekRecipe.options].some(o=>o.value===previous[0]))return;
    stageWeekInputs(previous[0],previous[1],'copy');drawWeek();
    if(slotRevision(week[day])!==weekDraft.base)weekDraftMessage();
    else weekMessage(weekDays[day]+'曜に、'+weekDays[day-1]+'曜の料理と人数を入力しました。まだ保存していません。');
    weekServing.focus();
  });
  weekSave.addEventListener('click',()=>{
    const day=Number(weekDay.value),id=weekRecipe.value,n=Number(weekServing.value);
    if(!Number.isInteger(day)||day<0||day>6||(id&&(!weekCatalog.has(id)||!Number.isInteger(n)||n<1||n>6)))return;
    try{
      const next=readWeek();
      const current=slotRevision(next[day]),base=weekDraft?.base??slotRevision(week[day]);
      if(current!==base){
        week=next;drawWeek();if(shoppingMode?.value==='week')renderShopping();
        if(weekDraft){
          weekDraft.base=current;
          weekSave.textContent='確認してこの曜日を保存';
          weekMessage('まだ保存していません。'+weekDays[day]+'曜の保存済み献立を確認し、入れ替えるにはもう一度押してください。');
        }else weekMessage('別の画面で変更されたため、最新の献立を表示しました。');
        return;
      }
      next[day]=id?[id,n]:null;
      const raw=JSON.stringify(next);
      localStorage.setItem(WEEK_KEY,raw);
      if(localStorage.getItem(WEEK_KEY)!==raw)throw Error('write failed');
      week=next;weekDraft=null;
    }catch(_){weekMessage('献立を保存できませんでした。ブラウザの保存設定をご確認ください。');return}
    drawWeek();if(shoppingMode?.value==='week')renderShopping();
    weekMessage(['月','火','水','木','金','土','日'][day]+'曜日の献立を'+(id?'保存しました。':'未定に戻しました。'));
  });
  weekPanel.querySelector('[data-week-shop]')?.addEventListener('click',()=>{
    if(shoppingMode){shoppingMode.value='week';resetShoppingDays();renderShopping();shoppingMode.focus({preventScroll:true})}
  });
  shoppingMode?.addEventListener('change',renderShopping);
  shoppingStart?.addEventListener('change',renderShopping);
  shoppingEnd?.addEventListener('change',renderShopping);
  shoppingDays?.querySelector('[data-shopping-day-reset]')?.addEventListener('click',()=>{resetShoppingDays();renderShopping()});
}
const shortageOnly=shoppingPanel?.querySelector('[data-shopping-shortage-only]');
const stockEmpty=shoppingPanel?.querySelector('[data-shopping-stock-empty]');
const shoppingTools=shortageOnly?.closest('.recipe-stock-tools');
const unreviewedOnly=shoppingTools?document.createElement('input'):null;
const reviewEmpty=shoppingList&&shoppingTools?document.createElement('p'):null;
if(unreviewedOnly&&reviewEmpty){
  const label=document.createElement('label');
  unreviewedOnly.type='checkbox';unreviewedOnly.setAttribute('data-shopping-unreviewed-only','');
  label.append(unreviewedOnly,'未確認の材料だけ表示');
  shoppingTools.insertBefore(label,shoppingTools.querySelector('[data-shopping-stock-clear]')||null);
  reviewEmpty.hidden=true;reviewEmpty.style.display='none';
  reviewEmpty.setAttribute('data-shopping-review-empty','');
  reviewEmpty.textContent='表示条件に合う材料はすべて確認済みです。「未確認の材料だけ表示」を外すと、確認済みの材料も表示できます。';
  shoppingList.after(reviewEmpty);
  unreviewedOnly.addEventListener('change',applyShortageFilter);
}
const stockInputs=new Map(); // Editable draft; only explicit save writes inventory.
const STOCK_KEY='food_cost_pantry_v1';
const pantryPanel=document.querySelector('[data-pantry-panel]');
const pantryList=pantryPanel?.querySelector('[data-pantry-list]');
const pantryStatus=pantryPanel?.querySelector('[data-pantry-status]');
const pantryMaterial=pantryPanel?.querySelector('[data-pantry-material]');
const pantryAmount=pantryPanel?.querySelector('[data-pantry-amount]');
const pantryKeys=new Map();
const finderPanel=document.querySelector('[data-pantry-finder]');
const finderServings=finderPanel?.querySelector('[data-pantry-finder-servings]');
const finderMode=finderPanel?.querySelector('[data-pantry-finder-mode]');
const finderFocus=finderPanel?.querySelector('[data-pantry-finder-focus]');
const finderJump=document.querySelector('[data-pantry-finder-jump]');
const finderStatus=finderPanel?.querySelector('[data-pantry-finder-status]');
const finderAction=finderPanel?.querySelector('[data-pantry-finder-action]');
const tellFinder=message=>{if(finderAction)finderAction.textContent=message};
const finderResults=finderPanel?.querySelector('[data-pantry-finder-results]');
let committedStock=new Map();
const cookPanel=document.querySelector('[data-cook-panel]');
const cookStatus=cookPanel?.querySelector('[data-cook-status]');
const cookChanges=cookPanel?.querySelector('[data-cook-changes]');
const cookConfirm=cookPanel?.querySelector('[data-cook-confirm]');
let pendingCook=null;
function invalidateCook(message){
  pendingCook=null;
  if(cookConfirm)cookConfirm.disabled=true;
  if(cookPanel&&!cookPanel.hidden&&cookStatus&&message)cookStatus.textContent=message;
}
function previewCook(row,n){
  if(!cookPanel||!cookStatus||!cookChanges||!cookConfirm)return;
  invalidateCook();cookPanel.hidden=false;cookChanges.replaceChildren();
  cookPanel.querySelector('h3')?.focus();
  if(!stockReadable||stockDirty){cookStatus.textContent='食品庫を保存するか、保存済みを読み直してから再度確認してください。';return}
  if(!Number.isInteger(n)||n<1||n>6)return;
  const p=evaluatePantryRecipe(row,n);
  if(!p){cookStatus.textContent='材料情報を確認できません。';return}
  const next=new Map(committedStock);let changes=0;
  const add=text=>{const li=document.createElement('li');li.textContent=text;cookChanges.appendChild(li)};
  const fmt=pantryAmountText;
  for(const [key,item] of p.combined){
    if(!committedStock.has(key)||committedStock.get(key)<item.value)continue;
    const before=committedStock.get(key),after=before-item.value;
    next.set(key,after);changes++;
    add(item.label+'：'+fmt(before,item)+' → '+fmt(after,item)+'（使用 '+fmt(item.value,item)+'）');
  }
  for(const item of p.missing)add('更新しない（在庫不足）：'+item);
  for(const item of p.unknown)add('更新しない（要確認）：'+item);
  cookStatus.textContent=p.title+'・'+n+'人前／'+changes+'項目を減算、'+(p.missing.length+p.unknown.length)+'項目は更新しません。';
  if(changes){
    pendingCook={next,baseline:stockBaseline,title:p.title,n,changes};
    cookConfirm.disabled=false;
  }
}
function confirmCook(){
  if(!pendingCook||!cookConfirm||!cookStatus)return;
  const pending=pendingCook;
  invalidateCook(); // One confirmation can be consumed only once.
  if(!stockReadable||stockDirty||pending.baseline!==stockBaseline){cookStatus.textContent='食品庫が変更されました。再度確認してください。';return}
  try{
    if(localStorage.getItem(STOCK_KEY)!==pending.baseline){
      flagStockConflict();return;
    }
    const raw=JSON.stringify([...pending.next]);
    localStorage.setItem(STOCK_KEY,raw);
    if(localStorage.getItem(STOCK_KEY)!==raw)throw Error('write failed');
    stockBaseline=raw;committedStock=new Map(pending.next);stockDirty=false;
    stockInputs.clear();for(const [key,value] of committedStock)stockInputs.set(key,String(value/10));
    renderPantry();renderShopping();renderPantryFinder();
    cookChanges?.replaceChildren();
    cookStatus.textContent=pending.title+'・'+pending.n+'人前の'+pending.changes+'項目を減算し、食品庫を保存しました。';
    pantryMessage('調理後の食品庫を更新しました。');
  }catch(_){
    stockReadable=false;renderPantryFinder();
    cookStatus.textContent='保存結果を確認できません。二重減算を防ぐため、保存済みを読み直してください。';
  }
}
cookConfirm?.addEventListener('click',confirmCook);
cookPanel?.querySelector('[data-cook-cancel]')?.addEventListener('click',()=>{invalidateCook();cookPanel.hidden=true});
let stockBaseline=null,stockReadable=false,stockDirty=false,stockConflict=false;
let refreshShoppingInventory=()=>{};
function flagStockConflict(){
  stockReadable=false;stockConflict=true;
  invalidateCook('別の画面で食品庫が変更されました。保存済みを読み直してください。');
  renderPantryFinder();
  pantryMessage('別の画面で食品庫が変更されました。保存済みを読み直してください。入力内容はこの画面に残しています。');
  refreshShoppingInventory();
}
const pantryMessage=message=>{if(pantryStatus)pantryStatus.textContent=message};
function readPantry(){
  invalidateCook('食品庫を読み直しました。減算する場合は再度確認してください。');
  try{
    const raw=localStorage.getItem(STOCK_KEY);
    const entries=raw===null?[]:JSON.parse(raw);
    if(!Array.isArray(entries)||entries.length>1000)throw Error('invalid stock');
    const next=new Map();
    for(const row of entries){
      if(!Array.isArray(row)||row.length!==2||typeof row[0]!=='string'||!Number.isSafeInteger(row[1])||row[1]<0||row[1]>1000000)throw Error('invalid stock row');
      if(pantryKeys.has(row[0]))next.set(row[0],String(row[1]/10));
    }
    stockInputs.clear();for(const [key,value] of next)stockInputs.set(key,value);
    committedStock=new Map([...next].map(([key,value])=>[key,parseStock(value).value]));
    stockBaseline=raw;stockReadable=true;stockDirty=false;stockConflict=false;
    renderPantryFinder();
    return true;
  }catch(_){stockReadable=false;committedStock.clear();renderPantryFinder();pantryMessage('保存済み食品庫を読み込めません。保存は行わず、ブラウザの保存設定を確認してください。');return false}
}
function markPantryDirty(){
  if(!pantryPanel)return;
  stockDirty=true;invalidateCook('未保存の変更があります。食品庫を保存してから再度確認してください。');pantryMessage('未保存の変更があります。「食品庫に保存」で確定してください。');
  renderPantry();
}
function savePantry(){
  invalidateCook('食品庫の保存操作が行われました。減算する場合は再度確認してください。');
  if(!stockReadable){pantryMessage('保存済み食品庫を読み込めていないため保存できません。');return}
  const entries=[];
  for(const [key,raw] of stockInputs){
    const parsed=parseStock(raw);
    if(parsed.state!=='valid'||!pantryKeys.has(key)){pantryMessage('入力値を確認してから保存してください。');return}
    entries.push([key,parsed.value]);
  }
  try{
    if(localStorage.getItem(STOCK_KEY)!==stockBaseline){flagStockConflict();return}
    const raw=JSON.stringify(entries);
    localStorage.setItem(STOCK_KEY,raw);
    if(localStorage.getItem(STOCK_KEY)!==raw)throw Error('write failed');
    stockBaseline=raw;stockDirty=false;committedStock=new Map(entries);renderPantryFinder();pantryMessage('食品庫を保存しました。');
  }catch(_){pantryMessage('食品庫を保存できませんでした。入力内容はこの画面に残っています。')}
}
function renderPantry(){
  if(!pantryList)return;
  pantryList.replaceChildren();
  for(const [key,raw] of stockInputs){
    const material=pantryKeys.get(key);if(!material)continue;
    const li=document.createElement('li'),label=document.createElement('span'),edit=document.createElement('button'),remove=document.createElement('button');
    const parsed=parseStock(raw);
    label.textContent=material.label+' '+(parsed.state==='valid'?(material.prefix?material.unit+raw:raw+material.unit):'入力要確認')+'（'+material.kind+'）';
    edit.type=remove.type='button';edit.textContent='編集';remove.textContent='削除';
    edit.setAttribute('aria-label',material.label+' '+material.unit+'の編集');
    remove.setAttribute('aria-label',material.label+' '+material.unit+'の削除');
    edit.addEventListener('click',()=>{if(pantryMaterial&&pantryAmount){pantryMaterial.value=key;pantryAmount.value=raw;pantryAmount.focus()}});
    remove.addEventListener('click',()=>{stockInputs.delete(key);markPantryDirty();renderShopping()});
    li.append(label,edit,remove);pantryList.appendChild(li);
  }
  if(!pantryList.children.length){const li=document.createElement('li');li.textContent='登録された食材はありません。';pantryList.appendChild(li)}
}
function parseStock(raw){
  if(raw==='')return {state:'blank'};
  if(!/^\d{1,6}(?:\.\d)?$/.test(raw))return {state:'invalid'};
  const value=Math.round(Number(raw)*10);
  return Number.isSafeInteger(value)&&value>=0&&value<=1000000?{state:'valid',value}:{state:'invalid'};
}
function applyShortageFilter(advanceFrom=null){
  if(!shoppingList)return;
  const rows=[...shoppingList.children];
  const available=rows.filter(row=>!(shortageOnly?.checked&&row.dataset.stockState==='enough'));
  const visible=available.filter(row=>!(unreviewedOnly?.checked&&row.querySelector('[data-shopping-review]')?.checked));
  const show=new Set(visible);
  for(const row of rows)row.hidden=!show.has(row);
  if(stockEmpty)stockEmpty.hidden=!(shortageOnly?.checked&&rows.length>0&&available.length===0);
  if(unreviewedOnly)unreviewedOnly.disabled=rows.length===0;
  if(reviewEmpty){
    const shown=Boolean(unreviewedOnly.checked&&available.length&&!visible.length);
    reviewEmpty.hidden=!shown;reviewEmpty.style.display=shown?'':'none';
  }
  // Clicking/tapping the review box hides its row in this view. Keep the
  // keyboard and assistive-technology focus in the list rather than the body.
  if(advanceFrom?.hidden&&unreviewedOnly?.checked){
    const i=rows.indexOf(advanceFrom),next=rows.slice(i+1).find(r=>show.has(r))||[...rows.slice(0,i)].reverse().find(r=>show.has(r));
    (next?.querySelector('[data-shopping-review]:not([disabled])')||unreviewedOnly).focus();
  }
  updateShoppingProgress();
}
shortageOnly?.addEventListener('change',applyShortageFilter);
shoppingPanel?.querySelector('[data-shopping-stock-clear]')?.addEventListener('click',()=>{
  // Clear only currently displayed material keys, not the entire pantry.
  for(const row of shoppingList?.children||[])if(row.dataset.stockKey)stockInputs.delete(row.dataset.stockKey);
  markPantryDirty();renderShopping()
});
function parseShoppingQuantity(raw){
  // Exact decimal tenths or half units; refuse vague quantities and unlike units.
  let match=/^(\d+(?:\.\d)?|1\/2)(g|ml|個|本|玉|枚|パック|食|袋)$/.exec(raw);
  if(match){
    const value=match[1]==='1/2'?5:Math.round(Number(match[1])*10);
    if(Number.isSafeInteger(value)&&value>0&&value<=1000000)return {value,unit:match[2],prefix:false};
  }
  match=/^(小さじ|大さじ)(\d+(?:\.\d)?)$/.exec(raw);
  if(match){
    const value=Math.round(Number(match[2])*10);
    if(Number.isSafeInteger(value)&&value>0&&value<=1000000)return {value,unit:match[1],prefix:true};
  }
  return null;
}
function evaluatePantryRecipe(row,n){
  let materials;
  try{materials=JSON.parse(row.dataset.shoppingMaterials)}catch(_){return null}
  if(!Array.isArray(materials)||materials.length===0)return null;
  const combined=new Map(),unknown=[];
  for(const item of materials){
    if(!Array.isArray(item)||item.length!==3||item.some(v=>typeof v!=='string'))return null;
    const [label,quantity,kind]=item,parsed=parseShoppingQuantity(quantity);
    if(!parsed){unknown.push(label+' '+quantity+'（分量要確認）');continue}
    const key=JSON.stringify([label,parsed.unit,kind,parsed.prefix]);
    if(!combined.has(key))combined.set(key,{label,kind,unit:parsed.unit,prefix:parsed.prefix,value:0});
    combined.get(key).value+=parsed.value*n;
  }
  const missing=[];let enough=0;
  const fmt=pantryAmountText;
  for(const [key,item] of combined){
    if(!committedStock.has(key)){
      unknown.push(item.label+' '+fmt(item.value,item)+'（在庫未登録）');continue;
    }
    const deficit=Math.max(0,item.value-committedStock.get(key));
    if(deficit>0)missing.push(item.label+' '+fmt(deficit,item));else enough++;
  }
  return {id:row.dataset.savedRecipe,title:row.querySelector('b')?.textContent||row.dataset.savedRecipe,enough,missing,unknown,combined,total:enough+missing.length+unknown.length};
}
function pantryAmountText(value,item){return item.prefix?item.unit+String(value/10):String(value/10)+item.unit}
function syncPantryFinderStock(){
  if(!finderFocus)return '';
  finderFocus.disabled=!stockReadable;
  if(!stockReadable)return '';
  const choices=[...committedStock.entries()].filter(([k,v])=>v>0&&pantryKeys.has(k))
    .map(([key,value])=>({key,value,item:pantryKeys.get(key)}))
    .sort((a,b)=>a.item.label.localeCompare(b.item.label,'ja')||a.key.localeCompare(b.key));
  finderFocus.disabled=choices.length===0;
  const current=finderFocus.value;
  const labels=choices.map(({key,value,item})=>[key,item.label+' '+pantryAmountText(value,item)+'（'+item.kind+'）']);
  const unchanged=finderFocus.options.length===labels.length+1&&labels.every(([k,l],i)=>finderFocus.options[i+1].value===k&&finderFocus.options[i+1].textContent===l);
  if(!unchanged){
    const options=document.createDocumentFragment();
    const first=document.createElement('option');first.value='';first.textContent='指定しない';options.appendChild(first);
    for(const [key,label] of labels){
      const o=document.createElement('option');o.value=key;o.textContent=label;options.appendChild(o);
    }
    finderFocus.replaceChildren(options);
    if(labels.some(([k])=>k===current))finderFocus.value=current;
  }
  return choices.some(x=>x.key===finderFocus.value)?finderFocus.value:'';
}
function renderPantryFinder(){
  if(!finderPanel||!finderServings||!finderMode||!finderResults||!finderStatus)return;
  finderPanel.hidden=false;if(finderJump)finderJump.hidden=false;finderResults.replaceChildren();
  const focusKey=syncPantryFinderStock();
  if(!stockReadable){finderStatus.textContent='食品庫を確認できないため判定できません。保存済みを読み直してください。';return}
  if(committedStock.size===0){finderStatus.textContent='まず食品庫に食材を登録して保存してください。';return}
  const n=Number(finderServings.value),mode=finderMode.value;
  if(!Number.isInteger(n)||n<1||n>6||!['ready','near','any'].includes(mode))return;
  const all=shoppingRows.map(row=>evaluatePantryRecipe(row,n)).filter(Boolean);
  const gap=p=>p.missing.length+p.unknown.length;
  const chosen=focusKey?committedStock.get(focusKey):0;
  const amount=p=>p.combined.get(focusKey)?.value??0;
  const left=p=>Math.max(0,chosen-amount(p));
  const candidates=all.filter(p=>p.enough>0&&(!focusKey||amount(p)>0)&&(mode==='any'||(mode==='ready'?gap(p)===0:gap(p)>=1&&gap(p)<=2)));
  candidates.sort((a,b)=>gap(a)-gap(b)||a.unknown.length-b.unknown.length||(focusKey?Number(amount(a)>chosen)-Number(amount(b)>chosen)||left(a)-left(b):0)||b.enough-a.enough||a.id.localeCompare(b.id));
  const keptSet=finderAction?new Set(saved):null;
  const label=focusKey?pantryKeys.get(focusKey).label:'';
  finderStatus.textContent=candidates.length+' / '+all.length+'料理（'+n+'人前'+(label?'・'+label:'')+'）'+(candidates.length?'':'。条件を変更するか食品庫を更新してください。');
  for(const p of candidates){
    if(!valid(p.id))continue;
    const li=document.createElement('li'),head=document.createElement('div'),title=document.createElement('b'),state=document.createElement('span'),link=document.createElement('a');
    title.textContent=p.title;state.textContent=gap(p)===0?'全登録材料が足りる':'不足 '+p.missing.length+'項目・要確認 '+p.unknown.length+'項目';
    state.className='recipe-pantry-finder-state';if(gap(p)===0)state.dataset.ready='true';
    link.href='../#recipe-'+p.id;link.textContent='材料・作り方を見る →';head.append(title,state);li.appendChild(head);
    if(focusKey){
      const item=p.combined.get(focusKey),note=document.createElement('p');
      const required=item.value;
      note.className='recipe-pantry-use-up';
      if(required===chosen){note.dataset.pantryFinishes='true';note.textContent=item.label+' '+pantryAmountText(required,item)+'を使い切る目安';}
      else if(required<chosen){note.textContent=item.label+'：'+pantryAmountText(required,item)+'使い、'+pantryAmountText(chosen-required,item)+'残る目安';}
      else{note.textContent=item.label+'：必要 '+pantryAmountText(required,item)+'、あと '+pantryAmountText(required-chosen,item)+'必要';}
      li.appendChild(note);
    }
    if(p.missing.length){const small=document.createElement('small');small.textContent='買い足す：'+p.missing.join('、');li.appendChild(small)}
    if(p.unknown.length){const small=document.createElement('small');small.textContent='確認する：'+p.unknown.join('、');li.appendChild(small)}
    li.appendChild(link);
    if(weekPanel&&finderAction&&weekCatalog.has(p.id)){
      const action=document.createElement('button');
      action.type='button';
      action.className='pantry-finder-plan';
      action.dataset.pantryPlan=p.id;
      const previous=keptSet.has(p.id);
      action.dataset.recipeKept=String(previous);
      action.textContent=previous?'献立の曜日を選ぶ':'作るリストに保存';
      action.setAttribute('aria-label',previous?p.title+'の献立の曜日を選ぶ':p.title+'を届いたら作るリストに保存');
      action.addEventListener('click',()=>{
        const row=weekCatalog.get(p.id),fresh=read();
        if(!row)return;
        if(previous){
          if(!fresh.includes(p.id)){saved=fresh;render();renderPantryFinder();tellFinder('別の画面で保存から外れました。料理をもう一度保存してください。');return}
          tellFinder('');
          prepareWeekRecipe(row,n);
          return;
        }
        if(!fresh.includes(p.id)&&!saveFromPantry(p.id,fresh)){tellFinder('料理を保存できませんでした。ブラウザの保存設定をご確認ください。');return}
        saved=read();render();renderPantryFinder();
        tellFinder('「'+p.title+'」を保存しました。献立にする場合は曜日を選んでください。');
        finderResults.querySelector('[data-pantry-plan="'+p.id+'"]')?.focus();
      });
      li.appendChild(action);
    }
    if(cookPanel){
      const button=document.createElement('button');button.type='button';button.textContent='作った！ 在庫更新';
      button.addEventListener('click',()=>{const row=shoppingRows.find(r=>r.dataset.savedRecipe===p.id);if(row)previewCook(row,n)});
      li.appendChild(button);
    }
    finderResults.appendChild(li);
  }
}
finderServings?.addEventListener('change',()=>{invalidateCook('人数が変更されました。再度確認してください。');renderPantryFinder()});
finderMode?.addEventListener('change',()=>{invalidateCook('検索条件が変更されました。再度確認してください。');renderPantryFinder()});
finderFocus?.addEventListener('change',()=>{invalidateCook('見る食材が変更されました。再度確認してください。');renderPantryFinder()});
function initPantry(){
  if(!pantryPanel||!pantryMaterial||!pantryAmount)return;
  for(const row of shoppingRows){
    let materials;try{materials=JSON.parse(row.dataset.shoppingMaterials)}catch(_){continue}
    if(!Array.isArray(materials))continue;
    for(const item of materials){
      if(!Array.isArray(item)||item.length!==3||item.some(v=>typeof v!=='string'))continue;
      const [label,quantity,kind]=item,parsed=parseShoppingQuantity(quantity);
      if(!parsed)continue;
      const key=JSON.stringify([label,parsed.unit,kind,parsed.prefix]);
      pantryKeys.set(key,{label,unit:parsed.unit,kind,prefix:parsed.prefix});
    }
  }
  for(const [key,material] of [...pantryKeys].sort((a,b)=>a[1].label.localeCompare(b[1].label,'ja'))){
    const option=document.createElement('option');option.value=key;option.textContent=material.label+'（'+material.unit+'・'+material.kind+'）';pantryMaterial.appendChild(option);
  }
  pantryPanel.hidden=false;
  if(readPantry())pantryMessage('保存済みの食品庫を読み込みました。');
  renderPantry();
  pantryPanel.querySelector('[data-pantry-add]')?.addEventListener('click',()=>{
    const key=pantryMaterial.value,raw=pantryAmount.value,parsed=parseStock(raw);
    if(!pantryKeys.has(key)||parsed.state!=='valid'){pantryMessage('食材を選び、0以上100000以下、小数第1位までの量を入力してください。');return}
    stockInputs.set(key,String(parsed.value/10));pantryAmount.value='';markPantryDirty();renderShopping();
  });
  pantryPanel.querySelector('[data-pantry-save]')?.addEventListener('click',savePantry);
  pantryPanel.querySelector('[data-pantry-reload]')?.addEventListener('click',()=>{
    if(readPantry()){pantryMessage('保存済みの食品庫を読み直しました。未保存の変更は破棄しました。');renderPantry();renderShopping()}
  });
}
function renderShopping(){
  if(!shoppingPanel||!shoppingList||!shoppingStatus)return;
  const visible=shoppingRows.filter(row=>!row.hidden);
  const fromWeek=shoppingMode?.value==='week', range=fromWeek?shoppingRange():null;
  const invalidRange=fromWeek&&!range;
  if(shoppingDays)shoppingDays.hidden=!fromWeek;
  const rangeLabel=range?.label||'';
  [shoppingStart,shoppingEnd].forEach(input=>input?.setAttribute('aria-invalid',String(invalidRange)));
  shoppingPanel.hidden=visible.length===0&&!week.some(Boolean);
  const selections=fromWeek?week.flatMap((slot,day)=>slot&&range&&day>=range.start&&day<=range.end?[[weekCatalog.get(slot[0]),slot[1],day]]:[]):visible
    .filter(row=>row.querySelector('[data-shopping-include]')?.checked)
    .map(row=>[row,Number(row.querySelector('[data-shopping-servings]')?.value)]);
  shoppingList.replaceChildren();
  const stockResults=[];
  const combined=new Map(),vague=[];
  let chosen=0,skipped=0;
  for(const [row,n,day] of selections){
    if(!row){skipped++;continue}
    if(!Number.isInteger(n)||n<1||n>6)continue;
    chosen++;
    let materials;
    try{materials=JSON.parse(row.dataset.shoppingMaterials)}catch(_){skipped++;continue}
    if(!Array.isArray(materials)){skipped++;continue}
    const title=row.querySelector('b')?.textContent||row.dataset.savedRecipe;
    const origin=(Number.isInteger(day)?weekDays[day]+'曜・':'')+title+'（'+n+'人前）';
    const originKey=Number.isInteger(day)?'day-'+day:row.dataset.savedRecipe;
    for(const [ingredientPosition,item] of materials.entries()){
      if(!Array.isArray(item)||item.length!==3||item.some(v=>typeof v!=='string')){skipped++;continue}
      const [label,quantity,kind]=item;
      const parsed=parseShoppingQuantity(quantity);
      if(!parsed){vague.push({label,quantity,kind,detail:origin+'・分量は作り方で確認',
        reviewKey:JSON.stringify(['estimate',originKey,ingredientPosition,label,kind]),reviewSource:[row.dataset.savedRecipe,origin]});continue}
      // Preserve acquisition type as well as the explicit food and unit.
      const key=JSON.stringify([label,parsed.unit,kind,parsed.prefix]);
      if(!combined.has(key))combined.set(key,{label,kind,unit:parsed.unit,prefix:parsed.prefix,value:0,origins:new Map()});
      const group=combined.get(key), amount=parsed.value*n;
      group.value+=amount;
      if(!group.origins.has(originKey))group.origins.set(originKey,{label:origin,value:0,recipe:row.dataset.savedRecipe});
      group.origins.get(originKey).value+=amount;
    }
  }
  const refreshMemo=()=>{
    if(!shoppingMemo||!memoField||!memoCopy)return;
    shoppingMemo.hidden=chosen===0&&!skipped;
    if(stockConflict){
      memoField.value='';memoCopy.disabled=true;
      if(memoFeedback)memoFeedback.textContent='買い足しメモを一時停止しました。「保存済みを読み直す」で更新してください。';
      return;
    }
    if(memoFeedback?.textContent.startsWith('買い足しメモを一時停止'))memoFeedback.textContent='';
    const buy=[],check=[],unmeasured=[];
    for(const item of combined.values()){
      const stock=parseStock(stockInputs.get(JSON.stringify([item.label,item.unit,item.kind,item.prefix]))||'');
      const format=n=>item.prefix?item.unit+(n/10):(n/10)+item.unit;
      if(stock.state!=='valid'){
        check.push('・'+item.label+'／必要 '+format(item.value)+'（'+item.kind+'）');
        continue;
      }
      const missing=item.value-stock.value;
      if(missing>0)buy.push('・'+item.label+' '+format(missing)+'（'+item.kind+'）');
    }
    for(const v of vague)unmeasured.push('・'+v.label+' '+v.quantity+'（'+v.kind+'｜'+v.detail+'）');
    const parts=[fromWeek?rangeLabel+'の献立｜買い足しメモ':'選んだ料理｜買い足しメモ'];
    if(buy.length)parts.push('【買い足す量】\n'+buy.join('\n'));
    if(check.length)parts.push('【手持ち量を要確認】\n'+check.join('\n'));
    if(unmeasured.length)parts.push('【分量を要確認】\n'+unmeasured.join('\n'));
    if(skipped)parts.push('一部の材料データを読み込めませんでした。作り方で確認してください。');
    if(chosen&&!buy.length&&!check.length&&!unmeasured.length&&!skipped)parts.push('入力した手持ち量で足ります。');
    const value=chosen||skipped?parts.join('\n\n'):'';
    if(memoField.value!==value){memoField.value=value;if(memoFeedback)memoFeedback.textContent='';}
    memoCopy.disabled=!value;
  };
  const append=(label,quantity,kind,detail,stock=null,unmeasured=null)=>{
    const li=document.createElement('li'),wrap=document.createElement('label'),check=document.createElement('input'),body=document.createElement('span'),meta=document.createElement('small');
    const reviewKey=(fromWeek?'w:':'s:')+(stock?'measured:'+stock.key:unmeasured.reviewKey);
    const needSignature=stock?JSON.stringify([stock.value,[...stock.origins.values()]]):JSON.stringify([quantity,unmeasured.reviewSource]);
    const reviewSignature=()=>{
      if(!stock)return needSignature;
      if(stockConflict)return null; // Never carry a stale shortage check into a new shopping decision.
      const onHand=parseStock(stockInputs.get(stock.key)||'');
      return JSON.stringify([needSignature,onHand.state,onHand.value??null]);
    };
    const syncCheck=()=>{
      const signature=reviewSignature();
      if(shoppingReviewed.has(reviewKey)&&shoppingReviewed.get(reviewKey)!==signature)forgetShoppingReview(reviewKey);
      check.checked=signature!==null&&shoppingReviewed.get(reviewKey)===signature;
      check.disabled=signature===null;
    };
    check.setAttribute('data-shopping-review','');
    check.addEventListener('change',()=>{
      const signature=reviewSignature();
      if(check.checked&&signature!==null){
        shoppingReviewed.delete(reviewKey);shoppingReviewed.set(reviewKey,signature);
      }else shoppingReviewed.delete(reviewKey);
      writeShoppingReviews();
      const wasFocused=document.activeElement===check;
      applyShortageFilter(wasFocused?li:null);
    });
    check.type='checkbox';check.setAttribute('aria-label',label+' '+quantity+' '+kind+(detail?' '+detail:'')+'を確認済みにする');
    body.textContent=label+' '+quantity;meta.textContent=kind+(detail?'｜'+detail:'');body.appendChild(meta);
    wrap.append(check,body);li.appendChild(wrap);
    if(stock){
      li.dataset.stockKey=stock.key;
      const format=value=>stock.prefix?stock.unit+String(value/10):String(value/10)+stock.unit;
      const stockLabel=document.createElement('label'),input=document.createElement('input'),result=document.createElement('p');
      stockLabel.className='recipe-stock-input';
      stockLabel.textContent='手持ち量（'+stock.unit+'）';
      input.type='text';input.inputMode='decimal';input.maxLength=8;input.placeholder='未入力';
      input.setAttribute('aria-label',label+' '+kind+'の手持ち量（'+stock.unit+'）');
      input.value=stockInputs.get(stock.key)||'';
      stockLabel.appendChild(input);li.appendChild(stockLabel);
      result.className='recipe-stock-result';result.setAttribute('aria-live','polite');li.appendChild(result);
      const update=()=>{
        const parsed=parseStock(input.value);
        input.setAttribute('aria-invalid',String(parsed.state==='invalid'));
        if(stockConflict){
          li.dataset.stockState='unknown';
          result.textContent='最新の保存済み食品庫を読み直すまで、不足量は表示できません。';
        }else if(parsed.state==='valid'){
          const missing=Math.max(0,stock.value-parsed.value);
          li.dataset.stockState=missing?'short':'enough';
          result.textContent=missing?'買い足す量 '+format(missing):'在庫で足りる（買い足し不要）';
        }else{
          li.dataset.stockState='unknown';
          result.textContent=parsed.state==='invalid'?'手持ち量は0以上100000以下、小数第1位までで入力してください。':'手持ち量未入力・不足量未確認';
        }
      };
      input.addEventListener('input',()=>{
        if(input.value==='')stockInputs.delete(stock.key);else stockInputs.set(stock.key,input.value);
        syncCheck();update();markPantryDirty();refreshMemo();updateShoppingProgress();
        // Do not hide the focused input while the user is typing.
      });
      input.addEventListener('change',applyShortageFilter);
      input.addEventListener('blur',applyShortageFilter);
      stockResults.push(()=>{syncCheck();update()});update();
      const breakdown=document.createElement('details'),summary=document.createElement('summary'),sourceList=document.createElement('dl');
      breakdown.className='recipe-shopping-origins';
      breakdown.setAttribute('data-shopping-origins','');
      summary.textContent='使う'+(fromWeek?'曜日・料理':'料理')+'（'+stock.origins.size+'件）';
      summary.setAttribute('aria-label',label+' '+quantity+' '+kind+'を'+summary.textContent+'見る');
      for(const source of stock.origins.values()){
        const entry=document.createElement('div'),name=document.createElement('dt'),amount=document.createElement('dd');
        entry.setAttribute('data-shopping-origin-row','');
        name.textContent=source.label;amount.textContent=format(source.value);entry.append(name,amount);sourceList.appendChild(entry);
      }
      breakdown.append(summary,sourceList);li.appendChild(breakdown);
    }else{
      li.dataset.stockState='unknown';
    }
    syncCheck();shoppingList.appendChild(li);
  };
  for(const [key,item] of combined){
    const amount=String(item.value/10);
    append(item.label,item.prefix?item.unit+amount:amount+item.unit,item.kind,'',{...item,key});
  }
  for(const item of vague)append(item.label,item.quantity,item.kind,item.detail,null,item);
  refreshShoppingInventory=()=>{stockResults.forEach(update=>update());applyShortageFilter();refreshMemo()};
  applyShortageFilter();refreshMemo();
  const unreadable=skipped?'（一部の材料データを読み込めませんでした）':'';
  const prefix=fromWeek&&rangeLabel!=='1週間'?rangeLabel+'｜':'';
  shoppingBaseStatus=invalidRange?'終了曜日は開始曜日と同じか、その後の曜日を選んでください。'
    :chosen?prefix+chosen+(fromWeek?'日分の夕食':'料理')+'・'+(combined.size+vague.length)+'材料項目'+unreadable
    :(fromWeek?(prefix?'選んだ曜日に集計できる料理がありません。':'献立に集計できる料理がありません。'):'買い物リストに含める料理を選んでください。')+unreadable;
  updateShoppingProgress();
}
for(const row of shoppingRows){
  const choice=row.querySelector('[data-shopping-choice]');
  if(choice){
    choice.hidden=false;
    choice.addEventListener('change',()=>{invalidateCook('料理・人数の条件が変更されました。再度確認してください。');renderShopping()});
    choice.querySelector('[data-cook-preview]')?.addEventListener('click',()=>previewCook(row,Number(choice.querySelector('[data-shopping-servings]')?.value)));
  }
}
function renderSaveButton(b){
  const active=saved.includes(b.dataset.recipeSave);
  b.hidden=false;b.setAttribute('aria-pressed',String(active));
  b.textContent=active?'✓ 届いたら作るリストに保存済み':'＋ 届いたら作る';
}
function render(){
  buttons.forEach(renderSaveButton);
  rows.forEach(row=>{
    row.hidden=!saved.includes(row.dataset.savedRecipe);
    if(!row.hidden&&weekCatalog.has(row.dataset.savedRecipe)&&!row.querySelector('[data-week-schedule]')){
      const action=document.createElement('button');
      action.type='button';action.setAttribute('data-week-schedule','');
      action.textContent='献立に入れる';
      action.setAttribute('aria-label',weekTitle(row.dataset.savedRecipe)+'を献立に入れる');
      action.addEventListener('click',()=>prepareWeekRecipe(row));
      row.firstElementChild.append(action);
    }
  });
  drawWeek();renderShopping();
  const empty=document.querySelector('[data-saved-recipe-empty]');
  if(empty){empty.hidden=rows.some(r=>!r.hidden);empty.textContent=saved.length?'保存した料理は現在のレシピ一覧にありません。':'まだ料理は保存されていません。'}
}
function saveFromPantry(id,current){
  if(!valid(id)||current.includes(id)||current.length>=1000)return false;
  if(!write([...current,id]))return false;
  invalidateCook('保存料理が変更されました。再度確認してください。');
  status('届いたら作るリストに追加しました。');
  window.foodCostTrack?.('recipe_save_toggle',{recipe_id:id,saved:1});
  return true;
}
weekPanel?.querySelector('[data-meal-budget]')?.addEventListener('food-cost:budget-week-draft',event=>{
  const {id,servings}=event.detail||{},row=weekCatalog.get(id);
  if(!row||!valid(id)||!Number.isInteger(servings)||servings<1||servings>6||!refreshWeek())return;
  const current=read();
  if(!current.includes(id)&&!saveFromPantry(id,current))return;
  saved=read();if(!saved.includes(id))return;
  render();if(finderAction)renderPantryFinder();
  if(prepareWeekRecipe(row,servings))event.preventDefault();
});
function toggle(id,remove=false){
  if(!valid(id))return;
  invalidateCook('保存料理が変更されました。再度確認してください。');
  const current=read(),exists=current.includes(id);
  const next=(remove||exists)?current.filter(x=>x!==id):[...current,id];
  if(next.length>1000){status('保存できる料理は1000件までです。');return}
  if(!write(next)){status('保存できませんでした。ブラウザの保存設定をご確認ください。');return}
  saved=next;render();if(finderAction)renderPantryFinder();
  const active=next.includes(id);
  status(active?'届いたら作るリストに追加しました。':'リストから削除しました。');
  window.foodCostTrack?.('recipe_save_toggle',{recipe_id:id,saved:active?1:0});
}
const bindRecipeSave=b=>b.addEventListener('click',()=>toggle(b.dataset.recipeSave));
buttons.forEach(bindRecipeSave);
document.querySelectorAll('[data-recipe-remove]').forEach(b=>b.addEventListener('click',()=>toggle(b.dataset.recipeRemove,true)));
window.addEventListener('storage',e=>{
  if(weekMemo&&(e.key===WEEK_KEY||e.key===null))drawWeekMemo();
  if(weekPanel&&(e.key===WEEK_KEY||e.key===null)&&refreshWeek()){
    drawWeek();if(shoppingMode?.value==='week')renderShopping();
    if(weekDraft)weekDraftMessage();else weekMessage('別の画面で保存した献立を反映しました。');
  }
  if(e.key===KEY||e.key===null){invalidateCook('保存料理が変更されました。再度確認してください。');saved=read();render();if(finderAction){renderPantryFinder();tellFinder('別の画面の保存リストの変更を反映しました。')}}
  if(pantryPanel&&(e.key===STOCK_KEY||e.key===null)){
    if(stockDirty){flagStockConflict();}
    else if(readPantry()){renderPantry();renderShopping();pantryMessage('食品庫を更新しました。')}
  }
});
// Main shelves load detailed cards when needed; the linked collection is complete without JS.
const shelf=document.querySelector('#pantry-recipes');
const filters=shelf?.querySelector('[data-recipe-filters]');
const cards=filters?[...shelf.querySelectorAll('[data-recipe]')]:[];
const library=shelf?.querySelector('details.recipe-library');
const query=filters?.querySelector('[data-recipe-query]');
const category=filters?.querySelector('[data-recipe-category]');
const time=filters?.querySelector('[data-recipe-time]');
const season=filters?.querySelector('[data-recipe-season-filter]');
const discount=filters?.querySelector('[data-recipe-discount-only]');
const nutrition=filters?.querySelector('[data-recipe-nutrition]');
const count=filters?.querySelector('[data-recipe-count]');
const noResults=shelf?.querySelector('[data-recipe-no-results]');
const collectionSource=shelf?.dataset.recipeCollection;
const collectionGrid=library?.querySelector('[data-collection-grid]');
const collectionStatus=shelf?.querySelector('[data-recipe-load-status]');
const totalCards=Number(shelf?.dataset.recipeTotal)||cards.length;
const searchSource=shelf?.dataset.recipeSearch;
const revision=shelf?.dataset.recipeRevision;
const normalize=value=>String(value||'').normalize('NFKC').toLowerCase().trim();
const seasons=new Set(['spring','summer','autumn','winter']);
const nutrientKeys=['energy','protein','fiber','salt'];
const decimal=/^\d+(?:\.\d+)?$/;
const nutrientValue=(value)=>typeof value==='string'&&decimal.test(value)&&Number.isFinite(Number(value))?Number(value):null;
const readCard=card=>({
  id:card.dataset.recipe,keywords:normalize(card.dataset.recipeKeywords),
  categories:(card.dataset.recipeCategories||'').split(' '),minutes:Number(card.dataset.recipeMinutes)||0,
  deals:Number(card.dataset.recipeDeals)||0,
  season:seasons.has(card.dataset.recipeSeason)?card.dataset.recipeSeason:'',
  nutrients:Object.fromEntries(nutrientKeys.map(key=>[key,nutrientValue(card.getAttribute('data-recipe-nutrient-'+key))]))
});
const featured=cards.map(node=>({node,get meta(){return readCard(node);}}));
const featuredIds=new Set(featured.map(entry=>entry.meta.id));
let fullEntries=null,indexFetch=null,fullFetch=null,sequence=0;
const stored=new Map(),loading=new Map(),bucketLoading=new Map();
let filtering=false,previousLibraryOpen=false;
const announceCollection=message=>{if(collectionStatus)collectionStatus.textContent=message;};
function collectionFailed(){
  announceCollection('料理一覧を読み込めませんでした。「レシピ一覧を別ページで見る」からご覧ください。');
  if(count)count.textContent='検索結果を表示できませんでした';
  if(noResults)noResults.hidden=true;
}
function sameOrigin(path,base=document.baseURI){
  const url=new URL(path,base);
  if(url.origin!==location.origin)throw Error('unexpected collection origin');
  return url;
}
async function receive(path){
  const response=await fetch(path,{credentials:'same-origin',redirect:'error'});
  if(!response.ok)throw Error('collection unavailable');
  return response;
}
function usableId(id){return valid(id)&&!featuredIds.has(id);}
function requestIndex(){
  if(!indexFetch)indexFetch=(async()=>{
    if(!searchSource)throw Error('no compact index');
    const base=sameOrigin(searchSource);
    const o=await (await receive(sameOrigin('index.json',base))).json();
    if(o?.v!==1||o.revision!==revision||!Array.isArray(o.rows)||o.rows.length!==totalCards-cards.length)throw Error('stale recipe index');
    const ids=new Set();
    const seasonIndex=o.seasons??{};
    if(!seasonIndex||typeof seasonIndex!=='object'||Array.isArray(seasonIndex)||Object.values(seasonIndex).some(v=>!seasons.has(v)))throw Error('invalid optional season index');
    const rows=o.rows.map(row=>{
      if(!Array.isArray(row)||row.length!==6)throw Error('invalid recipe index row');
      const [id,keywords,categories,minutes,deals,nutrients]=row;
      if(!usableId(id)||ids.has(id)||typeof keywords!=='string'||typeof categories!=='string'||
         !Number.isSafeInteger(minutes)||minutes<0||!Number.isSafeInteger(deals)||deals<0||
         !nutrients||typeof nutrients!=='object'||Array.isArray(nutrients)||
         Object.entries(nutrients).some(([k,v])=>!nutrientKeys.includes(k)||nutrientValue(v)===null))throw Error('invalid recipe index values');
      ids.add(id);
      return {id,keywords:normalize(keywords),categories:categories.split(' '),minutes,deals,
        season:Object.hasOwn(seasonIndex,id)?seasonIndex[id]:'',
        nutrients:Object.fromEntries(nutrientKeys.map(key=>[key,nutrientValue(nutrients[key])]))};
    });
    if(Object.keys(seasonIndex).some(id=>!ids.has(id)))throw Error('unknown seasonal card');
    const buckets=new Map();
    if(o.buckets!==undefined){
      if(!o.buckets||typeof o.buckets!=='object'||Array.isArray(o.buckets)||
         Object.keys(o.buckets).length>12)throw Error('invalid category pack index');
      for(const [key,count] of Object.entries(o.buckets)){
        if(!valid(key)||!Number.isSafeInteger(count)||count<=8||rows.filter(row=>row.categories.includes(key)).length!==count)
          throw Error('stale category pack index');
        buckets.set(key,count);
      }
    }
    return {rows,buckets};
  })().catch(error=>{indexFetch=null;throw error;});
  return indexFetch;
}
function requestCollection(){
  if(fullEntries)return Promise.resolve(fullEntries);
  if(!fullFetch)fullFetch=(async()=>{
    const source=sameOrigin(collectionSource);
    const doc=new DOMParser().parseFromString(await (await receive(source)).text(),'text/html');
    const sourceShelf=doc.querySelector('#pantry-recipes');
    if(sourceShelf?.dataset.recipeRevision!==revision||Number(sourceShelf?.dataset.recipeTotal)!==totalCards)
      throw Error('stale collection');
    const extra=[...sourceShelf.querySelectorAll('details.recipe-library [data-collection-grid] > article[data-recipe]')];
    if(extra.length!==totalCards-cards.length)throw Error('incomplete collection');
    const ids=new Set();
    const entries=extra.map(card=>{
      const meta=readCard(card);
      if(!usableId(meta.id)||card.id!=='recipe-'+meta.id||ids.has(meta.id))throw Error('invalid recipe identity');
      ids.add(meta.id);return {meta,source:card};
    });
    fullEntries=entries;return entries;
  })().finally(()=>{fullFetch=null;});
  return fullFetch;
}
function parseRecipeCard(html,meta){
  // Parse only matching cards in an inert template. Attach only after validation.
  const tpl=document.createElement('template');tpl.innerHTML=html;
  const source=tpl.content.firstElementChild;
  if(tpl.content.children.length!==1||!source.matches('article.recipe-card')||source.id!=='recipe-'+meta.id||
     JSON.stringify(readCard(source))!==JSON.stringify(meta))throw Error('recipe metadata differs');
  return source;
}
function requestCategoryPack(key,ordered){
  if(!bucketLoading.has(key)){
    const job=(async()=>{
      const path=sameOrigin('bucket-'+key+'.json',sameOrigin(searchSource));
      const data=await (await receive(path)).json();
      const expected=ordered.filter(row=>row.categories.includes(key));
      if(data?.v!==1||data.revision!==revision||data.category!==key||
         !Array.isArray(data.cards)||data.cards.length!==expected.length)throw Error('stale category pack');
      return new Map(data.cards.map((row,i)=>{
        if(!Array.isArray(row)||row.length!==2||row[0]!==expected[i].id||typeof row[1]!=='string')
          throw Error('invalid category pack membership');
        return row;
      }));
    })().catch(error=>{bucketLoading.delete(key);throw error;});
    bucketLoading.set(key,job);
  }
  return bucketLoading.get(key);
}
function suitableCategoryPack(missing,ordered,buckets){
  let best;
  for(const [key,n] of buckets){
    const other=missing.filter(meta=>!meta.categories.includes(key));
    // Avoid downloading most of the catalogue or launching many extra requests.
    if(other.length>4||n>missing.length*2||n>ordered.length*.5)continue;
    const cost=n+2*other.length;
    if(!best||cost<best.cost)best={key,cost};
  }
  return best?.key;
}
function requestCard(meta){
  if(stored.has(meta.id))return Promise.resolve(null);
  if(!loading.has(meta.id)){
    const job=(async()=>{
      const path=sameOrigin(meta.id+'.json',sameOrigin(searchSource));
      const data=await (await receive(path)).json();
      if(data?.v!==1||data.revision!==revision||data.id!==meta.id||typeof data.card!=='string')
        throw Error('stale recipe card');
      return parseRecipeCard(data.card,meta);
    })().finally(()=>loading.delete(meta.id));
    loading.set(meta.id,job);
  }
  return loading.get(meta.id);
}
// Preserve previously attached servings/disclosure state and reconcile in canonical order.
function attachRecipes(entries,ordered){
  const staged=[];
  for(const {meta,source} of entries){
    if(stored.has(meta.id))continue;
    if(!source||source.querySelector('script,iframe,object,embed,link,style,form'))throw Error('invalid recipe details');
    const node=document.importNode(source,true);
    const base=sameOrigin(collectionSource);
    for(const el of [node,...node.querySelectorAll('*')]){
      for(const {name} of el.attributes)if(name.startsWith('on')||name==='srcset')throw Error('unexpected card attribute');
      for(const attr of ['href','src']){
        const raw=el.getAttribute(attr);if(raw===null)continue;
        const url=new URL(raw,base);
        if(!['https:','http:'].includes(url.protocol))throw Error('invalid recipe link');
        el.setAttribute(attr,url.href);
      }
    }
    staged.push([meta.id,{meta,node}]);
  }
  for(const [id,entry] of staged){
    stored.set(id,entry);
    for(const b of entry.node.querySelectorAll('[data-recipe-save]')){
      buttons.push(b);bindRecipeSave(b);renderSaveButton(b);
    }
    entry.node.querySelectorAll('[data-recipe-servings]').forEach(bindServingPanel);
  }
  let next=null;
  for(let i=ordered.length-1;i>=0;i--){
    const node=stored.get(ordered[i].id)?.node;
    if(!node)continue;
    if(!node.isConnected)collectionGrid.insertBefore(node,next);
    next=node;
  }
}
function matchesNutrition(card,condition){
  if(!condition)return true;
  if(condition==='known')return nutrientKeys.some(key=>card.nutrients[key]!==null);
  const rules={'energy-500':['energy',500,'max'],'protein-20':['protein',20,'min'],'fiber-5':['fiber',5,'min'],'salt-2':['salt',2,'max']};
  if(!Object.prototype.hasOwnProperty.call(rules,condition))return false;
  const [key,limit,direction]=rules[condition],value=card.nutrients[key];
  return value!==null&&(direction==='max'?value<=limit:value>=limit);
}
function showRecipes(match,active){
  let matches=0,libraryMatches=0;
  for(const entry of [...featured,...stored.values()]){
    const visible=match(entry.meta);
    entry.node.hidden=!visible;
    if(visible){matches++;if(library?.contains(entry.node))libraryMatches++;}
  }
  if(library&&active){
    library.hidden=libraryMatches===0;
    library.open=libraryMatches>0;
  }
  if(count)count.textContent=active?`${matches} / ${totalCards}種類`:`全${totalCards}種類`;
  if(noResults)noResults.hidden=!active||matches!==0;
}
async function filterRecipes(){
  if(!filters)return;
  const operation=++sequence;
  const terms=normalize(query.value).split(/[\s、,]+/).filter(Boolean);
  const categoryValue=category.value,timeValue=time.value,hasDiscount=discount.checked,nutritionValue=nutrition?.value,seasonValue=season?.value;
  const active=!!(terms.length||categoryValue||timeValue||hasDiscount||nutritionValue||seasonValue);
  if(active&&!filtering)previousLibraryOpen=!!library?.open;
  if(!active&&library){
    library.hidden=false;
    if(filtering)library.open=previousLibraryOpen;
  }
  filtering=active;
  const match=card=>terms.every(term=>card.keywords.includes(term))
    &&(!categoryValue||card.categories.includes(categoryValue))
    &&(!timeValue||card.minutes>0&&card.minutes<=Number(timeValue))
    &&(!seasonValue||card.season===seasonValue)
    &&(!hasDiscount||card.deals>0)&&matchesNutrition(card,nutritionValue);
  const current=()=>operation===sequence;
  if(!collectionSource||(!active&&!library?.open)){
    library?.removeAttribute('aria-busy');announceCollection('');showRecipes(match,active);return;
  }
  // Hide mismatched previous results immediately, but don't announce a
  // definitive count before the current result cards are ready.
  for(const entry of [...featured,...stored.values()])entry.node.hidden=!match(entry.meta);
  if(noResults)noResults.hidden=true;
  if(active&&count)count.textContent=`全${totalCards}種類から探しています…`;
  announceCollection('料理一覧を読み込んでいます。');
  library.setAttribute('aria-busy','true');
  const all=async()=>{
    const entries=await requestCollection();
    if(current())attachRecipes(entries.filter(entry=>match(entry.meta)),entries.map(entry=>entry.meta));
  };
  try{
    if(active&&!fullEntries){
      try{
        const {rows:ordered,buckets}=await requestIndex();
        if(!current())return;
        const selected=ordered.filter(match);
        const missing=selected.filter(meta=>!stored.has(meta.id));
        const key=missing.length>8?suitableCategoryPack(missing,ordered,buckets):undefined;
        if(missing.length>8&&!key)await all();
        else{
          const pack=key?await requestCategoryPack(key,ordered):null;
          if(!current())return;
          const entries=await Promise.all(missing.map(async meta=>({meta,
            source:pack?.has(meta.id)?parseRecipeCard(pack.get(meta.id),meta):await requestCard(meta)})));
          if(current())attachRecipes(entries,ordered);
        }
      }catch(error){if(!current())return;await all();}
    }else await all();
    if(current()){announceCollection('');showRecipes(match,active);}
  }catch(error){if(current())collectionFailed();}
  finally{if(current())library.removeAttribute('aria-busy');}
}
library?.addEventListener('toggle',()=>{
  if(!filtering&&collectionSource&&library.open&&!library.hasAttribute('aria-busy'))filterRecipes();
});
function clearFilters(){
  if(!filters)return;
  query.value='';category.value='';time.value='';discount.checked=false;if(nutrition)nutrition.value='';if(season)season.value='';
  filterRecipes();
}
if(filters&&query&&category&&time&&discount){
  filters.hidden=false;
  query.addEventListener('input',filterRecipes);
  for(const control of [category,time,discount,nutrition,season].filter(Boolean))control.addEventListener('change',filterRecipes);
  filters.querySelector('[data-recipe-reset]')?.addEventListener('click',clearFilters);
  filterRecipes();
}
// Per-card calculator keeps exact server-side Decimal results. Decode the
// strings and create the table only when someone opens or changes this card.
function unpackServingEstimates(data){
  if(Array.isArray(data)&&data.length===6)return data; // older cached markup
  if(data?.v!==1||!Array.isArray(data.t)||!Array.isArray(data.p)||data.p.length!==6||
     !data.t.every(v=>typeof v==='string'))return null;
  const t=data.t;
  const value=(k,nullable=false)=>{
    if(nullable&&k===null)return null;
    if(!Number.isInteger(k)||k<0||k>=t.length)throw new TypeError('invalid estimate');
    return t[k];
  };
  const rows=(list,size)=>{
    if(!Array.isArray(list))throw new TypeError('invalid estimate rows');
    return list.map(row=>{
      if(!Array.isArray(row)||row.length!==size)throw new TypeError('invalid estimate row');
      return row.map(k=>value(k));
    });
  };
  return data.p.map(p=>{
    if(!Array.isArray(p)||p.length!==4)throw new TypeError('invalid estimate record');
    return {rows:rows(p[0],3),used:value(p[1],true),purchase:value(p[2],true),nutrients:rows(p[3],2)};
  });
}
function bindServingPanel(panel){
  const select=panel.querySelector('[data-serving-count]'),output=panel.querySelector('[data-serving-output]');
  let estimates;
  if(!select||!output)return;
  const append=(parent,tag,value)=>{
    const el=document.createElement(tag);el.textContent=value;parent.appendChild(el);return el;
  };
  const update=()=>{
    if(!panel.isConnected||panel.hidden)return;
    if(estimates===undefined){
      try{estimates=unpackServingEstimates(JSON.parse(panel.dataset.recipeServings));}
      catch(_){estimates=null;}
    }
    if(!estimates){panel.hidden=true;return;}
    const n=Number(select.value);
    if(!Number.isInteger(n)||n<1||n>6)return;
    const data=estimates[n-1];
    if(!data||!Array.isArray(data.rows)||!Array.isArray(data.nutrients))return;
    output.replaceChildren();
    append(output,'h4',n+'人前の材料');
    const list=document.createElement('ul');output.appendChild(list);
    for(const row of data.rows){
      if(!Array.isArray(row)||row.length!==3)continue;
      const li=append(list,'li',row[0]+' '+row[1]);
      append(li,'small',row[2]);
    }
    append(output,'p',data.used!==null&&data.purchase!==null
      ?'掲載食材の使用分 '+data.used+' ／ 購入総額 '+data.purchase
      :'一部の価格が未確認のため合計は表示しません。');
    if(data.nutrients.length){
      append(output,'h4','登録材料の栄養合計参考値（'+n+'人前）');
      const dl=document.createElement('dl');dl.className='recipe-reference-values';output.appendChild(dl);
      for(const row of data.nutrients){
        const div=document.createElement('div');dl.appendChild(div);append(div,'dt',row[0]);append(div,'dd',row[1]);
      }
    }else append(output,'p','登録材料の栄養合計は未確認です。');
  };
  panel.hidden=false;select.addEventListener('change',update);
  panel.addEventListener('toggle',()=>{if(panel.open)update();});
  if(panel.open)update();
}
document.querySelectorAll('[data-recipe-servings]').forEach(bindServingPanel);
// A week-plan link selects the amount on this card once; it does not edit the plan.
const linkedServingHash=location.hash;
const linkedServingValues=new URLSearchParams(location.search).getAll('servings');
let linkedServingApplied=false;
async function reveal(){
  const hash=location.hash.slice(1);
  if(!hash.startsWith('recipe-')||!valid(hash.slice(7)))return;
  let card=document.getElementById(hash);
  if(!card&&collectionSource){
    // Existing deep links enter the full shelf, independent of text filters.
    try{
      const entries=await requestCollection();
      if(location.hash!=='#'+hash||!entries.some(entry=>entry.meta.id===hash.slice(7)))return;
      if(filtering)clearFilters();
      library.hidden=false;library.open=true;
      await filterRecipes();
      if(location.hash!=='#'+hash)return;
      card=document.getElementById(hash);
    }catch(error){if(location.hash==='#'+hash)collectionFailed();return;}
  }
  if(!card?.matches('[data-recipe]'))return;
  if(card.hidden&&filtering)clearFilters();
  const containingLibrary=card.closest('details.recipe-library');
  if(containingLibrary)containingLibrary.open=true;
  const ingredients=card.querySelector('details.recipe-ingredients-panel');
  if(ingredients)ingredients.open=true;
  const method=card.querySelector('details.recipe-method');
  if(method)method.open=true;
  if(!linkedServingApplied&&location.hash===linkedServingHash&&linkedServingValues.length===1&&/^[1-6]$/.test(linkedServingValues[0])){
    const panel=card.querySelector('details[data-recipe-servings]'),select=panel?.querySelector('[data-serving-count]');
    if(select&&!panel.hidden){
      linkedServingApplied=true;
      select.value=linkedServingValues[0];
      panel.open=true;
      select.dispatchEvent(new Event('change'));
    }
  }
  // Deep links may jump thousands of pixels. Do not animate under a pressed pointer.
  card.scrollIntoView?.({block:'start',behavior:'instant'});
}
initPantry();initWeek();render();reveal();window.addEventListener('hashchange',reveal);
})();
