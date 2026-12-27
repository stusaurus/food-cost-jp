"""Render a purchase estimate from verified mineral water listings."""
from html import escape


def render_reserve(items, updated):
    cheapest = {}
    for item in items:
        q = item.get("quantity") or {}
        ml, count = q.get("unit_volume_ml"), q.get("count")
        price = item.get("price")
        if (item.get("shipping_status") != "included" or not item.get("postage_included")
                or type(price) is not int or price <= 0 or ml not in (500, 2000)
                or type(count) is not int or count <= 0 or q.get("total_volume_ml") != ml * count):
            continue
        key = (int(ml), count)
        if key not in cheapest or price < cheapest[key]["price"]:
            cheapest[key] = item

    rows = []
    for rank, ((ml, count), item) in enumerate(sorted(cheapest.items(), reverse=True), 1):
        size = "2L" if ml == 2000 else "500mL"
        rows.append(f"""<div data-volume="{ml * count}" data-yen="{item['price']}">
<strong>{size} × {count}本</strong><span>1セット {item['price']:,}円</span>
<div class="wr-total"></div>
<details><summary>商品と販売店</summary>{escape(item['name'])}（{escape(item['shop'])}）</details>
<a class="cta" href="{escape(item['url'], quote=True)}" target="_blank" rel="nofollow sponsored noopener"
 data-affiliate="rakuten" data-position="water_reserve" data-category="mineral-water" data-product-id="{escape(item['id'], quote=True)}"
 data-product-name="{escape(item['name'], quote=True)}" data-rank="{rank}" data-metric="per_liter"
 data-unit-price="{item['price'] * 1000 / (ml * count):.6f}" data-shipping="included">楽天で確認</a>
</div>""")
    return f"""
<section id="water-reserve" aria-labelledby="wr-title">
<style>
#water-reserve{{margin:22px 0;padding:clamp(14px,3vw,28px);background:#edf7f5;color:#183e3a;border-radius:20px;overflow-wrap:anywhere}}
#water-reserve h2{{font-size:clamp(20px,3vw,26px);margin:0 0 10px}}
#water-reserve .wr-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,145px),1fr));gap:12px}}
#water-reserve :is(input,select){{display:block;box-sizing:border-box;width:100%;padding:10px;background:white;color:inherit;border:1px solid #648882;border-radius:9px;font-family:inherit;font-size:16px;min-height:46px}}
#water-reserve [data-volume]{{background:white;padding:14px;border-radius:12px;display:flex;flex-direction:column}}
#water-reserve #wr-list .wr-grid{{grid-template-columns:repeat(auto-fit,minmax(min(100%,230px),1fr))}}
#water-reserve .cta{{margin-top:auto;text-align:center;font-size:14px}}
#water-reserve summary{{cursor:pointer;padding:8px 0;text-decoration:underline}}
#water-reserve .wr-total,#wr-answer{{font-size:18px;font-weight:700;color:#125852}}
#water-reserve p,#water-reserve details{{line-height:1.65}}
</style>
<h2 id="wr-title">備蓄水はあと何ケース？ 2Lと500mLの買い足し費用</h2>
<p>飲料・調理用は<a href="https://www.maff.go.jp/j/zyukyu/foodstock/imadoki/imadoki02_10.html">農林水産省の目安</a>で1人1日3L。4人で3日分なら36Lです。手洗いなどの生活用水は別に考えてください。</p>
<div class="wr-grid">
<label>人数（人）<input type="number" min="1" max="100" step="1" required value="4"></label>
<label>備える日数<select><option value="3">3日</option><option value="7">7日</option></select></label>
<label>手持ちの水（L）<input type="number" min="0" max="9999" step="0.001" required value="0"></label>
</div>
<p id="wr-answer" role="status"></p>
<div id="wr-list" hidden><p>PR・計算に使った商品</p><div class="wr-grid">{''.join(rows)}</div>
<p>規格ごとに送料込みの掲載価格が低い1件を使い、必要セット数を切り上げた概算です。異なる商品は組み合わせていません。価格確認 {updated:%Y-%m-%d %H:%M} JST。</p>
<p>普段飲む水を使いながら補充する場合の例です。長期保存用の保証はありません。賞味期限・配送地域・購入上限・最終金額は販売店で確認してください。楽天アフィリエイト広告を利用しています。</p>
<a href="#included">送料込みの商品一覧を見る</a></div>
<noscript>手持ちの水を必要量から引き、残りを1セットの容量で割って端数を切り上げます。自動計算にはJavaScriptが必要です。</noscript>
</section>
<script>
(() => {{
  const root = document.getElementById('water-reserve');
  const [people, days, stock] = root.querySelectorAll('input,select');
  const answer = root.querySelector('#wr-answer');
  const list = root.querySelector('#wr-list');
  const rows = list.querySelectorAll('[data-volume]');
  function update() {{
    list.hidden = true;
    if (!people.validity.valid || !stock.validity.valid) {{
      answer.textContent = '人数は1〜100の整数、手持ちは0〜9999L（小数第3位まで）で入力してください。';
      return;
    }}
    const liters = people.valueAsNumber * Number(days.value) * 3;
    const missing = Math.max(0, liters * 1000 - Math.round(stock.valueAsNumber * 1000));
    answer.textContent = '必要量 ' + liters + 'L。' + (missing ? 'あと' + missing / 1000 + 'Lです。' : '買い足しは不要です。');
    if (!missing) return;
    if (!rows.length) {{
      answer.textContent += '現在、送料込みで比較できる商品はありません。';
      return;
    }}
    for (const row of rows) {{
      const volume = Number(row.dataset.volume);
      const sets = Math.ceil(missing / volume);
      const cost = (sets * Number(row.dataset.yen)).toLocaleString('ja-JP');
      row.querySelector('.wr-total').textContent = sets + 'セットで約' + cost + '円（余り' + (sets * volume - missing) / 1000 + 'L）';
    }}
    list.hidden = false;
  }}
  root.addEventListener('input', update);
  root.addEventListener('change', update);
  update();
}})();
</script>"""
