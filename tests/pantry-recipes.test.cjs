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
  assert.match(panels[0].textContent,/4人前の材料/);assert.match(panels[0].textContent,/購入総額 ¥2,400/);assert.match(panels[0].textContent,/食物繊維未確認/);assert.match(panels[1].textContent,/1人前の材料/);dom.window.close();
});
