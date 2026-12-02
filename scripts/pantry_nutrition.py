"""Standard food reference values; never the selected offer's nutritional label.

Source: MEXT Standard Tables of Food Composition in Japan, 2020 edition
(eighth revised edition), supplement 2023; checked 2026-12-02.
Each row is per 100 g edible portion before cooking.
"""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from html import escape

VERSION = "日本食品標準成分表（八訂）増補2023年"
CHECKED = "2026-12-02"
NUTRIENTS = (
    ("energy", "エネルギー", "kcal", 0),
    ("protein", "たんぱく質", "g", 1),
    ("fat", "脂質", "g", 1),
    ("carbohydrate", "炭水化物", "g", 1),
    ("fiber", "食物繊維", "g", 1),
    ("salt", "食塩相当量", "g", 2),
)
# Exact category and recipe ingredient label; no inference from listing titles.
# Salt values are the published rounded figures, not exact sodium-free claims.
REFERENCE = {
    ("rice", "米（生米）"): ("01083", "精白米（うるち米・生）", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=1_01083_7&MODE=0", ("342","6.1","0.9","77.6","0.5","0")),
    ("pasta", "乾燥スパゲッティ"): ("01063", "マカロニ・スパゲッティ（乾）", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=1_01063_7&MODE=0", ("347","12.9","1.8","73.1","5.4","0")),
    ("oatmeal", "オートミール"): ("01004", "オートミール（乾・調理前）", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=1_01004_7&MODE=0", ("350","13.7","5.7","69.1","9.4","0")),
}

def reference_portion(spec):
    category, label, key, amount, unit = spec
    row = REFERENCE.get((category, label))
    if not row or key != "total_weight_g" or unit != "g" or isinstance(amount, bool):
        return None
    try:
        grams = Decimal(str(amount))
    except (InvalidOperation, ValueError, TypeError):
        return None
    if not grams.is_finite() or grams <= 0:
        return None
    number, name, url, values = row
    result = {}
    for (field, _, _, _), raw in zip(NUTRIENTS, values):
        # Unknown values are not zero; reject incomplete or nonnumeric reference rows.
        try:
            value = Decimal(raw)
        except (InvalidOperation, ValueError, TypeError):
            return None
        if not value.is_finite() or value < 0:
            return None
        result[field] = value * grams / Decimal(100)
    if len(result) != len(NUTRIENTS):
        return None
    return {"number": number, "name": name, "url": url, "grams": grams, "values": result}

def render_reference_nutrition(specs):
    references = [row for spec in specs if (row := reference_portion(spec))]
    if not references:
        return ""
    sections = []
    for row in references:
        cells = []
        for field, label, unit, places in NUTRIENTS:
            value = row["values"][field].quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
            cells.append(f'<div><dt>{label}</dt><dd>{value} {unit}</dd></div>')
        sections.append(f'<div class="recipe-reference-item"><p>{escape(row["name"])} {row["grams"]:f}g を使う場合</p>'
                        f'<dl class="recipe-reference-values">{"".join(cells)}</dl>'
                        f'<small><a href="{escape(row["url"], quote=True)}" rel="noopener">食品番号 {row["number"]}・成分表を確認</a></small></div>')
    return ('<details class="recipe-reference"><summary>一部の食材の栄養参考値</summary>'
            '<p>標準食品の調理前の使用量から計算。購入商品固有の値でも、料理全体の合計でもありません。</p>'
            + "".join(sections) +
            f'<small>出典：文部科学省 {VERSION}（確認日 {CHECKED}）。調理損失・調味料・ほかの食材は含みません。食塩相当量0は成分表の丸め値です。</small></details>')
