const { test } = require('node:test');
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const { JSDOM } = require('jsdom');

function render(empty = false) {
  const html = execFileSync('python3', ['-c', `
from scripts.water_reserve import render_reserve
from datetime import datetime
def offer(price, count):
    return dict(id=f"shop:{price}", url=f"https://hb.afl.rakuten.co.jp/{price}?a=1&b=2", price=price, name="<test>", shop="test", shipping_status="included",
                postage_included=True, quantity=dict(unit_volume_ml=500, count=count, total_volume_ml=count*500))
items=[offer(1500,24), offer(1310,24), offer(2480,48), dict(offer(1,24), shipping_status="unknown")]
print(render_reserve([] if ${empty ? 'True' : 'False'} else items, datetime(2026,12,27)))
`], {encoding:'utf8'});
  const { window } = new JSDOM(html, {runScripts:'dangerously'});
  const root = window.document.querySelector('#water-reserve');
  const [people,days,stock] = root.querySelectorAll('input,select');
  function change(field, value) {
    field.value = value;
    field.dispatchEvent(new window.Event('input', {bubbles:true}));
  }
  return {people,days,stock,change,list:root.querySelector('#wr-list'),answer:root.querySelector('#wr-answer')};
}

test('reserve: cheapest eligible listing by format, rounding and inventory', () => {
  const {people,days,stock,change,list,answer} = render();
  assert.equal(list.hidden,false);
  assert.equal(list.querySelectorAll('[data-volume]').length,2);
  assert.equal(list.querySelector('test'),null);
  // Each total leads to the exact listing it was calculated from.
  const links=[...list.querySelectorAll('[data-volume]')].map(row => [row.dataset.yen, row.querySelector('a.cta')]);
  assert.deepEqual(links.map(([yen]) => yen).sort(),['1310','2480']);
  for (const [yen,link] of links) {
    assert.equal(link.href,`https://hb.afl.rakuten.co.jp/${yen}?a=1&b=2`);
    assert.equal(link.rel,'nofollow sponsored noopener');
    assert.equal(link.dataset.productId,`shop:${yen}`);
  }
  assert.match(list.textContent,/PR/);
  assert.match(list.textContent,/3,930円/);
  assert.match(list.textContent,/4,960円（余り12L）/);
  change(days,'7');
  change(stock,'12');
  assert.match(list.textContent,/7,440円/);
  change(stock,'71.999');
  assert.match(list.textContent,/2セットで約2,620円/);
  change(stock,'84');
  assert.match(answer.textContent,/不要/);
  assert.ok(list.hidden);
  change(stock,'0');
  change(people,'1.5');
  assert.ok(list.hidden);
  change(people,'4');
  change(stock,'-1');
  assert.ok(list.hidden);
});

test('reserve: missing offers do not hide required volume', () => {
  const {list,answer} = render(true);
  assert.match(answer.textContent,/あと36L.*商品はありません/);
  assert.ok(list.hidden);
});
