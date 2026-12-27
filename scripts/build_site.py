from __future__ import annotations

import html
import hashlib
import json
import math
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from new_food import categories as new_categories, parse as parse_new_quantity, rejection as new_rejection, RULES as NEW_RULES
from pantry_food_rules import reviewed_pack_conflict
from product_display import clean_display_name
from product_quality import (
    category_rejection,
    product_fingerprint,
    quantity_conflict,
    quantity_signature,
)
from price_history import apply_price_history, load_price_history, save_price_history
from pack_rice_planner import render_planner, render_quantity_only_planner, render_pack_size_comparison
from marketplace_comparison import (collect_pair, collect_expansion_pair, render_category_pairs,
                                    ADDITIONAL_PAIR_SPECS, ADDITIONAL_COLLECTION_SPECS,
                                    ADDITIONAL_QUERY_LIMIT, collect_additional_pair)

SITE_ID = "food_cost_jp"
SITE_URL = "https://choice-kurashi.com/food-cost-jp/"
# The Rakuten Web Service app is registered with the former public address.
# Keep sending that registered origin/referrer to the API until the app
# registration itself is updated; the public pages use SITE_URL above.
RAKUTEN_API_ORIGIN = "https://stusaurus.github.io"
RAKUTEN_API_REFERER = "https://stusaurus.github.io/food-cost-jp/"
API_URL = "https://openapi.rakuten.co.jp/ichibams/api/IchibaItem/Search/20260701"
OUT = Path("site")
HISTORY_SOURCE = Path("data/price-history.json")
APP_ID = os.getenv("RAKUTEN_APPLICATION_ID", "").strip()
ACCESS_KEY = os.getenv("RAKUTEN_ACCESS_KEY", "").strip()
AFFILIATE_ID = os.getenv("RAKUTEN_AFFILIATE_ID", "").strip()
GA_ID = os.getenv("GA_MEASUREMENT_ID", "").strip()

CATEGORIES = [
    {"id":"pack-rice","name":"パックご飯","emoji":"🍚","queries":["パックご飯 200g","パックご飯 180g"],"primary":"per_serving","primary_label":"1食あたり","secondary":"per_100g","secondary_label":"100gあたり","intro":"食数と内容量をそろえ、24食・40食などの箱違いを公平に比較します。","filter_small":"24食以下","filter_large":"25食以上","guide":["1食あたりだけでなく、1食のグラム数も確認すると実際の満足度を比べやすくなります。","40食・80食などの大箱は単価が下がりやすい一方、保管場所も必要です。","容量や食数を一意に確定できない選択式商品はランキングから外しています。"]},
    {"id":"rice","name":"米","emoji":"🌾","queries":["米 5kg 送料無料","米 10kg 送料無料"],"primary":"per_kg","primary_label":"1kgあたり","secondary":None,"secondary_label":None,"intro":"5kg・10kgなど総重量が違う商品を1kgあたりへ換算します。","filter_small":"5kg以下","filter_large":"5kg超","guide":["5kgと10kgでは商品価格より1kgあたりを見ると比較しやすくなります。","銘柄・産年・精米方法は価格差の理由になるため、商品名の情報はできるだけ残しています。","5kg／10kg／20kgなど購入量が選択式で確定できない商品は除外しています。"]},
    {"id":"carbonated-water","name":"炭酸水","emoji":"🫧","queries":["炭酸水 500ml 24本","炭酸水 500ml 48本","炭酸水 1L"],"primary":"per_liter","primary_label":"1Lあたり","secondary":"per_bottle","secondary_label":"1本あたり","intro":"500ml・1L・24本・48本などを1Lあたりと1本あたりへ換算します。","filter_small":"600ml以下","filter_large":"700ml以上","guide":["持ち歩き中心なら1本あたり、自宅利用なら1Lあたりの単価を見ると選びやすくなります。","24本×2ケースなど明確な箱数は合計本数へ換算して比較します。","通常のミネラルウォーターや炭酸メーカー用品は炭酸水ランキングへ混ぜません。"]},
    {"id":"oatmeal","name":"オートミール","emoji":"🥣","queries":["オートミール 1kg","オートミール 2kg"],"primary":"per_100g","primary_label":"100gあたり","secondary":"per_kg","secondary_label":"1kgあたり","intro":"1kg袋・複数袋セットを100gあたりと1kgあたりへ換算します。","filter_small":"1kg以下","filter_large":"1kg超","guide":["袋サイズが違っても100gあたりへ換算すると価格差を比較しやすくなります。","複数袋セットは総重量へ換算し、セット数が曖昧な商品は除外しています。","ロールドオーツ・クイックオーツなどタイプは商品名で確認できるよう残しています。"]},
] 

CATEGORIES += new_categories()
LEGACY_IDS = {'pack-rice', 'rice', 'carbonated-water', 'oatmeal'}
ACTIVE_CATEGORY_IDS = {c['id'] for c in CATEGORIES}
MIN_CATEGORY_ITEMS = 3
AISLES = [
    dict(id='staples', name='ごはん・主食', english='RICE & EVERYDAY STAPLES', description='毎日の食卓を、1食・1kg・100gあたりで賢く。', art='rice', categories=['rice','pack-rice','pasta','dry-udon','dry-somen','bag-noodles','cup-noodles']),
    dict(id='drinks', name='飲みもの', english='WATER & REFRESHMENTS', description='いつもの一杯も、箱買いも。容量をそろえて比べる。', art='carbonated-water', categories=['carbonated-water','mineral-water']),
    dict(id='breakfast', name='朝食・シリアル', english='A GOOD MORNING', description='朝のいつものひと皿を、100gあたりで選ぶ。', art='oatmeal', categories=['oatmeal','granola']),
    dict(id='stock', name='ストック食品', english='PANTRY FAVORITES', description='忙しい日の味方と料理の食材を、必要量に合わせて備える。', art='pack-rice', categories=['retort-curry','dried-wakame','cake-flour']),
]


def active_categories(results):
    return [c for c in CATEGORIES if len(results.get(c['id'], ([],[]))[0]) >= MIN_CATEGORY_ITEMS]


def category_visual(category, items):
    if category['id'] in LEGACY_IDS:
        media = category_illustration(category['id'])
    else:
        media = product_image_html(items[0], 'food-art') if items and items[0].get('image') else category_illustration(category['id'])
    return f'''<div class="category-vignette" data-category-visual="{category['id']}">
<div class="category-vignette-media">{media}</div>
<div class="category-vignette-label"><span>MARKET SELECTION</span><strong>{html.escape(category['name'])}</strong><small>{html.escape(category['primary_label'])}で比較</small></div>
</div>'''

GUIDE_SPECS = [
    {"slug":"pack-rice-200g-cost","category_id":"pack-rice","title":"パックご飯200g前後のコスパ比較","h1":"パックご飯200g前後を1食あたりで比較","intro":"180〜210g前後のパックご飯から、送料込みで比較できる商品を1食あたりの単価で見ます。","mode":"pack_200"},
    {"slug":"pack-rice-bulk-cost","category_id":"pack-rice","title":"パックご飯まとめ買いのコスパ比較","h1":"パックご飯の大箱・まとめ買いを比較","intro":"25食以上のまとめ買い向け商品を中心に、1食あたりの単価と総額を比べます。","mode":"large"},
    {"slug":"rice-5kg-cost","category_id":"rice","title":"米5kgのコスパ比較","h1":"米5kg前後を1kgあたりで比較","intro":"5kg前後の米を送料込みでそろえ、商品価格だけでなく1kgあたりの単価で比べます。","mode":"rice_5kg"},
    {"slug":"rice-10kg-cost","category_id":"rice","title":"米10kgのコスパ比較","h1":"米10kg前後を1kgあたりで比較","intro":"10kg前後の米を1kgあたりへ換算し、まとめ買い時の価格差を見やすくします。","mode":"rice_10kg"},
    {"slug":"carbonated-water-24-cost","category_id":"carbonated-water","title":"炭酸水24本のコスパ比較","h1":"炭酸水24本を1L・1本あたりで比較","intro":"24本セットの炭酸水を中心に、1Lあたりと1本あたりの両方で比べます。","mode":"count_24"},
    {"slug":"carbonated-water-48-cost","category_id":"carbonated-water","title":"炭酸水48本のコスパ比較","h1":"炭酸水48本を1L・1本あたりで比較","intro":"48本前後の大容量セットを中心に、まとめ買い時の単価を比べます。","mode":"count_48"},
    {"slug":"oatmeal-1kg-cost","category_id":"oatmeal","title":"オートミール1kgは何食分？1食単価・購入総額の比較","h1":"オートミール1kgは何食分？1食の費用と購入総額を比較","intro":"1kgは1食30gなら33食と10g余り、40gなら25食、50gなら20食分。オートミール1kg前後の掲載商品を100g単価・必要食数・購入総額で比較します。","mode":"oats_1kg"},
    {"slug":"oatmeal-bulk-cost","category_id":"oatmeal","title":"オートミール大容量のコスパ比較","h1":"オートミール大容量・まとめ買いを比較","intro":"1kg超の大容量商品を中心に、100gあたり・1kgあたりの単価を比べます。","mode":"large"},
]

AUTO_GUIDE_RULES = [
    {"slug":"pack-rice-24-servings-cost","category_id":"pack-rice","title":"パックご飯24食のコスパ比較｜必要箱数と1食・100g単価","h1":"パックご飯24食の1食・100g単価と必要箱数を比較","intro":"24食入りを1食・100gあたりで比べ、1日食数と手持ち在庫から30日分の必要箱数を計算。確認済み商品がある場合は購入総額も確認できます。","description":"パックご飯24食は何箱必要？1日の食数・手持ち在庫から30日分の購入箱数を計算。掲載商品が確認できた場合は、送料込み購入総額・余り・1食単価も比較できます。","mode":"pack_count_24","auto":True},
    {"slug":"pack-rice-40plus-cost","category_id":"pack-rice","title":"パックご飯40食以上のコスパ比較","h1":"パックご飯40食以上の大箱を比較","intro":"40食以上のパックご飯を、単価・総額・保管する量から比べます。","mode":"pack_count_40plus","auto":True},
    {"slug":"carbonated-water-500ml-24-cost","category_id":"carbonated-water","title":"炭酸水500ml前後24本のコスパ比較","h1":"炭酸水500ml前後×24本を比較","intro":"450〜600ml・24本セットを、1L・1本あたりで比較します。","mode":"water_500_24","auto":True},
    {"slug":"carbonated-water-500ml-48-cost","category_id":"carbonated-water","title":"炭酸水500ml前後48本のコスパ比較","h1":"炭酸水500ml前後×48本を比較","intro":"450〜600ml・48本セットの単価と支払総額を比べます。","mode":"water_500_48","auto":True},
    {"slug":"carbonated-water-1l-cost","category_id":"carbonated-water","title":"炭酸水1L前後のコスパ比較","h1":"炭酸水1L前後を1Lあたりで比較","intro":"900〜1100mlの炭酸水を、1Lあたりの単価で比較します。","mode":"water_1l","auto":True},
    {"slug":"rice-musenmai-cost","category_id":"rice","title":"無洗米のコスパ比較","h1":"無洗米を1kgあたりで比較","intro":"商品名で無洗米と確認できるお米を、1kgあたりで比較します。","mode":"rice_musenmai","auto":True},
    {"slug":"oatmeal-rolled-cost","category_id":"oatmeal","title":"ロールドオーツのコスパ比較","h1":"ロールドオーツを100gあたりで比較","intro":"ロールドオーツの容量と価格を、100gあたりにそろえて比較します。","mode":"oats_rolled","auto":True},
    {"slug":"oatmeal-quick-cost","category_id":"oatmeal","title":"クイックオーツのコスパ比較","h1":"クイックオーツを100gあたりで比較","intro":"クイックオーツの容量と価格を、100gあたりにそろえて比較します。","mode":"oats_quick","auto":True},
    {"slug":"mineral-water-500ml-24-cost","category_id":"mineral-water","title":"ミネラルウォーター500ml前後24本のコスパ比較","h1":"ミネラルウォーター500ml前後×24本を比較","intro":"450〜600ml・24本セットの水を、1L・1本あたりで比較します。","mode":"new_water_500_24","auto":True},
    {"slug":"mineral-water-2l-cost","category_id":"mineral-water","title":"ミネラルウォーター2Lのコスパ比較","h1":"ミネラルウォーター2L前後を1Lあたりで比較","intro":"1.8〜2.2Lの大容量ペットボトルを、1Lあたりの単価で比較します。","mode":"new_water_2l","auto":True},
    {"slug":"pasta-500g-cost","category_id":"pasta","title":"パスタ500g前後のコスパ比較","h1":"パスタ500g前後を100gあたりで比較","intro":"450〜550g前後の商品を、100gあたりの単価で比較します。","mode":"unit_weight_500","auto":True},
    {"slug":"pasta-bulk-cost","category_id":"pasta","title":"パスタ大容量・まとめ買いのコスパ比較","h1":"パスタ大容量を100gあたりで比較","intro":"合計1kgを超えるパスタを中心に、100gあたりの単価と総額を比較します。","mode":"large","auto":True},
    {"slug":"granola-500g-plus-cost","category_id":"granola","title":"グラノーラ500g以上のコスパ比較","h1":"グラノーラ500g以上を100gあたりで比較","intro":"1袋500g以上の商品を中心に、100gあたりの単価で比較します。","mode":"unit_weight_500plus","auto":True},
    {"slug":"granola-bulk-cost","category_id":"granola","title":"グラノーラまとめ買いのコスパ比較","h1":"グラノーラ大容量・まとめ買いを比較","intro":"合計1kgを超える商品を中心に、100gあたりの単価と総額を比較します。","mode":"large","auto":True},
    {"slug":"retort-curry-10-servings-cost","category_id":"retort-curry","title":"レトルトカレー10食以上のコスパ比較","h1":"レトルトカレー10食以上を1食あたりで比較","intro":"10食以上のまとめ買い商品を、1食あたりの単価と総額で比較します。","mode":"count_10plus","auto":True},
    {"slug":"bag-noodles-30-servings-cost","category_id":"bag-noodles","title":"袋麺30食以上のコスパ比較","h1":"袋麺30食以上を1食あたりで比較","intro":"30食以上の箱買い・まとめ買い商品を、1食あたりの単価で比較します。","mode":"count_30plus","auto":True},
    {"slug":"cup-noodles-12-cost","category_id":"cup-noodles","title":"カップ麺12個セットのコスパ比較","h1":"カップ麺12個セットを1食あたりで比較","intro":"12個セットのカップ麺を、1食あたりの単価と総額で比較します。","mode":"count_12","auto":True},
]

# Reviewed 2026-11-29: each of these exact Rakuten listings states
# that Hokkaido, Okinawa and remote islands are excluded from free shipping.
# API titles omit the restriction. Do not generalize to unreviewed stores.
REVIEWED_REGIONAL_POSTAGE = {
    "okusuya:10001424": "/okusuya/4901734000198/",
    "okusuya:10013049": "/okusuya/4901734000198-1/",
    "okusuya:10013050": "/okusuya/4901734000198-2/",
    "okusuya:10013047": "/okusuya/4901734000280-1/",
    "okusuya:10013048": "/okusuya/4901734000280-2/",
    "okusuya:10001428": "/okusuya/4902105051108/",
    "okusuya:10012852": "/okusuya/4902105051108-1/",
    "okusuya:10012853": "/okusuya/4902105051108-2/",
    # Reviewed store conditions: 3980 yen threshold; regional exceptions.
    # https://www.rakuten.co.jp/kurashikenkou/info.html
    "kurashikenkou:10214315": "/kurashikenkou/7251288/",
    # Reviewed shop-level shipping conditions; no destination-specific total.
    "housechoice:10000613": "/housechoice/compass1741314029/",
    # Reviewed shipping guide and purchase conditions; conservative price-only route.
    "kusuriaoki-r:10016845": "/kusuriaoki-r/60000000000169/",
}

def reviewed_regional_postage(item_id, url):
    expected = REVIEWED_REGIONAL_POSTAGE.get(item_id)
    if not expected:
        return False
    try:
        link = urllib.parse.urlsplit(url)
        target = link if link.hostname == "item.rakuten.co.jp" else urllib.parse.urlsplit(
            urllib.parse.parse_qs(link.query).get("pc", [""])[0])
        return target.scheme == "https" and target.hostname == "item.rakuten.co.jp" and target.path.rstrip("/") == expected.rstrip("/")
    except (TypeError, ValueError):
        return False

REGIONAL_POSTAGE = re.compile(
    r"(?:北海道|沖縄|離島|一部地域|四国|九州)[^。】]{0,30}?"
    r"(?:別途(?:送料|[0-9]+円)|(?:配送|送料)は?\s*\+\s*[0-9]+円|離島別途)"
    r"|送料無料\s*[※(]?\s*(?:沖縄|北海道|離島)[・沖縄北海道離島]*別途"
    # An explicit exclusion from free shipping makes final postage unknown.
    r"|(?:送料無料|送料込み)[^。】]{0,32}?(?:一部地域|北海道|沖縄|離島|遠方|遠隔地|一部離島)(?:を|は|が)?\s*(?:除く|除外|対象外)"
    r"|(?:遠方|遠隔地)(?:を|は|が)?\s*(?:別途(?:送料)?|追加送料|送料別)"
)
# Also inspect the API's itemCaption: explicit regional surcharge language can
# be omitted from itemName. Store only a small normalized match as evidence.
CAPTION_POSTAGE = re.compile(
    r"(?:送料無料|送料込み)[^。！？\n]{0,40}?(?:北海道|沖縄|離島|遠方|遠隔地|一部地域)(?:を|は|が)?\s*(?:除く|除外|対象外|別途送料|追加送料|加算)"
    r"|(?:北海道|沖縄|離島|遠方|遠隔地|一部地域|九州|四国)[^。！？\n]{0,24}?(?:別途送料|追加送料|送料(?:を|は)?(?:加算|別途|\+)\s*\d*|(?:送料|配送料)[^。！？\n]{0,8}?\d+\s*円(?:を)?(?:加算|追加))"
)

def caption_shipping_evidence(caption):
    if not isinstance(caption, str):
        return ""
    # HTML breaks delimit clauses, avoiding accidental joins across notices.
    plain = re.sub(r"<[^>]*>", "\n", html.unescape(caption))
    match = CAPTION_POSTAGE.search(unicodedata.normalize("NFKC", plain))
    return match.group(0)[:100] if match else ""

LIMITED_RE = re.compile(r"(?:定期購入(?:のみ)?|定期便(?:のみ)?|初回限定|会員限定|新規限定)")
PROMO_RE = re.compile(r"(?:クーポン|セール|SALE|タイムセール|ポイント\s*\d+倍|お買い物マラソン)", re.I)
SELECTABLE_RE = re.compile(r"(?:(?:容量|サイズ|個数|数量|本数|袋数|食数|セット数|重量|内容量)を?選択|\d+\s*(?:kg|g|ml|L)\s*[~/〜～-]\s*\d+)", re.I)


def norm(text: str) -> str:
    return (
        unicodedata.normalize("NFKC", str(text or ""))
        .replace("×", "x")
        .replace("✕", "x")
        .replace("＊", "x")
        .replace("*", "x")
        .replace(",", "")
    )


def parse_quantity(title: str, category_id: str):
    if category_id in NEW_RULES:
        return parse_new_quantity(title, category_id)
    text = norm(title)
    if SELECTABLE_RE.search(text):
        return None

    if category_id == "pack-rice":
        nested = list(re.finditer(
            r"(\d+(?:\.\d+)?)\s*g\s*x\s*(\d+)\s*(?:食|個|パック)(?:入り|入)?\s*\)?\s*x\s*(\d+)\s*(?:袋|箱|ケース|セット|個)",
            text,
            re.I,
        ))
        if nested:
            signatures = {
                (float(m.group(1)), int(m.group(2)), int(m.group(3)))
                for m in nested
            }
            if len(signatures) != 1:
                return None
            grams, inner_count, outer_count = next(iter(signatures))
            count = inner_count * outer_count
            if grams <= 0 or count <= 0:
                return None
            return {
                "total_weight_g": grams * count,
                "unit_weight_g": grams,
                "count": count,
                "component_counts": [inner_count, outer_count],
                "confidence": 0.997,
                "evidence": nested[0].group(0),
            }

        direct = list(re.finditer(
            r"(\d+(?:\.\d+)?)\s*g\s*[)）\]』】]*\s*x?\s*(\d+)\s*(?:食|個|パック)",
            text,
            re.I,
        ))
        direct_signatures = {(float(m.group(1)), int(m.group(2))) for m in direct}
        if len(direct_signatures) == 1:
            grams, count = next(iter(direct_signatures))
            if grams > 0 and count > 0:
                return {
                    "total_weight_g": grams * count,
                    "unit_weight_g": grams,
                    "count": count,
                    "confidence": 0.96,
                    "evidence": direct[0].group(0),
                }

        matches = list(re.finditer(
            r"(\d+(?:\.\d+)?)\s*g\s*x\s*(\d+)\s*(?:食|個|パック)",
            text,
            re.I,
        ))
        signatures = {(float(m.group(1)), int(m.group(2))) for m in matches}
        if len(signatures) != 1:
            return None
        grams, count = next(iter(signatures))
        if grams <= 0 or count <= 0:
            return None
        return {
            "total_weight_g": grams * count,
            "unit_weight_g": grams,
            "count": count,
            "confidence": 0.995,
            "evidence": matches[0].group(0),
        }

    if category_id in {"rice", "oatmeal"}:
        packages = list(re.finditer(
            r"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)\s*(kg|g)\s*x\s*(\d+)\s*(?:袋|個|パック|セット)?",
            text,
            re.I,
        ))
        if packages:
            signatures = {(m.group(1), m.group(2).lower(), m.group(3)) for m in packages}
            if len(signatures) != 1:
                return None
            m = packages[0]
            amount = float(m.group(1)) * (1000 if m.group(2).lower() == "kg" else 1)
            count = int(m.group(3))
            if amount <= 0 or count <= 0:
                return None

            # For rice, reject listing titles that advertise additional package
            # sizes inconsistent with the explicit pack relation. Example:
            # "5kg×2袋 ... 10kg 20kg 27kg" is a size-selection page, not a
            # safely fixed 10kg listing.
            if category_id == "rice":
                total = amount * count
                allowed = {round(amount, 3), round(total, 3)}
                for wm in re.finditer(
                    r"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)\s*(kg|g)",
                    text,
                    re.I,
                ):
                    grams = float(wm.group(1)) * (1000 if wm.group(2).lower() == "kg" else 1)
                    suffix = text[wm.end():wm.end() + 8]
                    if re.match(r"\s*(?:当り|あたり|当たり)", suffix):
                        continue
                    if round(grams, 3) not in allowed:
                        return None

            return {
                "total_weight_g": amount * count,
                "unit_weight_g": amount,
                "count": count,
                "confidence": 0.99,
                "evidence": m.group(0),
            }

        adjacent = list(re.finditer(
            r"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)\s*(kg|g)\s+(\d+)\s*(?:袋|個|パック)(?!以上)(?:セット)?",
            text,
            re.I,
        ))
        if adjacent:
            signatures = {(m.group(1), m.group(2).lower(), m.group(3)) for m in adjacent}
            if len(signatures) != 1:
                return None
            m = adjacent[0]
            amount = float(m.group(1)) * (1000 if m.group(2).lower() == "kg" else 1)
            count = int(m.group(3))
            if amount <= 0 or count <= 0:
                return None
            return {
                "total_weight_g": amount * count,
                "unit_weight_g": amount,
                "count": count,
                "confidence": 0.95,
                "evidence": m.group(0),
            }

        singles = list(re.finditer(
            r"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)\s*(kg|g)(?!\s*x)",
            text,
            re.I,
        ))
        amounts = {
            float(m.group(1)) * (1000 if m.group(2).lower() == "kg" else 1)
            for m in singles
        }
        if len(amounts) != 1:
            return None
        amount = next(iter(amounts))
        return {
            "total_weight_g": amount,
            "unit_weight_g": amount,
            "count": 1,
            "confidence": 0.90,
            "evidence": singles[0].group(0),
        }

    if category_id == "carbonated-water":
        nested = list(re.finditer(
            r"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)\s*(ml|l)\s*x\s*(\d+)\s*(?:本|個|缶|パック)\s*x\s*(\d+)\s*(?:ケース|箱|セット)",
            text,
            re.I,
        ))
        if nested:
            signatures = {
                (m.group(1), m.group(2).lower(), m.group(3), m.group(4))
                for m in nested
            }
            if len(signatures) != 1:
                return None
            m = nested[0]
            amount = float(m.group(1)) * (1000 if m.group(2).lower() == "l" else 1)
            count = int(m.group(3)) * int(m.group(4))
            if amount <= 0 or count <= 0:
                return None
            return {
                "total_volume_ml": amount * count,
                "unit_volume_ml": amount,
                "count": count,
                "component_counts": [int(m.group(3)), int(m.group(4))],
                "confidence": 0.997,
                "evidence": m.group(0),
            }

        direct = list(re.finditer(
            r"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)\s*(ml|l)\s*x?\s*(\d+)\s*(?:本|個|缶)",
            text,
            re.I,
        ))
        direct_signatures = {(m.group(1), m.group(2).lower(), m.group(3)) for m in direct}
        if len(direct_signatures) == 1:
            m = direct[0]
            amount = float(m.group(1)) * (1000 if m.group(2).lower() == "l" else 1)
            count = int(m.group(3))
            if amount > 0 and count > 0:
                return {
                    "total_volume_ml": amount * count,
                    "unit_volume_ml": amount,
                    "count": count,
                    "confidence": 0.96,
                    "evidence": m.group(0),
                }

        matches = list(re.finditer(
            r"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)\s*(ml|l)\s*x\s*(\d+)\s*(?:本|個|缶|パック|ケース|箱)?",
            text,
            re.I,
        ))
        signatures = {(m.group(1), m.group(2).lower(), m.group(3)) for m in matches}
        if len(signatures) != 1:
            return None
        m = matches[0]
        amount = float(m.group(1)) * (1000 if m.group(2).lower() == "l" else 1)
        count = int(m.group(3))
        if amount <= 0 or count <= 0:
            return None
        return {
            "total_volume_ml": amount * count,
            "unit_volume_ml": amount,
            "count": count,
            "confidence": 0.99,
            "evidence": m.group(0),
        }

    return None


def unit_prices(price: int, quantity: dict, category_id: str) -> dict:
    out = {}
    if category_id in {"bag-noodles", "cup-noodles"}:
        return {"per_serving": price / quantity["count"]}
    if category_id in {"pack-rice", "retort-curry"}:
        out["per_serving"] = price / quantity["count"]
        out["per_100g"] = price / (quantity["total_weight_g"] / 100)
    elif category_id == "rice":
        out["per_kg"] = price / (quantity["total_weight_g"] / 1000)
    elif category_id in {"carbonated-water", "mineral-water"}:
        out["per_liter"] = price / (quantity["total_volume_ml"] / 1000)
        out["per_bottle"] = price / quantity["count"]
    elif category_id in {"oatmeal", "pasta", "granola", "dried-wakame", "dry-udon", "cake-flour", "dry-somen"}:
        out["per_100g"] = price / (quantity["total_weight_g"] / 100)
        out["per_kg"] = price / (quantity["total_weight_g"] / 1000)
    return out


def first_image(item: dict) -> str:
    values = item.get("mediumImageUrls") or item.get("smallImageUrls") or []
    if not values:
        return ""
    first = values[0] if isinstance(values, list) else values
    if isinstance(first, dict):
        first = first.get("imageUrl") or first.get("url")
    return str(first or "").replace("http://", "https://")


def display_image_url(url: str, size: int = 640) -> str:
    """Resize only Rakuten's existing thumbnail endpoint; preserve all other URLs."""
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname != "thumbnail.image.rakuten.co.jp":
        return url
    query = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    if not any(key == "_ex" and re.fullmatch(r"\d+x\d+", value) for key, value in query):
        return url
    query = [(key, f"{size}x{size}" if key == "_ex" else value) for key, value in query]
    return urllib.parse.urlunsplit(parsed._replace(query=urllib.parse.urlencode(query)))


def product_image_html(item: dict, css_class: str = "") -> str:
    original = item.get("image") or ""
    if not original:
        return ""
    enlarged = display_image_url(original)
    fallback = f' data-image-fallback="{html.escape(original, quote=True)}"' if enlarged != original else ""
    return f'<img class="{css_class}" src="{html.escape(enlarged, quote=True)}"{fallback} alt="" width="320" height="320" loading="lazy">'


def fetch(query: str) -> list[dict]:
    params = {
        "applicationId": APP_ID,
        "keyword": query,
        "hits": 30,
        "format": "json",
        "formatVersion": 2,
        "availability": 1,
        "field": 0,
    }
    if AFFILIATE_ID:
        params["affiliateId"] = AFFILIATE_ID

    request = urllib.request.Request(
        API_URL + "?" + urllib.parse.urlencode(params),
        headers={
            "accessKey": ACCESS_KEY,
            "Origin": RAKUTEN_API_ORIGIN,
            "Referer": RAKUTEN_API_REFERER,
            "User-Agent": "food-cost-jp/0.1",
        },
    )
    # The same idempotent search may be retried after transient upstream 5xx.
    # Never retry 400/401/403 or rate-limit 429: those need a distinct remedy.
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = json.loads(response.read().decode("utf-8"))
            return payload.get("items") or payload.get("Items") or []
        except urllib.error.HTTPError as exc:
            if exc.code not in (502, 503, 504) or attempt == 2:
                raise
            print(f"Rakuten temporary HTTP {exc.code}; safe search retry {attempt + 1}/2", file=sys.stderr)
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError("unreachable Rakuten retry exit")


def normalize_item_with_reason(raw: dict, category: dict):
    item = raw.get("Item", raw) if isinstance(raw, dict) else {}
    raw_name = str(item.get("itemName") or "").strip()
    try:
        price = int(float(item.get("itemPrice") or 0))
    except (TypeError, ValueError):
        return None, "invalid_price"

    if not raw_name:
        return None, "missing_title"
    if price <= 0:
        return None, "invalid_price"
    if LIMITED_RE.search(norm(raw_name)):
        return None, "limited_purchase"

    category_reason = new_rejection(category["id"], raw_name) if category["id"] in NEW_RULES else category_rejection(category["id"], raw_name)
    if category_reason:
        return None, category_reason

    quantity = parse_quantity(raw_name, category["id"])
    if not quantity or quantity.get("confidence", 0) < 0.90:
        return None, "ambiguous_quantity"
    if reviewed_pack_conflict(str(item.get("itemCode") or ""), category["id"], quantity):
        return None, "reviewed_pack_count_conflict"
    if quantity_conflict(raw_name, category["id"], quantity):
        return None, "set_count_conflict"

    prices = unit_prices(price, quantity, category["id"])
    if category["primary"] not in prices:
        return None, "unit_price_unavailable"
    minimums = {'per_serving': 10, 'per_100g': 1, 'per_kg': 10, 'per_liter': 5, 'per_bottle': 5}
    maximums = {'per_serving': 5000, 'per_100g': 5000, 'per_kg': 50000, 'per_liter': 10000, 'per_bottle': 5000}
    if any(not math.isfinite(v) or not minimums[k] <= v <= maximums[k] for k,v in prices.items()):
        return None, 'abnormal_unit_price'

    url = str(item.get("affiliateUrl") or item.get("itemUrl") or "")
    caption_evidence = caption_shipping_evidence(item.get("itemCaption"))
    postage_included = (str(item.get("postageFlag")) == "0"
                        and not caption_evidence
                        and not REGIONAL_POSTAGE.search(norm(raw_name))
                        and not reviewed_regional_postage(str(item.get("itemCode") or ""), url))
    if not url:
        return None, "missing_url"

    display_name = clean_display_name(raw_name)
    return {
        "id": str(item.get("itemCode") or url)[:180],
        "raw_name": raw_name,
        "name": display_name,
        "price": price,
        "shop": str(item.get("shopName") or ""),
        "url": url,
        "image": first_image(item),
        "postage_included": postage_included,
        **({"shipping_caption_evidence": caption_evidence} if caption_evidence else {}),
        "shipping_status": "included" if postage_included else "extra_or_unknown",
        "quantity": quantity,
        "unit_prices": prices,
        "comparison_metric": category['primary'],
        "unit_label": category['primary_label'],
        "quantity_label": quantity_text({'quantity': quantity}, category['id']),
        "promotion_mentioned": bool(PROMO_RE.search(norm(raw_name))),
    }, None


def normalize_item(raw: dict, category: dict):
    item, _ = normalize_item_with_reason(raw, category)
    return item


# Reviewed comparison candidates must not depend on ranking display limits.
REVIEWED_LOOKUPS = {
    "pack-rice": ("likaman:10040020", "950871-16"),
    "pasta": ("likaman:10033183", "927807-24"),
    "mineral-water": ("cocodecow:10778153", "安曇野の自然が育んだ天然水 2L 12本"),
    "granola": ("okagesama-market:10003972", "4901330748296"),
    "carbonated-water": ("whisky:10006882", "918488-2"),
    "oatmeal": ("burgmarket:10000034", "bs22770"),
    "rice": ("toyorice:10000262", "1000370900"),
    "retort-curry": ("kurashikenkou:10214315", "7251288"),
    "bag-noodles": ("housechoice:10000613", "日清 チキンラーメン 5食 6袋"),
    "cup-noodles": ("kusuriaoki-r:10016845", "60000000000169"),
}
# Bound incremental Rakuten queries across all categories per build.
REVIEWED_FALLBACK_LIMIT = 3


def reviewed_pair_candidates(category, rows, request=None, *, allow_fallback=True):
    """Keep the exact current offer independent of ranking display caps."""
    spec = REVIEWED_LOOKUPS.get(category["id"])
    if not spec:
        return [], "NOT_APPLICABLE"
    item_id, query = spec
    candidates = [row for row in rows if row["id"] == item_id]
    if candidates:
        return candidates, "CATEGORY_SEARCH"
    if not allow_fallback:
        return [], "FALLBACK_BUDGET_EXHAUSTED"
    # One bounded supplemental query only when the exact offer was not found.
    request = fetch if request is None else request
    try:
        fresh = []
        for raw in request(query):
            item, reason = normalize_item_with_reason(raw, category)
            if reason is None and item["id"] == item_id:
                fresh.append(item)
        return fresh, "SKU_SEARCH" if fresh else "SKU_NOT_RETURNED_OR_REJECTED"
    except Exception:
        return [], "SKU_SEARCH_FAILED"


def collect(category: dict, *, comparison_candidates=None):
    rows = []
    fetch_errors = 0
    for index, query in enumerate(category["queries"]):
        if index:
            time.sleep(1.1)
        try:
            rows.extend(fetch(query))
        except Exception as exc:
            fetch_errors += 1
            print(f"fetch failed {category['id']} {query}: {exc}", file=sys.stderr)

    reasons = Counter()
    rejection_samples = {}
    cleaned_examples = []
    normalized = []
    for row in rows:
        item, reason = normalize_item_with_reason(row, category)
        if reason:
            reasons[reason] += 1
            raw = row.get("Item", row) if isinstance(row, dict) else {}
            title = str(raw.get("itemName") or "").strip()
            rejection_samples.setdefault(reason, [])
            if title and len(rejection_samples[reason]) < 3:
                rejection_samples[reason].append(title)
            continue
        if item["raw_name"] != item["name"] and len(cleaned_examples) < 12:
            cleaned_examples.append({
                "before": item["raw_name"],
                "after": item["name"],
            })
        normalized.append(item)

    # Query overlap: same Rakuten listing may be returned by multiple search terms.
    exact_seen = set()
    exact_unique = []
    exact_duplicates = 0
    for item in normalized:
        key = item["id"]
        if key in exact_seen:
            exact_duplicates += 1
            continue
        exact_seen.add(key)
        exact_unique.append(item)

    # Practical duplicates: same shop + cleaned product identity + same parsed
    # quantity. Keep the cheaper listing; do not merge across different shops.
    practical_seen = set()
    unique = []
    practical_duplicates = 0
    for item in sorted(exact_unique, key=lambda x: (x["price"], x["id"])):
        fingerprint = product_fingerprint(item["name"])
        pkey = (
            item["shop"].strip().lower(),
            fingerprint,
            quantity_signature(category["id"], item["quantity"]),
            item["shipping_status"],
        )
        if fingerprint and pkey in practical_seen:
            practical_duplicates += 1
            continue
        practical_seen.add(pkey)
        unique.append(item)

    sort_key = lambda item: (
        item["unit_prices"][category["primary"]],
        item["price"],
    )
    included_all = sorted([x for x in unique if x["postage_included"]], key=sort_key)
    other_all = sorted([x for x in unique if not x["postage_included"]], key=sort_key)
    included = included_all[:30]
    other = other_all[:20]
    if comparison_candidates is not None and category['id'] in REVIEWED_LOOKUPS:
        # Capture before the practical duplicate and display-limit filters.
        comparison_candidates[category['id']] = [x for x in exact_unique if x['id'] == REVIEWED_LOOKUPS[category['id']][0]]
        for key, entry in ADDITIONAL_PAIR_SPECS.items():
            if entry[0] == category['id']:
                comparison_candidates[key] = [x for x in exact_unique if x['id'] == entry[1][5]]

    audit = {
        "fetch_errors": fetch_errors,
        "queries": len(category['queries']),
        "fetched": len(rows),
        "normalized": len(normalized),
        "exact_duplicates": exact_duplicates,
        "practical_duplicates": practical_duplicates,
        "accepted_unique": len(unique),
        "included_available": len(included_all),
        "shipping_unknown_available": len(other_all),
        "displayed_included": len(included),
        "displayed_shipping_unknown": len(other),
        "reasons": dict(reasons),
        "cleaned_examples": cleaned_examples,
        "rejection_samples": rejection_samples,
    }
    return included, other, audit

def yen(value):
    if value is None:
        return "-"
    return f"¥{value:,.1f}" if value < 100 else f"¥{value:,.0f}"


def quantity_text(item: dict, category_id: str) -> str:
    q = item["quantity"]
    if category_id in {"carbonated-water", "mineral-water"}:
        return f"{q['unit_volume_ml']:g}ml×{q['count']}本 / 合計{q['total_volume_ml']/1000:g}L"

    if category_id in {"bag-noodles", "cup-noodles"}:
        return f"合計{q['count']}食"
    grams = q.get("total_weight_g", 0)
    text = f"合計{grams/1000:g}kg" if grams >= 1000 else f"合計{grams:g}g"
    if q.get("count", 1) > 1:
        unit = '食' if category_id in {'pack-rice', 'retort-curry'} else '袋・個'
        text += f" / {q['count']}{unit}"
    return text


def ga_head() -> str:
    # Resolve operator mode before GA's automatic first page_view is queued.
    init = """<script>(()=>{const k='food_cost_operator_test_v1',p=new URLSearchParams(location.search);let op=false;try{op=localStorage.getItem(k)==='1'}catch(e){}if(['1','0'].includes(p.get('test'))){op=p.get('test')==='1';try{op?localStorage.setItem(k,'1'):localStorage.removeItem(k)}catch(e){}const u=new URL(location.href);u.searchParams.delete('test');history.replaceState(history.state,'',u.href)}window.foodCostOperatorTest=op;})();</script>"""
    if not GA_ID:
        return init
    safe = html.escape(GA_ID, quote=True)
    return init + f"""<script async src="https://www.googletagmanager.com/gtag/js?id={safe}"></script>
<script>
window.dataLayer=window.dataLayer||[];
window.gtag=window.gtag||function(){{dataLayer.push(arguments)}};
gtag('js',new Date());
gtag('config','{safe}',{{site_id:'{SITE_ID}',operator_test:window.foodCostOperatorTest?'1':'0'}});
</script>"""


def category_illustration(category_id: str, compact: bool = False) -> str:
    cls = "food-art compact" if compact else "food-art"
    category = next((c for c in CATEGORIES if c["id"] == category_id), None)
    if category_id not in LEGACY_IDS:
        emoji = (category or {}).get("emoji", "🍽️")
        name = (category or {}).get("name", "食品")
        return f'<span class="category-symbol" aria-hidden="true"><b>{emoji}</b><small>{html.escape(name)}</small></span>'
    return f'<img class="{cls}" src="{SITE_URL}assets/marche-{category_id}.webp" width="768" height="512" alt="" loading="lazy">'

def hero_illustrations() -> str:
    return hero_visual()


def guide_mascot(compact: bool = False) -> str:
    cls = "guide-mascot compact" if compact else "guide-mascot"
    return f'<img class="{cls}" src="{SITE_URL}assets/marche-rice.webp" width="768" height="512" alt="" loading="lazy">'


def hero_visual() -> str:
    return f'<div class="hero-visual"><img class="hero-scene" src="{SITE_URL}assets/marche-hero.webp" width="1440" height="960" alt="籐かごと米袋、炭酸水、オートミールが並ぶマルシェの店先" fetchpriority="high"><span class="hero-caption">A little market, a better everyday.</span></div>'


BRAND_HINTS = [
    "サトウのごはん", "サトウ食品", "アイリスオーヤマ", "アイリスフーズ",
    "テーブルマーク", "越後製菓", "ウーケ", "ウィルキンソン",
    "サントリー", "アサヒ", "伊藤園", "友桝飲料", "VOX", "ZAO SODA",
    "クエーカー", "日本食品製造", "日食", "ケロッグ",
]


def product_brand(name: str) -> str:
    text = str(name or "")
    matches = [brand for brand in BRAND_HINTS if brand.lower() in text.lower()]
    return max(matches, key=len) if matches else ""


def compact_product_name(name: str) -> str:
    text = re.sub(r"[【】\[\]〈〉《》]+", " ", str(name or ""))
    brand = product_brand(text)
    if brand:
        text = re.sub(re.escape(brand), " ", text, count=1, flags=re.I)
    text = re.sub(r"\s*[｜|／/]\s*", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" -・,，。")
    if len(text) <= 64:
        return text
    cut = text[:64]
    boundary = max(cut.rfind(" "), cut.rfind("・"))
    if boundary >= 42:
        cut = cut[:boundary]
    return cut.rstrip(" -・,，。") + "…"


def product_identity_html(item: dict, category: dict, name_class: str = "product-name") -> str:
    brand = product_brand(item["name"])
    brand_html = f'<span class="brand-chip">{html.escape(brand)}</span>' if brand else ""
    spec = html.escape(quantity_text(item, category["id"]))
    short_name = compact_product_name(item["name"])
    return f"""<div class="identity-line">{brand_html}<span class="spec-chip">{spec}</span></div>
<strong class="{name_class}" title="{html.escape(item['name'], quote=True)}">{html.escape(short_name)}</strong>"""


def price_history_badges(item: dict) -> str:
    history = item.get("price_history") or {}
    previous = history.get("previous_price")
    parts = []
    delta = history.get("price_delta")
    if previous is not None and delta is not None and delta < 0:
        label = history.get("previous_label") or "前回比"
        parts.append(
            f'<span class="trend-badge drop">↓ ¥{abs(int(delta)):,} {html.escape(label)}</span>'
        )
    if history.get("is_30d_low"):
        parts.append('<span class="trend-badge low">記録内最安</span>')
    return "".join(parts)


def price_signal(item: dict) -> tuple[str, str, str]:
    history = item.get("price_history") or {}
    observed = int(history.get("observed_days") or 0)
    if observed < 2:
        return "履歴蓄積中", "neutral", "2回以上の取得後に履歴ベースで判定します。"

    series = history.get("series_30d") or []
    current_unit = float(series[-1]["unit"]) if series else None
    low = history.get("lowest_30d_unit")
    delta = history.get("price_delta")

    if history.get("is_30d_low") and delta is not None and delta < 0:
        return "買い時寄り", "buy", "値下がりし、30日内の最安水準です。"
    if delta is not None and delta < 0:
        return "買い時寄り", "buy", "前回取得時より価格が下がっています。"
    if current_unit is not None and low:
        premium = (current_unit - float(low)) / float(low)
        if premium >= 0.05:
            return "様子見寄り", "wait", "30日内の最安水準より5%以上高い状態です。"
    return "相場圏", "neutral", "直近履歴では大きな割高・値下がりは確認できません。"


def history_range_panel(series: list[dict], label: str, tone: str, visible: bool) -> str:
    values = [float(point.get("unit") or 0) for point in series if point.get("unit") is not None]
    if not values:
        return ""
    current = values[-1]
    low_index = min(range(len(values)), key=lambda i: values[i])
    high_index = max(range(len(values)), key=lambda i: values[i])
    low = values[low_index]
    high = values[high_index]
    width, height, pad = 180.0, 64.0, 6.0
    span = high - low
    points = []
    circles = []
    for idx, value in enumerate(values):
        x = pad + (width - pad * 2) * idx / max(1, len(values) - 1)
        y = height / 2 if span < 1e-9 else pad + (height - pad * 2) * (high - value) / span
        points.append(f"{x:.1f},{y:.1f}")
        if idx == len(values) - 1:
            circles.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.2"/>')
    low_date = str(series[low_index].get("date") or "")[5:].replace("-", "/")
    high_date = str(series[high_index].get("date") or "")[5:].replace("-", "/")
    spread = high - low
    hidden = "" if visible else " hidden"
    return f"""<div class="history-range-panel" data-history-panel="{label}"{hidden}>
<div class="history-stats history-stats-4">
<div><span>現在</span><b>{yen(current)}</b></div>
<div><span>最安</span><b>{yen(low)}</b><small>{html.escape(low_date)}</small></div>
<div><span>最高</span><b>{yen(high)}</b><small>{html.escape(high_date)}</small></div>
<div><span>値幅</span><b>{yen(spread)}</b></div>
</div>
<svg class="sparkline {tone}" viewBox="0 0 180 64" role="img" aria-label="{label}価格推移">
<line x1="6" y1="58" x2="174" y2="58" class="spark-grid"/>
<polyline points="{' '.join(points)}" fill="none" vector-effect="non-scaling-stroke"/>
{''.join(circles)}
</svg></div>"""


def sparkline_svg(item: dict) -> str:
    history = item.get("price_history") or {}
    series_30 = history.get("series_30d") or []
    series_7 = history.get("series_7d") or []
    observed = int(history.get("observed_days") or 0)
    current = float(series_30[-1]["unit"]) if series_30 else None

    if len(series_30) < 2:
        current_html = yen(current) if current is not None else "—"
        return f"""<div class="history-card history-pending">
<div class="history-head"><strong>価格履歴</strong><span>{observed}回取得</span></div>
<div class="history-stats"><div><span>現在</span><b>{current_html}</b></div><div><span>7日</span><b>蓄積中</b></div><div><span>30日</span><b>蓄積中</b></div></div>
<div class="sparkline-empty">次回取得後からグラフを表示</div></div>"""

    _, tone, _ = price_signal(item)
    trend = history.get("trend_7d") or "stable"
    trend_label = {"down": "最近下落", "up": "最近上昇", "stable": "最近安定"}.get(trend, "最近安定")
    trend_tone = {"down": "down", "up": "up", "stable": "stable"}.get(trend, "stable")
    panel7 = history_range_panel(series_7, "7日", tone, True)
    panel30 = history_range_panel(series_30, "30日", tone, False)
    return f"""<div class="history-card" data-history-card>
<div class="history-head"><strong>価格履歴</strong><span>{observed}回取得</span></div>
<div class="history-toolbar"><div class="history-tabs">
<button type="button" class="selected" data-history-range="7日">7日</button>
<button type="button" data-history-range="30日">30日</button>
</div><span class="history-trend {trend_tone}">{html.escape(trend_label)}</span></div>
{panel7}{panel30}
</div>"""

def price_signal_html(item: dict) -> str:
    label, tone, reason = price_signal(item)
    return f"""<div class="buy-signal {tone}">
<span>{html.escape(label)}</span><small>{html.escape(reason)}</small>
</div>"""


def product_history_details(item: dict, label: str = "価格のうごきを見る") -> str:
    return f"""<details class="product-extra" data-product-extra>
<summary>{html.escape(label)} <span>＋</span></summary>
<div class="product-extra-body">{sparkline_svg(item)}{price_signal_html(item)}</div>
</details>"""


def service_shortcuts_html() -> str:
    return f"""<nav class="service-shortcuts" aria-label="主要メニュー">
<a href="{SITE_URL}"><span>⌂</span>トップ</a>
<a href="{SITE_URL}deals/"><span>↓</span>今日のお買い得</a>
<a href="{SITE_URL}saved/">買い物メモ</a>
</nav>"""


def shopping_journey_html() -> str:
    return """<section class="journey-strip" aria-label="商品の選び方">
<div><span>1</span><strong>候補を見る</strong><small>単価と総額を確認</small></div>
<i>→</i><div><span>2</span><strong>比較する</strong><small>最大3商品まで</small></div>
<i>→</i><div><span>3</span><strong>あとで見る</strong><small>価格変化を追える</small></div>
<i>→</i><div><span>4</span><strong>楽天で確認</strong><small>購入前に最終価格確認</small></div>
</section>"""


def cta_copy(item: dict, context: str, rank: int | None = None) -> tuple[str, str]:
    history = item.get("price_history") or {}
    delta = history.get("price_delta")
    if history.get("is_30d_low") and delta is not None and delta < 0:
        return "記録内最安を楽天で確認 →", "history_low"
    if delta is not None and delta < 0:
        return "値下がり価格を楽天で確認 →", "price_drop"
    if context == "top3" and rank == 1:
        return "最安候補を楽天で確認 →", "rank1"
    if context == "finder":
        return "この候補を楽天で確認 →", "finder"
    if context == "deal":
        return "値下がり商品を楽天で確認 →", "deal"
    return "楽天で価格を確認 →", "standard"


def cta_attrs(variant: str) -> str:
    return f'data-cta-variant="{html.escape(variant, quote=True)}"'



def deal_entries(results: dict) -> tuple[list[tuple], bool]:
    deals = []
    has_history = False
    for category in CATEGORIES:
        included, _ = results.get(category["id"], ([], []))
        for item in included:
            history = item.get("price_history") or {}
            if history.get("previous_price") is not None:
                has_history = True
            delta = history.get("price_delta")
            if delta is None or delta >= 0:
                continue
            percent = abs(float(history.get("percent_delta") or 0))
            deals.append((
                0 if history.get("is_30d_low") else 1,
                -percent,
                delta,
                category,
                item,
            ))
    deals.sort(key=lambda x: (x[0], x[1], x[2], x[4]["unit_prices"][x[3]["primary"]]))
    return deals, has_history


def deal_card_html(category: dict, item: dict, position: str = "today_deal") -> str:
    history = item["price_history"]
    primary = item["unit_prices"][category["primary"]]
    image = (
        f'<img src="{html.escape(item["image"], quote=True)}" alt="" width="320" height="320" loading="lazy">'
        if item["image"] else category_illustration(category["id"], True)
    )
    label = history.get("previous_label") or "前回比"
    cta_label, cta_variant = cta_copy(item, "deal")
    return f"""<article class="deal-card">
<div class="deal-media">{image}</div>
<div class="deal-copy">
<div class="deal-top"><span>{category["emoji"]} {html.escape(category["name"])}</span>{price_history_badges(item)}</div>
{product_identity_html(item, category, "deal-name")}
<div class="deal-price-row"><span class="deal-was">¥{history["previous_price"]:,}</span><strong>¥{item["price"]:,}</strong></div>
<div class="deal-saving">{html.escape(label)} ¥{abs(int(history["price_delta"])):,}安い</div>
<div class="deal-unit">{yen(primary)} <small>{html.escape(category["primary_label"])}</small></div>
{product_history_details(item, "価格のうごきを見る")}
{product_action_buttons(item, category, primary)}
<a class="cta" href="{html.escape(item["url"], quote=True)}" target="_blank" rel="nofollow sponsored noopener"
 data-affiliate="rakuten" data-position="{html.escape(position, quote=True)}" data-category="{category['id']}" data-product-id="{html.escape(item['id'], quote=True)}"
 data-product-name="{html.escape(item['name'], quote=True)}" data-rank="" data-metric="{category['primary']}"
 data-unit-price="{primary:.6f}" data-shipping="{item['shipping_status']}" {cta_attrs(cta_variant)}>{html.escape(cta_label)}</a>
<div class="discovery-secondary"><div class="trend-row">{price_history_badges(item)}</div>
{product_history_details(item)}
{product_action_buttons(item, category, primary)}</div>
</div></article>"""


def deals_page(results: dict, updated: datetime) -> str:
    deals, has_history = deal_entries(results)
    head = page_head(
        "今日のお買い得｜食品コスパ比較",
        "前回取得時より実際に値下がりした食品だけを、価格履歴と単価で確認できます。",
        f"{SITE_URL}deals/",
        breadcrumb_json_ld([
            ("食品コスパ比較", SITE_URL),
            ("今日のお買い得", f"{SITE_URL}deals/"),
        ]),
    )
    if deals:
        cards = "".join(deal_card_html(category, item, "deals_page") for _, _, _, category, item in deals)
        body = f"""<section class="section deal-section">
<div class="section-kicker">TODAY’S PICKS</div>
<h2>実際に値下がりした商品 {len(deals)}件</h2>
<p class="sub">同じ楽天商品IDかつ同じ容量構成だけを過去価格と比較しています。</p>
<div class="deal-grid">{cards}</div>
</section>"""
    else:
        message = (
            "価格履歴を蓄積中です。翌日以降の更新から値下がり判定が育っていきます。"
            if not has_history else
            "前回取得価格より下がった商品はありません。無理に『お買い得』を作らず、値下がりが確認できた時だけ掲載します。"
        )
        body = f"""<section class="section explain"><h2>現在、掲載できる値下がり商品はありません</h2>
<p>{html.escape(message)}</p></section>"""
    return head + f"""<header><div class="wrap hero-layout">
<div><a class="brand" href="../">食品コスパ比較</a><div class="eyebrow">PRICE HISTORY</div>
<h1>今日のお買い得だけを見る。</h1>
<p class="lead">単価ランキングとは別に、前回取得時より実際に安くなった商品だけを集めます。</p>
<p class="note">最終価格確認: {updated:%Y-%m-%d %H:%M} JST</p></div>
<div class="category-hero-art">{guide_mascot()}</div></div></header>
{service_shortcuts_html()}
<main class="wrap">{body}
<section class="section explain"><h2>「今は安め」の判定について</h2>
<p>未来の価格を予測するものではありません。実測履歴だけを使い、値下がり・30日内最安水準・過去30日との差から表示します。</p>
<p><a class="finder-go" href="../">トップへ戻る →</a></p></section>
{utility_panels_html()}</main><script>{JS}</script>
<footer><div class="wrap">当サイトは楽天アフィリエイトを利用しています。価格は取得時点の参考情報です。</div></footer>
</body></html>"""



def today_deals_html(results: dict) -> str:
    deals, has_history = deal_entries(results)
    if not deals:
        title = "価格履歴を蓄積中です。" if not has_history else "今日の値下がりは見つかりませんでした。"
        text = (
            "今日から商品ごとの価格を記録します。翌日以降、同じ容量の商品だけを比較して値下がりを表示します。"
            if not has_history else
            "前回取得価格より下がった商品だけをここに表示します。値下がりがない日は無理におすすめを作りません。"
        )
        return f"""<section class="section deal-section">
<div class="section-kicker">TODAY’S PICKS</div><h2>今日のお買い得</h2>
<div class="deal-empty">{guide_mascot(True)}<div><strong>{title}</strong><p>{text}</p>
<a class="deal-more" href="deals/">価格履歴ページを見る →</a></div></div>
</section>"""

    cards = "".join(
        deal_card_html(category, item, "today_deal")
        for _, _, _, category, item in deals[:6]
    )
    return f"""<section class="section deal-section">
<div class="section-kicker">TODAY’S PICKS</div>
<h2>今日のお買い得</h2>
<p class="sub">前回取得時より実際に価格が下がった商品だけを表示。容量構成が変わった商品は比較しません。</p>
<div class="deal-grid">{cards}</div>
<a class="deal-more" href="deals/">値下がり商品をすべて見る →</a>
</section>"""

def shopping_bucket(item: dict, category_id: str) -> str:
    # Bottle volume alone does not describe how much needs to be stored.
    if category_id in {"carbonated-water", "mineral-water"}:
        return "small" if item["quantity"]["total_volume_ml"] <= 12000 else "large"
    return bucket(item, category_id)


def finder_pick_items(items: list[dict], category: dict, purpose: str, limit: int | None = 3) -> list[dict]:
    source = [x for x in items if x.get("postage_included")]
    if purpose in ("small", "storage", "large"):
        target = "large" if purpose == "large" else "small"
        source = [x for x in source if shopping_bucket(x, category["id"]) == target]
    metric = category["primary"]
    source.sort(key=lambda x: (x["price"], x["unit_prices"][metric]) if purpose in ("budget", "storage", "small") else (x["unit_prices"][metric], x["price"]))
    return source[:limit]


def finder_recommendations(items: list[dict], category: dict, purpose: str) -> list[tuple[str, str, dict]]:
    source = [x for x in items if x.get("postage_included")]
    if purpose in ("small", "storage", "large"):
        target = "large" if purpose == "large" else "small"
        source = [x for x in source if shopping_bucket(x, category["id"]) == target]
    if not source:
        return []

    metric = category["primary"]
    primary = finder_pick_items(source, category, purpose, 1)
    lowest_total = min(source, key=lambda x: (x["price"], x["unit_prices"][metric]))
    best_unit = min(source, key=lambda x: (x["unit_prices"][metric], x["price"]))

    if purpose == "large":
        role_primary, reason_primary = "まとめ買いの本命", "大容量側の中で、単価を優先して選んだ本命"
    elif purpose in ("small", "storage"):
        role_primary, reason_primary = "少量の本命", "保管量を抑えやすい候補から、総額を優先して選んだ本命"
    elif purpose == "budget":
        role_primary, reason_primary = "出費を抑える本命", "商品価格を抑えやすい候補から選んだ本命"
    else:
        role_primary, reason_primary = "この条件の本命", "選んだ条件で最も優先度の高い候補"

    candidates = [
        (role_primary, reason_primary, primary[0] if primary else best_unit),
        ("支払総額が低い", f"商品価格 {yen(lowest_total['price'])}。一度の支払いを抑えたいときの候補", lowest_total),
        ("単価がいちばん低い", f"{category['primary_label']} {yen(best_unit['unit_prices'][metric])}。単価を最優先した候補", best_unit),
    ]

    ordered = sorted(source, key=lambda x: (x["unit_prices"][metric], x["price"]))
    seen = set()
    result = []
    for role, reason, item in candidates:
        key = product_fingerprint(item["name"]) or item["id"]
        if key in seen:
            continue
        seen.add(key)
        result.append((role, reason, item))
    for item in ordered:
        if len(result) >= 3:
            break
        key = product_fingerprint(item["name"]) or item["id"]
        if key in seen:
            continue
        seen.add(key)
        result.append(("比較候補", "同じ条件で比較しやすい次点候補", item))
    return result[:3]


def recommendation_reason(item: dict, category: dict, purpose: str, position: int) -> str:
    if purpose == "budget":
        return "支払総額を抑えやすい候補" if position == 1 else "商品価格が低めの候補"
    if purpose == "storage":
        return "合計量が少量側・商品価格が低い候補" if position == 1 else "合計量が少量側の候補"
    if purpose == "small":
        return "少量側から商品価格の低い順で選定"
    if purpose == "large":
        return "大容量側の中で単価が安い候補"
    return "この条件で単価が安い候補" if position == 1 else "同じ売り場で単価が低い候補"


def finder_product_card(item: dict, category: dict, position: int, purpose: str, reason_override: str = "", role_label: str = "") -> str:
    primary = item["unit_prices"][category["primary"]]
    image = product_image_html(item) or category_illustration(category["id"], True)
    reason = reason_override or recommendation_reason(item, category, purpose, position)
    cta_label, cta_variant = cta_copy(item, "finder", position)
    role = role_label or category["name"]
    return f"""<article class="finder-product discovery-product">
<div class="finder-product-media">{image}</div>
<div class="finder-product-copy">
<div class="finder-product-role">{html.escape(role)}</div>
<div class="finder-product-price">{yen(primary)} <small>{html.escape(category["primary_label"])}</small></div>
<span class="finder-product-rank">{html.escape(category["name"])}</span>
{product_identity_html(item, category, "finder-product-name")}
<div class="finder-product-meta">商品価格 ¥{item["price"]:,} · {html.escape(quantity_text(item, category["id"]))}</div>
<div class="finder-why"><span>選定理由</span>{html.escape(reason)}</div>
<a class="cta" href="{html.escape(item["url"], quote=True)}" target="_blank" rel="nofollow sponsored noopener"
 data-affiliate="rakuten" data-position="quick_finder_result" data-category="{category['id']}" data-product-id="{html.escape(item['id'], quote=True)}"
 data-product-name="{html.escape(item['name'], quote=True)}" data-rank="{position}" data-metric="{category['primary']}"
 data-unit-price="{primary:.6f}" data-shipping="{item['shipping_status']}" {cta_attrs(cta_variant)}>{html.escape(cta_label)}</a>
<div class="discovery-secondary"><div class="trend-row">{price_history_badges(item)}</div>
{product_history_details(item)}
{product_action_buttons(item, category, primary)}</div>
</div></article>"""


def product_action_buttons(item: dict, category: dict, primary: float) -> str:
    quantity = quantity_text(item, category["id"])
    signal_label, signal_tone, _ = price_signal(item)
    attrs = (
        f'data-product-id="{html.escape(item["id"], quote=True)}" '
        f'data-product-name="{html.escape(item["name"], quote=True)}" '
        f'data-product-category="{category["id"]}" '
        f'data-product-category-name="{html.escape(category["name"], quote=True)}" '
        f'data-product-price="{item["price"]}" '
        f'data-product-unit="{primary:.6f}" '
        f'data-product-unit-label="{html.escape(category["primary_label"], quote=True)}" '
        f'data-product-metric="{category["primary"]}" '
        f'data-product-shipping="{item["shipping_status"]}" '
        f'data-product-signal="{html.escape(signal_label, quote=True)}" '
        f'data-product-signal-tone="{html.escape(signal_tone, quote=True)}" '
        f'data-product-quantity="{html.escape(quantity, quote=True)}" '
        f'data-product-url="{html.escape(item["url"], quote=True)}" '
        f'data-product-image="{html.escape(item["image"] or "", quote=True)}"'
    )
    return f"""<div class="product-actions" {attrs}>
<button type="button" class="utility-btn" data-save-product>＋ 買い物メモ</button>
<button type="button" class="utility-btn" data-compare-product>＋ 比較する</button>
</div>"""

def category_insights_html(category: dict, items: list[dict]) -> str:
    if not items:
        return ""
    metric = category["primary"]
    ordered = sorted(items, key=lambda x: x["unit_prices"][metric])
    best = ordered[0]["unit_prices"][metric]
    third = ordered[min(2, len(ordered)-1)]["unit_prices"][metric]
    cheapest_total = min(items, key=lambda x: x["price"])
    large_items = [x for x in items if shopping_bucket(x, category["id"]) == "large"]
    large_best = min(large_items, key=lambda x: x["unit_prices"][metric]) if large_items else None
    diff = max(0, third - best)
    large_label = "合計12L超" if category["id"] in {"carbonated-water", "mineral-water"} else "大容量側"
    large_html = (
        f"""<div class="insight-card"><span>{large_label}の注目</span><strong>{yen(large_best["unit_prices"][metric])}</strong><small>{html.escape(category["primary_label"])}</small></div>"""
        if large_best else
        f"""<div class="insight-card"><span>{large_label}</span><strong>—</strong><small>現在候補なし</small></div>"""
    )
    return f"""<section class="section insight-section">
<div class="section-kicker">PRICE SNAPSHOT</div>
<h2>いまの価格差をひと目で。</h2>
<div class="insight-grid">
<div class="insight-card"><span>1位と3位の差</span><strong>{yen(diff)}</strong><small>{html.escape(category["primary_label"])}の差</small></div>
<div class="insight-card"><span>支払総額が低い候補</span><strong>¥{cheapest_total["price"]:,}</strong><small>{html.escape(quantity_text(cheapest_total, category["id"]))}</small></div>
{large_html}
</div>
<p class="fine">単価だけでなく、支払総額や保管量も見て選べます。価格は取得時点の参考値です。</p>
</section>"""


def breadcrumb_json_ld(items: list[tuple[str, str]]) -> str:
    data = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": index, "name": name, "item": url}
            for index, (name, url) in enumerate(items, start=1)
        ],
    }
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False) + '</script>'


def item_list_json_ld(items: list[dict], category: dict, limit: int = 10) -> str:
    data = {
        "@context": "https://schema.org",
        "@type": "ItemList",
        "name": f"{category['name']}のコスパ比較",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": index,
                "name": item["name"],
                "url": item["url"],
            }
            for index, item in enumerate(items[:limit], start=1)
        ],
    }
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False) + '</script>'


def utility_panels_html() -> str:
    return f"""<button class="saved-fab" type="button" data-open-saved>＋ 買い物メモ <span data-saved-count>0</span></button>
<div class="compare-bar" data-compare-bar hidden>
<div><strong>比べるかご</strong><span data-compare-summary>0/3</span></div>
<div class="compare-bar-items" data-compare-bar-items></div>
<button type="button" class="compare-open" data-open-compare>選んだ商品を比べる</button>
<button type="button" class="compare-memo" data-open-saved>メモ</button>
<button type="button" class="compare-clear" data-clear-compare>クリア</button>
</div>
<div class="utility-modal" data-saved-modal role="dialog" aria-modal="true" aria-labelledby="saved-title" hidden>
<div class="utility-sheet">
<button class="utility-close" type="button" data-close-saved aria-label="買い物メモを閉じる">×</button>
<div class="section-kicker">SAVE → COMPARE → CHECK</div><h2 id="saved-title">買い物メモ</h2>
<p class="utility-lead">気になる商品を残して、同じ食品を最大3つまで比較。価格の状態を見てから楽天で最終確認できます。</p>
<p><a class="saved-watch-link" href="{SITE_URL}saved/">保存商品の値下がり・価格履歴を見る →</a></p>
<div data-saved-list></div>
</div></div>
<div class="site-toast" data-toast role="status" aria-live="polite" hidden></div>
<div class="utility-modal" data-compare-modal role="dialog" aria-modal="true" aria-labelledby="compare-title" hidden>
<div class="utility-sheet utility-sheet-wide">
<button class="utility-close" type="button" data-close-compare aria-label="商品比較を閉じる">×</button>
<div class="section-kicker">COMPARE BEFORE YOU BUY</div><h2 id="compare-title">選んだ商品を比較</h2>
<p class="utility-lead">単価・商品価格・送料を、選んだ商品ごとに確認できます。</p>
<div data-compare-table></div>
</div></div>"""


def top3_html(items: list[dict], category: dict, show_pack_size: bool = False) -> str:
    if not items:
        return ""
    cards = []
    labels = ["いまの最安", "2位", "3位"]
    medal = ["01", "02", "03"]
    best_primary = items[0]["unit_prices"][category["primary"]]
    for index, item in enumerate(items[:3]):
        rank = index + 1
        primary = item["unit_prices"][category["primary"]]
        diff = max(0, primary - best_primary)
        diff_text = "最安" if rank == 1 else f"最安との差 +{yen(diff)}"
        cta_label, cta_variant = cta_copy(item, "top3", rank)
        image = product_image_html(item, "podium-img") or category_illustration(category["id"], True)
        pack_detail = ''
        if show_pack_size and category['id'] == 'pack-rice':
            grams = item['quantity'].get('unit_weight_g')
            per_100g = item['unit_prices'].get('per_100g')
            if grams and per_100g is not None:
                pack_detail = f'<p class="podium-detail podium-size-comparison">1食 {grams:g}g ・ 100gあたり {yen(per_100g)}</p>'
        cards.append(f"""<article class="podium-card rank-{rank}">
<div class="podium-head"><span class="podium-medal">{medal[index]}</span><span>{labels[index]}</span></div>
<div class="podium-badges">{item_badges(item, category, rank)}</div>
<div class="podium-media">{image}</div>
{product_identity_html(item, category, "podium-name")}
<div class="podium-unit">{yen(primary)}</div>
<div class="podium-label">{html.escape(category["primary_label"])}</div>
{pack_detail}
<div class="trend-row">{price_history_badges(item)}</div>
<div class="podium-diff">{html.escape(diff_text)}</div>
<div class="podium-detail">{html.escape(quantity_text(item, category["id"]))} ・ ¥{item["price"]:,}</div>
{product_history_details(item)}
{product_action_buttons(item, category, primary)}
<a class="cta podium-cta" href="{html.escape(item["url"], quote=True)}" target="_blank" rel="nofollow sponsored noopener"
 data-affiliate="rakuten" data-position="top3_card" data-category="{category['id']}" data-product-id="{html.escape(item['id'], quote=True)}"
 data-product-name="{html.escape(item['name'], quote=True)}" data-rank="{rank}" data-metric="{category['primary']}"
 data-unit-price="{primary:.6f}" data-shipping="{item['shipping_status']}" {cta_attrs(cta_variant)}>{html.escape(cta_label)}</a>
</article>""")
    return f"""<section class="section podium-section">
<div class="section-kicker">まずはここから</div>
<h2>この売り場のおすすめ棚 <small>送料込み TOP{min(3, len(items))}</small></h2>
<p class="sub">現在取得できた商品の中で、{html.escape(category["primary_label"])}が安い順です。</p>
<div class="podium-grid">{''.join(cards)}</div>
</section>"""


SHOPPING_INTENTS = {
    "cheap": ("今日、単価の良いものを", "値下がりと各売り場の単価上位から"),
    "large": ("まとめてストックしたい", "大容量側の、単価が低い候補へ"),
    "small": ("少量で気軽に買いたい", "少量側の、商品価格が低い候補へ"),
    "budget": ("支払総額を抑えたい", "各売り場で、商品価格が低い候補へ"),
    "storage": ("収納する量を抑えたい", "合計量が少量側の候補へ"),
    "known": ("買うものは決まっている", "食品の売り場を選んで比べる"),
}


def cross_shelf_items(results: dict, purpose: str, used: set | None = None, day: str = '') -> list[tuple]:
    # One candidate per aisle: never rank unlike units against one another.
    selected = []
    deals, _ = deal_entries(results)
    for category in active_categories(results):
        items, _ = results.get(category["id"], ([], []))
        picks = finder_pick_items(items, category, purpose, None if used is not None else 3)
        if purpose == "cheap":
            drops = [entry[4] for entry in deals if entry[3]["id"] == category["id"]]
            if drops:
                picks = drops
            elif day and picks:
                # Discovery only: rotate among top-three offers within 5% of
                # the category minimum. Comparison rankings stay price-sorted.
                best = picks[0]['unit_prices'][category['primary']]
                near = [x for x in picks[:3] if x['unit_prices'][category['primary']] <= best * 1.05]
                offset = int(hashlib.sha256((day + category['id']).encode()).hexdigest(), 16) % len(near)
                picks = near[offset:] + near[:offset]
        if picks:
            # Static shelves can use the next eligible candidate; Finder keeps its best match.
            identity = lambda item: product_fingerprint(item["name"]) or item["id"]
            pick = next((item for item in picks if identity(item) not in (used or set())), picks[0])
            selected.append((category, pick))
            if used is not None:
                used.add(identity(pick))
    return selected


def market_shelf_html(entries: list[tuple], title: str, shelf_id: str, purpose: str = "cheap", note: str = "") -> str:
    cards = []
    for i, (category, item) in enumerate(entries, 1):
        delta = (item.get("price_history") or {}).get("price_delta")
        uses_drop = purpose == "cheap" and shelf_id in ("today", "finder-all-cheap")
        reason = "前回取得時より価格が下がった掲載商品" if uses_drop and delta is not None and delta < 0 else ""
        cards.append(finder_product_card(item, category, i, purpose, reason))
    cards = "".join(cards)
    if not shelf_id.startswith("finder-"):
        cards = cards.replace('data-position="quick_finder_result"', 'data-position="market_shelf"')
    if not cards:
        cards = '<p class="shelf-empty">この条件の掲載候補は現在ありません。別の買い方や売り場も見てみましょう。</p>'
    return f'''<section class="market-shelf" data-market-shelf="{shelf_id}">
<div class="shelf-heading"><span class="section-kicker">MARKET SHELF</span><h3>{html.escape(title)}</h3></div>
<p class="sub">{html.escape(note)}</p><p class="shelf-assurance">この棚は送料込み確認済みの商品から選定</p><p class="shelf-mobile-hint">棚を横に見る →</p><div class="finder-products">{cards}</div></section>'''


def recommendation_shelf_html(category: dict, recommendations: list[tuple[str, str, dict]], title: str, shelf_id: str, purpose: str, note: str) -> str:
    cards = "".join(
        finder_product_card(item, category, index, purpose, reason, role)
        for index, (role, reason, item) in enumerate(recommendations, 1)
    )
    if not cards:
        cards = '<p class="shelf-empty">この条件の掲載候補は現在ありません。別の買い方も見てみましょう。</p>'
    return f'''<section class="market-shelf recommendation-shelf" data-market-shelf="{shelf_id}" data-recommendation-shelf="true">
<div class="shelf-heading"><span class="section-kicker">YOUR THREE PICKS</span><h3>{html.escape(title)}</h3></div>
<p class="sub">{html.escape(note)}</p><p class="shelf-assurance">同じ食品の中で、役割の違う候補を最大3つに整理</p><div class="finder-products">{cards}</div></section>'''


def today_market_html(results: dict, updated: datetime | None = None) -> str:
    entries = cross_shelf_items(results, "cheap", day=updated.strftime('%Y-%m-%d') if updated else '')
    # A genuine drop can lead the display; this is editorial placement, not a global rank.
    entries.sort(key=lambda entry: 0 if ((entry[1].get("price_history") or {}).get("price_delta") or 0) < 0 else 1)
    deals, has_history = deal_entries(results)
    history_note = "実際の値下がりを確認した商品を優先。" if deals else "今回は値下がり候補なし。" if has_history else "価格履歴を蓄積中。"
    history_note += "値下がりのない売り場は、単価上位3件かつ最安との差5%以内から日替わりで紹介します。"
    return f'''<section class="section deal-section" id="today-market">
<div class="section-kicker">A LITTLE DISCOVERY, TODAY</div><h2>今日のマルシェ、まずはこの棚から。</h2>
{market_shelf_html(entries, "本日のおすすめ棚", "today", note=history_note+" 食品をまたぐ順位・品質のおすすめではありません。")}
<a class="deal-more" href="deals/" data-start-route="deals">今日のお買い得・価格履歴を見る →</a>
</section>'''


def discovery_shelves_html(results: dict) -> str:
    used = {product_fingerprint(item["name"]) or item["id"] for _, item in cross_shelf_items(results, "cheap")}
    return '<section class="section discovery-shelves"><div class="section-kicker">A WALK THROUGH THE MARKET</div><h2>こんな買い方も、いいかもしれない。</h2>'+''.join(
        market_shelf_html(cross_shelf_items(results, key, used), title, "discover-"+key, key, note)
        for key,title,note in [("large","まとめて備える棚","各売り場の大容量側から単価の低い候補を1つずつ。保管場所・消費量・賞味期限は購入前に確認してください。"), ("small","小さく買ってみる棚","各売り場の少量側から商品価格の低い候補を1つずつ。異なる食品の単価は順位づけしません。")])+'</section>'


def choice_finder_html(results: dict) -> str:
    active = {c['id']:c for c in active_categories(results)}
    choices = ''
    for aisle in AISLES:
        members = [active[cid] for cid in aisle['categories'] if cid in active]
        if not members: continue
        buttons = ''.join(f'<button class="finder-category" type="button" aria-pressed="false" data-finder-category="{c["id"]}" data-finder-name="{html.escape(c["name"], quote=True)}"><span>{html.escape(c["name"])}</span><small>{html.escape(c["primary_label"])}</small></button>' for c in members)
        choices += f'<details class="finder-aisle"><summary>{html.escape(aisle["name"])}<small>{len(members)}カテゴリ</small></summary><div class="finder-options finder-category-options">{buttons}</div></details>'
    intents = ''.join(f'''<button type="button" data-finder-purpose="{key}" aria-pressed="false"><span class="intent-number">0{i}</span><span><strong>{label}</strong><small>{hint}</small></span><span aria-hidden="true">↗</span></button>''' for i,(key,(label,hint)) in enumerate(((k,v) for k,v in SHOPPING_INTENTS.items() if k in ("large","small","budget","storage")),1))
    routes = ''.join(f'<button class="{ "route-main" if key == "advisor" else "route-shortcut" }" type="button" data-entry-route="{key}" aria-pressed="false"><span class="intent-number">{ "迷ったらこちら" if key == "advisor" else "ショートカット" }</span><span><strong>{label}</strong><small>{hint}</small></span><span aria-hidden="true">→</span></button>' for key,label,hint in [('advisor','わたしに合う買い方で探す','量と出費を選ぶだけ。あなた向けの棚へ。'),('deal','今日のお得を見る','値下がりと、売り場の単価上位から'),('known','買うものが決まっている','いつもの食品の売り場へ')])
    panels=[]
    for purpose in ("cheap","small","large","budget","storage"):
        label=SHOPPING_INTENTS[purpose][0]
        entries=cross_shelf_items(results,purpose)
        panels.append(f'<div class="finder-picks" data-finder-picks="all:{purpose}" hidden>'+market_shelf_html(entries,label,"finder-all-"+purpose,purpose,"送料込み確認済み。各売り場から1候補ずつ。単位が異なる食品を順位づけしません。")+'</div>')
        for c in active_categories(results):
            recommendations=finder_recommendations(results.get(c['id'],([],[]))[0],c,purpose)
            note='掲載候補内の比較。少量の基準：ご飯24食以下、米5kg以下、水合計12L以下、穀物・パスタ合計1kg以下、カレー・麺12食以下。収納寸法の判定ではありません。'
            panels.append(f'<div class="finder-picks" data-finder-picks="{c["id"]}:{purpose}" hidden>'+recommendation_shelf_html(c,recommendations,c['name']+' · '+label,'finder-'+c['id']+'-'+purpose,purpose,note)+f'<a class="finder-all" href="categories/{c["id"]}/?pick={purpose}#included">この売り場の商品一覧へ →</a></div>')
    return f'''<section class="section finder" id="quick-finder" data-finder>
<div class="finder-intro"><div><div class="section-kicker">LET’S FIND YOUR SHELF</div><h2>今日は、どう探す？</h2><p class="sub">買うものが決まっていなくても大丈夫。気分に合う棚から見ていきましょう。</p></div><div class="finder-guide">{guide_mascot(True)}<span>一緒に、棚を探しましょう。</span></div></div>
<div class="finder-stage" data-finder-route-stage><div class="finder-options finder-route-options">{routes}</div></div>
<div class="finder-stage" data-finder-purpose-stage hidden><button class="finder-back" type="button" data-finder-back>← 探し方に戻る</button><div class="finder-question"><span>YOUR SHOPPING</span><strong>どんな量・出費で買いたい？</strong></div><div class="finder-options finder-purpose-options">{intents}</div></div>
<p class="finder-status" data-finder-status role="status" aria-live="polite"></p>
<div class="finder-stage" data-finder-category-stage hidden><button class="finder-back" type="button" data-finder-back>← 探し方に戻る</button><div class="finder-question"><span>STEP 2</span><strong>何を探してる？</strong></div><div class="finder-aisles">{choices}</div></div>
<div class="finder-stage finder-result-stage" data-finder-result-stage hidden><div class="finder-result-actions"><button class="finder-back" type="button" data-finder-reset>← 探し方を変える</button><button class="finder-back" type="button" data-finder-narrow>売り場を絞る →</button></div><div class="finder-remember-tools"><button type="button" data-finder-remember aria-pressed="false">この買い方を次回も使う</button><span data-finder-memory-status aria-live="polite">記憶は任意。検索語や購入履歴は保存しません。</span></div>{''.join(panels)}</div></section>'''


def item_badges(item: dict, category: dict, rank: int) -> str:
    badges = []
    if rank == 1 and item["postage_included"]:
        badges.append('<span class="tag best">最安候補</span>')
    elif rank <= 3 and item["postage_included"]:
        badges.append('<span class="tag top-badge">TOP3</span>')
    # A small bottle can still be a large 48-bottle purchase. Badges describe
    # total shopping/storage volume, while the size filter keeps bottle-size units.
    size = shopping_bucket(item, category["id"])
    if category["id"] in {"carbonated-water", "mineral-water"}:
        if size == "small":
            badges.append('<span class="tag lifestyle">合計12L以下</span>')
        elif size == "large":
            badges.append('<span class="tag lifestyle">合計12L超</span>')
    elif size == "small":
        badges.append('<span class="tag lifestyle">少量向き</span>')
    elif size == "large":
        badges.append('<span class="tag lifestyle">まとめ買い向き</span>')
    return " ".join(badges)


def comparison_flow_html() -> str:
    return """<section class="section flow-section">
<div class="section-kicker">HOW IT WORKS</div>
<h2>値札だけでは分からない「本当の安さ」を3ステップで。</h2>
<div class="flow-grid">
<div class="flow-card"><div class="flow-icon"></div><strong>1. 商品情報を取得</strong><p>価格・容量・個数・送料条件を楽天の商品情報から確認。</p></div>
<div class="flow-arrow">→</div>
<div class="flow-card"><div class="flow-icon"></div><strong>2. 同じ単位にそろえる</strong><p>1食・1kg・1L・100gあたりへ換算して比較できる形に。</p></div>
<div class="flow-arrow">→</div>
<div class="flow-card"><div class="flow-icon"></div><strong>3. 安い順で見る</strong><p>数量が曖昧な商品は外し、送料込みの商品を先にランキング。</p></div>
</div>
</section>"""


CSS = (Path(__file__).parent / "marche.css").read_text(encoding="utf-8") + (Path(__file__).parent / "market.css").read_text(encoding="utf-8")


JS = Path(__file__).with_name('market.js').read_text(encoding='utf-8')


def bucket(item: dict, category_id: str) -> str:
    q = item["quantity"]
    if category_id == "pack-rice":
        return "small" if q["count"] <= 24 else "large"
    if category_id == "rice":
        return "small" if q["total_weight_g"] <= 5000 else "large"
    if category_id == "carbonated-water":
        return "small" if q["unit_volume_ml"] <= 600 else "large"
    if category_id in {"mineral-water"}:
        return "small" if q["total_volume_ml"] <= 12000 else "large"
    if category_id in {"retort-curry", "bag-noodles", "cup-noodles"}:
        return "small" if q["count"] <= 12 else "large"
    if category_id == "dried-wakame":
        return "small" if q["total_weight_g"] <= 100 else "large"
    if category_id in {"oatmeal", "pasta", "granola", "dry-udon", "cake-flour", "dry-somen"}:
        return "small" if q["total_weight_g"] <= 1000 else "large"
    return "all"


def rows_html(items: list[dict], category: dict, start_rank: int = 1) -> str:
    rows = []
    for rank, item in enumerate(items, start=start_rank):
        primary_metric = category["primary"]
        secondary_metric = category["secondary"]
        primary = item["unit_prices"][primary_metric]
        cta_label, cta_variant = cta_copy(item, "table", rank)
        secondary = (
            f'<div class="secondary-unit">{html.escape(category["secondary_label"])} {yen(item["unit_prices"].get(secondary_metric))}</div>'
            if secondary_metric else ""
        )
        image = (
            f'<img class="product-img" src="{html.escape(item["image"], quote=True)}" alt="" width="72" height="72" loading="lazy">'
            if item["image"] else ""
        )
        shipping = '<span class="tag ok">送料込み</span>' if item["postage_included"] else '<span class="tag warn">送料別・要確認</span>'
        promo = '<span class="tag warn">セール/クーポン表記</span>' if item["promotion_mentioned"] else ""
        recommendation = item_badges(item, category, rank)
        attrs = f'data-price="{item["price"]}" ' + " ".join(
            f'data-{key}="{value:.6f}"'
            for key, value in item["unit_prices"].items()
        )
        rank_html = f'<span class="rank top">{rank}</span>' if rank <= 3 else f'<span class="rank">{rank}</span>'
        search_text = html.escape((item["name"] + " " + item["shop"]).lower(), quote=True)
        rows.append(
            f"""<tr data-bucket="{bucket(item, category['id'])}" data-shopping-bucket="{shopping_bucket(item, category['id'])}" data-search-text="{search_text}" {attrs}>
<td data-cell="rank" data-rank>{rank_html}</td>
<td data-cell="image">{image}</td>
<td data-cell="product">{product_identity_html(item, category)}<div class="shop">{html.escape(item['shop'])}</div><div class="product-badges">{recommendation} {shipping} {promo}</div><div class="trend-row">{price_history_badges(item)}</div>{product_history_details(item)}</td>
<td data-cell="quantity">{html.escape(quantity_text(item, category['id']))}</td>
<td data-cell="price">¥{item['price']:,}</td>
<td data-cell="unit"><div class="unit">{yen(primary)}</div><div class="unit-label">{html.escape(category['primary_label'])}</div>{secondary}</td>
<td data-cell="cta">{product_action_buttons(item, category, primary)}<a class="cta" href="{html.escape(item['url'], quote=True)}" target="_blank" rel="nofollow sponsored noopener"
 data-affiliate="rakuten" data-position="comparison_table" data-category="{category['id']}" data-product-id="{html.escape(item['id'], quote=True)}"
 data-product-name="{html.escape(item['name'], quote=True)}" data-rank="{rank}" data-metric="{primary_metric}"
 data-unit-price="{primary:.6f}" data-shipping="{item['shipping_status']}" {cta_attrs(cta_variant)}>{html.escape(cta_label)}</a></td>
</tr>"""
        )
    return "".join(rows)


def comparison_table(
    items: list[dict],
    category: dict,
    title: str,
    note: str,
    start_rank: int = 1,
    collapsed: bool = False,
) -> str:
    if not items:
        return ""

    options = [
        f'<option value="{category["primary"]}">{category["primary_label"]}が安い順</option>',
        '<option value="price">商品価格が安い順</option>',
    ]
    if category["secondary"]:
        options.insert(
            1,
            f'<option value="{category["secondary"]}">{category["secondary_label"]}が安い順</option>',
        )

    content = f"""<section class="comparison-inner" data-comparison data-start-rank="{start_rank}">
<h2>{html.escape(title)}</h2>
<p class="sub">{html.escape(note)}</p>
<div class="toolbar">
<input type="search" data-search data-category="{category['id']}" placeholder="商品名・ショップ名で絞る" aria-label="{html.escape(category['name'])}の商品名・ショップ名で絞る">
<select data-sort data-category="{category['id']}" aria-label="並び順">{''.join(options)}</select>
<select data-filter data-category="{category['id']}" aria-label="容量・数量で絞る">
<option value="all">容量・数量すべて</option>
<option value="small">{html.escape(category['filter_small'])}</option>
<option value="large">{html.escape(category['filter_large'])}</option>
</select>
</div>
<p class="sub" data-intent-note></p><div class="empty-filter" data-empty-filter>条件に合う商品がありません。検索語や容量条件を変えてください。</div>
<div class="table"><table>
<thead><tr><th>順</th><th></th><th>商品</th><th>数量</th><th>商品価格</th><th>単価</th><th>販売先</th></tr></thead>
<tbody>{rows_html(items, category, start_rank)}</tbody>
</table></div>
</section>"""
    if not collapsed:
        return content
    return f"""<details class="more-products" data-more-products>
<summary>{html.escape(title)} <span>＋</span></summary>
{content}
</details>"""

def faq_json_ld(faqs: list[tuple[str, str]]) -> str:
    data = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": question,
                "acceptedAnswer": {"@type": "Answer", "text": answer},
            }
            for question, answer in faqs
        ],
    }
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False) + '</script>'


def faq_html(faqs: list[tuple[str, str]]) -> str:
    items = "".join(
        f"""<details class="faq-item"><summary>{html.escape(question)}</summary><p>{html.escape(answer)}</p></details>"""
        for question, answer in faqs
    )
    return f"""<section class="section faq-section"><div class="section-kicker">FAQ</div><h2>よくある質問</h2>{items}</section>"""


def category_faq(category: dict) -> list[tuple[str, str]]:
    return [
        (
            f"{category['name']}は何を基準に並べていますか？",
            f"送料込み確認済みの商品を、主に{category['primary_label']}が安い順で並べています。",
        ),
        (
            "クーポンやポイントは単価に含めていますか？",
            "通常価格を公平に比べるため、クーポンやポイントは自動的に単価へ差し引いていません。",
        ),
        (
            "数量が選べる商品はランキングに入りますか？",
            "購入する容量や個数を商品情報から一意に確定できない場合は、誤比較を防ぐためランキングから除外します。",
        ),
    ]


def guide_filter_items(spec: dict, items: list[dict], category: dict) -> list[dict]:
    mode = spec["mode"]
    if mode == "large":
        picked = [x for x in items if bucket(x, category["id"]) == "large"]
    elif mode == "pack_200":
        picked = [x for x in items if 180 <= float(x["quantity"].get("unit_weight_g") or 0) <= 210]
    elif mode == "rice_5kg":
        picked = [x for x in items if 4500 <= float(x["quantity"].get("total_weight_g") or 0) <= 5500]
    elif mode == "rice_10kg":
        picked = [x for x in items if 9000 <= float(x["quantity"].get("total_weight_g") or 0) <= 11000]
    elif mode == "count_24":
        picked = [x for x in items if int(x["quantity"].get("count") or 0) == 24]
    elif mode == "count_48":
        picked = [x for x in items if int(x["quantity"].get("count") or 0) == 48]
    elif mode == "oats_1kg":
        picked = [x for x in items if 900 <= float(x["quantity"].get("total_weight_g") or 0) <= 1100]
    elif mode == "pack_count_24":
        picked = [x for x in items if int(x["quantity"].get("count") or 0) == 24]
    elif mode == "pack_count_40plus":
        picked = [x for x in items if int(x["quantity"].get("count") or 0) >= 40]
    elif mode == "water_500_24":
        picked = [x for x in items if 450 <= float(x["quantity"].get("unit_volume_ml") or 0) <= 600 and int(x["quantity"].get("count") or 0) == 24]
    elif mode == "water_500_48":
        picked = [x for x in items if 450 <= float(x["quantity"].get("unit_volume_ml") or 0) <= 600 and int(x["quantity"].get("count") or 0) == 48]
    elif mode == "water_1l":
        picked = [x for x in items if 900 <= float(x["quantity"].get("unit_volume_ml") or 0) <= 1100]
    elif mode == "rice_musenmai":
        picked = [x for x in items if "無洗米" in x["name"]]
    elif mode == "oats_rolled":
        picked = [x for x in items if re.search(r"ロールド\s*オーツ|ロールドオーツ", x["name"], re.I)]
    elif mode == "oats_quick":
        picked = [x for x in items if re.search(r"クイック\s*オーツ|クイックオーツ", x["name"], re.I)]
    elif mode == "new_water_500_24":
        picked = [x for x in items if 450 <= float(x["quantity"].get("unit_volume_ml") or 0) <= 600 and int(x["quantity"].get("count") or 0) == 24]
    elif mode == "new_water_2l":
        picked = [x for x in items if 1800 <= float(x["quantity"].get("unit_volume_ml") or 0) <= 2200]
    elif mode == "unit_weight_500":
        picked = [x for x in items if 450 <= float(x["quantity"].get("unit_weight_g") or 0) <= 550]
    elif mode == "unit_weight_500plus":
        picked = [x for x in items if float(x["quantity"].get("unit_weight_g") or 0) >= 500]
    elif mode == "count_10plus":
        picked = [x for x in items if int(x["quantity"].get("count") or 0) >= 10]
    elif mode == "count_30plus":
        picked = [x for x in items if int(x["quantity"].get("count") or 0) >= 30]
    elif mode == "count_12":
        picked = [x for x in items if int(x["quantity"].get("count") or 0) == 12]
    else:
        picked = list(items)
    return picked


def guide_faq(spec: dict, category: dict) -> list[tuple[str, str]]:
    return [
        (
            f"{spec['title']}では何を比べていますか？",
            f"楽天から取得した商品情報をもとに、数量を確定できる商品だけを{category['primary_label']}へ換算して比較しています。",
        ),
        (
            "送料はランキングにどう反映していますか？",
            "主ランキングは楽天APIの送料フラグが「込み」で、商品名に地域別追加送料や送料無料の対象外地域が明記されていない商品を対象にしています。地域別追加送料や送料無料の対象外地域が明記された商品は「送料別・要確認」に分けます。配送先ごとの最終支払額と在庫は販売店で確認してください。",
        ),
        (
            "一番上の商品が必ず自分に最適ですか？",
            "単価だけでなく、保管場所、支払総額、内容量、ブランドなども確認して選ぶのがおすすめです。",
        ),
    ]


def eligible_auto_guides(results: dict, min_items: int = 3) -> list[dict]:
    category_by_id = {category["id"]: category for category in CATEGORIES}
    eligible = []
    for spec in AUTO_GUIDE_RULES:
        category = category_by_id[spec["category_id"]]
        included, _ = results.get(category["id"], ([], []))
        matched = guide_filter_items(spec, included, category)
        if len(matched) >= min_items:
            enriched = dict(spec)
            enriched["matched_count"] = len(matched)
            eligible.append(enriched)
    return eligible


def publication_guides(results: dict) -> tuple[list[dict], dict]:
    """Apply the same inventory floor to every guide; consolidate identical lists."""
    published, aliases, signatures = [], {}, {}
    for spec in GUIDE_SPECS + eligible_auto_guides(results):
        category = next(c for c in CATEGORIES if c['id'] == spec['category_id'])
        picked = guide_filter_items(spec, results.get(category['id'], ([], []))[0], category)
        if len(picked) < MIN_CATEGORY_ITEMS:
            continue
        signature = (category['id'], tuple(sorted(x['id'] for x in picked)))
        if signature in signatures:
            aliases[spec['slug']] = signatures[signature]
            continue
        signatures[signature] = spec['slug']
        published.append(spec)
    return published, aliases


def optimization_report(results: dict, auto_guides: list[dict], updated: datetime, audits: dict | None = None) -> dict:
    category_rows = {}
    total_included = 0
    history_ready = 0
    low_inventory = []
    for category in CATEGORIES:
        included, other = results.get(category["id"], ([], []))
        total_included += len(included)
        ready = sum(
            1 for item in included
            if int((item.get("price_history") or {}).get("observed_days") or 0) >= 2
        )
        history_ready += ready
        category_rows[category["id"]] = {
            "name": category["name"],
            "comparison_unit": category["primary_label"],
            "publication_status": "active" if category in active_categories(results) else "deferred_insufficient_safe_inventory",
            "quality_audit": (audits or {}).get(category["id"], {}),
            "included_count": len(included),
            "shipping_unknown_count": len(other),
            "history_ready_count": ready,
            "history_ready_rate": round(ready / len(included), 4) if included else 0,
        }
        if len(included) < 15:
            low_inventory.append(category["id"])

    deals, _ = deal_entries(results)
    history_rate = round(history_ready / total_included, 4) if total_included else 0
    priorities = []
    if low_inventory:
        priorities.append({
            "type": "product_coverage",
            "priority": 1,
            "categories": low_inventory,
            "action": "安全な掲載候補を増やす検索・解析改善を優先",
        })
    if history_rate < 0.8:
        priorities.append({
            "type": "price_history",
            "priority": 2,
            "coverage": history_rate,
            "action": "自動更新を継続し価格履歴の母数を増やす",
        })
    priorities.append({
        "type": "cta_measurement",
        "priority": 3,
        "action": "GA4でcta_variant×click_positionのaffiliate_clickを比較",
    })
    priorities.append({
        "type": "search_console",
        "priority": 4,
        "action": "継続監査でSearch Consoleのクエリ×ページ、表示回数・クリック・CTR・平均順位を取得。十分な表示がある平均順位5〜20位を優先し、データ不足ならSEO変更を見送る",
    })
    return {
        "generated_at": updated.isoformat(),
        "site_id": SITE_ID,
        "inventory": category_rows,
        "price_history": {
            "ready_count": history_ready,
            "included_count": total_included,
            "ready_rate": history_rate,
            "deal_count": len(deals),
        },
        "auto_seo": {
            "minimum_products": 3,
            "published_count": len(auto_guides),
            "pages": [
                {
                    "slug": spec["slug"],
                    "category_id": spec["category_id"],
                    "matched_count": spec.get("matched_count", 0),
                    "title": spec["title"],
                }
                for spec in auto_guides
            ],
        },
        "analytics": {
            "ga4_configured": bool(GA_ID),
            "affiliate_event": "affiliate_click",
            "dimensions": [
                "click_position",
                "cta_variant",
                "category_id",
                "rank",
                "comparison_metric",
                "page_path",
            ],
            "search_console_build_ingestion": False,
        },
        "priority_queue": priorities,
    }



def render_water_case_planner(picked: list[dict], updated: datetime) -> str:
    water_purchase = ""
    if picked:
        offers = [
            {"name": x["name"], "count": int(x["quantity"].get("count") or 0),
             "ml": float(x["quantity"].get("unit_volume_ml") or 0),
             "price": x["price"], "url": x["url"]}
            for x in picked if x.get("shipping_status") == "included"
            and int(x["quantity"].get("count") or 0) > 0
            and float(x["quantity"].get("unit_volume_ml") or 0) > 0
            and isinstance(x.get("price"), (int, float)) and x["price"] > 0
        ]
        if offers:
            payload = json.dumps(offers, ensure_ascii=False).replace("<", "\\u003c")
            water_purchase = """<section class="section explain" id="water-case-planner">
<h2>必要な本数からケース購入総額を比較</h2>
<p>1日あたりの本数と日数を入力し、同一商品の購入セット数・支払総額・余る本数を計算します。1本容量を選択して同じ容量の商品を比較します。</p>
<label>1日に飲む本数 <input id="water-daily" type="number" min="1" max="24" value="2"></label>
<label>1本容量 <select id="water-volume"></select></label>
<label>日数 <input id="water-days" type="number" min="1" max="365" value="30"></label>
<p id="water-plan-summary" aria-live="polite"></p><div id="water-plan-results" style="overflow-x:auto"></div>
<p class="note">送料込み確認済み商品の掲載価格を使用。配送先別追加送料・注文上限・在庫・クーポンは反映しません。容量の異なる商品は必要本数が同じでも飲料総量が異なるため、1本の容量を併記します。</p></section>
<script>
(()=>{
const offers=__OFFERS__,checked=__CHECKED__,daily=document.getElementById('water-daily'),days=document.getElementById('water-days'),summary=document.getElementById('water-plan-summary'),output=document.getElementById('water-plan-results');
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const volume=document.getElementById('water-volume');
const volumes=[...new Set(offers.map(o=>o.ml))].sort((a,b)=>a-b);for(const ml of volumes){const opt=document.createElement('option');opt.value=String(ml);opt.textContent=ml+'ml';volume.append(opt);}if(volumes.includes(500))volume.value='500';
function render(){
const n=Number(daily.value),d=Number(days.value);
if(!Number.isInteger(n)||n<1||n>24||!Number.isInteger(d)||d<1||d>365){summary.textContent='本数は1〜24、日数は1〜365の整数で入力してください。';output.replaceChildren();return;}
const required=n*d;summary.textContent='必要な本数：'+required.toLocaleString('ja-JP')+'本';
const stamp=Date.parse(checked);
if(!Number.isFinite(stamp)||Date.now()-stamp>48*3600000||Date.now()<stamp-3600000){output.textContent='価格確認から48時間以上経過したため購入総額は表示できません。販売店で最新価格をご確認ください。';return;}
const rows=offers.filter(o=>o.ml===Number(volume.value)).map(o=>{const sets=Math.ceil(required/o.count);return {...o,sets,total:sets*o.price,left:sets*o.count-required};}).filter(o=>o.sets>0&&o.sets<=500&&Number.isFinite(o.total)).sort((a,b)=>a.total-b.total).slice(0,10);
if(!rows.length){output.textContent='条件に合う購入候補がありません。';return;}
output.innerHTML='<table style="width:100%;min-width:600px;text-align:left"><thead><tr><th>商品</th><th>1本容量</th><th>セット本数</th><th>購入セット数</th><th>支払総額</th><th>余る本数</th><th>購入先</th></tr></thead><tbody>'+rows.map(o=>'<tr><td>'+esc(o.name)+'</td><td>'+o.ml+'ml</td><td>'+o.count+'本</td><td>'+o.sets+'セット</td><td>¥'+o.total.toLocaleString('ja-JP')+'</td><td>'+o.left+'本</td><td><a href="'+esc(o.url)+'" target="_blank" rel="nofollow sponsored noopener" data-affiliate="rakuten" data-position="water_case_planner" data-category="carbonated-water">販売店で確認</a></td></tr>').join('')+'</tbody></table>';
}daily.addEventListener('input',render);days.addEventListener('input',render);volume.addEventListener('change',render);render();
})();
</script>""".replace("__OFFERS__", payload).replace("__CHECKED__", json.dumps(updated.isoformat()))
    return water_purchase


WATER_PACK_GUIDES = {"count_24", "count_48", "water_500_24", "water_500_48"}


def render_water_pack_answer(items: list[dict], category: dict) -> str:
    """Answer first: do 48 bottles cost less as one set or as two sets of 24?"""
    best = {}
    for count in (24, 48):
        matched = [
            x for x in guide_filter_items({"mode": f"water_500_{count}"}, items, category)
            if x.get("shipping_status") == "included"
            and isinstance(x.get("price"), (int, float)) and x["price"] > 0
        ]
        if matched:
            best[count] = min(matched, key=lambda x: (x["price"], x["id"]))
    if len(best) != 2:
        return ""
    twice, once = best[24]["price"] * 2, best[48]["price"]
    if twice < once:
        heading = f"48本ほしいなら、24本を2セットのほうが¥{once - twice:,}安い"
    elif once < twice:
        heading = f"48本ほしいなら、48本セットのほうが¥{twice - once:,}安い"
    else:
        heading = "48本ほしいなら、24本を2セットでも48本セットでも同じ値段"
    cards = []
    for rank, count in enumerate((24, 48), 1):
        item = best[count]
        primary = item["unit_prices"][category["primary"]]
        outlet = "<br><strong>訳あり品です。</strong>理由を販売ページで確認してください。" if "訳あり" in item["name"] else ""
        cards.append(f"""<li><h3>{count}本セット</h3>
<p class="water-answer-price"><strong>{yen(item['price'] / count)}</strong> / 1本</p>
<p>1セット¥{item['price']:,}（送料込み）<br>1日2本なら{count // 2}日分{outlet}</p>
<p class="fine">{html.escape(item['name'][:60])}</p>
<a class="cta" href="{html.escape(item['url'], quote=True)}" target="_blank" rel="nofollow sponsored noopener"
 data-affiliate="rakuten" data-position="water_pack_answer" data-category="{category['id']}" data-product-id="{html.escape(item['id'], quote=True)}"
 data-product-name="{html.escape(item['name'], quote=True)}" data-rank="{rank}" data-metric="{category['primary']}"
 data-unit-price="{primary:.6f}" data-shipping="included">楽天で価格と在庫を見る</a></li>""")
    return f"""<section class="section water-answer" id="water-pack-answer" aria-labelledby="water-answer-title">
<style>.water-answer ul{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;list-style:none;margin:16px 0;padding:0}}.water-answer li{{min-width:0;display:flex;flex-direction:column;gap:8px;padding:18px;border:1px solid #d7dfd4;border-radius:14px;background:#fff;overflow-wrap:anywhere}}.water-answer li h3,.water-answer li p{{margin:0}}.water-answer-price strong{{font-size:30px}}.water-answer li .cta{{margin-top:auto;text-align:center}}@media(max-width:640px){{.water-answer ul{{grid-template-columns:1fr}}}}</style>
<div class="section-kicker">PR・先に答え</div>
<h2 id="water-answer-title">{heading}</h2>
<p>500ml前後で、送料込みと確認できた掲載商品の中から、いちばん安い24本と48本を比べました。</p>
<ul>{''.join(cards)}</ul>
<p class="note">24本と48本は別の商品・味の場合があります。クーポン、注文上限、配送先ごとの追加送料は入れていません。購入前に楽天で確認してください。楽天アフィリエイト広告を利用しています。</p>
</section>"""


def render_shelf_answer(category: dict, included: list[dict]) -> str:
    """Answer first on a category page: lowest unit price, and lowest amount to pay."""
    primary = category["primary"]
    eligible = [
        x for x in included
        if x.get("shipping_status") == "included"
        and isinstance(x.get("price"), (int, float)) and x["price"] > 0
        and isinstance(x["unit_prices"].get(primary), (int, float)) and x["unit_prices"][primary] > 0
    ]
    if len(eligible) < MIN_CATEGORY_ITEMS:
        return ""
    by_unit = min(eligible, key=lambda x: (x["unit_prices"][primary], x["price"], x["id"]))
    by_total = min(eligible, key=lambda x: (x["price"], x["unit_prices"][primary], x["id"]))
    if by_unit is by_total:
        picks = [("1回の支払いも単価も安い", by_unit)]
        heading = f"{category['name']}は、単価も1回の支払いもこれが最安"
    else:
        picks = [(f"{category['primary_label']}が安い", by_unit), ("1回の支払いが少ない", by_total)]
        heading = f"{category['name']}は{category['primary_label']}{yen(by_unit['unit_prices'][primary])}から。少なく買うなら¥{by_total['price']:,}から"
    cards = []
    for rank, (label, item) in enumerate(picks, 1):
        value = item["unit_prices"][primary]
        outlet = "<br><strong>訳あり品です。</strong>理由を販売ページで確認してください。" if "訳あり" in item["name"] else ""
        cards.append(f"""<li><h3>{html.escape(label)}</h3>
<p class="shelf-answer-price"><strong>{yen(value)}</strong> {html.escape(category['primary_label'])}</p>
<p>{html.escape(quantity_text(item, category['id']))}で¥{item['price']:,}（送料込み）{outlet}</p>
<p class="fine">{html.escape(compact_product_name(item['name']))}</p>
<a class="cta" href="{html.escape(item['url'], quote=True)}" target="_blank" rel="nofollow sponsored noopener"
 data-affiliate="rakuten" data-position="shelf_answer" data-category="{category['id']}" data-product-id="{html.escape(item['id'], quote=True)}"
 data-product-name="{html.escape(item['name'], quote=True)}" data-rank="{rank}" data-metric="{primary}"
 data-unit-price="{value:.6f}" data-shipping="included">楽天で価格と在庫を見る</a></li>""")
    return f"""<section class="section shelf-answer" id="shelf-answer" aria-labelledby="shelf-answer-title">
<style>.shelf-answer ul{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr));gap:14px;list-style:none;margin:16px 0;padding:0}}.shelf-answer li{{min-width:0;display:flex;flex-direction:column;gap:8px;padding:18px;border:1px solid #d7dfd4;border-radius:14px;background:#fff;overflow-wrap:anywhere}}.shelf-answer li h3,.shelf-answer li p{{margin:0}}.shelf-answer-price strong{{font-size:30px}}.shelf-answer li .cta{{margin-top:auto;text-align:center}}</style>
<div class="section-kicker">PR・先に答え</div>
<h2 id="shelf-answer-title">{html.escape(heading)}</h2>
<ul>{''.join(cards)}</ul>
<p class="note">送料込みと確認できた掲載商品だけの価格比較で、味や品質の順位ではありません。クーポン、注文上限、配送先ごとの追加送料は入れていません。価格と在庫は購入前に楽天で確認してください。楽天アフィリエイト広告を利用しています。</p>
</section>"""


def guide_page(spec: dict, category: dict, items: list[dict], updated: datetime, canonical_slug: str | None = None) -> str:
    picked = guide_filter_items(spec, items, category)
    faqs = guide_faq(spec, category)
    canonical = f"{SITE_URL}guides/{canonical_slug or spec['slug']}/"
    head = page_head(
        f"{spec['title']}｜食品コスパ比較",
        spec.get("description", spec["intro"]),
        canonical,
        faq_json_ld(faqs)
        + breadcrumb_json_ld([
            ("食品コスパ比較", SITE_URL),
            (category["name"], f"{SITE_URL}categories/{category['id']}/"),
            (spec["title"], canonical),
        ])
        + item_list_json_ld(picked, category),
    )
    if len(picked) < MIN_CATEGORY_ITEMS:
        head = head.replace('content="index,follow"', 'content="noindex,follow"')
    size_comparison = category['id'] == 'pack-rice' and spec.get('mode') == 'pack_count_24'
    offer_planner = render_planner(items, updated) if size_comparison else ""
    quantity_fallback = render_quantity_only_planner() if size_comparison and not offer_planner else ""
    planner = offer_planner or quantity_fallback
    pack_size_comparison = render_pack_size_comparison(items, updated) if size_comparison else ''
    pasta_purchase = ""
    if category['id'] == 'pasta' and picked:
        offers = [
            {"name": x["name"], "grams": float(x["quantity"].get("total_weight_g") or 0),
             "price": x["price"], "url": x["url"]}
            for x in picked if x.get("shipping_status") == "included"
            and float(x["quantity"].get("total_weight_g") or 0) > 0
            and isinstance(x.get("price"), (int, float)) and x["price"] > 0
        ][:30]
        if offers:
            payload = json.dumps(offers, ensure_ascii=False).replace("<", "\\u003c")
            pasta_purchase = """<section class="section explain" id="pasta-total-planner">
<h2>必要な食数から購入総額を比較</h2>
<p>送料込み確認済み商品のセット単位で、必要な購入数・支払総額・余る乾麺を計算します。</p>
<label>必要な食数 <input id="pasta-meals" type="number" min="1" max="500" value="24"></label>
<label>1食の乾麺量 <select id="pasta-grams"><option value="80">80g</option><option value="100" selected>100g</option><option value="120">120g</option></select></label>
<p id="pasta-plan-summary" aria-live="polite"></p><div id="pasta-plan-results" style="overflow-x:auto"></div>
<p class="note">同一商品の必要セット数を計算します。注文上限・クーポン・配送先別追加送料・在庫は反映しません。購入先で最終支払額を確認してください。</p></section>
<script>
(()=>{
const offers=__OFFERS__,checked=__CHECKED__,meals=document.getElementById('pasta-meals'),grams=document.getElementById('pasta-grams'),summary=document.getElementById('pasta-plan-summary'),output=document.getElementById('pasta-plan-results');
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const yen=n=>'¥'+n.toLocaleString('ja-JP');
function render(){
const n=Number(meals.value),g=Number(grams.value);
if(!Number.isInteger(n)||n<1||n>500){summary.textContent='食数は1〜500の整数で入力してください。';output.replaceChildren();return;}
const required=n*g;summary.textContent=n+'食 × '+g+'g = 乾麺'+required.toLocaleString('ja-JP')+'g';
if(!Number.isFinite(Date.parse(checked))||Date.now()-Date.parse(checked)>48*3600000||Date.now()<Date.parse(checked)-3600000){output.textContent='価格確認から48時間以上経過したため購入総額は表示できません。販売店で最新価格をご確認ください。';return;}
const rows=offers.map(o=>{const count=Math.ceil(required/o.grams);return {...o,count,total:count*o.price,left:Math.round(count*o.grams-required)};}).filter(o=>Number.isFinite(o.total)&&o.count>0&&o.count<=500).sort((a,b)=>a.total-b.total).slice(0,10);
output.innerHTML='<table style="width:100%;min-width:540px;text-align:left"><thead><tr><th>商品</th><th>購入数</th><th>支払総額</th><th>余る量</th><th>購入先</th></tr></thead><tbody>'+rows.map(o=>'<tr><td>'+esc(o.name)+'</td><td>'+o.count+'セット</td><td>'+yen(o.total)+'</td><td>'+o.left.toLocaleString('ja-JP')+'g</td><td><a href="'+esc(o.url)+'" target="_blank" rel="nofollow sponsored noopener" data-affiliate="rakuten" data-position="pasta_planner" data-category="pasta">販売店で確認</a></td></tr>').join('')+'</tbody></table>';
}meals.addEventListener('input',render);grams.addEventListener('change',render);render();
})();
</script>""".replace("__OFFERS__", payload).replace("__CHECKED__", json.dumps(updated.isoformat()))
    water_purchase = render_water_case_planner(picked, updated) if category['id'] == 'carbonated-water' else ''
    water_answer = (render_water_pack_answer(items, category)
                    if category['id'] == 'carbonated-water' and spec['mode'] in WATER_PACK_GUIDES else '')
    breakfast_purchase = ''
    oatmeal_servings = ''
    if category['id'] == 'oatmeal' and spec['slug'] == 'oatmeal-1kg-cost':
        breakfast_purchase = render_breakfast_planner(category, picked, updated)
        oatmeal_servings = """<section class="section explain" id="oatmeal-1kg-servings">
<h2>オートミール1kgは何日もつ？</h2>
<p>乾燥状態のオートミールを1日1食使う場合の目安です。水や牛乳を加える前の重量で計算します。</p>
<div style="overflow-x:auto"><table style="width:100%;text-align:left"><thead><tr><th scope="col">1食の量</th><th scope="col">1kgで作れる食数</th><th scope="col">30食に必要な量</th></tr></thead><tbody>
<tr><th scope="row">30g</th><td>33食＋10g</td><td>900g</td></tr>
<tr><th scope="row">40g</th><td>25食</td><td>1,200g</td></tr>
<tr><th scope="row">50g</th><td>20食</td><td>1,500g</td></tr>
<tr><th scope="row">60g</th><td>16食＋40g</td><td>1,800g</td></tr>
</tbody></table></div>
<p>1kg入りなら30gを30回食べても100g余りますが、50gを30回食べるには1.5kgが必要です。実際の商品は1kg前後で重量が異なるため、購入総額は下の計算機で確認してください。</p>
<p class="fine">食べる量の推奨ではなく、購入量を判断するための計算例です。</p>
</section>"""

    pasta_servings = ""
    if category['id'] == 'pasta':
        pasta_servings = """<section class="section explain" aria-labelledby="pasta-serving-title">
<h2 id="pasta-serving-title">パスタ500g・1kgは何食分？必要な購入量の目安</h2>
<p>乾麺を1人1食100g使う場合、500gは5食、1kgは10食分です。食べる量には個人差があるため、80g・100g・120gの3通りで確認してください。</p>
<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;min-width:300px;text-align:left">
<thead><tr><th scope="col">乾麺の量</th><th scope="col">80g／食</th><th scope="col">100g／食</th><th scope="col">120g／食</th></tr></thead>
<tbody><tr><th scope="row">500g</th><td>6食＋20g</td><td>5食</td><td>4食＋20g</td></tr>
<tr><th scope="row">1kg</th><td>12食＋40g</td><td>10食</td><td>8食＋40g</td></tr>
<tr><th scope="row">5kg</th><td>62食＋40g</td><td>50食</td><td>41食＋80g</td></tr></tbody></table></div>
<p>例えば2人で週3回、各100gを食べる場合、4週間で24食・乾麺2.4kgが必要です。500g袋なら5袋（2.5kg）、1kg袋なら3袋（3kg）が目安です。販売セットの袋数・総重量・支払総額は商品ごとに確認してください。</p>
<p class="note">食数は乾麺の重量を基準にした整数の目安です。茹でた後の重量ではありません。価格・送料・在庫を推定していません。</p>
</section>"""
    if planner:
        head = head.replace("</head>", '<link rel="stylesheet" href="../../assets/pack-rice-planner.css"></head>', 1)
    cards = top3_html(picked, category, show_pack_size=size_comparison) if picked else f"""<section class="section explain">
<h2>現在、条件に一致する掲載候補はありません</h2>
<p>別サイズの商品で穴埋めせず、条件に一致する商品を確認できたときだけ掲載します。</p>
</section>"""
    more = comparison_table(
        picked[3:],
        category,
        f"ほかの候補を見る（{max(0, len(picked)-3)}件）",
        "価格や容量条件を確認しながら比較できます。",
        start_rank=4,
        collapsed=True,
    ) if len(picked) > 3 else ""
    return head + f"""<header><div class="wrap hero-layout">
<div><a class="brand" href="../../">食品コスパ比較</a>
<div class="eyebrow">{category['emoji']} 検索テーマ別比較</div>
<h1>{html.escape(spec['h1'])}</h1>
<p class="lead">{html.escape(spec['intro'])}</p>
<div class="hero-tags"><span class="hero-tag">送料込みを優先</span><span class="hero-tag">実データ連動</span><span class="hero-tag">数量曖昧は除外</span></div>
<p class="note">最終価格確認: {updated:%Y-%m-%d %H:%M} JST</p></div>
<div class="category-hero-art {category['id']}">{category_illustration(category['id'])}</div>
</div></header>
{service_shortcuts_html()}
<main class="wrap">
<nav aria-label="パンくず"><a href="../../">マルシェ</a> / <a href="../../categories/{category['id']}/">{html.escape(category['name'])}</a> / {html.escape(spec['title'])}</nav>
{planner}
{pack_size_comparison}
{water_answer}
{pasta_servings}
{pasta_purchase}
{water_purchase}
{oatmeal_servings}
{breakfast_purchase}
{cards}
{'<p class="note">24食でも1食の量は商品ごとに異なります。1食価格と100g単価を見比べ、必要な量を選んでください。順位は1食価格順のままです。</p>' if size_comparison and picked else ''}
{more}
{faq_html(faqs)}
<section class="section explain"><h2>もっと広く比較する</h2><p><a class="finder-go" href="../../categories/{category['id']}/">{html.escape(category['name'])}の全ランキングを見る →</a></p></section>
{utility_panels_html()}
</main><script>{JS}</script>
{'<script defer src="../../assets/pack-rice-planner.js"></script>' if offer_planner else ''}
{'<script defer src="../../assets/pack-rice-quantity-only.js"></script>' if quantity_fallback else ''}
<footer><div class="wrap">当サイトは楽天アフィリエイトを利用しています。価格は取得時点の参考情報です。</div></footer>
</body></html>"""



def saved_watch_page(updated: datetime) -> str:
    head = page_head(
        "買い物メモ｜食品コスパ比較",
        "ブラウザに保存した食品だけを、最新価格・値下がり・記録内最安・価格履歴で確認します。",
        f"{SITE_URL}saved/",
    ).replace(
        '<meta name="robots" content="index,follow">',
        '<meta name="robots" content="noindex,follow">',
    )
    body = f"""<header><div class="wrap hero-layout">
<div><a class="brand" href="../">食品コスパ比較</a><div class="eyebrow">MY WATCH</div>
<h1>保存した商品の<br>値下がりだけ追う。</h1>
<p class="lead">「あとで見る」に入れた商品を、最新の楽天取得データと照合して確認します。</p>
<div class="hero-tags"><span class="hero-tag">現在価格</span><span class="hero-tag">前回比</span><span class="hero-tag">記録内最安</span></div>
<p class="note">サイト最終更新: {updated:%Y-%m-%d %H:%M} JST</p></div>
<div class="category-hero-art">{guide_mascot()}</div></div></header>
{service_shortcuts_html()}
<main class="wrap">
<section class="section saved-dashboard">
<div class="section-kicker">SAVED PRICE WATCH</div><h2>買い物メモ</h2>
<div class="saved-watch-summary">
<div><span>保存中</span><strong data-watch-total>0</strong></div>
<div><span>値下がり</span><strong data-watch-drops>0</strong></div>
<div><span>記録内最安</span><strong data-watch-lows>0</strong></div>
</div>
<div class="saved-watch-tabs">
<button type="button" class="selected" data-watch-filter="all">すべて</button>
<button type="button" data-watch-filter="drop">値下がり</button>
<button type="button" data-watch-filter="low">記録内最安</button>
</div>
<div data-watch-status class="saved-watch-status">最新データを確認しています…</div>
<div data-watch-list class="saved-watch-list"></div>
</section>
<section class="section explain">
<h2>この画面について</h2>
<p>保存内容はこのブラウザ内だけに残ります。「記録内最安」は直近30日以内に実際に取得した価格の最安値です。記録が30日未満の商品も含み、未取得日の価格は補完しません。</p>
<p><a class="finder-go" href="../">食品を探しに戻る →</a></p>
</section>
</main>"""
    script = r"""<script>
(()=>{
const KEY='food_cost_saved_v1';
const CATEGORY_META=__CATEGORY_META__;
const esc=s=>String(s==null?'':s).replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const money=n=>'¥'+Number(n||0).toLocaleString('ja-JP',{maximumFractionDigits:1});
const compact=s=>{s=String(s||'').replace(/[【】\[\]〈〉《》]/g,' ').replace(/\s*[｜|／/]\s*/g,' ').replace(/\s+/g,' ').trim();return s.length>64?s.slice(0,63)+'…':s};
const readSaved=()=>{try{const v=JSON.parse(localStorage.getItem(KEY)||'[]');return Array.isArray(v)?v:[]}catch(e){return[]}};
let saved=readSaved(), rows=[], active='all';
const status=document.querySelector('[data-watch-status]'),list=document.querySelector('[data-watch-list]');
const total=document.querySelector('[data-watch-total]'),drops=document.querySelector('[data-watch-drops]'),lows=document.querySelector('[data-watch-lows]');
const signal=item=>{
  const h=item&&item.price_history||{}, series=h.series_30d||[];
  if(Number(h.observed_days||0)<2)return ['履歴蓄積中','neutral'];
  if(h.is_30d_low&&Number(h.price_delta)<0)return ['買い時寄り','buy'];
  if(Number(h.price_delta)<0)return ['買い時寄り','buy'];
  const current=series.length?Number(series[series.length-1].unit):0, low=Number(h.lowest_30d_unit||0);
  if(low&&current>low*1.05)return ['様子見寄り','wait'];
  return ['相場圏','neutral'];
};
const chart=item=>{
  const series=item&&item.price_history&&item.price_history.series_30d||[];
  const vals=series.map(p=>Number(p.unit)).filter(Number.isFinite);
  if(vals.length<2)return '<div class="sparkline-empty">次回取得後からグラフを表示</div>';
  const w=220,h=76,p=8,lo=Math.min(...vals),hi=Math.max(...vals),span=hi-lo;
  const pts=vals.map((v,i)=>{const x=p+(w-p*2)*i/Math.max(1,vals.length-1);const y=span<1e-9?h/2:p+(h-p*2)*(hi-v)/span;return x.toFixed(1)+','+y.toFixed(1)}).join(' ');
  const tone=signal(item)[1];
  return '<svg class="saved-chart sparkline '+tone+'" viewBox="0 0 220 76" role="img" aria-label="30日価格推移"><line x1="8" y1="68" x2="212" y2="68" class="spark-grid"/><polyline points="'+pts+'" fill="none" vector-effect="non-scaling-stroke"/></svg>';
};
const render=()=>{
  total.textContent=saved.length;
  drops.textContent=rows.filter(r=>r.live&&Number(r.live.price_history&&r.live.price_history.price_delta)<0).length;
  lows.textContent=rows.filter(r=>r.live&&r.live.price_history&&r.live.price_history.is_30d_low).length;
  let view=rows.filter(r=>{
    if(active==='drop')return r.live&&Number(r.live.price_history&&r.live.price_history.price_delta)<0;
    if(active==='low')return r.live&&r.live.price_history&&r.live.price_history.is_30d_low;
    return true;
  });
  view.sort((a,b)=>{
    const ad=a.live&&Number(a.live.price_history&&a.live.price_history.price_delta)||0;
    const bd=b.live&&Number(b.live.price_history&&b.live.price_history.price_delta)||0;
    return ad-bd;
  });
  if(!view.length){list.innerHTML='<div class="utility-empty">'+(saved.length?'この条件の商品はありません。':'まだ保存した商品がありません。')+'</div>';return}
  list.innerHTML=view.map(r=>{
    const s=r.saved,l=r.live,meta=CATEGORY_META[s.category]||{name:s.categoryName||'',metric:'',unit:s.unitLabel||''};
    if(!l)return '<article class="watch-card unavailable"><div><span class="tag warn">現在の掲載外</span><h3>'+esc(compact(s.name))+'</h3><p>'+esc(meta.name)+' ・ 保存時 '+money(s.price)+'</p></div><button data-watch-remove="'+esc(s.category+'|'+s.id)+'">保存から削除</button></article>';
    const h=l.price_history||{}, metric=meta.metric, unit=Number(l.unit_prices&&l.unit_prices[metric]||0), sig=signal(l);
    const prev=h.previous_price==null?'—':money(h.previous_price);
    const low=h.lowest_30d_unit==null?'—':money(h.lowest_30d_unit);
    const drop=Number(h.price_delta)<0?'<span class="trend-badge drop">↓ '+money(Math.abs(Number(h.price_delta)))+' 前回比</span>':'';
    const lowBadge=h.is_30d_low?'<span class="trend-badge low">記録内最安</span>':'';
    return '<article class="watch-card"><div class="watch-media">'+(l.image?'<img src="'+esc(l.image)+'" alt="">':'')+'</div><div class="watch-copy">'+
      '<div class="watch-top"><span>'+esc(meta.name)+'</span><div>'+drop+lowBadge+'</div></div>'+
      '<h3 title="'+esc(l.name)+'">'+esc(compact(l.name))+'</h3>'+
      '<div class="watch-price"><strong>'+money(l.price)+'</strong><span>'+money(unit)+' '+esc(meta.unit)+'</span></div>'+
      '<div class="watch-history-stats"><div><span>前回価格</span><b>'+prev+'</b></div><div><span>記録内最安単価</span><b>'+low+'</b></div><div><span>取得回数</span><b>'+Number(h.observed_days||0)+'回</b></div></div>'+
      chart(l)+'<div class="buy-signal '+sig[1]+'"><span>'+sig[0]+'</span></div>'+
      '<p class="fine">'+esc(l.shipping_status==='included'?'送料込み（地域別追加送料は販売ページで確認）':'送料別・送料不明。単価に送料は含みません。')+'</p>'+
      '<div class="watch-actions"><a class="cta" href="'+esc(l.url)+'" target="_blank" rel="nofollow sponsored noopener" data-affiliate="rakuten" data-position="saved_watch" data-category="'+esc(s.category)+'" data-product-id="'+esc(l.id)+'" data-product-name="'+esc(l.name)+'" data-rank="'+(view.indexOf(r)+1)+'" data-metric="'+esc(metric)+'" data-unit-price="'+unit+'" data-shipping="'+esc(l.shipping_status)+'">楽天で確認 →</a><button data-watch-remove="'+esc(s.category+'|'+s.id)+'">保存から削除</button></div></div></article>'
  }).join('');
};
document.querySelectorAll('[data-watch-filter]').forEach(btn=>btn.addEventListener('click',()=>{active=btn.dataset.watchFilter;document.querySelectorAll('[data-watch-filter]').forEach(x=>x.classList.toggle('selected',x===btn));render()}));
document.addEventListener('click',e=>{const b=e.target.closest('[data-watch-remove]');if(!b)return;const key=b.dataset.watchRemove;const item=saved.find(x=>x.category+'|'+x.id===key);saved=saved.filter(x=>x.category+'|'+x.id!==key);try{localStorage.setItem(KEY,JSON.stringify(saved))}catch(e){}rows=rows.filter(r=>r.saved.category+'|'+r.saved.id!==key);window.foodCostTrack?.('product_save_toggle',{category_id:item?.category,product_id:item?.id,saved:0});render()});
if(!saved.length){status.textContent='「あとで見る」に商品を追加すると、ここで価格を追えます。';render();return}
fetch('../data/products.json',{cache:'no-store'}).then(r=>{if(!r.ok)throw Error('snapshot');return r.json()}).then(data=>{
  const live=new Map();
  Object.entries(data.categories||{}).forEach(([cat,payload])=>[...(payload.included||[]),...(payload.shipping_unknown||[])].forEach(item=>live.set(cat+'|'+item.id,item)));
  rows=saved.map(s=>({saved:s,live:live.get(s.category+'|'+s.id)||null}));
  status.textContent='最新の取得データと照合しました。';render();
}).catch(()=>{rows=saved.map(s=>({saved:s,live:null}));status.textContent='最新データを取得できませんでした。保存内容のみ表示します。';render()});
})();
</script>"""
    script = script.replace("__CATEGORY_META__", json.dumps({c["id"]:dict(name=c["name"],metric=c["primary"],unit=c["primary_label"]) for c in CATEGORIES}, ensure_ascii=False))
    return head + body + f'<script>{JS}</script>' + script + """<footer><div class="wrap">保存データはこのブラウザ内に保持されます。</div></footer></body></html>"""




def page_head(title: str, description: str, canonical: str, extra_head: str = "") -> str:
    return f"""<!doctype html><html lang="ja"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(description, quote=True)}">
<meta name="robots" content="index,follow">
<link rel="canonical" href="{canonical}">
<style>{CSS}</style>
{ga_head()}
{extra_head}
</head><body>
<div class="market-masthead"><div class="wrap"><a class="market-logo" href="{SITE_URL}"><b>Food Cost<em>EVERYDAY MARCHÉ</em></b><span>食品コスパ比較</span></a><small>GOOD FOOD. SMART CHOICES.</small></div></div>"""


def category_summary(category: dict, included: list[dict], other: list[dict]) -> str:
    all_items = included + other
    if not all_items:
        return ""
    primary = category["primary"]
    best = included[0]["unit_prices"][primary] if included else None
    return f"""<section class="summary" aria-label="比較サマリー">
<div class="summary-grid">
<div class="summary-item"><div class="summary-k">掲載内の送料込み最安</div><div class="summary-v">{yen(best)}</div><div class="fine">{html.escape(category['primary_label'])}</div></div>
<div class="summary-item"><div class="summary-k">送料込み掲載</div><div class="summary-v">{len(included)}件</div></div>
<div class="summary-item"><div class="summary-k">送料別参考</div><div class="summary-v">{len(other)}件</div></div>
</div></section>"""


def guide_html(category: dict) -> str:
    points = "".join(f"<li>{html.escape(point)}</li>" for point in category["guide"])
    return f"""<section class="section explain guide-with-mascot">
<div><h2>{html.escape(category['name'])}を比べるコツ</h2>
<ul class="guide-list">{points}</ul></div>
<div class="guide-mini">{guide_mascot(True)}</div>
</section>"""


def other_categories_html(current_id: str) -> str:
    links = "".join(
        f'<a href="../{category["id"]}/">{category["emoji"]} {html.escape(category["name"])}</a>'
        for category in CATEGORIES
        if category["id"] != current_id and category["id"] in ACTIVE_CATEGORY_IDS
    )
    return f"""<section class="section">
<h2>ほかの食品も単価で比べる</h2>
<div class="other-categories">{links}</div>
</section>"""


def category_search_metadata(category: dict) -> tuple[str, str]:
    """Describe the comparison users can actually perform, without price claims."""
    details = {
        'rice': ('米5kg・10kgの価格比較｜1kg単価・送料込み', '米の5kg・10kgなど容量の異なる商品を、送料込み対象の1kg単価で比較。銘柄・容量・支払総額も確認できます。'),
        'pack-rice': ('パックご飯の価格比較｜1食単価・送料込み', 'パックご飯の食数と内容量をそろえ、送料込み対象の1食単価で比較。24食などのまとめ買いも支払総額と合わせて確認できます。'),
        'carbonated-water': ('炭酸水24本・48本の価格比較｜1L単価・送料込み', '炭酸水の500ml・1L、24本・48本などの容量違いを、送料込み対象の1L単価と1本単価で比較します。'),
        'pasta': ('パスタ500g・1kgの価格比較｜必要食数と購入総額', '乾燥パスタ500g・1kg・大容量の100g単価と送料込み商品を比較。必要な食数から購入セット数・支払総額・余る乾麺を計算できます。'),
        'oatmeal': ('オートミールの価格比較｜100g単価・送料込み', 'オートミールの1kg袋やまとめ買い商品を100gあたりの単価で比較。数量が曖昧な商品は除外します。'),
    }
    return details.get(category['id'], (
        f"{category['name']}の価格比較｜{category['primary_label']}・送料込み",
        f"{category['name']}の内容量・数量をそろえ、送料込み対象の{category['primary_label']}単価と支払総額を比較します。",
    ))


def category_guide_navigation(category: dict, published_guides: list[dict] | None) -> str:
    """Link only to inventory-backed, canonical search-intent guide pages."""
    guides = [
        spec for spec in (published_guides or [])
        if spec['category_id'] == category['id']
    ][:6]
    if not guides:
        return ''
    # GSC has recorded search visibility for the 24-serving guide. Surface its
    # existing stock/payment planner first, only when this guide is published.
    if category['id'] == 'pack-rice':
        guides.sort(key=lambda spec: 0 if spec['slug'] == 'pack-rice-24-servings-cost' else 1)
    # Make the published pasta purchase-total calculator discoverable from its category.
    if category['id'] == 'pasta':
        guides.sort(key=lambda spec: 0 if spec['slug'] == 'pasta-500g-cost' else 1)
    pasta_planner_available = category['id'] == 'pasta' and any(
        spec['slug'] in ('pasta-500g-cost', 'pasta-bulk-cost') for spec in guides
    )
    # The 24-serving guide already contains the quantity/payment planner.
    # Advertise it only when the inventory-backed guide is actually published.
    planner_available = (category['id'] == 'pack-rice' and any(
        spec['slug'] == 'pack-rice-24-servings-cost' for spec in guides
    ))
    planner_hint = (
        '<p class="fine">24食セットの比較ページでは、必要な食数から購入箱数・'
        '支払総額・余る食数を確認できます。1食の重さをそろえ、他の箱サイズとも比較できます。'
        '価格は掲載商品の確認時点の情報です。</p>'
        if planner_available else ''
    )
    if pasta_planner_available:
        planner_hint += ('<p class="fine">パスタの比較ページでは、必要食数と1食の乾麺量から'
                         '購入セット数・支払総額・余る量を計算できます。価格確認から48時間を超えた'
                         '場合は総額を表示しません。</p>')
    links = []
    for spec in guides:
        pack_planner_link = spec["slug"] == "pack-rice-24-servings-cost"
        fragment = "#pack-rice-planner" if pack_planner_link else ""
        label = "30日分の箱サイズを比較する" if pack_planner_link else "この条件で比較する"
        links.append(
            f'<a class="intent-card" href="../../guides/{html.escape(spec["slug"])}/{fragment}">'
            f'<span>{html.escape(spec["title"])}</span>'
            f'<small>{html.escape(spec["intro"])}</small><b>{label} →</b></a>'
        )
    return f'''<section class="section intent-section" aria-label="容量や食数で絞り込む">
<div class="section-kicker">SEARCH BY SIZE</div>
<h2>{html.escape(category['name'])}を容量・セット数から探す</h2>
<p class="fine">条件を確認できた商品が3件以上ある比較だけを案内します。別サイズの商品で穴埋めしません。</p>
{planner_hint}<div class="intent-grid">{''.join(links)}</div>
</section>'''


def render_breakfast_planner(category: dict, items: list[dict], updated: datetime) -> str:
    if category['id'] not in {'oatmeal', 'granola'}:
        return ''
    offers = [
        {"name": x["name"], "grams": float(x["quantity"].get("total_weight_g") or 0),
         "price": x["price"], "url": x["url"]}
        for x in items if x.get("shipping_status") == "included"
        and float(x["quantity"].get("total_weight_g") or 0) > 0
        and isinstance(x.get("price"), (int, float)) and x["price"] > 0
    ]
    if not offers:
        return ''
    payload = json.dumps(offers, ensure_ascii=False).replace("<", "\\u003c")
    return """<section class="section explain" id="breakfast-cost-planner">
<h2>朝食1食の費用と30日分の購入総額を比較</h2>
<p>1食の量を決めて、何食分になるか、食べる分の費用と実際に購入するセットの総額を比較します。1日1食として計算し、牛乳・ヨーグルトなどの費用は含めません。</p>
<label>1食の量 <select id="breakfast-grams"><option value="30">30g</option><option value="40">40g</option><option value="50">50g</option><option value="60">60g</option></select></label>
<label>食数 <input id="breakfast-days" type="number" min="1" max="365" value="30"></label>
<p id="breakfast-summary" aria-live="polite"></p><div id="breakfast-results" style="overflow-x:auto" aria-live="polite"></div>
<p class="note">食べる分の費用は商品価格を総重量で割った参考単価です。購入総額は同一商品の整数セット数で計算します。保管期限・配送先別追加送料・在庫・注文上限・クーポンは販売店で確認してください。</p>
</section>
<script>
(()=>{
const offers=__OFFERS__,checked=__CHECKED__,category=__CATEGORY__,grams=document.getElementById('breakfast-grams'),days=document.getElementById('breakfast-days'),summary=document.getElementById('breakfast-summary'),output=document.getElementById('breakfast-results');
grams.value=category==='oatmeal'?'30':'50';
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const yen=n=>'¥'+n.toLocaleString('ja-JP',{maximumFractionDigits:1});
function render(){
const g=Number(grams.value),d=Number(days.value);
if(![30,40,50,60].includes(g)||!Number.isInteger(d)||d<1||d>365){summary.textContent='食数は1〜365の整数で入力してください。';output.replaceChildren();return;}
const required=g*d;summary.textContent=d+'食 × '+g+'g = '+required.toLocaleString('ja-JP')+'g';
const stamp=Date.parse(checked);
if(!Number.isFinite(stamp)||Date.now()-stamp>48*3600000||Date.now()<stamp-3600000){output.textContent='価格確認から48時間以上経過したため金額は表示できません。販売店で最新価格をご確認ください。';return;}
const rows=offers.map(o=>{const sets=Math.ceil(required/o.grams);return {...o,sets,total:sets*o.price,servings:Math.floor(o.grams/g),perServing:o.price*g/o.grams,left:Math.round(sets*o.grams-required)};}).filter(o=>o.sets>0&&o.sets<=500&&Number.isFinite(o.total)).sort((a,b)=>a.total-b.total||a.perServing-b.perServing);
if(!rows.length){output.textContent='条件に合う購入候補がありません。';return;}
output.innerHTML='<table style="width:100%;min-width:680px;text-align:left"><thead><tr><th>商品</th><th>1セットの食数</th><th>1食の費用</th><th>購入数</th><th>支払総額</th><th>余る量</th><th>購入先</th></tr></thead><tbody>'+rows.map(o=>'<tr><td>'+esc(o.name)+'</td><td>'+o.servings+'食</td><td>'+yen(o.perServing)+'</td><td>'+o.sets+'セット</td><td>'+yen(o.total)+'</td><td>'+o.left+'g</td><td><a href="'+esc(o.url)+'" target="_blank" rel="nofollow sponsored noopener" data-affiliate="rakuten" data-position="breakfast_planner" data-category="'+esc(category)+'">販売店で確認</a></td></tr>').join('')+'</tbody></table>';
}grams.addEventListener('change',render);days.addEventListener('input',render);render();
})();
</script>""".replace("__OFFERS__", payload).replace("__CHECKED__", json.dumps(updated.isoformat())).replace("__CATEGORY__", json.dumps(category['id']))


def bag_noodle_small_pack_notice(included: list[dict], other: list[dict]) -> str:
    """Expose small-pack availability without treating unknown postage as zero."""
    small_included = [x for x in included if 1 <= x['quantity'].get('count', 0) <= 10]
    small_other = [x for x in other if 1 <= x['quantity'].get('count', 0) <= 10]
    if not small_other or small_included:
        return ''
    return f"""<section class="section explain" id="bag-noodle-small-pack-notice">
<h2>袋麺を5食・10食など少量で買いたい方へ</h2>
<p>現在の掲載商品では、10食以下の送料込み確認済み候補はありません。送料別・要確認の少量商品は{len(small_other)}件あります。</p>
<p>少量購入では送料によって1食あたりの費用が変わります。商品価格だけで箱買いより安いとは判断できないため、送料込みランキングとは分けています。</p>
<p><a class="finder-go" href="#other">送料別・要確認の商品を見る →</a></p>
<p class="fine">移動先の「送料別の参考商品を見る」を開き、数量条件を選択してください。掲載候補がないことは、市場に商品がないことを意味しません。</p>
</section>"""


def category_page(category: dict, included: list[dict], other: list[dict], updated: datetime, published_guides: list[dict] | None = None, marketplace_pair=None) -> str:
    faqs = category_faq(category)
    seo_title, seo_description = category_search_metadata(category)
    parts = [
        page_head(
            seo_title,
            seo_description,
            f"{SITE_URL}categories/{category['id']}/",
            faq_json_ld(faqs)
            + breadcrumb_json_ld([
                ("食品コスパ比較", SITE_URL),
                (category["name"], f"{SITE_URL}categories/{category['id']}/"),
            ])
            + item_list_json_ld(included, category),
        )
    ]
    parts.append(
        f"""<header><div class="wrap hero-layout">
<div>
<a class="brand" href="../../">食品コスパ比較</a>
<div class="eyebrow">{category["emoji"]} {category["name"]}</div>
<h1>{category["name"]}を<br>{category["primary_label"]}で比較。</h1>
<p class="lead">{category["intro"]}</p>
<div class="hero-tags"><span class="hero-tag">送料込みを優先</span><span class="hero-tag">数量曖昧は除外</span><span class="hero-tag">クーポン未反映</span></div>
<p class="note">最終価格確認: {updated:%Y-%m-%d %H:%M} JST。最新価格は販売ページで確認してください。</p>
</div>
<div class="category-hero-art {category['id']}">{category_visual(category, included)}</div>
</div></header>
<nav class="nav"><div class="wrap">
<a href="#included">送料込み比較</a>
{'<a href="#other">送料別参考</a>' if other else ''}
<a href="../../deals/">今日のお買い得</a>
<a href="../../saved/">買い物メモ</a>
<a href="../../">トップ</a>
</div></nav>
<main class="wrap">"""
    )
    if len(included) < MIN_CATEGORY_ITEMS:
        parts[0] = parts[0].replace('content="index,follow"', 'content="noindex,follow"')
    parts.append(render_shelf_answer(category, included))
    parts.append(category_summary(category, included, other))
    if category["id"] == "mineral-water":
        from water_reserve import render_reserve
        parts.append(render_reserve(included, updated))
    pair = marketplace_pair.get(category["id"]) if isinstance(marketplace_pair, dict) else marketplace_pair
    parts.append(render_category_pairs(category["id"], pair))
    if category['id'] == 'bag-noodles':
        parts.append(bag_noodle_small_pack_notice(included, other))
    if category['id'] in {'oatmeal', 'granola'}:
        parts.append(render_breakfast_planner(category, included, updated))
    if category['id'] == 'carbonated-water':
        parts.append(render_water_case_planner(included, updated))
    parts.append(shopping_journey_html())
    parts.append(category_insights_html(category, included))
    parts.append(category_guide_navigation(category, published_guides))
    parts.append('<div id="included">' + top3_html(included, category) + '</div>')
    remaining = included[3:]
    if remaining:
        parts.append(
            '<div class="after-top3">'
            + comparison_table(
                remaining,
                category,
                f"4位以下を見る（{len(remaining)}件）",
                "必要なときだけ開いて、検索・並び替え・容量条件で絞り込めます。",
                start_rank=4,
                collapsed=True,
            )
            + "</div>"
        )
    if other:
        parts.append(
            '<div id="other">'
            + comparison_table(
                other,
                category,
                f"送料別の参考商品を見る（{len(other)}件）",
                "単価は商品価格だけの参考値です。送料額は推測せず、送料込みランキングと混ぜません。",
                collapsed=True,
            )
            + "</div>"
        )
    parts.append(guide_html(category))
    if category["id"] == "retort-curry":
        # Contextual reading path, not a comparison of equivalent food products.
        parts.append("""<section class="section explain" aria-labelledby="family-dinner-budget-title">
<h2 id="family-dinner-budget-title">家族の夕食にかける費用も考えるなら</h2>
<p>レトルトカレーは食品1食あたりの価格を比較しています。一方、冷蔵のおかず宅配は配送回数・送料・初回料金があり、同じ1食単価として直接比較できません。</p>
<p><a class="finder-go" href="../../guides/family-meal-delivery-budget/">冷蔵つくりおき宅配の4週間の支払総額を計算する →</a></p>
<p class="fine">宅配サービスの料金はご自身で最新条件を入力します。別ページにはA8.net広告が含まれ、掲載は特定サービスの推奨ではありません。</p>
</section>""")
    parts.append(faq_html(faqs))
    parts.append(other_categories_html(category["id"]))
    parts.append(
        f"""<section class="section explain">
<h2>このランキングのルール</h2>
<p>数量を安全に読み取れる商品だけを掲載し、定期購入・初回限定などは通常価格ランキングから除外します。クーポン・ポイントは通常単価へ差し引きません。</p>
<p class="fine">送料込み比較では、楽天APIの送料フラグに加え、商品名に明記された地域別追加送料も確認します。地域別加算が明記された商品は、送料フラグが「込み」でも「送料別・要確認」に分け、追加送料を推測して単価に含めません。配送先ごとの最終支払額と在庫は販売店で確認してください。</p>
</section>
{utility_panels_html()}
</main>"""
    )
    parts.append(
        f"""<script>{JS}</script>
<footer><div class="wrap">当サイトは楽天アフィリエイトを利用しています。価格は取得時点の参考情報です。</div></footer>
</body></html>"""
    )
    return "".join(parts)


def guide_links_html(specs: list[dict] | None = None) -> str:
    specs = GUIDE_SPECS if specs is None else specs
    if not specs:
        return ''
    links = "".join(
        f"""<a class="intent-card" href="guides/{spec['slug']}/">
<span>{html.escape(spec['title'])}</span><small>{html.escape(spec['intro'])}</small><b>比較を見る →</b>
</a>"""
        for spec in specs
    )
    return f"""<section class="section intent-section">
<div class="section-kicker">FIND YOUR SIZE</div>
<h2>容量・タイプで絞って探す。</h2>
<div class="intent-grid">{links}</div>
</section>"""



def aisles_html(results):
    active = {c['id']:c for c in active_categories(results)}
    cards=[]
    for aisle in AISLES:
        members=[active[cid] for cid in aisle['categories'] if cid in active]
        if not members: continue
        count=sum(len(results.get(c['id'], ([],[]))[0]) for c in members)
        links=''
        for c in members:
            included=results.get(c['id'], ([],[]))[0]
            label=f"{len(included)}件 · {c['primary_label']}"
            links+=f'<a href="categories/{c["id"]}/" data-start-route="categories" data-aisle-category="{c["id"]}"><span>{html.escape(c["name"])} →</span><small>{html.escape(label)}</small></a>'
        art = category_visual(members[0], results.get(members[0]['id'], ([],[]))[0]) if aisle['id']=='stock' else category_illustration(aisle['art'])
        cards.append(f'<article class="aisle-card" data-aisle="{aisle["id"]}"><div class="aisle-visual">{art}</div><div class="aisle-copy"><span class="aisle-name">{aisle["english"]}</span><h3>{aisle["name"]}</h3><p>{aisle["description"]}</p><div class="aisle-inventory">送料込み {count}商品を比較中</div><nav class="aisle-links" aria-label="{aisle["name"]}">{links}</nav></div></article>')
    return ''.join(cards)


def home_page(results: dict, updated: datetime, guide_specs: list[dict] | None = None) -> str:
    # Show the published 24-serving comparison near the top; keep unavailable guides unlinked.
    featured_24 = ('<a href="guides/pack-rice-24-servings-cost/">パックご飯24食の量と価格を比べる</a>'
                   if any(spec['slug'] == 'pack-rice-24-servings-cost' for spec in (guide_specs or [])) else '')
    parts = [
        page_head(
            "食品コスパ比較｜容量・数量・送料をそろえて単価比較",
            "ごはん・主食、飲みもの、朝食、ストック食品の売り場から、容量・食数と送料をそろえて食品を比較します。",
            SITE_URL,
        )
    ]
    home_schema = {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": "食品コスパ比較",
        "url": SITE_URL,
        "description": "食品の容量・数量・送料をそろえ、カテゴリごとに意味のある単位で比較する食品コスパ比較サイトです。",
        "inLanguage": "ja-JP",
    }
    parts.append(
        '<script type="application/ld+json">'
        + json.dumps(home_schema, ensure_ascii=False).replace("</", "<\\/")
        + "</script>"
    )
    active_count = len(active_categories(results))
    included_count = sum(len(results.get(c["id"], ([], []))[0]) for c in active_categories(results))
    parts.append(
        f"""<header class="home-hero"><div class="wrap hero-layout">
<div class="hero-copy">
<div class="eyebrow">毎日の食品を、賢く選ぶ小さなマルシェ</div>
<span class="brand">Welcome to your everyday marché.</span>
<h1>いつもの食品を、<br>買う量まで比べて選ぶ。</h1>
<p class="lead">1食・1本あたりの単価と、実際に払う金額。<br>条件をそろえた商品から、必要な分を選べます。</p>
<div class="hero-actions"><a class="cta" href="#today-market" data-start-route="today">いま比べられる商品を見る →</a></div><div class="hero-last-choice" data-finder-last-choice hidden><span data-finder-last-choice-label></span><a href="#quick-finder" data-finder-resume>前回の条件で見る →</a><button type="button" data-finder-forget>記憶を消す</button></div><div class="hero-subroutes"><a href="#quick-finder" data-hero-primary data-start-route="finder">条件でさらに絞り込む</a><a href="#categories">売り場から選ぶ</a>{featured_24}</div>
<div class="hero-proof"><span><strong>{active_count}</strong><small>売り場</small></span><span><strong>{included_count}</strong><small>送料込み確認商品</small></span><span><strong>毎日</strong><small>価格を更新</small></span></div>
<p class="note">最終価格確認: {updated:%Y-%m-%d %H:%M} JST</p>
</div>
<div class="hero-visual"><img class="hero-scene" src="{SITE_URL}assets/marche-salmon-rice.webp" width="1200" height="800" alt="焼き鮭とねぎをご飯にのせた一膳" fetchpriority="high"><span class="hero-caption">食卓のイメージ</span></div>
</div></header>
{service_shortcuts_html()}
<main class="wrap">
{today_market_html(results, updated)}
{choice_finder_html(results)}
{discovery_shelves_html(results)}
<section class="section" id="categories">
<div class="section-kicker">THE MARKET AISLES</div>
<h2>売り場から探す。</h2><p class="sub">買うものが決まっているときは、こちらから。</p>
<section class="aisle-grid">"""
    )
    parts.append(aisles_html(results))
    parts.append("</section></section>")
    parts.append(shopping_journey_html())
    parts.append(guide_links_html(guide_specs))
    parts.append(comparison_flow_html())
    parts.append(
        f"""<section class="section explain">
<h2>このサイトの比較ルール</h2>
<p>送料込み確認済みを主ランキングにし、送料別は別枠。容量・数量が曖昧な商品は無理に計算しません。定期便・初回限定価格も通常ランキングへ混ぜません。</p>
<ul class="guide-list">
<li>容量やセット数を同じ単位に換算して比較</li>
<li>クーポンやポイントは通常単価へ勝手に差し引かない</li>
<li>販売数量を一意に確定できない商品はランキングから除外</li>
</ul>
</section>
{utility_panels_html()}
</main>"""
    )
    parts.append(
        f"""<script>{JS}</script>
<footer><div class="wrap">当サイトは楽天アフィリエイトを利用しています。</div></footer>
</body></html>"""
    )
    return "".join(parts)


def not_found_page() -> str:
    return page_head("ページが見つかりません｜食品コスパ比較", "食品の売り場へ戻って探せます。", SITE_URL + '404.html').replace('content="index,follow"', 'content="noindex,follow"') + f'<main class="wrap section"><h1>この棚は見つかりませんでした。</h1><p>ページの場所が変わった可能性があります。</p><p><a class="finder-go" href="{SITE_URL}">マルシェの売り場へ戻る →</a></p></main></body></html>'


def render_sitemap(urls: list[str]) -> str:
    """List canonical URLs without claiming unverified page modification dates."""
    # Rebuild time is not reliable evidence of a meaningful change to each page.
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join(f"<url><loc>{html.escape(url, quote=False)}</loc></url>" for url in urls)
        + "</urlset>"
    )

def render_pages(results: dict, updated: datetime, marketplace_pair=None) -> list[dict]:
    global ACTIVE_CATEGORY_IDS
    import shutil
    for folder in ("categories", "guides"):
        if (OUT / folder).exists():
            shutil.rmtree(OUT / folder)
    active = active_categories(results)
    ACTIVE_CATEGORY_IDS = {c['id'] for c in active}
    all_guides, aliases = publication_guides(results)
    for category in CATEGORIES:
        (OUT / "categories" / category["id"]).mkdir(parents=True, exist_ok=True)
        included, other = results[category['id']]
        (OUT / 'categories' / category['id'] / 'index.html').write_text(category_page(category, included, other, updated, all_guides, marketplace_pair), encoding='utf-8')
    category_by_id = {category["id"]: category for category in CATEGORIES}
    auto_guides = eligible_auto_guides(results)
    for spec in GUIDE_SPECS + AUTO_GUIDE_RULES:
        category = category_by_id[spec["category_id"]]
        included, _ = results[category["id"]]
        target = OUT / "guides" / spec["slug"]
        target.mkdir(parents=True, exist_ok=True)
        (target / "index.html").write_text(
            guide_page(spec, category, included, updated, aliases.get(spec["slug"])),
            encoding="utf-8",
        )

    deals_target = OUT / "deals"
    deals_target.mkdir(parents=True, exist_ok=True)
    (deals_target / "index.html").write_text(
        deals_page(results, updated),
        encoding="utf-8",
    )

    saved_target = OUT / "saved"
    saved_target.mkdir(parents=True, exist_ok=True)
    (saved_target / "index.html").write_text(
        saved_watch_page(updated),
        encoding="utf-8",
    )

    (OUT / "index.html").write_text(home_page(results, updated, all_guides), encoding="utf-8")
    (OUT / '404.html').write_text(not_found_page(), encoding='utf-8')
    (OUT / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}sitemap.xml\n",
        encoding="utf-8",
    )

    urls = [SITE_URL, f"{SITE_URL}deals/"] + [
        f"{SITE_URL}categories/{category['id']}/"
        for category in CATEGORIES if len(results.get(category["id"], ([],[]))[0]) >= MIN_CATEGORY_ITEMS
    ] + [
        f"{SITE_URL}guides/{spec['slug']}/"
        for spec in all_guides
    ]
    sitemap = render_sitemap(urls)
    (OUT / "sitemap.xml").write_text(sitemap, encoding="utf-8")
    # Adjacent high-intent cost decision guide: no new product feed or ASP links.
    from water_server_compare import publish as publish_water_cost
    publish_water_cost(OUT, analytics_markup=ga_head(),
                       water_offers=results.get("mineral-water", ([], []))[0],
                       checked_at=updated)
    # Source-owned A8 family-meal planner. Keep separate from verified Rakuten ranking.
    from meal_delivery_budget import publish as publish_family_meal_budget
    publish_family_meal_budget(OUT, analytics_markup=ga_head())
    # Keep quantity guide indexable during temporary verified-offer gaps.
    from rice_household_planner import publish as publish_rice_household
    publish_rice_household(OUT, rice_offers=results.get("rice", ([], []))[0],
                           checked_at=updated, analytics_markup=ga_head())
    return [g for g in all_guides if g.get('auto')]


def main():
    global ACTIVE_CATEGORY_IDS
    if not APP_ID or not ACCESS_KEY:
        raise SystemExit("RAKUTEN_APPLICATION_ID and RAKUTEN_ACCESS_KEY are required")

    OUT.mkdir(parents=True, exist_ok=True)
    import shutil
    shutil.copytree(Path(__file__).parents[1] / "assets", OUT / "assets", dirs_exist_ok=True)
    updated = datetime.now(ZoneInfo("Asia/Tokyo"))
    history = load_price_history(HISTORY_SOURCE)
    results = {}
    export = {"generated_at": updated.isoformat(), "categories": {}}

    audits = {}
    comparison_candidates = {}
    for category_index, category in enumerate(CATEGORIES):
        if category_index:
            time.sleep(1.1)
        included, other, audit = collect(category, comparison_candidates=comparison_candidates)
        audits[category["id"]] = audit
        apply_price_history(history, category, included + other, updated.date())
        results[category["id"]] = (included, other)
        export["categories"][category["id"]] = {
            "included": included,
            "shipping_unknown": other,
            "quality_audit": {
                key: value
                for key, value in audit.items()
                if key not in {"cleaned_examples", "rejection_samples"}
            },
        }

        print(category["id"], len(included), len(other))
        print(
            "AUDIT",
            category["id"],
            json.dumps({
                key: value
                for key, value in audit.items()
                if key not in {"cleaned_examples", "rejection_samples"}
            }, ensure_ascii=False, sort_keys=True),
        )
        for example in audit["cleaned_examples"]:
            print(
                "CLEANED",
                category["id"],
                json.dumps(example, ensure_ascii=False),
            )
        for reason, samples in sorted(audit["rejection_samples"].items()):
            for sample in samples:
                print(
                    "EXCLUDE",
                    category["id"],
                    reason,
                    json.dumps(sample, ensure_ascii=False),
                )

    # Food site approval and its live affiliate link have been verified.
    marketplace_pairs = {}
    yahoo_app = os.getenv("YAHOO_APP_ID", "").strip()
    yahoo_affiliate = os.getenv("YAHOO_AFFILIATE_ID", "").strip()
    fallback_remaining = REVIEWED_FALLBACK_LIMIT
    # Previously intermittent categories first; remaining categories retain
    # every current exact candidate before considering supplemental searches.
    for category_id in ("carbonated-water", "retort-curry", "bag-noodles", "cup-noodles",
                        "pack-rice", "pasta", "mineral-water", "granola", "oatmeal", "rice"):
        pair_rows = comparison_candidates.get(category_id, [])
        if yahoo_app and yahoo_affiliate:
            time.sleep(2.5)
            category = next(c for c in CATEGORIES if c["id"] == category_id)
            if not pair_rows and fallback_remaining > 0:
                time.sleep(1.1)
                fallback_remaining -= 1
                pair_rows, source = reviewed_pair_candidates(category, pair_rows)
            else:
                pair_rows, source = reviewed_pair_candidates(category, pair_rows, allow_fallback=False)
            print("REVIEWED_COMPARISON_SOURCE", category_id, source, "candidates", len(pair_rows))
        if category_id == "pack-rice":
            pair = collect_pair(pair_rows, updated.isoformat(), yahoo_app, yahoo_affiliate, approved=True)
        else:
            pair = collect_expansion_pair(category_id, pair_rows, updated.isoformat(), yahoo_app, yahoo_affiliate, approved=True)
        marketplace_pairs[category_id] = pair
        print("MARKETPLACE_COMPARISON", category_id, "VERIFIED_PAIR" if pair else "NO_VERIFIED_PAIR")
    print("REVIEWED_FALLBACK_QUERIES", REVIEWED_FALLBACK_LIMIT - fallback_remaining)
    # Only extra approved listings that are already present in this build's
    # Rakuten data may consume the bounded secondary Yahoo search budget.
    additional_queries = 0
    for key in sorted(ADDITIONAL_COLLECTION_SPECS):
        rows = comparison_candidates.get(key, [])
        if not rows or not yahoo_app or not yahoo_affiliate or additional_queries >= ADDITIONAL_QUERY_LIMIT:
            continue
        time.sleep(2.5)
        additional_queries += 1
        extra = collect_additional_pair(key, rows, updated.isoformat(), yahoo_app, yahoo_affiliate, approved=True)
        print("ADDITIONAL_MARKETPLACE_COMPARISON", key, "VERIFIED_PAIR" if extra else "NO_VERIFIED_PAIR")
        if extra:
            prior = marketplace_pairs.get(extra.category)
            marketplace_pairs[extra.category] = ([prior] if prior else []) + [extra]
    print("ADDITIONAL_QUERY_ATTEMPTS", additional_queries)
    auto_guides = render_pages(results, updated, marketplace_pairs)
    (OUT / "data").mkdir(exist_ok=True)
    (OUT / "data" / "products.json").write_text(
        json.dumps(export, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    save_price_history(history, OUT / "data" / "price-history.json")
    (OUT / "data" / "optimization-report.json").write_text(
        json.dumps(optimization_report(results, auto_guides, updated, audits), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )




if __name__ == "__main__":
    main()
