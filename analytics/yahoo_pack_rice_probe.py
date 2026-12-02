"""Read-only candidate discovery. No publication, affiliate redirects or price claims."""
import json
import os
import re
import time
import unicodedata
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit, parse_qs, unquote, urlunsplit
from urllib.request import HTTPRedirectHandler, build_opener

VC_HOST = "ck.jp.ap.valuecommerce.com"

class YahooUnavailable(Exception):
    pass

API = "https://shopping.yahooapis.jp/ShoppingWebService/V3/itemSearch"
# JAN is a search seed, not a claim that each Rakuten listing carries that JAN.
# Ito-Yokado: https://iyec.itoyokado.co.jp/shop/g/g4562403572691/
# Matsukiyo: https://www.matsukiyococokara-online.com/store/catalog/product/view/id/4973360566850
PRODUCTS = (
    ("iris-180g-24", "4562403572691", 180, 24,
     r"アイリス", r"低温製法米", r"180\s*g\s*(?:[×x*]\s*|\(?\s*1\s*ケース\s*)24\s*(?:食|パック|個|p)(?!\d)"),
    ("sato-ginshari-200g-80", "4973360566850", 200, 80,
     r"サトウ", r"銀シャリ", r"200\s*g\s*[×x*]\s*5\s*(?:食|個)?\s*\)?\s*[×x*]\s*16\s*(?:袋|パック|個)"),
)
EXCLUDE = r"訳あり|賞味期限間近|お試し|詰め合わせ|選べる|玄米|もち麦|雑穀|定期購入|ふるさと納税|大盛り|小盛り|糖質オフ"

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def normalize(name):
    return unicodedata.normalize("NFKC", name).lower() if isinstance(name, str) else ""

def title_candidate(name, product):
    name = normalize(name)
    return bool(not re.search(EXCLUDE, name) and all(re.search(pattern, name) for pattern in product[4:]))

def rakuten_candidates(rows, product):
    return sum(title_candidate(row.get("name"), product)
               and row.get("shipping_status") == "included"
               and row.get("quantity", {}).get("unit_weight_g") == product[2]
               and row.get("quantity", {}).get("count") == product[3]
               for row in rows)

# Independently checked merchant listing paths, not generic title similarity.
# https://www.satosyokuhin.co.jp/products/products_rice_163.html
# https://store.shopping.yahoo.co.jp/likaman/950871-16.html
SATO_RAKUTEN_ID = "likaman:10040020"
SATO_RAKUTEN_PATH = "/likaman/950871-16/"
SATO_YAHOO_CODE = "likaman_950871-16"

def exact_sato_rakuten(rows, product):
    for row in rows:
        if row.get("id") != SATO_RAKUTEN_ID or not rakuten_candidates([row], product):
            continue
        try:
            url = urlsplit(row["url"])
            targets = parse_qs(url.query).get("pc", [])
            if url.scheme != "https" or url.hostname != "hb.afl.rakuten.co.jp" or len(targets) != 1:
                continue
            target = urlsplit(targets[0])
            q = row["quantity"]
            if (target.scheme == "https" and target.netloc == "item.rakuten.co.jp"
                    and target.path == SATO_RAKUTEN_PATH
                    and q.get("component_counts") == [5, 16]
                    and q.get("total_weight_g") == 16000
                    and row.get("postage_included") is True
                    and type(row.get("price")) is int and row["price"] > 0):
                return True
        except (KeyError, TypeError, ValueError):
            continue
    return False

def exact_sato_yahoo(hits, product):
    # Match the verified merchant SKU and product URL without visiting it.
    for hit in hits:
        if (hit.get("code") != SATO_YAHOO_CODE or hit.get("janCode") != product[1]
                or hit.get("inStock") is not True or not title_candidate(hit.get("name"), product)
                or not isinstance(hit.get("shipping"), dict) or hit["shipping"].get("code") != 2
                or type(hit.get("price")) is not int or hit["price"] <= 0):
            continue
        try:
            target = urlsplit(hit["url"])
            if (target.scheme == "https" and target.netloc == "store.shopping.yahoo.co.jp"
                    and target.path == "/likaman/950871-16.html"):
                return True
        except (KeyError, TypeError, ValueError):
            continue
    return False

SHIPPING_CONDITIONS = re.compile(
    r"条件付き送料無料|送料無料ライン|送料別(?:途)?|送料有料|配送不可|"
    r"(?:送料無料|送料込み).{0,32}?(?:遠方|遠隔地|一部地域|一部離島|配送対象外地域)(?:を|は|が)?\s*(?:除く|除外|対象外)|"
    r"(?:遠方|遠隔地)(?:を|は|が)?\s*(?:別途(?:送料)?|追加送料|送料別)|"
    r"(?:北海道|沖縄|離島|一部地域).{0,24}(?:送料|別途|対象外|除く|追加料金|追加費用|加算|配送できません)|"
    r"(?:送料|配送|発送).{0,24}(?:北海道|沖縄|離島|一部地域)|"
    r"[\d,.]+円(?:\(税込\))?(?:以上|から).{0,20}(?:送料無料|送料0円)|"
    r"(?:送料無料|送料0円).{0,20}[\d,.]+円(?:\(税込\))?(?:以上|から)"
)

def price_pair_preview(rows, hits, product, checked_at, now=None):
    """Internal diagnostic only. Never equate shipping flags with final checkout."""
    now = now or datetime.now(timezone.utc)
    result = {"status": "NOT_COMPARABLE", "reason": "IDENTITY_OR_PRICE_UNVERIFIED"}
    try:
        stamp = datetime.fromisoformat(checked_at)
        if stamp.tzinfo is None or not timedelta(hours=-1) <= now - stamp <= timedelta(hours=48):
            return dict(result, reason="STALE_OR_INVALID_RAKUTEN_TIMESTAMP")
    except (TypeError, ValueError):
        return dict(result, reason="STALE_OR_INVALID_RAKUTEN_TIMESTAMP")
    r = [row for row in rows if exact_sato_rakuten([row], product)]
    y = [hit for hit in hits if exact_sato_yahoo([hit], product)]
    if len(r) != 1 or len(y) != 1:
        return result
    r, y = r[0], y[0]
    label = y.get("priceLabel")
    if y.get("condition") != "new" or not isinstance(label, dict) or label.get("taxable") is not True:
        return dict(result, reason="NEW_OR_TAX_INCLUSIVE_UNVERIFIED")
    terms = " ".join(normalize(y.get(k)) for k in ("name", "headLine", "description", "shipping"))
    # Include explicit shipping-label name; don't rely on the numeric code alone.
    terms += " " + normalize(y["shipping"].get("name"))
    terms += " " + normalize(r.get("raw_name")) + " " + normalize(r.get("name"))
    if SHIPPING_CONDITIONS.search(terms):
        return dict(result, reason="SHIPPING_CONDITIONS_REQUIRE_REVIEW")
    return {"status": "API_PRICE_PREVIEW_ONLY", "rakuten_listed_price_yen": r["price"],
            "yahoo_listed_price_yen": y["price"],
            "listed_price_difference_yen": abs(r["price"] - y["price"]),
            "rakuten_checked_at": checked_at, "yahoo_checked_at": now.isoformat(),
            "pack_count": product[3], "unit_weight_g": product[2],
            "rakuten_per_serving_yen": round(r["price"] / product[3], 2),
            "yahoo_per_serving_yen": round(y["price"] / product[3], 2),
            "checkout_total_verified": False, "publish_allowed": False}

def summarize(hits, product):
    if not isinstance(hits, list) or any(not isinstance(hit, dict) for hit in hits):
        raise ValueError("response schema")
    unique = {}
    for hit in hits:
        code = hit.get("code")
        if isinstance(code, str) and code:
            unique.setdefault(code, hit)
    jan = [h for h in unique.values() if h.get("janCode") == product[1]]
    title = [h for h in jan if title_candidate(h.get("name"), product)
             and h.get("inStock") is True]
    free = [h for h in title if isinstance(h.get("shipping"), dict)
            and h["shipping"].get("code") == 2]
    return {"api_hits": len(unique), "jan_hits": len(jan),
            "title_quantity_candidates": len(title), "free_shipping_flag_candidates": len(free)}

def safe_url(value):
    if not isinstance(value, str) or re.search(r'[\x00-\x20\x7f<>"\\]', value):
        return None
    try:
        url = urlsplit(value)
        if url.netloc != url.hostname or url.fragment:
            return None
    except ValueError:
        return None
    return url


def affiliate_config(value):
    """Accept the extracted referral URL or the URL-encoded form in the docs."""
    raw = unquote(value.strip())
    url = safe_url(raw)
    params = parse_qs(url.query, keep_blank_values=True) if url else {}
    if (not url or url.scheme not in ("http", "https") or url.hostname != VC_HOST
            or url.path != "/servlet/referral" or set(params) - {"sid", "pid", "vc_url"}
            or not all(len(params.get(k, [])) == 1 and re.fullmatch(r"[0-9]+", params[k][0])
                       for k in ("sid", "pid"))
            or params.get("vc_url", [""]) != [""]):
        raise YahooUnavailable("affiliate_config_format")
    query = urlencode({"sid": params["sid"][0], "pid": params["pid"][0], "vc_url": ""})
    return urlunsplit(url._replace(query=query)), params["sid"][0], params["pid"][0]


def product_target(value, code):
    url = safe_url(value)
    if not url or url.scheme != "https" or not isinstance(code, str):
        return False
    if url.hostname == "store.shopping.yahoo.co.jp":
        match = re.fullmatch(r"/([\w-]+)/([\w.-]+)\.html", url.path, re.ASCII)
        return bool(match and f"{match[1]}_{match[2]}" == code)
    if url.hostname == "lohaco.yahoo.co.jp":
        match = re.fullmatch(r"/store/h-lohaco/item/([\w-]+)/?", url.path, re.ASCII | re.I)
        return bool(match and code.lower() in {f"{store}_{match[1].lower()}"
                                              for store in ("h-lohaco", "rd-lohaco")})
    return False


def affiliate_target(hit, app_id, sid, pid):
    """Validate the returned ad URL without opening or logging it."""
    value = hit.get("url")
    url = safe_url(value)
    if (not url or url.scheme not in ("https", "http") or url.hostname != VC_HOST
            or url.path != "/servlet/referral"):
        return None
    params = parse_qs(url.query, keep_blank_values=True)
    targets = params.get("vc_url", [])
    if (params.get("sid") != [sid] or params.get("pid") != [pid]
            or len(targets) != 1 or not product_target(targets[0], hit.get("code"))
            or app_id in unquote(value)):
        return None
    return targets[0]

def affiliate_probe(app_id, affiliate_id, request=None):
    """Read-only food-specific ad URL validation. Never output URL or ID."""
    if not affiliate_id:
        return {"status": "NOT_CONFIGURED", "publish_allowed": False}
    if not app_id:
        return {"status": "NOT_CONFIGURED", "publish_allowed": False}
    try:
        prefix, sid, pid = affiliate_config(affiliate_id)
        product = PRODUCTS[1]
        hits = (request or fetch)(product[1], app_id, affiliate_prefix=prefix)
        if not isinstance(hits, list) or any(not isinstance(h, dict) for h in hits):
            raise YahooUnavailable("response_schema")
        verified = 0
        for hit in hits:
            if hit.get("code") != SATO_YAHOO_CODE:
                continue
            target = affiliate_target(hit, app_id, sid, pid)
            if target and exact_sato_yahoo([dict(hit, url=target)], product):
                verified += 1
        return {"status": "VERIFIED" if verified == 1 else "NOT_VERIFIED",
                "verified_food_ad_links": verified, "publish_allowed": False}
    except YahooUnavailable:
        return {"status": "NOT_VERIFIED", "reason": "CONFIG_OR_SCHEMA_INVALID", "publish_allowed": False}
    except Exception:
        return {"status": "UNAVAILABLE", "reason": "REQUEST_FAILED", "publish_allowed": False}

def fetch(jan, key, affiliate_prefix=None, query=None):
    params = {"appid": key, "in_stock": "true", "condition": "new", "results": 50}
    params.update({"jan_code": jan} if jan else {"query": query})
    if affiliate_prefix:
        params.update(affiliate_type="vc", affiliate_id=affiliate_prefix)
    query = urlencode(params)
    with build_opener(NoRedirect()).open(API + "?" + query, timeout=20) as response:
        return json.loads(response.read(3_000_000))["hits"]

def report(catalog, key, request=fetch):
    result = {"scope": "food-cost-jp/pack-rice", "status": "OK",
              "note": "Read-only identity diagnostics; no checkout totals or affiliate links published. Merchant SKU evidence is not final shipping or ad approval.",
              "products": {}}
    if not key:
        result["status"] = "NOT_CONFIGURED"
        return result
    rows = catalog["categories"]["pack-rice"]["included"]
    for index, product in enumerate(PRODUCTS):
        if index:
            time.sleep(2.5)
        try:
            hits = request(product[1], key)
            counts = summarize(hits, product)
            counts["rakuten_title_quantity_candidates"] = rakuten_candidates(rows, product)
            if product[0] == "sato-ginshari-200g-80":
                counts["verified_rakuten_merchant_sku"] = exact_sato_rakuten(rows, product)
                counts["verified_yahoo_merchant_sku"] = exact_sato_yahoo(hits, product)
                counts["both_merchant_skus_verified"] = counts["verified_rakuten_merchant_sku"] and counts["verified_yahoo_merchant_sku"]
                counts["price_preview"] = price_pair_preview(rows, hits, product, catalog.get("generated_at"))
            result["products"][product[0]] = counts
        except HTTPError as exc:
            result["products"][product[0]] = {"status": "UNAVAILABLE", "reason": "HTTP_" + str(exc.code)}
            result["status"] = "PARTIAL_OR_UNAVAILABLE"
        except Exception:
            result["products"][product[0]] = {"status": "UNAVAILABLE", "reason": "READ_OR_SCHEMA_FAILED"}
            result["status"] = "PARTIAL_OR_UNAVAILABLE"
    return result

# Merchant listing evidence: same named product and package, not yet a JAN match.
# Yahoo: https://store.shopping.yahoo.co.jp/likaman/927807-24.html
# Yahoo: https://store.shopping.yahoo.co.jp/cocodecow/y388eb.html
EXPANSION = (
    ("pasta", "likaman:10033183", "/likaman/927807-24/", "likaman_927807-24",
     "ディチェコ No.12 500g 24袋", r"ディ[・ ]?チェコ", r"no\.?\s*12(?!\d)",
     r"500\s*g\s*[×x*]?\s*24\s*(?:袋|個)", "unit_weight_g", 500, "total_weight_g", 12000, 24),
    ("mineral-water", "cocodecow:10778153", "/cocodecow/r820gf/", "cocodecow_y388eb",
     "ハルナウォーター 安曇野の自然が育んだ天然水 2L 12本", r"ハルナウォーター", r"安曇野の自然が育んだ天然水",
     r"2\s*l\s*[×x*]?\s*12\s*本", "unit_volume_ml", 2000, "total_volume_ml", 24000, 12),
    # Both retailer pages use the same merchant SKU and list 700g x 6.
    # https://item.rakuten.co.jp/okagesama-market/4901330748296/
    # https://store.shopping.yahoo.co.jp/okagesama-market/4901330748296.html
    ("granola", "okagesama-market:10003972", "/okagesama-market/4901330748296/", "okagesama-market_4901330748296",
     "カルビー フルグラ 700g 6袋", r"カルビー", r"フルグラ",
     r"700\s*g\s*[×x*]?\s*6\s*(?:袋|個)", "unit_weight_g", 700, "total_weight_g", 4200, 6),
    # Exact merchant SKU; catalog row and Yahoo product description agree on 24 bottles.
    # https://item.rakuten.co.jp/whisky/918488-2/
    # https://store.shopping.yahoo.co.jp/whisky/918488-2.html
    ("carbonated-water", "whisky:10006882", "/whisky/918488-2/", "whisky_918488-2",
     "918488-2", r"チェリオ", r"ラベルレス",
     r"(?<![\d.])1\s*l\s*[×x*]?\s*24\s*本", "unit_volume_ml", 1000, "total_volume_ml", 24000, 24),
    # Independently reviewed exact product pages; Rakuten's store-level
    # delivery policy still warns about possible additional fees for islands.
    # https://item.rakuten.co.jp/burgmarket/bs22770/
    # https://store.shopping.yahoo.co.jp/sasaokaya/alishan-oatmeal-03.html
    # https://www.rakuten.co.jp/burgmarket/info2.html
    ("oatmeal", "burgmarket:10000034", "/burgmarket/bs22770/", "sasaokaya_alishan-oatmeal-03",
     "アリサン オートミール 1kg 3袋", r"アリサン|alishan",
     r"(?:有機|オーガニック).*オートミール|オートミール.*(?:有機|オーガニック)",
     r"(?<![\d.])1\s*kg\s*[×x*]?\s*3\s*(?:袋|個)", "unit_weight_g", 1000, "total_weight_g", 3000, 3),
    # Reviewed both exact product pages: 7251288, JAN 4901306040768,
    # 180g x 10. Store-level postage is conditional, not a checkout total.
    # https://item.rakuten.co.jp/kurashikenkou/7251288/
    # https://store.shopping.yahoo.co.jp/takuhaibin/7251288.html
    ("retort-curry", "kurashikenkou:10214315", "/kurashikenkou/7251288/", "takuhaibin_7251288",
     "7251288", r"カゴメ|kagome", r"大豆ミートのキーマカレー|キーマカレー.*大豆ミート",
     r"180\s*g\s*[×x*]?\s*10\s*(?:袋|個)", "unit_weight_g", 180, "total_weight_g", 1800, 10),
    # Reviewed public listings, 5 servings x 6 packs, not checkout totals.
    # https://item.rakuten.co.jp/housechoice/compass1741314029/
    # https://store.shopping.yahoo.co.jp/soukai/617082.html
    ("bag-noodles", "housechoice:10000613", "/housechoice/compass1741314029/", "soukai_617082",
     "日清 チキンラーメン 5食 6セット", r"日清|nissin", r"チキンラーメン",
     r"(?<!\d)5\s*食(?:パック|入り|入)?\s*(?:\([^)]*\))?\s*[×x*]\s*6\s*(?:袋|セット)", "count", 30, "count", 30, 30),
    # Both storefronts use 60000000000169; Rakuten describes 75g x 20.
    # https://item.rakuten.co.jp/kusuriaoki-r/60000000000169/
    # https://store.shopping.yahoo.co.jp/kusuriaoki-happy/60000000000169.html
    ("cup-noodles", "kusuriaoki-r:10016845", "/kusuriaoki-r/60000000000169/", "kusuriaoki-happy_60000000000169",
     "60000000000169", r"カップヌードル", r"シーフード(?:ヌードル)?",
     r"(?<!\d)20\s*(?:個|食)(?:入り|入)?", "count", 20, "count", 20, 20),
    # Manufacturer-operated stores use identical product code and fixed 4.5kg x 2.
    # Rice blend composition, production year and region may vary between lots.
    # https://item.rakuten.co.jp/toyorice/1000370900/
    # https://store.shopping.yahoo.co.jp/toyorice/1000370900.html
    # https://www.toyorice.jp/c/item/1000370900
    ("rice", "toyorice:10000262", "/toyorice/1000370900/", "toyorice_1000370900",
     "金芽米 ハイセレクト 9kg", r"金芽米", r"ハイセレクト",
     r"(?<![\d.])4\.5\s*kg\s*[×x*]\s*2\s*袋", "unit_weight_g", 4500, "total_weight_g", 9000, 2),
)

def expansion_title(name, spec):
    n = normalize(name)
    exclusion_title = n
    # This manufacturer-reviewed rice SKU uses these marketing phrases.
    # Keep the exclusion for every other product and all unqualified brown rice.
    if spec[0] == "rice" and spec[1] == "toyorice:10000262":
        exclusion_title = n.replace("糖質オフ", "")
        # The exact live Rakuten title describes the raw ingredient after
        # explicitly describing the processed white rice. Only consume that
        # known marketing suffix in the presence of both white-rice markers.
        if "無洗米" in n and "玄米の栄養を残した白米" in n:
            exclusion_title = re.sub(r"玄米の栄養を残した白米\s*きんめまい\s*(?:ブレンド米\s*亜糊粉層\s*\(あこふんそう\)\s*)?国産玄米", "", exclusion_title)
        exclusion_title = exclusion_title.replace("玄米の栄養を残した白米", "").replace("玄米の栄養を残したごはん", "")
    return bool(n and not re.search(EXCLUDE + r"|選択|セット内容変更|予約|配送不可", exclusion_title)
                and all(re.search(p, n) for p in spec[5:8]))

# Independently reviewed exact retailer listing paths. The water JAN is a
# Yahoo-side identifier corroborated by another retailer; Rakuten JAN is not asserted.
# https://item.rakuten.co.jp/likaman/927807-24/
# https://store.shopping.yahoo.co.jp/likaman/927807-24.html
# https://item.rakuten.co.jp/cocodecow/r820gf/
# https://store.shopping.yahoo.co.jp/cocodecow/y388eb.html
# https://shimojima.live/shop/g/g2501600064181/
EXPANSION_YAHOO_JAN = {"mineral-water": "4510892001338", "granola": "4901330748296", "carbonated-water": "4902179119247", "oatmeal": "4532416700022", "retort-curry": "4901306040768", "bag-noodles": "4902105051108", "cup-noodles": "49698633"}

def carbonated_case_quantity(name, description):
    """Only reconcile the reviewed 1L x 24 bottle, two-case listing.
    No generic parser relaxation: require independently stated content quantity.
    """
    title = normalize(name)
    desc = normalize(description)
    if not re.search(r"(?<![\d.])1\s*l\s*[×x*]?\s*24\s*本", title):
        return False
    if not re.search(r"強炭酸", title) or re.search(r"レモン|フレーバー|味付き|訳あり|アウトレット|予約", title):
        return False
    # Explicit 12 bottles x 2 cases is a decomposition of the 24 total.
    remainder = re.sub(r"(?<!\d)12\s*本\s*[×x*]\s*2\s*(?:ケース|箱)", "", title)
    if re.search(r"24\s*本\s*[×x*]\s*\d+", remainder):
        return False
    if any(int(n) != 24 for n in re.findall(r"(?<!\d)(\d+)\s*本(?!あたり|当たり|当り)", remainder)
           if int(n) != 1):
        return False
    if any(int(n) != 2 for n in re.findall(r"(?<!\d)(\d+)\s*(?:ケース|箱)", remainder)):
        return False
    # Reject different bottle volumes; ignore dissolved mineral concentrations mg/L.
    for value, unit in re.findall(r"(?<![\d.a-z/])(\d+(?:\.\d+)?)\s*(ml|l|リットル)(?![a-z])", title.replace(",", "")):
        if float(value) * (1 if unit == "ml" else 1000) != 1000:
            return False
    amounts = re.findall(r"内容量\s*[:：]?\s*(\d+(?:\.\d+)?)\s*(ml|l)\s*[×x*]\s*(\d+)\s*本", desc)
    return bool(amounts and all(float(v) * (1 if u == "ml" else 1000) == 1000 and int(n) == 24
                                for v, u, n in amounts))


def expansion_rakuten_shipping_ok(row, category):
    """Only the reviewed curry listing may use the separate price-only path."""
    if row.get("shipping_status") == "included" and row.get("postage_included") is True:
        return True
    return ({"retort-curry": "kurashikenkou:10214315", "bag-noodles": "housechoice:10000613", "cup-noodles": "kusuriaoki-r:10016845"}.get(category) == row.get("id") and category in {"retort-curry", "bag-noodles", "cup-noodles"}
            and row.get("shipping_status") == "extra_or_unknown"
            and row.get("postage_included") is False)


def expansion_price_preview(candidates, matches, spec, checked_at, now=None):
    """Require unique listings, fresh prices and explicit shipping safety; never publish."""
    now = now or datetime.now(timezone.utc)
    result = {"status": "NOT_COMPARABLE", "publish_allowed": False}
    try:
        stamp = datetime.fromisoformat(checked_at)
        if stamp.tzinfo is None or not timedelta(hours=-1) <= now-stamp <= timedelta(hours=48):
            return dict(result, reason="STALE_OR_INVALID_RAKUTEN_TIMESTAMP")
    except (TypeError, ValueError):
        return dict(result, reason="STALE_OR_INVALID_RAKUTEN_TIMESTAMP")
    if len(candidates) != 1 or len(matches) != 1:
        return dict(result, reason="AMBIGUOUS_OR_MISSING_LISTING")
    r, y = candidates[0], matches[0]
    expected = EXPANSION_YAHOO_JAN.get(spec[0])
    if expected and y.get("janCode") != expected:
        return dict(result, reason="YAHOO_JAN_UNVERIFIED")
    link = safe_url(r.get("url"))
    if (not link or link.scheme != "https" or link.hostname != "hb.afl.rakuten.co.jp"
            or type(r.get("price")) is not int or r["price"] <= 0):
        return dict(result, reason="RAKUTEN_PRICE_OR_LINK_UNVERIFIED")
    shipping = y.get("shipping")
    terms = " ".join(normalize(y.get(k)) for k in ("name", "headLine", "description"))
    terms += " " + normalize(r.get("name")) + " " + normalize(r.get("raw_name"))
    if (not isinstance(shipping, dict) or shipping.get("code") != 2
            or SHIPPING_CONDITIONS.search(terms + " " + normalize(shipping.get("name")))):
        return dict(result, reason="SHIPPING_CONDITIONS_REQUIRE_REVIEW")
    if spec[0] == "granola" and discovery_title(r.get("name")) != discovery_title(y.get("name")):
        return dict(result, reason="TITLE_MISMATCH")
    if spec[0] == "carbonated-water" and not carbonated_case_quantity(y.get("name"), y.get("description")):
        return dict(result, reason="CASE_QUANTITY_UNVERIFIED")
    if spec[0] == "oatmeal":
        seed = next(s for s in JAN_SEEDS if s[0] == "oatmeal")
        if any(jan_seed_quantity(offer.get("name"), seed) != (1000,3000,None,None,3)
               for offer in (r,y)):
            return dict(result, reason="OATMEAL_QUANTITY_OR_VARIANT_UNVERIFIED")
    if spec[0] == "retort-curry":
        seed = next(s for s in JAN_SEEDS if s[0] == "retort-curry")
        yahoo_seed = (*seed[:3], r"大豆ミートのキーマカレー|キーマカレー.*大豆ミート", *seed[4:])
        if (jan_seed_quantity(r.get("name"), seed) != (180,1800,None,None,10)
                or jan_seed_quantity(y.get("name"), yahoo_seed) != (180,1800,None,None,10)):
            return dict(result, reason="CURRY_QUANTITY_OR_VARIANT_UNVERIFIED")
    if spec[0] == "bag-noodles":
        seed = next(s for s in JAN_SEEDS if s[1] == "4902105051108")
        if any(not expansion_title(offer.get("name"), spec)
               or jan_seed_quantity(offer.get("name"), seed) != (None,None,None,None,30)
               for offer in (r,y)):
            return dict(result, reason="CHICKEN_NOODLE_QUANTITY_OR_VARIANT_UNVERIFIED")
        if any(float(g) != 85 for offer in (r,y)
               for g in re.findall(r"(?<![\d.])(\d+(?:\.\d+)?)\s*g\b",normalize(offer.get("name")))):
            return dict(result, reason="CHICKEN_NOODLE_WEIGHT_UNVERIFIED")
    if spec[0] == "cup-noodles":
        seed = next(s for s in JAN_SEEDS if s[1] == "49698633")
        if any(not expansion_title(offer.get("name"), spec)
               or jan_seed_quantity(offer.get("name"), seed) != (None,None,None,None,20)
               for offer in (r,y)):
            return dict(result, reason="SEAFOOD_QUANTITY_OR_VARIANT_UNVERIFIED")
        if any(float(g) != 75 for offer in (r,y)
               for g in re.findall(r"(?<![\d.])(\d+(?:\.\d+)?)\s*g\b",normalize(offer.get("name")))):
            return dict(result, reason="SEAFOOD_WEIGHT_UNVERIFIED")
    if spec[0] == "rice":
        import sys
        scripts_path = str(Path(__file__).resolve().parents[1] / "scripts")
        if scripts_path not in sys.path:
            sys.path.insert(0, scripts_path)
        from build_site import parse_quantity
        for offer in (r,y):
            title = normalize(offer.get("name"))
            if (not expansion_title(title, spec) or "無洗米" not in title
                    or not re.search(r"(?<!外)国産|国内産", title)
                    or re.search(r"外国産|海外産|輸入米|定期|初回|お試し|玄米のみ|ロウカット|選べる|選択", title)):
                return dict(result, reason="RICE_VARIANT_UNVERIFIED")
            q = parse_quantity(title, "rice")
            if not q or discovery_signature(q) != (4500,9000,None,None,2):
                return dict(result, reason="RICE_QUANTITY_UNVERIFIED")
        # The reviewed manufacturer blend has no fixed origin or crop year.
        # Do not silently compare listings claiming differing specific years.
        if any(re.search(r"令和\s*\d+\s*年産|20\d{2}\s*年産", normalize(offer.get("name"))) for offer in (r,y)):
            return dict(result, reason="RICE_CROP_YEAR_REVIEW_REQUIRED")
    divisor = spec[12] if spec[0] in {"retort-curry","bag-noodles","cup-noodles"} else spec[11] / (1000 if spec[0] in {"mineral-water", "carbonated-water", "rice"} else 100)
    return dict(result, status="API_PRICE_PREVIEW_ONLY",
                identity_basis="merchant_sku" if not expected else "reviewed_listing_and_yahoo_jan",
                rakuten_listed_price_yen=r["price"], yahoo_listed_price_yen=y["price"],
                unit="1食" if spec[0] in {"retort-curry","bag-noodles","cup-noodles"} else "1L" if spec[0] in {"mineral-water", "carbonated-water"} else "1kg" if spec[0] == "rice" else "100g",
                rakuten_unit_price_yen=round(r["price"]/divisor, 2),
                yahoo_unit_price_yen=round(y["price"]/divisor, 2),
                checkout_total_verified=False)

def expansion_report(catalog, app_id, affiliate_id, request=fetch):
    """Report candidate counts only; no publication and no logging of links."""
    if not app_id or not affiliate_id:
        return {"status": "NOT_CONFIGURED"}
    try:
        prefix, sid, pid = affiliate_config(affiliate_id)
        if sid != "3790012":
            return {"status": "WRONG_SITE"}
    except Exception:
        return {"status": "INVALID_CONFIG"}
    out = {}
    for index, spec in enumerate(EXPANSION):
        if index:
            time.sleep(2.5)
        category, rid, path, ycode, query = spec[:5]
        try:
            payload = catalog["categories"][category]
            rows = payload["included"]
            if category == "retort-curry":
                rows = rows + payload.get("shipping_unknown", [])
            candidates = []
            for row in rows:
                q = row.get("quantity", {})
                targets = parse_qs(urlsplit(row.get("url", "")).query).get("pc", [])
                if len(targets) != 1:
                    continue
                target = urlsplit(targets[0])
                if (row.get("id") == rid and target.scheme == "https" and target.netloc == "item.rakuten.co.jp"
                        and target.path == path and expansion_rakuten_shipping_ok(row, category)
                        and expansion_title(row.get("name"), spec)
                        and q.get(spec[8]) == spec[9] and q.get(spec[10]) == spec[11] and q.get("count") == spec[12]):
                    candidates.append(row)
            hits = request(None, app_id, affiliate_prefix=prefix, query=query)
            if not isinstance(hits, list) or any(not isinstance(h, dict) for h in hits):
                raise ValueError("schema")
            matches = [h for h in hits if h.get("code") == ycode and expansion_title(h.get("name"), spec)
                       and affiliate_target(h, app_id, sid, pid) and h.get("inStock") is True
                       and h.get("condition") == "new" and type(h.get("price")) is int and h["price"] > 0
                       and isinstance(h.get("priceLabel"), dict) and h["priceLabel"].get("taxable") is True]
            free = [h for h in matches if isinstance(h.get("shipping"), dict) and h["shipping"].get("code") == 2
                    and not SHIPPING_CONDITIONS.search(" ".join(normalize(h.get(k)) for k in ("name","headLine","description")))]
            out[category] = {"rakuten_listing_matches":len(candidates), "yahoo_ad_listing_matches":len(matches),
                             "yahoo_shipping_flag_candidates":len(free), "publish_allowed":False,
                             "price_preview":expansion_price_preview(candidates, matches, spec, catalog.get("generated_at"))}
        except Exception:
            out[category] = {"status":"UNAVAILABLE", "publish_allowed":False}
    return out


# Bounded read-only discovery: never turn title similarity into a public offer.
DISCOVERY_CATEGORIES = ("rice", "carbonated-water", "oatmeal", "granola",
                        "retort-curry", "bag-noodles", "cup-noodles")
DISCOVERY_LIMIT = 3

def discovery_listing(row):
    link = safe_url(row.get("url"))
    if not link or link.scheme != "https" or link.hostname != "hb.afl.rakuten.co.jp":
        return None
    targets = parse_qs(link.query).get("pc", [])
    target = safe_url(targets[0]) if len(targets) == 1 else None
    if not target or target.scheme != "https" or target.hostname != "item.rakuten.co.jp":
        return None
    match = re.fullmatch(r"/([a-zA-Z0-9_-]+)/([a-zA-Z0-9._-]+)/?", target.path)
    if not match or not str(row.get("id", "")).startswith(match[1]+":"):
        return None
    if row.get("shipping_status") != "included" or row.get("postage_included") is not True:
        return None
    if type(row.get("price")) is not int or row["price"] <= 0:
        return None
    title = normalize(row.get("name"))
    if not title or SHIPPING_CONDITIONS.search(title + " " + normalize(row.get("raw_name"))):
        return None
    if re.search(r"訳あり|賞味期限間近|選べる|選択|詰め合わせ|定期|ふるさと納税|初回限定", title):
        return None
    return match[1] + "_" + match[2]

def discovery_signature(quantity):
    keys = ("unit_weight_g", "total_weight_g", "unit_volume_ml", "total_volume_ml", "count")
    if not isinstance(quantity, dict) or type(quantity.get("count")) is not int or quantity["count"] <= 0:
        return None
    values = tuple(quantity.get(k) for k in keys)
    if any(v is not None and (type(v) not in (int, float) or v <= 0) for v in values):
        return None
    return values

def discovery_title(name):
    # Remove only generic shipping words and whitespace; preserve all variant terms.
    return re.sub(r"[\s【】\[\]（）()]|送料無料|送料込み", "", normalize(name))

def discovery_report(catalog, app_id, affiliate_id, request=fetch, *, limit=DISCOVERY_LIMIT, pause=time.sleep, offsets=None):
    """Bounded discovery; report public SKU identifiers and rejection reasons, never ad URLs."""
    if not app_id or not affiliate_id:
        return {"status": "NOT_CONFIGURED"}
    try:
        prefix, sid, pid = affiliate_config(affiliate_id)
        if sid != "3790012":
            return {"status": "WRONG_SITE"}
    except Exception:
        return {"status": "INVALID_CONFIG"}
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from build_site import parse_quantity
    from product_quality import category_rejection, quantity_conflict
    from new_food import RULES, rejection as new_rejection
    out = {}
    details = {}
    calls = 0
    for category in DISCOVERY_CATEGORIES:
        counts = {"eligible": 0, "queried": 0, "sku_matches": 0,
                  "quantity_matches": 0, "strict_candidates": 0, "errors": 0}
        rows = catalog.get("categories", {}).get(category, {}).get("included", [])
        seen = set()
        details[category] = []
        offset = max(0, int((offsets or {}).get(category, 0)))
        for row in rows:
            code = discovery_listing(row)
            q = discovery_signature(row.get("quantity"))
            if not code or not q or code in seen:
                continue
            seen.add(code)
            counts["eligible"] += 1
            if counts["eligible"] <= offset or counts["queried"] >= max(0, min(limit, DISCOVERY_LIMIT)):
                continue
            if calls:
                pause(2.5)
            calls += 1
            counts["queried"] += 1
            item = {"sku":code,"result":"unavailable"}
            details[category].append(item)
            try:
                store = str(row["id"]).split(":",1)[0]
                hits = request(None, app_id, affiliate_prefix=prefix, query=code[len(store)+1:])
                if not isinstance(hits, list) or any(not isinstance(h, dict) for h in hits):
                    raise ValueError("schema")
                sku_hits = [h for h in hits if h.get("code") == code]
                matched = [h for h in sku_hits if affiliate_target(h, app_id, sid, pid)]
                if len(sku_hits) != 1 or len(matched) != 1:
                    item["result"] = "sku_missing" if not sku_hits else "sku_ambiguous" if len(sku_hits) != 1 else "ad_invalid"
                    continue
                counts["sku_matches"] += 1
                h = matched[0]
                name = h.get("name")
                if not isinstance(name, str):
                    item["result"] = "missing_title"
                    continue
                reject = new_rejection(category, name) if category in RULES else category_rejection(category, name)
                parsed = parse_quantity(name, category)
                if reject or not parsed or quantity_conflict(name, category, parsed) or discovery_signature(parsed) != q:
                    item["result"] = "category_rejected" if reject else "quantity_unverified"
                    continue
                counts["quantity_matches"] += 1
                shipping = h.get("shipping")
                terms = " ".join(normalize(h.get(k)) for k in ("name","headLine","description"))
                reasons = []
                if discovery_title(name) != discovery_title(row.get("name")):
                    reasons.append("title_mismatch")
                if h.get("inStock") is not True or h.get("condition") != "new":
                    reasons.append("stock_or_condition")
                if type(h.get("price")) is not int or h["price"] <= 0 or not isinstance(h.get("priceLabel"), dict) or h["priceLabel"].get("taxable") is not True:
                    reasons.append("price_or_tax_unverified")
                if not isinstance(shipping, dict) or shipping.get("code") != 2:
                    reasons.append("shipping_flag")
                elif SHIPPING_CONDITIONS.search(terms + " " + normalize(shipping.get("name"))):
                    reasons.append("shipping_conditions")
                if reasons:
                    item["result"] = "rejected"
                    item["reasons"] = reasons
                else:
                    counts["strict_candidates"] += 1
                    item["result"] = "strict_candidate"
                    item["rakuten_id"] = row["id"]
                    item["rakuten_price_yen"] = row["price"]
                    item["yahoo_price_yen"] = h["price"]
            except Exception:
                counts["errors"] += 1
        out[category] = counts
    return {"categories":out, "details":details, "api_calls":calls, "publish_allowed":False}


# Manufacturer / retailer confirmed base-package identifiers. These are search
# seeds, never proof that a Rakuten listing has that JAN or that a case has the
# same JAN as a single retail package.
JAN_SEEDS = (
    ("oatmeal", "4532416700022", r"アリサン|alishan", r"有機.*オートミール|オートミール.*有機", r"クイック|インスタント|詰め合わせ", 1000, 1,
     "https://shop.kodawariichiba.com/view/item/000000000750"),
    ("retort-curry", "4901306040768", r"カゴメ|kagome", r"大豆ミートのキーマカレー", r"辛口|甘口|ギフト|詰め合わせ", 180, 1,
     "https://shop.aeon.com/netsuper/01050000003240/010500000032404901306040768.html"),
    ("bag-noodles", "4902105051108", r"日清|nissin", r"チキンラーメン", r"カップ|ミニ|減塩|具付き|詰め合わせ", None, 5,
     "https://www.nissin.com/jp/product/items/13426/"),
    ("bag-noodles", "4901734000198", r"サッポロ一番", r"みそラーメン", r"辛|減塩|旨辛|カップ|ミニ|詰め合わせ", None, 5,
     "https://www.sanyofoods.co.jp/products/9141/"),
    ("bag-noodles", "4901734000280", r"サッポロ一番", r"塩(?:らーめん|ラーメン)", r"とんこつ|減塩|カップ|ミニ|焼きそば|詰め合わせ", None, 5,
     "https://www.sanyofoods.co.jp/products/9135/"),
    ("cup-noodles", "49698633", r"カップヌードル", r"シーフード", r"ビッグ|big|ミニ|mini|pro|あっさり|特上|濃厚|合体|汁なし|詰め合わせ", None, 1,
     "https://www.nissin.com/jp/product/items/13464/"),
)

def jan_seed_quantity(name, spec):
    # The standalone probe runs before discovery_report initializes scripts/.
    # Resolve this dependency at call time for both the CLI and build_site.
    import sys
    scripts_path = str(Path(__file__).resolve().parents[1] / "scripts")
    if scripts_path not in sys.path:
        sys.path.insert(0, scripts_path)
    from build_site import parse_quantity
    from product_quality import category_rejection, quantity_conflict
    from new_food import RULES, rejection as new_rejection
    category, jan, brand, variant, excluded, weight, pack, _ = spec
    title = normalize(name)
    if (not re.search(brand,title) or not re.search(variant,title)
            or re.search(excluded, title) or re.search(EXCLUDE + r"|選択|福袋|アソート|予約", title)):
        return None
    reject = new_rejection(category,name) if category in RULES else category_rejection(category,name)
    q = parse_quantity(name,category)
    if reject or not q or quantity_conflict(name,category,q):
        return None
    count = q.get("count")
    if type(count) is not int or count <= 0 or count % pack:
        return None
    if weight is not None and (q.get("unit_weight_g") != weight or q.get("total_weight_g") != weight*count):
        return None
    # For bag noodles the base code belongs to a five-serving pack; a
    # divisible count alone does not establish that configuration.
    if pack == 5 and not re.search(r"(?<!\d)5\s*食",title):
        return None
    return discovery_signature(q)

# Public listing explicitly states 送料無料(遠方除く); API shipping=2 is insufficient.
# https://store.shopping.yahoo.co.jp/tucano/4532416700022-sm.html
# https://store.shopping.yahoo.co.jp/tucano/4532416700022-sm2.html
# Reviewed 2026-11-29; remove only after rechecking the actual shipping conditions.
REVIEWED_SHIPPING_EXCLUSIONS = {
    "tucano_4532416700022-sm", "tucano_4532416700022-sm2",
    # Reviewed 2026-11-30: explicit Okinawa restrictions on listing pages.
    # https://store.shopping.yahoo.co.jp/keyroom/key4025.html
    # https://store.shopping.yahoo.co.jp/tokyo-syusui/8234068010.html
    "keyroom_key4025", "tokyo-syusui_8234068010",
}

def jan_discovery_report(catalog, app_id, affiliate_id, request=fetch, *, pause=time.sleep):
    """Read-only, multi-store candidates. A human-reviewed identity gate remains."""
    if not app_id or not affiliate_id:
        return {"status":"NOT_CONFIGURED"}
    try:
        prefix,sid,pid = affiliate_config(affiliate_id)
        if sid != "3790012":
            return {"status":"WRONG_SITE"}
    except Exception:
        return {"status":"INVALID_CONFIG"}
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
    out = {}
    calls = 0
    for spec in JAN_SEEDS:
        category,jan = spec[:2]
        result = {"category":category,"rakuten_title_candidates":0,"jan_hits":0,
                  "quantity_matches":0,"verified_ad_shipping_candidates":0,"shipping_excluded":0,"pairs":[],"best_by_quantity":[]}
        out[jan] = result
        try:
            rows = []
            for row in catalog.get("categories",{}).get(category,{}).get("included",[]):
                sku = discovery_listing(row)
                q = jan_seed_quantity(row.get("name"),spec)
                if sku and q and q == discovery_signature(row.get("quantity")):
                    rows.append((row,sku,q))
            result["rakuten_title_candidates"] = len(rows)
            if not rows:
                continue
            if calls:
                pause(2.5)
            calls += 1
            hits = request(jan,app_id,affiliate_prefix=prefix)
            if not isinstance(hits,list) or any(not isinstance(h,dict) for h in hits):
                raise ValueError("schema")
            by_code = {}
            for h in hits:
                code = h.get("code")
                if isinstance(code,str) and code and h.get("janCode") == jan:
                    by_code.setdefault(code,[]).append(h)
            result["jan_hits"] = len(by_code)
            all_pairs = []
            for code,group in by_code.items():
                if len(group) != 1:
                    continue
                h = group[0]
                q = jan_seed_quantity(h.get("name"),spec)
                compatible = [(r,sku) for r,sku,rq in rows if q and rq == q]
                if not compatible:
                    continue
                result["quantity_matches"] += 1
                shipping = h.get("shipping")
                terms = " ".join(normalize(h.get(k)) for k in ("name","headLine","description"))
                if (code in REVIEWED_SHIPPING_EXCLUSIONS or not isinstance(shipping,dict) or shipping.get("code") != 2
                        or SHIPPING_CONDITIONS.search(terms+" "+normalize(shipping.get("name")))):
                    result["shipping_excluded"] += 1
                    continue
                if (not affiliate_target(h,app_id,sid,pid) or h.get("condition") != "new"
                        or h.get("inStock") is not True or type(h.get("price")) is not int or h["price"] <= 0
                        or not isinstance(h.get("priceLabel"),dict) or h["priceLabel"].get("taxable") is not True):
                    continue
                result["verified_ad_shipping_candidates"] += 1
                for row,sku in compatible:
                    all_pairs.append({"rakuten_id":row["id"],"rakuten_sku":sku,
                        "yahoo_sku":code,"count":q[-1],"rakuten_price_yen":row["price"],
                        "yahoo_price_yen":h["price"],"identity":"candidate_requires_review"})
            # Avoid early API ordering crowding out other sizes. Pick the
            # lowest listing prices independently for each exact quantity.
            by_count = {}
            for pair in all_pairs:
                by_count.setdefault(pair["count"], []).append(pair)
            for count, pairs in sorted(by_count.items()):
                best = min(pairs, key=lambda p:(p["rakuten_price_yen"]+p["yahoo_price_yen"],
                    p["rakuten_price_yen"], p["yahoo_price_yen"],p["rakuten_sku"],p["yahoo_sku"]))
                result["best_by_quantity"].append(best)
            result["pairs"] = sorted(all_pairs,key=lambda p:(p["count"],p["rakuten_price_yen"]+p["yahoo_price_yen"],
                p["rakuten_sku"],p["yahoo_sku"]))[:12]
        except Exception:
            result["status"] = "UNAVAILABLE"
    return {"api_calls":calls,"seeds":out,"publish_allowed":False}

AUTO_JAN_LIMIT = 6

def merchant_jan_hint(sku):
    """A checksum-valid 13-digit merchant SKU token is a hint, not a GTIN assertion."""
    if not isinstance(sku, str):
        return None
    tokens = re.findall(r"(?<!\d)[1-9]\d{12}(?!\d)", sku)
    valid = {token for token in tokens if sum(int(c)*(3 if i%2 else 1)
             for i,c in enumerate(reversed(token))) % 10 == 0}
    return next(iter(valid)) if len(valid) == 1 else None


# Baseline from completed read-only probe run 46759400471; no historical
# price is imported or eligible for publication.
AUTO_JAN_BASELINE = {
    jan: {"attempted_at": "2026-12-02T00:00:00+00:00", "status": "OK",
          "pair_candidates": count}
    for jan, count in (("4562403554567", 2), ("4562403562999", 7),
                       ("4967576631877", 0), ("4970842032421", 0),
                       ("4902105242414", 10), ("4514603420906", 1))
}


def load_jan_history(path):
    """Only bounded public diagnostic metadata; never credentials or prices."""
    history = dict(AUTO_JAN_BASELINE)
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return history
        for jan, entry in data.items():
            if merchant_jan_hint(jan) != jan or not isinstance(entry, dict):
                continue
            stamp = datetime.fromisoformat(entry.get("attempted_at", ""))
            if stamp.tzinfo is None or stamp > datetime.now(timezone.utc)+timedelta(hours=1):
                continue
            status = entry.get("status")
            count = entry.get("pair_candidates")
            if status not in ("OK", "UNAVAILABLE") or type(count) is not int or count < 0:
                continue
            previous = history.get(jan, {})
            if previous and stamp < datetime.fromisoformat(previous["attempted_at"]):
                continue
            history[jan] = {"attempted_at": stamp.isoformat(), "status": status, "pair_candidates": count}
    except (OSError, ValueError, TypeError):
        pass
    return history


def automatic_jan_report(catalog, app_id, affiliate_id, request=fetch, *, limit=AUTO_JAN_LIMIT, pause=time.sleep, history=None):
    """Discover unregistered JAN hints; require independent identity review before publishing."""
    if not app_id or not affiliate_id:
        return {"status":"NOT_CONFIGURED","api_calls":0,"publish_allowed":False}
    try:
        prefix,sid,pid = affiliate_config(affiliate_id)
        if sid != "3790012":
            return {"status":"WRONG_SITE","api_calls":0,"publish_allowed":False}
    except Exception:
        return {"status":"INVALID_CONFIG","api_calls":0,"publish_allowed":False}
    import sys
    scripts_path = str(Path(__file__).resolve().parents[1] / "scripts")
    if scripts_path not in sys.path:
        sys.path.insert(0, scripts_path)
    from build_site import parse_quantity
    from product_quality import category_rejection, quantity_conflict
    from new_food import RULES, rejection as new_rejection
    from marketplace_comparison import ADDITIONAL_COLLECTION_SPECS
    known = ({s[1] for s in JAN_SEEDS} | set(EXPANSION_YAHOO_JAN.values()) | {p[1] for p in PRODUCTS}
             | {s[0] for s in ADDITIONAL_COLLECTION_SPECS.values()})
    def signature(category, title):
        if not isinstance(title,str) or re.search(EXCLUDE+r"|選択|アソート|予約|配送不可",normalize(title)):
            return None
        reject = new_rejection(category,title) if category in RULES else category_rejection(category,title)
        q = parse_quantity(title,category)
        return discovery_signature(q) if not reject and q and not quantity_conflict(title,category,q) else None
    groups = {}
    by_category = {}
    for category, data in catalog.get("categories",{}).items():
        for row in data.get("included",[]):
            code = discovery_listing(row)
            if not code:
                continue
            store = str(row["id"]).split(":",1)[0]
            jan = merchant_jan_hint(code[len(store)+1:])
            title = row.get("raw_name") or row.get("name")
            q = signature(category,title)
            if not jan or jan in known or not q or q != discovery_signature(row.get("quantity")):
                continue
            if jan not in groups:
                groups[jan] = []
                by_category.setdefault(category,[]).append(jan)
            if not any(x[1]["id"] == row["id"] for x in groups[jan]):
                groups[jan].append((category,row,code,q))
    # Round robin by category rather than letting one large category use every query.
    queue = []
    for i in range(max((len(v) for v in by_category.values()), default=0)):
        queue.extend(v[i] for v in by_category.values() if i < len(v))
    result = {"status":"OK","publish_allowed":False,"eligible_new_jan_hints":len(groups),
              "unqueried_jan_hints":[], "api_calls":0,"seeds":{}}
    history = history if isinstance(history, dict) else {}
    # Stable ordering preserves the category round robin for equally fresh
    # candidates. Never-searched hints precede previously attempted hints.
    def priority(jan):
        previous = history.get(jan)
        if not previous:
            return (0, "")
        return (1, previous.get("attempted_at", ""))
    queue.sort(key=priority)
    result["previously_attempted_hints"] = sum(jan in history for jan in queue)
    cap = max(0,min(int(limit),AUTO_JAN_LIMIT))
    result["unqueried_jan_hints"] = queue[cap:]
    for jan in queue[:cap]:
        if result["api_calls"]:
            pause(2.5)
        result["api_calls"] += 1
        detail = {"rakuten_listings":len(groups[jan]),"jan_hits":0,"pairs":[],"status":"OK"}
        result["seeds"][jan] = detail
        try:
            hits = request(jan,app_id,affiliate_prefix=prefix)
            if not isinstance(hits,list) or any(not isinstance(h,dict) for h in hits):
                raise ValueError("schema")
            by_code = {}
            for h in hits:
                code = h.get("code")
                if isinstance(code,str) and code and h.get("janCode") == jan:
                    by_code.setdefault(code,[]).append(h)
            detail["jan_hits"] = len(by_code)
            pairs = []
            for code, items in by_code.items():
                if len(items)!=1 or code in REVIEWED_SHIPPING_EXCLUSIONS:
                    continue
                h = items[0]
                shipping = h.get("shipping")
                terms = " ".join(normalize(h.get(k)) for k in ("name","headLine","description"))
                if (not affiliate_target(h,app_id,sid,pid) or h.get("inStock") is not True
                    or h.get("condition") != "new" or type(h.get("price")) is not int or h["price"] <= 0
                    or not isinstance(h.get("priceLabel"),dict) or h["priceLabel"].get("taxable") is not True
                    or not isinstance(shipping,dict) or shipping.get("code") != 2
                    or SHIPPING_CONDITIONS.search(terms+" "+normalize(shipping.get("name")))):
                    continue
                for category,row,rsku,q in groups[jan]:
                    if signature(category,h.get("name")) != q:
                        continue
                    pairs.append({"category":category,"rakuten_id":row["id"],"rakuten_sku":rsku,
                        "yahoo_sku":code,"count":q[-1],"rakuten_title":row["name"],"yahoo_title":h["name"],
                        "rakuten_price_yen":row["price"],"yahoo_price_yen":h["price"],
                        "same_merchant_sku":rsku==code,
                        "same_normalized_title":discovery_title(row["name"])==discovery_title(h["name"]),
                        "identity":"jan_hint_requires_independent_review"})
            # Retain the best candidate for each exact Rakuten listing; title
            # or SKU evidence is preferred, price only breaks evidence ties.
            pairs.sort(key=lambda p:(not p["same_merchant_sku"],not p["same_normalized_title"],
                                     p["yahoo_price_yen"],p["rakuten_id"],p["yahoo_sku"]))
            best = {}
            for pair in pairs:
                best.setdefault(pair["rakuten_id"],pair)
            detail["pair_candidates"] = len(pairs)
            detail["pairs"] = list(best.values())[:12]
        except Exception:
            detail["status"] = "UNAVAILABLE"
        # Failed requests consume budget but never erase an earlier positive
        # count. This is discovery history, not a live offer or cache of price.
        prior = history.get(jan, {})
        history[jan] = {"attempted_at":datetime.now(timezone.utc).isoformat(),
                        "status":detail["status"],
                        "pair_candidates":detail.get("pair_candidates",prior.get("pair_candidates",0))}
    return result


def reviewed_curry_probe(catalog, app_id, affiliate_id, request=fetch):
    """One SKU-focused query for a public-page-correlated curry candidate.
    This report never authorizes publishing: destination-specific postage
    and availability still require review.
    """
    result = {"status": "NOT_COMPARABLE", "publish_allowed": False, "api_calls": 0}
    if not app_id or not affiliate_id:
        return dict(result, reason="NOT_CONFIGURED")
    try:
        prefix, sid, pid = affiliate_config(affiliate_id)
        if sid != "3790012":
            return dict(result, reason="WRONG_SITE")
        seed = next(s for s in JAN_SEEDS if s[0] == "retort-curry")
        # The reviewed Yahoo title places キーマカレー before 大豆ミート.
        # Accept that exact word order only for the reviewed code and JAN.
        yahoo_seed = (*seed[:3], r"大豆ミートのキーマカレー|キーマカレー.*大豆ミート", *seed[4:])
        expected = (180, 1800, None, None, 10)
        # https://item.rakuten.co.jp/kurashikenkou/7251288/
        # https://store.shopping.yahoo.co.jp/takuhaibin/7251288.html
        # https://www.rakuten.co.jp/kurashikenkou/info.html
        rows = [r for r in catalog.get("categories", {}).get("retort-curry", {}).get("included", [])
                if r.get("id") == "kurashikenkou:10214315"
                and discovery_listing(r) == "kurashikenkou_7251288"
                and jan_seed_quantity(r.get("name"), seed) == expected
                and discovery_signature(r.get("quantity")) == expected]
        if len(rows) != 1:
            return dict(result, reason="RAKUTEN_LISTING_UNVERIFIED")
        result["api_calls"] = 1
        hits = request(None, app_id, affiliate_prefix=prefix, query="7251288")
        if not isinstance(hits, list) or any(not isinstance(h, dict) for h in hits):
            return dict(result, reason="API_SCHEMA")
        matches = [h for h in hits if h.get("code") == "takuhaibin_7251288"]
        if len(matches) != 1:
            return dict(result, reason="YAHOO_EXACT_SKU_MISSING_OR_AMBIGUOUS")
        h = matches[0]
        if (h.get("janCode") != seed[1] or jan_seed_quantity(h.get("name"), yahoo_seed) != expected
                or not affiliate_target(h, app_id, sid, pid) or h.get("condition") != "new"
                or h.get("inStock") is not True or type(h.get("price")) is not int or h["price"] <= 0
                or not isinstance(h.get("priceLabel"), dict) or h["priceLabel"].get("taxable") is not True):
            return dict(result, reason="YAHOO_IDENTITY_OR_OFFER_UNVERIFIED")
        shipping = h.get("shipping")
        terms = " ".join(normalize(h.get(k)) for k in ("name", "headLine", "description"))
        if (not isinstance(shipping, dict) or shipping.get("code") != 2
                or SHIPPING_CONDITIONS.search(terms + " " + normalize(shipping.get("name")))):
            return dict(result, reason="YAHOO_SHIPPING_REVIEW")
        return dict(result, status="REVIEWED_LISTING_CANDIDATE", rakuten_id=rows[0]["id"],
                    yahoo_sku=h["code"], rakuten_price_yen=rows[0]["price"], yahoo_price_yen=h["price"],
                    count=10, unit_weight_g=180, checkout_total_verified=False,
                    shipping_review_required=True)
    except Exception:
        return dict(result, reason="UNAVAILABLE")


if __name__ == "__main__":
    catalog = json.loads(Path("data/products.json").read_text(encoding="utf-8"))
    app_id = os.getenv("YAHOO_APP_ID", "").strip()
    affiliate_id = os.getenv("YAHOO_AFFILIATE_ID", "").strip()
    result = report(catalog, app_id)
    if affiliate_id and result["status"] == "OK":
        time.sleep(2.5)
    result["affiliate_validation"] = (affiliate_probe(app_id, affiliate_id)
                                      if result["status"] == "OK" else {"status": "SKIPPED", "publish_allowed": False})
    if affiliate_id and result["status"] == "OK":
        time.sleep(2.5)
        result["expansion"] = expansion_report(catalog, app_id, affiliate_id)
    if affiliate_id and result["status"] == "OK":
        time.sleep(2.5)
        result["discovery"] = discovery_report(catalog, app_id, affiliate_id, limit=1, offsets={
            "carbonated-water":3, "oatmeal":3, "bag-noodles":3, "cup-noodles":3})
    if affiliate_id and result["status"] == "OK":
        time.sleep(2.5)
        result["jan_discovery"] = jan_discovery_report(catalog, app_id, affiliate_id)
    if affiliate_id and result["status"] == "OK":
        time.sleep(2.5)
        history_path = Path(os.getenv("FOOD_JAN_HISTORY_PATH", ".jan-discovery/history.json"))
        history = load_jan_history(history_path)
        result["automatic_jan_discovery"] = automatic_jan_report(catalog, app_id, affiliate_id, history=history)
        history_path.parent.mkdir(parents=True, exist_ok=True)
        retained = dict(sorted(history.items(),key=lambda x:x[1]["attempted_at"],reverse=True)[:1000])
        history_path.write_text(json.dumps(retained,ensure_ascii=False,indent=2),encoding="utf-8")
    if affiliate_id and result["status"] == "OK":
        time.sleep(2.5)
        # The expansion report now performs the same exact SKU query.
        result["reviewed_curry_probe"] = {"status": "MOVED_TO_EXPANSION", "publish_allowed": False}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["status"] == "OK" else 1)
