import unittest
from urllib.parse import urlencode
from datetime import datetime, timezone, timedelta
from yahoo_pack_rice_probe import (PRODUCTS, summarize, rakuten_candidates, report,
                                  title_candidate, exact_sato_rakuten, exact_sato_yahoo, price_pair_preview, affiliate_probe)

class YahooProbeTests(unittest.TestCase):
    def test_rakuten_quantity_and_product_scope(self):
        base = {"name":"アイリスフーズ 低温製法米 １８０ｇ×２４食",
                "shipping_status":"included", "quantity":{"unit_weight_g":180,"count":24}}
        self.assertEqual(rakuten_candidates([base, dict(base, shipping_status="unknown"),
                         dict(base, quantity={"unit_weight_g":200,"count":24}),
                         dict(base,name="アイリス 玄米 低温製法米 180g×24食")],PRODUCTS[0]),1)

    def test_jan_alone_is_not_quantity_match(self):
        p=PRODUCTS[1]
        base={"code":"shop_1","janCode":p[1],"name":"サトウのごはん 銀シャリ (200g×5食)×16袋",
              "inStock":True,"shipping":{"code":2}}
        hits=[base,base,dict(base,code="shop_2",name="サトウ 銀シャリ 200g×5食"),
              dict(base,code="shop_3",janCode="wrong"),
              dict(base,code="shop_4",shipping={"code":3}),
              dict(base,code="shop_5",inStock=False)]
        self.assertEqual(summarize(hits,p),{"api_hits":5,"jan_hits":4,
                         "title_quantity_candidates":2,"free_shipping_flag_candidates":1})
        self.assertEqual(report({}, "")["status"],"NOT_CONFIGURED")

    def test_iris_case_title_from_verified_listing(self):
        p = PRODUCTS[0]
        self.assertTrue(title_candidate("低温製法米のおいしいごはん パックご飯180g (1ケース24食入) アイリスフーズ", p))
        self.assertFalse(title_candidate("アイリス 低温製法米 180g (1ケース48食入)", p))
        self.assertFalse(title_candidate("アイリス 低温製法米 180g (1ケース240食入)", p))

    def test_sato_requires_exact_merchant_identity_and_quantities(self):
        p = PRODUCTS[1]
        name = "サトウのごはん 銀シャリ 5食パック (200g×5食)×16袋入"
        def link(target):
            return "https://hb.afl.rakuten.co.jp/hgc/test/?" + urlencode({"pc": target})
        row = {"id":"likaman:10040020", "name":name, "price":16300,
               "shipping_status":"included", "postage_included":True,
               "quantity":{"unit_weight_g":200,"count":80,"total_weight_g":16000,"component_counts":[5,16]},
               "url":link("https://item.rakuten.co.jp/likaman/950871-16/")}
        self.assertTrue(exact_sato_rakuten([row], p))
        self.assertFalse(exact_sato_rakuten([dict(row, id="another:10040020")], p))
        self.assertFalse(exact_sato_rakuten([dict(row, url=link("https://item.rakuten.co.jp/likaman/950871-8/"))], p))
        self.assertFalse(exact_sato_rakuten([dict(row, quantity=dict(row["quantity"],component_counts=[80]))], p))
        self.assertFalse(exact_sato_rakuten([dict(row, shipping_status="unknown")], p))
        hit = {"code":"likaman_950871-16","janCode":p[1],"name":name,"inStock":True,
               "shipping":{"code":2},"price":16000,"url":"https://store.shopping.yahoo.co.jp/likaman/950871-16.html"}
        self.assertTrue(exact_sato_yahoo([hit],p))
        for changes in ({"code":"another_950871-16"}, {"url":"https://store.shopping.yahoo.co.jp/likaman/950871-8.html"},
                        {"shipping":{"code":3}}, {"janCode":"wrong"}, {"inStock":False}, {"price":True},
                        {"name":"サトウ 銀シャリ 200g×5食×8袋"}):
            self.assertFalse(exact_sato_yahoo([dict(hit,**changes)],p))

    def test_price_preview_requires_fresh_exact_tax_inclusive_shipping_conditions(self):
        p = PRODUCTS[1]
        name = "サトウのごはん 銀シャリ (200g×5食)×16袋"
        row = {"id":"likaman:10040020","name":name,"price":16300,
               "shipping_status":"included","postage_included":True,
               "quantity":{"unit_weight_g":200,"count":80,"total_weight_g":16000,"component_counts":[5,16]},
               "url":"https://hb.afl.rakuten.co.jp/hgc/test/?" + urlencode({"pc":"https://item.rakuten.co.jp/likaman/950871-16/"})}
        hit = {"code":"likaman_950871-16","janCode":p[1],"name":name,
               "condition":"new","inStock":True,"shipping":{"code":2,"name":"送料無料"},
               "price":16000,"priceLabel":{"taxable":True},"url":"https://store.shopping.yahoo.co.jp/likaman/950871-16.html"}
        now = datetime(2026,11,26,12,tzinfo=timezone.utc)
        stamp = (now-timedelta(hours=2)).isoformat()
        result = price_pair_preview([row],[hit],p,stamp,now)
        self.assertEqual(result["status"],"API_PRICE_PREVIEW_ONLY")
        self.assertEqual(result["listed_price_difference_yen"],300)
        self.assertEqual(result["yahoo_per_serving_yen"],200)
        self.assertFalse(result["publish_allowed"])
        self.assertFalse(result["checkout_total_verified"])
        self.assertEqual(price_pair_preview([row],[hit],p,(now-timedelta(hours=49)).isoformat(),now)["reason"],"STALE_OR_INVALID_RAKUTEN_TIMESTAMP")
        self.assertEqual(price_pair_preview([row],[dict(hit,priceLabel={"taxable":False})],p,stamp,now)["reason"],"NEW_OR_TAX_INCLUSIVE_UNVERIFIED")
        self.assertEqual(price_pair_preview([row],[dict(hit,description="北海道・沖縄は別途送料")],p,stamp,now)["reason"],"SHIPPING_CONDITIONS_REQUIRE_REVIEW")
        self.assertEqual(price_pair_preview([dict(row,raw_name=name+" 北海道は別途送料")],[hit],p,stamp,now)["reason"],"SHIPPING_CONDITIONS_REQUIRE_REVIEW")
        self.assertEqual(price_pair_preview([row],[hit,hit],p,stamp,now)["status"],"NOT_COMPARABLE")

    def test_affiliate_validation_requires_correct_ids_and_target(self):
        p = PRODUCTS[1]
        base = "https://ck.jp.ap.valuecommerce.com/servlet/referral"
        config = base + "?sid=123&pid=456&vc_url="
        target = "https://store.shopping.yahoo.co.jp/likaman/950871-16.html"
        def ad(sid="123", pid="456", dest=target):
            return base + "?" + urlencode({"sid":sid,"pid":pid,"vc_url":dest})
        hit = {"code":"likaman_950871-16","janCode":p[1],
               "name":"サトウ 銀シャリ 200g×5食×16袋","price":16100,
               "inStock":True,"shipping":{"code":2},"url":ad()}
        def request(jan, key, affiliate_prefix=None):
            self.assertEqual(jan,p[1])
            self.assertEqual(affiliate_prefix,config)
            return [hit]
        self.assertEqual(affiliate_probe("test-client",config,request),
                         {"status":"VERIFIED","verified_food_ad_links":1,"publish_allowed":False})
        for url in (ad(sid="999"),ad(pid="999"),ad(dest=target.replace("-16","-8")),
                    ad(dest="https://example.org/"),target,
                    ad(dest=target+"?secret=test-client"),ad()+"&sid=123"):
            result = affiliate_probe("test-client",config,
                                     lambda *args, **kwargs: [dict(hit,url=url)])
            self.assertEqual(result["status"],"NOT_VERIFIED")
            self.assertFalse(result["publish_allowed"])
        self.assertEqual(affiliate_probe("test-client","",request)["status"],"NOT_CONFIGURED")
        self.assertEqual(affiliate_probe("test-client","https://example.org/",request)["status"],"NOT_VERIFIED")
        self.assertEqual(affiliate_probe("test-client",config,
                         lambda *args, **kwargs: [hit,hit])["status"],"NOT_VERIFIED")


    def test_expansion_rejects_wrong_variant_quantity_and_ad(self):
        from unittest.mock import patch
        from yahoo_pack_rice_probe import EXPANSION, expansion_report, expansion_title
        p, w = EXPANSION[:2]
        pn = "ディチェコ No.12 スパゲッティ 500g 24袋"
        wn = "ハルナウォーター 安曇野の自然が育んだ天然水2L×12本"
        self.assertTrue(expansion_title(pn, p))
        self.assertTrue(expansion_title(wn, w))
        self.assertFalse(expansion_title(pn.replace("No.12","No.11"),p))
        self.assertFalse(expansion_title(pn.replace("24袋","48袋"),p))
        self.assertFalse(expansion_title(wn.replace("12本","6本"),w))
        base = "https://ck.jp.ap.valuecommerce.com/servlet/referral"
        config = base + "?sid=3790012&pid=456&vc_url="
        def row(spec,name):
            return {"id":spec[1],"name":name,"postage_included":True,"shipping_status":"included",
                    "quantity":{spec[8]:spec[9],spec[10]:spec[11],"count":spec[12]},
                    "url":"https://hb.afl.rakuten.co.jp/hgc/test/?"+urlencode({"pc":"https://item.rakuten.co.jp"+spec[2]})}
        catalog={"categories":{p[0]:{"included":[row(p,pn)]},w[0]:{"included":[row(w,wn)]}}}
        def hit(spec,name):
            store,sku=spec[3].split("_",1)
            target="https://store.shopping.yahoo.co.jp/"+store+"/"+sku+".html"
            return {"code":spec[3],"name":name,"condition":"new","inStock":True,"price":5000,
                    "priceLabel":{"taxable":True},"shipping":{"code":2},
                    "url":base+"?"+urlencode({"sid":"3790012","pid":"456","vc_url":target})}
        ph,wh=hit(p,pn),hit(w,wn)
        def request(jan,key,affiliate_prefix=None,query=None):
            return [ph,dict(wh,description="沖縄は別途送料")]
        with patch("yahoo_pack_rice_probe.time.sleep"):
            result=expansion_report(catalog,"test-client",config,request)
            self.assertEqual({k:v for k,v in result["pasta"].items() if k != "price_preview"},
                             {"rakuten_listing_matches":1,"yahoo_ad_listing_matches":1,
                              "yahoo_shipping_flag_candidates":1,"publish_allowed":False})
            self.assertEqual(result["mineral-water"]["yahoo_ad_listing_matches"],1)
            self.assertEqual(result["mineral-water"]["yahoo_shipping_flag_candidates"],0)
            bad=expansion_report(catalog,"test-client",config,
                                  lambda *a,**k:[dict(ph,url=ph["url"].replace("pid=456","pid=789"))])
            self.assertEqual(bad["pasta"]["yahoo_ad_listing_matches"],0)
        self.assertEqual(expansion_report(catalog,"test-client",config.replace("3790012","3790024"),request)["status"],"WRONG_SITE")


    def test_expansion_price_preview_freshness_identity_shipping_and_unit(self):
        from yahoo_pack_rice_probe import EXPANSION, expansion_price_preview
        now = datetime(2026, 11, 27, 12, tzinfo=timezone.utc)
        stamp = now.isoformat()
        for spec, unit, price, expected in ((EXPANSION[0], "100g", 12000, 100),
                                             (EXPANSION[1], "1L", 2400, 100)):
            row = {"price":price, "url":"https://hb.afl.rakuten.co.jp/hgc/test/"}
            hit = {"price":price, "shipping":{"code":2, "name":"送料無料"},
                   "janCode":"4510892001338"}
            def preview(rows=None, hits=None, checked=stamp):
                return expansion_price_preview([row] if rows is None else rows,
                    [hit] if hits is None else hits, spec, checked, now)
            result = preview()
            self.assertEqual(result["status"], "API_PRICE_PREVIEW_ONLY")
            self.assertEqual(result["unit"], unit)
            self.assertEqual(result["rakuten_unit_price_yen"], expected)
            self.assertFalse(result["publish_allowed"])
            self.assertFalse(result["checkout_total_verified"])
            self.assertEqual(preview(hits=[hit,hit])["status"], "NOT_COMPARABLE")
            self.assertEqual(preview(checked=(now-timedelta(hours=49)).isoformat())["status"], "NOT_COMPARABLE")
            self.assertEqual(preview(rows=[dict(row,price=True)])["status"], "NOT_COMPARABLE")
            self.assertEqual(preview(rows=[dict(row,raw_name="沖縄は別途送料")])["status"], "NOT_COMPARABLE")
            self.assertEqual(preview(hits=[dict(hit,shipping={"code":2,"name":"条件付き送料無料"})])["status"], "NOT_COMPARABLE")
            if spec[0] == "mineral-water":
                self.assertEqual(preview(hits=[dict(hit,janCode="wrong")])["reason"], "YAHOO_JAN_UNVERIFIED")


    def test_discovery_bounded_and_no_ambiguous_match(self):
        from yahoo_pack_rice_probe import DISCOVERY_CATEGORIES, discovery_report
        base = "https://ck.jp.ap.valuecommerce.com/servlet/referral"
        config = base + "?sid=3790012&pid=456&vc_url="
        name = "国産 コシヒカリ 無洗米 5kg"
        rows = [{"id":f"shop:{i}", "name":name, "price":4000,
                 "quantity":{"unit_weight_g":5000,"total_weight_g":5000,"count":1},
                 "shipping_status":"included", "postage_included":True,
                 "url":"https://hb.afl.rakuten.co.jp/hgc/test/?"+urlencode({"pc":f"https://item.rakuten.co.jp/shop/sku-{i}/"})}
                for i in range(5)]
        catalog = {"categories":{"rice":{"included":rows}}}
        queries = []
        def request(jan,key,affiliate_prefix=None,query=None):
            queries.append(query)
            hit = {"code":"shop_"+query,"name":name,"condition":"new","inStock":True,
                   "price":3900,"priceLabel":{"taxable":True},"shipping":{"code":2,"name":"送料無料"},
                   "url":base+"?"+urlencode({"sid":"3790012","pid":"456","vc_url":f"https://store.shopping.yahoo.co.jp/shop/{query}.html"})}
            if query == "sku-1":
                return [hit, hit]
            if query == "sku-2":
                return [dict(hit,name=name.replace("5kg","10kg"))]
            return [hit]
        result = discovery_report(catalog,"test-client",config,request,limit=99,pause=lambda n:None)
        self.assertEqual(set(result["categories"]),set(DISCOVERY_CATEGORIES))
        self.assertEqual(result["api_calls"],3)
        self.assertEqual(queries,["sku-0","sku-1","sku-2"])
        self.assertEqual(result["categories"]["rice"],{"eligible":5,"queried":3,"sku_matches":2,
                         "quantity_matches":1,"strict_candidates":1,"errors":0})
        self.assertEqual([x["result"] for x in result["details"]["rice"]], ["strict_candidate","sku_ambiguous","quantity_unverified"])
        self.assertEqual(result["details"]["rice"][0]["sku"], "shop_sku-0")
        queries.clear()
        rotated = discovery_report(catalog,"test-client",config,request,offsets={"rice":3},pause=lambda n:None)
        self.assertEqual(queries,["sku-3","sku-4"])
        self.assertEqual(rotated["categories"]["rice"]["strict_candidates"],2)
        self.assertFalse(result["publish_allowed"])
        self.assertEqual(discovery_report(catalog,"test-client",config.replace("3790012","3790024"),
                         request,pause=lambda n:None)["status"],"WRONG_SITE")


    def test_jan_discovery_different_store_and_quantity_guards(self):
        from yahoo_pack_rice_probe import jan_discovery_report
        base = "https://ck.jp.ap.valuecommerce.com/servlet/referral"
        config = base+"?sid=3790012&pid=456&vc_url="
        name = "日清 チキンラーメン 5食×6袋入×1ケース"
        row = {"id":"shop:1","name":name,"price":3000,"shipping_status":"included",
               "postage_included":True,"quantity":{"count":30},
               "url":"https://hb.afl.rakuten.co.jp/hgc/test/?"+urlencode({"pc":"https://item.rakuten.co.jp/shop/chicken/"})}
        catalog = {"categories":{"bag-noodles":{"included":[row]}}}
        jan = "4902105051108"
        def hit(sku,**kwargs):
            return dict({"code":"other_"+sku,"janCode":jan,"name":name,"price":2800,
                         "condition":"new","inStock":True,"shipping":{"code":2,"name":"送料無料"},
                         "priceLabel":{"taxable":True},"url":base+"?"+urlencode(
                         {"sid":"3790012","pid":"456","vc_url":f"https://store.shopping.yahoo.co.jp/other/{sku}.html"})},**kwargs)
        good = hit("good")
        duplicate = hit("duplicate")
        def request(seed,key,affiliate_prefix=None):
            self.assertEqual(seed,jan)
            return [good,duplicate,duplicate,hit("wrong-count",name=name.replace("6袋","12袋")),
                    hit("wrong-jan",janCode="wrong"),hit("wrong-variant",name=name+" 減塩"),
                    hit("shipping",description="沖縄は別途送料"),
                    hit("remote",headLine="送料無料(遠方除く)"),
                    hit("remote2",description="送料込み（遠隔地対象外）")]
        result = jan_discovery_report(catalog,"test-client",config,request,pause=lambda n:None)
        self.assertEqual(result["api_calls"],1)
        found = result["seeds"][jan]
        self.assertEqual(found["verified_ad_shipping_candidates"],1)
        self.assertEqual(found["shipping_excluded"],3)
        self.assertEqual(found["best_by_quantity"],found["pairs"])
        self.assertEqual(len(found["pairs"]),1)
        self.assertEqual(found["pairs"][0]["yahoo_sku"],"other_good")
        self.assertEqual(found["pairs"][0]["identity"],"candidate_requires_review")
        self.assertFalse(result["publish_allowed"])
        self.assertEqual(jan_discovery_report(catalog,"test-client",config.replace("3790012","3790024"),
                        request,pause=lambda n:None)["status"],"WRONG_SITE")


    def test_jan_discovery_best_per_quantity_and_reviewed_shipping_block(self):
        from yahoo_pack_rice_probe import jan_discovery_report
        base = "https://ck.jp.ap.valuecommerce.com/servlet/referral"
        config = base+"?sid=3790012&pid=456&vc_url="
        jan = "4532416700022"
        rows = []
        for count in (1,2):
            name = "アリサン 有機オートミール 1kg" + ("×2袋" if count == 2 else "")
            rows.append({"id":f"shop:{count}","name":name,"price":count*1800,"shipping_status":"included",
                "postage_included":True,"quantity":{"count":count,"unit_weight_g":1000,"total_weight_g":count*1000},
                "url":"https://hb.afl.rakuten.co.jp/hgc/test/?"+urlencode({"pc":f"https://item.rakuten.co.jp/shop/oats-{count}/"})})
        catalog={"categories":{"oatmeal":{"included":rows}}}
        def hit(store, sku, count, price):
            return {"code":store+"_"+sku,"janCode":jan,"name":rows[count-1]["name"],"price":price,
                "condition":"new","inStock":True,"shipping":{"code":2,"name":"送料無料"},"priceLabel":{"taxable":True},
                "url":base+"?"+urlencode({"sid":"3790012","pid":"456","vc_url":f"https://store.shopping.yahoo.co.jp/{store}/{sku}.html"})}
        hits=[hit("other",f"oats-{i}",1,2000+i) for i in range(14)]
        hits.extend([hit("tucano","4532416700022-sm",1,1000),hit("other","cheaper",1,1600),hit("other","two",2,3000)])
        report=jan_discovery_report(catalog,"test-client",config,lambda *a,**k:hits,pause=lambda n:None)["seeds"][jan]
        self.assertEqual(report["shipping_excluded"],1)
        self.assertEqual([p["count"] for p in report["best_by_quantity"]],[1,2])
        self.assertEqual([p["yahoo_price_yen"] for p in report["best_by_quantity"]],[1600,3000])
        self.assertEqual(len(report["pairs"]),12)
        self.assertTrue(all(not p["yahoo_sku"].startswith("tucano_") for p in report["pairs"]))


    def test_oatmeal_preview_in_fresh_process_without_scripts_path(self):
        import subprocess
        import sys
        from pathlib import Path
        code = r"""
import sys
from datetime import datetime, timezone
from urllib.parse import urlencode
from yahoo_pack_rice_probe import EXPANSION, expansion_price_preview
from pathlib import Path
assert str(Path.cwd().parent / 'scripts') not in sys.path
spec = next(s for s in EXPANSION if s[0] == 'oatmeal')
name = 'アリサン 有機オートミール 1kg 3個セット C35L ALISHAN 1000g'
row = {'id':spec[1],'name':name,'price':3320,'url':'https://hb.afl.rakuten.co.jp/hgc/test/?'+urlencode({'pc':'https://item.rakuten.co.jp'+spec[2]})}
hit = {'name':'アリサン オーガニック オートミール 1kg 3袋 ロールドオーツ 有機','janCode':'4532416700022','price':3680,'shipping':{'code':2,'name':'送料無料'}}
stamp = datetime.now(timezone.utc).isoformat()
result = expansion_price_preview([row],[hit],spec,stamp)
assert result['status'] == 'API_PRICE_PREVIEW_ONLY', result
assert result['rakuten_unit_price_yen'] == 110.67
assert result['yahoo_unit_price_yen'] == 122.67
assert expansion_price_preview([row],[dict(hit,name=hit['name'].replace('3袋','2袋'))],spec,stamp)['status'] == 'NOT_COMPARABLE'
"""
        result = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).resolve().parent,
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)


    def test_reviewed_curry_probe_exact_sku_and_no_publication(self):
        from yahoo_pack_rice_probe import reviewed_curry_probe
        base = "https://ck.jp.ap.valuecommerce.com/servlet/referral"
        config = base+"?sid=3790012&pid=456&vc_url="
        row = {"id":"kurashikenkou:10214315","name":"【10袋セット】カレー レトルト カゴメ KAGOME 大豆ミートのキーマカレー 中辛 180g 10袋セット",
               "price":3480,"shipping_status":"included","postage_included":True,
               "quantity":{"unit_weight_g":180,"total_weight_g":1800,"count":10},
               "url":"https://hb.afl.rakuten.co.jp/hgc/test/?"+urlencode({"pc":"https://item.rakuten.co.jp/kurashikenkou/7251288/"})}
        catalog={"categories":{"retort-curry":{"included":[row]}}}
        hit={"code":"takuhaibin_7251288","janCode":"4901306040768",
             "name":"キーマカレー レトルト 大豆ミート 大豆 カレー 180g 10個 カゴメ プラントベース 中辛 レトルトカレー まとめ買い",
             "price":4380,"condition":"new","inStock":True,"shipping":{"code":2,"name":"送料無料"},"priceLabel":{"taxable":True},
             "url":base+"?"+urlencode({"sid":"3790012","pid":"456","vc_url":"https://store.shopping.yahoo.co.jp/takuhaibin/7251288.html"})}
        def run(hits, data=catalog, ad=config):
            def request(jan, key, affiliate_prefix=None, query=None):
                self.assertIsNone(jan)
                self.assertEqual(query,"7251288")
                return hits
            return reviewed_curry_probe(data,"test-client",ad,request)
        result=run([hit])
        self.assertEqual(result["status"],"REVIEWED_LISTING_CANDIDATE",result)
        self.assertEqual(result["api_calls"],1)
        self.assertEqual(result["count"],10)
        self.assertFalse(result["publish_allowed"])
        self.assertTrue(result["shipping_review_required"])
        for change in ({"janCode":"wrong"},{"name":hit["name"].replace("10個","5個")},
                       {"name":hit["name"].replace("中辛","辛口")},{"shipping":{"code":1}},
                       {"description":"沖縄は別途送料3000円"},{"inStock":False},
                       {"url":hit["url"].replace("sid=3790012","sid=3790024")}):
            self.assertEqual(run([dict(hit,**change)])["status"],"NOT_COMPARABLE")
        self.assertEqual(run([hit,hit])["reason"],"YAHOO_EXACT_SKU_MISSING_OR_AMBIGUOUS")
        self.assertEqual(run([hit],ad=config.replace("3790012","3790024"))["api_calls"],0)


    def test_automatic_jan_hint_and_review_only_discovery(self):
        from yahoo_pack_rice_probe import merchant_jan_hint, automatic_jan_report
        self.assertEqual(merchant_jan_hint("sku-4901777062702-06"),"4901777062702")
        self.assertIsNone(merchant_jan_hint("4901777062703"))
        self.assertIsNone(merchant_jan_hint("10000076"))
        self.assertIsNone(merchant_jan_hint("4901777062702-4967576631877"))
        self.assertIsNone(merchant_jan_hint("14901777062702"))
        base="https://ck.jp.ap.valuecommerce.com/servlet/referral"
        config=base+"?sid=3790012&pid=456&vc_url="
        # Use a synthetic GTIN for discovery; the old real one is now in the verified registry.
        jan="4900000005127"
        name="サントリー 天然水 2L×6本"
        row={"id":"shop:1","name":name,"price":1200,"shipping_status":"included",
             "postage_included":True,"quantity":{"unit_volume_ml":2000,"total_volume_ml":12000,"count":6},
             "url":"https://hb.afl.rakuten.co.jp/hgc/test/?"+urlencode({"pc":"https://item.rakuten.co.jp/shop/"+jan+"/"})}
        data={"categories":{"mineral-water":{"included":[row, row, dict(row,id="shop:2",name=name+" 選べる")]}}}
        hit={"code":"other_abc","janCode":jan,"name":name,"price":1100,"condition":"new",
             "inStock":True,"shipping":{"code":2,"name":"送料無料"},"priceLabel":{"taxable":True},
             "url":base+"?"+urlencode({"sid":"3790012","pid":"456","vc_url":"https://store.shopping.yahoo.co.jp/other/abc.html"})}
        calls=[]
        def request(j,key,**kwargs):
            calls.append(j)
            return [hit,dict(hit,code="other_wrong",name=name.replace("6本","12本")),
                    dict(hit,code="other_wrongjan",janCode="wrong"),
                    dict(hit,code="other_badship",description="沖縄は別途送料"),
                    dict(hit,code="other_duplicate"),dict(hit,code="other_duplicate")]
        report=automatic_jan_report(data,"test-client",config,request,pause=lambda n:None)
        self.assertFalse(report["publish_allowed"])
        self.assertEqual(report["eligible_new_jan_hints"],1)
        self.assertEqual(calls,[jan])
        result=report["seeds"][jan]
        self.assertEqual(result["rakuten_listings"],1)
        self.assertEqual(result["pair_candidates"],1)
        self.assertEqual(result["pairs"][0]["identity"],"jan_hint_requires_independent_review")
        self.assertEqual(result["pairs"][0]["yahoo_sku"],"other_abc")
        self.assertEqual(automatic_jan_report(data,"test-client",config,request,limit=0)["api_calls"],0)
        self.assertEqual(automatic_jan_report(data,"test-client",config.replace("3790012","3790024"),request)["api_calls"],0)


    def test_automatic_jan_rotation_preserves_unsearched_and_failed_history(self):
        from yahoo_pack_rice_probe import automatic_jan_report, load_jan_history
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import json
        config="https://ck.jp.ap.valuecommerce.com/servlet/referral?sid=3790012&pid=456&vc_url="
        def row(jan,idx,name,ml):
            return {"id":f"shop:{idx}","name":name,"price":1200,"shipping_status":"included",
                    "postage_included":True,"quantity":{"unit_volume_ml":ml,"total_volume_ml":ml*6,"count":6},
                    "url":"https://hb.afl.rakuten.co.jp/hgc/test/?"+urlencode({"pc":"https://item.rakuten.co.jp/shop/"+jan+"/"})}
        older="4967576631877"
        new="4900000005127"
        data={"categories":{"mineral-water":{"included":[row(older,1,"アイリス 富士山の天然水 ラベルレス 2L×6本",2000),
                                                             row(new,2,"サントリー 天然水 2L×6本",2000)]}}}
        calls=[]
        def request(jan,*args,**kwargs):
            calls.append(jan)
            raise RuntimeError("API unavailable")
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"history.json"
            history=load_jan_history(path)
            self.assertIn(older,history)
            self.assertNotIn(new,history)
            result=automatic_jan_report(data,"test-client",config,request,limit=1,pause=lambda n:None,history=history)
            self.assertEqual(calls,[new])
            self.assertEqual(result["unqueried_jan_hints"],[older])
            self.assertEqual(history[new]["status"],"UNAVAILABLE")
            self.assertFalse(result["publish_allowed"])
            path.write_text(json.dumps(history),encoding="utf-8")
            loaded=load_jan_history(path)
            self.assertIn(new,loaded)
            automatic_jan_report(data,"test-client",config,request,limit=1,pause=lambda n:None,history=loaded)
            self.assertEqual(calls,[new,older])
            self.assertEqual(loaded[older]["status"],"UNAVAILABLE")
