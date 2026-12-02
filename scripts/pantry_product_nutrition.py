"""Curated manufacturer-label records for exact verified retail offers.

Do not match by fuzzy title, category, retailer alone or inferred JAN.
A changed listing must be reviewed before its label is reused.
"""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from html import escape
from urllib.parse import urlsplit, parse_qs
from pantry_nutrition import NUTRIENTS

RECORDS = {
    "irisplaza-r:10000903": {
        "category": "pack-rice",
        "shop": "アイリスオーヤマ公式 楽天市場店",
        "raw_name": "＼1パック111円！／パックご飯 180g ×40食 レトルトご飯 パックごはん 備蓄用 アイリスオーヤマ 米 お米 ひとり暮らし 非常食 防災 仕送り ご飯 低温製法米 低温製法米のおいしいごはん",
        "path": "/irisplaza-r/1901913/",
        "name": "低温製法米のおいしいごはん 180g",
        "unit_weight_g": 180,
        "count": 40,
        "source": "https://www.irisplaza.co.jp/index.php?KB=SHOSAI&SID=1901913&c=zigzag",
        "checked": "2026-12-02",
        "values": {"energy": "259", "protein": "4.1", "fat": "0.8",
                   "carbohydrate": "58.9", "fiber": None, "salt": "0"},
    },
    "kurashikenkou:10219255": {
        "category": "pack-rice",
        "shop": "暮らし健康ネット館",
        "raw_name": "米 パックご飯 200g ×80食 大容量 ご飯パック パックごはん レトルトご飯 パック米 パック 備蓄 米 ご飯 お米 白米 防災 保存食 仕送り 常温保存可 低温製法米のおいしいごはん アイリスオーヤマ アイリスフーズ こめ",
        "path": "/kurashikenkou/1918346/",
        "name": "低温製法米のおいしいごはん 200g",
        "unit_weight_g": 200,
        "count": 80,
        "source": "https://www.irisplaza.co.jp/index.php?KB=SHOSAI&SID=1918346&target=shohin",
        "checked": "2026-12-02",
        "values": {"energy": "288", "protein": "4.6", "fat": "0.8",
                   "carbohydrate": "65.4", "fiber": None, "salt": "0"},
    },
    "rack-kan:10117025": {
        "category": "pack-rice",
        "shop": "収納・家具・寝具の収納宅配館",
        "raw_name": "パックご飯 200g ×80食 大容量 ご飯パック パックごはん レトルトご飯 パック米 パックライス パック ご飯 米 お米 白米 備蓄 非常食 防災 保存食 仕送り 常温保存可 低温製法米のおいしいごはん アイリスオーヤマ",
        "path": "/rack-kan/1918346/",
        "name": "低温製法米のおいしいごはん 200g",
        "unit_weight_g": 200,
        "count": 80,
        "source": "https://www.irisplaza.co.jp/index.php?KB=SHOSAI&SID=1918346&target=shohin",
        "checked": "2026-12-02",
        "values": {"energy": "288", "protein": "4.6", "fat": "0.8",
                   "carbohydrate": "65.4", "fiber": None, "salt": "0"},
    },
}

def number(value):
    if isinstance(value, bool):
        return None
    try:
        result = Decimal(str(value))
        return result if result.is_finite() and result >= 0 else None
    except (InvalidOperation, ValueError, TypeError):
        return None

def product_nutrition(item, spec):
    category, _, key, amount, unit = spec
    record = RECORDS.get(str(item.get("id", "")))
    if not record or category != record["category"]:
        return None
    if key != "count" or unit != "食" or number(amount) != 1:
        return None
    if item.get("shop") != record["shop"] or item.get("raw_name") != record["raw_name"] or item.get("name") != record["raw_name"]:
        return None
    q = item.get("quantity") or {}
    if not isinstance(q, dict):
        return None
    if (number(q.get("unit_weight_g")) != record["unit_weight_g"]
            or number(q.get("count")) != record["count"]
            or number(q.get("total_weight_g")) != record["unit_weight_g"] * record["count"]):
        return None
    try:
        u = urlsplit(item.get("url") or "")
        if u.scheme != "https" or u.netloc != "hb.afl.rakuten.co.jp":
            return None
        destinations = parse_qs(u.query).get("pc", [])
        if len(destinations) != 1:
            return None
        dest = urlsplit(destinations[0])
        if dest.scheme != "https" or dest.netloc != "item.rakuten.co.jp" or dest.path != record["path"] or dest.query or dest.fragment:
            return None
    except (ValueError, TypeError, AttributeError):
        return None
    values = {}
    for field, _, _, _ in NUTRIENTS:
        raw = record["values"].get(field)
        val = number(raw)
        if raw is not None and val is None:
            return None
        values[field] = val
    return dict(record, values=values)

def render_product_nutrition(item, spec):
    row = product_nutrition(item, spec)
    if not row:
        return ""
    cells = []
    for field, label, unit, places in NUTRIENTS:
        raw = row["values"][field]
        value = "未確認" if raw is None else f"{raw.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)} {unit}"
        cells.append(f'<div><dt>{label}</dt><dd>{value}</dd></div>')
    return (f'<details class="recipe-reference recipe-product-nutrition"><summary>この商品の栄養表示（1食{row["unit_weight_g"]}g）</summary>'
            f'<p>{escape(row["name"])}・メーカー公表値。料理全体の栄養量ではありません。</p>'
            f'<dl class="recipe-reference-values">{"".join(cells)}</dl>'
            f'<small><a href="{escape(row["source"], quote=True)}" rel="noopener">メーカー公式の商品情報</a>（確認日 {row["checked"]}）。'
            'メーカーの分析に基づく推定値を含みます。未掲載成分は未確認と表示。製品変更の可能性があるため現物の表示を優先してください。</small></details>')
