import sys
import unittest
from pathlib import Path
from datetime import datetime, timezone, timedelta
from urllib.parse import urlencode
from dataclasses import replace

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from marketplace_comparison import collect_pair, collect_expansion_pair, render_pair, render_category_pairs
import marketplace_comparison
from yahoo_pack_rice_probe import EXPANSION
from build_site import CATEGORIES, category_page, normalize_item_with_reason, reviewed_pair_candidates
import build_site
from unittest.mock import patch
from validate_generated_site import PageAudit

class MarketplaceComparisonTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.stamp = self.now.isoformat()
        self.config = "https://ck.jp.ap.valuecommerce.com/servlet/referral?sid=3790012&pid=456&vc_url="
        self.target = "https://store.shopping.yahoo.co.jp/likaman/950871-16.html"
        name = "サトウのごはん 銀シャリ (200g×5食)×16袋"
        self.row = {"id":"likaman:10040020","name":name,"price":16300,
                    "shipping_status":"included","postage_included":True,
                    "quantity":{"unit_weight_g":200,"count":80,"total_weight_g":16000,"component_counts":[5,16]},
                    "url":"https://hb.afl.rakuten.co.jp/hgc/test/?" + urlencode({"pc":"https://item.rakuten.co.jp/likaman/950871-16/"})}
        self.hit = {"code":"likaman_950871-16","janCode":"4973360566850","name":name,
                    "condition":"new","inStock":True,"shipping":{"code":2,"name":"送料無料"},
                    "price":16100,"priceLabel":{"taxable":True},
                    "url":"https://ck.jp.ap.valuecommerce.com/servlet/referral?" + urlencode({"sid":"3790012","pid":"456","vc_url":self.target})}

    def pair(self, hit=None, **kw):
        return collect_pair([self.row], self.stamp, "test-client", self.config, approved=True,
                            request=lambda *a,**k:[self.hit if hit is None else hit], now=self.now, **kw)

    def test_default_never_calls_api(self):
        def unexpected(*a, **k):
            self.fail("must not contact API")
        self.assertIsNone(collect_pair([self.row], self.stamp, "test-client", self.config, request=unexpected))
        self.assertEqual(render_pair(None), "")

    def test_wrong_site_id_is_rejected_before_network(self):
        def unexpected(*a, **k):
            self.fail("wrong site must not contact API")
        self.assertIsNone(collect_pair([self.row], self.stamp, "test-client",
                                      self.config.replace("3790012", "3790024"),
                                      approved=True, request=unexpected, now=self.now))

    def test_verified_pair_price_tracking_and_expiry(self):
        pair = self.pair()
        self.assertIsNotNone(pair)
        output = render_pair(pair, self.now)
        for value in ("16,300円", "16,100円", "203.75円", "201.25円", "200円安い",
                      'data-affiliate="yahoo"', 'data-affiliate="rakuten"', 'data-price-expiry=', "最終支払額"):
            self.assertIn(value, output)
        audit = PageAudit(); audit.feed(output)
        self.assertFalse(audit.affiliate_errors)
        self.assertEqual(render_pair(pair, self.now+timedelta(hours=49)), "")
        self.assertIn("同額", render_pair(replace(pair, yahoo_price=16300), self.now))
        self.assertIn("楽天市場の掲載価格が", render_pair(replace(pair, yahoo_price=16400), self.now))

    def test_wrong_destination_or_shipping_never_renders(self):
        for hit in (dict(self.hit,url=self.hit["url"].replace("pid=456","pid=789")),
                    dict(self.hit,description="北海道は別途送料"),
                    dict(self.hit,inStock=False)):
            self.assertIsNone(self.pair(hit))

    def test_category_integration_is_scoped(self):
        pair = self.pair()
        rice = next(c for c in CATEGORIES if c["id"]=="pack-rice")
        pasta = next(c for c in CATEGORIES if c["id"]=="pasta")
        self.assertIn('id="marketplace-comparison"', category_page(rice, [], [], self.now, marketplace_pair=pair))
        self.assertNotIn('id="marketplace-comparison"', category_page(rice, [], [], self.now))
        self.assertNotIn('id="marketplace-comparison"', category_page(pasta, [], [], self.now, marketplace_pair=pair))


    def test_expansion_pair_collection_render_and_fail_closed(self):
        for spec, name, jan, unit, price, unit_price in (
            (EXPANSION[0], "ディチェコ No.12 500g×24袋", "", "100g", 8980, "74.83"),
            (EXPANSION[1], "ハルナウォーター 安曇野の自然が育んだ天然水 2L×12本", "4510892001338", "1L", 1836, "76.50"),
            (EXPANSION[2], "カルビー フルグラ 700g×6袋", "4901330748296", "100g", 5200, "123.81"),
        ):
            with self.subTest(category=spec[0]):
                store, sku = spec[3].split("_",1)
                row = dict(self.row, id=spec[1], name=name, price=price,
                           quantity={spec[8]:spec[9],spec[10]:spec[11],"count":spec[12]},
                           url="https://hb.afl.rakuten.co.jp/hgc/test/?" + urlencode({"pc":"https://item.rakuten.co.jp"+spec[2]}))
                hit = dict(self.hit, code=spec[3], name=name, janCode=jan, price=price,
                           url="https://ck.jp.ap.valuecommerce.com/servlet/referral?" + urlencode({"sid":"3790012","pid":"456","vc_url":f"https://store.shopping.yahoo.co.jp/{store}/{sku}.html"}))
                def collect(rows=None,hits=None,stamp=None):
                    return collect_expansion_pair(spec[0], [row] if rows is None else rows,
                        self.stamp if stamp is None else stamp, "test-client", self.config, approved=True,
                        request=lambda *a,**k:[hit] if hits is None else hits, now=self.now)
                pair = collect()
                self.assertIsNotNone(pair)
                output = render_pair(pair,self.now)
                self.assertIn(f"{unit} {unit_price}円",output)
                self.assertIn(f'data-category="{spec[0]}"',output)
                self.assertIn("同額",output)
                audit = PageAudit(); audit.feed(output)
                self.assertFalse(audit.affiliate_errors)
                bad = PageAudit(); bad.feed(output.replace(spec[3],"wrong_sku"))
                self.assertTrue(bad.affiliate_errors)
                category = next(c for c in CATEGORIES if c["id"] == spec[0])
                self.assertIn('id="marketplace-comparison"',category_page(category,[],[],self.now,marketplace_pair={spec[0]:pair}))
                self.assertIsNone(collect(hits=[hit,hit]))
                self.assertIsNone(collect(hits=[dict(hit, description="沖縄は別途送料")]))
                self.assertIsNone(collect(hits=[dict(hit, url=hit["url"].replace("pid=456","pid=789"))]))
                self.assertIsNone(collect(rows=[dict(row,quantity=dict(row["quantity"],count=1))]))
                self.assertIsNone(collect(stamp=(self.now-timedelta(hours=49)).isoformat()))
                if spec[0] in {"mineral-water", "granola"}:
                    self.assertIsNone(collect(hits=[dict(hit,janCode="wrong")]))
                if spec[0] == "granola":
                    self.assertIsNone(collect(hits=[dict(hit,name=name+" 糖質オフ")]))
                    self.assertIsNone(collect(hits=[dict(hit,name=name+" 別フレーバー")]))


    def test_carbonated_exact_case_and_independent_content_quantity(self):
        spec = next(s for s in EXPANSION if s[0] == "carbonated-water")
        name = "チェリオ ラベルレス 強炭酸水 1L 24本(12本×2ケース) シリカ32～38mg/L 1000ml 1,000ml 1リットル"
        row = dict(self.row, id=spec[1], name=name, price=2862,
                   quantity={"unit_volume_ml":1000,"total_volume_ml":24000,"count":24},
                   url="https://hb.afl.rakuten.co.jp/hgc/test/?"+urlencode({"pc":"https://item.rakuten.co.jp"+spec[2]}))
        title = "炭酸水 1L 24本 2ケース シリカ32〜38mg/L ラベルレス チェリオ 強炭酸水 GLY"
        hit = dict(self.hit, code=spec[3], name=title, janCode="4902179119247", price=2592,
                   description="品名:天然水 強炭酸水 内容量:1000ml×24本",
                   url="https://ck.jp.ap.valuecommerce.com/servlet/referral?"+urlencode({"sid":"3790012","pid":"456","vc_url":"https://store.shopping.yahoo.co.jp/whisky/918488-2.html"}))
        def collect(h):
            return collect_expansion_pair("carbonated-water",[row],self.stamp,"test-client",self.config,
                       approved=True,request=lambda *a,**k:[h],now=self.now)
        pair = collect(hit)
        self.assertIsNotNone(pair)
        output = render_pair(pair,self.now)
        self.assertIn("1L 119.25円",output)
        self.assertIn("1L 108.00円",output)
        audit = PageAudit(); audit.feed(output)
        self.assertFalse(audit.affiliate_errors)
        for change in (
            {"name":title.replace("24本","24本×2ケース")},
            {"name":title.replace("24本","12本")},
            {"name":title+" 500ml"},
            {"name":title+" レモン"},
            {"name":title.replace("2ケース","3ケース")},
            {"description":"内容量:1000ml×12本"},
            {"description":"内容量:500ml×24本"},
            {"description":""},
            {"janCode":"wrong"},
            {"shipping":{"code":1}},
        ):
            with self.subTest(change=change):
                self.assertIsNone(collect(dict(hit,**change)))


    def test_oatmeal_reviewed_cross_store_three_pack(self):
        spec = next(s for s in EXPANSION if s[0] == "oatmeal")
        name = "アリサン 有機オートミール 1kg 3個セット C35L ALISHAN 1000g 乳製品不使用 ベジタリアン"
        row = dict(self.row, id=spec[1], name=name, price=3320,
                   quantity={"unit_weight_g":1000,"total_weight_g":3000,"count":3},
                   url="https://hb.afl.rakuten.co.jp/hgc/test/?"+urlencode({"pc":"https://item.rakuten.co.jp"+spec[2]}))
        title = "アリサン オーガニック オートミール 1kg 3袋 ロールドオーツ 有機 安い"
        hit = dict(self.hit,code=spec[3],name=title,janCode="4532416700022",price=3680,
                   url="https://ck.jp.ap.valuecommerce.com/servlet/referral?"+urlencode({"sid":"3790012","pid":"456","vc_url":"https://store.shopping.yahoo.co.jp/sasaokaya/alishan-oatmeal-03.html"}))
        def collect(hits=None,rows=None):
            return collect_expansion_pair("oatmeal",[row] if rows is None else rows,self.stamp,"test-client",self.config,
                       approved=True,request=lambda *a,**k:[hit] if hits is None else hits,now=self.now)
        pair = collect()
        self.assertIsNotNone(pair)
        output = render_pair(pair,self.now)
        for term in ("3,320円","3,680円","100g 110.67円","100g 122.67円","360円安い","配送先別の送料込み総額ではありません"):
            self.assertIn(term,output)
        audit=PageAudit();audit.feed(output)
        self.assertFalse(audit.affiliate_errors)
        for change in ({"name":title.replace("3袋","2袋")},{"name":title+" クイック"},
                       {"name":title+" ×2セット"},{"janCode":"wrong"},{"shipping":{"code":1}},
                       {"description":"送料無料(遠方除く)"},{"inStock":False}):
            self.assertIsNone(collect(hits=[dict(hit,**change)]))
        self.assertIsNone(collect(hits=[hit,hit]))
        self.assertIsNone(collect(rows=[dict(row,shipping_status="extra_or_unknown",postage_included=False)]))


    def test_curry_listed_price_comparison_is_not_shipping_total(self):
        spec=next(s for s in EXPANSION if s[0]=="retort-curry")
        name="【10袋セット】カレー レトルト カゴメ KAGOME 大豆ミートのキーマカレー 中辛 180g 10袋セット"
        row=dict(self.row,id=spec[1],name=name,price=3480,
                 quantity={"unit_weight_g":180,"total_weight_g":1800,"count":10},
                 url="https://hb.afl.rakuten.co.jp/hgc/test/?"+urlencode({"pc":"https://item.rakuten.co.jp"+spec[2]}))
        title="キーマカレー レトルト 大豆ミート 大豆 カレー 180g 10個 カゴメ プラントベース 中辛 レトルトカレー"
        hit=dict(self.hit,code=spec[3],name=title,janCode="4901306040768",price=4380,
                 url="https://ck.jp.ap.valuecommerce.com/servlet/referral?"+urlencode({"sid":"3790012","pid":"456","vc_url":"https://store.shopping.yahoo.co.jp/takuhaibin/7251288.html"}))
        def collect(hits=None,rows=None):
            return collect_expansion_pair("retort-curry",[row] if rows is None else rows,self.stamp,"test-client",self.config,
                   approved=True,request=lambda *a,**k:[hit] if hits is None else hits,now=self.now)
        pair=collect()
        self.assertIsNotNone(pair)
        output=render_pair(pair,self.now)
        for term in ("3,480円","4,380円","1食 348.00円","1食 438.00円","900円安い","送料要確認・商品価格のみの比較","最安店は確定していません"):
            self.assertIn(term,output)
        self.assertEqual(output.count('data-shipping="extra_or_unknown"'),2)
        self.assertNotIn("税込掲載価格・送料無料フラグで比較",output)
        audit=PageAudit();audit.feed(output)
        self.assertFalse(audit.affiliate_errors)
        for change in ({"name":title.replace("10個","5個")},{"name":title.replace("中辛","辛口")},
                       {"janCode":"wrong"},{"shipping":{"code":1}},{"description":"沖縄は別途送料3000円"},{"inStock":False}):
            self.assertIsNone(collect(hits=[dict(hit,**change)]))
        self.assertIsNone(collect(hits=[hit,hit]))
        unknown_row = dict(row,shipping_status="extra_or_unknown",postage_included=False)
        unknown_pair = collect(rows=[unknown_row])
        self.assertIsNotNone(unknown_pair)
        self.assertEqual(render_pair(unknown_pair,self.now).count('data-shipping="extra_or_unknown"'),2)
        self.assertIsNone(collect(rows=[dict(unknown_row, postage_included=True)]))
        self.assertIsNone(collect(rows=[dict(unknown_row, id="other:10214315")]))
        self.assertIsNone(collect(rows=[dict(unknown_row, quantity={"unit_weight_g":180,"total_weight_g":900,"count":5})]))
        self.assertIsNone(collect(rows=[unknown_row,unknown_row]))
        curry = next(c for c in CATEGORIES if c["id"] == "retort-curry")
        normalized, reason = normalize_item_with_reason(
            dict(itemName=name, itemPrice=3480, itemCode=spec[1],
                 shopName="test", affiliateUrl=row["url"], postageFlag=0), curry)
        self.assertIsNone(reason)
        self.assertEqual(normalized["shipping_status"], "extra_or_unknown")
        self.assertFalse(normalized["postage_included"])


    def test_curry_candidate_is_independent_of_ranking_cap(self):
        category = next(c for c in CATEGORIES if c["id"] == "retort-curry")
        name = "【10袋セット】カレー レトルト カゴメ KAGOME 大豆ミートのキーマカレー 中辛 180g 10袋セット"
        target = dict(itemName=name, itemPrice=3480, itemCode="kurashikenkou:10214315",
                      shopName="test", affiliateUrl="https://hb.afl.rakuten.co.jp/hgc/test/?"+urlencode({"pc":"https://item.rakuten.co.jp/kurashikenkou/7251288/"}), postageFlag=0)
        cheaper = [dict(target, itemCode=f"shop:{i}", shopName=f"shop{i}", itemPrice=1000+i, postageFlag=1) for i in range(20)]
        candidates = {}
        with patch.object(build_site, "fetch", return_value=cheaper+[target]), patch.object(build_site.time, "sleep"):
            included, other, _ = build_site.collect(category, comparison_candidates=candidates)
        self.assertEqual(len(other),20)
        self.assertNotIn(target["itemCode"],[x["id"] for x in included+other])
        self.assertEqual([x["id"] for x in candidates["retort-curry"]],[target["itemCode"]])
        rows, source = reviewed_pair_candidates(category,candidates["retort-curry"],lambda q:self.fail("unnecessary API call"))
        self.assertEqual(source,"CATEGORY_SEARCH")
        self.assertFalse(rows[0]["postage_included"])
        calls = []
        def lookup(query):
            calls.append(query)
            return [target, cheaper[0]]
        rows, source = reviewed_pair_candidates(category,[],lookup)
        self.assertEqual(calls,["7251288"])
        self.assertEqual(source,"SKU_SEARCH")
        self.assertEqual([x["id"] for x in rows],[target["itemCode"]])
        self.assertFalse(rows[0]["postage_included"])
        self.assertEqual(reviewed_pair_candidates(category,[],lambda q:[]),([],"SKU_NOT_RETURNED_OR_REJECTED"))
        self.assertEqual(reviewed_pair_candidates(category,[],lambda q:[dict(target,itemPrice=0)]),([],"SKU_NOT_RETURNED_OR_REJECTED"))


    def test_chicken_noodle_reviewed_price_only_pair(self):
        spec = next(s for s in EXPANSION if s[0] == "bag-noodles")
        name = "日清食品 チキンラーメン 5食パック(85g×5食)×6袋"
        row = dict(self.row,id=spec[1],name=name,price=3780,quantity={"count":30},
                   shipping_status="extra_or_unknown",postage_included=False,
                   url="https://hb.afl.rakuten.co.jp/hgc/test/?"+urlencode({"pc":"https://item.rakuten.co.jp"+spec[2]}))
        title = "日清 チキンラーメン ( 5食入×6セット )"
        hit = dict(self.hit,code=spec[3],name=title,janCode="4902105051108",price=4051,
                   url="https://ck.jp.ap.valuecommerce.com/servlet/referral?"+urlencode({"sid":"3790012","pid":"456","vc_url":"https://store.shopping.yahoo.co.jp/soukai/617082.html"}))
        def collect(hits=None,rows=None):
            return collect_expansion_pair("bag-noodles",[row] if rows is None else rows,self.stamp,"test-client",self.config,
                   approved=True,request=lambda *a,**k:[hit] if hits is None else hits,now=self.now)
        pair = collect()
        self.assertIsNotNone(pair)
        output = render_pair(pair,self.now)
        for term in ("3,780円","4,051円","1食 126.00円","1食 135.03円","271円安い","送料要確認・商品価格のみの比較"):
            self.assertIn(term,output)
        self.assertEqual(output.count('data-shipping="extra_or_unknown"'),2)
        audit = PageAudit(); audit.feed(output)
        self.assertFalse(audit.affiliate_errors)
        for change in ({"name":title.replace("6セット","3セット")},{"name":title+" ミニ"},{"name":title+" 80g"},{"janCode":"wrong"},{"shipping":{"code":1}},{"inStock":False}):
            self.assertIsNone(collect(hits=[dict(hit,**change)]))
        self.assertIsNone(collect(hits=[hit,hit]))
        self.assertIsNone(collect(rows=[dict(row,quantity={"count":15})]))
        category = next(c for c in CATEGORIES if c["id"] == "bag-noodles")
        normalized, reason = normalize_item_with_reason(dict(itemName=name,itemPrice=3780,itemCode=spec[1],
            shopName="test",affiliateUrl=row["url"],postageFlag=0),category)
        self.assertIsNone(reason)
        self.assertFalse(normalized["postage_included"])


    def test_seafood_cup_noodle_reviewed_price_only_pair(self):
        spec = next(s for s in EXPANSION if s[0] == "cup-noodles")
        name = "カップヌードル シーフードヌードル×20個"
        row = dict(self.row,id=spec[1],name=name,price=4700,quantity={"count":20},
                   shipping_status="extra_or_unknown",postage_included=False,
                   url="https://hb.afl.rakuten.co.jp/hgc/test/?"+urlencode({"pc":"https://item.rakuten.co.jp"+spec[2]}))
        hit = dict(self.hit,code=spec[3],name=name,janCode="49698633",price=5200,
                   url="https://ck.jp.ap.valuecommerce.com/servlet/referral?"+urlencode({"sid":"3790012","pid":"456","vc_url":"https://store.shopping.yahoo.co.jp/kusuriaoki-happy/60000000000169.html"}))
        def collect(hits=None,rows=None):
            return collect_expansion_pair("cup-noodles",[row] if rows is None else rows,self.stamp,"test-client",self.config,
                   approved=True,request=lambda *a,**k:[hit] if hits is None else hits,now=self.now)
        pair = collect()
        self.assertIsNotNone(pair)
        output = render_pair(pair,self.now)
        for term in ("4,700円","5,200円","1食 235.00円","1食 260.00円","500円安い","送料要確認・商品価格のみの比較","注文数の上限"):
            self.assertIn(term,output)
        self.assertEqual(output.count('data-shipping="extra_or_unknown"'),2)
        audit = PageAudit(); audit.feed(output)
        self.assertFalse(audit.affiliate_errors)
        for change in ({"name":name.replace("20個","12個")},{"name":name+" ビッグ"},{"name":name+" 70g"},{"janCode":"wrong"},{"shipping":{"code":1}},{"inStock":False}):
            self.assertIsNone(collect(hits=[dict(hit,**change)]))
        self.assertIsNone(collect(hits=[hit,hit]))
        self.assertIsNone(collect(rows=[dict(row,quantity={"count":12})]))
        category = next(c for c in CATEGORIES if c["id"] == "cup-noodles")
        normalized, reason = normalize_item_with_reason(dict(itemName=name,itemPrice=4700,itemCode=spec[1],
            shopName="test",affiliateUrl=row["url"],postageFlag=0),category)
        self.assertIsNone(reason)
        self.assertFalse(normalized["postage_included"])


    def test_rice_manufacturer_blend_pair(self):
        spec = next(s for s in EXPANSION if s[0] == "rice")
        name = "糖質オフ 無洗米 金芽米 ハイセレクト 9kg(4.5kg×2袋) 国内産10割 ブレンド米 工場直送 玄米の栄養を残した白米 きんめまい 国産玄米 冷めても美味しい お弁当"
        title = "公式ストア【玄米の栄養を残したごはん｜無洗米】金芽米ハイセレクト 9kg (4.5kg×2袋) 送料無料 国産 お米 白米 東洋ライス直送"
        row = dict(self.row,id=spec[1],name=name,price=6800,quantity={"unit_weight_g":4500,"total_weight_g":9000,"count":2},
                   url="https://hb.afl.rakuten.co.jp/hgc/test/?"+urlencode({"pc":"https://item.rakuten.co.jp"+spec[2]}))
        hit = dict(self.hit,code=spec[3],name=title,price=6900,
                   url="https://ck.jp.ap.valuecommerce.com/servlet/referral?"+urlencode({"sid":"3790012","pid":"456","vc_url":"https://store.shopping.yahoo.co.jp/toyorice/1000370900.html"}))
        def collect(hits=None,rows=None):
            return collect_expansion_pair("rice",[row] if rows is None else rows,self.stamp,"test-client",self.config,
                   approved=True,request=lambda *a,**k:[hit] if hits is None else hits,now=self.now)
        pair = collect()
        self.assertIsNotNone(pair)
        output = render_pair(pair,self.now)
        for term in ("6,800円","6,900円","1kg 755.56円","1kg 766.67円","100円安い","産地・年産が変わる場合"):
            self.assertIn(term,output)
        audit = PageAudit(); audit.feed(output)
        self.assertFalse(audit.affiliate_errors)
        for change in ({"name":title.replace("9kg","10kg")},{"name":title.replace("無洗米","玄米")},{"name":title+" 玄米"},{"name":title+" 国産玄米"},{"name":title+" ロウカット玄米"},{"name":title+" 令和8年産"},{"name":title.replace("ハイセレクト","ベストセレクト")},{"name":title.replace("国産","外国産")},{"name":title+" 外国産ブレンド"},{"name":title+" 輸入米"},{"shipping":{"code":1}},{"inStock":False}):
            with self.subTest(change=change):
                self.assertIsNone(collect(hits=[dict(hit,**change)]))
        self.assertIsNone(collect(hits=[hit,hit]))
        self.assertIsNone(collect(rows=[dict(row,quantity={"unit_weight_g":4500,"total_weight_g":4500,"count":1})]))
        self.assertIsNone(collect(rows=[dict(row,name=name+" 玄米")]))
        self.assertIsNone(collect(rows=[dict(row,name=name.replace("玄米の栄養を残した白米", ""))]))


    def test_carbonated_reviewed_candidate_retained_and_fallback_bounded(self):
        category = next(c for c in CATEGORIES if c["id"] == "carbonated-water")
        spec = next(s for s in EXPANSION if s[0] == "carbonated-water")
        name = "チェリオ ラベルレス 強炭酸水 1L×24本"
        target = dict(itemName=name, itemPrice=2862, itemCode=spec[1], shopName="reviewed",
            affiliateUrl="https://hb.afl.rakuten.co.jp/hgc/test/?"+urlencode({"pc":"https://item.rakuten.co.jp"+spec[2]}), postageFlag=0)
        cheaper = [dict(target,itemCode=f"shop:{i}",shopName=f"shop{i}",itemPrice=1000+i) for i in range(30)]
        candidates = {}
        with patch.object(build_site,"fetch",return_value=cheaper+[target]), patch.object(build_site.time,"sleep"):
            included, other, _ = build_site.collect(category, comparison_candidates=candidates)
        self.assertEqual(len(included),30)
        self.assertNotIn(spec[1],[x["id"] for x in included+other])
        self.assertEqual([x["id"] for x in candidates["carbonated-water"]],[spec[1]])
        rows, source = reviewed_pair_candidates(category,candidates["carbonated-water"],lambda q:self.fail("unexpected query"),allow_fallback=False)
        self.assertEqual(source,"CATEGORY_SEARCH")
        self.assertTrue(rows[0]["postage_included"])
        self.assertEqual(reviewed_pair_candidates(category,[],lambda q:self.fail("budget exceeded"),allow_fallback=False),([],"FALLBACK_BUDGET_EXHAUSTED"))
        calls=[]
        def lookup(q):
            calls.append(q)
            return [target,cheaper[0]]
        rows, source = reviewed_pair_candidates(category,[],lookup)
        self.assertEqual(calls,["918488-2"])
        self.assertEqual(source,"SKU_SEARCH")
        self.assertEqual([x["id"] for x in rows],[spec[1]])
        # New categories may begin with Rakuten-only comparisons. Never require
        # a fabricated Yahoo match just to satisfy catalog coverage.
        self.assertEqual(set(build_site.REVIEWED_LOOKUPS),
                         {c["id"] for c in CATEGORIES} - {"dried-wakame","dry-udon","cake-flour","dry-somen"})
        self.assertNotIn("dry-somen", marketplace_comparison.PAIR_SPECS)
        self.assertNotIn("dry-somen", {spec[0] for spec in EXPANSION})
        somen = next(c for c in CATEGORIES if c["id"] == "dry-somen")
        self.assertEqual(reviewed_pair_candidates(somen, [], lambda q: self.fail("unexpected SKU query")), ([], "NOT_APPLICABLE"))
        self.assertNotIn("cake-flour", marketplace_comparison.PAIR_SPECS)
        self.assertNotIn("cake-flour", {spec[0] for spec in EXPANSION})
        flour = next(c for c in CATEGORIES if c["id"] == "cake-flour")
        self.assertEqual(reviewed_pair_candidates(flour, [], lambda q: self.fail("unexpected SKU query")), ([], "NOT_APPLICABLE"))
        self.assertNotIn("dry-udon", marketplace_comparison.PAIR_SPECS)
        self.assertNotIn("dry-udon", {spec[0] for spec in EXPANSION})
        udon = next(c for c in CATEGORIES if c["id"] == "dry-udon")
        self.assertEqual(reviewed_pair_candidates(udon, [], lambda q: self.fail("unexpected SKU query")), ([], "NOT_APPLICABLE"))
        self.assertNotIn("dried-wakame", marketplace_comparison.PAIR_SPECS)
        self.assertNotIn("dried-wakame", {spec[0] for spec in EXPANSION})
        wakame = next(c for c in CATEGORIES if c["id"] == "dried-wakame")
        rows, _ = reviewed_pair_candidates(
            wakame, [], lambda q: self.fail("unreviewed category must not query a SKU"))
        self.assertEqual(rows, [])
        self.assertEqual(build_site.REVIEWED_FALLBACK_LIMIT,3)


    def test_multiple_reviewed_cards_preserve_primary_and_expire_independently(self):
        primary = self.pair()
        key = "test-iris-24"
        rtarget = "https://item.rakuten.co.jp/test-shop/iris24/"
        secondary = replace(primary, listing_key=key, rakuten_price=3600, yahoo_price=3480,
            rakuten_url="https://hb.afl.rakuten.co.jp/hgc/test/?"+urlencode({"pc":rtarget}),
            yahoo_url="https://ck.jp.ap.valuecommerce.com/servlet/referral?"+urlencode({"sid":"3790012","pid":"456","vc_url":"https://store.shopping.yahoo.co.jp/test-shop/iris24.html"}))
        # Synthetic fixture only, not a verified production offer.
        registry={key:("pack-rice",("アイリス テスト用24食","24食セット",24,"1食","per_serving","test-shop:1","test-shop_iris24"),rtarget)}
        self.assertEqual(render_pair(secondary,self.now),"")
        with patch.object(marketplace_comparison,"ADDITIONAL_PAIR_SPECS",registry):
            output=render_category_pairs("pack-rice",[secondary,primary,secondary],self.now)
            self.assertEqual(output.count('id="marketplace-comparison"'),1)
            self.assertEqual(output.count('id="marketplace-comparison-test-iris-24"'),1)
            self.assertEqual(output.count('data-marketplace-pair '),2)
            self.assertEqual(output.count('data-affiliate="yahoo"'),2)
            self.assertIn("1食 145.00円",output)
            self.assertIn("1食 150.00円",output)
            audit=PageAudit();audit.feed(output)
            self.assertFalse(audit.affiliate_errors)
            bad=PageAudit();bad.feed(output.replace('data-pair-key="test-iris-24"','data-pair-key="unknown"'))
            self.assertTrue(bad.affiliate_errors)
            expired=replace(primary,rakuten_checked=(self.now-timedelta(hours=49)).isoformat())
            self.assertNotIn('id="marketplace-comparison"',render_category_pairs("pack-rice",[expired,secondary],self.now))
            self.assertIn('id="marketplace-comparison-test-iris-24"',render_category_pairs("pack-rice",[expired,secondary],self.now))
            self.assertEqual(render_pair(replace(secondary,yahoo_url=secondary.yahoo_url.replace("iris24.html","wrong.html")),self.now),"")
            self.assertEqual(render_pair(replace(secondary,rakuten_url=secondary.rakuten_url.replace("iris24","wrong")),self.now),"")
            self.assertEqual(render_category_pairs("pasta",[primary,secondary],self.now),"")
            page=category_page(next(c for c in CATEGORIES if c["id"]=="pack-rice"),[],[],self.now,marketplace_pair={"pack-rice":[primary,secondary]})
            self.assertIn('id="marketplace-comparison-test-iris-24"',page)


    def test_collect_wilkinson_exact_case_price_only(self):
        key = "wilkinson-label-free-500ml-24"
        name = "ウィルキンソン タンサン ラベルレスボトル(500ml×24本入)【ウィルキンソン】[炭酸水 炭酸]"
        row = dict(self.row,id="rakuten24:11109860",name=name,price=2307,
                   quantity={"unit_volume_ml":500,"total_volume_ml":12000,"count":24},
                   url="https://hb.afl.rakuten.co.jp/hgc/test/?"+urlencode({"pc":"https://item.rakuten.co.jp/rakuten24/4514603420906/"}))
        hit = dict(self.hit,code="soukai_4514603420906",janCode="4514603420906",
                   name="ウィルキンソン タンサン ラベルレスボトル ( 500ml×24本入 )/ ウィルキンソン ( 炭酸水 炭酸 )",
                   price=2280,shipping={"code":1,"name":"送料別"},
                   url="https://ck.jp.ap.valuecommerce.com/servlet/referral?"+urlencode({"sid":"3790012","pid":"456","vc_url":"https://store.shopping.yahoo.co.jp/soukai/4514603420906.html"}))
        calls=[]
        def collect(rows=None,hits=None,**kwargs):
            def request(jan,*args,**kw):
                calls.append(jan)
                return [hit] if hits is None else hits
            return marketplace_comparison.collect_additional_pair(key,[row] if rows is None else rows,
                kwargs.pop("checked_at",self.stamp),"test-client",kwargs.pop("config",self.config),
                approved=kwargs.pop("approved",True),request=request,now=self.now,**kwargs)
        pair=collect()
        self.assertIsNotNone(pair)
        self.assertEqual(calls,["4514603420906"])
        output=render_pair(pair,self.now)
        self.assertIn("2,307円",output)
        self.assertIn("2,280円",output)
        self.assertIn("1L 192.25円",output)
        self.assertIn("1L 190.00円",output)
        self.assertEqual(output.count('data-shipping="extra_or_unknown"'),2)
        self.assertIn("送料は未確定",output)
        audit=PageAudit();audit.feed(output)
        self.assertFalse(audit.affiliate_errors)
        for change in ({"janCode":"wrong"},{"name":hit["name"].replace("24本","48本")},
                       {"name":hit["name"]+" レモン"},{"name":hit["name"].replace("ラベルレス","")},
                       {"name":hit["name"]+" 2ケース"},{"name":hit["name"]+" 選べる"},
                       {"inStock":False},{"condition":"used"},{"priceLabel":{"taxable":False}},
                       {"description":"沖縄配送不可"},{"shipping":{"code":0}},
                       {"url":hit["url"].replace("sid=3790012","sid=3790024")}):
            with self.subTest(change=change):
                self.assertIsNone(collect(hits=[dict(hit,**change)]))
        self.assertIsNone(collect(hits=[hit,hit]))
        calls.clear()
        self.assertIsNone(collect(rows=[]))
        self.assertIsNone(collect(rows=[dict(row,quantity={"unit_volume_ml":500,"total_volume_ml":6000,"count":12})]))
        self.assertIsNone(collect(checked_at=(self.now-timedelta(hours=49)).isoformat()))
        self.assertIsNone(collect(approved=False))
        self.assertIsNone(collect(config=self.config.replace("3790012","3790024")))
        self.assertEqual(calls,[])


    def test_wilkinson_alternative_uses_same_jan_response(self):
        key = "wilkinson-label-free-500ml-24"
        name = "ウィルキンソン タンサン ラベルレスボトル(500ml×24本入)【ウィルキンソン】[炭酸水 炭酸]"
        row = dict(self.row,id="rakuten24:11109860",name=name,price=2307,
                   quantity={"unit_volume_ml":500,"total_volume_ml":12000,"count":24},
                   url="https://hb.afl.rakuten.co.jp/hgc/test/?"+urlencode({"pc":"https://item.rakuten.co.jp/rakuten24/4514603420906/"}))
        def offer(code,store,path,price):
            return dict(self.hit,code=code,janCode="4514603420906",name=name,price=price,
                        url="https://ck.jp.ap.valuecommerce.com/servlet/referral?"+urlencode({"sid":"3790012","pid":"456","vc_url":"https://store.shopping.yahoo.co.jp/"+store+"/"+path+".html"}))
        first=offer("soukai_4514603420906","soukai","4514603420906",2280)
        alt=dict(offer("caramelcafe_cot83665","caramelcafe","cot83665",3780),
                 name="WILKINSON ウィルキンソン タンサン ラベルレス 500ml 24本 83665 強炭酸水 無糖 水 箱買い ケース買い 備蓄 ストック 日本製 コストコ 直送")
        calls=[]
        def collect(hits):
            return marketplace_comparison.collect_additional_pair(key,[row],self.stamp,"test-client",self.config,approved=True,
                request=lambda jan,*a,**kw:(calls.append(jan) or hits),now=self.now)
        pair=collect([alt])
        self.assertIsNotNone(pair)
        self.assertEqual(pair.listing_key,key+"-caramel")
        self.assertEqual(calls,["4514603420906"])
        self.assertEqual(collect([first,alt]).listing_key,key)
        self.assertEqual(collect([first,first,alt]).listing_key,key+"-caramel")
        self.assertIsNone(collect([dict(alt,janCode="wrong")]))
        self.assertIsNone(collect([dict(alt,name=name+" レモン")]))
        self.assertIsNone(collect([alt,alt]))
        audit=PageAudit();audit.feed(render_pair(pair,self.now))
        self.assertFalse(audit.affiliate_errors)


    def test_iris_exact_3_by_8_case(self):
        key = "iris-low-temperature-180g-24"
        name = "低温製法米のおいしいごはん(3食入×8セット(1食180g))[パックご飯 180g 24食 パック米 レトルト 米]"
        yahoo_name = "低温製法米のおいしいごはん ( 3食入×8セット(1食180g) ) ( パックご飯 180g 24食 パック米 レトルト 米 )"
        row = dict(self.row,id="rakuten24:11284050",name=name,price=5436,
                   quantity={"unit_weight_g":180,"total_weight_g":4320,"count":24},
                   url="https://hb.afl.rakuten.co.jp/hgc/test/?"+urlencode({"pc":"https://item.rakuten.co.jp/rakuten24/4562403554567/"}))
        hit = dict(self.hit,code="soukai_4562403554567",janCode="4562403554567",name=yahoo_name,price=5436,
                   url="https://ck.jp.ap.valuecommerce.com/servlet/referral?"+urlencode({"sid":"3790012","pid":"456","vc_url":"https://store.shopping.yahoo.co.jp/soukai/4562403554567.html"}))
        calls=[]
        def collect(rows=None,hits=None):
            return marketplace_comparison.collect_additional_pair(key,[row] if rows is None else rows,
                self.stamp,"test-client",self.config,approved=True,
                request=lambda jan,*a,**kw:(calls.append(jan) or ([hit] if hits is None else hits)),now=self.now)
        pair=collect()
        self.assertIsNotNone(pair)
        self.assertEqual(calls,["4562403554567"])
        output=render_pair(pair,self.now)
        self.assertIn("3食×8セット",output)
        self.assertIn("1食 226.50円",output)
        self.assertIn("両モールの掲載価格は同額",output)
        self.assertEqual(output.count('data-shipping="extra_or_unknown"'),2)
        audit=PageAudit();audit.feed(output)
        self.assertFalse(audit.affiliate_errors)
        for title in (yahoo_name.replace("3食入×8セット","6食入×4セット"),
                      yahoo_name.replace("3食入×8セット(1食180g)","180g×24食"),
                      yahoo_name.replace("180g","200g"),yahoo_name+" 玄米",
                      yahoo_name+" 選べる",yahoo_name+" 2ケース"):
            self.assertIsNone(collect(hits=[dict(hit,name=title)]),title)
        self.assertIsNone(collect(hits=[dict(hit,janCode="4562403572691")]))
        self.assertIsNone(collect(hits=[hit,hit]))
        self.assertEqual(marketplace_comparison.ADDITIONAL_QUERY_LIMIT,4)


    def test_mineral_water_reviewed_cases(self):
        cases = [
            ("suntory-natural-water-2l-6","4901777062702","rakutensokuhaimart:10020882","shimiz_882953","shimiz/882953.html",
             "サントリー 天然水 2L*6本入 【サントリー天然水】 ミネラルウォーター",
             "サントリー天然水 PET 2L／6本",2000,6,1200),
            ("iris-natural-water-label-free-500ml-24","4562403563002","rakutensokuhaimart:10018617","sundrugec_4562403563002","sundrugec/4562403563002.html",
             "アイリス 富士山の天然水 ラベルレス 500ml×24本入 【アイリスの天然水】 硬度別",
             "◆アイリスフーズ 富士山の天然水 ラベルレス ケース 500ml×24本",500,24,1290),
        ]
        for key,jan,rid,code,dest,name,yname,ml,count,price in cases:
            with self.subTest(key=key):
                row=dict(self.row,id=rid,name=name,price=price,
                         quantity={"unit_volume_ml":ml,"total_volume_ml":12000,"count":count},
                         url="https://hb.afl.rakuten.co.jp/hgc/test/?"+urlencode({"pc":"https://item.rakuten.co.jp/rakutensokuhaimart/"+jan+"/"}))
                hit=dict(self.hit,code=code,janCode=jan,name=yname,price=1500,
                         shipping={"code":1,"name":"送料別"},
                         url="https://ck.jp.ap.valuecommerce.com/servlet/referral?"+urlencode({"sid":"3790012","pid":"456","vc_url":"https://store.shopping.yahoo.co.jp/"+dest}))
                calls=[]
                def collect(hits):
                    return marketplace_comparison.collect_additional_pair(key,[row],self.stamp,"test-client",self.config,approved=True,
                        request=lambda j,*a,**kw:(calls.append(j) or hits),now=self.now)
                pair=collect([hit])
                self.assertIsNotNone(pair)
                self.assertEqual(calls,[jan])
                html=render_pair(pair,self.now)
                self.assertEqual(html.count('data-shipping="extra_or_unknown"'),2)
                self.assertIn("1L 125.00円",html)
                if ml==2000:
                    self.assertIn("採水地によって硬度",html)
                    self.assertIsNone(collect([dict(hit,name=yname+" 南アルプス")]))
                else:
                    self.assertIsNone(collect([dict(hit,name=yname.replace("ラベルレス",""))]))
                for wrong in (" 炭酸"," 選べる"," 2ケース"," 48本"):
                    self.assertIsNone(collect([dict(hit,name=yname+wrong)]))
                self.assertIsNone(collect([dict(hit,janCode="wrong")]))
                audit=PageAudit();audit.feed(html)
                self.assertFalse(audit.affiliate_errors)
