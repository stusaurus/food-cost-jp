"""Generate one source-owned, independent drinking-water cost comparison.

No fabricated service price, merchant claims, or unapproved ASP tracking links.
The one server price on the page is a published list price with its check date.
All calculations stay in the browser. Existing Rakuten product links are unchanged.
"""
from pathlib import Path
from fractions import Fraction
import html
import math

SLUG = "water-server-vs-bottled-water"
BASE = "https://choice-kurashi.com/food-cost-jp/"
URL = BASE + "guides/" + SLUG + "/"
MARKER = '<!-- water-cost-decision-pilot-v1 -->'

# Preserve the A8.net ad creative exactly, including its attribution pixel.
A8_EVERY_FRECIOUS_AD = '''<a href="https://px.a8.net/svt/ejp?a8mat=4BGCF1+53DLEY+2B8Y+15OK2A" rel="nofollow">【every frecious（エブリィフレシャス）】</a>
<img border="0" width="1" height="1" src="https://www17.a8.net/0.gif?a8mat=4BGCF1+53DLEY+2B8Y+15OK2A" alt="">'''

# Published list price of one tap-water server, used as the worked example.
# Re-read these official pages before changing a number or the date:
#   rental and cancellation fee  https://every.frecious.jp/price/
#   electricity, all ECO modes   https://every.frecious.jp/faq/every/a6.php
SERVER_EXAMPLE = {
    "name": "every frecious tall",
    "rental": 3300,
    "electricity": 401,
    "cancel_fee": 40000,
    "cancel_years": 3,
    "checked": "2026年12月25日",
}
SERVER_MONTHLY = SERVER_EXAMPLE["rental"] + SERVER_EXAMPLE["electricity"]
# The published 401 yen is the maker's best case. It gives no figure without the
# ECO modes, only "up to about 60% less": 401 / 0.4 is about 1,000 yen.
ELECTRICITY_WITHOUT_ECO = 1000
SERVER_MONTHLY_WITHOUT_ECO = SERVER_EXAMPLE["rental"] + ELECTRICITY_WITHOUT_ECO
# Reader-side examples of what one 2L bottle costs; not quoted store prices.
BOTTLE_PRICES = (80, 100, 120, 150, 200)
TYPICAL_BOTTLE_PRICE = 100


def break_even_bottles(bottle_price, server_monthly=SERVER_MONTHLY):
    """Fewest 2L bottles a month that cost more than the example server."""
    return int(server_monthly // bottle_price) + 1


def liters_per_day(bottles):
    """Daily litres for a monthly count of 2L bottles, rounded up to 0.1L."""
    return math.ceil(Fraction(bottles * 2 * 12 * 10, 365)) / 10


def answer_markup(two_liter=None):
    """Answer the page's question first, from list prices and plain division."""
    server = SERVER_EXAMPLE
    typical = break_even_bottles(TYPICAL_BOTTLE_PRICE)
    prices = [(Fraction(price), False) for price in BOTTLE_PRICES]
    if two_liter:
        listed = Fraction(two_liter["price"], two_liter["count"])
        prices.append((listed, True))
        low, high = sorted((typical, break_even_bottles(listed)))
        count = f"{low}〜{high}" if low != high else str(low)
        title = f'結論：2Lのペットボトルで、<span class="keep">月{count}本</span>が分かれ目です'
    else:
        title = (f'結論：2Lのペットボトルが1本{TYPICAL_BOTTLE_PRICE}円なら、'
                 f'<span class="keep">月{typical}本</span>が分かれ目です')
    rows = []
    for price, is_listed in sorted(prices):
        bottles = break_even_bottles(price)
        attributes, label = "", f"{int(price)}円"
        if is_listed:
            attributes = f' class="listed-price" data-bottles="{bottles}"'
            label = f"約{int(price)}円<small>このサイトの掲載商品（送料込み）</small>"
        rows.append(
            f'<tr{attributes}><th scope="row">{label}</th>'
            f'<td><strong>月{bottles}本以上</strong></td>'
            f'<td>約{liters_per_day(bottles)}L</td></tr>'
        )
    cancelled_first_year = SERVER_MONTHLY * 12 + server["cancel_fee"]
    return (
        '<section class="box answer-box" aria-labelledby="answer-title">'
        f'<h2 id="answer-title">{title}</h2>'
        '<p>これより多く使う家は<strong>ウォーターサーバー</strong>、'
        '少ない家は<strong>ペットボトル</strong>のほうが安い計算です。'
        '水道水を入れて使うタイプのサーバーと比べた答えです。'
        '分かれ目は、ペットボトルを1本いくらで買っているかで変わります。</p>'
        '<table class="answer-table"><thead><tr><th scope="col">2L 1本の値段</th>'
        '<th scope="col">サーバーが安くなる量</th><th scope="col">家族全員で1日</th>'
        '</tr></thead><tbody>' + "".join(rows) + '</tbody></table>'
        f'<p class="notice"><strong>途中でやめると高くつきます。</strong>'
        f'例に使ったサーバーは、{server["cancel_years"]}年未満で解約すると{server["cancel_fee"]:,}円かかります。'
        f'1年でやめた場合、レンタル料と電気代に足すと{cancelled_first_year:,}円です。'
        '長く使うか分からないうちは、ペットボトルのほうが損をしにくいです。</p>'
        f'<p class="notice"><strong>電気代は少なめの数字です。</strong>'
        f'{server["electricity"]:,}円は、省エネ機能をすべて使った場合のメーカーの試算です。'
        f'使わずに月{ELECTRICITY_WITHOUT_ECO:,}円かかるなら、1本{TYPICAL_BOTTLE_PRICE}円の家の分かれ目は'
        f'月{typical}本から月{break_even_bottles(TYPICAL_BOTTLE_PRICE, SERVER_MONTHLY_WITHOUT_ECO)}本に上がります。</p>'
        '<p class="muted"><strong>計算のしかた：</strong>サーバーの月額 ÷ ペットボトル1本の値段。'
        f'サーバーは「{server["name"]}」を例に、'
        f'レンタル料{server["rental"]:,}円＋電気代 約{server["electricity"]:,}円＝月{SERVER_MONTHLY:,}円としました'
        f'（公式サイトの表記、{server["checked"]}確認）。送料とフィルター代はレンタル料に含まれます。'
        '水道代とキャンペーンの割引は入れていません。'
        f'電気代{ELECTRICITY_WITHOUT_ECO:,}円は、公式サイトの「最大約60%カット」という説明から逆算した目安です。</p>'
        '<p class="muted">このサイトは every frecious の広告を載せています。'
        '天然水が届くタイプは水代が別にかかるので、分かれ目は変わります。'
        'ほかのサーバーは、下の計算機に料金を入れると比べられます。</p>'
        '</section>'
    )


def water_budget_markup(choices, checked):
    """Static, dated comparison thresholds; no server plan prices assumed."""
    rows = []
    for choice in choices:
        capacity = choice["volume"] / 1000
        count, price = choice["count"], choice["price"]
        cells = []
        for monthly_liters in (24, 48, 72):
            cases = math.ceil(monthly_liters * 12000 / choice["total"])
            annual = cases * price
            cells.append(f'<td><strong>¥{annual // 12:,}</strong><small style="display:block">年¥{annual:,}・{cases}セット</small></td>')
        rows.append(f'<tr><th scope="row">{capacity:g}L×{count}本<br><small>1セット ¥{price:,}</small></th>{"".join(cells)}</tr>')
    return (
        '<section class="box" id="water-budget-threshold" aria-labelledby="water-budget-title">'
        '<h2 id="water-budget-title">ウォーターサーバーは月額いくら以下ならお得？</h2>'
        '<p>下の金額は、掲載ペットボトル水と比べてサーバーの初年度支払額が同額以下になる月平均の上限です。'
        'サーバーのレンタル料・水代・電気代・送料・初期費用などをすべて含めた金額で判断します。</p>'
        '<div class="table-wrap"><table><thead><tr><th scope="col">購入セット</th>'
        '<th scope="col">月24L</th><th scope="col">月48L</th><th scope="col">月72L</th>'
        '</tr></thead><tbody>' + "".join(rows) + '</tbody></table></div>'
        f'<p class="muted">価格確認：{html.escape(checked)}。年間使用量を満たすセット数を切り上げ、取得時の送料込み判定価格で計算。'
        '月平均は年間購入額÷12の円未満切り捨てです。上限を下回れば、その掲載商品よりサーバーが安い計算です。'
        '実際の月ごとの支払額とは異なります。配送地域別の追加送料・現在の価格・注文上限は未反映です。'
        'サーバーの実際の契約料金ではありません。使用量は比較例で、飲水量の推奨ではありません。</p>'
        '</section>'
    )


SPONSOR_MARKUP = '''<section class="box sponsor-box" id="a8-every-frecious-ad" aria-label="広告・ウォーターサーバー">
<p class="ad-label">広告｜A8.netアフィリエイト</p>
<h2>例に使ったサーバーの契約条件を確認する</h2>
<p>月額料金・解約金・キャンペーンの条件は変わることがあります。契約の前に、公式サイトで最新の内容を確かめてください。</p>
<p class="sponsor-link">''' + A8_EVERY_FRECIOUS_AD + '''</p>
<p class="muted">広告を経由して契約すると、サイトに報酬が発生する場合があります。広告の有無は年間費用の計算結果や判定に影響しません。</p>
</section>'''


def cheapest_verified_by_size(offers=None):
    """Use only validated, postage-included current water offers from the catalog."""
    sizes = {}
    for offer in offers or []:
        q = offer.get("quantity") or {}
        count, volume, total = q.get("count"), q.get("unit_volume_ml"), q.get("total_volume_ml")
        price, confidence, url = offer.get("price"), q.get("confidence", 0), offer.get("url") or ""
        if offer.get("postage_included") is not True or offer.get("shipping_status") != "included":
            continue
        if not isinstance(url, str) or not url.startswith("https://hb.afl.rakuten.co.jp/"):
            continue
        if any(isinstance(v, bool) or not isinstance(v, (int, float))
               for v in (count, volume, total, price, confidence)):
            continue
        if not float(count).is_integer() or not float(price).is_integer():
            continue
        if not (1 <= count <= 1000 and 100 <= volume <= 100000
                and 1 <= price <= 10000000 and confidence >= 0.9
                and abs(count * volume - total) < 0.001):
            continue
        if volume not in sizes or price / total < sizes[volume]["price"] / sizes[volume]["total"]:
            sizes[volume] = dict(offer=offer, count=int(count), volume=volume,
                                 total=total, price=int(price))
    return sizes


def verified_water_offer_markup(offers=None, checked_at=None):
    choices = sorted(cheapest_verified_by_size(offers).values(),
                     key=lambda x: (x["price"] / x["total"], x["price"]))[:3]
    if not choices:
        return ""
    checked = f"{checked_at:%Y-%m-%d %H:%M} JST" if checked_at is not None else "掲載データ取得時点"
    cards = []
    for choice in choices:
        offer = choice["offer"]
        name = html.escape(str(offer.get("name") or "ミネラルウォーター")[:100])
        count, price, volume_l = choice["count"], choice["price"], choice["volume"] / 1000
        per_liter = price * 1000 / choice["total"]
        url = html.escape(offer["url"], quote=True)
        product_id = html.escape(str(offer.get("id") or ""), quote=True)
        cards.append(
            '<article class="water-offer-card">'
            f'<p class="water-offer-name">{name}</p>'
            f'<p><strong>{volume_l:g}L×{count}本 · ¥{price:,}／購入セット</strong>'
            f'<small>掲載内 ¥{per_liter:,.1f}／L · 送料込み判定</small></p>'
            f'<button type="button" data-water-offer data-bottle-liters="{volume_l:g}"'
            f' data-case-count="{count}" data-case-price="{price}">この掲載商品を入力する</button>'
            f'<a href="{url}" target="_blank" rel="nofollow sponsored noopener"'
            f' data-water-rakuten-offer data-product-id="{product_id}"'
            f' data-affiliate="rakuten" data-position="water_cost_verified_offer"'
            f' data-category="mineral-water" data-metric="per_liter"'
            f' data-unit-price="{per_liter:.6f}" data-shipping="included">楽天で条件を確認</a>'
            '</article>'
        )
    return (
        water_budget_markup(choices, checked) +
        '<section class="box" aria-labelledby="verified-water-title">'
        '<h2 id="verified-water-title">掲載商品の価格から試算する</h2>'
        f'<p class="muted">最終価格確認：{html.escape(checked)}。'
        '送料込み判定済みの掲載商品の中から、容量別に単価が低いものを表示しています。'
        '楽天全体の最安値ではありません。</p>'
        '<div class="water-offer-grid">' + "".join(cards) + '</div>'
        '<p class="muted">選ぶと購入セットの容量・本数・商品価格・送料0円を入力します。'
        '配送地域別の追加送料・現在の在庫・最終支払額は販売店で確認してください。'
        '月の使用量・サーバー料金はご自身の条件で入力してください。</p>'
        '</section>'
    )


def page(analytics_markup="", water_offers=None, checked_at=None):
    template = r'''<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ウォーターサーバーとペットボトルはどっちが安い？年間費用を比較｜食品コスパ比較</title>
<meta name="description" content="__DESCRIPTION__">
<meta name="robots" content="index,follow">
<link rel="canonical" href="https://choice-kurashi.com/food-cost-jp/guides/water-server-vs-bottled-water/">
<style>
:root{--bg:#f7f3e9;--paper:#fffdf8;--green:#285242;--ink:#263b31;--line:#dedbca;--muted:#58675d}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"Hiragino Sans","Noto Sans JP",sans-serif;line-height:1.75}
a{color:var(--green)}.wrap{max-width:850px;margin:auto;padding:18px 20px 70px}
.brand{display:flex;gap:14px;justify-content:space-between;align-items:center;border-bottom:1px solid var(--line);padding:12px 0}
.brand a{text-decoration:none;font-weight:800}.tag{font-size:12px;color:var(--muted)}
h1{font-size:clamp(27px,5vw,38px);line-height:1.45;margin:21px 0}
h2{font-size:clamp(19px,3vw,25px);line-height:1.4;margin:0 0 10px}
.lead{font-size:15px;line-height:1.95;color:var(--muted)}
.box{background:var(--paper);border:1px solid var(--line);border-radius:17px;padding:clamp(17px,3vw,28px);margin:20px 0}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:12px}
label{display:grid;gap:5px;font-weight:700;font-size:13px}
input{width:100%;padding:12px;min-height:44px;border:1px solid #b9c6b8;border-radius:9px;background:#fff;font-size:16px}
input:focus-visible,a:focus-visible{outline:3px solid #88a992;outline-offset:3px}
small,.muted{color:var(--muted);font-size:12px}
.notice{padding:12px;border-radius:9px;background:#f2eee1;font-size:13px}
button{border:0;border-radius:12px;background:var(--green);color:white;font-size:16px;font-weight:800;padding:13px 25px;min-height:48px;cursor:pointer}
.calculate-actions{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
#example{background:white;color:var(--green);border:1px solid var(--green)}
.metric .cost-detail{display:block;line-height:1.7;margin-top:4px}
#example-warning{margin-top:12px}
.results{display:none}.results.visible{display:block}
.metrics{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.metric{padding:15px;border:1px solid var(--line);border-radius:12px;background:white}
.metric strong{font-size:clamp(19px,3.5vw,28px);display:block}
.table-wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px}th,td{padding:12px 8px;text-align:left;border-bottom:1px solid var(--line)}td:last-child{text-align:right;font-weight:700}
.cta{display:block;margin:12px 0;background:var(--green);border-radius:11px;text-align:center;color:white;padding:13px 18px;text-decoration:none;font-weight:800}
.sponsor-box{border:2px solid #cad8cf;background:#f0f5ed}
.sponsor-box .ad-label{display:inline-block;margin:0 0 9px;font-size:12px;font-weight:700;color:#48574d}
.sponsor-box .sponsor-link a{display:block;padding:15px 17px;min-height:48px;border-radius:11px;background:#285242;color:white;text-decoration:none;text-align:center;font-size:16px;font-weight:700}
.sponsor-box .sponsor-link a:focus-visible{outline:3px solid #88a992;outline-offset:3px}
.sponsor-box .sponsor-link{margin:15px 0 10px}
ul{padding-left:24px}li{margin:9px 0}
.answer-box{border:2px solid var(--green)}.keep{white-space:nowrap}
.answer-table{margin:4px 0 14px}.answer-table td{text-align:left}.answer-table td:last-child{font-weight:400;white-space:nowrap}
.answer-table strong{white-space:nowrap}.answer-table th small{display:block;font-weight:400}
.listed-price th,.listed-price td{background:#eef4ee}
#server-example{background:white;color:var(--green);border:1px solid var(--green);width:100%;margin-bottom:14px}
.water-offer-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px}
.water-offer-card{min-width:0;border:1px solid var(--line);border-radius:12px;padding:14px;background:#fff}
.water-offer-name{font-size:13px;font-weight:700;line-height:1.6;overflow-wrap:anywhere}
.water-offer-card strong{display:block;font-size:15px}.water-offer-card small{display:block}
.water-offer-card button{font-size:14px;padding:10px;width:100%;margin-top:7px}
.water-offer-card a{display:block;margin-top:9px;font-size:13px;text-align:center}
#bottle-source-note{margin-top:12px}
@media(max-width:640px){.cols,.metrics{grid-template-columns:1fr}.brand .tag{display:none}.wrap{padding:15px 14px 50px}}
</style>
<script type="application/ld+json">{"@context":"https://schema.org","@type":"WebPage","name":"ウォーターサーバーとペットボトルの年間費用比較","url":"https://choice-kurashi.com/food-cost-jp/guides/water-server-vs-bottled-water/","description":"入力値だけで両方式の費用を計算する無料比較ツール"}</script>
</head>
<body>
<div class="wrap">
<div class="brand"><a href="../../">食品コスパ比較</a><span class="tag">飲みもの・暮らしのコストを整理する</span></div>
<main>
<p class="tag">家庭の水代を比べるツール</p>
<h1>ウォーターサーバーとペットボトル、どっちが安い？</h1>
<p class="lead">毎月使う量と、ペットボトルを買う値段で決まります。先に答えを出し、その下に、送料や電気代まで入れて<strong>1年間に実際に払う費用</strong>を比べる計算機を置きました。</p>
__ANSWER__
__SPONSOR__
__VERIFIED_WATER_OFFERS__
<section class="box" aria-labelledby="bottle-title">
<h2 id="bottle-title">1. ペットボトルの買い方</h2>
<div class="cols">
<label>1か月に使う水の量（L）<input id="liters" type="number" inputmode="decimal" min="0.1" max="10000" step="0.1" placeholder="例：48" required></label>
<label>1本の容量（L）<input id="bottle-liters" type="number" inputmode="decimal" min="0.1" max="100" step="0.1" placeholder="例：2" required></label>
<label>1購入セットの本数<input id="case-count" type="number" inputmode="numeric" min="1" max="1000" step="1" placeholder="例：6" required></label>
<label>1購入セットの商品価格（税込・円）<input id="case-price" type="number" inputmode="numeric" min="0" max="10000000" step="1" placeholder="例：900" required></label>
<label>1購入セットの送料（円）<input id="case-shipping" type="number" inputmode="numeric" min="0" max="10000000" step="1" placeholder="例：0（送料無料）" required></label>
</div>
<p id="bottle-source-note" class="notice" hidden>掲載商品から条件を入力しました。価格・配送地域別の送料は販売店で再確認してください。</p>
<p class="muted">購入セット単位で必要本数を切り上げます。年間の購入分は余剰を翌月に使う想定です。水の品質や冷却・保管・運搬の手間は金額に含みません。</p>
</section>
<section class="box" aria-labelledby="server-title">
<h2 id="server-title">2. ウォーターサーバーの契約条件</h2>
<button id="server-example" type="button" data-rental="__SERVER_RENTAL__" data-electricity="__SERVER_ELECTRICITY__">__SERVER_NAME__ の料金を入れる</button>
<div class="cols">
<label>月額固定費・レンタル料（円）<input id="monthly-fee" type="number" inputmode="numeric" min="0" max="10000000" step="1" placeholder="例：3000" required></label>
<label>水代・従量料金（1Lあたり円）<input id="server-per-liter" type="number" inputmode="decimal" min="0" max="100000" step="0.01" placeholder="例：0（定額制の場合）" required></label>
<label>電気代など月間追加費用（円）<input id="electric" type="number" inputmode="numeric" min="0" max="1000000" step="1" placeholder="例：500" required></label>
<label>設置・契約時の一時費用（円）<input id="upfront" type="number" inputmode="numeric" min="0" max="10000000" step="1" placeholder="例：0" required></label>
</div>
<p id="server-source-note" class="notice" hidden>公式サイトの料金（__SERVER_CHECKED__確認）を入れました。電気代__SERVER_ELECTRICITY__円は省エネ機能をすべて使った場合です。契約の前に、公式サイトで確かめてください。</p>
<p class="muted">解約違約金・最低注文量・配送料・メンテナンス料などは、該当する場合に入力費用へ含めてください。水道直結型や浄水型は水源・水道料金・フィルター条件が異なるため、契約条件を確認してください。</p>
</section>
<section class="box">
<div class="calculate-actions">
<button id="calculate" type="button">年間支払額を比較する</button>
<button id="example" type="button">仮の入力例で試す</button>
</div>
<p id="example-warning" class="notice" hidden>※これは計算方法を確かめるための仮の数値です。現在の販売価格・各社の契約料金ではありません。ご自身の購入先・契約先の最新条件に入力し直して判断してください。</p>
<p id="error" class="notice" role="status" aria-live="polite">数値を入力すると比較できます。入力内容は外部に送信しません。</p>
<div id="results" class="results" aria-live="polite">
<h2>12か月の比較結果</h2>
<div class="metrics">
<div class="metric"><small>ペットボトルの年間購入額</small><strong id="bottle-year"></strong><small id="bottle-monthly" class="cost-detail"></small><small id="bottle-effective" class="cost-detail"></small></div>
<div class="metric"><small>サーバーの年間支払額</small><strong id="server-year"></strong><small id="server-monthly" class="cost-detail"></small><small id="server-effective" class="cost-detail"></small></div>
</div>
<p id="verdict" class="notice"></p>
<div class="table-wrap"><table><tbody>
<tr><th scope="row">1年に買うペットボトル</th><td id="bottle-count"></td></tr>
<tr><th scope="row">ペットボトル購入量</th><td id="purchased-liters"></td></tr>
<tr><th scope="row">年間の使用予定量</th><td id="used-liters"></td></tr>
<tr><th scope="row">ペットボトルの余剰</th><td id="leftover-liters"></td></tr>
<tr><th scope="row">サーバー年間固定・追加費用</th><td id="server-fixed"></td></tr>
</tbody></table></div>
<p class="muted">月平均は年間支払額を12で割った参考値です。購入セットは必要数を年間で切り上げるため、実際の月ごとの支払額は均等ではありません。1Lあたりの額は年間購入量ではなく年間使用予定量を基準に算出します。温水の利便性、電源・設置面積、水の種類や味は比較に含めていません。</p>
</div>
</section>
<section class="box">
<h2>比較する前に見るべきポイント</h2>
<ul>
<li><strong>使い切れる量：</strong>ケース買いは1年分の使用量に対して端数のボトルが残ります。</li>
<li><strong>毎月の最低購入数：</strong>配送型サーバーはノルマやスキップ条件によって支払額が変わります。</li>
<li><strong>解約・設置費用：</strong>最初の1年間は初期費用、長期利用時は交換費用や契約期間も確認してください。</li>
<li><strong>安全性と用途：</strong>乳幼児の調乳用途などはコストだけで判断せず、製品・自治体・医療機関の指示を確認してください。</li>
</ul>
<a class="cta" href="../../categories/mineral-water/">楽天のペットボトル水を送料込みで比較する</a>
<p class="muted">※上のリンク先には楽天アフィリエイト広告が含まれます。ウォーターサーバーの広告は別途「広告」と表示しています。</p>
</section>
</main>
</div>
<script>
(() => {
"use strict";
const $ = id => document.getElementById(id);
const fields = ["liters","bottle-liters","case-count","case-price","case-shipping","monthly-fee","server-per-liter","electric","upfront"];
const money = amount => Math.round(amount).toLocaleString("ja-JP") + "円";
const litersText = amount => (Math.round(amount * 100) / 100).toLocaleString("ja-JP") + "L";
const error = $("error"), results = $("results");
// Outbound ad clicks use the site's established GA4 event and operator filter.
const a8Creative = document.querySelector("#a8-every-frecious-ad a[href^='https://px.a8.net/svt/ejp?']");
if (a8Creative) a8Creative.addEventListener("click", () => {
  if (typeof window.gtag === "function") window.gtag("event", "affiliate_click", {
    site_id: "food_cost_jp",
    affiliate: "a8",
    program: "every_frecious",
    category_id: "mineral-water",
    conversion_source: "water_server_cost_comparison",
    click_position: "water_comparison_sponsored_link",
    operator_test: window.foodCostOperatorTest ? "1" : "0"
  });
});
// Never leave an old annual quote visible after a household or price input changes.
fields.forEach(id => {
  const invalidate = () => {
    if (!results.classList.contains("visible")) return;
    results.classList.remove("visible");
    error.textContent = "条件が変わりました。新しい金額を見るには、もう一度「年間支払額を比較する」を押してください。";
  };
  const clearSource = () => {
    if (["bottle-liters", "case-count", "case-price", "case-shipping"].includes(id))
      $("bottle-source-note").hidden = true;
    if (["monthly-fee", "server-per-liter", "electric", "upfront"].includes(id))
      $("server-source-note").hidden = true;
  };
  $(id).addEventListener("input", () => { invalidate(); clearSource(); });
  $(id).addEventListener("change", () => { invalidate(); clearSource(); });
});
// Example inputs are deliberately hypothetical. Never present them as vendor prices.
$("example").addEventListener("click", () => {
  const sample = {
    "liters": 48, "bottle-liters": 2, "case-count": 6,
    "case-price": 900, "case-shipping": 0, "monthly-fee": 3000,
    "server-per-liter": 0, "electric": 500, "upfront": 0
  };
  Object.entries(sample).forEach(([id, value]) => { $(id).value = String(value); });
  $("example-warning").hidden = false;
  $("bottle-source-note").hidden = true;
  $("server-source-note").hidden = true;
  $("calculate").click();
});
// The server's published monthly cost; litres and bottles stay the reader's own.
$("server-example").addEventListener("click", event => {
  const plan = event.currentTarget.dataset;
  Object.entries({
    "monthly-fee": plan.rental, "server-per-liter": 0,
    "electric": plan.electricity, "upfront": 0
  }).forEach(([id, value]) => { $(id).value = String(value); });
  results.classList.remove("visible");
  $("server-source-note").hidden = false;
  error.textContent = "サーバーの料金を入れました。使う量とペットボトルの条件も入れて、比べてください。";
});
// Source prices are from this site's validated catalog; do not trust query-string prices.
document.querySelectorAll("[data-water-offer]").forEach(button => {
  button.addEventListener("click", () => {
    [["bottle-liters", "bottleLiters"], ["case-count", "caseCount"],
     ["case-price", "casePrice"]].forEach(([id, attr]) => {
      $(id).value = button.dataset[attr];
    });
    $("case-shipping").value = "0";
    results.classList.remove("visible");
    $("bottle-source-note").hidden = false;
    error.textContent = "掲載商品の購入セット条件を入力しました。使用量・サーバー契約料金を入力して試算してください。";
    if (typeof window.gtag === "function") window.gtag("event", "water_offer_prefill", {
      site_id: "food_cost_jp", category_id: "mineral-water",
      operator_test: window.foodCostOperatorTest ? "1" : "0"
    });
  });
});
document.querySelectorAll("a[data-water-rakuten-offer]").forEach(link => {
  link.addEventListener("click", () => {
    if (typeof window.gtag === "function") window.gtag("event", "affiliate_click", {
      site_id: "food_cost_jp", affiliate: "rakuten", category_id: "mineral-water",
      conversion_source: "water_server_cost_comparison",
      click_position: "water_cost_verified_offer",
      operator_test: window.foodCostOperatorTest ? "1" : "0"
    });
  });
});
$("calculate").addEventListener("click", () => {
  results.classList.remove("visible");
  const inputs = Object.fromEntries(fields.map(id => [id, Number($(id).value)]));
  if (fields.some(id => $(id).value.trim() === "" || !Number.isFinite(inputs[id]) ||
       inputs[id] < 0 || inputs[id] > Number($(id).max))) {
    error.textContent = "すべての項目に0以上の数値を入力してください。"; return;
  }
  if (fields.some(id => !$(id).checkValidity())) {
    error.textContent = "入力範囲と入力単位を確認してください。金額・ケース本数は整数で入力してください。"; return;
  }
  const L = inputs.liters, b = inputs["bottle-liters"], c = inputs["case-count"];
  if (!(L > 0 && b > 0 && Number.isInteger(c) && c >= 1)) {
    error.textContent = "水の量・1本の容量は0より大きい数、ケース本数は整数で入力してください。"; return;
  }
  const cases = Math.ceil(L * 12 / (b * c));
  const bottles = cases * c, purchased = bottles * b, used = L * 12;
  const bottledYear = cases * (inputs["case-price"] + inputs["case-shipping"]);
  const fixedYear = (inputs["monthly-fee"] + inputs.electric) * 12 + inputs.upfront;
  const serverYear = fixedYear + used * inputs["server-per-liter"];
  if (![bottledYear,serverYear,purchased,used].every(Number.isFinite) ||
       Math.max(bottledYear,serverYear) > 10000000000) {
    error.textContent = "入力値が大きすぎます。条件を確認してください。"; return;
  }
  $("bottle-year").textContent = money(bottledYear);
  $("server-year").textContent = money(serverYear);
  $("bottle-monthly").textContent = "月平均 " + money(bottledYear / 12);
  $("server-monthly").textContent = "月平均 " + money(serverYear / 12);
  const usedLiterPrice = amount => (amount / used).toLocaleString("ja-JP", {
    minimumFractionDigits: 1, maximumFractionDigits: 1
  }) + "円／L";
  $("bottle-effective").textContent = "使用予定1Lあたり " + usedLiterPrice(bottledYear);
  $("server-effective").textContent = "使用予定1Lあたり " + usedLiterPrice(serverYear);
  $("bottle-count").textContent = bottles + "本（" + cases + "セット購入）";
  $("purchased-liters").textContent = litersText(purchased);
  $("used-liters").textContent = litersText(used);
  $("leftover-liters").textContent = litersText(Math.max(0,purchased-used));
  $("server-fixed").textContent = money(fixedYear);
  const gap = Math.abs(bottledYear-serverYear);
  $("verdict").textContent = bottledYear < serverYear ? "入力した条件ではペットボトルが年間" + money(gap) + "安い計算です。"
    : bottledYear > serverYear ? "入力した条件ではサーバーが年間" + money(gap) + "安い計算です。"
    : "入力した条件では年間支払額は同額です。";
  error.textContent = "入力条件をもとに計算しました。";
  results.classList.add("visible");
});
})();
</script>
</body>
</html>'''
    server = SERVER_EXAMPLE
    description = (
        f"2Lのペットボトルが1本{TYPICAL_BOTTLE_PRICE}円なら、"
        f"月{break_even_bottles(TYPICAL_BOTTLE_PRICE)}本以上で水道水を使うタイプのウォーターサーバーが安い計算です。"
        "1本の値段別の早見表と、送料・電気代まで入れて1年間の費用を比べる無料の計算機があります。"
    )
    for marker, value in (
        ("__DESCRIPTION__", description),
        ("__ANSWER__", answer_markup(cheapest_verified_by_size(water_offers).get(2000))),
        ("__SPONSOR__", SPONSOR_MARKUP),
        ("__VERIFIED_WATER_OFFERS__", verified_water_offer_markup(water_offers, checked_at)),
        ("__SERVER_RENTAL__", str(server["rental"])),
        ("__SERVER_ELECTRICITY__", str(server["electricity"])),
        ("__SERVER_NAME__", server["name"]),
        ("__SERVER_CHECKED__", server["checked"]),
        ("</head>", analytics_markup + "\n</head>"),
    ):
        template = template.replace(marker, value)
    return template


def inject_link(page):
    if not page.exists():
        raise ValueError("missing publication target " + str(page))
    content = page.read_text(encoding="utf-8")
    if MARKER in content:
        return
    if content.count("</main>") != 1:
        raise ValueError("unexpected page layout " + str(page))
    snippet = (
        MARKER + '<aside class="water-cost-entry" style="margin:26px auto;'
        'padding:20px;border:1px solid #dedbca;border-radius:14px;'
        'background:#fffdf8;max-width:900px">'
        '<h2 style="font-size:22px">水のまとめ買いとウォーターサーバー、年間ではどちらが安い？</h2>'
        '<p>価格だけでなく送料・電気代・必要本数まで比べられる無料計算機です。</p>'
        '<a href="/food-cost-jp/guides/water-server-vs-bottled-water/">年間支払額を計算する →</a>'
        '</aside>'
    )
    page.write_text(content.replace("</main>", snippet + "</main>", 1), encoding="utf-8")


def publish(site=Path("site"), analytics_markup="", water_offers=None, checked_at=None):
    if not (site / "index.html").exists() or not (site / "sitemap.xml").exists():
        raise ValueError("generated site must exist")
    target = site / "guides" / SLUG / "index.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(page(analytics_markup, water_offers, checked_at), encoding="utf-8")
    inject_link(site / "index.html")
    inject_link(site / "categories" / "mineral-water" / "index.html")
    sitemap = site / "sitemap.xml"
    content = sitemap.read_text(encoding="utf-8")
    loc = "<url><loc>" + html.escape(URL, quote=False) + "</loc></url>"
    if content.count("</urlset>") != 1:
        raise ValueError("invalid sitemap")
    if URL not in content:
        sitemap.write_text(content.replace("</urlset>", loc + "</urlset>", 1), encoding="utf-8")
    return target


if __name__ == "__main__":
    print(publish())
