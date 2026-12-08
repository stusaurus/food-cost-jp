const test=require('node:test');
const assert=require('node:assert/strict');
const {JSDOM}=require('jsdom');
const {readFileSync}=require('node:fs');
const source=readFileSync('assets/pantry-recipes.js','utf8');
const KEY='food_cost_recipes_v1';
const page=(html,hash='')=>new JSDOM(html,{url:'https://stusaurus.github.io/food-cost-jp/'+hash,runScripts:'outside-only'});
const markup='<button hidden data-recipe-save="rice-egg"></button><p data-recipe-status></p>';
test('save and reload only recipe identity, then remove',()=>{
  const dom=page(markup),w=dom.window;
  w.eval(source);const button=w.document.querySelector('button');assert.equal(button.hidden,false);
  button.click();assert.deepEqual(JSON.parse(w.localStorage.getItem(KEY)),['rice-egg']);assert.equal(button.getAttribute('aria-pressed'),'true');
  const next=page(markup);next.window.localStorage.setItem(KEY,w.localStorage.getItem(KEY));next.window.eval(source);
  assert.equal(next.window.document.querySelector('button').getAttribute('aria-pressed'),'true');
  next.window.document.querySelector('button').click();assert.deepEqual(JSON.parse(next.window.localStorage.getItem(KEY)),[]);
  dom.window.close();next.window.close();
});
test('saved list and deep link reveal cooking steps',()=>{
  const dom=page('<p data-saved-recipe-empty></p><li hidden data-saved-recipe="rice-egg"><button data-recipe-remove="rice-egg"></button></li><li hidden data-saved-recipe="other"></li><details class="recipe-library"><article id="recipe-rice-egg" data-recipe="rice-egg"><details class="recipe-ingredients-panel"></details><details class="recipe-method"></details></article></details>','#recipe-rice-egg');
  const w=dom.window;w.localStorage.setItem(KEY,JSON.stringify(['rice-egg','rice-egg','<bad>']));w.eval(source);
  assert.equal(w.document.querySelector('[data-saved-recipe="rice-egg"]').hidden,false);
  assert.equal(w.document.querySelector('[data-saved-recipe="other"]').hidden,true);
  assert.equal(w.document.querySelector('.recipe-library').open,true);assert.equal(w.document.querySelector('.recipe-method').open,true);assert.equal(w.document.querySelector('.recipe-ingredients-panel').open,true);
  w.document.querySelector('button').click();assert.equal(w.document.querySelector('[data-saved-recipe="rice-egg"]').hidden,true);
  assert.equal(w.document.querySelector('[data-saved-recipe-empty]').hidden,false);dom.window.close();
});
test('storage failure never reports successful save',()=>{
  const dom=page(markup),w=dom.window;Object.defineProperty(w.Storage.prototype,'setItem',{value(){throw Error('disabled')}});
  w.eval(source);w.document.querySelector('button').click();
  assert.equal(w.document.querySelector('button').getAttribute('aria-pressed'),'false');
  assert.match(w.document.querySelector('[data-recipe-status]').textContent,/保存できません/);dom.window.close();
});

const finderMarkup='<section id="pantry-recipes"><div data-recipe-filters hidden><input data-recipe-query><select data-recipe-category><option value=""></option><option value="pasta">パスタ</option><option value="pack-rice">ご飯</option></select><select data-recipe-time><option value=""></option><option value="10">10</option></select><input type="checkbox" data-recipe-discount-only><button data-recipe-reset></button><p data-recipe-count></p></div><p data-recipe-no-results hidden></p><article id="recipe-rice-egg" data-recipe="rice-egg" data-recipe-categories="pack-rice" data-recipe-keywords="卵 ごはん" data-recipe-minutes="10" data-recipe-deals="1"></article><details class="recipe-library"><article id="recipe-pasta-tuna" data-recipe="pasta-tuna" data-recipe-categories="pasta" data-recipe-keywords="ツナとトマトのパスタ" data-recipe-minutes="20" data-recipe-deals="0"><details class="recipe-method"></details></article></details></section>';
test('recipe search opens hidden library, combines filters and restores defaults',()=>{
  const dom=page(finderMarkup),w=dom.window,d=w.document;w.eval(source);
  const q=d.querySelector('[data-recipe-query]'),cat=d.querySelector('[data-recipe-category]'),time=d.querySelector('[data-recipe-time]'),check=d.querySelector('[data-recipe-discount-only]');
  const change=(el,type='change')=>el.dispatchEvent(new w.Event(type));
  const rice=d.getElementById('recipe-rice-egg'),pasta=d.getElementById('recipe-pasta-tuna'),library=d.querySelector('.recipe-library');
  assert.equal(d.querySelector('[data-recipe-filters]').hidden,false);
  q.value='ﾂﾅ、トマト';change(q,'input');assert.equal(rice.hidden,true);assert.equal(pasta.hidden,false);assert.equal(library.open,true);
  cat.value='pasta';change(cat);time.value='10';change(time);assert.equal(pasta.hidden,true);assert.equal(d.querySelector('[data-recipe-no-results]').hidden,false);
  d.querySelector('[data-recipe-reset]').click();assert.equal(rice.hidden,false);assert.equal(pasta.hidden,false);assert.equal(library.open,false);
  check.checked=true;change(check);assert.equal(rice.hidden,false);assert.equal(pasta.hidden,true);assert.equal(library.hidden,true);
  w.location.hash='#recipe-pasta-tuna';w.dispatchEvent(new w.Event('hashchange'));assert.equal(check.checked,false);assert.equal(pasta.hidden,false);assert.equal(library.open,true);assert.equal(pasta.querySelector('details').open,true);
  dom.window.close();
});

test('nutrition filters exclude unknown and malformed values and compose with existing filters',()=>{
  const html=finderMarkup.replace('<button data-recipe-reset>', '<select data-recipe-nutrition><option value=""></option><option value="known">known</option><option value="protein-20">protein</option><option value="salt-2">salt</option><option value="energy-500">energy</option><option value="fiber-5">fiber</option></select><button data-recipe-reset>')
    .replace('data-recipe-deals="1"', 'data-recipe-deals="1" data-recipe-nutrient-energy="500" data-recipe-nutrient-protein="20" data-recipe-nutrient-salt="0"')
    .replace('data-recipe-deals="0"', 'data-recipe-deals="0" data-recipe-nutrient-energy="500.001" data-recipe-nutrient-protein="19.99" data-recipe-nutrient-salt="" data-recipe-nutrient-fiber="5"');
  const dom=page(html),w=dom.window,d=w.document;w.eval(source);
  const select=d.querySelector('[data-recipe-nutrition]'),rice=d.getElementById('recipe-rice-egg'),pasta=d.getElementById('recipe-pasta-tuna');
  const choose=v=>{select.value=v;select.dispatchEvent(new w.Event('change'));};
  for(const condition of ['protein-20','salt-2','energy-500']){choose(condition);assert.equal(rice.hidden,false);assert.equal(pasta.hidden,true);}
  choose('fiber-5');assert.equal(rice.hidden,true);assert.equal(pasta.hidden,false);
  const check=d.querySelector('[data-recipe-discount-only]');check.checked=true;check.dispatchEvent(new w.Event('change'));assert.equal(pasta.hidden,true);assert.equal(d.querySelector('[data-recipe-no-results]').hidden,false);
  d.querySelector('[data-recipe-reset]').click();assert.equal(select.value,'');assert.equal(rice.hidden,false);assert.equal(pasta.hidden,false);
  rice.removeAttribute('data-recipe-nutrient-salt');rice.removeAttribute('data-recipe-nutrient-protein');rice.removeAttribute('data-recipe-nutrient-energy');
  choose('known');assert.equal(rice.hidden,true);assert.equal(pasta.hidden,false);
  w.location.hash='#recipe-rice-egg';w.dispatchEvent(new w.Event('hashchange'));assert.equal(select.value,'');assert.equal(rice.hidden,false);
  dom.window.close();
});

test('serving calculator uses supplied estimates, isolates cards and preserves unknown nutrients',()=>{
  const estimates=Array.from({length:6},(_,i)=>({rows:[['ご飯',(i+1)+'食','使用分 ¥'+((i+1)*100)]],used:'¥'+((i+1)*100),purchase:'¥2,400',nutrients:[['食物繊維','未確認']]}));
  const dom=page('<details hidden data-recipe-servings><select data-serving-count><option value="1">1</option><option value="4">4</option></select><div data-serving-output></div></details>'.repeat(2));
  const w=dom.window,d=w.document,panels=[...d.querySelectorAll('details')];panels.forEach(p=>p.dataset.recipeServings=JSON.stringify(estimates));w.eval(source);
  assert.equal(panels[0].hidden,false);const select=panels[0].querySelector('select');select.value='4';select.dispatchEvent(new w.Event('change'));
  assert.match(panels[0].textContent,/4人前の材料/);assert.match(panels[0].textContent,/購入総額 ¥2,400/);assert.match(panels[0].textContent,/食物繊維未確認/);assert.equal(panels[1].querySelector('[data-serving-output]').textContent,'');
  panels[1].open=true;panels[1].dispatchEvent(new w.Event('toggle'));
  assert.match(panels[1].textContent,/1人前の材料/);dom.window.close();
});

test('compact servings delay materialization and preserve exact estimates and missing data',()=>{
  const dom=page('<details hidden data-recipe-servings><select data-serving-count><option value="1">1</option><option value="2">2</option></select><div data-serving-output></div></details>');
  const w=dom.window,panel=w.document.querySelector('details');
  const table=['ご飯','1食','使用分 ¥100','¥100','¥2,400','2食','掲載商品の価格未確認','食物繊維','未確認'];
  const p=[[[0,1,2]],3,4,[[7,8]]],q=[[[0,5,6]],null,null,[]];
  panel.dataset.recipeServings=JSON.stringify({v:1,t:table,p:[p,q,p,q,p,q]});
  w.eval(source);
  const output=panel.querySelector('[data-serving-output]'),select=panel.querySelector('select');
  assert.equal(panel.hidden,false);assert.equal(output.textContent,'');
  panel.open=true;panel.dispatchEvent(new w.Event('toggle'));
  assert.match(output.textContent,/掲載食材の使用分 ¥100.*購入総額 ¥2,400/);
  assert.match(output.textContent,/食物繊維未確認/);
  select.value='2';select.dispatchEvent(new w.Event('change'));
  assert.match(output.textContent,/ご飯 2食/);assert.match(output.textContent,/合計は表示しません/);
  assert.doesNotMatch(output.textContent,/購入総額/);dom.window.close();
});
test('invalid compact reference fails closed on first open',()=>{
  const dom=page('<details open data-recipe-servings><select data-serving-count><option value="1">1</option></select><div data-serving-output></div></details>');
  const w=dom.window,panel=w.document.querySelector('details');
  panel.dataset.recipeServings=JSON.stringify({v:1,t:['米'],p:Array.from({length:6},()=>[[[10,10,10]],null,null,[]])});
  w.eval(source);assert.equal(panel.hidden,true);
  assert.equal(panel.querySelector('[data-serving-output]').textContent,'');dom.window.close();
});

test('shopping list combines exact saved ingredients, scales portions, and keeps vague amounts separate',()=>{
  const row=id=>'<li data-saved-recipe="'+id+'" data-shopping-materials hidden><b>'+id+'</b><div data-shopping-choice hidden><input type="checkbox" data-shopping-include checked><select data-shopping-servings><option value="1">1</option><option value="2">2</option><option value="3">3</option></select></div><button data-recipe-remove="'+id+'">削除</button></li>';
  const dom=page(row('a')+row('b')+row('c')+'<section data-shopping-panel hidden><p data-shopping-status></p><ul data-shopping-list></ul></section>'),w=dom.window,d=w.document;
  const [a,b,c]=d.querySelectorAll('[data-saved-recipe]');
  a.dataset.shoppingMaterials=JSON.stringify([['卵','1個','別途用意'],['牛乳','150ml','別途用意'],['バナナ','1/2本','別途用意'],['塩','適量','別途用意']]);
  b.dataset.shoppingMaterials=JSON.stringify([['卵','2個','別途用意'],['牛乳','50g','別途用意'],['バナナ','1本','別途用意'],['塩','少量','別途用意']]);
  c.dataset.shoppingMaterials=JSON.stringify([['卵','99個','別途用意']]);
  w.localStorage.setItem(KEY,JSON.stringify(['a','b']));w.eval(source);
  const list=d.querySelector('[data-shopping-list]'),panel=d.querySelector('[data-shopping-panel]');
  assert.equal(panel.hidden,false);assert.match(list.textContent,/卵 3個/);assert.match(list.textContent,/バナナ 1.5本/);
  assert.match(list.textContent,/牛乳 150ml/);assert.match(list.textContent,/牛乳 50g/);assert.match(list.textContent,/塩 適量/);assert.match(list.textContent,/塩 少量/);assert.equal(list.children.length,6);
  list.querySelector('input').checked=true;const select=a.querySelector('select');select.value='3';select.dispatchEvent(new w.Event('change',{bubbles:true}));
  assert.match(list.textContent,/卵 5個/);assert.match(list.textContent,/バナナ 2.5本/);assert.equal(list.querySelector('input').checked,false);
  const include=b.querySelector('input');include.checked=false;include.dispatchEvent(new w.Event('change',{bubbles:true}));assert.match(list.textContent,/卵 3個/);assert.doesNotMatch(list.textContent,/塩 少量/);
  a.querySelector('button').click();b.querySelector('button').click();assert.equal(panel.hidden,true);assert.equal(list.children.length,0);dom.window.close();
});

test('shopping inventory subtracts exact quantities, preserves inputs and excludes only confirmed sufficient stock',()=>{
  const dom=page('<li data-saved-recipe="a" data-shopping-materials hidden><b>料理</b><div data-shopping-choice hidden><input type="checkbox" data-shopping-include checked><select data-shopping-servings><option value="1">1</option><option value="2">2</option></select></div></li><section data-shopping-panel hidden><p data-shopping-status></p><input type="checkbox" data-shopping-shortage-only><button data-shopping-stock-clear>クリア</button><ul data-shopping-list></ul><p data-shopping-stock-empty hidden></p></section>');
  const w=dom.window,d=w.document,row=d.querySelector('[data-saved-recipe]');
  row.dataset.shoppingMaterials=JSON.stringify([['牛乳','150ml','別途用意'],['牛乳','50g','別途用意'],['バナナ','1/2本','別途用意'],['塩','適量','別途用意']]);
  w.localStorage.setItem(KEY,JSON.stringify(['a']));w.eval(source);
  const list=d.querySelector('[data-shopping-list]'),only=d.querySelector('[data-shopping-shortage-only]');
  const input=i=>list.children[i].querySelector('input[type=text]');
  const put=(i,v)=>{const el=input(i);el.value=v;el.dispatchEvent(new w.Event('input',{bubbles:true}));el.dispatchEvent(new w.Event('change',{bubbles:true}));};
  assert.equal(list.children.length,4);assert.equal(list.children[0].dataset.stockState,'unknown');assert.equal(input(3),null);
  put(0,'100');assert.match(list.children[0].textContent,/買い足す量 50ml/);
  put(1,'60');assert.equal(list.children[1].dataset.stockState,'enough');
  put(2,'0.3');assert.match(list.children[2].textContent,/買い足す量 0.2本/);
  for(const bad of ['-1','1e2','0.01','100001']){put(0,bad);assert.equal(input(0).getAttribute('aria-invalid'),'true');assert.equal(list.children[0].dataset.stockState,'unknown');}
  put(0,'150');only.checked=true;only.dispatchEvent(new w.Event('change'));
  assert.equal(list.children[0].hidden,true);assert.equal(list.children[1].hidden,true);assert.equal(list.children[2].hidden,false);assert.equal(list.children[3].hidden,false);
  const servings=row.querySelector('select');servings.value='2';servings.dispatchEvent(new w.Event('change',{bubbles:true}));
  assert.equal(input(0).value,'150');assert.match(list.children[0].textContent,/買い足す量 150ml/);assert.equal(list.children[0].hidden,false);
  assert.match(list.children[1].textContent,/買い足す量 40g/);assert.equal(input(2).value,'0.3');
  put(0,'0');assert.match(list.children[0].textContent,/買い足す量 300ml/);
  d.querySelector('[data-shopping-stock-clear]').click();assert.equal(input(0).value,'');assert.equal(list.children[0].dataset.stockState,'unknown');assert.equal(w.localStorage.length,1);dom.window.close();
});

test('pantry explicit save, reload, edit and delete work even with no selected recipes',()=>{
  const stockKey='food_cost_pantry_v1',key=JSON.stringify(['牛乳','ml','別途用意',false]);
  const html='<li data-saved-recipe="a" data-shopping-materials hidden><b>料理</b><div data-shopping-choice hidden><input type="checkbox" data-shopping-include checked><select data-shopping-servings><option value="1">1</option></select></div></li><section data-shopping-panel hidden><p data-shopping-status></p><ul data-shopping-list></ul></section><section data-pantry-panel hidden><select data-pantry-material></select><input data-pantry-amount><button data-pantry-add>追加</button><button data-pantry-save>保存</button><button data-pantry-reload>読込</button><p data-pantry-status></p><ul data-pantry-list></ul></section>';
  function setup(raw,selected=true){
    const dom=page(html),w=dom.window,d=w.document;
    d.querySelector('[data-saved-recipe]').dataset.shoppingMaterials=JSON.stringify([['牛乳','150ml','別途用意'],['牛乳','50g','別途用意']]);
    if(selected)w.localStorage.setItem(KEY,JSON.stringify(['a']));
    if(raw!==null)w.localStorage.setItem(stockKey,raw);
    w.eval(source);return dom;
  }
  const dom=setup(null),w=dom.window,d=w.document;
  const input=d.querySelector('[data-shopping-list] input[type=text]');input.value='100';input.dispatchEvent(new w.Event('input'));
  assert.equal(w.localStorage.getItem(stockKey),null);
  d.querySelector('[data-pantry-save]').click();const raw=w.localStorage.getItem(stockKey);assert.deepEqual(JSON.parse(raw),[[key,1000]]);
  const next=setup(raw,false),nd=next.window.document;
  assert.equal(nd.querySelector('[data-pantry-panel]').hidden,false);assert.match(nd.querySelector('[data-pantry-list]').textContent,/牛乳 100ml/);
  nd.querySelector('[data-pantry-list] button').click();assert.equal(nd.querySelector('[data-pantry-amount]').value,'100');
  nd.querySelector('[data-pantry-amount]').value='200';nd.querySelector('[data-pantry-add]').click();nd.querySelector('[data-pantry-save]').click();
  assert.deepEqual(JSON.parse(next.window.localStorage.getItem(stockKey)),[[key,2000]]);
  nd.querySelector('[data-pantry-list] button[aria-label$="削除"]').click();nd.querySelector('[data-pantry-save]').click();assert.deepEqual(JSON.parse(next.window.localStorage.getItem(stockKey)),[]);
  const third=setup(raw),td=third.window.document;
  assert.match(td.querySelector('[data-shopping-list]').textContent,/買い足す量 50ml/);
  third.window.localStorage.setItem(stockKey,'[]');td.querySelector('[data-pantry-save]').click();assert.match(td.querySelector('[data-pantry-status]').textContent,/別の画面/);
  td.querySelector('[data-pantry-reload]').click();assert.equal(td.querySelector('[data-shopping-list] input[type=text]').value,'');
  dom.window.close();next.window.close();third.window.close();
});
test('pantry refuses invalid inventory and failed storage writes',()=>{
  const dom=page('<li data-saved-recipe="a" data-shopping-materials hidden></li><section data-pantry-panel hidden><select data-pantry-material></select><input data-pantry-amount><button data-pantry-add></button><button data-pantry-save></button><p data-pantry-status></p><ul data-pantry-list></ul></section>'),w=dom.window,d=w.document;
  d.querySelector('li').dataset.shoppingMaterials=JSON.stringify([['卵','1個','別途用意']]);w.eval(source);
  d.querySelector('[data-pantry-amount]').value='-1';d.querySelector('[data-pantry-add]').click();assert.match(d.querySelector('[data-pantry-status]').textContent,/入力/);
  d.querySelector('[data-pantry-amount]').value='2';d.querySelector('[data-pantry-add]').click();
  Object.defineProperty(w.Storage.prototype,'setItem',{value(){throw Error('disabled')}});
  d.querySelector('[data-pantry-save]').click();assert.match(d.querySelector('[data-pantry-status]').textContent,/保存できません/);assert.equal(w.localStorage.getItem('food_cost_pantry_v1'),null);
  dom.window.close();
});

test('pantry finder checks all recipes against saved inventory only and separates missing from unknown',()=>{
  const row=id=>'<li data-saved-recipe="'+id+'" data-shopping-materials hidden><b>'+id+'</b></li>';
  const html=row('ready')+row('near')+row('none')+row('duplicate')+'<section data-pantry-panel hidden><select data-pantry-material></select><input data-pantry-amount><button data-pantry-add></button><button data-pantry-save></button><button data-pantry-reload></button><p data-pantry-status></p><ul data-pantry-list></ul></section><section data-pantry-finder hidden><select data-pantry-finder-servings><option value="1">1</option><option value="2">2</option></select><select data-pantry-finder-mode><option value="ready">ready</option><option value="near">near</option><option value="any">any</option></select><p data-pantry-finder-status></p><ul data-pantry-finder-results></ul></section>';
  const dom=page(html),w=dom.window,d=w.document;
  const [a,b,c,e]=d.querySelectorAll('[data-saved-recipe]');
  a.dataset.shoppingMaterials=JSON.stringify([['卵','1個','別途用意'],['牛乳','100ml','別途用意']]);
  b.dataset.shoppingMaterials=JSON.stringify([['卵','1個','別途用意'],['牛乳','200ml','別途用意'],['塩','少量','別途用意']]);
  c.dataset.shoppingMaterials=JSON.stringify([['牛乳','50g','別途用意']]);
  e.dataset.shoppingMaterials=JSON.stringify([['卵','1個','別途用意'],['卵','1個','別途用意'],['牛乳','100ml','別途用意']]);
  const egg=JSON.stringify(['卵','個','別途用意',false]),milk=JSON.stringify(['牛乳','ml','別途用意',false]);
  w.localStorage.setItem('food_cost_pantry_v1',JSON.stringify([[egg,10],[milk,1500]]));w.eval(source);
  const list=d.querySelector('[data-pantry-finder-results]'),mode=d.querySelector('[data-pantry-finder-mode]'),n=d.querySelector('[data-pantry-finder-servings]');
  const change=(el,value)=>{el.value=value;el.dispatchEvent(new w.Event('change'))};
  assert.equal(list.children.length,1);assert.match(list.textContent,/ready/);assert.equal(list.querySelector('a').getAttribute('href'),'../#recipe-ready');
  change(mode,'near');assert.equal(list.children.length,2);assert.match(list.textContent,/牛乳 50ml/);assert.match(list.textContent,/塩 少量（分量要確認）/);assert.match(list.textContent,/卵 1個/);
  change(mode,'any');assert.equal(list.children.length,3);assert.doesNotMatch(list.textContent,/none/);
  change(mode,'ready');change(n,'2');assert.equal(list.children.length,0);change(n,'1');
  d.querySelector('[data-pantry-material]').value=egg;d.querySelector('[data-pantry-amount]').value='2';d.querySelector('[data-pantry-add]').click();assert.equal(list.children.length,1);
  d.querySelector('[data-pantry-save]').click();assert.equal(list.children.length,2);
  dom.window.close();
});

test('cooking confirmation deducts exact grouped quantities only once, skips unknown and insufficient stock',()=>{
  const html='<li data-saved-recipe="a" data-shopping-materials hidden><b>料理</b><div data-shopping-choice hidden><input type="checkbox" data-shopping-include checked><select data-shopping-servings><option value="1">1</option><option value="2">2</option></select><button data-cook-preview>作った</button></div></li><section data-pantry-panel hidden><select data-pantry-material></select><input data-pantry-amount><button data-pantry-add></button><button data-pantry-save></button><button data-pantry-reload></button><p data-pantry-status></p><ul data-pantry-list></ul></section><section data-cook-panel hidden><h3 tabindex="-1">調理後</h3><p data-cook-status></p><ul data-cook-changes></ul><button data-cook-confirm disabled></button><button data-cook-cancel></button></section>';
  const dom=page(html),w=dom.window,d=w.document,stockKey='food_cost_pantry_v1';
  const egg=JSON.stringify(['卵','個','別途用意',false]),milk=JSON.stringify(['牛乳','ml','別途用意',false]),other=JSON.stringify(['牛乳','g','別途用意',false]);
  d.querySelector('[data-saved-recipe]').dataset.shoppingMaterials=JSON.stringify([['卵','1個','別途用意'],['卵','1個','別途用意'],['牛乳','100ml','別途用意'],['牛乳','20g','別途用意'],['塩','適量','別途用意']]);
  w.localStorage.setItem(KEY,JSON.stringify(['a']));const original=JSON.stringify([[egg,60],[milk,500]]);w.localStorage.setItem(stockKey,original);w.eval(source);
  const preview=d.querySelector('[data-cook-preview]'),confirm=d.querySelector('[data-cook-confirm]'),changes=d.querySelector('[data-cook-changes]'),status=d.querySelector('[data-cook-status]');
  const select=d.querySelector('[data-shopping-servings]');select.value='2';select.dispatchEvent(new w.Event('change',{bubbles:true}));
  preview.click();assert.equal(confirm.disabled,false);assert.match(changes.textContent,/卵：6個 → 2個/);assert.match(changes.textContent,/在庫不足.*牛乳 150ml/);assert.match(changes.textContent,/在庫未登録/);assert.match(changes.textContent,/分量要確認/);
  assert.equal(w.localStorage.getItem(stockKey),original);
  confirm.click();assert.equal(confirm.disabled,true);assert.deepEqual(JSON.parse(w.localStorage.getItem(stockKey)),[[egg,20],[milk,500]]);assert.match(status.textContent,/保存しました/);
  confirm.click();assert.deepEqual(JSON.parse(w.localStorage.getItem(stockKey)),[[egg,20],[milk,500]]);
  preview.click();assert.equal(confirm.disabled,true);
  select.value='1';select.dispatchEvent(new w.Event('change',{bubbles:true}));preview.click();assert.equal(confirm.disabled,false);
  w.localStorage.setItem(stockKey,original);confirm.click();assert.equal(w.localStorage.getItem(stockKey),original);assert.match(status.textContent,/別の画面/);
  d.querySelector('[data-pantry-reload]').click();preview.click();assert.equal(confirm.disabled,false);d.querySelector('[data-cook-cancel]').click();assert.equal(confirm.disabled,true);
  preview.click();d.querySelector('[data-pantry-material]').value=other;d.querySelector('[data-pantry-amount]').value='20';d.querySelector('[data-pantry-add]').click();assert.equal(confirm.disabled,true);assert.equal(w.localStorage.getItem(stockKey),original);
  dom.window.close();
});

test('use-up matches exact saved stock, ranks the usable amount, and never changes stock merely by viewing',()=>{
  const row=id=>'<li data-saved-recipe="'+id+'" data-shopping-materials hidden><b>'+id+'</b></li>';
  const html=['exact','some','short','g-not-ml','not-qty','other-kind','other-food'].map(row).join('')
   +'<section data-pantry-panel hidden><select data-pantry-material></select><input data-pantry-amount><button data-pantry-add></button><button data-pantry-save></button><button data-pantry-reload></button><p data-pantry-status></p><ul data-pantry-list></ul></section>'
   +'<a data-pantry-finder-jump hidden href="#pantry-finder">食品庫へ</a><section id="pantry-finder" data-pantry-finder hidden><select data-pantry-finder-servings><option value="1">1</option><option value="2">2</option></select><select data-pantry-finder-mode><option value="ready">ready</option><option value="near">near</option><option value="any">any</option></select><select data-pantry-finder-focus disabled><option value="">指定しない</option></select><p data-pantry-finder-status></p><ul data-pantry-finder-results></ul></section>';
  const dom=page(html),w=dom.window,d=w.document;
  const egg=['卵','1個','別途用意'];
  const samples=[
    [['牛乳','50ml','別途用意'],['牛乳','100ml','別途用意'],egg],
    [['牛乳','75ml','別途用意'],egg],[['牛乳','175ml','別途用意'],egg],
    [['牛乳','75g','別途用意'],egg],[['牛乳','適量','別途用意'],egg],
    [['牛乳','75ml','掲載商品'],egg],[['にんじん','20g','別途用意'],egg],
  ];
  const key='food_cost_pantry_v1',mk=(name,unit,kind='別途用意')=>JSON.stringify([name,unit,kind,false]);
  const eggKey=mk('卵','個'),milk=mk('牛乳','ml'),zero=mk('牛乳','g');
  d.querySelectorAll('[data-saved-recipe]').forEach((r,i)=>r.dataset.shoppingMaterials=JSON.stringify(samples[i]));
  const initial=JSON.stringify([[eggKey,40],[milk,1500],[zero,0]]);
  w.localStorage.setItem(key,initial);
  w.eval(source);
  const get=s=>d.querySelector(s), focus=get('[data-pantry-finder-focus]'), mode=get('[data-pantry-finder-mode]'), n=get('[data-pantry-finder-servings]');
  const result=()=>[...d.querySelectorAll('[data-pantry-finder-results] li b')].map(el=>el.textContent);
  const notes=()=>[...d.querySelectorAll('[data-pantry-finder-results] .recipe-pantry-use-up')].map(el=>el.textContent);
  const choose=(el,value)=>{el.value=value;el.dispatchEvent(new w.Event('change'))};
  assert.equal(get('[data-pantry-finder-jump]').hidden,false);
  assert.deepEqual([...focus.options].map(o=>o.value).sort(),['',eggKey,milk].sort());
  choose(focus,milk);
  assert.deepEqual(result(),['exact','some']);
  assert.deepEqual(notes(),['牛乳 150mlを使い切る目安','牛乳：75ml使い、75ml残る目安']);
  choose(mode,'any');
  assert.deepEqual(result(),['exact','some','short']);assert.match(notes()[2],/必要 175ml、あと 25ml必要/);
  choose(n,'2');assert.deepEqual(result(),['some','exact','short']);assert.match(notes()[0],/150mlを使い切る/);
  assert.equal(w.localStorage.getItem(key),initial);
  get('[data-pantry-material]').value=milk;get('[data-pantry-amount]').value='0';get('[data-pantry-add]').click();
  assert.equal(focus.value,milk);assert.match(notes()[0],/150mlを使い切る/);
  get('[data-pantry-save]').click();
  assert.equal(focus.value,'');assert.equal([...focus.options].some(x=>x.value===milk),false);
  assert.ok(!get('[data-pantry-finder-results]').querySelector('.recipe-pantry-use-up'));
  w.localStorage.setItem(key,'corrupt');get('[data-pantry-reload]').click();
  assert.equal(focus.disabled,true);assert.deepEqual(result(),[]);
  dom.window.close();
});

test('shopping provenance keeps each dish and same-dish repeat while separating units, types and vague quantities',()=>{
  const row=id=>'<li data-saved-recipe="'+id+'" data-shopping-materials hidden><b>料理'+id+'</b><div data-shopping-choice hidden><input type="checkbox" data-shopping-include checked><select data-shopping-servings><option value="1">1</option><option value="2">2</option></select></div></li>';
  const dom=page(row('a')+row('b')+'<section data-shopping-panel hidden><p data-shopping-status></p><ul data-shopping-list></ul></section>'),w=dom.window,d=w.document;
  const [a,b]=d.querySelectorAll('[data-saved-recipe]');
  a.dataset.shoppingMaterials=JSON.stringify([['牛乳','40ml','別途用意'],['牛乳','60ml','別途用意'],['牛乳','少量','別途用意']]);
  b.dataset.shoppingMaterials=JSON.stringify([['牛乳','30ml','別途用意'],['牛乳','25g','別途用意'],['牛乳','50ml','掲載食材']]);
  w.localStorage.setItem(KEY,JSON.stringify(['a','b']));w.eval(source);
  const list=d.querySelector('[data-shopping-list]'),rows=()=>[...list.children],amounts=row=>[...row.querySelectorAll('dt,dd')].map(e=>e.textContent);
  const initial=w.localStorage.getItem(KEY);
  assert.equal(rows().length,4);
  let milk=rows()[0],details=milk.querySelector('[data-shopping-origins]');
  assert.equal(details.open,false);details.open=true;
  assert.match(milk.querySelector('summary').getAttribute('aria-label'),/牛乳 130ml 別途用意/);
  assert.deepEqual(amounts(milk),['料理a（1人前）','100ml','料理b（1人前）','30ml']);
  assert.deepEqual(amounts(rows()[1]),['料理b（1人前）','25g']);
  assert.deepEqual(amounts(rows()[2]),['料理b（1人前）','50ml']);
  assert.equal(rows()[3].querySelector('[data-shopping-origins]'),null);
  assert.match(rows()[3].textContent,/料理a（1人前）・分量は作り方で確認/);
  const select=b.querySelector('select');select.value='2';select.dispatchEvent(new w.Event('change',{bubbles:true}));
  assert.deepEqual(amounts(rows()[0]),['料理a（1人前）','100ml','料理b（2人前）','60ml']);
  assert.equal(w.localStorage.getItem(KEY),initial);assert.equal(w.localStorage.length,1);
  dom.window.close();
});
