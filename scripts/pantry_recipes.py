"""A small, transparent recipe shelf from verified pantry offers, no new API calls."""
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, ROUND_CEILING
import json
from hashlib import sha256
import re
from html import escape
from statistics import median
from urllib.parse import urlsplit, parse_qs
from pantry_recipe_library import UNVERIFIED_ANCHOR_VARIANTS, recipe_specs, extra_ingredients, ingredient_groups
from pantry_recipe_seasons import MAFF_SEASONS, MAFF_VEGETABLES, RECIPE_SEASONS, SEASON_LABELS
from pantry_recipe_timing import EXTRA_WAIT, INCLUDED_WAIT
from pantry_nutrition import render_reference_nutrition, NUTRIENTS
from pantry_product_nutrition import render_product_nutrition, render_recipe_nutrition_totals, recipe_nutrition_totals

# Hand-reviewed, simple recipes using the existing categories. No invented
# ingredients, nutritional or delivery claims. Water is a kitchen staple.
RECIPES = (
    ("curry-rice", "ストックで楽しむ", "おうちカレーライス", "10分以内目安",
     "ごはんとカレーを温め、器に盛り付けます。加熱方法は各商品の表示に従ってください。",
     (("pack-rice", "パックご飯", "count", 1, "食"), ("retort-curry", "レトルトカレー", "count", 1, "食")),
     "調理時間は商品によって異なります。"),
    ("curry-spaghetti", "パスタのアレンジ", "カレースパゲッティ", "15分目安",
     "スパゲッティ100gを袋の表示どおりゆで、温めたレトルトカレー1食分を絡めます。",
     (("pasta", "乾燥スパゲッティ", "total_weight_g", 100, "g"), ("retort-curry", "レトルトカレー", "count", 1, "食")),
     "ゆで水は費用に含みません。"),
    ("oat-granola", "朝のストック活用", "グラノーラのせオートミール", "10分以内目安",
     "オートミール30gを商品表示に従って水で加熱し、グラノーラ30gをのせます。",
     (("oatmeal", "オートミール", "total_weight_g", 30, "g"), ("granola", "グラノーラ", "total_weight_g", 30, "g")),
     "水は費用に含みません。"),
)

def render_recipe_method(steps):
    """Render only editorially grouped steps as a native ordered list."""
    if isinstance(steps, str):
        return f'<p>{escape(steps)}</p>'
    rows = ''.join(
        f'<li><strong>{escape(label)}</strong><span>{escape(instruction)}</span></li>'
        for label, instruction in steps
    )
    return f'<ol class="recipe-steps">{rows}</ol>'


def money(n):
    return f"¥{int(n.quantize(Decimal('1'), rounding=ROUND_HALF_UP)):,}"

def positive(value):
    if isinstance(value, bool):
        return None
    try:
        number = Decimal(str(value))
        return number if number.is_finite() and number > 0 else None
    except (InvalidOperation, TypeError, ValueError):
        return None

def verified_offer(item, key, amount, checked_day):
    """Use exact current SKU, same package history and current free-shipping flag."""
    if item.get("postage_included") is not True or item.get("shipping_status") != "included":
        return None
    price = positive(item.get("price"))
    total = positive((item.get("quantity") or {}).get(key))
    if not price or not total or total < amount or not item.get("id") or not item.get("name"):
        return None
    try:
        url = urlsplit(item.get("url") or "")
        dests = parse_qs(url.query).get("pc", [])
        dest = urlsplit(dests[0]) if len(dests) == 1 else None
        if (url.scheme != "https" or url.netloc != "hb.afl.rakuten.co.jp" or not dest
                or dest.scheme != "https" or dest.netloc != "item.rakuten.co.jp"
                or dest.path.split("/")[1:2] != [str(item["id"]).split(":")[0]]):
            return None
    except (ValueError, TypeError):
        return None
    used = price * Decimal(amount) / total
    history = item.get("price_history") or {}
    # The existing history resets on a quantity change. Use distinct prior
    # days only and compare listed prices; historic postage is not recorded.
    prior = {}
    for point in history.get("series_30d", []):
        try:
            day = date.fromisoformat(point["date"])
            past_price = positive(point["price"])
            if past_price and checked_day - timedelta(days=30) <= day < checked_day:
                prior[day] = past_price
        except (KeyError, TypeError, ValueError):
            continue
    baseline = median(prior.values()) if len(prior) >= 3 else None
    if baseline and price <= baseline * Decimal("0.95"):
        saving = (baseline - price) * Decimal(amount) / total
        percent = int((baseline - price) * 100 / baseline)
    else:
        saving, percent = Decimal(0), 0
    return {"item": item, "used": used, "saving": saving, "percent": percent,
            "days": len(prior), "baseline": baseline, "price": price}

def pick_ingredient(results, spec, checked_day):
    category, label, key, amount, unit = spec
    included = results.get(category, ([], []))[0]
    if len(included) < 3:  # Same active-aisle gate as the rest of the site.
        return None
    candidates = [v for item in included if (v := verified_offer(item, key, amount, checked_day))]
    if not candidates:
        return None
    cheapest = min(v["used"] for v in candidates)
    # A discount must not induce choosing an expensive SKU: only consider
    # items within 10% of the lowest verified usage cost for this ingredient.
    nearby = [v for v in candidates if v["used"] <= cheapest * Decimal("1.10")]
    choice = min(nearby, key=lambda v: (not bool(v["percent"]), v["used"], -v["percent"], v["item"]["id"]))
    return dict(choice, category=category, label=label, amount=amount, unit=unit)

def select_recipes(results, checked_day):
    plans = []
    for slug, tag, title, duration, steps, ingredients, note in RECIPES + recipe_specs():
        chosen = [None if slug in UNVERIFIED_ANCHOR_VARIANTS else pick_ingredient(results, spec, checked_day)
                  for spec in ingredients]
        complete = all(v is not None for v in chosen)
        plans.append({"slug": slug, "tag": tag, "title": title, "duration": duration,
                      "steps": steps, "ingredients": ingredients, "note": note,
                      "extra_wait": EXTRA_WAIT.get(slug), "included_wait": INCLUDED_WAIT.get(slug),
                      "chosen": chosen, "complete": complete,
                      "extras": extra_ingredients(slug), "groups": ingredient_groups(slug),
                      "deals": sum(bool(v and v["percent"]) for v in chosen),
                      "used": sum((v["used"] for v in chosen if v), Decimal(0)),
                      "saving": sum((v["saving"] for v in chosen if v), Decimal(0)),
                      "purchase": sum((v["price"] for v in chosen if v), Decimal(0))})
    return sorted(plans, key=lambda p: (not p["complete"], -p["deals"], -p["saving"], bool(p["extras"]), p["slug"]))

RECIPE_STYLES = {
    "pack-rice": ("rice", "ごはん料理"),
    "rice": ("rice", "米から作る料理"),
    "pasta": ("pasta", "パスタ料理"),
    "retort-curry": ("curry", "カレーのアレンジ"),
    "oatmeal": ("oats", "オートミール料理"),
    "granola": ("granola", "グラノーラ"),
    "bag-noodles": ("noodles", "袋麺のアレンジ"),
    "cup-noodles": ("noodles", "カップ麺と一品"),
}


def scale_extra_quantity(quantity, servings):
    """Scale explicit quantities only; never invent a weight for vague amounts."""
    match = re.fullmatch(r"(\d+(?:\.\d+)?|1/2)(g|ml|個|本|玉|枚|パック|食|袋)", quantity)
    if match:
        raw, unit = match.groups()
        value = (Decimal("0.5") if raw == "1/2" else Decimal(raw)) * servings
        return f"{value.normalize():f}{unit}"
    match = re.fullmatch(r"(小さじ|大さじ)(\d+(?:\.\d+)?)", quantity)
    if match:
        unit, value = match.groups()
        return f"{unit}{(Decimal(value) * servings).normalize():f}"
    return quantity if servings == 1 else f"{quantity}（人数に合わせて調整）"


def serving_estimate(plan, servings, *, budget_only=False):
    """Keep selected offers fixed; estimate new package counts, not a new ranking."""
    if type(servings) is not int or not 1 <= servings <= 6:
        raise ValueError("servings must be 1–6")
    rows, packages = [], {}
    complete = bool(plan["complete"]) and len(plan["ingredients"]) == len(plan["chosen"])
    for spec, offer in zip(plan["ingredients"], plan["chosen"]):
        _, label, key, amount, unit = spec
        required = Decimal(amount) * servings
        row = [label, f"{required.normalize():f}{unit}", "掲載商品の価格未確認"]
        if offer:
            item = offer["item"]
            total = positive((item.get("quantity") or {}).get(key))
            price = positive(offer["price"])
            if total and price:
                ident = str(item["id"])
                if ident not in packages:
                    packages[ident] = [key, total, price, required]
                elif packages[ident][:3] == [key, total, price]:
                    packages[ident][3] += required
                else:
                    complete = False
                row[2] = f"使用分 {money(price * required / total)}"
            else:
                complete = False
        else:
            complete = False
        rows.append(row)
    rows.extend([label, scale_extra_quantity(quantity, servings), "別途用意・価格未確認"] for label, quantity, _ in plan["extras"])
    used = purchase = None
    if complete:
        used_value = sum((price * required / total for _, total, price, required in packages.values()), Decimal(0))
        buy_value = sum((price * (required / total).to_integral_value(rounding=ROUND_CEILING) for _, total, price, required in packages.values()), Decimal(0))
        if budget_only:
            return [int(v.to_integral_value(rounding=ROUND_CEILING)) for v in (used_value, buy_value)]
        used = money(used_value)
        purchase = money(buy_value)
        shown = set()
        for row, offer in zip(rows, plan["chosen"]):
            ident = str(offer["item"]["id"])
            if ident not in shown:
                _, total, _, required = packages[ident]
                sets = (required / total).to_integral_value(rounding=ROUND_CEILING)
                row[2] += f"／必要 {sets:f}セット"
                shown.add(ident)
    if budget_only:
        return None
    totals = recipe_nutrition_totals(plan)
    nutrients = []
    if totals:
        for field, label, unit, places in NUTRIENTS:
            value = totals[field]
            nutrients.append([label, "未確認" if value is None else f"{(value * servings).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)} {unit}"])
    return {"rows": rows, "used": used, "purchase": purchase, "nutrients": nutrients}


def pack_serving_estimates(estimates):
    """Keep server-calculated values lossless; repeated display strings are shared across six servings."""
    strings, ids = [], {}

    def code(value):
        if value is None:
            return None
        if value not in ids:
            ids[value] = len(strings)
            strings.append(value)
        return ids[value]

    servings = [
        [
            [[code(value) for value in row] for row in entry["rows"]],
            code(entry["used"]), code(entry["purchase"]),
            [[code(value) for value in row] for row in entry["nutrients"]],
        ]
        for entry in estimates
    ]
    return {"v": 1, "t": strings, "p": servings}


def render_serving_calculator(plan):
    estimates = [serving_estimate(plan, n) for n in range(1, 7)]
    payload = escape(json.dumps(pack_serving_estimates(estimates), ensure_ascii=False, separators=(",", ":")), quote=True)
    options = "".join(f'<option value="{n}">{n}人前</option>' for n in range(1, 7))
    return (f'<details class="recipe-servings" data-recipe-servings="{payload}" hidden>'
            '<summary>人数に合わせて材料・費用を計算</summary>'
            f'<label>何人前作る？<select data-serving-count>{options}</select></label>'
            '<p class="recipe-serving-note">下記は選択人数分。元のレシピ・栄養検索は1人前です。'
            '調理時間・加熱方法は単純に倍にせず、器具や商品表示に合わせて調整してください。</p>'
            '<div data-serving-output aria-live="polite"></div>'
            '<p class="recipe-serving-note">掲載食材の購入額は同じ商品を必要セット数だけ購入する場合の参考値。'
            '手持ち在庫・追加食材の価格・配送先別送料は含みません。栄養合計は登録材料の参考値です。</p></details>')


def budget_payload(plans, updated):
    """One-dish quotes only; incomplete displayed prices are not eligible."""
    rows = []
    for plan in plans:
        if not plan["complete"] or not plan["ingredients"]:
            continue
        quotes = [serving_estimate(plan, n, budget_only=True) for n in range(1, 7)]
        if any(q is None or not 0 < q[0] <= q[1] <= 10_000_000 for q in quotes):
            continue
        rows.append([plan["slug"], bool(plan["extras"]), quotes])
    return {"v": 1, "observed": updated.isoformat(), "total": len(plans), "rows": rows}


def render_recipe_shelf(results, updated, *, prefix="", image_html=None, min_items=3, defer_collection=False, open_collection=False, collection_output=None):
    plans = select_recipes(results, updated.date())
    cards, search_rows = [], []
    selected_seasons = {p["slug"]: RECIPE_SEASONS[p["slug"]] for p in plans if p["slug"] in RECIPE_SEASONS}
    for index, p in enumerate(plans[:3] if defer_collection else plans):
        rows = []
        for spec, v in zip(p["ingredients"], p["chosen"]):
            category, label, _, amount, unit = spec
            portion = f"{amount}{unit}"
            category_link = (f'<a class="recipe-category" href="{prefix}categories/{category}/">売り場で比較 →</a>'
                             if len(results.get(category, ([], []))[0]) >= min_items else "")
            if not v:
                unconfirmed = ("条件に合う掲載商品は未確認。売り場で原材料表示をご確認ください。"
                               if p["slug"] in UNVERIFIED_ANCHOR_VARIANTS else "比較可能な掲載商品なし")
                rows.append(f'<div class="recipe-ingredient"><div><b>{label} {portion}</b><small>{unconfirmed}</small>{category_link}</div></div>')
                continue
            item = v["item"]
            image = image_html(item, "recipe-product-photo") if image_html and index < 3 else ""
            deal = (f'<span class="recipe-discount">過去30日中央値より{v["percent"]}%安い</span>'
                    f'<small>過去{v["days"]}日分の取得価格と比較</small>' if v["percent"] else "")
            metric = ("per_serving" if category in {"pack-rice", "retort-curry", "bag-noodles", "cup-noodles"}
                      else "per_kg" if category == "rice" else "per_100g")
            unit_price = positive(item.get("unit_prices", {}).get(metric))
            link = ""
            if unit_price:
                link = (f'<a class="recipe-buy" href="{escape(item["url"], quote=True)}" target="_blank" rel="nofollow sponsored noopener" '
                        f'data-affiliate="rakuten" data-position="recipe_shelf" data-category="{category}" '
                        f'data-product-id="{escape(str(item["id"]), quote=True)}" data-product-name="{escape(item["name"], quote=True)}" '
                        f'data-metric="{metric}" data-unit-price="{unit_price:.6f}" data-shipping="included">商品を確認（広告） →</a>')
            rows.append(f'<div class="recipe-ingredient">{image}<div><b>{label} {portion}</b>'
                        f'<small class="recipe-product-name">{escape(item["name"])}</small>{deal}'
                        f'<small>購入1セット {money(v["price"])}</small>{category_link}{link}</div>'
                        f'<strong class="recipe-portion">{money(v["used"])}</strong></div>')
            product_nutrition = render_product_nutrition(item, spec)
            if product_nutrition:
                rows.append(product_nutrition)
        for label, quantity, group in p["extras"]:
            rows.append(f'<div class="recipe-ingredient"><div><b>{escape(label)} {escape(quantity)}</b>'
                        '<small>別途用意する食材・価格未確認</small></div></div>')
        chips = "".join(f'<span>{escape(group)}</span>' for group in p["groups"])
        nutrition = (f'<div class="recipe-nutrition"><p>食材の組み合わせ</p>'
                     f'<div class="recipe-food-groups">{chips or "商品表示を確認"}</div>'
                     '<small>栄養量・充足度は未計算の材料・項目があります。栄養充足度の判定は行いません。</small></div>')
        if p["complete"]:
            cost = f'<div class="recipe-cost"><span>掲載食材の使用分・1人前目安</span><strong>{money(p["used"])}</strong></div>'
            if p["deals"]:
                cost += f'<p class="recipe-saving">値下がり確認食材 {p["deals"]}品・使用分の差額 約{money(p["saving"])}</p>'
            cost += f'<p class="recipe-purchase">掲載食材を各1セット購入する場合 {money(p["purchase"])}<br>配送先別送料・最終決済額は販売店で確認。{(" 追加食材の費用は別途必要です。" if p["extras"] else "")}</p>'
        else:
            cost = '<p class="recipe-purchase">一部の価格が未確認のため、合計は表示しません。</p>'
        categories = " ".join(spec[0] for spec in p["ingredients"])
        theme, family = RECIPE_STYLES[p["ingredients"][0][0]]
        featured = " open" if index < 3 else ""
        ingredient_count = len(p["ingredients"]) + len(p["extras"])
        keywords = " ".join([p["title"], *(spec[1] for spec in p["ingredients"]), *(extra[0] for extra in p["extras"])])
        duration = p["duration"]
        minutes = "".join(c for c in duration if c.isdigit())
        wait_line = ""
        if p["extra_wait"]:
            # 0 already means no usable bound in the v1 search index and DOM.
            # All positive known extra waits here also exceed the 30-minute shelf filter.
            minutes = "0"
            duration = f"調理 {duration}"
            wait_line = f'<p class="recipe-wait" data-recipe-wait="extra"><strong>別途</strong> {escape(p["extra_wait"])}</p>'
        elif p["included_wait"]:
            wait_line = f'<p class="recipe-wait" data-recipe-wait="included">{escape(p["included_wait"])}</p>'
        totals = recipe_nutrition_totals(p) or {}
        nutrient_attrs = "".join(
            f' data-recipe-nutrient-{key}="{value:f}"'
            for key, value in totals.items()
            if key in {"energy", "protein", "fiber", "salt"} and value is not None
        )
        if collection_output is not None and index >= 3:
            search_rows.append([p["slug"], keywords, categories, int(minutes or 0), p["deals"],
                                {key: format(totals[key], "f") for key in ("energy", "protein", "fiber", "salt")
                                 if totals.get(key) is not None}])
        pick = selected_seasons.get(p["slug"])
        season_attr = f' data-recipe-season="{pick[0]}"' if pick else ""
        season_badge = f'<span>{SEASON_LABELS[pick[0]]}の食材：{escape(pick[1])}</span>' if pick else ""
        cards.append(f'<article class="recipe-card" id="recipe-{p["slug"]}" data-recipe="{p["slug"]}" data-recipe-deals="{p["deals"]}"'
                     f' data-recipe-categories="{escape(categories, quote=True)}" data-recipe-minutes="{minutes}" data-recipe-keywords="{escape(keywords, quote=True)}"{nutrient_attrs}{season_attr}>'
                     f'<div class="recipe-card-head" data-recipe-theme="{theme}">'
                     f'<p class="recipe-family">{family}</p><h3>{escape(p["title"])}</h3>'
                     f'<div class="recipe-meta"><span>{escape(duration)}</span><span>1人前</span>{season_badge}</div>{wait_line}</div>'
                     f'<button type="button" class="recipe-save" data-recipe-save="{p["slug"]}" aria-pressed="false" hidden>＋ 届いたら作る</button>'
                     f'{cost}{render_serving_calculator(p)}{nutrition}{render_recipe_nutrition_totals(p)}{render_reference_nutrition(p["ingredients"], p["extras"])}<details class="recipe-ingredients-panel"{featured}>'
                     f'<summary>材料と購入先 <span>{ingredient_count}項目</span></summary>'
                     f'<div class="recipe-ingredients">{"".join(rows)}</div></details>'
                     f'<details class="recipe-method"><summary>作り方を見る</summary>{render_recipe_method(p["steps"])}<small>{escape(p["note"])}</small></details></article>')
    options = (
        ("pack-rice", "パックご飯"), ("rice", "米"), ("pasta", "パスタ"),
        ("retort-curry", "レトルトカレー"), ("oatmeal", "オートミール"),
        ("granola", "グラノーラ"), ("bag-noodles", "袋麺"), ("cup-noodles", "カップ麺"),
    )
    category_options = "".join(f'<option value="{key}">{label}</option>' for key, label in options)
    available = {key for plan in plans for key, value in (recipe_nutrition_totals(plan) or {}).items() if value is not None}
    nutrition_options = [
        ("energy", "energy-500", "エネルギー500kcal以下"),
        ("protein", "protein-20", "たんぱく質20g以上"),
        ("fiber", "fiber-5", "食物繊維5g以上"),
        ("salt", "salt-2", "食塩相当量2g以下"),
    ]
    eligible = [(value, label) for key, value, label in nutrition_options if key in available]
    nutrition_filter = (
        '<label>栄養条件（登録材料・1人前）<select data-recipe-nutrition>'
        '<option value="">指定なし</option><option value="known">栄養合計参考値あり</option>'
        + "".join(f'<option value="{value}">{label}</option>' for value, label in eligible)
        + '</select></label>'
        '<p class="recipe-nutrition-filter-note">栄養条件は全登録材料の該当成分を計算できる料理のみ対象。丸め前の参考値で判定し、個人の必要量や健康効果は判定しません。</p>'
        if eligible else '<p class="recipe-nutrition-filter-note">栄養合計と栄養条件検索は、全登録材料の成分値を照合できた料理から順次提供します。</p>'
    )
    season_options = "".join(
        f'<option value="{key}">{label}の食材</option>' for key, label in SEASON_LABELS.items()
    )
    season_filter = (
        '<label>季節の食材<select data-recipe-season-filter aria-describedby="recipe-season-note">'
        '<option value="">指定なし</option>' + season_options + '</select></label>'
        '<p id="recipe-season-note" class="recipe-nutrition-filter-note">季節を確認した料理だけを表示します。'
        '出回る時期は地域や品種・栽培方法で異なります。価格や入荷の表示ではありません。</p>'
    ) if selected_seasons else ""
    filters = (
        '<div class="recipe-filters" data-recipe-filters hidden>'
        '<label>料理名・食材で探す<input type="search" data-recipe-query placeholder="例：ツナ、卵、パスタ" maxlength="80"></label>'
        '<label>掲載食材<select data-recipe-category><option value="">すべての食材</option>'
        + category_options + '</select></label>'
        '<label>できあがり時間の目安<select data-recipe-time aria-describedby="recipe-time-note"><option value="">指定なし</option>'
        '<option value="10">10分以内</option><option value="15">15分以内</option>'
        '<option value="20">20分以内</option><option value="30">30分以内</option></select></label>'
        '<p id="recipe-time-note" class="recipe-nutrition-filter-note">別途、浸水・発酵・冷却などが必要な料理は時間指定の結果に含みません。</p>'
        + season_filter + nutrition_filter +
        '<label class="recipe-filter-check"><input type="checkbox" data-recipe-discount-only>値下がり確認食材がある料理</label>'
        '<button type="button" data-recipe-reset>条件をクリア</button>'
        '<p class="recipe-filter-count" role="status" aria-live="polite" data-recipe-count></p>'
        '</div><p data-recipe-no-results hidden>条件に合う料理がありません。栄養未確認の料理は栄養条件の対象外です。条件を変えてみてください。</p>'
    )
    any_deals = any(p["deals"] for p in plans)
    message = ("価格履歴から値下がりを確認できた食材のある料理を優先しています。" if any_deals
               else "現在、この食卓の候補に値下がりを確認できた食材はありません。ストック活用のヒントとしてご覧ください。")
    total = len(plans)
    revision = sha256(json.dumps(["indexed-category-packs-v1", updated.isoformat(), plans, selected_seasons], ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:20]
    collection_url = f"{prefix}recipes/"
    search_folder = f"search-v1-{revision}"
    if collection_output is not None:
        target = collection_output / search_folder
        target.mkdir(parents=True, exist_ok=True)
        compact = lambda data: json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        # Category packs reduce broad-search transfer but never change which rows match.
        # Keep only deterministic packs with enough cards to replace individual requests.
        buckets = {}
        for key, _ in options:
            records = [[row[0], card] for row, card in zip(search_rows, cards[3:], strict=True)
                       if key in row[2].split()]
            if len(records) <= 8:
                continue
            buckets[key] = len(records)
            (target / f"bucket-{key}.json").write_text(
                compact({"v": 1, "revision": revision, "category": key, "cards": records}), encoding="utf-8")
        compact_seasons = {row[0]: selected_seasons[row[0]][0] for row in search_rows if row[0] in selected_seasons}
        (target / "index.json").write_text(
            compact({"v": 1, "revision": revision, "rows": search_rows, "buckets": buckets, "seasons": compact_seasons}), encoding="utf-8")
        (collection_output / "budget-v1.json").write_text(compact(budget_payload(plans, updated)), encoding="utf-8")
        for row, card in zip(search_rows, cards[3:], strict=True):
            slug = row[0]
            if slug.startswith("bucket-") or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,79}", slug):
                raise ValueError("invalid recipe fragment identity")
            (target / f"{slug}.json").write_text(
                compact({"v": 1, "revision": revision, "id": slug, "card": card}), encoding="utf-8")
    collection_note = (
        f'<p class="recipe-collection-note"><a href="{collection_url}">レシピ一覧を別ページで見る →</a></p>'
        f'<p role="status" data-recipe-load-status></p>'
        if defer_collection else ""
    )
    season_links = ""
    if selected_seasons and (defer_collection or open_collection):
        lists = []
        for key, label in SEASON_LABELS.items():
            names = []
            for p in plans:
                pick = selected_seasons.get(p["slug"])
                if pick and pick[0] == key:
                    url = f'{collection_url if defer_collection else ""}#recipe-{p["slug"]}'
                    names.append(f'<li><a href="{url}">{escape(p["title"])}</a>（{escape(pick[1])}）</li>')
            if names:
                lists.append(f'<li><b>{label}</b><ul>{"".join(names)}</ul></li>')
        season_links = (f'<noscript><div class="recipe-collection-note" data-recipe-season-links>'
                        f'<h3>季節の食材から探す</h3><ul>{"".join(lists)}</ul>'
                        f'<p>地域や栽培による違いがあります。<a href="{MAFF_SEASONS}">農林水産省の参考資料</a>。</p>'
                        '</div></noscript>')
    library_open = " open" if open_collection else ""
    collection_attrs = f' data-recipe-collection="{collection_url}" data-recipe-search="{collection_url}{search_folder}/"' if defer_collection else ""
    return (f'<section class="section recipe-shelf" id="pantry-recipes" data-recipe-total="{total}" data-recipe-revision="{revision}"{collection_attrs}><div class="section-kicker">FROM THE PANTRY</div>'
            f'<h2>お得な食材から、食卓を考える。</h2><p class="sub">通販で備えて、届いたら楽しむ一品。{message}</p>'
            f'<div class="recipe-save-tools"><a href="{prefix}saved/#saved-recipes">届いたら作るリストを見る →</a><p role="status" data-recipe-status></p></div>'
            f'{filters}{season_links}<div class="recipe-grid">{"".join(cards[:3])}</div>'
            f'<details class="recipe-library"{library_open}><summary>ほかの料理 {max(0,total-3)}種類を見る</summary><div class="recipe-grid" data-collection-grid>{"".join(cards[3:])}</div></details>{collection_note}'
            f'<p class="fine recipe-note">価格確認：{updated:%Y-%m-%d %H:%M} JST。値下がりは同じ商品・数量の過去30日以内3日以上の取得価格中央値比5%以上。'
            f'過去送料は比較していません。使用分は購入額を内容量で按分した参考費用で、購入総額とは異なります。'
            f'掲載内最安の使用分費用から10%以内で値下がり候補を優先します。追加食材の価格は未計算です。栄養値は確認できた材料・成分に限り表示し、全登録材料の値がある成分のみ合計参考値を表示します。'
            f'食材の組み合わせは<a href="https://www.maff.go.jp/j/syokuiku/kenzensyokuseikatsu/about_b_guide.html" rel="noopener">食事バランスガイド</a>を参考にしています。'
            f'季節の表示は<a href="{MAFF_SEASONS}">農林水産省の四季の食材</a>と<a href="{MAFF_VEGETABLES}">野菜の資料</a>を参考にしています。'
            f'地域・注文時刻・在庫で到着日は変わります。当日・翌日の到着を保証するものではありません。実際の配送日・送料・調理方法・アレルギー情報は販売店や商品表示で確認してください。</p></section>')


PANTRY_FINDER_FOCUS_CSS = '.recipe-pantry-jump{display:inline-flex;align-items:center;min-height:44px;padding:.28rem .76rem;margin:.18rem 0 .45rem;border:1px solid #b6c3ae;border-radius:8px;color:#28563f;background:#f1f5ed;text-underline-offset:.2em}.recipe-pantry-jump[hidden]{display:none}.recipe-pantry-jump:focus-visible,#pantry-finder:focus-visible{outline:3px solid #28563f;outline-offset:3px}#pantry-finder{scroll-margin-top:5rem}.recipe-pantry-finder .recipe-pantry-use-up{margin:.52rem 0;padding:.42rem .64rem;border-left:3px solid #748b6f;background:#f0f4eb;color:#284834;line-height:1.5;font-size:.88rem}.recipe-pantry-use-up[data-pantry-finishes=true]{font-weight:750}.pantry-finder-action:empty{display:none}.recipe-pantry-finder li>.pantry-finder-plan{background:#ecf3e9;border-color:#bac9b2;font-weight:700;margin:0 .38rem .3rem .35rem}.recipe-pantry-finder li>.pantry-finder-plan:focus-visible{outline:3px solid #28563f;outline-offset:2px}'

SHOPPING_ORIGINS_CSS = '.recipe-shopping-origins{margin:0 0 .55rem 30px;min-width:0;color:#28563f}.recipe-shopping-origins summary{box-sizing:border-box;min-height:44px;line-height:1.5;padding:.62rem .4rem;cursor:pointer;font-weight:650;font-size:.85rem}.recipe-shopping-origins summary:focus-visible{outline:3px solid #28563f;outline-offset:1px;border-radius:.4rem}.recipe-shopping-origins dl{margin:.1rem 0 .45rem;padding:.22rem .65rem;background:#f2f5ed;border-left:3px solid #819574;border-radius:.25rem;font-size:.83rem;color:#2f3b31}.recipe-shopping-origins dl div{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:start;gap:.3rem .65rem;padding:.42rem 0}.recipe-shopping-origins dl div+div{border-top:1px solid #d1ddc5}.recipe-shopping-origins dt{overflow-wrap:anywhere}.recipe-shopping-origins dd{margin:0;white-space:nowrap;font-variant-numeric:tabular-nums;font-weight:700}'

SHOPPING_WEEK_RANGE_CSS = '.recipe-shopping-period{margin:.7rem 0;padding:.55rem .75rem .65rem;border:1px solid #b2c0ae;border-radius:.55rem;min-width:0;background:#f0f4eb;color:#2a4737}.recipe-shopping-period legend{padding:0 .25rem;font-weight:700;font-size:.9rem}.recipe-shopping-period-controls{display:flex;flex-wrap:wrap;gap:.4rem .65rem;align-items:end}.recipe-shopping-period label{display:grid;gap:.15rem;font-weight:650;font-size:.84rem}.recipe-shopping-period select,.recipe-shopping-period button{min-height:44px;box-sizing:border-box}.recipe-shopping-period button{max-width:100%}.recipe-shopping-period [aria-invalid="true"]{border-color:#9a3d25}.recipe-shopping-period p{margin:.42rem 0 0}'

WEEK_COOK_CSS = '.recipe-week-cook{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:.4rem .8rem;padding:.65rem .75rem;margin:.6rem 0;border:1px solid #b3c2af;border-radius:.6rem;background:#f1f5ee;color:#294632}.recipe-week-cook[hidden]{display:none}.recipe-week-cook span{font-size:.88rem;overflow-wrap:anywhere;min-width:0}.recipe-week-cook a{display:inline-flex;align-items:center;min-height:44px;color:#264e39;font-weight:750;text-underline-offset:.2em}.recipe-week-cook a:focus-visible{outline:3px solid #315841;outline-offset:3px;border-radius:.18rem}'

WEEK_MEMO_CSS = '.recipe-week-memo{margin:.8rem 0;padding:0 .75rem .55rem;border:1px solid #c4ccbe;border-radius:.65rem;background:#fafbf7}.recipe-week-memo>summary{min-height:44px;display:list-item;align-content:center;font-weight:700;color:#2d4b35;cursor:pointer}.recipe-week-memo textarea{box-sizing:border-box;width:100%;max-width:100%;resize:vertical;padding:.55rem;border:1px solid #86977f;border-radius:.35rem;color:#23382b;background:#fff;font:inherit;line-height:1.55}.recipe-week-memo button{min-height:44px;margin-top:.4rem}.recipe-week-memo [hidden]{display:none}.recipe-week-memo :focus-visible{outline:3px solid #315841;outline-offset:2px}'

def render_saved_recipes(*, collection_route=False):
    """Stable recipe identity only; saved prices and delivery dates never persisted."""
    recipe_path = "../recipes/" if collection_route else "../"
    rows = []
    for slug, tag, title, duration, steps, ingredients, note in RECIPES + recipe_specs():
        materials = [[spec[1], f"{spec[3]}{spec[4]}", "掲載食材"] for spec in ingredients]
        materials.extend([label, quantity, "別途用意"] for label, quantity, _ in extra_ingredients(slug))
        payload = escape(json.dumps(materials, ensure_ascii=False, separators=(",", ":")), quote=True)
        options = "".join(f'<option value="{n}">{n}人前</option>' for n in range(1, 7))
        rows.append(f'<li data-saved-recipe="{slug}" data-shopping-materials="{payload}" hidden><div><b>{escape(title)}</b>'
                    f'<small>{escape(duration)} · 1人前が基準</small>'
                    f'<div class="recipe-shopping-choice" data-shopping-choice hidden>'
                    f'<label><input type="checkbox" data-shopping-include checked> 買い物リストに含める</label>'
                    f'<label>人数<select data-shopping-servings>{options}</select></label>'
                    '<button type="button" data-cook-preview>作った！ 在庫更新</button></div>'
                    f'<a href="{recipe_path}#recipe-{slug}">材料・作り方・現在の掲載価格を見る →</a></div>'
                    f'<button type="button" data-recipe-remove="{slug}">削除</button></li>')
    days = "月火水木金土日"
    day_options = "".join(f'<option value="{i}">{day}曜日</option>' for i, day in enumerate(days))
    end_day_options = "".join(f'<option value="{i}"{" selected" if i == 6 else ""}>{day}曜日</option>'
                              for i, day in enumerate(days))
    servings_options = "".join(f'<option value="{n}">{n}人前</option>' for n in range(1, 7))
    week_days = "".join(f'<li><button type="button" data-week-jump="{i}"><span>{day}曜</span>'
                        f'<strong data-week-summary="{i}">未定</strong></button></li>' for i, day in enumerate(days))
    budget = ('<details class="meal-budget" data-meal-budget hidden>'
              '<summary>予算を決めて、献立の候補を見る</summary>'
              '<div class="meal-budget-body"><p>食事1回・1品分の参考額です。掲載食材だけを計算し、週合計や決済額は表示しません。</p>'
              '<p class="fine">候補は検索した人数のまま献立に入力できます。曜日を選んで保存するまでは、週の献立と週の買い物リストは変わりません。</p>'
              '<div class="meal-budget-options">'
              '<label>目安の上限（円）<input data-budget-limit type="text" value="500" inputmode="numeric" maxlength="5" autocomplete="off"></label>'
              f'<label>何人前？<select data-budget-servings>{servings_options}</select></label>'
              '<label>どの費用を見る？<select data-budget-mode><option value="used">使う分の費用</option>'
              '<option value="buy">掲載食材を買う金額</option></select></label></div>'
              '<label class="meal-budget-check"><input data-budget-partial type="checkbox"> 別途用意する食材の価格が未確認でも表示する</label>'
              '<button type="button" data-budget-run>候補を確認</button>'
              '<p role="status" aria-live="polite" data-budget-status></p>'
              '<ul data-budget-results></ul>'
              '<p class="fine">在庫・追加食材・配送先別送料は反映しません。使う分は内容量で按分し、1円未満は切り上げます。購入額は同じ掲載商品を必要セット数購入する場合です。</p>'
              '</div></details><script defer src="../assets/meal-budget.js"></script>'
              '<link rel="stylesheet" href="../assets/meal-budget.css">') if collection_route else ''
    weekly = ('<details class="recipe-week" data-recipe-week hidden id="meal-week">'
              '<summary><span>夕食の予定</span><strong>1週間の献立</strong><small data-week-tally>0 / 7日</small></summary>'
              '<div class="recipe-week-body"><p>保存した料理を、月曜から日曜までの夕食に。届く日が分かってから曜日を選べます。</p>'
              f'<ol class="recipe-week-board" aria-label="曜日別の夕食">{week_days}</ol>'
              '<p class="recipe-week-cook" data-week-cook hidden><span></span><a></a></p>'
              '<div class="recipe-week-editor">'
              f'<label>曜日<select data-week-day>{day_options}</select></label>'
              '<label>保存した料理<select data-week-recipe><option value="">未定</option></select></label>'
              f'<label>人数<select data-week-servings>{servings_options}</select></label>'
              '<button type="button" data-week-save>この曜日を保存</button></div>'
              '<button type="button" data-week-copy disabled style="margin:8px 0 4px" aria-describedby="week-copy-help">前日の料理と人数を入力</button>'
              '<p class="fine" id="week-copy-help">前日の料理が保存リストにあるときに入力できます。入力だけでは献立・買い物リストは変わりません。「この曜日を保存」で確定します。</p>'
              '<p role="status" data-week-status></p>' + budget +
              '<section class="recipe-week-reuse" data-week-reuse hidden><h3>この献立で使い回せる食材</h3>'
              '<p>同じ食材・単位で分量が分かるものを曜日ごとに表示。必要量の目安で、在庫や消費期限は反映していません。</p>'
              '<ul></ul></section>'
              '<a href="#weekly-shopping" data-week-shop hidden>この献立の買い物リストを見る →</a>'
              '<details class="recipe-week-memo" data-week-memo hidden><summary>献立メモを開く</summary>'
              '<p class="fine">保存した料理と人数だけをテキストにします。このページから送信はしません。</p>'
              '<textarea rows="11" readonly aria-label="保存済みの週間献立メモ" spellcheck="false"></textarea>'
              '<button type="button" data-week-memo-copy disabled>献立メモをコピー</button>'
              '<p class="fine" role="status" data-week-memo-status></p></details>' 
              '<p class="fine">各曜日に1品。未定を選んで保存するとその曜日を空けられます。このブラウザに保存し、日付や配送予定とは連動しません。材料を買う日と調理する日は別に確認してください。</p>'
              '</div></details>')
    return (f'<style>{PANTRY_FINDER_FOCUS_CSS}{SHOPPING_ORIGINS_CSS}{SHOPPING_WEEK_RANGE_CSS}{WEEK_COOK_CSS}{WEEK_MEMO_CSS}</style>'
            '<section class="section recipe-shelf" id="saved-recipes">'
            '<div class="section-kicker">MY PANTRY TABLE</div><h2>届いたら作るリスト</h2>'
            '<p class="sub">気になった料理をここに保存。食品が届いたら、材料と作り方を確認できます。</p>'
            '<a class="recipe-pantry-jump" data-pantry-finder-jump hidden href="#pantry-finder">食品庫の残りから料理を探す ↓</a>'
            '<p data-saved-recipe-empty>まだ料理は保存されていません。</p>'
            '<p role="status" data-recipe-status></p>'
            + weekly + '<ul class="saved-recipe-list" data-saved-recipe-list>'+"".join(rows)+'</ul>'
            '<section class="recipe-shopping" id="weekly-shopping" data-shopping-panel hidden aria-labelledby="recipe-shopping-heading">'
            '<h3 id="recipe-shopping-heading">まとめて買い物リスト</h3>'
            '<label class="recipe-shopping-mode" data-shopping-mode-wrap hidden>集計する料理<select data-shopping-mode>'
            '<option value="saved">保存リストで選んだ料理</option><option value="week">1週間の献立に入れた料理</option>'
            '</select></label>'
            '<fieldset class="recipe-shopping-period" data-shopping-day-range hidden aria-describedby="shopping-day-help">'
            '<legend>買い物に含める曜日</legend><div class="recipe-shopping-period-controls">'
            f'<label>開始曜日<select data-shopping-day-start>{day_options}</select></label>'
            f'<label>終了曜日<select data-shopping-day-end>{end_day_options}</select></label>'
            '<button type="button" data-shopping-day-reset>全曜日に戻す</button></div>'
            '<p class="fine" id="shopping-day-help">両端を含めて集計します。表示と買い足しメモだけを切り替え、献立・食品庫や実際の日付は変えません。</p></fieldset>'
            '<p>選んだ料理の人数分をまとめます。同名・同単位・同区分の材料を合算します。「使う曜日・料理」を開くと必要量の内訳が分かります。適量や少量は料理別に表示します。</p>'
            '<p data-shopping-status role="status" aria-live="polite"></p>'
            '<p>手持ち量を入力すると、必要量から差し引いた不足量を表示します。未入力・不正な入力は不足量未確認として扱います。</p>'
            '<div class="recipe-stock-tools"><label><input type="checkbox" data-shopping-shortage-only>不足・要確認の材料だけ表示</label>'
            '<button type="button" data-shopping-stock-clear>手持ち量をクリア</button></div>'
            '<ul data-shopping-list></ul>'
            '<p data-shopping-stock-empty hidden>入力済みの材料はすべて足りています。</p>'
            '<details data-shopping-memo hidden style="margin-top:1rem"><summary>買い足しメモをコピー</summary>'
            '<p class="fine" id="recipe-shopping-memo-help">入力した手持ち量を差し引きます。残量や分量が未確認の材料は、買う量と分けて載せます。確認チェックはメモへの掲載には影響しません。</p>'
            '<label>買い足しメモ<textarea data-shopping-memo-text readonly rows="7" aria-describedby="recipe-shopping-memo-help" style="display:block;box-sizing:border-box;width:100%;min-width:0;padding:.65rem;margin:.35rem 0 .6rem;font:inherit;border:1px solid currentColor;border-radius:.65rem;background:var(--paper,#fffdf8);color:inherit"></textarea></label>'
            '<div class="recipe-stock-tools"><button type="button" data-shopping-memo-copy>メモをコピー</button></div>'
            '<p class="fine" data-shopping-memo-feedback role="status"></p></details>'
            '<p class="fine">手持ち量は「マイ食品庫」で保存できます。確認チェックは購入の記録ではありません。同じタブで当日に開き直したとき、必要量・使う料理・手持ち量が同じ材料だけチェックを復元します。'
            '手持ち量は同じ食材・単位・区分でのみ差し引きます。別単位、適量・少量は自動換算しません。商品規格・購入セット数・価格は集計していません。</p></section>'
            '<section class="recipe-shopping recipe-pantry" data-pantry-panel hidden aria-labelledby="recipe-pantry-heading">'
            '<h3 id="recipe-pantry-heading">マイ食品庫</h3>'
            '<p>買い物リストに入力した手持ち量や、ここで追加した食材を保存できます。使った量は自動で減りません。「作った！」で減算内容を確認してから更新できます。</p>'
            '<div class="recipe-pantry-add"><label>食材<select data-pantry-material></select></label>'
            '<label>手持ち量<input type="text" inputmode="decimal" maxlength="8" data-pantry-amount placeholder="例：100"></label>'
            '<button type="button" data-pantry-add>追加・更新</button></div>'
            '<p data-pantry-status role="status" aria-live="polite"></p><ul data-pantry-list></ul>'
            '<div class="recipe-stock-tools"><button type="button" data-pantry-save>食品庫に保存</button>'
            '<button type="button" data-pantry-reload>保存済みを読み直す</button></div>'
            '<p class="fine">保存するのはこのブラウザ内の食材名・単位・区分・数量のみです。端末間同期や消費期限管理は行いません。削除も保存ボタンで確定します。</p></section>'
            '<section class="recipe-shopping recipe-pantry-finder" id="pantry-finder" tabindex="-1" data-pantry-finder hidden aria-labelledby="recipe-pantry-finder-heading">'
            '<h3 id="recipe-pantry-finder-heading">家にある食材で何が作れる？</h3>'
            '<p>保存済みの食品庫から、今使いたい食材が入る料理を探せます。使う量と残る量は、各料理を単独で作る場合の目安です。</p>'
            '<div class="recipe-pantry-add"><label>人数<select data-pantry-finder-servings>'
            '<option value="1">1人前</option><option value="2">2人前</option><option value="3">3人前</option>'
            '<option value="4">4人前</option><option value="5">5人前</option><option value="6">6人前</option></select></label>'
            '<label>条件<select data-pantry-finder-mode><option value="ready">全材料が足りる料理</option>'
            '<option value="near">不足・要確認が1〜2項目の料理</option><option value="any">食材が1項目以上足りる料理</option></select></label>'
            '<label>使い切りたい食材<select data-pantry-finder-focus disabled><option value="">指定しない</option></select></label></div>'
            '<p data-pantry-finder-status role="status" aria-live="polite"></p>'
            '<p class="pantry-finder-action" data-pantry-finder-action role="status" aria-live="polite"></p>'
            '<ul data-pantry-finder-results></ul>'
            '<p class="fine">在庫未登録の食材、適量・少量は要確認です。未保存の食品庫変更は判定に反映しません。水などレシピに登録されていない材料、期限・品質、調理器具は別途確認してください。</p></section>'
            '<section class="recipe-shopping recipe-cook" data-cook-panel hidden aria-labelledby="recipe-cook-heading">'
            '<h3 id="recipe-cook-heading" tabindex="-1">調理後の在庫更新</h3>'
            '<p data-cook-status role="status" aria-live="polite"></p>'
            '<p>レシピどおりの量を使用した場合の計算です。実際の使用量と一致する場合だけ確定してください。'
            '在庫不足・未登録・分量未確定の材料は更新しません。</p>'
            '<ul data-cook-changes></ul>'
            '<div class="recipe-stock-tools"><button type="button" data-cook-confirm disabled>表示した減算を確定・保存</button>'
            '<button type="button" data-cook-cancel>閉じる</button></div>'
            '<p class="fine">確定すると食品庫を保存し直します。異なる量を使った場合はマイ食品庫で手動更新してください。</p></section>'
            '<p class="fine">料理IDと明示的に保存した手持ち量をこのブラウザに保存します。価格・配送予定は保存しません。</p>'
            '<a href="../#pantry-recipes" class="finder-go">食卓を探す →</a>'
            '<noscript>保存にはJavaScriptを有効にしてください。</noscript></section>')
