import re
import sys
import unittest
from pathlib import Path
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from decimal import Decimal
sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from pantry_recipes import select_recipes, render_recipe_shelf, verified_offer, pick_ingredient

class PantryRecipeTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026,12,2,10,tzinfo=timezone.utc)
        # Historical arithmetic tests use explicit synthetic approvals only in tests.
        # They verify calculation and presentation, NOT source accuracy.
        fixture_tests = ["test_library_diverse_anchors_and_unpriced_nutrition","test_reference_extra_vegetables_and_missing_materials","test_protein_food_reference_assumptions","test_egg_milk_and_vegetable_reference_conversions","test_mushroom_fruit_and_explicit_tofu_references","test_library_reference_coverage_snapshot","test_exact_product_nutrition_label_and_missing_fiber","test_200g_pack_rice_label_is_not_reused_for_180g","test_hachi_curry_and_rice_nutrient_totals_fail_closed","test_nutrition_filter_metadata_is_only_from_complete_registered_ingredients","test_quantified_seasonings_and_new_reference_coverage","test_stock_and_garlic_unlock_recipe_totals_without_missing_nutrient_assumptions","test_legume_and_quantified_seasoning_recipe_totals","test_clam_kombu_and_measured_seasonings_unlock_five_recipes","test_five_more_recipes_with_explicit_food_types_and_portions","test_serving_estimate_distinguishes_use_and_package_purchase"]
        historical_fixture_tests = ["test_reference_nutrition_uses_standard_food_and_not_offer","test_candidate_vegetables_fruit_and_oil","test_candidate_meat_fish_and_tofu","test_candidate_common_seasonings_and_trace_values","test_candidate_tuna_cheese_salt_vinegar_pork","test_candidate_leafy_vegetables_maitake_soy_and_stock_cube","test_candidate_leek_sardines_kombu_tomatoes_clams"]
        if self._testMethodName in fixture_tests or self._testMethodName in historical_fixture_tests:
            from unittest.mock import patch
            from copy import deepcopy
            from pantry_nutrition import REFERENCE
            from pantry_product_nutrition import RECORDS
            historical_keys = {("rice", "米（生米）"), ("pasta", "乾燥スパゲッティ"), ("oatmeal", "オートミール"), ("extra", "バナナ"), ("extra", "卵"), ("extra", "牛乳"), ("extra", "無糖ヨーグルト"), ("extra", "キャベツ"), ("extra", "トマト"), ("extra", "にんじん"), ("extra", "なたね油"), ("extra", "りんご"), ("extra", "かぼちゃ"), ("extra", "ブロッコリー"), ("extra", "鶏むね肉"), ("extra", "鶏もも肉（皮なし）"), ("extra", "さば水煮缶"), ("extra", "木綿豆腐"), ("extra", "絹ごし豆腐"), ("extra", "こいくちしょうゆ"), ("extra", "にんにく"), ("extra", "しめじ"), ("extra", "玉ねぎ"), ("extra", "かつお・昆布だし（無加塩）"), ("extra", "ツナ水煮缶（ライト）"), ("extra", "プロセスチーズ"), ("extra", "食塩"), ("extra", "米酢"), ("extra", "豚ひき肉"), ("extra", "ほうれん草"), ("extra", "まいたけ"), ("extra", "蒸し大豆"), ("extra", "固形ブイヨン"), ("extra", "小松菜"), ("extra", "長ねぎ（白い部分）"), ("extra", "いわし水煮缶"), ("extra", "塩昆布"), ("extra", "ホールトマト缶（食塩無添加）"), ("extra", "あさり水煮缶")}
            for patcher in (
                patch.dict("pantry_nutrition.VERIFIED_REFERENCE", {key: (row, "test-fixture") for key, row in REFERENCE.items() if self._testMethodName not in historical_fixture_tests or key in historical_keys}, clear=True),
                patch.dict("pantry_product_nutrition.VERIFIED_PRODUCTS", {key: (deepcopy(row), "test-fixture") for key, row in RECORDS.items()}, clear=True),
            ):
                patcher.start()
                self.addCleanup(patcher.stop)

    def offer(self, cid, idx, price, total_key, total, historical=None):
        name = f"{cid} test {idx}"
        return {"id":f"shop:{idx}", "name":name, "price":price,
                "shipping_status":"included","postage_included":True,
                "quantity":{total_key:total},"unit_prices":{"per_serving":price/total,"per_100g":price/total*100},
                "url":"https://hb.afl.rakuten.co.jp/hgc/test/?"+urlencode({"pc":f"https://item.rakuten.co.jp/shop/{idx}/"}),
                "price_history":{"series_30d":[{"date":(self.now.date()-timedelta(days=i+1)).isoformat(),"price":p} for i,p in enumerate(historical or [])]}}

    def catalog(self):
        rice=self.offer("rice",1,2400,"count",24,[3000,3000,3000])
        curry=self.offer("curry",4,1000,"count",10,[1000,1000,1000])
        pasta=self.offer("pasta",7,500,"total_weight_g",1000,[500,500,500])
        return {"pack-rice":([rice,self.offer("rice",2,2500,"count",24),self.offer("rice",3,3500,"count",24)],[]),
                "retort-curry":([curry,self.offer("curry",5,1100,"count",10),self.offer("curry",6,1300,"count",10)],[]),
                "pasta":([pasta,self.offer("pasta",8,550,"total_weight_g",1000),self.offer("pasta",9,600,"total_weight_g",1000)],[])}

    def test_recipe_cost_and_discount_are_separate_from_purchase(self):
        data=self.catalog()
        plans=select_recipes(data,self.now.date())
        first=plans[0]
        self.assertEqual(first["slug"],"curry-rice")
        self.assertEqual(first["deals"],1)
        self.assertEqual(first["used"],Decimal(200))
        self.assertEqual(first["saving"],Decimal(25))
        self.assertEqual(first["purchase"],Decimal(3400))
        html=render_recipe_shelf(data,self.now)
        self.assertIn("¥200",html)
        self.assertIn("¥3,400",html)
        self.assertIn("過去30日中央値より20%安い",html)
        self.assertIn('class="recipe-discount"', html)
        self.assertIn("配送先別送料",html)
        self.assertIn("一部の価格が未確認",html)
        self.assertIn('data-position="recipe_shelf"',html)
        self.assertIn('href="../categories/pack-rice/"',render_recipe_shelf(data,self.now,prefix="../"))

    def test_batch57_distinct_techniques_and_food_safety(self):
        from pantry_recipe_library import EXPANSION_57, LIBRARY
        from pantry_recipe_timing import EXTRA_WAIT
        self.assertEqual(len(EXPANSION_57), 8)
        self.assertEqual(len({r[2] for r in EXPANSION_57}), 8)
        by = {r[0]: r for r in EXPANSION_57}
        others = {r[4] for r in LIBRARY if r[0] not in by}
        for slug, title, category, extras, steps, minutes in EXPANSION_57:
            with self.subTest(slug=slug):
                self.assertNotIn(steps, others)
                self.assertEqual(len({label for label, explanation in steps}), 3)
                self.assertTrue(all(quantity for name, quantity, group in extras))
        for i in (1, 4, 6, 7):
            self.assertIn("75℃で1分以上", EXPANSION_57[i][4][1][1])
        self.assertIn("炊飯器指定の浸水", EXTRA_WAIT[EXPANSION_57[1][0]])

    def test_batch56_distinct_methods_timing_and_safety(self):
        from pantry_recipe_library import EXPANSION_56, LIBRARY
        from pantry_recipe_timing import EXTRA_WAIT
        self.assertEqual(len(EXPANSION_56), 8)
        self.assertEqual(len({r[2] for r in EXPANSION_56}), 8)
        batch_slugs = {r[0] for r in EXPANSION_56}
        prior = {r[4] for r in LIBRARY if r[0] not in batch_slugs}
        for slug, title, category, extras, steps, minutes in EXPANSION_56:
            with self.subTest(slug=slug):
                self.assertNotIn(steps, prior)
                self.assertEqual(len({label for label, explanation in steps}), 3)
                self.assertTrue(all(quantity for name, quantity, group in extras))
        by = {r[0]: r for r in EXPANSION_56}
        self.assertIn("75℃で1分以上", by["pack-rice-steamed-salmon-broth-layer-bowl"][4][0][1])
        self.assertIn("長時間常温に置かない", by["bag-noodles-daikon-carrot-pickled-cucumber-cold"][4][1][1])
        date = "granola-date-cocoa-soft-slice"
        self.assertIn("約30分", EXTRA_WAIT[date])
        self.assertIn("5歳以下", by[date][4][2][1])

    def test_batch55_distinct_methods_timing_and_safety(self):
        from pantry_recipe_library import EXPANSION_55, LIBRARY
        from pantry_recipe_timing import EXTRA_WAIT
        self.assertEqual(len(EXPANSION_55), 8)
        self.assertEqual(len({row[2] for row in EXPANSION_55}), 8)
        batch_slugs = {r[0] for r in EXPANSION_55}
        existing = {r[4] for r in LIBRARY if r[0] not in batch_slugs}
        for slug, title, category, extras, steps, minutes in EXPANSION_55:
            with self.subTest(slug=slug):
                self.assertNotIn(steps, existing)
                self.assertEqual(len(steps), 3)
                self.assertEqual(len({step[0] for step in steps}), 3)
                self.assertTrue(all(x[1] for x in extras))
        by = {row[0]: row for row in EXPANSION_55}
        corn = "curry-baked-cornmeal-triangles-parmesan"
        self.assertIn("約30分", EXTRA_WAIT[corn])
        self.assertIn("冷蔵庫で約30分", by[corn][4][1][1])
        self.assertIn("5歳以下", by["rice-braised-dried-apricot-almond-steamed-rice"][4][2][1])
        self.assertIn("中心が75℃で1分以上", by["oatmeal-steamed-spinach-pumpkin-oat-cups"][4][2][1])
        self.assertIn("中心が75℃で1分以上", by["bag-noodles-seared-ginger-squid-scallion-stock"][4][1][1])

    def test_batch79_methods_and_explicit_wait_have_distinct_steps(self):
        from pantry_recipe_library import EXPANSION_79, LIBRARY
        from pantry_recipe_timing import INCLUDED_WAIT
        self.assertEqual(len(EXPANSION_79), 8)
        self.assertEqual(len({r[2] for r in EXPANSION_79}), 8)
        slugs = {r[0] for r in EXPANSION_79}
        prior = {r[4] for r in LIBRARY if r[0] not in slugs}
        for slug, title, category, extras, steps, minutes in EXPANSION_79:
            with self.subTest(slug=slug):
                self.assertNotIn(steps, prior)
                self.assertEqual(len({s[0] for s in steps}), 3)
                self.assertTrue(all(quantity for name, quantity, group in extras))
        self.assertIn("浸水・蒸らし", INCLUDED_WAIT["rice-dried-sweet-potato-black-soy-fold"])
        self.assertIn("あら熱", INCLUDED_WAIT["granola-hot-azuki-matcha-swirl-cold-yogurt"])
        self.assertIn("商品表示どおり中心まで", EXPANSION_79[6][4][1][1])
        self.assertIn("種を取り除いて", EXPANSION_79[7][4][0][1])

    def test_batch80_distinct_methods_and_included_wait(self):
        from pantry_recipe_library import EXPANSION_80, LIBRARY
        from pantry_recipe_timing import INCLUDED_WAIT
        self.assertEqual(len(EXPANSION_80), 8)
        self.assertEqual(len({r[2] for r in EXPANSION_80}), 8)
        new = {r[0] for r in EXPANSION_80}
        old = {r[4] for r in LIBRARY if r[0] not in new}
        for slug, title, category, extras, steps, minutes in EXPANSION_80:
            with self.subTest(slug=slug):
                self.assertNotIn(steps, old)
                self.assertEqual(len(steps), 3)
                self.assertTrue(all(quantity for name, quantity, group in extras))
        self.assertIn("浸水・蒸らし", INCLUDED_WAIT["rice-simmered-shiitake-edamame-top"])
        self.assertIn("水切り", INCLUDED_WAIT["retort-curry-tofu-tomato-broiler-side"])
        self.assertIn("あら熱", INCLUDED_WAIT["granola-ginger-poached-pear-juice-yogurt"])
        self.assertIn("水煮を使い", EXPANSION_80[7][4][0][1])

    def test_batch82_distinct_methods_and_wait(self):
        from pantry_recipe_library import EXPANSION_82, LIBRARY
        from pantry_recipe_timing import INCLUDED_WAIT
        self.assertEqual(len(EXPANSION_82), 8)
        self.assertEqual(len({r[2] for r in EXPANSION_82}), 8)
        new = {r[0] for r in EXPANSION_82}
        old_methods = {r[4] for r in LIBRARY if r[0] not in new}
        for slug, title, category, extras, steps, minutes in EXPANSION_82:
            with self.subTest(slug=slug):
                self.assertNotIn(steps, old_methods)
                self.assertEqual(len({heading for heading, _ in steps}), 3)
                self.assertTrue(all(quantity for name, quantity, group in extras))
        self.assertIn("浸水・蒸らし", INCLUDED_WAIT["rice-celery-seed-oil-lentil-warm-fold"])
        self.assertIn("予熱", INCLUDED_WAIT["oatmeal-carrot-orange-breakfast-soft-bake"])
        self.assertIn("10分", INCLUDED_WAIT["granola-mandarin-tea-macerated-ricotta"])
        self.assertIn("中心まで加熱", EXPANSION_82[2][4][1][1])

    def test_batch83_distinct_roles_and_safety(self):
        from pantry_recipe_library import EXPANSION_83, LIBRARY
        from pantry_recipe_timing import EXTRA_WAIT, INCLUDED_WAIT
        self.assertEqual(len(EXPANSION_83), 8)
        self.assertEqual(len({x[2] for x in EXPANSION_83}), 8)
        new = {x[0] for x in EXPANSION_83}
        old = {x[4] for x in LIBRARY if x[0] not in new}
        for slug, title, category, extras, steps, minutes in EXPANSION_83:
            with self.subTest(slug=slug):
                self.assertNotIn(steps, old)
                self.assertEqual(len(steps), 3)
                self.assertTrue(all(q for _, q, _ in extras))
        self.assertIn("表示どおり戻す", EXPANSION_83[1][4][0][1])
        self.assertIn("浸水・蒸らし", EXTRA_WAIT[EXPANSION_83[1][0]])
        self.assertIn("予熱", INCLUDED_WAIT[EXPANSION_83[3][0]])
        self.assertIn("水煮の赤いんげん豆を使う", EXPANSION_83[4][4][0][1])

    def test_batch85_distinct_eight_and_dry_storage_cues(self):
        from pantry_recipe_library import EXPANSION_85, LIBRARY
        from pantry_recipe_timing import INCLUDED_WAIT
        self.assertEqual(len(EXPANSION_85), 8)
        self.assertEqual(len({row[2] for row in EXPANSION_85}), 8)
        self.assertFalse({row[4] for row in EXPANSION_85} & {row[4] for row in LIBRARY[:LIBRARY.index(EXPANSION_85[0])]})
        self.assertIn('冷蔵庫で商品表示どおり', EXPANSION_85[1][4][0][1])
        self.assertIn('指定の目盛り', EXPANSION_85[1][4][1][1])
        self.assertIn('使える範囲の戻し汁', EXPANSION_85[1][4][1][1])
        self.assertIn('紙が鍋肌や火に触れない', EXPANSION_85[5][4][1][1])
        self.assertIn('戻し時間は商品表示が優先', INCLUDED_WAIT[EXPANSION_85[1][0]])

    def test_batch84_distinct_methods_and_practical_safety(self):
        from pantry_recipe_library import EXPANSION_84, LIBRARY
        from pantry_recipe_timing import INCLUDED_WAIT
        self.assertEqual(len(EXPANSION_84), 8)
        self.assertEqual(len({row[2] for row in EXPANSION_84}), 8)
        methods = {row[4] for row in EXPANSION_84}
        self.assertEqual(len(methods), 8)
        self.assertFalse(methods & {row[4] for row in LIBRARY[:LIBRARY.index(EXPANSION_84[0])]})
        self.assertIn('目盛りまで水を足す', EXPANSION_84[1][4][0][1])
        self.assertIn('芽や緑色の部分は周囲を含めて', EXPANSION_84[3][4][0][1])
        self.assertIn('85〜90℃で90秒以上', EXPANSION_84[6][4][1][1])
        self.assertIn('ゆで汁も捨て', EXPANSION_84[7][4][0][1])
        self.assertIn('ゆでこぼし', INCLUDED_WAIT[EXPANSION_84[7][0]])

    def test_recipe_timing_is_visible_and_conservative_in_both_catalog_sources(self):
        from tempfile import TemporaryDirectory
        import json
        from pantry_recipe_timing import EXTRA_WAIT, INCLUDED_WAIT

        plans = {p["slug"]: p for p in select_recipes(self.catalog(), self.now.date())}
        self.assertFalse(EXTRA_WAIT.keys() & INCLUDED_WAIT.keys())
        for slug in EXTRA_WAIT.keys() | INCLUDED_WAIT.keys():
            self.assertIn(slug, plans)
        with TemporaryDirectory() as tmp:
            output = Path(tmp)
            html = render_recipe_shelf(self.catalog(), self.now, collection_output=output)
            index = next(output.glob("search-v1-*/index.json"))
            rows = {row[0]: row for row in json.loads(index.read_text())["rows"]}
            self.assertIn('aria-describedby="recipe-time-note"', html)
            self.assertIn("別途、浸水・発酵・冷却などが必要な料理は時間指定の結果に含みません。", html)
            for slug, message in EXTRA_WAIT.items():
                with self.subTest(recipe=slug):
                    self.assertIsNotNone(plans[slug]["extra_wait"])
                    self.assertEqual(rows[slug][3], 0)
                    card = json.loads((index.parent / f"{slug}.json").read_text())["card"]
                    self.assertIn('data-recipe-minutes="0"', card)
                    self.assertIn('data-recipe-wait="extra"><strong>別途</strong> ' + message, card)
                    self.assertIn(f'調理 {plans[slug]["duration"]}', card)
            for slug, message in INCLUDED_WAIT.items():
                with self.subTest(recipe=slug):
                    card = json.loads((index.parent / f"{slug}.json").read_text())["card"]
                    if slug == "pasta-dried-tomato-hazelnut-crumb-baked":
                        self.assertEqual(rows[slug][3], 25)  # Includes 10 minutes to rehydrate.
                    elif slug == "granola-broiled-orange-cacao-yogurt-half":
                        self.assertEqual(rows[slug][3], 19)  # Includes short grill preheat.
                    elif slug == "granola-steamed-kabocha-kinako-coated-bites":
                        self.assertEqual(rows[slug][3], 24)  # Includes brief cooling before coating.
                    elif slug == "granola-hot-azuki-matcha-swirl-cold-yogurt":
                        self.assertEqual(rows[slug][3], 25)  # Total includes brief cooling.
                    elif slug == "granola-ginger-poached-pear-juice-yogurt":
                        self.assertEqual(rows[slug][3], 24)  # Includes brief cooling in a shallow dish.
                    elif slug == "pack-rice-eggplant-sesame-miso-charred-skin":
                        self.assertEqual(rows[slug][3], 23)  # Includes the brief cool-down required before peeling.
                    elif slug == "granola-mandarin-tea-macerated-ricotta":
                        self.assertEqual(rows[slug][3], 16)  # Includes 10 minutes in the refrigerator.
                    elif slug == "retort-curry-tofu-tomato-broiler-side":
                        self.assertEqual(rows[slug][3], 27)  # Includes 10 minutes to drain the tofu.
                    else:
                        self.assertGreater(rows[slug][3], 30)
                    self.assertIn('data-recipe-wait="included">' + message, card)
                    self.assertNotIn('<strong>別途</strong>', card)
            self.assertGreater(rows["rice-prune-browned-onion-split-pilaf"][3], 0)
            self.assertIn('data-recipe-minutes="10"', html)

    def test_no_false_savings_and_no_high_price_discount(self):
        data=self.catalog()
        rice=data["pack-rice"][0]
        rice[0]["price_history"]["series_30d"] = rice[0]["price_history"]["series_30d"][:2]
        rice[2]["price_history"]["series_30d"]=[{"date":(self.now.date()-timedelta(days=i+1)).isoformat(),"price":6000} for i in range(3)]
        plans=select_recipes(data,self.now.date())
        self.assertFalse(any(p["deals"] for p in plans))
        self.assertIn("値下がりを確認できた食材はありません",render_recipe_shelf(data,self.now))
        html = render_recipe_shelf(data,self.now)
        self.assertNotIn('class="recipe-discount"', html)
        self.assertIn('data-recipe-discount-only', html)
        self.assertEqual(html.count('data-recipe-deals="0"'), 1000)

    def test_reject_unknown_shipping_destination_and_future_history(self):
        data=self.catalog()
        rice=data["pack-rice"][0][0]
        self.assertIsNone(verified_offer(dict(rice,postage_included=False),"count",1,self.now.date()))
        self.assertIsNone(verified_offer(dict(rice,url="https://example.com"),"count",1,self.now.date()))
        self.assertIsNone(verified_offer(dict(rice,quantity={"count":0}),"count",1,self.now.date()))
        rice["price_history"]["series_30d"]=[{"date":(self.now.date()+timedelta(days=i)).isoformat(),"price":3000} for i in range(3)]
        self.assertEqual(verified_offer(rice,"count",1,self.now.date())["percent"],0)
        self.assertIsNone(pick_ingredient({},("pack-rice","ご飯","count",1,"食"),self.now.date()))


    def test_library_diverse_anchors_and_unpriced_nutrition(self):
        from pantry_recipe_library import IDEAS, recipe_specs
        from pantry_recipes import RECIPES
        self.assertEqual(len(IDEAS), 97)
        self.assertEqual(len(RECIPES)+len(recipe_specs()), 1000)
        self.assertEqual(len({row[0] for row in IDEAS}), 97)
        self.assertEqual(len({row[1] for row in IDEAS}), 97)
        self.assertEqual(len({row[2] for row in IDEAS}),8)
        plans=select_recipes(self.catalog(),self.now.date())
        egg=next(p for p in plans if p["slug"]=="rice-egg")
        self.assertEqual(egg["groups"],("主食","主菜","副菜"))
        self.assertEqual(egg["used"],Decimal(100))
        self.assertEqual(egg["purchase"],Decimal(2400))
        self.assertTrue(egg["extras"])
        self.assertEqual(egg["deals"],1)
        html=render_recipe_shelf(self.catalog(),self.now)
        self.assertEqual(html.count('data-recipe="'), 1000)
        self.assertIn("ほかの料理 997種類を見る",html)
        self.assertIn("別途用意する食材・価格未確認",html)
        self.assertIn("追加食材の費用は別途必要",html)
        self.assertIn("栄養量・充足度は未計算",html)
        self.assertIn("食事バランスガイド",html)
        self.assertIn("一部の食材の栄養参考値", html)
        self.assertIn("料理全体の合計でもありません", html)


    def test_saved_recipe_identity_and_delivery_disclosure(self):
        from pantry_recipes import render_saved_recipes
        from build_site import saved_watch_page
        html=render_recipe_shelf(self.catalog(),self.now)
        self.assertEqual(html.count('data-recipe-save="'), 1000)
        self.assertIn('id="recipe-rice-egg"',html)
        self.assertIn('href="saved/#saved-recipes"',html)
        self.assertIn("当日・翌日の到着を保証",html)
        saved=render_saved_recipes()
        self.assertEqual(saved.count('data-saved-recipe="'), 1000)
        self.assertIn('href="../#recipe-rice-egg"',saved)
        self.assertNotIn('data-affiliate=',saved)
        self.assertIn('assets/pantry-recipes.js',saved_watch_page(self.now))

    def test_shared_collection_mount_and_saved_fallback_contract(self):
        import re
        from pantry_recipes import render_saved_recipes
        from build_site import recipe_collection_page
        for prefix in ("", "../"):
            compact = render_recipe_shelf(self.catalog(), self.now, prefix=prefix, defer_collection=True)
            full = render_recipe_shelf(self.catalog(), self.now, prefix=prefix)
            self.assertIn(f'data-recipe-collection="{prefix}recipes/"', compact)
            self.assertIn('data-recipe-total="1000"', compact)
            self.assertEqual(compact.count('data-recipe="'), 3)
            self.assertEqual(full.count('data-recipe="'), 1000)
            self.assertLess(len(compact.encode()), len(full.encode()) // 5)
            pattern = r'data-recipe-revision="([a-z0-9]+)"'
            self.assertEqual(re.search(pattern, compact).group(1),re.search(pattern,full).group(1))
        catalog_page = recipe_collection_page(self.catalog(), self.now)
        self.assertIn('class="recipe-library" open', catalog_page)
        self.assertIn('application/ld+json', catalog_page)
        self.assertNotIn('data-recipe-collection=', catalog_page)
        self.assertIn('href="../recipes/#recipe-rice-koshari-pantry"',render_saved_recipes(collection_route=True))

    def test_index_and_fragment_assets_are_versioned_full_catalogue_subsets(self):
        import gzip
        import json
        import re
        import tempfile
        from pathlib import Path
        from build_site import recipe_collection_page

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            full = recipe_collection_page(self.catalog(), self.now, collection_output=path)
            source = next(path.glob("search-v1-*"))
            index_bytes = (source / "index.json").read_bytes()
            index = json.loads(index_bytes)
            revision = re.search(r'data-recipe-revision="([a-f0-9]+)"', full)[1]
            self.assertEqual((source.name, index["v"], index["revision"]), (f"search-v1-{revision}", 1, revision))
            full_cards = re.findall(r'<article class="recipe-card".*?</article>', full, re.DOTALL)
            self.assertEqual(len(index["rows"]), len(full_cards) - 3)
            self.assertEqual(len(set(row[0] for row in index["rows"])), len(index["rows"]))
            self.assertEqual(len(list(source.glob("*.json"))), len(full_cards) - 2 + len(index["buckets"]))
            self.assertLess(len(gzip.compress(index_bytes)), len(gzip.compress(full.encode())) // 8)
            self.assertGreaterEqual(len(index["buckets"]), 7)
            for key, count in index["buckets"].items():
                package = json.loads((source / f"bucket-{key}.json").read_bytes())
                expected = [[r[0], markup] for r, markup in zip(index["rows"], full_cards[3:], strict=True)
                            if key in r[2].split()]
                self.assertEqual(count, len(expected))
                self.assertEqual(package, {"v": 1, "revision": revision, "category": key, "cards": expected})
            for row, markup in zip(index["rows"], full_cards[3:], strict=True):
                identity, _, _, _, _, nutrients = row
                detail = json.loads((source / f"{identity}.json").read_bytes())
                self.assertEqual(detail, {"v": 1, "revision": revision, "id": identity, "card": markup})
                self.assertIn(f'id="recipe-{identity}"', markup)
                self.assertEqual(nutrients, dict(re.findall(r'data-recipe-nutrient-([a-z]+)="([^"]+)"', markup)))

    def test_expanded_library_integrity(self):
        from pantry_recipe_library import LIBRARY, ANCHORS
        from pantry_recipes import RECIPES
        slugs = [row[0] for row in LIBRARY] + [row[0] for row in RECIPES]
        self.assertEqual(len(slugs), len(set(slugs)))
        for slug, title, category, extras, method, minutes in LIBRARY:
            self.assertRegex(slug, r'^[a-z0-9-]+$')
            self.assertIn(category, ANCHORS)
            self.assertTrue(extras and method and title)
            self.assertGreater(minutes, 0)
            for label, amount, group in extras:
                self.assertTrue(label and amount)
                self.assertIn(group, ('主食','主菜','副菜','牛乳・乳製品','果物',''))

    def test_recipe_filter_metadata_and_controls(self):
        html = render_recipe_shelf(self.catalog(), self.now)
        self.assertIn('data-recipe-filters hidden', html)
        self.assertIn('data-recipe-categories="pack-rice retort-curry"', html)
        self.assertIn('data-recipe-minutes="10"', html)
        self.assertIn('data-recipe-keywords="ツナとトマトのパスタ', html)
        self.assertIn('data-recipe-discount-only', html)
        self.assertIn('data-recipe-no-results hidden', html)
        self.assertEqual(html.count('data-recipe-keywords='), 1000)

    def test_editorial_card_layout_preserves_price_and_ingredients(self):
        html = render_recipe_shelf(self.catalog(), self.now)
        self.assertEqual(html.count('data-recipe-theme='), 1000)
        self.assertEqual(html.count('class="recipe-ingredients-panel"'), 1000)
        self.assertEqual(html.count('class="recipe-ingredients-panel" open'), 3)
        self.assertIn('class="recipe-food-groups"', html)
        self.assertIn('材料と購入先', html)
        self.assertIn('追加食材の費用は別途必要', html)
        self.assertIn('栄養量・充足度は未計算', html)

    def test_all_recipe_ids_have_saved_targets(self):
        from pantry_recipes import render_saved_recipes
        import re
        shelf = render_recipe_shelf(self.catalog(), self.now)
        saved = render_saved_recipes()
        ids = set(re.findall(r'data-recipe="([a-z0-9-]+)"', shelf))
        self.assertEqual(len(ids), 1000)
        self.assertEqual(ids, set(re.findall(r'data-recipe-save="([a-z0-9-]+)"', shelf)))
        self.assertEqual(ids, set(re.findall(r'data-saved-recipe="([a-z0-9-]+)"', saved)))

    def test_expansion_36_multistep_recipes_have_no_guessed_totals(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_36, LIBRARY
        from pantry_product_nutrition import recipe_nutrition_totals
        keys = {row[0] for row in EXPANSION_36}
        self.assertEqual(len(keys), 8)
        self.assertEqual({row[2] for row in EXPANSION_36}, set(ANCHORS))
        self.assertFalse(keys.intersection(row[0] for row in LIBRARY if row not in EXPANSION_36))
        self.assertEqual(len({heading for row in EXPANSION_36 for heading, _ in row[4]}), 24)
        found = [p for p in select_recipes(self.catalog(), self.now.date()) if p["slug"] in keys]
        self.assertEqual(len(found), 8)
        self.assertTrue(all(not recipe_nutrition_totals(p) for p in found))

    def test_recipe_expansion_35_cookware_methods_and_honest_freezing_wait(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_35, LIBRARY
        from pantry_recipe_timing import EXTRA_WAIT
        from pantry_product_nutrition import recipe_nutrition_totals
        rows = EXPANSION_35
        keys = {row[0] for row in rows}
        self.assertEqual(len(keys), 8)
        self.assertEqual({row[2] for row in rows}, set(ANCHORS))
        self.assertFalse(keys.intersection(row[0] for row in LIBRARY if row not in rows))
        self.assertEqual(len({heading for row in rows for heading, _ in row[4]}), 24)
        self.assertEqual(keys & EXTRA_WAIT.keys(), {"granola-kiwi-grape-fruit-granita"})
        found = [p for p in select_recipes(self.catalog(), self.now.date()) if p["slug"] in keys]
        self.assertEqual(len(found), 8)
        self.assertTrue(all(not recipe_nutrition_totals(p) for p in found))

    def test_recipe_expansion_34_eight_independent_methods_and_tomato_wait(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_34, LIBRARY
        from pantry_recipe_timing import EXTRA_WAIT
        from pantry_product_nutrition import recipe_nutrition_totals
        keys = {row[0] for row in EXPANSION_34}
        self.assertEqual(len(keys), 8)
        self.assertEqual({row[2] for row in EXPANSION_34}, set(ANCHORS))
        self.assertFalse(keys.intersection(row[0] for row in LIBRARY if row not in EXPANSION_34))
        self.assertEqual(len({heading for row in EXPANSION_34 for heading, _ in row[4]}), 24)
        self.assertEqual(keys & EXTRA_WAIT.keys(), {"pasta-strained-tomato-water-cold-basil"})
        plans = [p for p in select_recipes(self.catalog(), self.now.date()) if p["slug"] in keys]
        self.assertEqual(len(plans), 8)
        self.assertTrue(all(not recipe_nutrition_totals(p) for p in plans))

    def test_recipe_expansion_33_has_eight_distinct_methods_without_unverified_totals(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_33, LIBRARY
        from pantry_product_nutrition import recipe_nutrition_totals
        keys = {row[0] for row in EXPANSION_33}
        self.assertEqual(len(keys), 8)
        self.assertEqual({row[2] for row in EXPANSION_33}, set(ANCHORS))
        self.assertFalse(keys.intersection(row[0] for row in LIBRARY if row not in EXPANSION_33))
        self.assertTrue(all(len(row[4]) == 3 for row in EXPANSION_33))
        self.assertEqual(len({heading for row in EXPANSION_33 for heading, _ in row[4]}), 24)
        plans = [p for p in select_recipes(self.catalog(), self.now.date()) if p["slug"] in keys]
        self.assertEqual(len(plans), 8)
        self.assertTrue(all(not recipe_nutrition_totals(p) for p in plans))
        for row in (EXPANSION_33[1], EXPANSION_33[7]):
            self.assertIn("75℃で1分以上", str(row[4]))

    def test_recipe_expansion_32_has_independent_methods_and_excludes_wait_from_quick_filter(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_32, LIBRARY
        from pantry_recipe_timing import EXTRA_WAIT
        from pantry_product_nutrition import recipe_nutrition_totals
        slugs = {row[0] for row in EXPANSION_32}
        self.assertEqual(len(slugs), 8)
        self.assertEqual({row[2] for row in EXPANSION_32}, set(ANCHORS))
        self.assertFalse(slugs.intersection(row[0] for row in LIBRARY if row not in EXPANSION_32))
        self.assertTrue(all(len(row[4]) == 3 for row in EXPANSION_32))
        self.assertEqual(slugs & EXTRA_WAIT.keys(), {
            "curry-baked-kikurage-ganmo-side", "granola-yogurt-whey-cut-scones",
            "pasta-shiitake-kanten-dashi-cold-dice",
        })
        plans = [p for p in select_recipes(self.catalog(), self.now.date()) if p["slug"] in slugs]
        self.assertEqual(len(plans), 8)
        self.assertTrue(all(not recipe_nutrition_totals(p) for p in plans))
        self.assertIn("75℃で1分以上", str(EXPANSION_32[6][4]))

    def test_recipe_expansion_15_eight_distinct_cooking_flows(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_15, LIBRARY
        from pantry_product_nutrition import recipe_nutrition_totals
        ids = {row[0] for row in EXPANSION_15}
        self.assertEqual(len(ids), 8)
        self.assertEqual(set(row[2] for row in EXPANSION_15), set(ANCHORS))
        self.assertFalse(ids.intersection(row[0] for row in LIBRARY if row not in EXPANSION_15))
        self.assertTrue(all(len(row[4]) == 3 for row in EXPANSION_15))
        plans = [p for p in select_recipes(self.catalog(), self.now.date()) if p["slug"] in ids]
        self.assertEqual(len(plans), 8)
        self.assertTrue(all(not recipe_nutrition_totals(p) for p in plans))
        self.assertIn("中心75℃で1分以上", str(EXPANSION_15[1][4]))
        self.assertIn("緑色の部分は厚くむいて残さず除く", str(EXPANSION_15[-1][4]))

    def test_recipe_expansion_16_covers_eight_distinct_methods(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_16, LIBRARY
        from pantry_product_nutrition import recipe_nutrition_totals
        ids={row[0] for row in EXPANSION_16}
        self.assertEqual(len(ids), 8)
        self.assertEqual(set(row[2] for row in EXPANSION_16), set(ANCHORS))
        self.assertFalse(ids.intersection(row[0] for row in LIBRARY if row not in EXPANSION_16))
        self.assertTrue(all(len(r[4]) == 3 for r in EXPANSION_16))
        plans=[p for p in select_recipes(self.catalog(), self.now.date()) if p["slug"] in ids]
        self.assertEqual(len(plans), 8)
        self.assertTrue(all(not recipe_nutrition_totals(p) for p in plans))
        self.assertIn("中心75℃で1分以上", str(EXPANSION_16[6][4]))

    def test_recipe_expansion_17_covers_distinct_preparations_without_unverified_nutrition(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_17, LIBRARY
        from pantry_product_nutrition import recipe_nutrition_totals
        ids = {row[0] for row in EXPANSION_17}
        self.assertEqual(len(ids), 8)
        self.assertEqual({row[2] for row in EXPANSION_17}, set(ANCHORS))
        self.assertFalse(ids.intersection(row[0] for row in LIBRARY if row not in EXPANSION_17))
        self.assertTrue(all(len(row[4]) == 3 and len(set(row[3])) == len(row[3]) for row in EXPANSION_17))
        plans = [plan for plan in select_recipes(self.catalog(), self.now.date()) if plan["slug"] in ids]
        self.assertEqual(len(plans), 8)
        self.assertTrue(all(not recipe_nutrition_totals(plan) for plan in plans))

    def test_recipe_expansion_18_covers_distinct_preparations_without_unverified_nutrition(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_18, LIBRARY
        from pantry_product_nutrition import recipe_nutrition_totals
        ids = {row[0] for row in EXPANSION_18}
        self.assertEqual(len(ids), 8)
        self.assertEqual({row[2] for row in EXPANSION_18}, set(ANCHORS))
        self.assertFalse(ids.intersection(row[0] for row in LIBRARY if row not in EXPANSION_18))
        self.assertTrue(all(len(row[4]) == 3 and len(set(row[3])) == len(row[3]) for row in EXPANSION_18))
        plans = [plan for plan in select_recipes(self.catalog(), self.now.date()) if plan["slug"] in ids]
        self.assertEqual(len(plans), 8)
        self.assertTrue(all(not recipe_nutrition_totals(plan) for plan in plans))
        self.assertIn("中心75℃で1分以上", str(EXPANSION_18[0][4]))

    def test_recipe_expansion_20_covers_distinct_preparations_without_unverified_nutrition(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_20, LIBRARY
        ids = {row[0] for row in EXPANSION_20}
        self.assertEqual(len(ids), 8)
        self.assertEqual({row[2] for row in EXPANSION_20}, set(ANCHORS))
        self.assertFalse(ids.intersection(row[0] for row in LIBRARY if row not in EXPANSION_20))
        self.assertTrue(all(len(row[4]) == 3 and len(set(row[3])) == len(row[3]) for row in EXPANSION_20))
        self.assertIn("中心75℃で1分以上", str(EXPANSION_20[0][4]))
        self.assertIn("加熱", str(EXPANSION_20[6][4]))
        self.assertIn("水煮", str(EXPANSION_20[7][3]))

    def test_recipe_expansion_19_covers_distinct_preparations_without_unverified_nutrition(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_19, LIBRARY
        from pantry_product_nutrition import recipe_nutrition_totals
        ids = {row[0] for row in EXPANSION_19}
        self.assertEqual(len(ids), 8)
        self.assertEqual({row[2] for row in EXPANSION_19}, set(ANCHORS))
        self.assertFalse(ids.intersection(row[0] for row in LIBRARY if row not in EXPANSION_19))
        self.assertTrue(all(len(row[4]) == 3 and len(set(row[3])) == len(row[3]) for row in EXPANSION_19))
        plans = [plan for plan in select_recipes(self.catalog(), self.now.date()) if plan["slug"] in ids]
        self.assertEqual(len(plans), 8)
        self.assertTrue(all(not recipe_nutrition_totals(plan) for plan in plans))
        self.assertIn("表示どおり十分に加熱", str(EXPANSION_19[6][4]))

    def test_expansion_37_is_distinct_and_servings_fail_closed(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_37, LIBRARY
        from pantry_recipe_timing import EXTRA_WAIT
        from pantry_product_nutrition import recipe_nutrition_totals
        ids = {r[0] for r in EXPANSION_37}
        self.assertEqual(len(ids), 8)
        self.assertEqual({r[2] for r in EXPANSION_37}, set(ANCHORS))
        self.assertEqual(sum(r[0] in ids for r in LIBRARY), len(ids))
        for _, _, _, extras, steps, minutes in EXPANSION_37:
            self.assertEqual(len(set(extras)), len(extras))
            self.assertEqual(len({heading for heading, _ in steps}), 3)
            self.assertTrue(all(re.fullmatch(r"[0-9.]+(?:g|ml|個|枚|本)", row[1]) for row in extras))
            self.assertGreater(minutes, 0)
        plans = [p for p in select_recipes({}, self.now.date()) if p["slug"] in ids]
        self.assertEqual(len(plans), 8)
        self.assertTrue(all(not p["deals"] and not recipe_nutrition_totals(p) for p in plans))
        self.assertIn("商品表示で必要な場合", EXTRA_WAIT["cup-noodles-bok-choy-koya-tofu-broth-side"])
        self.assertIn("緑色の部分は厚く取り除く", str(EXPANSION_37[3][4]))

    def test_expansion_38_is_distinct_and_servings_fail_closed(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_38, LIBRARY
        from pantry_recipe_timing import EXTRA_WAIT
        from pantry_product_nutrition import recipe_nutrition_totals
        ids = {r[0] for r in EXPANSION_38}
        self.assertEqual(len(ids), 8)
        self.assertEqual({r[2] for r in EXPANSION_38}, set(ANCHORS))
        self.assertEqual(sum(r[0] in ids for r in LIBRARY), len(ids))
        for _, _, _, extras, steps, minutes in EXPANSION_38:
            self.assertEqual(len(set(extras)), len(extras))
            self.assertEqual(len({heading for heading, _ in steps}), 3)
            self.assertTrue(all(re.fullmatch(r"[0-9.]+(?:g|ml|個|枚|本)", row[1]) for row in extras))
            self.assertGreater(minutes, 0)
        plans = [p for p in select_recipes({}, self.now.date()) if p["slug"] in ids]
        self.assertEqual(len(plans), 8)
        self.assertTrue(all(not p["deals"] and not recipe_nutrition_totals(p) for p in plans))
        self.assertIn("商品表示で必要な場合", EXTRA_WAIT["bag-noodles-roasted-tea-ginger-wakame-bowl"])
        self.assertIn("生の粉が残らず", str(EXPANSION_38[4][4]))
        self.assertIn("常温に置かず", str(EXPANSION_38[5][4]))

    def test_expansion_39_is_distinct_and_servings_fail_closed(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_39, LIBRARY
        from pantry_recipe_timing import EXTRA_WAIT
        from pantry_product_nutrition import recipe_nutrition_totals
        ids = {r[0] for r in EXPANSION_39}
        self.assertEqual(len(ids), 8)
        self.assertEqual({r[2] for r in EXPANSION_39}, set(ANCHORS))
        self.assertEqual(sum(r[0] in ids for r in LIBRARY), len(ids))
        for _, _, _, extras, steps, minutes in EXPANSION_39:
            self.assertEqual(len(set(extras)), len(extras))
            self.assertEqual(len({heading for heading, _ in steps}), 3)
            self.assertTrue(all(re.fullmatch(r"[0-9.]+(?:g|ml|個|枚|本)", row[1]) for row in extras))
            self.assertGreater(minutes, 0)
        plans = [p for p in select_recipes({}, self.now.date()) if p["slug"] in ids]
        self.assertEqual(len(plans), 8)
        self.assertTrue(all(not p["deals"] and not recipe_nutrition_totals(p) for p in plans))
        self.assertIn("商品表示で必要な場合", EXTRA_WAIT["bag-noodles-red-lentil-cumin-broth"])
        self.assertIn("中心75℃で1分以上", str(EXPANSION_39[0][4]))
        self.assertIn("皮は生のまま味見しない", str(EXPANSION_39[7][4]))

    def test_expansion_40_is_distinct_and_servings_fail_closed(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_40, LIBRARY
        from pantry_recipe_timing import INCLUDED_WAIT
        from pantry_product_nutrition import recipe_nutrition_totals
        ids = {r[0] for r in EXPANSION_40}
        self.assertEqual(len(ids), 8)
        self.assertEqual({r[2] for r in EXPANSION_40}, set(ANCHORS))
        self.assertEqual(sum(r[0] in ids for r in LIBRARY), len(ids))
        for _, _, _, extras, steps, minutes in EXPANSION_40:
            self.assertEqual(len(set(extras)), len(extras))
            self.assertEqual(len({heading for heading, _ in steps}), 3)
            self.assertTrue(all(re.fullmatch(r"[0-9.]+(?:g|ml|個|枚|本)", row[1]) for row in extras))
            self.assertGreater(minutes, 0)
        plans = [p for p in select_recipes({}, self.now.date()) if p["slug"] in ids]
        self.assertEqual(len(plans), 8)
        self.assertTrue(all(not p["deals"] and not recipe_nutrition_totals(p) for p in plans))
        self.assertIn("約30分", INCLUDED_WAIT["rice-sakura-shrimp-scallion-steam-pan"])
        self.assertIn("約10分", INCLUDED_WAIT["pasta-dried-tomato-hazelnut-crumb-baked"])
        self.assertIn("中心まで固めて", str(EXPANSION_40[6][4]))
        self.assertIn("室温に長く置かず", str(EXPANSION_40[7][4]))

    def test_expansion_41_is_distinct_and_servings_fail_closed(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_41, LIBRARY
        from pantry_recipe_timing import INCLUDED_WAIT
        from pantry_product_nutrition import recipe_nutrition_totals
        ids = {r[0] for r in EXPANSION_41}
        self.assertEqual(len(ids), 8)
        self.assertEqual({r[2] for r in EXPANSION_41}, set(ANCHORS))
        self.assertEqual(sum(r[0] in ids for r in LIBRARY), len(ids))
        for _, _, _, extras, steps, minutes in EXPANSION_41:
            self.assertEqual(len(set(extras)), len(extras))
            self.assertEqual(len({heading for heading, _ in steps}), 3)
            self.assertTrue(all(re.fullmatch(r"[0-9.]+(?:g|ml|個|枚|本)", row[1]) for row in extras))
            self.assertGreater(minutes, 0)
        plans = [p for p in select_recipes({}, self.now.date()) if p["slug"] in ids]
        self.assertEqual(len(plans), 8)
        self.assertTrue(all(not p["deals"] and not recipe_nutrition_totals(p) for p in plans))
        self.assertIn("約30分", INCLUDED_WAIT["rice-roast-leek-pot-rice-with-lemon"])
        self.assertIn("約20分", INCLUDED_WAIT["curry-pumpkin-layered-yogurt-mash"])
        self.assertIn("中心75℃で1分以上", str(EXPANSION_41[2][4]))
        self.assertIn("生の粉を味見しない", str(EXPANSION_41[4][4]))

    def test_expansion_42_is_distinct_and_servings_fail_closed(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_42, LIBRARY
        from pantry_product_nutrition import recipe_nutrition_totals
        ids = {r[0] for r in EXPANSION_42}
        self.assertEqual(len(ids), 8)
        self.assertEqual({r[2] for r in EXPANSION_42}, set(ANCHORS))
        self.assertEqual(sum(r[0] in ids for r in LIBRARY), len(ids))
        for _, _, _, extras, steps, minutes in EXPANSION_42:
            self.assertEqual(len(set(extras)), len(extras))
            self.assertEqual(len({heading for heading, _ in steps}), 3)
            self.assertTrue(all(re.fullmatch(r"[0-9.]+(?:g|ml|個|枚|本)", row[1]) for row in extras))
            self.assertGreater(minutes, 0)
        plans = [p for p in select_recipes({}, self.now.date()) if p["slug"] in ids]
        self.assertEqual(len(plans), 8)
        self.assertTrue(all(not p["deals"] and not recipe_nutrition_totals(p) for p in plans))
        self.assertIn("鍋つかみ", str(EXPANSION_42[1][4]))
        self.assertIn("中心75℃で1分以上", str(EXPANSION_42[2][4]))
        self.assertIn("中心75℃で1分以上", str(EXPANSION_42[4][4]))
        self.assertIn("硬い茎を取り除く", str(EXPANSION_42[6][4]))
        self.assertGreater(EXPANSION_42[3][5], 40)

    def test_expansion_43_distinct_techniques_and_unverified_values_hidden(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_43, LIBRARY
        from pantry_product_nutrition import recipe_nutrition_totals
        ids = {row[0] for row in EXPANSION_43}
        self.assertEqual(len(ids), 8)
        self.assertEqual({r[2] for r in EXPANSION_43}, set(ANCHORS))
        self.assertNotIn("rice-avgolemono-lemon-egg-bowl", {row[0] for row in LIBRARY})
        self.assertIn("rice-tempered-lemon-egg-cabbage-soup", {row[0] for row in LIBRARY})
        ids.add("rice-eggplant-mushroom-inverted-pot")
        plans = [plan for plan in select_recipes({}, self.now.date()) if plan["slug"] in ids]
        self.assertEqual(len(plans), 9)
        self.assertTrue(all(not plan["deals"] and not recipe_nutrition_totals(plan) for plan in plans))
        self.assertIn("中心75℃で1分以上", str(EXPANSION_43[6][4]))
        self.assertIn("生の生地が残らない", str(EXPANSION_43[3][4]))

    def test_44_distinct_home_methods_and_ice_wait(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_44, LIBRARY
        from pantry_recipe_timing import EXTRA_WAIT
        self.assertEqual(len(EXPANSION_44), 8)
        self.assertEqual({row[2] for row in EXPANSION_44}, set(ANCHORS))
        self.assertEqual(len({row[0] for row in LIBRARY}), len(LIBRARY))
        for row in EXPANSION_44:
            self.assertEqual(len(row[4]), 3)
        self.assertIn("中心75℃で1分以上", str(EXPANSION_44[0][4]))
        self.assertIn("冷凍庫", EXTRA_WAIT[EXPANSION_44[2][0]])
        self.assertIn("皮の表示", str(EXPANSION_44[3][4]))
        self.assertIn("種や硬いへた", str(EXPANSION_44[5][4]))

    def test_45_authored_methods_and_unverified_values(self):
        from pantry_product_nutrition import recipe_nutrition_totals
        from pantry_recipe_library import ANCHORS, EXPANSION_45, LIBRARY
        from pantry_recipe_timing import EXTRA_WAIT
        ids = {row[0] for row in EXPANSION_45}
        self.assertEqual(len(ids), 8)
        self.assertEqual({row[2] for row in EXPANSION_45}, set(ANCHORS))
        self.assertEqual(len(LIBRARY), len({r[0] for r in LIBRARY}))
        self.assertTrue(all(len(row[4]) == 3 for row in EXPANSION_45))
        self.assertIn("水戻し不要", str(EXPANSION_45[0][4]))
        self.assertIn("中心75℃で1分以上", str(EXPANSION_45[4][4]))
        self.assertEqual(EXTRA_WAIT[EXPANSION_45[5][0]], "冷蔵で冷やし固める 約1〜2時間")
        plans = [p for p in select_recipes({}, self.now.date()) if p["slug"] in ids]
        self.assertEqual(len(plans), 8)
        self.assertTrue(all(not p["deals"] and not recipe_nutrition_totals(p) for p in plans))

    def test_full_library_category_coverage(self):
        from collections import Counter
        from pantry_recipe_library import IDEAS, ANCHORS
        counts = Counter(row[2] for row in IDEAS)
        self.assertEqual(set(counts), set(ANCHORS))
        self.assertGreaterEqual(min(counts.values()), 8)
        plans = select_recipes({}, self.now.date())
        self.assertEqual(len(plans), 1000)
        self.assertTrue(all(not p["complete"] and not p["deals"] for p in plans))
        self.assertEqual(len({p["title"] for p in plans}), 1000)

    def test_reference_nutrition_uses_standard_food_and_not_offer(self):
        from pantry_nutrition import reference_portion, render_reference_nutrition
        oats = ("oatmeal", "オートミール", "total_weight_g", 40, "g")
        row = reference_portion(oats)
        self.assertEqual(row["number"], "01004")
        self.assertEqual(row["values"]["energy"], Decimal("140"))
        self.assertEqual(row["values"]["protein"], Decimal("5.48"))
        self.assertEqual(row["values"]["fiber"], Decimal("3.76"))
        rice = reference_portion(("rice", "米（生米）", "total_weight_g", 75, "g"))
        self.assertEqual(rice["values"]["energy"], Decimal("256.5"))
        self.assertIsNone(reference_portion(("pack-rice","パックご飯","count",1,"食")))
        self.assertIsNone(reference_portion(("oatmeal","オートミール","count",1,"食")))
        self.assertIsNone(reference_portion(("oatmeal","オートミール","total_weight_g",0,"g")))
        self.assertIsNone(reference_portion(("oatmeal","加糖オーツ","total_weight_g",40,"g")))
        self.assertEqual(render_reference_nutrition([("granola","グラノーラ","total_weight_g",40,"g")]), "")
        html = render_reference_nutrition([oats])
        self.assertIn("140 kcal", html)
        self.assertIn("5.5 g", html)
        self.assertIn("3.8 g", html)
        self.assertIn("料理全体の合計でもありません", html)
        self.assertIn("01004", html)
        self.assertIn("成分表の丸め値", html)

    def test_reference_extra_vegetables_and_missing_materials(self):
        from pantry_nutrition import reference_extra, render_reference_nutrition
        tomato = reference_extra(("トマト", "150g", "副菜"))
        self.assertEqual(tomato["number"], "06182")
        self.assertEqual(tomato["values"]["energy"], Decimal("30"))
        self.assertEqual(tomato["values"]["fiber"], Decimal("1.5"))
        self.assertEqual(reference_extra(("キャベツ", "80g", "副菜"))["values"]["fiber"], Decimal("1.44"))
        self.assertEqual(reference_extra(("小松菜", "70g", "副菜"))["values"]["protein"], Decimal("1.05"))
        for extra in (("トマト", "1個", "副菜"), ("トマト", "適量", "副菜"), ("カットトマト缶", "150g", "副菜"), ("トマト", "0g", "副菜"), ("トマト", "100ml", "副菜")):
            self.assertIsNone(reference_extra(extra))
        html = render_reference_nutrition([("pasta","乾燥スパゲッティ","total_weight_g",100,"g")], [("トマト","150g","副菜"),("ツナ缶","50g","主菜"),("油・にんにく","適量","")])
        self.assertIn("材料2 / 4項目", html)
        self.assertIn("未計算の材料：ツナ缶、油・にんにく", html)
        self.assertIn("可食部と仮定", html)
        self.assertIn("料理全体の合計でもありません", html)
        self.assertIn("30 kcal", html)
        self.assertIn("347 kcal", html)
        self.assertNotIn("377 kcal", html)

    def test_protein_food_reference_assumptions(self):
        from pantry_nutrition import reference_extra, render_reference_nutrition
        cases = [("鶏むね肉", "80g", "11220", "18.64"),
                 ("鶏ひき肉", "90g", "11230", "15.75"),
                 ("豚ひき肉", "60g", "11163", "10.62"),
                 ("さば水煮缶", "80g", "10164", "16.72"),
                 ("油揚げ", "30g", "04040", "7.02")]
        for label, amount, number, protein in cases:
            with self.subTest(label=label):
                row = reference_extra((label, amount, "主菜"))
                self.assertEqual(row["number"], number)
                self.assertEqual(row["values"]["protein"], Decimal(protein))
        for label in ("鶏肉", "鶏もも肉", "合いびき肉", "豆腐", "ツナ缶", "さば味噌煮缶"):
            self.assertIsNone(reference_extra((label, "80g", "主菜")))
        html = render_reference_nutrition([], [(label, amount, "主菜") for label, amount, _, _ in cases])
        self.assertIn("皮なしの若どりを仮定", html)
        self.assertIn("汁の扱い・商品で値が異なります", html)
        self.assertIn("油抜き前の重量・成分", html)
        self.assertIn("料理全体の合計でもありません", html)
        self.assertIn("推定値", html)

    def test_egg_milk_and_vegetable_reference_conversions(self):
        from pantry_nutrition import reference_extra, render_reference_nutrition
        egg = reference_extra(("卵", "1個", "主菜"))
        self.assertEqual(egg["grams"], Decimal("50"))
        self.assertEqual(egg["values"]["energy"], Decimal("71"))
        self.assertEqual(egg["values"]["protein"], Decimal("6.1"))
        milk = reference_extra(("牛乳", "150ml", "牛乳・乳製品"))
        self.assertEqual(milk["grams"], Decimal("154.8"))
        self.assertEqual(milk["values"]["energy"], Decimal("94.428"))
        self.assertEqual(reference_extra(("無糖ヨーグルト","150g","牛乳・乳製品"))["values"]["protein"], Decimal("5.4"))
        self.assertEqual(reference_extra(("にんじん","40g","副菜"))["values"]["fiber"], Decimal("1.12"))
        self.assertEqual(reference_extra(("ほうれん草","80g","副菜"))["values"]["protein"], Decimal("1.76"))
        for extra in (("卵","2個","主菜"),("牛乳","0ml","牛乳・乳製品"),("低脂肪乳","150ml","牛乳・乳製品"),("豆腐","100g","主菜"),("無糖ヨーグルト","1個","牛乳・乳製品")):
            self.assertIsNone(reference_extra(extra))
        html = render_reference_nutrition([], [("卵","1個","主菜"),("牛乳","150ml","牛乳・乳製品"),("豆腐","100g","主菜")])
        self.assertIn("50gと仮定", html)
        self.assertIn("100mL＝103.2g", html)
        self.assertIn("未計算の材料：豆腐", html)
        self.assertIn("材料2 / 3項目", html)

    def test_mushroom_fruit_and_explicit_tofu_references(self):
        from pantry_nutrition import reference_extra, render_reference_nutrition, coverage_summary
        from pantry_recipe_library import extra_ingredients
        cases = [
            ("しめじ", "70g", "08016", "18.2"),
            ("まいたけ", "80g", "08028", "17.6"),
            ("バナナ", "1/2本", "07107", "46.5"),
            ("りんご", "80g", "07176", "44.8"),
            ("木綿豆腐", "150g", "04032", "109.5"),
            ("絹ごし豆腐", "120g", "04033", "67.2"),
        ]
        for label, amount, number, energy in cases:
            with self.subTest(label=label):
                row = reference_extra((label, amount, ""))
                self.assertEqual(row["number"], number)
                self.assertEqual(row["values"]["energy"], Decimal(energy))
        self.assertIsNone(reference_extra(("豆腐", "100g", "主菜")))
        self.assertIsNone(reference_extra(("バナナ", "2本", "果物")))
        self.assertEqual(extra_ingredients("rice-mapotofu")[0][0], "木綿豆腐")
        self.assertEqual(extra_ingredients("cup-tofu")[0][0], "絹ごし豆腐")
        html = render_reference_nutrition([], [("バナナ","1/2本","果物"), ("りんご","80g","果物")])
        self.assertIn("可食部を100gと仮定", html)
        self.assertIn("皮つきのりんご", html)
        plans = select_recipes({}, self.now.date())
        summary = coverage_summary(plans)
        self.assertEqual(summary["recipes"], 1000)
        self.assertGreater(summary["recipes_with_reference"], 0)
        self.assertLessEqual(summary["mapped_ingredients"], summary["ingredients"])
        self.assertNotIn("豆腐", summary["missing"])
        self.assertIn("パックご飯", summary["missing"])

    def test_library_reference_coverage_snapshot(self):
        from pantry_nutrition import coverage_summary
        from pantry_recipe_library import IDEAS
        from pantry_recipes import RECIPES
        baseline_ids = {row[0] for row in IDEAS + RECIPES}
        baseline = [plan for plan in select_recipes({}, self.now.date()) if plan["slug"] in baseline_ids]
        summary = coverage_summary(baseline)
        self.assertEqual(summary["ingredients"], 431)
        self.assertEqual(summary["mapped_ingredients"], 275)
        self.assertEqual(summary["recipes_with_reference"], 96)
        self.assertEqual(summary["fully_mapped_recipes"], 30)

    def test_editorial_recipe_steps_are_numbered_and_keep_cooking_cautions(self):
        from pantry_recipe_library import EXPANSION_06
        from pantry_recipes import render_recipe_method
        shelf = render_recipe_shelf({}, self.now)
        self.assertEqual(shelf.count('<ol class="recipe-steps">'), 860)
        for slug, _, _, _, method, _ in EXPANSION_06:
            with self.subTest(recipe=slug):
                self.assertIn(len(method), (3, 4))
                self.assertEqual(len({heading for heading, _ in method}), len(method))
                self.assertTrue(all(heading and body.endswith("。") for heading, body in method))
        self.assertIn('<strong>卵の白身も黄身も固める</strong>', shelf)
        self.assertIn('中心まで完全に固める。', shelf)
        self.assertIn('冷やし固める時間は含まない。', shelf)
        self.assertIn('くるみを含む。', shelf)
        self.assertEqual(render_recipe_method("従来の本文。"), "<p>従来の本文。</p>")
        self.assertIn('&lt;確認&gt;', render_recipe_method((("<確認>", "本文。"),)))

    def test_expansion_24_preserves_stock_safety_and_has_distinct_methods(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_24
        from pantry_recipes import serving_estimate

        self.assertEqual(len(EXPANSION_24), len(ANCHORS))
        self.assertEqual({r[2] for r in EXPANSION_24}, set(ANCHORS))
        ids = {r[0] for r in EXPANSION_24}
        plans = {p["slug"]: p for p in select_recipes({}, self.now.date()) if p["slug"] in ids}
        self.assertEqual(plans.keys(), ids)
        self.assertEqual(len({tuple(h for h, _ in r[4]) for r in EXPANSION_24}), len(ids))
        for slug, _, _, ingredients, method, minutes in EXPANSION_24:
            with self.subTest(recipe=slug):
                self.assertEqual(len(method), 3)
                self.assertTrue(all(h and body.endswith("。") for h, body in method))
                self.assertTrue(all(re.fullmatch(r"\d+(?:\.\d+)?(?:g|ml|個|枚)", amount) for _, amount, _ in ingredients))
                self.assertFalse(plans[slug]["deals"])
                self.assertTrue(all(not serving_estimate(plans[slug], n)["nutrients"] for n in range(1, 7)))
                self.assertGreater(minutes, 0)
        steps = {r[0]: " ".join(body for _, body in r[4]) for r in EXPANSION_24}
        self.assertIn("中心75℃1分以上", steps["oat-savory-leek-parmesan-baked-cup"])
        self.assertIn("中心75℃1分以上", steps["granola-mikan-upside-down-skillet-cake"])
        self.assertIn("飲用できる冷水", steps["bag-noodles-pressed-cucumber-tahini-cold"])

    def test_expansion_25_is_complete_and_keeps_one_earlier_yogurt_bark(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_25, LIBRARY
        from pantry_recipes import serving_estimate
        self.assertEqual(len(EXPANSION_25), 8)
        self.assertEqual({r[2] for r in EXPANSION_25}, set(ANCHORS))
        ids = {r[0] for r in EXPANSION_25}
        meals = {p["slug"]: p for p in select_recipes({}, self.now.date()) if p["slug"] in ids}
        self.assertEqual(meals.keys(), ids)
        self.assertEqual(len({tuple(h for h, _ in r[4]) for r in EXPANSION_25}), len(ids))
        for slug, _, _, ingredients, steps, minutes in EXPANSION_25:
            with self.subTest(recipe=slug):
                self.assertTrue(minutes >= 15)
                self.assertEqual(len(steps), 3)
                self.assertTrue(all(h and t.endswith("。") for h, t in steps))
                self.assertTrue(all(re.fullmatch(r"\d+(?:\.\d+)?(?:g|ml|個|枚)", n) for _, n, _ in ingredients))
                self.assertTrue(all(not serving_estimate(meals[slug], n)["nutrients"] for n in range(1, 7)))
        all_ids = {r[0] for r in LIBRARY}
        self.assertIn("granola-yogurt-freezer-bark", all_ids)
        self.assertIn("granola-mikan-upside-down-skillet-cake", all_ids)
        self.assertNotIn("granola-mikan-yogurt-freezer-bark", all_ids)
        source = {r[0]: " ".join(t for _, t in r[4]) for r in EXPANSION_25}
        self.assertIn("中心75℃1分以上", source["pack-rice-cod-potato-parchment-packet"])
        self.assertIn("調理時間に浸水は含まない", source["rice-griddle-soaked-rice-chive-crepes"])
        self.assertIn("そば・乳・くるみを含む", source["oat-buckwheat-milk-porridge-toasted-walnut"])

    def test_expansion_26_adds_eight_distinct_preparations_to_reach_300(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_26, LIBRARY
        from pantry_recipes import serving_estimate

        self.assertEqual(set(r[2] for r in EXPANSION_26), set(ANCHORS))
        self.assertEqual(len(EXPANSION_26), 8)
        self.assertEqual(len({r[1] for r in LIBRARY}), len(LIBRARY))
        ids = {r[0] for r in EXPANSION_26}
        plans = {r["slug"]: r for r in select_recipes({}, self.now.date()) if r["slug"] in ids}
        self.assertEqual(plans.keys(), ids)
        for slug, _, _, extras, method, minutes in EXPANSION_26:
            with self.subTest(recipe=slug):
                self.assertEqual(len(method), 3)
                self.assertGreaterEqual(minutes, 17)
                self.assertTrue(all(h and t.endswith("。") for h, t in method))
                self.assertTrue(all(re.fullmatch(r"\d+(?:\.\d+)?(?:g|ml|枚)", amount) for _, amount, _ in extras))
                self.assertTrue(all(not serving_estimate(plans[slug], n)["nutrients"] for n in range(1, 7)))
        source = {r[0]: " ".join(t for _, t in r[4]) for r in EXPANSION_26}
        self.assertIn("火をつけないまま", source["pasta-cacio-e-pepe-off-heat"])
        self.assertIn("75℃1分以上", source["bag-noodles-clear-pork-ginger-wonton"])
        self.assertIn("対応表示のない袋", source["curry-barley-cabbage-layered-pot"])
        self.assertIn("熱い中身をミルに入れない", source["oat-toasted-cinnamon-warm-drink"])

    def test_expansion_27_adds_eight_distinct_preparations_for_308(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_27, LIBRARY
        from pantry_recipe_timing import EXTRA_WAIT, INCLUDED_WAIT
        from pantry_recipes import serving_estimate
        self.assertEqual(len(EXPANSION_27), 8)
        self.assertEqual({r[2] for r in EXPANSION_27}, set(ANCHORS))
        ids = {r[0] for r in EXPANSION_27}
        self.assertEqual(len(ids), 8)
        self.assertFalse(ids & (EXTRA_WAIT.keys() | INCLUDED_WAIT.keys()))
        self.assertEqual(len(set(r[1] for r in LIBRARY)), len(LIBRARY))
        plans = {p["slug"]: p for p in select_recipes({}, self.now.date()) if p["slug"] in ids}
        for slug, _, _, amounts, steps, minutes in EXPANSION_27:
            with self.subTest(recipe=slug):
                self.assertEqual(len(steps), 3)
                self.assertTrue(all(heading and instruction.endswith("。") for heading, instruction in steps))
                self.assertTrue(all(re.fullmatch(r"(?:小さじ|大さじ)\d+(?:\.\d+)?|\d+(?:\.\d+)?(?:g|ml|個)", val)
                                    for _, val, _ in amounts))
                for servings in range(1, 7):
                    self.assertFalse(serving_estimate(plans[slug], servings)["nutrients"])
        methods={r[0]: " ".join(text for _, text in r[4]) for r in EXPANSION_27}
        self.assertIn("加熱前の生地は味見しない", methods["pack-rice-mint-tempered-yogurt-soup"])
        self.assertIn("乾燥豆をそのまま使わない", methods["rice-coconut-kidney-bean-thyme-steam"])
        self.assertIn("生の生地は口にしない", methods["curry-steamed-chickpea-flour-khaman"])
        self.assertIn("中心75℃で1分以上", methods["oat-egg-drop-dumplings-clear-broth"])
        self.assertIn("中心75℃で1分以上", methods["granola-apple-meringue-shallow-souffle"])
        self.assertIn("加熱が必要と表示される商品はこの方法では使わない", methods["bag-noodles-cold-soymilk-sesame-kongguksu"])
        self.assertIn("くるみのアレルギーがある人には供さない", methods["cup-noodles-roasted-pepper-walnut-muhammara"])

    def test_expansion_28_includes_safe_distinct_scaled_preparations(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_28, LIBRARY
        from pantry_recipes import serving_estimate
        self.assertEqual(len(EXPANSION_28), 8)
        self.assertEqual({row[2] for row in EXPANSION_28}, set(ANCHORS))
        self.assertEqual(len({row[1] for row in LIBRARY}), len(LIBRARY))
        plans = {p["slug"]: p for p in select_recipes({}, self.now.date())}
        self.assertEqual(len(plans), 1000)
        for slug, _, _, extras, steps, minutes in EXPANSION_28:
            with self.subTest(slug=slug):
                self.assertEqual(len(steps), 3)
                self.assertTrue(all(title and text.endswith("。") for title, text in steps))
                self.assertTrue(all(re.fullmatch(r"(?:小さじ|大さじ)\d+(?:\.\d+)?|\d+(?:\.\d+)?(?:g|ml|個)", amount)
                                    for _, amount, _ in extras))
                for n in range(1, 7):
                    self.assertFalse(serving_estimate(plans[slug], n)["nutrients"])
        methods = {r[0]: " ".join(text for _, text in r[4]) for r in EXPANSION_28}
        self.assertIn("生肉の漬け汁はたれにしない", methods["rice-lemongrass-pork-comtam-white-rice"])
        self.assertIn("緑が広がったものは使わない", methods["curry-potato-julienne-galette-dip"])
        self.assertIn("砂糖や果物を加えていない", methods["granola-plain-crumb-crusted-cod-lemon"])
        self.assertIn("えびのアレルギーがある人には供さない", methods["bag-noodles-shrimp-coconut-laksa-style"])
        self.assertIn("木のようじをすべて取り除き", methods["cup-noodles-simmered-egg-tofu-pouch"])

    def test_expansion_29_preparations_and_safety_are_distinct(self):
        from pantry_recipe_library import EXPANSION_29, LIBRARY, ANCHORS
        self.assertEqual(len(EXPANSION_29), 8)
        self.assertEqual({r[2] for r in EXPANSION_29}, set(ANCHORS))
        self.assertEqual(len({r[0] for r in LIBRARY}), len(LIBRARY))
        self.assertEqual(len({r[1] for r in LIBRARY}), len(LIBRARY))
        self.assertEqual(len({r[4][0][0] for r in EXPANSION_29}), 8)
        from pantry_recipes import scale_extra_quantity
        for _, _, _, amounts, methods, minutes in EXPANSION_29:
            for _, quantity, _ in amounts:
                self.assertRegex(quantity, r"^\d+(?:\.\d+)?(?:g|ml|個|枚)$")
                for people in range(1, 7):
                    self.assertNotIn("調整", scale_extra_quantity(quantity, people))
            self.assertEqual(len(methods), 3)
            self.assertGreater(minutes, 15)
        by_slug = {r[0]: " ".join(text for _, text in r[4]) for r in EXPANSION_29}
        for slug in ("pack-rice-tofu-steamed-egg-rice-cup", "rice-braised-squid-and-ginger-shiso-fold",
                     "oatmeal-chicken-patties-in-scallion-broth", "granola-baked-cocoa-meringue-crisps",
                     "bag-noodles-charred-onion-anise-broth"):
            self.assertIn("75℃", by_slug[slug])
        self.assertIn("付属スープは使わず", by_slug["bag-noodles-charred-onion-anise-broth"])
        self.assertIn("加熱殺菌乳", by_slug["pasta-roasted-grapes-and-goat-cheese"])

    def test_expansion_30_preparations_scale_without_unverified_nutrition(self):
        from pantry_recipe_library import EXPANSION_30, LIBRARY, ANCHORS
        from pantry_recipes import serving_estimate, scale_extra_quantity
        self.assertEqual(len(EXPANSION_30), 8)
        self.assertEqual({r[2] for r in EXPANSION_30}, set(ANCHORS))
        self.assertEqual(len({r[0] for r in LIBRARY}), len(LIBRARY))
        self.assertEqual(len({r[1] for r in LIBRARY}), len(LIBRARY))
        self.assertEqual(len({r[4][0][0] for r in EXPANSION_30}), 8)
        plans = {p["slug"]: p for p in select_recipes({}, self.now.date())}
        for slug, _, _, amounts, methods, minutes in EXPANSION_30:
            self.assertEqual(len(methods), 3)
            self.assertGreater(minutes, 15)
            for _, quantity, _ in amounts:
                self.assertRegex(quantity, r"^\d+(?:\.\d+)?(?:g|ml|個|枚)$")
                for people in range(1, 7):
                    self.assertNotIn("調整", scale_extra_quantity(quantity, people))
            for people in range(1, 7):
                self.assertFalse(serving_estimate(plans[slug], people)["nutrients"])
        methods = {r[0]: " ".join(text for _, text in r[4]) for r in EXPANSION_30}
        self.assertIn("75℃で1分以上", methods["pack-rice-lemon-egg-broth"])
        self.assertIn("無糖の水煮", methods["rice-black-soybean-sticky-style"])
        self.assertIn("緑色が広がったじゃがいもは使わない", methods["curry-potato-gnocchi-dip"])
        self.assertIn("えびアレルギーのある人には供さない", methods["oatmeal-steamed-daikon-griddle-cakes"])
        self.assertIn("卵液が残らないまで火を通して", methods["cup-noodles-black-vinegar-wood-ear-egg"])
        self.assertIn("麺自体に味がついている場合はしょうゆなし", methods["bag-noodles-crisp-disc-okra-glaze"])

    def test_specific_granola_recipe_never_substitutes_a_broad_aisle_offer(self):
        catalog = self.catalog()
        # Populate an active granola aisle with three valid offers, all of a generic type.
        sample = dict(catalog["pack-rice"][0][0], quantity={"total_weight_g": 1200})
        catalog["granola"] = ([sample, sample, sample], [])
        plans = {p["slug"]: p for p in select_recipes(catalog, self.now.date())}
        ordinary = plans["granola-yogurt"]
        self.assertTrue(ordinary["complete"])
        plain = plans["granola-plain-crumb-crusted-cod-lemon"]
        self.assertFalse(plain["complete"])
        self.assertEqual(plain["chosen"], [None])
        self.assertEqual(plain["deals"], 0)
        self.assertEqual(plain["ingredients"][0][1], "グラノーラ（加糖・果物なし）")
        html = render_recipe_shelf(catalog, self.now)
        card = html.split('id="recipe-granola-plain-crumb-crusted-cod-lemon"', 1)[1].split("</article>", 1)[0]
        self.assertIn("条件に合う掲載商品は未確認", card)
        self.assertIn("categories/granola/", card)
        self.assertNotIn('data-affiliate=', card)
        self.assertNotIn('class="recipe-portion"', card)

    def test_eleventh_batch_has_complete_methods_and_preserves_nutrition_guard(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_11
        from pantry_recipes import serving_estimate
        self.assertEqual(len(EXPANSION_11), 8)
        self.assertEqual({row[2] for row in EXPANSION_11}, set(ANCHORS))
        ids = {row[0] for row in EXPANSION_11}
        plans = [p for p in select_recipes({}, self.now.date()) if p["slug"] in ids]
        self.assertEqual({p["slug"] for p in plans}, ids)
        self.assertTrue(all(not p["complete"] and not p["deals"] for p in plans))
        for slug, _, _, ingredients, method, minutes in EXPANSION_11:
            with self.subTest(recipe=slug):
                self.assertEqual(len(method), 3)
                self.assertTrue(all(name and text.endswith("。") for name,text in method))
                self.assertTrue(all(amount not in ("少量","適量") for _,amount,_ in ingredients))
                self.assertGreater(minutes, 0)
                q = next(p for p in plans if p["slug"] == slug)
                self.assertTrue(all(not serving_estimate(q, n)["nutrients"] for n in range(1,7)))

    def test_twelfth_batch_has_complete_methods_and_preserves_nutrition_guard(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_12
        from pantry_recipes import serving_estimate
        self.assertEqual(len(EXPANSION_12), 8)
        self.assertEqual({row[2] for row in EXPANSION_12}, set(ANCHORS))
        ids = {row[0] for row in EXPANSION_12}
        plans = [p for p in select_recipes({}, self.now.date()) if p["slug"] in ids]
        self.assertEqual({p["slug"] for p in plans}, ids)
        self.assertTrue(all(not p["complete"] and not p["deals"] for p in plans))
        self.assertEqual(len({tuple(heading for heading, _ in row[4]) for row in EXPANSION_12}), 8)
        for slug, _, _, ingredients, method, minutes in EXPANSION_12:
            with self.subTest(recipe=slug):
                self.assertEqual(len(method), 3)
                self.assertTrue(all(name and text.endswith("。") for name,text in method))
                self.assertTrue(all(re.fullmatch(r"\d+(?:\.\d+)?(?:g|ml|個)", amount) for _,amount,_ in ingredients))
                self.assertGreater(minutes, 0)
                q = next(p for p in plans if p["slug"] == slug)
                self.assertTrue(all(not serving_estimate(q, n)["nutrients"] for n in range(1,7)))

    def test_seventh_batch_has_curated_anchors_and_numbered_methods(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_07
        self.assertEqual(len(EXPANSION_07), 8)
        self.assertEqual({row[2] for row in EXPANSION_07}, set(ANCHORS))
        for slug, title, anchor, extras, method, mins in EXPANSION_07:
            with self.subTest(recipe=slug):
                self.assertEqual(len(method), 3)
                self.assertTrue(all(heading and text.endswith("。") for heading, text in method))
                self.assertTrue(all(re.fullmatch(r"\d+(?:\.\d+)?(?:g|ml|個|枚)", qty) for _, qty, _ in extras))
                self.assertGreaterEqual(mins, 15)

    def test_fourteenth_batch_adds_eight_distinct_methods_without_unverified_totals(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_14, LIBRARY
        from pantry_product_nutrition import recipe_nutrition_totals
        self.assertEqual(len(EXPANSION_14), 8)
        self.assertEqual({row[2] for row in EXPANSION_14}, set(ANCHORS))
        old = {repr(row[4]) for row in LIBRARY if row not in EXPANSION_14}
        plans = {p["slug"]: p for p in select_recipes({}, self.now.date())}
        for slug, _, _, extras, method, minutes in EXPANSION_14:
            with self.subTest(slug=slug):
                self.assertNotIn(repr(method), old)
                self.assertEqual(len({t for t, _ in method}), 3)
                self.assertTrue(all(body.endswith("。") for _, body in method))
                self.assertTrue(all(re.fullmatch(r"(?:[1-9]\d*|0)(?:\.\d+)?(?:g|ml|枚)", n) for _, n, _ in extras))
                self.assertGreaterEqual(minutes, 15)
                self.assertFalse(plans[slug]["deals"])
                self.assertIsNone(recipe_nutrition_totals(plans[slug]))

    def test_thirteenth_batch_keeps_eight_distinct_methods_and_no_full_nutrition(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_13, LIBRARY
        self.assertEqual(len(EXPANSION_13), 8)
        self.assertEqual({row[2] for row in EXPANSION_13}, set(ANCHORS))
        old_steps = {str(row[4]) for row in LIBRARY if row not in EXPANSION_13}
        for slug, _, _, extras, steps, minutes in EXPANSION_13:
            with self.subTest(slug=slug):
                self.assertEqual(len(steps), 3)
                self.assertEqual(len({h for h, _ in steps}), 3)
                self.assertNotIn(str(steps), old_steps)
                self.assertTrue(all(re.fullmatch(r"[1-9]\d*(?:\.\d+)?(?:g|ml|個)|0\.[1-9]\d*(?:g|ml)", qty) for _, qty, _ in extras))
                self.assertTrue(all(desc.endswith("。") for _, desc in steps))
                self.assertGreaterEqual(minutes, 15)
        plans = {plan["slug"]: plan for plan in select_recipes({}, self.now.date())}
        for slug, *_ in EXPANSION_13:
            self.assertFalse(plans[slug]["complete"])
            self.assertFalse(plans[slug]["deals"])

    def test_eighth_batch_has_curated_methods_and_preparation_notes(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_08
        self.assertEqual(len(EXPANSION_08), 8)
        self.assertEqual({q[2] for q in EXPANSION_08}, set(ANCHORS))
        for slug, _, _, extras, method, _ in EXPANSION_08:
            with self.subTest(slug=slug):
                self.assertEqual(len(method), 3)
                self.assertEqual(len({heading for heading, _ in method}), 3)
                self.assertTrue(all(text.endswith("。") for _, text in method))
                self.assertTrue(all(re.fullmatch(r"\d+(?:\.\d+)?(?:g|ml|個|枚)", qty) for _, qty, _ in extras))
        shelf = render_recipe_shelf({}, self.now)
        for cue in ("75℃で1分以上", "干し貝柱を戻す時間は含まない", "凍らせる時間は含まない"):
            self.assertIn(cue, shelf)

    def test_fifth_expansion_has_all_eight_anchors_and_portion_ready_ingredients(self):
        from pantry_recipe_library import ANCHORS, EXPANSION_05, LIBRARY

        self.assertEqual(len(EXPANSION_05), 8)
        self.assertEqual({recipe[2] for recipe in EXPANSION_05}, set(ANCHORS))
        self.assertEqual(len({row[0] for row in LIBRARY}), len(LIBRARY))
        self.assertEqual(len({row[1] for row in LIBRARY}), len(LIBRARY))
        for slug, title, _, extras, method, minutes in EXPANSION_05:
            with self.subTest(recipe=slug):
                self.assertGreaterEqual(len(extras), 4)
                self.assertEqual(len({m[0] for m in extras}), len(extras))
                self.assertTrue(all(re.fullmatch(r"\d+(?:\.\d+)?(?:g|ml|個)", m[1]) for m in extras))
                self.assertTrue(title and method.endswith("。") and 15 <= minutes <= 60)
                self.assertNotIn("今日作れる", method)

    def test_fourth_expansion_keeps_real_weekday_portions_without_price_or_nutrition_claims(self):
        from pantry_recipe_library import EXPANSION_04, LIBRARY
        from pantry_product_nutrition import recipe_nutrition_totals
        from pantry_recipes import scale_extra_quantity, serving_estimate
        self.assertEqual(len(EXPANSION_04), 8)
        self.assertEqual(len({row[0] for row in LIBRARY}), len(LIBRARY))
        self.assertEqual(len({row[1] for row in LIBRARY}), len(LIBRARY))
        self.assertEqual(len({row[2] for row in EXPANSION_04}), 7)
        plans = {p["slug"]: p for p in select_recipes({}, self.now.date())}
        for slug, _, category, extras, method, minutes in EXPANSION_04:
            with self.subTest(slug=slug):
                plan = plans[slug]
                self.assertEqual(plan["ingredients"][0][0], category)
                self.assertEqual(plan["extras"], extras)
                self.assertTrue(all(q != scale_extra_quantity(q, 3) for _, q, _ in extras))
                self.assertFalse(plan["complete"])
                self.assertFalse(plan["deals"])
                self.assertIsNone(recipe_nutrition_totals(plan))
                self.assertFalse(serving_estimate(plan, 3)["nutrients"])
                self.assertGreater(len(method), 90)
                self.assertGreaterEqual(minutes, 12)
        self.assertEqual(scale_extra_quantity("0.4g", 3), "1.2g")
        self.assertEqual(scale_extra_quantity("90g", 3), "270g")

    def test_third_expansion_checks_quantities_sources_and_price_bounds(self):
        from pantry_recipe_library import EXPANSION_03
        from pantry_product_nutrition import recipe_nutrition_totals
        from pantry_recipes import scale_extra_quantity
        self.assertEqual(len(EXPANSION_03), 8)
        self.assertEqual(len({row[2] for row in EXPANSION_03}), 7)
        plans = {p["slug"]: p for p in select_recipes({}, self.now.date())}
        for slug, _, category, extras, method, minutes in EXPANSION_03:
            with self.subTest(slug=slug):
                plan = plans[slug]
                self.assertEqual(plan["ingredients"][0][0], category)
                self.assertEqual(plan["extras"], extras)
                self.assertTrue(all(q != scale_extra_quantity(q, 3) for _, q, _ in extras))
                self.assertFalse(plan["complete"])
                self.assertFalse(plan["deals"])
                self.assertIsNone(recipe_nutrition_totals(plan))
                self.assertGreater(len(method), 75)
                self.assertGreaterEqual(minutes, 15)

    def test_second_expansion_keeps_price_and_nutrition_boundaries(self):
        from pantry_recipe_library import EXPANSION_02
        from pantry_product_nutrition import recipe_nutrition_totals
        from pantry_recipes import serving_estimate, scale_extra_quantity, render_saved_recipes
        self.assertEqual(len(EXPANSION_02), 8)
        offers = {p["slug"]: p for p in select_recipes(self.catalog(), self.now.date())}
        empty = {p["slug"]: p for p in select_recipes({}, self.now.date())}
        saved = render_saved_recipes()
        for slug, _, category, extras, _, _ in EXPANSION_02:
            with self.subTest(slug=slug):
                self.assertEqual(offers[slug]["ingredients"][0][0], category)
                self.assertEqual(offers[slug]["extras"], extras)
                self.assertTrue(all(q != scale_extra_quantity(q, 3) for _, q, _ in extras))
                self.assertEqual(offers[slug]["deals"], int(category == "pack-rice"))
                self.assertFalse(empty[slug]["deals"])
                self.assertFalse(empty[slug]["complete"])
                self.assertIsNone(recipe_nutrition_totals(offers[slug]))
                self.assertFalse(serving_estimate(offers[slug], 6)["nutrients"])
                self.assertIn(f'href="../#recipe-{slug}"', saved)

    def test_first_expansion_portions_and_verified_offer_gate(self):
        from pantry_recipe_library import EXPANSION_01
        from pantry_recipes import scale_extra_quantity, render_saved_recipes
        self.assertEqual(len(EXPANSION_01), 8)
        plans = {plan["slug"]:plan for plan in select_recipes(self.catalog(), self.now.date())}
        for slug, _, category, extras, _, _ in EXPANSION_01:
            with self.subTest(slug=slug):
                self.assertEqual(plans[slug]["ingredients"][0][0], category)
                self.assertEqual(plans[slug]["extras"], extras)
                self.assertTrue(all(scale_extra_quantity(q, 1) == q and scale_extra_quantity(q, 3) != q
                                    for _, q, _ in extras))
        html = render_recipe_shelf(self.catalog(), self.now)
        self.assertEqual(plans["rice-inari-edamame"]["deals"], 1)
        self.assertFalse(plans["noodle-crisp-cabbage"]["complete"])
        self.assertIn('id="recipe-rice-inari-edamame"', html)
        self.assertIn('href="../#recipe-rice-inari-edamame"', render_saved_recipes())

    def test_exact_product_nutrition_label_and_missing_fiber(self):
        from pantry_product_nutrition import RECORDS, product_nutrition, render_product_nutrition
        from copy import deepcopy
        record = RECORDS["irisplaza-r:10000903"]
        item = self.offer("pack-rice", 1, 4440, "count", 40)
        item.update(id="irisplaza-r:10000903", name=record["raw_name"], raw_name=record["raw_name"], shop=record["shop"])
        item["url"] = "https://hb.afl.rakuten.co.jp/hgc/test/?" + urlencode({"pc": "https://item.rakuten.co.jp/irisplaza-r/1901913/"})
        item["quantity"].update(unit_weight_g=180, total_weight_g=7200)
        spec = ("pack-rice", "パックご飯", "count", 1, "食")
        row = product_nutrition(item, spec)
        self.assertEqual(row["values"]["energy"], Decimal("259"))
        self.assertEqual(row["values"]["protein"], Decimal("4.1"))
        self.assertIsNone(row["values"]["fiber"])
        html = render_product_nutrition(item, spec)
        self.assertIn("259 kcal", html)
        self.assertIn("食物繊維</dt><dd>未確認", html)
        self.assertIn("メーカー公式の商品情報", html)
        self.assertIn("料理全体の栄養量ではありません", html)
        for field, value in (("id","other:10000903"),("raw_name","別商品"),("name","別商品"),("shop","別店舗"),("url","https://example.com"),("url","https://hb.afl.rakuten.co.jp/hgc/test/?"+urlencode({"pc":"https://item.rakuten.co.jp/irisplaza-r/other/"}))):
            changed = dict(item, **{field:value})
            self.assertIsNone(product_nutrition(changed, spec))
        for field, value in (("unit_weight_g",200),("count",24),("total_weight_g",8000)):
            changed = deepcopy(item)
            changed["quantity"][field] = value
            self.assertIsNone(product_nutrition(changed, spec))
        self.assertIsNone(product_nutrition(item, ("pack-rice","パックご飯","count",2,"食")))
        catalog = {"pack-rice": ([item, self.offer("rice", 2, 6000, "count", 40), self.offer("rice", 3, 7000, "count", 40)], [])}
        shelf = render_recipe_shelf(catalog, self.now)
        self.assertIn('class="recipe-reference recipe-product-nutrition"', shelf)
        self.assertIn("259 kcal", shelf)
        self.assertNotIn("料理全体の合計 259", shelf)

    def test_200g_pack_rice_label_is_not_reused_for_180g(self):
        from pantry_product_nutrition import RECORDS, product_nutrition, render_product_nutrition
        from copy import deepcopy
        spec = ("pack-rice", "パックご飯", "count", 1, "食")
        for ident in ("kurashikenkou:10219255", "rack-kan:10117025"):
            with self.subTest(ident=ident):
                record = RECORDS[ident]
                item = self.offer("pack-rice", 1, 10000, "count", 80)
                item.update(id=ident, shop=record["shop"], raw_name=record["raw_name"], name=record["raw_name"])
                item["quantity"].update(unit_weight_g=200, total_weight_g=16000)
                item["url"] = "https://hb.afl.rakuten.co.jp/hgc/test/?" + urlencode({"pc":"https://item.rakuten.co.jp"+record["path"]})
                label = product_nutrition(item, spec)
                self.assertEqual(label["values"]["energy"], Decimal("288"))
                self.assertEqual(label["values"]["carbohydrate"], Decimal("65.4"))
                self.assertIsNone(label["values"]["fiber"])
                self.assertIn("1食200g", render_product_nutrition(item, spec))
                self.assertIn("288 kcal", render_product_nutrition(item, spec))
                self.assertNotIn("259 kcal", render_product_nutrition(item, spec))
                changed = deepcopy(item)
                changed["quantity"].update(unit_weight_g=180, total_weight_g=14400)
                self.assertIsNone(product_nutrition(changed, spec))
                self.assertIsNone(product_nutrition(dict(item, id="irisplaza-r:10000903"), spec))


    def test_hachi_curry_and_rice_nutrient_totals_fail_closed(self):
        from pantry_product_nutrition import RECORDS, product_nutrition, recipe_nutrition_totals, render_recipe_nutrition_totals
        from copy import deepcopy
        def matched(ident):
            record = RECORDS[ident]
            item = self.offer(record["category"], 1, 4440, "count", record["count"])
            item.update(id=ident, name=record.get("display_name",record["raw_name"]), raw_name=record["raw_name"], shop=record["shop"])
            item["quantity"].update(unit_weight_g=record["unit_weight_g"], total_weight_g=record["count"] * record["unit_weight_g"])
            item["url"] = "https://hb.afl.rakuten.co.jp/hgc/test/?" + urlencode({"pc":"https://item.rakuten.co.jp"+record["path"]})
            return item
        rice, curry = matched("irisplaza-r:10000903"), matched("misono-support:10200664")
        specs = (("pack-rice", "パックご飯", "count", 1, "食"), ("retort-curry","レトルトカレー","count",1,"食"))
        self.assertEqual(product_nutrition(curry,specs[1])["values"]["energy"], Decimal("135"))
        self.assertIsNone(product_nutrition(curry,specs[0]))
        plan = {"ingredients":specs,"chosen":[{"item":rice},{"item":curry}],"extras":[]}
        totals = recipe_nutrition_totals(plan)
        self.assertEqual(totals["energy"], Decimal("394"))
        self.assertEqual(totals["protein"], Decimal("7.3"))
        self.assertEqual(totals["salt"], Decimal("3.2"))
        self.assertIsNone(totals["fiber"])
        html = render_recipe_nutrition_totals(plan)
        self.assertIn("394 kcal", html)
        self.assertIn("食物繊維</dt><dd>未確認", html)
        self.assertIn("登録材料の栄養合計参考値", html)
        self.assertEqual(render_recipe_nutrition_totals(dict(plan,extras=[("油","適量","")])), "")
        bad = deepcopy(curry)
        bad["quantity"]["unit_weight_g"] = 200
        self.assertIsNone(recipe_nutrition_totals(dict(plan,chosen=[{"item":rice},{"item":bad}])))
        self.assertIsNone(recipe_nutrition_totals(dict(plan,chosen=[{"item":rice},None])))
        self.assertIsNone(recipe_nutrition_totals(dict(plan,chosen=[])))
        curry.update(postage_included=False, shipping_status="extra_or_unknown")
        self.assertIsNone(verified_offer(curry,"count",1,self.now.date()))

    def test_nutrition_filter_metadata_is_only_from_complete_registered_ingredients(self):
        import re
        from pantry_product_nutrition import recipe_nutrition_totals
        plans = select_recipes({}, self.now.date())
        html = render_recipe_shelf({}, self.now)
        self.assertIn('data-recipe-nutrition', html)
        self.assertIn('value="protein-20"', html)
        self.assertIn('丸め前の参考値', html)
        for plan in plans:
            match = re.search(r'<article[^>]+data-recipe="' + re.escape(plan["slug"]) + r'"[^>]*>', html)
            self.assertIsNotNone(match)
            totals = recipe_nutrition_totals(plan) or {}
            for key in ("energy", "protein", "fiber", "salt"):
                attribute = f'data-recipe-nutrient-{key}'
                if totals.get(key) is None:
                    self.assertNotIn(attribute, match.group(0))
                else:
                    self.assertIn(f'{attribute}="{totals[key]:f}"', match.group(0))
        self.assertTrue(any(recipe_nutrition_totals(plan) for plan in plans))

    def test_quantified_seasonings_and_new_reference_coverage(self):
        from pantry_nutrition import reference_extra, render_reference_nutrition
        from pantry_product_nutrition import recipe_nutrition_totals
        oil = reference_extra(("なたね油", "5g", ""))
        self.assertEqual(oil["values"]["energy"], Decimal("44.35"))
        soy = reference_extra(("こいくちしょうゆ", "5g", ""))
        self.assertEqual(soy["values"]["salt"], Decimal("0.725"))
        self.assertIsNone(soy["values"]["fiber"])
        self.assertIn("数値未確認", render_reference_nutrition([], [("こいくちしょうゆ","5g","")]))
        self.assertIsNone(reference_extra(("ツナ缶", "50g", "主菜")))
        plans = {p["slug"]: p for p in select_recipes({}, self.now.date())}
        self.assertEqual(recipe_nutrition_totals(plans["pasta-mushroom"])["salt"], Decimal("0.725"))
        self.assertIsNone(recipe_nutrition_totals(plans["pasta-mushroom"])["fiber"])
        self.assertIsNotNone(recipe_nutrition_totals(plans["pasta-broccoli"]))
        self.assertIsNotNone(recipe_nutrition_totals(plans["oat-pumpkin"]))

    def test_stock_and_garlic_unlock_recipe_totals_without_missing_nutrient_assumptions(self):
        from pantry_nutrition import reference_extra, render_reference_nutrition
        from pantry_product_nutrition import recipe_nutrition_totals
        stock = reference_extra(("かつお・昆布だし（無加塩）","200g",""))
        self.assertEqual(stock["values"]["energy"], Decimal("4"))
        self.assertEqual(stock["values"]["salt"], Decimal("0.2"))
        self.assertIsNone(stock["values"]["fat"])
        self.assertIsNone(stock["values"]["fiber"])
        self.assertIsNone(reference_extra(("だし","200g","")))
        self.assertIsNone(reference_extra(("鶏もも肉","60g","主菜")))
        self.assertIn("食物繊維</dt><dd>数値未確認", render_reference_nutrition([], [("かつお・昆布だし（無加塩）","200g","")]))
        plans = {p["slug"]: p for p in select_recipes({}, self.now.date())}
        for slug in ("pasta-tuna","pasta-chicken","pasta-sardine","oat-egg","oat-tofu","rice-chicken"):
            self.assertIsNotNone(recipe_nutrition_totals(plans[slug]), slug)
        self.assertIsNone(recipe_nutrition_totals(plans["oat-egg"])["fiber"])
        self.assertIsNone(recipe_nutrition_totals(plans["rice-chicken"])["fat"])

    def test_legume_and_quantified_seasoning_recipe_totals(self):
        from pantry_nutrition import reference_extra
        from pantry_product_nutrition import recipe_nutrition_totals
        self.assertEqual(reference_extra(("蒸し大豆","60g","主菜"))["values"]["fiber"], Decimal("6.36"))
        self.assertEqual(reference_extra(("さつまいも","80g","副菜"))["values"]["energy"], Decimal("101.6"))
        self.assertEqual(reference_extra(("固形ブイヨン","3g",""))["values"]["salt"], Decimal("1.296"))
        self.assertEqual(reference_extra(("米みそ（淡色辛みそ）","8g",""))["values"]["salt"], Decimal("0.992"))
        self.assertIsNone(reference_extra(("コンソメ","3g","")))
        self.assertIsNone(reference_extra(("味噌","8g","")))
        plans = {p["slug"]: p for p in select_recipes({}, self.now.date())}
        for slug in ("rice-ginger","rice-tomato-pilaf","pasta-soup","oat-soup","oat-porridge-miso","oat-mushroom-risotto"):
            self.assertIsNotNone(recipe_nutrition_totals(plans[slug]), slug)
        self.assertIsNone(recipe_nutrition_totals(plans["rice-ginger"])["fiber"])
        self.assertIsNone(recipe_nutrition_totals(plans["oat-porridge-miso"])["fat"])

    def test_clam_kombu_and_measured_seasonings_unlock_five_recipes(self):
        from pantry_nutrition import reference_extra
        from pantry_product_nutrition import recipe_nutrition_totals
        self.assertEqual(reference_extra(("あさり水煮缶","60g","主菜"))["values"]["protein"], Decimal("12.18"))
        self.assertEqual(reference_extra(("塩昆布","5g","副菜"))["values"]["salt"], Decimal("0.9"))
        self.assertEqual(reference_extra(("食塩","0.5g",""))["values"]["salt"], Decimal("0.4975"))
        self.assertEqual(reference_extra(("ホールトマト缶（食塩無添加）","150g","副菜"))["values"]["fiber"], Decimal("1.95"))
        self.assertIsNone(reference_extra(("カットトマト缶","150g","副菜")))
        plans = {p["slug"]: p for p in select_recipes({}, self.now.date())}
        for slug in ("rice-kabocha","rice-sweetpotato","rice-chirashi","pasta-clam","pasta-meat-sauce"):
            totals = recipe_nutrition_totals(plans[slug])
            self.assertIsNotNone(totals, slug)
            self.assertIsNotNone(totals["energy"], slug)
            self.assertIsNotNone(totals["salt"], slug)

    def test_five_more_recipes_with_explicit_food_types_and_portions(self):
        from pantry_nutrition import reference_extra
        from pantry_product_nutrition import recipe_nutrition_totals
        self.assertEqual(reference_extra(("たらこ","40g","主菜"))["values"]["salt"], Decimal("1.84"))
        self.assertEqual(reference_extra(("ばらベーコン","40g","主菜"))["values"]["energy"], Decimal("96.4"))
        self.assertEqual(reference_extra(("パルメザンチーズ","15g","牛乳・乳製品"))["values"]["protein"], Decimal("6.6"))
        self.assertEqual(reference_extra(("乾燥唐辛子","0.5g",""))["values"]["fiber"], Decimal("0.232"))
        self.assertIsNone(reference_extra(("ベーコン","40g","主菜")))
        self.assertIsNone(reference_extra(("粉チーズ","15g","牛乳・乳製品")))
        plans = {p["slug"]: p for p in select_recipes({}, self.now.date())}
        for slug in ("rice-mushroom","pasta-cold","pasta-nasu","pasta-tarako","pasta-carbonara"):
            totals = recipe_nutrition_totals(plans[slug])
            self.assertIsNotNone(totals, slug)
            self.assertIsNotNone(totals["energy"], slug)
            self.assertIsNotNone(totals["salt"], slug)
        self.assertIsNone(recipe_nutrition_totals(plans["pasta-tarako"])["fiber"])
        self.assertIsNone(recipe_nutrition_totals(plans["rice-mushroom"])["fat"])

    def test_serving_estimate_distinguishes_use_and_package_purchase(self):
        from pantry_recipes import serving_estimate, scale_extra_quantity
        from copy import deepcopy
        plans = {p["slug"]: p for p in select_recipes(self.catalog(), self.now.date())}
        plan = plans["curry-rice"]
        self.assertEqual(serving_estimate(plan, 4)["used"], "¥800")
        self.assertEqual(serving_estimate(plan, 4)["purchase"], "¥3,400")
        self.assertEqual(serving_estimate(plan, 4)["rows"][0][1], "4食")
        small = deepcopy(plan)
        small["chosen"][1]["item"]["quantity"]["count"] = 2
        small["chosen"][1]["price"] = Decimal("300")
        self.assertEqual(serving_estimate(small, 5)["used"], "¥1,250")
        self.assertEqual(serving_estimate(small, 5)["purchase"], "¥3,300")
        self.assertIn("3セット", serving_estimate(small, 5)["rows"][1][2])
        self.assertIsNone(serving_estimate(dict(plan, complete=False), 4)["purchase"])
        self.assertEqual(scale_extra_quantity("1/2本", 3), "1.5本")
        self.assertEqual(scale_extra_quantity("小さじ1", 2), "小さじ2")
        self.assertEqual(scale_extra_quantity("適量", 3), "適量（人数に合わせて調整）")
        with self.assertRaises(ValueError):
            serving_estimate(plan, 0)
        oat = plans["oat-banana"]
        one = dict(serving_estimate(oat, 1)["nutrients"])
        four = dict(serving_estimate(oat, 4)["nutrients"])
        self.assertIn("kcal", one["エネルギー"])
        self.assertTrue(Decimal(four["エネルギー"].split()[0]) > Decimal(one["エネルギー"].split()[0]))
        self.assertIn('data-recipe-servings=', render_recipe_shelf(self.catalog(), self.now))

    def test_saved_recipe_shopping_metadata_is_complete_and_price_free(self):
        from pantry_recipes import render_saved_recipes
        from html.parser import HTMLParser
        import json
        class Parser(HTMLParser):
            def __init__(self):
                super().__init__()
                self.materials = {}
            def handle_starttag(self, tag, attrs):
                attributes = dict(attrs)
                if tag == "li" and "data-saved-recipe" in attributes:
                    self.materials[attributes["data-saved-recipe"]] = json.loads(attributes["data-shopping-materials"])
        parser = Parser()
        html = render_saved_recipes()
        parser.feed(html)
        self.assertEqual(len(parser.materials), 1000)
        plans = select_recipes({}, self.now.date())
        for plan in plans:
            rows = parser.materials[plan["slug"]]
            self.assertEqual(len(rows), len(plan["ingredients"]) + len(plan["extras"]))
            self.assertTrue(all(len(row) == 3 for row in rows))
        self.assertEqual(parser.materials["curry-rice"], [["パックご飯","1食","掲載食材"],["レトルトカレー","1食","掲載食材"]])
        self.assertIn('data-shopping-panel hidden', html)
        self.assertEqual(html.count('data-shopping-servings'), 1000)
        self.assertNotIn('https://hb.afl.rakuten.co.jp', html)

    def test_saved_shopping_inventory_controls_and_disclosure(self):
        from pantry_recipes import render_saved_recipes
        html = render_saved_recipes()
        self.assertIn('data-shopping-shortage-only', html)
        self.assertIn('data-shopping-stock-clear', html)
        self.assertIn('data-shopping-stock-empty hidden', html)
        self.assertIn('不足量未確認', html)
        self.assertIn('別単位、適量・少量は自動換算しません', html)

    def test_my_pantry_explicit_storage_controls(self):
        from pantry_recipes import render_saved_recipes
        html = render_saved_recipes()
        for attribute in ("data-pantry-panel hidden", "data-pantry-material", "data-pantry-amount", "data-pantry-add", "data-pantry-save", "data-pantry-reload"):
            self.assertIn(attribute, html)
        self.assertIn("使った量は自動で減りません", html)
        self.assertIn("端末間同期や消費期限管理は行いません", html)

    def test_pantry_finder_markup(self):
        from pantry_recipes import render_saved_recipes
        html = render_saved_recipes()
        for attr in ("data-pantry-finder hidden", "data-pantry-finder-servings", "data-pantry-finder-mode", "data-pantry-finder-status", "data-pantry-finder-results"):
            self.assertIn(attr, html)
        self.assertIn("各料理を単独で作る場合", html)
        self.assertIn("未保存の食品庫変更は判定に反映しません", html)

    def test_cooked_recipe_stock_update_controls(self):
        from pantry_recipes import render_saved_recipes
        html = render_saved_recipes()
        self.assertEqual(html.count("data-cook-preview"), 1000)
        for attribute in ("data-cook-panel hidden", "data-cook-changes", "data-cook-confirm disabled", "data-cook-cancel"):
            self.assertIn(attribute, html)
        self.assertIn("在庫不足・未登録・分量未確定の材料は更新しません", html)

    def test_public_nutrition_is_fail_closed_without_fixture_approval(self):
        from unittest.mock import patch
        from pantry_nutrition import REFERENCE, VERIFIED_REFERENCE, reference_portion, reference_extra, coverage_summary
        from pantry_product_nutrition import RECORDS, VERIFIED_PRODUCTS, recipe_nutrition_totals
        from pantry_recipes import serving_estimate
        self.assertEqual(len(REFERENCE), 54)
        self.assertEqual(len(RECORDS), 4)
        self.assertEqual(len(VERIFIED_REFERENCE), 10)
        self.assertEqual(len(VERIFIED_PRODUCTS), 0)
        self.assertIsNone(reference_extra(("鶏ひき肉", "50g", "主菜")))
        self.assertEqual(reference_extra(("牛乳", "150ml", "牛乳・乳製品"))["values"]["energy"], Decimal("94.428"))
        self.assertEqual(reference_portion(("oatmeal", "オートミール", "total_weight_g", 40, "g"))["values"]["energy"], Decimal("140"))
        spec = ("extra", "しょうが", "total_weight_g", 5, "g")
        self.assertEqual(reference_portion(spec)["values"]["energy"], Decimal("1.4"))
        key = spec[:2]
        row = REFERENCE[key]
        with patch.dict(REFERENCE, {key: (*row[:3], ("999", *row[3][1:]))}):
            self.assertIsNone(reference_portion(spec))
        plans = select_recipes({}, self.now.date())
        html = render_recipe_shelf({}, self.now)
        self.assertIn('data-recipe-nutrition>', html)
        self.assertIn('recipe-nutrition-total', html)
        self.assertNotIn('recipe-product-nutrition', html)
        self.assertIn("食品番号 01004", html)
        self.assertIn("食品番号 13003", html)
        self.assertIn("食品番号 06103", html)
        self.assertIn("照合日 2026-12-03", html)
        expected = ["oat-banana"]
        self.assertEqual(sorted(p["slug"] for p in plans if recipe_nutrition_totals(p) is not None), sorted(expected))
        self.assertEqual(sorted(p["slug"] for p in plans if serving_estimate(p, 6)["nutrients"]), sorted(expected))
        self.assertEqual(coverage_summary(plans)["fully_mapped_recipes"], 1)
        from pantry_recipe_library import IDEAS
        from pantry_recipes import RECIPES
        baseline_ids = {row[0] for row in IDEAS + RECIPES}
        baseline = [plan for plan in plans if plan["slug"] in baseline_ids]
        self.assertEqual(coverage_summary(baseline)["mapped_ingredients"], 65)
        oats = next(p for p in plans if p["slug"] == "oat-banana")
        self.assertEqual(recipe_nutrition_totals(oats)["energy"], Decimal("280.928"))

    def test_source_confirmed_five_foods(self):
        from pantry_nutrition import reference_extra
        for label, amount, field, expected in (("しょうが","5g","energy","1.4"), ("油揚げ","30g","protein","7.02"), ("さつまいも","80g","energy","101.6"), ("いりごま（黒）","3g","fiber","0.378"), ("米みそ（淡色辛みそ）","8g","salt","0.992")):
            self.assertEqual(reference_extra((label, amount, ""))["values"][field], Decimal(expected))

    def test_candidate_vegetables_fruit_and_oil(self):
        from pantry_nutrition import reference_extra
        self.assertEqual(reference_extra(("にんじん","100g","副菜"))["values"]["fiber"], Decimal("2.8"))
        self.assertEqual(reference_extra(("なたね油","5g",""))["values"]["energy"], Decimal("44.35"))
        self.assertEqual(reference_extra(("りんご","80g","果物"))["values"]["energy"], Decimal("44.8"))
        self.assertEqual(reference_extra(("かぼちゃ","80g","副菜"))["values"]["energy"], Decimal("62.4"))
        self.assertEqual(reference_extra(("ブロッコリー","100g","副菜"))["values"]["protein"], Decimal("5.4"))

    def test_candidate_meat_fish_and_tofu(self):
        from pantry_nutrition import reference_extra, VERIFIED_REFERENCE, REFERENCE
        for key, approval in VERIFIED_REFERENCE.items():
            self.assertEqual(REFERENCE[key], approval[0])
        for label, protein, energy in (("鶏むね肉", "23.3", "105"), ("鶏もも肉（皮なし）", "19.0", "113"), ("さば水煮缶", "20.9", "174"), ("木綿豆腐", "7.0", "73"), ("絹ごし豆腐", "5.3", "56")):
            row = reference_extra((label, "100g", "主菜"))
            self.assertEqual(row["values"]["protein"], Decimal(protein))
            self.assertEqual(row["values"]["energy"], Decimal(energy))
        self.assertIsNone(reference_extra(("豆腐","100g","主菜")))
        self.assertIsNone(reference_extra(("鶏ひき肉","100g","主菜")))

    def test_candidate_common_seasonings_and_trace_values(self):
        from pantry_nutrition import reference_extra
        soy = reference_extra(("こいくちしょうゆ", "5g", ""))["values"]
        self.assertEqual(soy["salt"], Decimal("0.725"))
        self.assertIsNone(soy["fiber"])
        dashi = reference_extra(("かつお・昆布だし（無加塩）", "200g", ""))["values"]
        self.assertEqual(dashi["energy"], Decimal("4"))
        self.assertEqual(dashi["salt"], Decimal("0.2"))
        self.assertIsNone(dashi["fat"])
        self.assertIsNone(dashi["fiber"])
        self.assertEqual(reference_extra(("にんにく", "5g", "副菜"))["values"]["fiber"], Decimal("0.31"))
        self.assertEqual(reference_extra(("しめじ", "100g", "副菜"))["values"]["fiber"], Decimal("3.0"))
        self.assertEqual(reference_extra(("玉ねぎ", "100g", "副菜"))["values"]["energy"], Decimal("33"))
        self.assertIsNone(reference_extra(("だし", "200g", "")))
        self.assertIsNone(reference_extra(("しょうゆ", "5g", "")))

    def test_candidate_tuna_cheese_salt_vinegar_pork(self):
        from pantry_nutrition import reference_extra
        for label, amount, field, expected in (("ツナ水煮缶（ライト）","50g","protein","8"), ("プロセスチーズ","20g","salt","0.56"), ("食塩","0.5g","salt","0.4975"), ("米酢","10g","energy","4.6"), ("豚ひき肉","80g","protein","14.16")):
            self.assertEqual(reference_extra((label, amount, ""))["values"][field], Decimal(expected))
        self.assertIsNone(reference_extra(("ツナ缶","50g","主菜")))
        self.assertIsNone(reference_extra(("チーズ","20g","牛乳・乳製品")))

    def test_candidate_leafy_vegetables_maitake_soy_and_stock_cube(self):
        from pantry_nutrition import reference_extra
        for label, amount, field, expected in (("ほうれん草","80g","fiber","2.24"), ("まいたけ","60g","energy","13.2"), ("蒸し大豆","60g","fiber","6.36"), ("固形ブイヨン","3g","salt","1.296"), ("小松菜","70g","protein","1.05")):
            self.assertEqual(reference_extra((label, amount, ""))["values"][field], Decimal(expected))
        self.assertIsNone(reference_extra(("コンソメ","3g","")))
        self.assertIsNone(reference_extra(("大豆","60g","主菜")))

    def test_candidate_leek_sardines_kombu_tomatoes_clams(self):
        from pantry_nutrition import reference_extra
        for label, amount, field, expected in (("長ねぎ（白い部分）","30g","energy","10.5"), ("いわし水煮缶","70g","protein","14.49"), ("塩昆布","5g","salt","0.9"), ("ホールトマト缶（食塩無添加）","150g","fiber","1.95"), ("あさり水煮缶","60g","protein","12.18")):
            self.assertEqual(reference_extra((label, amount, ""))["values"][field], Decimal(expected))
        self.assertIsNone(reference_extra(("トマト缶","150g","副菜")))
        self.assertIsNone(reference_extra(("長ねぎ","30g","副菜")))

    def test_batch_nutrition_evidence_is_fail_closed(self):
        from copy import deepcopy
        import json
        from pantry_nutrition import REFERENCE, VERIFIED_REFERENCE
        from pantry_nutrition_audit import DEFAULT_EVIDENCE, audit_records, normalized, reviewed_references
        evidence = json.loads(DEFAULT_EVIDENCE.read_text(encoding="utf-8"))
        approvals, results = audit_records(REFERENCE, evidence)
        self.assertEqual(approvals, VERIFIED_REFERENCE)
        self.assertEqual(sum(r["status"] == "match" for r in results), 10)
        self.assertEqual(sum(r["status"] == "missing" for r in results), 44)
        self.assertIsNone(normalized("(Tr)"))
        self.assertIsNone(normalized("-"))
        self.assertEqual(normalized("(0)"), Decimal(0))
        for field, bad in (("basis_g", 1), ("source_name", ""), ("identity_reviewed", False),
                           ("number", "00000"), ("url", "https://example.com/")):
            changed = deepcopy(evidence)
            changed["rows"][0][field] = bad
            self.assertEqual(len(audit_records(REFERENCE, changed)[0]), 9)
        changed = deepcopy(evidence)
        changed["rows"][0]["raw"]["salt"] = "999"
        self.assertEqual(len(audit_records(REFERENCE, changed)[0]), 9)
        changed["rows"].append(changed["rows"][0])
        with self.assertRaises(ValueError):
            audit_records(REFERENCE, changed)
        self.assertEqual(reviewed_references(REFERENCE, DEFAULT_EVIDENCE.with_name("nonexistent.json")), {})

    def test_workbook_compare_requires_identity_review_and_rejects_duplicate_rows(self):
        from pantry_nutrition_workbook import compare_rows
        reference = {("extra","fixture"): ("01234","fixture","https://example.invalid",("10","2","3","4",None,"0"))}
        source = [1234,"source name",10,2,3,4,"Tr","(0)"]
        self.assertEqual(compare_rows(reference,[source])[0]["status"], "values-match-identity-review-required")
        self.assertEqual(compare_rows(reference,[source,source])[0]["status"], "ambiguous")
        self.assertEqual(compare_rows(reference,[])[0]["status"], "missing")
        self.assertEqual(compare_rows(reference,[[*source[:-1],"1"]])[0]["status"], "values-mismatch")
        self.assertEqual(compare_rows(reference,[[*source[:-1],None]])[0]["status"], "invalid-values")


class MealBudgetTests(unittest.TestCase):
    def test_budget_payload_keeps_prices_bounded_and_unknowns_unranked(self):
        from datetime import datetime, timezone
        from decimal import Decimal
        from pantry_recipes import budget_payload, serving_estimate
        offer = {"item": {"id": "shop:test", "quantity": {"count": 3}}, "price": Decimal(1000)}
        plan = {"slug": "test-meal", "ingredients": [("pack-rice", "ごはん", "count", 1, "食")],
                "chosen": [offer], "complete": True, "extras": [("卵", "1個", "主菜")]}
        assert serving_estimate(plan, 1, budget_only=True) == [334, 1000]
        assert serving_estimate(plan, 3, budget_only=True) == [1000, 1000]
        assert serving_estimate(plan, 4, budget_only=True) == [1334, 2000]
        other = dict(plan, slug="missing", chosen=[None], complete=False)
        assert budget_payload([plan, other], datetime(2026, 12, 2, tzinfo=timezone.utc)) == {
            "v": 1, "observed": "2026-12-02T00:00:00+00:00", "total": 2,
            "rows": [["test-meal", True, [[334, 1000], [667, 1000], [1000, 1000],
                                          [1334, 2000], [1667, 2000], [2000, 2000]]]],
        }


def test_expansion48_has_distinct_methods_and_fully_cooked_egg_and_poultry():
    from pantry_recipe_library import EXPANSION_48, LIBRARY
    assert len(EXPANSION_48) == 8
    assert len({r[2] for r in EXPANSION_48}) == 8
    assert len({tuple(x[0] for x in r[4]) for r in EXPANSION_48}) == 8
    assert all(len(r[4]) == 3 and len(r[3]) >= 5 for r in EXPANSION_48)
    assert len({r[0] for r in LIBRARY}) == len(LIBRARY)
    for key in ("pasta-shungiku-stems-mustard-chicken-folded", "bag-noodles-crisp-omelette-strips-scallion-dry-toss"):
        row = next(r for r in EXPANSION_48 if r[0] == key)
        assert "75℃で1分以上" in "".join(step[1] for step in row[4])


def test_expansion50_distinct_preparations_and_safety():
    from pantry_recipe_library import ANCHORS, EXPANSION_50, LIBRARY
    assert len(EXPANSION_50) == 8
    assert {r[2] for r in EXPANSION_50} == set(ANCHORS)
    assert len({tuple(x[0] for x in r[4]) for r in EXPANSION_50}) == 8
    assert len({r[0] for r in LIBRARY}) == len(LIBRARY)
    assert all(len(r[3]) >= 4 and len(r[4]) == 3 for r in EXPANSION_50)
    steps = [" ".join(step[1] for step in r[4]) for r in EXPANSION_50]
    assert "中心75℃" in steps[5] and "1分以上" in steps[5]
    assert "飲用できる冷たい流水" in steps[2]
    assert "粗熱を速やかに取る" in steps[4]
    assert "表示どおり" in steps[7] and "中心まで加熱" in steps[7]


def test_expansion51_reaches_500_with_distinct_techniques_and_safe_steps():
    from pantry_recipe_library import ANCHORS, EXPANSION_51, LIBRARY
    assert len(EXPANSION_51) == 8
    assert {r[2] for r in EXPANSION_51} == set(ANCHORS)
    assert len({tuple(x[0] for x in r[4]) for r in EXPANSION_51}) == 8
    assert len({r[0] for r in LIBRARY}) == len(LIBRARY)
    steps = [" ".join(step[1] for step in r[4]) for r in EXPANSION_51]
    assert all("75℃で1分以上" in steps[i] for i in (1, 3))
    assert "清潔な箸" in steps[1] and "流れる卵液がなくなる" in steps[3]
    assert "別鍋で表示どおり" in steps[6] and "汁に混ぜず" in steps[7]

def test_batch_52_unknown_waits_are_not_timed_as_quick_meals():
    from scripts.pantry_recipe_timing import EXTRA_WAIT
    expected = {
        "pack-rice-shirasu-shiitake-steamed-sushi": "冷蔵",
        "rice-black-wood-ear-age-stirred-gohan": "水戻し",
        "pasta-bok-choy-dried-shrimp-aromatic-oil": "水戻し",
        "bag-noodles-fried-tofu-broth-cold-kitsune": "冷やす",
    }
    assert all(word in EXTRA_WAIT[slug] for slug, word in expected.items())


def test_expansion53_methods_timing_and_safety_are_distinct():
    from pantry_recipe_library import ANCHORS, EXPANSION_53, LIBRARY
    from scripts.pantry_recipe_timing import EXTRA_WAIT
    assert len(EXPANSION_53) == 8
    assert {r[2] for r in EXPANSION_53} == set(ANCHORS)
    assert len({r[0] for r in LIBRARY}) == len(LIBRARY)
    assert all(len(r[4]) == 3 and len(r[3]) >= 5 for r in EXPANSION_53)
    assert len({tuple(x[0] for x in r[4]) for r in EXPANSION_53}) == 8
    steps = [" ".join(x[1] for x in r[4]) for r in EXPANSION_53]
    assert "75℃で1分以上" in steps[0] and "別のまな板" in steps[0]
    assert "75℃で1分以上" in steps[4] and "複数の皿" in steps[4]
    assert "冷蔵で固める" in EXTRA_WAIT[EXPANSION_53[5][0]]
    assert "付属のスープは使わない" in steps[6]


def test_expansion_58_covers_eight_distinct_methods():
    from pantry_recipe_library import EXPANSION_58
    from pantry_recipe_timing import EXTRA_WAIT
    assert len(EXPANSION_58) == len({r[2] for r in EXPANSION_58}) == 8
    assert all(len(r[4]) == 3 and all(len(s[1]) > 20 for s in r[4]) and r[5] >= 15 for r in EXPANSION_58)
    assert "炊飯器指定の浸水" in EXTRA_WAIT[EXPANSION_58[1][0]]
    assert "緑色の部分が残らない" in EXPANSION_58[3][4][0][1]
    assert "加熱済みの白いんげん" in EXPANSION_58[2][4][1][1]


def test_expansion_59_uses_distinct_methods_and_separates_waits():
    from pantry_recipe_library import EXPANSION_59, ANCHORS
    from pantry_recipe_timing import EXTRA_WAIT
    assert len(EXPANSION_59) == 8
    assert {r[2] for r in EXPANSION_59} == set(ANCHORS)
    assert all(len(r[4]) == 3 and len(r[3]) >= 4 for r in EXPANSION_59)
    assert len({tuple(v[0] for v in r[4]) for r in EXPANSION_59}) == 8
    assert "浸水" in EXTRA_WAIT[EXPANSION_59[1][0]]
    assert "冷蔵" in EXTRA_WAIT[EXPANSION_59[5][0]]
    assert "作ったらすぐ食べる" in EXPANSION_59[0][4][2][1]
    assert "冷凍コーンは表示に従って十分に加熱" in EXPANSION_59[6][4][0][1]



def test_expansion_60_has_eight_distinct_methods_with_real_rice_and_egg_constraints():
    from pantry_recipe_library import ANCHORS, EXPANSION_60, EXPANSION_59
    from pantry_recipe_timing import EXTRA_WAIT
    assert len(EXPANSION_60) == 8
    assert {r[2] for r in EXPANSION_60} == set(ANCHORS)
    assert all(len(r[4]) == 3 and len(r[3]) >= 4 for r in EXPANSION_60)
    methods = [tuple(v[0] for v in r[4]) for r in (*EXPANSION_59, *EXPANSION_60)]
    assert len(set(methods)) == 16
    assert "浸水" in EXTRA_WAIT[EXPANSION_60[1][0]]
    assert "最小炊飯量" in EXPANSION_60[1][4][0][1]
    assert "中心75℃を1分以上" in EXPANSION_60[4][4][2][1]
    assert "付属スープは使わず" in EXPANSION_60[6][4][2][1]


def test_expansion_61_techniques_and_required_waits():
    from pantry_recipe_library import ANCHORS, EXPANSION_60, EXPANSION_61
    from pantry_recipe_timing import EXTRA_WAIT
    assert len(EXPANSION_61) == 8 and {r[2] for r in EXPANSION_61} == set(ANCHORS)
    assert all(len(r[4]) == 3 and len(r[3]) >= 4 for r in EXPANSION_61)
    methods = [tuple(v[0] for v in r[4]) for r in (*EXPANSION_60, *EXPANSION_61)]
    assert len(methods) == len(set(methods))
    for idx, label in ((1, "浸水"), (4, "しいたけ"), (7, "切り干し大根")):
        assert label in EXTRA_WAIT[EXPANSION_61[idx][0]]
    assert "加熱済み" in EXPANSION_61[0][3][1][0]
    assert "麺には入れず" in EXPANSION_61[7][4][2][1]


def test_expansion_62_distinct_paths_and_preparation_notes():
    from pantry_recipe_library import ANCHORS, EXPANSION_61, EXPANSION_62
    from pantry_recipe_timing import EXTRA_WAIT
    assert len(EXPANSION_62) == 8 and {r[2] for r in EXPANSION_62} == set(ANCHORS)
    assert all(len(r[4]) == 3 and len(r[3]) >= 4 for r in EXPANSION_62)
    methods = [tuple(v[0] for v in r[4]) for r in (*EXPANSION_61, *EXPANSION_62)]
    assert len(methods) == len(set(methods))
    assert "そばアレルギー" in EXPANSION_62[0][4][2][1]
    assert "浸水" in EXTRA_WAIT[EXPANSION_62[1][0]]
    assert "中心75℃を1分以上" in EXPANSION_62[3][4][2][1]
    assert "付属スープは使わず" in EXPANSION_62[6][4][2][1]

def test_expansion_63_distinct_techniques_and_cooking_checks():
    from pantry_recipe_library import ANCHORS, EXPANSION_62, EXPANSION_63
    from pantry_recipe_timing import EXTRA_WAIT
    assert len(EXPANSION_63) == 8 and {r[2] for r in EXPANSION_63} == set(ANCHORS)
    assert all(len(r[4]) == 3 and len(r[3]) >= 4 for r in EXPANSION_63)
    heads = [tuple(step[0] for step in row[4]) for row in (*EXPANSION_62, *EXPANSION_63)]
    assert len(set(heads)) == 16
    assert "浸水" in EXTRA_WAIT[EXPANSION_63[1][0]]
    assert "そばアレルギー" in EXPANSION_63[3][4][2][1]
    assert "付属スープは使わず" in EXPANSION_63[6][4][2][1]
    assert "冷蔵庫で5分" in EXPANSION_63[7][4][2][1]


def test_expansion_64_distinct_methods_and_checked_waits():
    from pantry_recipe_library import ANCHORS, EXPANSION_63, EXPANSION_64
    from pantry_recipe_timing import EXTRA_WAIT
    assert len(EXPANSION_64) == 8 and {r[2] for r in EXPANSION_64} == set(ANCHORS)
    assert all(len(row[4]) == 3 and len(row[3]) >= 4 for row in EXPANSION_64)
    assert len({tuple(step[0] for step in row[4]) for row in (*EXPANSION_63, *EXPANSION_64)}) == 16
    assert "浸水" in EXTRA_WAIT[EXPANSION_64[1][0]]
    assert "冷やす時間" in EXTRA_WAIT[EXPANSION_64[5][0]]
    assert "加熱済み" in EXPANSION_64[4][4][1][1]
    assert "室温に置き続けない" in EXPANSION_64[5][4][1][1]

def test_expansion_65_uses_eight_distinct_dishes_and_gates_unmeasured_waits():
    from pantry_recipe_library import ANCHORS, EXPANSION_64, EXPANSION_65
    from pantry_recipe_timing import EXTRA_WAIT, INCLUDED_WAIT
    assert len(EXPANSION_65) == 8 and {r[2] for r in EXPANSION_65} == set(ANCHORS)
    assert all(len(r[4]) == 3 and len(r[3]) >= 5 for r in EXPANSION_65)
    assert len({tuple(s[0] for s in r[4]) for r in (*EXPANSION_64, *EXPANSION_65)}) == 16
    assert "浸水" in INCLUDED_WAIT[EXPANSION_65[1][0]]
    assert "冷蔵庫" in EXTRA_WAIT[EXPANSION_65[3][0]]
    assert "白きくらげ" in EXTRA_WAIT[EXPANSION_65[7][0]]
    assert all("冷蔵庫" in EXPANSION_65[i][4][0][1] for i in (1, 3, 7))
    assert "十分に火が通る" in EXPANSION_65[7][4][1][1]


def test_expansion_66_eight_distinct_execution_methods_and_included_wait():
    from pantry_recipe_library import ANCHORS, EXPANSION_65, EXPANSION_66
    from pantry_recipe_timing import INCLUDED_WAIT
    assert len(EXPANSION_66) == 8 and {r[2] for r in EXPANSION_66} == set(ANCHORS)
    assert all(len(r[4]) == 3 and len(r[3]) >= 5 for r in EXPANSION_66)
    assert len({tuple(s[0] for s in r[4]) for r in (*EXPANSION_65, *EXPANSION_66)}) == 16
    assert all(t in INCLUDED_WAIT[EXPANSION_66[1][0]] for t in ("浸水", "蒸らし"))
    assert EXPANSION_66[1][-1] >= 60
    assert "1歳未満には与えない" in EXPANSION_66[5][4][-1][1]
    assert "中心まで熱く" in EXPANSION_66[7][4][1][1]


def test_expansion_67_eight_distinct_execution_methods_and_included_wait():
    from pantry_recipe_library import ANCHORS, EXPANSION_66, EXPANSION_67
    from pantry_recipe_timing import INCLUDED_WAIT
    assert len(EXPANSION_67) == 8 and {r[2] for r in EXPANSION_67} == set(ANCHORS)
    assert all(len(r[4]) == 3 and len(r[3]) >= 5 for r in EXPANSION_67)
    assert len({tuple(s[0] for s in r[4]) for r in (*EXPANSION_66, *EXPANSION_67)}) == 16
    assert all(t in INCLUDED_WAIT[EXPANSION_67[1][0]] for t in ("浸水", "蒸らし"))
    assert EXPANSION_67[1][-1] >= 60
    assert "冷蔵で冷やす" in INCLUDED_WAIT[EXPANSION_67[5][0]]
    assert EXPANSION_67[5][-1] >= 40
    assert "75℃で1分以上" in EXPANSION_67[3][4][1][1]
    assert all("芽とその周り" in r[4][0][1] for r in (EXPANSION_67[4], EXPANSION_67[7]))


def test_expansion_68_eight_distinct_methods_and_bake_time():
    from pantry_recipe_library import ANCHORS, EXPANSION_67, EXPANSION_68
    from pantry_recipe_timing import INCLUDED_WAIT
    assert len(EXPANSION_68) == 8 and {r[2] for r in EXPANSION_68} == set(ANCHORS)
    assert all(len(r[4]) == 3 and len(r[3]) >= 5 for r in EXPANSION_68)
    assert len({tuple(s[0] for s in r[4]) for r in (*EXPANSION_67, *EXPANSION_68)}) == 16
    assert all(t in INCLUDED_WAIT[EXPANSION_68[1][0]] for t in ("浸水", "蒸らし"))
    assert EXPANSION_68[1][-1] == 78
    assert "オーブン対応のふた" in EXPANSION_68[1][4][1][1]
    assert "火を止めてから水を静かに" in EXPANSION_68[2][4][1][1]
    assert "芽とその周り" in EXPANSION_68[3][4][0][1]


def test_expansion_69_technique_waits_and_food_handling():
    from pantry_recipe_library import ANCHORS, EXPANSION_68, EXPANSION_69
    from pantry_recipe_timing import INCLUDED_WAIT
    assert len(EXPANSION_69) == 8 and {r[2] for r in EXPANSION_69} == set(ANCHORS)
    assert all(len(r[4]) == 3 and len(r[3]) >= 5 for r in EXPANSION_69)
    assert len({tuple(s[0] for s in r[4]) for r in (*EXPANSION_68, *EXPANSION_69)}) == 16
    assert all(token in EXPANSION_69[4][4][2][1] for token in ("中心75℃", "1分以上"))
    assert "浸水不要タイプ" in EXPANSION_69[1][3][0][0]
    assert "炊飯器" in INCLUDED_WAIT[EXPANSION_69[1][0]] and EXPANSION_69[1][-1] > 60
    assert "約15分" in INCLUDED_WAIT[EXPANSION_69[5][0]] and EXPANSION_69[5][-1] == 35
    assert "金属製のマフィン型" in EXPANSION_69[3][4][0][1] and EXPANSION_69[3][-1] > 30
    assert "別の小鉢" in EXPANSION_69[7][4][-1][1]


def test_expansion_70_distinct_methods_and_stop_before_uncertain_timing():
    from pantry_recipe_library import ANCHORS, EXPANSION_69, EXPANSION_70
    from pantry_recipe_timing import INCLUDED_WAIT
    assert len(EXPANSION_70) == 8 and {r[2] for r in EXPANSION_70} == set(ANCHORS)
    assert all(len(r[4]) == 3 and len(r[3]) >= 5 for r in EXPANSION_70)
    assert len({tuple(s[0] for s in r[4]) for r in (*EXPANSION_69, *EXPANSION_70)}) == 16
    assert "戻す時間" in INCLUDED_WAIT[EXPANSION_70[2][0]] and EXPANSION_70[2][-1] == 35
    assert "約5分" in INCLUDED_WAIT[EXPANSION_70[4][0]] and EXPANSION_70[4][-1] == 34
    assert "中心75℃で1分以上" in EXPANSION_70[6][4][1][1]
    assert "蒸気を顔から離して" in EXPANSION_70[7][4][1][1]


def test_expansion_71_eight_techniques_and_waits_with_safe_food_handling():
    from pantry_recipe_library import ANCHORS, EXPANSION_70, EXPANSION_71
    from pantry_recipe_timing import INCLUDED_WAIT
    assert len(EXPANSION_71) == 8 and {r[2] for r in EXPANSION_71} == set(ANCHORS)
    assert all(len(r[3]) >= 5 and len(r[4]) == 3 for r in EXPANSION_71)
    assert len({tuple(s[0] for s in r[4]) for r in (*EXPANSION_70, *EXPANSION_71)}) == 16
    assert "浸水・蒸らし" in INCLUDED_WAIT[EXPANSION_71[1][0]] and EXPANSION_71[1][-1] == 75
    assert "予熱" in INCLUDED_WAIT[EXPANSION_71[4][0]] and EXPANSION_71[4][-1] == 48
    assert "作り置きせず" in EXPANSION_71[1][4][-1][1]
    assert "硬い骨があれば取り除いて" in EXPANSION_71[0][4][-1][1]
    assert "生のえのきを切った器具は洗って" in EXPANSION_71[7][4][0][1]
    assert "中心まで十分" in EXPANSION_71[7][4][1][1]



def test_batch72_uses_distinct_preparations_and_includes_waits():
    from pantry_recipe_library import ANCHORS, EXPANSION_71, EXPANSION_72
    from pantry_recipe_timing import INCLUDED_WAIT
    assert len(EXPANSION_72) == 8 and {r[2] for r in EXPANSION_72} == set(ANCHORS)
    assert all(len(r[3]) >= 5 and len(r[4]) == 3 for r in EXPANSION_72)
    assert len({tuple(s[0] for s in r[4]) for r in (*EXPANSION_71, *EXPANSION_72)}) == 16
    for i, word in ((1, "浸水"), (2, "予熱"), (5, "予熱"), (7, "冷却")):
        assert word in INCLUDED_WAIT[EXPANSION_72[i][0]]
    assert "詰める" in EXPANSION_72[0][4][1][1]
    assert "手や器具を洗う" in EXPANSION_72[4][4][0][1]
    assert "流れる部分がなく" in EXPANSION_72[4][4][1][1]
    assert "氷水が料理に入らない" in EXPANSION_72[7][4][1][1]


def test_batch_73_contains_one_distinct_method_for_each_stock_food():
    from pantry_recipe_library import ANCHORS, EXPANSION_72, EXPANSION_73
    from pantry_recipe_timing import INCLUDED_WAIT
    assert len(EXPANSION_73) == 8 and {r[2] for r in EXPANSION_73} == set(ANCHORS)
    assert len({tuple(step[0] for step in r[4]) for r in (*EXPANSION_72, *EXPANSION_73)}) == 16
    assert all(len(r[3]) >= 5 and len(r[4]) == 3 for r in EXPANSION_73)
    assert "浸水・蒸らし" in INCLUDED_WAIT[EXPANSION_73[1][0]]
    assert "芽は根元ごと深く取り除き" in EXPANSION_73[3][4][0][1]
    assert "冷凍コーンを商品表示どおり加熱" in EXPANSION_73[4][4][0][1]
    assert "付属スープは使わず" in EXPANSION_73[6][4][2][1]
    assert "食べる直前に開けた" in EXPANSION_73[7][4][2][1]

def test_expansion_74_preserves_distinct_methods_and_precise_safety():
    from pantry_recipe_library import ANCHORS, EXPANSION_73, EXPANSION_74
    from pantry_recipe_timing import INCLUDED_WAIT
    new = EXPANSION_74
    assert len(new) == 8 and {r[2] for r in new} == set(ANCHORS)
    assert len({tuple(step[0] for step in r[4]) for r in (*EXPANSION_73, *new)}) == 16
    assert all(len(r[3]) >= 5 and len(r[4]) == 3 for r in new)
    assert "浸水・蒸らし" in INCLUDED_WAIT[new[1][0]]
    assert "商品表示どおり必要な加熱" in new[1][4][0][1]
    assert "熱源に触れない" in new[2][4][1][1] and "顔から離して" in new[2][4][2][1]
    assert "厚揚げが中まで熱く" in new[3][4][2][1]
    assert "火から下ろし" in new[6][4][2][1] and "付属の粉末スープは使わない" in new[6][4][1][1]


def test_expansion_75_uses_distinct_methods_and_food_safety_endpoints():
    from pantry_recipe_library import ANCHORS, LIBRARY, EXPANSION_75
    from pantry_recipe_timing import INCLUDED_WAIT

    new = EXPANSION_75
    assert len(new) == 8 and {r[2] for r in new} == set(ANCHORS)
    assert len({r[0] for r in LIBRARY}) == len(LIBRARY)
    assert all(len(r[3]) >= 6 and len(r[4]) == 3 for r in new)
    original = {tuple(step[0] for step in r[4]) for r in LIBRARY if r[0] not in {v[0] for v in new} and not isinstance(r[4], str)}
    assert not original.intersection(tuple(step[0] for step in r[4]) for r in new)
    assert "ふた付きの容器に入れて冷蔵" in new[1][4][0][1]
    assert "浸水・蒸らし" in INCLUDED_WAIT[new[1][0]] and new[1][-1] > 30
    assert "他の食材と分け" in new[3][4][0][1]
    assert "えのき全体に十分火を通す" in new[3][4][1][1]
    assert "中心75℃で1分以上" in new[4][4][1][1]
    assert "冷ます時間" in INCLUDED_WAIT[new[5][0]] and new[5][-1] > 30
    assert "湿った生地が残るなら追加で焼く" in new[5][4][1][1]
    assert "付属スープは使わない" in new[6][4][1][1]
    assert "5歳以下の子ども" in new[7][4][2][1]


def test_expansion_76_has_eight_distinct_methods_and_checked_endpoints():
    from pantry_recipe_library import ANCHORS, LIBRARY, EXPANSION_76
    from pantry_recipe_timing import INCLUDED_WAIT

    new = EXPANSION_76
    assert len(new) == 8 and {r[2] for r in new} == set(ANCHORS)
    assert len({r[0] for r in LIBRARY}) == len(LIBRARY)
    prior = {tuple(step[0] for step in r[4]) for r in LIBRARY if r[0] not in {v[0] for v in new} and not isinstance(r[4], str)}
    assert not prior.intersection(tuple(step[0] for step in r[4]) for r in new)
    assert all(len(r[3]) >= 6 and len(r[4]) == 3 for r in new)
    assert "硬い骨や皮" in new[0][4][0][1]
    assert "浸水・蒸らし" in INCLUDED_WAIT[new[1][0]] and new[1][-1] > 30
    assert "水気を残さない" in new[2][4][0][1]
    assert "冷ます時間" in INCLUDED_WAIT[new[5][0]] and new[5][-1] > 30
    assert "中心75℃で1分以上" in new[5][4][1][1]
    assert "中心75℃で1分以上" in new[6][4][1][1]
    assert "えのきを加え、全体に十分火を通して" in new[6][4][1][1]
    assert "付属スープは使わない" in new[6][4][2][1]


def test_expansion_77_keeps_foreground_methods_distinct_and_exact():
    from pantry_recipe_library import ANCHORS, LIBRARY, EXPANSION_77
    from pantry_recipe_timing import INCLUDED_WAIT
    new = EXPANSION_77
    ids = {r[0] for r in new}
    assert len(ids) == 8 and {r[2] for r in new} == set(ANCHORS)
    before = {tuple(t[0] for t in r[4]) for r in LIBRARY if r[0] not in ids and not isinstance(r[4], str)}
    assert not before.intersection(tuple(t[0] for t in r[4]) for r in new)
    assert all(len(r[3]) >= 6 and len(r[4]) == 3 for r in new)
    assert "冷蔵庫で戻す" in new[1][4][0][1]
    assert "浸水・蒸らし" in INCLUDED_WAIT[new[1][0]]
    assert "中心75℃で1分間以上" in new[6][4][1][1].replace("1分以上","1分間以上")
    assert "付属のスープは使わず" in new[6][4][2][1]
    assert "湿った生地" in new[5][4][1][1]


def test_expansion_78_separates_coatings_broths_and_next_steps():
    from pantry_recipe_library import ANCHORS, LIBRARY, EXPANSION_78
    from pantry_recipe_timing import INCLUDED_WAIT
    new = EXPANSION_78
    ids = {r[0] for r in new}
    assert len(ids) == 8 and {r[2] for r in new} == set(ANCHORS)
    old = {tuple(t[0] for t in r[4]) for r in LIBRARY if r[0] not in ids and not isinstance(r[4], str)}
    assert not old.intersection(tuple(t[0] for t in r[4]) for r in new)
    assert all(len(r[3]) >= 6 and len(r[4]) == 3 for r in new)
    assert "浸水・蒸らし" in INCLUDED_WAIT[new[1][0]] and new[1][-1] > 30
    assert "冷ます時間" in INCLUDED_WAIT[new[5][0]]
    assert "室温に放置" in new[6][4][0][1]
    assert "付属のスープは使わない" in new[6][4][2][1]
    assert "全体に十分火が通る" in new[7][4][0][1]
