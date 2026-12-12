import json
from datetime import datetime
from html import unescape
from urllib.parse import urlencode
from scripts import build_site as B

RAW_TITLE="新米 米 5kg 10kg (5kg×2) 令和8年産 福島県産 ひとめぼれ 精米 白米 お米 送料無料 国内産 米屋 甘い 高品質 毎日のご飯に"
EXACT="kuwabe:10000216"
RICE=next(c for c in B.CATEGORIES if c["id"]=="rice")
CAPTURE=datetime.fromisoformat("2026-12-08T07:27:00+09:00")

def offer(code, title, price, affiliate=None):
    shop,tail=code.split(":",1)
    item_url=f"https://item.rakuten.co.jp/{shop}/{tail}/"
    return dict(itemCode=code,itemName=title,itemPrice=price,shopName="検証用店舗",
                itemUrl=item_url,affiliateUrl=affiliate or item_url,postageFlag=0)

def suspect(title=RAW_TITLE):
    two_destinations={"pc":"https://item.rakuten.co.jp/kuwabe/10000194/",
                      "m":"http://m.rakuten.co.jp/kuwabe/i/10000216/"}
    return offer(EXACT,title,2621,"https://hb.afl.rakuten.co.jp/hgc/test/?"+urlencode(two_destinations))

def test_hold_is_exact_conservative_and_does_not_infer_a_variant_price():
    assert B.normalize_item_with_reason(suspect(),RICE)==(None,"unverified_variant_price")
    assert B.normalize_item_with_reason(suspect("令和8年産 福島県産 ひとめぼれ 10kg 精米"),RICE)==(None,"unverified_variant_price")
    for grams,price,per in ((5000,2621,524.2),(10000,4632,463.2)):
        raw=offer(f"fixture-shop:fixed-{grams}",f"令和8年産 白米 国産米 {grams//1000}kg 固定規格",price)
        row,err=B.normalize_item_with_reason(raw,RICE)
        assert err is None and row["quantity"]["total_weight_g"]==grams
        assert row["unit_prices"]["per_kg"]==per

def test_reconstructed_public_surfaces_do_not_advertise_the_held_listing(monkeypatch):
    raw=[suspect(),offer("fixture-shop:fixed5","白米 国産米 5kg 小袋固定テスト",2621),
         offer("fixture-shop:fixed10","白米 国産米 10kg 十キロ固定テスト",4632),
         offer("second-shop:10kg","米 10kg 十キロ別店舗テスト",5100)]
    cleaned=[row for x in raw if (row:=B.normalize_item(x,RICE))]
    cleaned.sort(key=lambda row:row["unit_prices"]["per_kg"])
    kept={row["id"] for row in cleaned}
    assert kept=={"fixture-shop:fixed5","fixture-shop:fixed10","second-shop:10kg"}
    results={c["id"]:([],[]) for c in B.CATEGORIES}
    results["rice"]=(cleaned,[])
    monkeypatch.setattr(B,"ACTIVE_CATEGORY_IDS",{"rice"})
    published,_=B.publication_guides(results)
    spec=next(s for s in B.GUIDE_SPECS+B.AUTO_GUIDE_RULES if s["slug"]=="rice-10kg-cost")
    home=B.home_page(results,CAPTURE,published,defer_recipes=True)
    category=B.category_page(RICE,cleaned,[],CAPTURE,published)
    guide=B.guide_page(spec,RICE,cleaned,CAPTURE)
    for page in (home,category,guide,json.dumps(cleaned,ensure_ascii=False)):
        actual=unescape(page)
        assert not any(bad in actual for bad in ("kuwabe:10000216","10000194","5kg 10kg","262.1")),actual[:600]
    for page in (category,guide):
        assert all(label in page for label in ("十キロ固定テスト","十キロ別店舗テスト","4,632"))
    assert "小袋固定テスト" in category and "小袋固定テスト" not in guide

def test_public_history_hides_only_the_hold_without_changing_raw_history():
    history={"version":1,"products":{f"rice|{EXACT}":{"points":[{"price":2621,"unit":262.1}]},
                                     "rice|fixture-shop:fixed10":{"points":[{"price":4632,"unit":463.2}]}}}
    original=json.dumps(history)
    cleaned=B.public_price_history(history)
    assert cleaned["products"]=={"rice|fixture-shop:fixed10":history["products"]["rice|fixture-shop:fixed10"]}
    assert json.dumps(history)==original
    assert B.public_price_history(cleaned) is cleaned
