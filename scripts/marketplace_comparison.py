"""Opt-in, same-SKU comparison. No Yahoo offer enters the Rakuten ranking."""
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
import html
import re
import sys
from urllib.parse import urlsplit, urlunsplit, parse_qs

# Reuse the already tested probe, rather than duplicate identity/price rules.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analytics"))
from yahoo_pack_rice_probe import (
    PRODUCTS, affiliate_config, affiliate_target, exact_sato_rakuten,
    exact_sato_yahoo, fetch, price_pair_preview, EXPANSION, expansion_title,
    expansion_price_preview, expansion_rakuten_shipping_ok, safe_url,
)

FOOD_SITE_ID = "3790012"  # Public site identifier; not an API credential.

@dataclass(frozen=True)
class VerifiedPair:
    rakuten_price: int
    yahoo_price: int
    rakuten_url: str
    yahoo_url: str
    rakuten_checked: str
    yahoo_checked: str
    category: str = "pack-rice"
    listing_key: str = ""

# Category, display name, set label, divisor, unit, metric, retailer IDs.
PAIR_SPECS = {
    "pack-rice": ("サトウのごはん 銀シャリ 200g×80食", "80食セット", 80, "1食", "per_serving", "likaman:10040020", "likaman_950871-16"),
    "pasta": ("ディチェコ No.12 500g×24袋", "12kgセット", 120, "100g", "per_100g", "likaman:10033183", "likaman_927807-24"),
    "mineral-water": ("安曇野の天然水 2L×12本", "24Lセット", 24, "1L", "per_liter", "cocodecow:10778153", "cocodecow_y388eb"),
    "granola": ("カルビー フルグラ 700g×6袋", "4.2kgセット", 42, "100g", "per_100g", "okagesama-market:10003972", "okagesama-market_4901330748296"),
    "rice": ("東洋ライス 金芽米ハイセレクト 無洗米9kg", "4.5kg×2袋", 9, "1kg", "per_kg", "toyorice:10000262", "toyorice_1000370900"),
    "cup-noodles": ("日清 カップヌードル シーフード 75g×20個", "20食セット", 20, "1食", "per_serving", "kusuriaoki-r:10016845", "kusuriaoki-happy_60000000000169"),
    "bag-noodles": ("日清 チキンラーメン 5食×6袋", "30食セット", 30, "1食", "per_serving", "housechoice:10000613", "soukai_617082"),
    "retort-curry": ("カゴメ 大豆ミートのキーマカレー 中辛 180g×10個", "10食セット", 10, "1食", "per_serving", "kurashikenkou:10214315", "takuhaibin_7251288"),
    "oatmeal": ("アリサン 有機オートミール 1kg×3袋", "3kgセット", 30, "100g", "per_100g", "burgmarket:10000034", "sasaokaya_alishan-oatmeal-03"),
    "carbonated-water": ("チェリオ ラベルレス強炭酸水 1L×24本", "24本・24Lセット", 24, "1L", "per_liter", "whisky:10006882", "whisky_918488-2"),
}

# Additional pairs must have independently reviewed exact retailer identities.
# Populate only after verification. An automatic JAN hint never enters here.
ADDITIONAL_PAIR_SPECS = {
    # Both independently checked retailer pages identify the same 24-bottle case.
    # https://item.rakuten.co.jp/rakuten24/4514603420906/
    # https://store.shopping.yahoo.co.jp/soukai/4514603420906.html
    "wilkinson-label-free-500ml-24": (
        "carbonated-water",
        ("ウィルキンソン タンサン ラベルレス 500ml×24本", "24本・12Lセット", 12,
         "1L", "per_liter", "rakuten24:11109860", "soukai_4514603420906"),
        "https://item.rakuten.co.jp/rakuten24/4514603420906/",
    ),
    # Observed in actual JAN probe 46759400471. Public page confirms JAN,
    # label-free 500ml x 24 and the exact merchant code cot83665.
    # https://store.shopping.yahoo.co.jp/caramelcafe/cot83665.html
    "wilkinson-label-free-500ml-24-caramel": (
        "carbonated-water",
        ("ウィルキンソン タンサン ラベルレス 500ml×24本", "24本・12Lセット", 12,
         "1L", "per_liter", "rakuten24:11109860", "caramelcafe_cot83665"),
        "https://item.rakuten.co.jp/rakuten24/4514603420906/",
    ),
    # Reviewed exact 180g x 3 meals x 8 sets in actual JAN probe 46759400471.
    # https://item.rakuten.co.jp/rakuten24/4562403554567/
    # https://store.shopping.yahoo.co.jp/soukai/4562403554567.html
    "iris-low-temperature-180g-24": (
        "pack-rice",
        ("アイリス 低温製法米のおいしいごはん 180g×24食", "3食×8セット", 24,
         "1食", "per_serving", "rakuten24:11284050", "soukai_4562403554567"),
        "https://item.rakuten.co.jp/rakuten24/4562403554567/",
    ),
    # Exact retail destinations reviewed against JAN and 12L case quantities.
    # Suntory shares this JAN across water sources; the display discloses this.
    "suntory-natural-water-2l-6": (
        "mineral-water",
        ("サントリー 天然水 2L×6本（採水地指定なし）", "6本・12Lセット", 12,
         "1L", "per_liter", "rakutensokuhaimart:10020882", "shimiz_882953"),
        "https://item.rakuten.co.jp/rakutensokuhaimart/4901777062702/",
    ),
    "iris-natural-water-label-free-500ml-24": (
        "mineral-water",
        ("アイリス 富士山の天然水 ラベルレス 500ml×24本", "24本・12Lセット", 12,
         "1L", "per_liter", "rakutensokuhaimart:10018617", "sundrugec_4562403563002"),
        "https://item.rakuten.co.jp/rakutensokuhaimart/4562403563002/",
    ),
}
# These are alternate reviewed offers for the same physical case, not new
# product groups. Both are evaluated using the original single JAN response.
ADDITIONAL_ALTERNATIVES = {
    "wilkinson-label-free-500ml-24": ("wilkinson-label-free-500ml-24-caramel",),
}
# Independently reviewed exact case JAN and variant patterns, not guessed from title.
ADDITIONAL_COLLECTION_SPECS = {
    "wilkinson-label-free-500ml-24": (
        "4514603420906", r"ウィルキンソン|wilkinson", r"タンサン", r"ラベルレス",
        r"レモン|グレープ|ライム|オレンジ|フレーバー|トニック|ジンジャー|梅|アップル|ピーチ|ゆず|選べる|選択|アソート|詰め合わせ|訳あり|賞味期限間近|定期|初回|予約|会員限定|配送不可",
        (None, None, 500, 12000, 24),
    ),
    "iris-low-temperature-180g-24": (
        "4562403554567", r"低温製法米", r"おいしいごはん",
        r"パック(?:ご飯|ごはん)|パック米|パックライス",
        r"玄米|もち麦|雑穀|大盛り|小盛り|糖質オフ|選べる|選択|アソート|詰め合わせ|訳あり|賞味期限間近|定期|初回|予約|会員限定|配送不可",
        (180, 4320, None, None, 24),
    ),
    "suntory-natural-water-2l-6": (
        "4901777062702", r"サントリー|suntory", r"天然水", r"天然水",
        r"南アルプス|北アルプス|奥大山|阿蘇|ラベルレス|炭酸|フレーバー|選べる|選択|アソート|詰め合わせ|訳あり|定期|初回|予約|会員限定|配送不可",
        (None, None, 2000, 12000, 6),
    ),
    "iris-natural-water-label-free-500ml-24": (
        "4562403563002", r"アイリス|iris", r"富士山の天然水", r"ラベルレス",
        r"炭酸|フレーバー|選べる|選択|アソート|詰め合わせ|訳あり|定期|初回|予約|会員限定|配送不可",
        (None, None, 500, 12000, 24),
    ),
}
ADDITIONAL_QUERY_LIMIT = 4


def collect_additional_pair(listing_key, rows, checked_at, app_id="", affiliate_id="", *, approved=False, request=fetch, now=None):
    """Collect one independently reviewed case, price-only; never add to rankings."""
    if approved is not True or not app_id or not affiliate_id:
        return None
    try:
        from yahoo_pack_rice_probe import normalize, discovery_signature
        from build_site import parse_quantity
        from product_quality import category_rejection, quantity_conflict
        from new_food import RULES, rejection as new_rejection
        category, spec, rtarget = ADDITIONAL_PAIR_SPECS[listing_key]
        jan, brand, variant, label, excluded, quantity = ADDITIONAL_COLLECTION_SPECS[listing_key]
        prefix, sid, pid = affiliate_config(affiliate_id)
        if sid != FOOD_SITE_ID:
            return None
        now = now or datetime.now(timezone.utc)
        stamp = datetime.fromisoformat(checked_at)
        if stamp.tzinfo is None or not timedelta(hours=-1) <= now-stamp <= timedelta(hours=48):
            return None
        def identity(title):
            name = normalize(title)
            if (not all(re.search(p, name) for p in (brand, variant, label))
                    or re.search(excluded, name)):
                return False
            # This reviewed Suntory listing uses "2L／6本" as a case
            # separator. Normalize only the exact volume/count expression;
            # leave other quantities and selection wording to the strict parser.
            if listing_key == "suntory-natural-water-2l-6":
                title = re.sub(r"(?<![\d.])2\s*[LlＬｌ]\s*[/／]\s*6\s*本", "2L×6本", title, count=1)
            q = parse_quantity(title, category)
            # The reviewed case JAN is for 3 meals x 8 retail packs, not
            # just any 24-meal bundle. Require the explicit inner/outer chain.
            if listing_key == "iris-low-temperature-180g-24":
                if not re.search(r"(?<!\d)3\s*食(?:入り|入)?\s*[×x*]\s*8\s*セット", name):
                    return False
                if not re.search(r"1\s*食\s*180\s*g", name):
                    return False
                if re.search(r"(?<!\d)(?:[2-9]|\d{2,})\s*(?:ケース|箱)", name):
                    return False
                # The generic parser uses the explicit 180g 24-meal text.
                # Validate the separately stated 3x8 chain before removing
                # exactly that redundant expression from the conflict check.
                title = re.sub(r"(?<!\d)3\s*食(?:入り|入)?\s*[×x*]\s*8\s*セット", "", title, count=1)
                q = parse_quantity(title, category)
            rejected = new_rejection(category, title) if category in RULES else category_rejection(category, title)
            return (not rejected and q
                    and discovery_signature(q) == quantity
                    and not quantity_conflict(title, category, q))
        candidates = []
        for row in rows:
            if row.get("id") != spec[5]:
                continue
            link = safe_url(row.get("url"))
            if (not link or link.scheme != "https" or link.hostname != "hb.afl.rakuten.co.jp"
                    or parse_qs(link.query).get("pc") != [rtarget]
                    or type(row.get("price")) is not int or row["price"] <= 0
                    or not identity(row.get("raw_name") or row.get("name"))
                    or discovery_signature(row.get("quantity")) != quantity):
                continue
            candidates.append(row)
        if len(candidates) != 1:
            print("ADDITIONAL_PAIR_DIAGNOSTIC", listing_key, "RAKUTEN_MATCH_COUNT", len(candidates))
            return None
        hits = request(jan, app_id, affiliate_prefix=prefix)
        if not isinstance(hits, list) or any(not isinstance(h, dict) for h in hits):
            return None
        valid = []
        row = candidates[0]
        for key in (listing_key, *ADDITIONAL_ALTERNATIVES.get(listing_key, ())):
            entry = ADDITIONAL_PAIR_SPECS.get(key)
            if not entry or entry[0] != category or entry[1][5] != spec[5] or entry[2] != rtarget:
                continue
            matches = [h for h in hits if h.get("code") == entry[1][6]]
            if len(matches) != 1:
                print("ADDITIONAL_PAIR_DIAGNOSTIC", key, "YAHOO_CODE_COUNT", len(matches))
                continue
            h = matches[0]
            shipping = h.get("shipping")
            terms = " ".join(normalize(h.get(k)) for k in ("name", "headLine", "description"))
            # Explicit fees are allowed only because the additional card never
            # claims a shipping-inclusive price. Exclude unavailable destinations,
            # conditional purchases and any title/quantity/identity conflict.
            if (h.get("janCode") != jan or not identity(h.get("name"))
                    or re.search(r"配送不可|発送不可|配送対象外|お届け不可|定期購入|初回限定|会員限定", terms)
                    or not affiliate_target(h, app_id, sid, pid)
                    or h.get("inStock") is not True or h.get("condition") != "new"
                    or type(h.get("price")) is not int or h["price"] <= 0
                    or not isinstance(h.get("priceLabel"), dict) or h["priceLabel"].get("taxable") is not True
                    or not isinstance(shipping, dict) or type(shipping.get("code")) is not int
                    or shipping["code"] not in (1, 2)):
                print("ADDITIONAL_PAIR_DIAGNOSTIC", listing_key, "YAHOO_OFFER_REJECTED")
                continue
            pair = VerifiedPair(row["price"], h["price"], row["url"],
                                urlunsplit(urlsplit(h["url"])._replace(scheme="https")),
                                checked_at, now.isoformat(), category, key)
            if render_pair(pair, now):
                valid.append(pair)
        # Lowest verified *listed price* among the reviewed options only.
        # Never claim a checkout total or site-wide cheapest store.
        return min(valid, key=lambda p: (p.yahoo_price, p.listing_key)) if valid else None
    except Exception:
        print("ADDITIONAL_PAIR_DIAGNOSTIC", listing_key, "UNAVAILABLE")
        return None



def pair_display_spec(category, listing_key=""):
    if not listing_key:
        return PAIR_SPECS.get(category)
    if not isinstance(listing_key, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", listing_key):
        return None
    entry = ADDITIONAL_PAIR_SPECS.get(listing_key)
    return entry[1] if entry and entry[0] == category else None


def collect_pair(rows, checked_at, app_id="", affiliate_id="", *, approved=False, request=fetch, now=None):
    """Only approved, live, verified food-site credentials can produce a pair."""
    if approved is not True or not app_id or not affiliate_id:
        return None
    try:
        prefix, sid, pid = affiliate_config(affiliate_id)
        if sid != FOOD_SITE_ID:
            return None
        product = PRODUCTS[1]
        hits = request(product[1], app_id, affiliate_prefix=prefix)
        if not isinstance(hits, list) or any(not isinstance(h, dict) for h in hits):
            return None
        matched = []
        for hit in hits:
            target = affiliate_target(hit, app_id, sid, pid)
            if target and exact_sato_yahoo([dict(hit, url=target)], product):
                matched.append((dict(hit, url=target), hit["url"]))
        if len(matched) != 1:
            return None
        preview = price_pair_preview(rows, [matched[0][0]], product, checked_at, now)
        if preview["status"] != "API_PRICE_PREVIEW_ONLY":
            return None
        r = [row for row in rows if exact_sato_rakuten([row], product)]
        if len(r) != 1:
            return None
        return VerifiedPair(r[0]["price"], matched[0][0]["price"], r[0]["url"],
                            urlunsplit(urlsplit(matched[0][1])._replace(scheme="https")),
                            preview["rakuten_checked_at"], preview["yahoo_checked_at"])
    except Exception:
        # Optional functionality never prevents the existing catalog publication.
        return None

def collect_expansion_pair(category, rows, checked_at, app_id="", affiliate_id="", *, approved=False, request=fetch, now=None):
    """Use reviewed exact listings, current prices, food-specific ads and fail-closed gates."""
    if approved is not True or not app_id or not affiliate_id:
        return None
    try:
        spec = next(s for s in EXPANSION if s[0] == category)
        prefix, sid, pid = affiliate_config(affiliate_id)
        if sid != FOOD_SITE_ID:
            return None
        candidates = []
        for row in rows:
            link = safe_url(row.get("url"))
            if not link or link.scheme != "https" or link.hostname != "hb.afl.rakuten.co.jp":
                continue
            targets = parse_qs(link.query).get("pc", [])
            target = safe_url(targets[0]) if len(targets) == 1 else None
            q = row.get("quantity", {})
            if (row.get("id") == spec[1] and target and target.scheme == "https"
                    and target.hostname == "item.rakuten.co.jp" and target.path == spec[2]
                    and expansion_rakuten_shipping_ok(row, category)
                    and expansion_title(row.get("name"), spec)
                    and q.get(spec[8]) == spec[9] and q.get(spec[10]) == spec[11]
                    and q.get("count") == spec[12]):
                candidates.append(row)
        if len(candidates) != 1:
            print("MARKETPLACE_PAIR_DIAGNOSTIC", category, "RAKUTEN_MATCH_COUNT", len(candidates),
                  "EXACT_ID_COUNT", sum(row.get("id") == spec[1] for row in rows))
            return None
        hits = request(None, app_id, affiliate_prefix=prefix, query=spec[4])
        if not isinstance(hits, list) or any(not isinstance(h, dict) for h in hits):
            return None
        matches = [h for h in hits if h.get("code") == spec[3] and expansion_title(h.get("name"), spec)
                   and affiliate_target(h, app_id, sid, pid) and h.get("inStock") is True
                   and h.get("condition") == "new" and type(h.get("price")) is int and h["price"] > 0
                   and isinstance(h.get("priceLabel"), dict) and h["priceLabel"].get("taxable") is True]
        now = now or datetime.now(timezone.utc)
        preview = expansion_price_preview(candidates, matches, spec, checked_at, now)
        if preview["status"] != "API_PRICE_PREVIEW_ONLY":
            print("MARKETPLACE_PAIR_DIAGNOSTIC", category, preview.get("reason", "PREVIEW_REJECTED"),
                  "YAHOO_EXACT_CODE_COUNT", sum(h.get("code") == spec[3] for h in hits),
                  "YAHOO_VERIFIED_COUNT", len(matches))
            return None
        r, y = candidates[0], matches[0]
        return VerifiedPair(r["price"], y["price"], r["url"],
                            urlunsplit(urlsplit(y["url"])._replace(scheme="https")),
                            checked_at, now.isoformat(), category)
    except Exception:
        return None


def render_pair(pair, now=None):
    if not isinstance(pair, VerifiedPair):
        return ""
    now = now or datetime.now(timezone.utc)
    try:
        stamps = [datetime.fromisoformat(s) for s in (pair.rakuten_checked, pair.yahoo_checked)]
        if any(s.tzinfo is None or not timedelta(hours=-1) <= now-s <= timedelta(hours=48) for s in stamps):
            return ""
        if any(type(p) is not int or p <= 0 for p in (pair.rakuten_price, pair.yahoo_price)):
            return ""
    except (ValueError, TypeError):
        return ""
    spec = pair_display_spec(pair.category, pair.listing_key)
    if not spec:
        return ""
    product, set_label, divisor, unit, metric, rid, yid = spec
    # Independently verify each additional card's exact store destinations.
    if pair.listing_key:
        from yahoo_pack_rice_probe import product_target
        r = safe_url(pair.rakuten_url)
        y = safe_url(pair.yahoo_url)
        if (not r or r.scheme != "https" or r.hostname != "hb.afl.rakuten.co.jp"
                or not y or y.scheme != "https" or y.hostname != "ck.jp.ap.valuecommerce.com"
                or y.path != "/servlet/referral"):
            return ""
        # Additional registry specs retain the exact Rakuten product path as
        # their third entry, not just the store's internal item ID.
        entry = ADDITIONAL_PAIR_SPECS[pair.listing_key]
        rp = parse_qs(r.query).get("pc", [])
        yp = parse_qs(y.query).get("vc_url", [])
        params = parse_qs(y.query, keep_blank_values=True)
        if (len(rp) != 1 or rp[0] != entry[2] or len(yp) != 1
                or not product_target(yp[0], yid) or params.get("sid") != [FOOD_SITE_ID]
                or len(params.get("pid", [])) != 1 or not re.fullmatch(r"[0-9]+", params["pid"][0])):
            return ""
    section_id = "marketplace-comparison" + ("-" + pair.listing_key if pair.listing_key else "")
    esc = html.escape
    delta = abs(pair.rakuten_price - pair.yahoo_price)
    winner = ("楽天市場" if pair.rakuten_price < pair.yahoo_price else
              "Yahoo!ショッピング" if pair.yahoo_price < pair.rakuten_price else "")
    summary = f"{winner}の掲載価格が{delta:,}円安い" if winner else "両モールの掲載価格は同額"
    shipping_basis = "extra_or_unknown" if pair.listing_key or pair.category in {"retort-curry", "bag-noodles", "cup-noodles"} else "included_flag"
    def offer(market, name, price, url, sku, stamp):
        return (f'<div class="intent-card"><strong>{name}</strong>'
                f'<p><strong>{price:,}円</strong>（{set_label}）</p>'
                f'<p>{unit} {price/divisor:,.2f}円</p>'
                f'<p class="fine">確認時刻：{esc(datetime.fromisoformat(stamp).astimezone(ZoneInfo("Asia/Tokyo")).strftime("%Y-%m-%d %H:%M"))} JST</p>'
                f'<a class="finder-go" href="{esc(url, quote=True)}" target="_blank" rel="nofollow sponsored noopener" '
                f'data-affiliate="{market}" data-position="marketplace_comparison" data-category="{pair.category}" '
                f'data-product-id="{esc(sku, quote=True)}" data-pair-key="{esc(pair.listing_key, quote=True)}" data-product-name="{esc(product, quote=True)}" '
                f'data-metric="{metric}" data-unit-price="{price/divisor:.2f}" data-shipping="{shipping_basis}">販売店で確認 →</a></div>')
    expiry = (min(stamps)+timedelta(hours=48)).isoformat()
    regional_note = ("<p class=\"fine\">楽天の店舗配送案内では離島・一部地域に追加送料が発生する場合があります。以下は商品掲載価格の比較であり、配送先別の送料込み総額ではありません。</p>" if pair.category == "oatmeal" else "")
    heading = "同じ商品を楽天・Yahoo!で商品価格比較（送料要確認）" if pair.category in {"retort-curry", "bag-noodles", "cup-noodles"} else "同じ商品を楽天・Yahoo!で比較"
    if pair.category == "retort-curry":
        regional_note = '<p class="fine"><strong>送料要確認・商品価格のみの比較</strong>。楽天の店舗案内には購入金額と地域による送料条件があります。Yahoo!も配送先によって送料が異なる場合があります。配送先別の送料込み総額や最安店は確定していません。</p><p class="fine"><a href="https://www.rakuten.co.jp/kurashikenkou/info.html" rel="noopener" target="_blank">楽天の配送案内</a>・<a href="https://store.shopping.yahoo.co.jp/takuhaibin/info.html" rel="noopener" target="_blank">Yahoo!の配送案内</a></p>'
    if pair.category == "bag-noodles":
        regional_note = '<p class="fine"><strong>送料要確認・商品価格のみの比較</strong>。店舗の送料条件と配送先別の最終支払額を販売店で確認してください。送料込み最安店は確定していません。</p><p class="fine"><a href="https://www.rakuten.co.jp/housechoice/info.html" rel="noopener" target="_blank">楽天の配送案内</a>・<a href="https://store.shopping.yahoo.co.jp/soukai/info.html" rel="noopener" target="_blank">Yahoo!の配送案内</a></p>'
    if pair.category == "cup-noodles":
        regional_note = '<p class="fine"><strong>送料要確認・商品価格のみの比較</strong>。楽天の商品ページには注文数の上限と商品リニューアル時の容量変更に関する注意書きがあります。送料・購入条件・最終支払額は販売店で確認してください。送料込み最安店は確定していません。</p><p class="fine"><a href="https://www.rakuten.co.jp/kusuriaoki-r/info.html" rel="noopener" target="_blank">楽天の配送案内</a>・<a href="https://store.shopping.yahoo.co.jp/kusuriaoki-happy/guide.html" rel="noopener" target="_blank">Yahoo!の配送案内</a></p>'
    if pair.category == "rice":
        regional_note = '<p class="fine"><strong>同一ブランド・同一規格の比較</strong>。メーカー直営店の同一商品番号を照合しています。ブレンド内容により産地・年産が変わる場合があります。配送先別の送料込み総額は未確定です。</p>'
    if pair.listing_key:
        regional_note = '<p class="fine">同一規格の商品掲載価格を比較します。配送先別の送料込み総額は未確定です。</p>'
        heading = "同じ商品を楽天・Yahoo!で商品価格比較（送料要確認）"
        if pair.listing_key == "suntory-natural-water-2l-6":
            heading = "同一ブランド・同一規格の商品価格比較（送料要確認）"
            regional_note = '<p class="fine">同一JAN・容量・本数の比較です。採水地によって硬度等が異なり、届く採水地は確定していません。送料込み総額は未確定です。</p>'
    basis_note = "税込商品価格のみ。送料は未確定です。" if shipping_basis == "extra_or_unknown" else "税込掲載価格・送料無料フラグで比較。"
    return (f'<section class="section explain" id="{section_id}" data-marketplace-pair data-price-expiry="{esc(expiry)}">'
            f'<h2>{heading}</h2><p>{esc(product)}</p>'
            f'<p><strong>{summary}</strong></p>'+regional_note+'<div class="intent-grid">'
            + offer("rakuten", "楽天市場", pair.rakuten_price, pair.rakuten_url, rid, pair.rakuten_checked)
            + offer("yahoo", "Yahoo!ショッピング", pair.yahoo_price, pair.yahoo_url, yid, pair.yahoo_checked)
            + f'</div><p class="fine">{basis_note}配送先別の追加送料、在庫、ポイント・クーポン、最終支払額は販売店で確認してください。広告リンクを含みます。</p></section>')



def render_category_pairs(category, pairs, now=None):
    """Keep primary anchors stable; independently reject expired or unregistered cards."""
    if not isinstance(pairs, (list, tuple)):
        pairs = [pairs]
    seen = set()
    seen_offers = set()
    result = []
    for pair in sorted((p for p in pairs if isinstance(p, VerifiedPair) and p.category == category),
                       key=lambda p: (bool(p.listing_key), str(p.listing_key))):
        spec = pair_display_spec(category, pair.listing_key)
        if not spec or pair.listing_key in seen or any(sku in seen_offers for sku in spec[5:7]):
            continue
        markup = render_pair(pair, now)
        if markup:
            seen.add(pair.listing_key)
            seen_offers.update(spec[5:7])
            result.append(markup)
    return "".join(result)
