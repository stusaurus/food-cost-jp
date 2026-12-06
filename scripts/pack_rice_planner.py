"""24-meal pack-rice shopping planner; only published, verified offers.

This module never selects prices independently of the existing food catalog.
"""
from __future__ import annotations

import html
import json
import math
from datetime import datetime
from urllib.parse import urlsplit


def calculation(count: int, price: int, meals_per_day: int, period_days: int = 30) -> dict:
    """Deterministic purchase planning, distinct from prorated consumption cost."""
    if (not 1 <= int(count) <= 10000 or not 1 <= int(meals_per_day) <= 24
            or not 1 <= int(period_days) <= 366 or int(price) <= 0):
        raise ValueError("positive published quantity, price and usage required")
    if not all(isinstance(x, int) for x in (count, price, meals_per_day, period_days)):
        raise ValueError("integer inputs required")
    total = meals_per_day * period_days
    boxes = math.ceil(total / count)
    return {
        "days_per_box": count / meals_per_day,
        "meals_needed": total,
        "boxes": boxes,
        "purchase_total": boxes * price,
        "remaining_meals": boxes * count - total,
        "one_meal_price": price / count,
        "consumption_cost": total * price / count,
    }



def render_quantity_only_planner() -> str:
    """Supply-gap fallback: pure counts and stock, never guessed prices or offers."""
    choices = ''.join(
        f'<button type="button" class="rice-meal-choice" data-rice-quantity-choice="{n}" '
        f'aria-pressed="{str(n == 1).lower()}">{n}食/日</button>'
        for n in (1, 2, 3, 4)
    )
    return f'''<section id="pack-rice-planner" class="section rice-planner rice-quantity-only" data-rice-quantity-only
aria-labelledby="rice-quantity-title">
<div class="rice-planner-intro"><span class="rice-planner-kicker">QUANTITY ONLY</span>
<h2 id="rice-quantity-title">24食入りなら、何箱必要？</h2>
<p>現在、比較可能な商品はありません。商品価格・販売先・送料・購入リンクは表示できません。
箱数だけ計算できます。</p></div>
<div class="rice-planner-body">
<form class="rice-planner-form" data-rice-quantity-form novalidate>
<label for="rice-quantity-daily">1日に使う食数（世帯合計）</label>
<div class="rice-meal-choices" role="group" aria-label="1日に使う食数">{choices}</div>
<div class="rice-planner-number"><input id="rice-quantity-daily" data-rice-quantity-daily type="number"
min="1" max="24" step="1" value="1" inputmode="numeric" aria-describedby="rice-quantity-error"><span>食/日</span></div>
<label for="rice-quantity-days">何日分を用意する？</label>
<div class="rice-planner-number"><input id="rice-quantity-days" data-rice-quantity-days type="number"
min="1" max="90" step="1" value="30" inputmode="numeric" aria-describedby="rice-quantity-error"><span>日</span></div>
<label for="rice-quantity-stock">期限内に使える手持ちの食数</label>
<div class="rice-planner-number"><input id="rice-quantity-stock" data-rice-quantity-stock type="number"
min="0" max="100000" step="1" value="0" inputmode="numeric" aria-describedby="rice-quantity-error"><span>食</span></div>
<p class="rice-planner-help">利用量は自分で入力。食生活の推奨ではありません。入力内容は保存・送信しません。</p>
<p class="rice-planner-error" id="rice-quantity-error" data-rice-quantity-error role="alert" hidden>
1日の食数は1〜24、日数は1〜90、手持ちは0〜100000食の整数で入力してください。</p>
</form>
<div class="rice-planner-results" data-rice-quantity-result aria-live="polite" aria-atomic="true">
<p class="rice-planner-decision" data-rice-quantity-summary>30食必要。手持ち0食を差し引くと30食不足します。</p>
<div class="rice-planner-grid"><div><span>必要な食数</span><strong data-rice-quantity-needed>30食</strong></div>
<div><span>不足する食数</span><strong data-rice-quantity-shortage>30食</strong></div>
<div><span>24食入りの場合に必要な箱数</span><strong data-rice-quantity-boxes>2箱</strong></div>
<div><span>用意後に余る食数</span><strong data-rice-quantity-leftover>18食</strong></div></div>
<p class="rice-planner-detail">これは24食入りの箱を選ぶ場合の数量計算です。
商品候補・1食の重さ・販売価格・送料・賞味期限は未確認のため、支払総額は計算できません。</p>
</div></div></section>'''



def verified_offers(items: list[dict]) -> list[dict]:
    """Keep the catalog's confirmed serving sizes and shipping conditions."""
    eligible = []
    for row in items:
        quantity = row.get("quantity") or {}
        count, grams = quantity.get("count"), quantity.get("unit_weight_g")
        price = row.get("price")
        if (type(count) is not int or not 1 <= count <= 10000
                or type(price) is not int or price <= 0
                or type(grams) not in (int, float) or not math.isfinite(grams) or grams <= 0
                or quantity.get("confidence", 1) < 0.90
                or row.get("postage_included") is not True
                or row.get("shipping_status") != "included"
                or not isinstance(row.get("url"), str)):
            continue
        try:
            url = urlsplit(row["url"])
            if url.scheme == "https" and (url.hostname or "").endswith(".rakuten.co.jp"):
                eligible.append(row)
        except ValueError:
            continue
    return eligible


def render_offer_details(eligible: list[dict]) -> str:
    """Preserve the product-by-product 24-meal calculation and comparison."""
    if not eligible:
        return ""

    best_per_meal = min(eligible, key=lambda x: x["price"] / 24)
    best_per_weight = min(
        eligible,
        key=lambda x: x["price"] / (24 * float(x["quantity"]["unit_weight_g"]) / 100),
    )

    def criterion_card(label: str, item: dict, metric: str) -> str:
        grams = float(item["quantity"]["unit_weight_g"])
        price = item["price"]
        per_meal = price / 24
        per_100g = price / (24 * grams / 100)
        main = f"¥{per_meal:,.1f}／食" if metric == "meal" else f"¥{per_100g:,.1f}／100g"
        return (
            '<div class="rice-planner-criterion">'
            f'<span>{html.escape(label)}</span><strong>{main}</strong>'
            f'<small>1食{grams:g}g・24食箱 ¥{price:,}・'
            f'{"100g ¥" + format(per_100g, ",.1f") if metric == "meal" else "1食 ¥" + format(per_meal, ",.1f")}</small>'
            '</div>'
        )

    same_offer = best_per_meal["id"] == best_per_weight["id"]
    criteria_note = (
        "掲載商品の中では同じ24食セットが両基準で最安です。"
        if same_offer else "掲載商品の中では、1食単価と100g単価で最安の24食セットが異なります。"
    )
    criteria_html = (
        '<div class="rice-planner-criteria" aria-label="24食セットの価格比較基準">'
        + criterion_card("1食あたりの支払額が最も低い", best_per_meal, "meal")
        + criterion_card("100gに換算した単価が最も低い", best_per_weight, "weight")
        + '</div>'
        + f'<p class="rice-planner-criteria-note">{criteria_note}'
        '1食の重さが異なるため、食べる量と購入箱数も確認してください。'
        '送料込み対象の取得時点の価格で比較しており、配送先別の最終支払額は販売店で確認してください。</p>'
    )

    options = []
    for rank, item in enumerate(eligible, 1):
        count, price = item["quantity"]["count"], item["price"]
        grams = item["quantity"]["unit_weight_g"]
        name = item["name"]
        # Actual rankings are unchanged; no invented ratings or recommendations.
        display = name if len(name) <= 48 else name[:47].rstrip() + "…"
        label = f"{rank}位｜{grams:g}g × {count}食｜{price:,}円｜{display}"
        option = (
            f'<option value="{rank - 1}" data-price="{price}" data-count="{count}" '
            f'data-grams="{grams:g}" data-product-id="{html.escape(str(item["id"]), quote=True)}" '
            f'data-product-name="{html.escape(name, quote=True)}" '
            f'data-unit-price="{price / count:.6f}" '
            f'data-product-url="{html.escape(item["url"], quote=True)}" data-rank="{rank}">'
            f'{html.escape(label)}</option>'
        )
        options.append(option)

    first = eligible[0]
    calc = calculation(24, first["price"], 1)
    return f'''<details class="rice-planner-offer-details" data-rice-offer-details>
<summary>24食のパックご飯、うちでは何日持つ？</summary>
<div class="rice-planner-body">
  <div class="rice-planner-form">
    {criteria_html}
    <label for="rice-planner-product">比較する24食セット</label>
    <select id="rice-planner-product" data-rice-planner-product>
      {''.join(options)}
    </select>
    <p class="rice-planner-help">表示は実際に掲載中の送料込み商品から選択。商品を選ぶと、上の比較も同じ重量に切り替わります。</p>
  </div>
  <div class="rice-planner-results" data-rice-planner-results aria-live="polite" aria-atomic="true">
    <div class="rice-planner-highlight"><span>この1箱が持つ期間</span><strong data-rice-days>{calc["days_per_box"]:g}日</strong></div>
    <p class="rice-planner-decision" data-rice-recommendation>手持ちを差し引くと30食不足します。購入時は2箱分の金額が必要です。</p>
    <div class="rice-planner-grid">
      <div><span>買い足しが必要な食数</span><strong data-rice-shortage>30食</strong></div>
      <div><span>必要な購入箱数</span><strong data-rice-boxes>{calc["boxes"]}箱</strong></div>
      <div><span>購入時の支払総額</span><strong data-rice-purchase>¥{calc["purchase_total"]:,}</strong></div>
      <div><span>用意した期間の終了時に残る食数</span><strong data-rice-leftover>{calc["remaining_meals"]}食</strong></div>
      <div><span>1食あたりの価格</span><strong data-rice-unit>¥{calc["one_meal_price"]:,.1f}</strong></div>
    </div>
    <p data-rice-detail class="rice-planner-detail">1食 {first["quantity"]["unit_weight_g"]:g}g。買い足し対象の30食分の価格換算は
    ¥{calc["consumption_cost"]:,.1f}。箱単位の購入総額とは異なります。</p>
    <a class="rice-planner-buy" data-rice-planner-buy
       href="{html.escape(first["url"], quote=True)}" target="_blank" rel="nofollow sponsored noopener"
       data-affiliate="rakuten" data-position="usage_planner" data-category="pack-rice"
       data-product-id="{html.escape(str(first["id"]), quote=True)}"
       data-product-name="{html.escape(first["name"], quote=True)}"
       data-rank="1" data-metric="per_serving"
       data-unit-price="{first["price"] / 24:.6f}" data-shipping="included" data-cta-variant="usage_planner">
       選んだ商品を楽天で確認する →
    </a>
  </div>
</div>
</details>'''


def render_planner(items: list[dict], updated: datetime) -> str:
    """Use the existing daily usage and stock inputs for matching box sizes."""
    eligible = verified_offers(items)
    if not eligible:
        return ""

    exact = [row for row in eligible if row["quantity"]["count"] == 24]
    exact.sort(key=lambda row: row["price"])
    weights = sorted({row["quantity"]["unit_weight_g"] for row in eligible})
    default_weight = exact[0]["quantity"]["unit_weight_g"] if exact else weights[0]
    weight_options = "".join(
        f'<option value="{grams:g}"{" selected" if grams == default_weight else ""}>{grams:g}g</option>'
        for grams in weights
    )
    offers = [
        dict(count=row["quantity"]["count"], grams=row["quantity"]["unit_weight_g"],
             price=row["price"], url=row["url"], id=row["id"], name=row["name"],
             shop=row.get("shop", ""))
        for row in eligible
    ]
    payload = json.dumps(offers, ensure_ascii=False).replace("<", "\\u003c")
    return f'''<section id="pack-rice-planner" class="section rice-planner" data-rice-planner aria-labelledby="rice-planner-title">
<div class="rice-planner-intro">
  <h2 id="rice-planner-title">パックご飯の必要箱数と支払総額を比較</h2>
  <p>1日に食べる量・何日分買うか・在庫を入力。1食の重さをそろえて、24食入りと他の箱サイズを比べられます。</p>
</div>
<div class="rice-planner-body">
  <form class="rice-planner-form" data-rice-planner-form novalidate>
    <label for="rice-meals-day">1日に食べる量（家族・世帯合計）</label>
    <div class="rice-meal-choices" role="group" aria-label="1日に使う食数を選ぶ">
      {''.join(f'<button type="button" class="rice-meal-choice" data-rice-meal-choice="{n}" aria-pressed="{str(n==1).lower()}">{n}食/日</button>' for n in (1, 2, 3, 4))}
    </div>
    <div class="rice-planner-number"><input id="rice-meals-day" type="number" name="meals_per_day"
      min="1" max="24" step="1" value="1" inputmode="numeric" required
      aria-describedby="rice-planner-help rice-planner-error"><span>食／日</span></div>
    <p id="rice-planner-help" class="rice-planner-help">1〜24食の整数で入力してください。</p>
    <label for="rice-planner-period">何日分を用意する？</label>
    <div class="rice-planner-number"><input id="rice-planner-period" data-rice-period-input type="number"
      name="period_days" min="1" max="90" step="1" value="30" inputmode="numeric" required
      aria-describedby="rice-planner-error"><span>日</span></div>
    <label for="rice-stock-meals">いま使える手持ちのご飯（食数）</label>
    <div class="rice-planner-number"><input id="rice-stock-meals" data-rice-stock-input type="number"
      name="stock_meals" min="0" max="100000" step="1" value="0" inputmode="numeric" required
      aria-describedby="rice-stock-help rice-planner-error"><span>食</span></div>
    <p id="rice-stock-help" class="rice-planner-help">用意する期間内に食べられる在庫を入力。入力値は保存・送信しません。</p>
    <label for="rice-planner-weight">1食の重さ</label>
    <select id="rice-planner-weight" data-rice-planner-weight>{weight_options}</select>
    <p id="rice-planner-error" class="rice-planner-error" data-rice-planner-error role="alert" hidden>1日の食数は1〜24、日数は1〜90、手持ちは0〜100000食の整数で入力してください。</p>
  </form>
  <div class="rice-planner-results" data-rice-size-results hidden>
    <p class="rice-planner-decision" data-rice-size-summary role="status"></p>
    <div data-rice-size-offers></div>
    <template data-rice-size-template>
      <article class="rice-planner-size">
        <h3 data-rice-size-count></h3>
        <p class="rice-planner-size-awards" data-rice-size-awards hidden></p>
        <dl class="rice-planner-size-stats">
          <div><dt>必要箱数</dt><dd data-rice-size-boxes></dd></div>
          <div><dt>送料込み総額</dt><dd data-rice-size-total></dd></div>
          <div><dt>期間終了時の余り</dt><dd data-rice-size-left></dd></div>
          <div><dt>1食単価</dt><dd data-rice-size-unit></dd></div>
        </dl>
        <p class="rice-planner-detail" data-rice-size-product></p>
        <a class="rice-planner-buy" target="_blank" rel="nofollow sponsored noopener"
           data-affiliate="rakuten" data-position="usage_planner" data-category="pack-rice"
           data-metric="per_serving" data-shipping="included" data-cta-variant="usage_planner">楽天で商品を確認する →</a>
      </article>
    </template>
  </div>
</div>
<p class="rice-planner-disclaimer">送料込み掲載価格で、箱サイズごとに最も安い出品を表示します。
1食の重さを比較条件とし、銘柄・販売店は箱サイズによって異なる場合があります。
1食単価は1箱の価格を食数で割った額、支払総額は必要箱数を購入する額です。
同じ商品を必要箱数だけ買う場合の試算です。複数箱の在庫・注文上限・配送先別の最終送料は販売店で確認してください。
価格確認：{updated:%Y-%m-%d %H:%M} JST。</p>
{render_offer_details(exact)}
<script type="application/json" data-rice-size-data>{payload}</script>
</section>'''


def render_pack_size_comparison(items: list[dict], updated: datetime) -> str:
    """Compare 24-packs with other sizes at equal portion weights and needs."""
    grouped = {}
    for row in verified_offers(items):
        quantity = row["quantity"]
        grouped.setdefault(quantity["unit_weight_g"], []).append((quantity["count"], row["price"]))
    rows = []
    for grams, offers in sorted(grouped.items()):
        exact = [x for x in offers if x[0] == 24]
        others = [x for x in offers if x[0] != 24]
        if not exact or not others:
            continue
        for need in (24, 30, 60):
            def best(options):
                plans = []
                for count, price in options:
                    plan = calculation(count, price, 1, need)
                    plans.append((plan["purchase_total"], plan["remaining_meals"], count, plan["boxes"], price))
                return min(plans)
            a, b = best(exact), best(others)
            def cell(plan):
                total, left, count, boxes, price = plan
                return (f'<strong>¥{total:,}</strong><br>{count}食 × {boxes}箱'
                        f'<br>1食 ¥{price / count:,.1f}・余り{left}食')
            rows.append(f'<tr><th scope="row">{grams:g}g・{need}食</th>'
                        f'<td>{cell(a)}</td><td>{cell(b)}</td></tr>')
    if not rows:
        return ""
    return f'''<section class="section explain" id="pack-rice-size-comparison" aria-labelledby="pack-size-title">
<h2 id="pack-size-title">24食入りと他の箱サイズの比較例</h2>
<details><summary>在庫なしで24食・30食・60食を用意する場合</summary>
<p>1食の重さをそろえ、必要食数を満たすために実際に支払う総額を比較します。
1食単価が低くても、大きな箱を買うと支払額や余りが増えることがあります。</p>
<div style="overflow-x:auto"><table style="width:100%;min-width:320px;text-align:left">
<thead><tr><th scope="col">1食の重さ・必要食数</th><th scope="col">24食入り</th><th scope="col">他の箱サイズ</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div>
<p class="note">各列は掲載中の送料込み確認済み商品のうち、同じ重さ・同一商品を必要箱数だけ買う場合の最小支払額です。
価格確認：{updated:%Y-%m-%d %H:%M} JST。商品名・現在の価格・配送先別の最終送料・在庫は全ランキングおよび販売店で確認してください。手持ち在庫・クーポン・注文上限は含みません。</p></details>
<p><a class="finder-go" href="../../categories/pack-rice/">パックご飯の全サイズ・商品を見る →</a></p>
</section>'''
