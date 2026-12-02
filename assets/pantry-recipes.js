/* Persist recipe IDs, never offer prices or URLs. */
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
function render(){
  buttons.forEach(b=>{
    const active=saved.includes(b.dataset.recipeSave);
    b.hidden=false;b.setAttribute('aria-pressed',String(active));
    b.textContent=active?'✓ 届いたら作るリストに保存済み':'＋ 届いたら作る';
  });
  rows.forEach(row=>row.hidden=!saved.includes(row.dataset.savedRecipe));
  const empty=document.querySelector('[data-saved-recipe-empty]');
  if(empty){empty.hidden=rows.some(r=>!r.hidden);empty.textContent=saved.length?'保存した料理は現在のレシピ一覧にありません。':'まだ料理は保存されていません。'}
}
function toggle(id,remove=false){
  if(!valid(id))return;
  const current=read(),exists=current.includes(id);
  const next=(remove||exists)?current.filter(x=>x!==id):[...current,id];
  if(next.length>1000){status('保存できる料理は1000件までです。');return}
  if(!write(next)){status('保存できませんでした。ブラウザの保存設定をご確認ください。');return}
  saved=next;render();
  const active=next.includes(id);
  status(active?'届いたら作るリストに追加しました。':'リストから削除しました。');
  window.foodCostTrack?.('recipe_save_toggle',{recipe_id:id,saved:active?1:0});
}
buttons.forEach(b=>b.addEventListener('click',()=>toggle(b.dataset.recipeSave)));
document.querySelectorAll('[data-recipe-remove]').forEach(b=>b.addEventListener('click',()=>toggle(b.dataset.recipeRemove,true)));
window.addEventListener('storage',e=>{if(e.key===KEY||e.key===null){saved=read();render()}});
function reveal(){
  const hash=location.hash.slice(1);
  if(!hash.startsWith('recipe-')||!valid(hash.slice(7)))return;
  const card=document.getElementById(hash);
  if(!card||!card.matches('[data-recipe]'))return;
  const library=card.closest('details.recipe-library');
  if(library)library.open=true;
  const method=card.querySelector('details.recipe-method');
  if(method)method.open=true;
  card.scrollIntoView?.({block:'start'});
}
render();reveal();window.addEventListener('hashchange',reveal);
})();
