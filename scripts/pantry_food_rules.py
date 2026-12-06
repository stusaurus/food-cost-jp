"""Shared conservative pantry food rules; no API or site side effects."""
import re
from product_quality import normalize, COMMON_EXCLUDED

SPECS = {
    "cake-flour": ("薄力粉", ("薄力粉 1kg", "薄力小麦粉 500g", "薄力小麦粉 まとめ買い", "日清 フラワー 薄力粉 1kg 送料無料", "薄力小麦粉 2kg 送料無料"),
                   r"薄力(?:小麦)?粉", r"強力粉|中力粉|全粒粉|米粉|ミックス|天ぷら粉|お好み焼き粉"),
    "dry-somen": ("乾燥そうめん", ("そうめん 乾麺 500g", "手延べそうめん 1kg", "手延べ素麺 送料無料", "そうめん 乾麺 1kg 送料無料", "干しそうめん 200g", "手延べそうめん 2kg 送料無料", "手延べ素麺 500g 送料無料"),
                  r"(?=.*(?:そうめん|素麺))(?=.*(?:乾麺|乾燥|手延べ|干しそうめん|干し素麺))",
                  r"生麺|半生|生そうめん|生素麺|冷凍|ゆで麺|茹で麺|ゆでそうめん|茹でそうめん|ゆで素麺|茹で素麺|ゆで済|茹で済|つゆ\s*(?:付|入り|セット)|スープ\s*(?:付|入り|セット)|にゅうめん|即席|カップ|調理済|ひやむぎ|冷麦|うどん|そば|そうめんかぼちゃ"),
    "dry-udon": ("乾燥うどん", ("うどん 乾麺 500g", "乾燥うどん 1kg", "うどん 乾麺 送料無料", "讃岐うどん 乾麺 500g", "干しうどん 200g 送料無料", "稲庭うどん 切り落とし 乾麺"),
                 r"(?=.*うどん)(?=.*(?:乾麺|乾燥|干しうどん))",
                 r"生麺|半生|冷凍|ゆで麺|ゆでうどん|茹で麺|茹でうどん|ゆで済|茹で済|つゆ\s*(?:付|入り|セット)|スープ\s*(?:付|入り|セット)|即席|カップ|調理済"),
    "dried-wakame": ("乾燥わかめ", ("乾燥 カットわかめ 50g", "乾燥わかめ 100g"),
                     r"(?=.*(?:わかめ|ワカメ|若布))(?=.*乾燥)",
                     r"塩蔵|生わかめ|茎わかめ|めかぶ|ふりかけ|スープ|味付|混ぜご飯"),
}
# Related retailer listing suggests 18 packs; exact listing could not be verified.
# Quarantine this item when the title omits or conflicts with the stated pack count.
# Do not reconstruct a missing multiplier from a price, JAN or product name.
REVIEWED_PACKS = {"beisia:10206317": ("cake-flour", 200, 18)}


def reviewed_pack_conflict(item_id, category, quantity):
    expected = REVIEWED_PACKS.get(item_id)
    return bool(expected and category == expected[0] and
                (quantity.get("unit_weight_g"), quantity.get("count")) != expected[1:])

RESTRICTED = re.compile(
    r"選べ|選択|よりどり|詰め.?合|アソート|セット内容|福袋|ふるさと納税|返礼品|"
    r"定期|初回限定|会員限定|訳あり|賞味期限間近|サンプル|おまけ|増量|ギフト|"
    r"固形量|内容総量|送料無料条件|配送不可|発送不可", re.I)
AMOUNT = r"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)\s*(kg|g)(?=x\s*\d|[^A-Za-z0-9.]|$)"
COUNT = r"(?:袋|個|パック|箱|ケース|セット|束|本|缶|食|枚|点|入)"
PACKAGE = re.compile(AMOUNT + r"(?:\s*(?:入り|入))?(?:\s*x\s*(\d+)\s*" + COUNT + r"(?:入り|入)?)?", re.I)


def reject(category, title):
    text = normalize(title)
    _, _, required, excluded = SPECS[category]
    if RESTRICTED.search(text) or COMMON_EXCLUDED.search(text):
        return "restricted_or_selectable_product"
    if re.search(excluded, text, re.I):
        return "wrong_product_type"
    if not re.search(required, text, re.I):
        return "missing_category_evidence"
    return None


def parse(title, category):
    """Only one stated weight and at most one explicit pack multiplier."""
    text = normalize(title)
    if reject(category, text):
        return None
    if re.search(r"\d\s*(?:kg|g)\s*(?:あたり|当たり|当り|[~/～-]|\+|から)", text, re.I):
        return None
    matches = list(PACKAGE.finditer(text))
    if len(matches) != 1:
        return None
    m = matches[0]
    grams = float(m.group(1)) * (1000 if m.group(2).lower() == "kg" else 1)
    count = int(m.group(3) or 1)
    remainder = text[:m.start()] + " " + text[m.end():]
    # Unparsed package counts, multipliers or different capacity units fail closed.
    if re.search(r"x\s*\d|\d\s*x|\d+\s*" + COUNT + r"|\d+\s*(?:ml|l|mg)(?![A-Za-z])", remainder, re.I):
        return None
    if not 1 <= grams <= 10000 or not 1 <= count <= 100 or grams * count > 50000:
        return None
    return dict(unit_weight_g=grams, total_weight_g=grams * count, count=count,
                component_counts=[count], confidence=0.99, evidence=m.group(0))

