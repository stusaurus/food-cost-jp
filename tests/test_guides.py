import sys
from datetime import datetime
from pathlib import Path
import unittest
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))

from build_site import (
    AUTO_GUIDE_RULES,
    CATEGORIES,
    GUIDE_SPECS,
    eligible_auto_guides,
    guide_filter_items,
    guide_page,
    optimization_report,
)


NOW = datetime(2026, 9, 30, 7, 0, tzinfo=ZoneInfo("Asia/Tokyo"))


def item(category_id, *, grams=0, ml=0, count=1, price=2000):
    base = {
        "id": f"shop:{category_id}:{grams}:{ml}:{count}",
        "raw_name": "raw",
        "name": f"テスト {category_id}",
        "price": price,
        "shop": "テストショップ",
        "url": "https://example.com/item",
        "image": "",
        "postage_included": True,
        "shipping_status": "included",
        "promotion_mentioned": False,
    }
    if category_id == "pack-rice":
        base["quantity"] = {"unit_weight_g": grams, "count": count, "total_weight_g": grams * count}
        base["unit_prices"] = {"per_serving": price / count, "per_100g": price / (grams * count / 100)}
    elif category_id == "rice":
        base["quantity"] = {"unit_weight_g": grams, "count": count, "total_weight_g": grams * count}
        base["unit_prices"] = {"per_kg": price / (grams * count / 1000)}
    elif category_id == "carbonated-water":
        base["quantity"] = {"unit_volume_ml": ml, "count": count, "total_volume_ml": ml * count}
        base["unit_prices"] = {"per_liter": price / (ml * count / 1000), "per_bottle": price / count}
    else:
        base["quantity"] = {"unit_weight_g": grams, "count": count, "total_weight_g": grams * count}
        base["unit_prices"] = {"per_100g": price / (grams * count / 100), "per_kg": price / (grams * count / 1000)}
    return base


class GuideTests(unittest.TestCase):
    def test_bag_noodle_small_pack_notice_does_not_mix_shipping_classes(self):
        from build_site import bag_noodle_small_pack_notice
        bulk = {'quantity': {'count': 30}}
        small = {'quantity': {'count': 5}}
        page = bag_noodle_small_pack_notice([bulk], [small, small, bulk])
        self.assertIn('少量商品は2件', page)
        self.assertIn('10食以下の送料込み確認済み候補はありません', page)
        self.assertIn('href="#other"', page)
        self.assertEqual(bag_noodle_small_pack_notice([bulk, small], [small]), '')
        self.assertEqual(bag_noodle_small_pack_notice([bulk], [bulk]), '')

    def test_oatmeal_1kg_guide_answers_servings_and_limits_calculator_to_guide_items(self):
        category = next(x for x in CATEGORIES if x['id'] == 'oatmeal')
        spec = next(x for x in GUIDE_SPECS if x['slug'] == 'oatmeal-1kg-cost')
        products = [item('oatmeal', grams=1000, price=1060),
                    item('oatmeal', grams=2200, price=987654)]
        page = guide_page(spec, category, products, NOW)
        self.assertIn('オートミール1kgは何食分', page)
        self.assertIn('33食＋10g', page)
        self.assertIn('25食</td><td>1,200g', page)
        self.assertIn('20食</td><td>1,500g', page)
        self.assertIn('id="breakfast-cost-planner"', page)
        self.assertNotIn('987654', page)
        self.assertNotIn('id="breakfast-cost-planner"', guide_page(spec, category, [], NOW))

    def test_breakfast_planner_uses_only_verified_offers_and_correct_units(self):
        from build_site import render_breakfast_planner
        for cid in ('oatmeal', 'granola'):
            category = next(x for x in CATEGORIES if x['id'] == cid)
            offers = [item(cid, grams=500, count=2, price=1000),
                      dict(item(cid, grams=500, price=987654), shipping_status='unknown')]
            page = render_breakfast_planner(category, offers, NOW)
            self.assertIn('id="breakfast-cost-planner"', page)
            self.assertIn('"grams": 1000.0', page)
            self.assertNotIn('987654', page)
            self.assertIn('Math.ceil(required/o.grams)', page)
            self.assertIn('Math.floor(o.grams/g)', page)
            self.assertIn('o.price*g/o.grams', page)
            self.assertIn('48*3600000', page)
            self.assertIn('breakfast_planner', page)
            self.assertEqual(render_breakfast_planner(category, offers[1:], NOW), '')
        rice = next(x for x in CATEGORIES if x['id'] == 'rice')
        self.assertEqual(render_breakfast_planner(rice, [], NOW), '')

    def test_pack_size_comparison_matches_weight_and_uses_whole_boxes(self):
        from pack_rice_planner import render_pack_size_comparison
        products = [
            item('pack-rice', grams=180, count=24, price=3880),
            item('pack-rice', grams=180, count=40, price=4440),
            item('pack-rice', grams=200, count=40, price=1000),
            dict(item('pack-rice', grams=180, count=30, price=999), shipping_status='unknown'),
        ]
        for product in products:
            product["url"] = "https://item.rakuten.co.jp/example/rice/"
        page = render_pack_size_comparison(products, NOW)
        self.assertIn('180g・24食</th><td><strong>¥3,880</strong><br>24食 × 1箱', page)
        self.assertIn('180g・30食</th><td><strong>¥7,760</strong><br>24食 × 2箱', page)
        self.assertIn('¥4,440</strong><br>40食 × 1箱<br>1食 ¥111.0・余り10食', page)
        self.assertNotIn('200g・', page)
        self.assertNotIn('¥999', page)
        self.assertIn('2026-09-30 07:00 JST', page)
        self.assertEqual(render_pack_size_comparison(products[:1], NOW), '')
        category = next(x for x in CATEGORIES if x['id'] == 'pack-rice')
        spec = next(x for x in AUTO_GUIDE_RULES if x.get('mode') == 'pack_count_24')
        self.assertIn('id="pack-rice-size-comparison"', guide_page(spec, category, products, NOW))

    def test_24_servings_cards_expose_weight_and_existing_100g_unit_without_reordering(self):
        category = next(x for x in CATEGORIES if x['id'] == 'pack-rice')
        spec = next(x for x in AUTO_GUIDE_RULES if x.get('mode') == 'pack_count_24')
        products = [item('pack-rice', grams=180, count=24, price=3600),
                    item('pack-rice', grams=200, count=24, price=3840),
                    item('pack-rice', grams=180, count=24, price=4200)]
        html = guide_page(spec, category, products, NOW)
        self.assertIn('1食 180g ・ 100gあたり ¥83.3', html)
        self.assertIn('1食 200g ・ 100gあたり ¥80.0', html)
        self.assertLess(html.index('¥83.3'), html.index('¥80.0'))
        self.assertIn('順位は1食価格順のまま', html)
        self.assertEqual([p['price'] for p in products], [3600,3840,4200])
        other = next(x for x in GUIDE_SPECS if x['category_id'] == 'rice')
        self.assertNotIn('podium-size-comparison', guide_page(other, next(x for x in CATEGORIES if x['id']=='rice'), [], NOW))

    def test_pasta_guides_explain_servings_without_inventing_prices(self):
        category = next(x for x in CATEGORIES if x['id'] == 'pasta')
        spec = next(x for x in AUTO_GUIDE_RULES if x['slug'] == 'pasta-500g-cost')
        page = guide_page(spec, category, [], NOW)
        self.assertIn('パスタ500g・1kgは何食分', page)
        self.assertIn('500g</th><td>6食＋20g</td><td>5食</td>', page)
        self.assertIn('1kg</th><td>12食＋40g</td><td>10食</td>', page)
        self.assertIn('4週間で24食・乾麺2.4kg', page)
        self.assertIn('価格・送料・在庫を推定していません', page)
        rice = next(x for x in CATEGORIES if x['id'] == 'rice')
        rice_spec = next(x for x in GUIDE_SPECS if x['category_id'] == 'rice')
        self.assertNotIn('pasta-serving-title', guide_page(rice_spec, rice, [], NOW))

    def test_water_cross_case_planner_filters_identical_volume(self):
        from build_site import render_water_case_planner
        offers = [item('carbonated-water', ml=500, count=24, price=1280),
                  item('carbonated-water', ml=500, count=48, price=2780),
                  item('carbonated-water', ml=1000, count=12, price=1500)]
        page = render_water_case_planner(offers, NOW)
        self.assertIn('id="water-volume"', page)
        self.assertIn('offers.filter(o=>o.ml===Number(volume.value))', page)
        self.assertIn('Math.ceil(required/o.count)', page)
        self.assertIn('"count": 24', page)
        self.assertIn('"count": 48', page)
        self.assertIn('セット本数', page)

    def test_water_pack_answer_compares_the_same_number_of_bottles(self):
        from build_site import render_water_pack_answer
        category = next(x for x in CATEGORIES if x['id'] == 'carbonated-water')
        small = item('carbonated-water', ml=500, count=24, price=1080)
        large = item('carbonated-water', ml=500, count=48, price=2370)
        cheaper_unknown = dict(item('carbonated-water', ml=500, count=48, price=900), shipping_status='unknown')
        answer = render_water_pack_answer([small, large, cheaper_unknown], category)
        self.assertIn('24本を2セットのほうが¥210安い', answer)
        self.assertIn('¥45.0', answer)
        self.assertIn('PR', answer)
        self.assertEqual(answer.count('rel="nofollow sponsored noopener"'), 2)
        cheap_large = item('carbonated-water', ml=500, count=48, price=2000)
        self.assertIn('48本セットのほうが¥160安い', render_water_pack_answer([small, cheap_large], category))
        self.assertNotIn('訳あり', answer)
        outlet = dict(small, name='訳あり ' + small['name'])
        self.assertIn('訳あり品です', render_water_pack_answer([outlet, large], category))
        self.assertEqual(render_water_pack_answer([small], category), '')
        self.assertEqual(render_water_pack_answer([small, cheaper_unknown], category), '')
        for rule in AUTO_GUIDE_RULES:
            if rule['category_id'] == 'carbonated-water':
                page = guide_page(rule, category, [small, large], NOW)
                self.assertEqual('id="water-pack-answer"' in page, rule['slug'] != 'carbonated-water-1l-cost')

    def test_carbonated_water_case_planner_uses_verified_offers(self):
        category = next(x for x in CATEGORIES if x['id'] == 'carbonated-water')
        spec = next(x for x in AUTO_GUIDE_RULES if x['slug'] == 'carbonated-water-500ml-24-cost')
        valid = item('carbonated-water', ml=500, count=24, price=2400)
        page = guide_page(spec, category, [valid], NOW)
        self.assertIn('id="water-case-planner"', page)
        self.assertIn('water_case_planner', page)
        self.assertIn('48*3600000', page)
        excluded = dict(valid, shipping_status='unknown')
        self.assertNotIn('id="water-case-planner"', guide_page(spec, category, [excluded], NOW))

    def test_pasta_category_metadata_matches_published_calculator(self):
        from build_site import category_search_metadata
        category = next(x for x in CATEGORIES if x['id'] == 'pasta')
        title, description = category_search_metadata(category)
        self.assertIn('500g・1kg', title)
        self.assertIn('必要食数', title)
        self.assertIn('購入セット数', description)
        self.assertIn('支払総額', description)
        self.assertNotIn('最安値保証', title + description)

    def test_pasta_category_only_promotes_published_calculator(self):
        from build_site import category_guide_navigation
        category = next(x for x in CATEGORIES if x['id'] == 'pasta')
        spec = next(x for x in AUTO_GUIDE_RULES if x['slug'] == 'pasta-500g-cost')
        self.assertNotIn('購入セット数・支払総額', category_guide_navigation(category, []))
        nav = category_guide_navigation(category, [spec])
        self.assertIn('購入セット数・支払総額', nav)
        self.assertIn('../../guides/pasta-500g-cost/', nav)

    def test_pasta_purchase_calculator_uses_real_pack_data(self):
        category = next(x for x in CATEGORIES if x['id'] == 'pasta')
        spec = next(x for x in AUTO_GUIDE_RULES if x['slug'] == 'pasta-500g-cost')
        product = item('pasta', grams=500, price=450)
        page = guide_page(spec, category, [product], NOW)
        self.assertIn('id="pasta-total-planner"', page)
        self.assertIn('"grams": 500.0', page)
        self.assertIn('"price": 450', page)
        self.assertIn('Date.now()-Date.parse(checked)>48*3600000', page)
        self.assertIn('Math.ceil(required/o.grams)', page)
        product['shipping_status'] = 'unknown'
        self.assertNotIn('id="pasta-total-planner"', guide_page(spec, category, [product], NOW))

    def test_eight_search_intent_guides_exist(self):
        self.assertEqual(len(GUIDE_SPECS), 8)
        slugs = {x["slug"] for x in GUIDE_SPECS}
        self.assertIn("rice-5kg-cost", slugs)
        self.assertIn("rice-10kg-cost", slugs)
        self.assertIn("carbonated-water-24-cost", slugs)
        self.assertIn("carbonated-water-48-cost", slugs)

    def test_category_links_only_to_published_matching_guides(self):
        from build_site import category_guide_navigation
        category = next(x for x in CATEGORIES if x["id"] == "rice")
        rice = next(x for x in GUIDE_SPECS if x["slug"] == "rice-5kg-cost")
        water = next(x for x in GUIDE_SPECS if x["slug"] == "carbonated-water-24-cost")
        html = category_guide_navigation(category, [rice, water])
        self.assertIn("../../guides/rice-5kg-cost/", html)
        self.assertNotIn("carbonated-water-24-cost", html)
        self.assertNotIn("rice-10kg-cost", html)
        self.assertEqual(category_guide_navigation(category, []), "")

    def test_guide_filters_do_not_backfill_wrong_sizes(self):
        category = next(x for x in CATEGORIES if x["id"] == "rice")
        spec = next(x for x in GUIDE_SPECS if x["slug"] == "rice-5kg-cost")
        items = [item("rice", grams=10000)]
        self.assertEqual(guide_filter_items(spec, items, category), [])

    def test_guide_filters_match_target_quantity(self):
        category = next(x for x in CATEGORIES if x["id"] == "carbonated-water")
        spec = next(x for x in GUIDE_SPECS if x["slug"] == "carbonated-water-24-cost")
        items = [
            item("carbonated-water", ml=500, count=24, price=1800),
            item("carbonated-water", ml=500, count=48, price=3200),
        ]
        picked = guide_filter_items(spec, items, category)
        self.assertEqual(len(picked), 1)
        self.assertEqual(picked[0]["quantity"]["count"], 24)

    def test_guide_page_has_canonical_faq_and_no_false_backfill(self):
        category = next(x for x in CATEGORIES if x["id"] == "rice")
        spec = next(x for x in GUIDE_SPECS if x["slug"] == "rice-5kg-cost")
        html = guide_page(spec, category, [item("rice", grams=10000)], NOW)
        self.assertIn("guides/rice-5kg-cost/", html)
        self.assertIn('"@type": "FAQPage"', html)
        self.assertIn('"@type": "BreadcrumbList"', html)
        self.assertIn('"@type": "ItemList"', html)
        self.assertIn("よくある質問", html)
        self.assertIn('data-open-saved', html)
        self.assertIn('data-compare-bar', html)
        self.assertIn("現在、条件に一致する掲載候補はありません", html)
        self.assertIn("別サイズの商品で穴埋めせず", html)

    def test_guide_page_uses_live_matching_products(self):
        category = next(x for x in CATEGORIES if x["id"] == "oatmeal")
        spec = next(x for x in GUIDE_SPECS if x["slug"] == "oatmeal-1kg-cost")
        items = [
            item("oatmeal", grams=1000, price=1200),
            item("oatmeal", grams=1000, price=1300),
            item("oatmeal", grams=1000, price=1400),
        ]
        html = guide_page(spec, category, items, NOW)
        self.assertIn("送料込み TOP3", html)
        self.assertIn("オートミール1kg前後", html)
        self.assertIn("最安候補を楽天で確認 →", html)


    def test_auto_guides_require_three_matching_products(self):
        results = {c["id"]: ([], []) for c in CATEGORIES}
        water = [
            item("carbonated-water", ml=500, count=24, price=1800 + i * 100)
            for i in range(3)
        ]
        for i, row in enumerate(water):
            row["id"] = f"shop:water-{i}"
        results["carbonated-water"] = (water, [])
        guides = eligible_auto_guides(results)
        slugs = {g["slug"] for g in guides}
        self.assertIn("carbonated-water-500ml-24-cost", slugs)

        results["carbonated-water"] = (water[:2], [])
        slugs = {g["slug"] for g in eligible_auto_guides(results)}
        self.assertNotIn("carbonated-water-500ml-24-cost", slugs)

    def test_auto_guide_rules_are_data_backed(self):
        self.assertGreaterEqual(len(AUTO_GUIDE_RULES), 6)
        self.assertTrue(all(rule.get("auto") for rule in AUTO_GUIDE_RULES))

    def test_optimization_report_records_seo_and_analytics_plan(self):
        results = {c["id"]: ([], []) for c in CATEGORIES}
        water = [
            item("carbonated-water", ml=500, count=24, price=1800 + i * 100)
            for i in range(3)
        ]
        for i, row in enumerate(water):
            row["id"] = f"shop:water-{i}"
            row["price_history"] = {"observed_days": 2, "price_delta": None}
        results["carbonated-water"] = (water, [])
        guides = eligible_auto_guides(results)
        report = optimization_report(results, guides, NOW)
        self.assertEqual(report["auto_seo"]["minimum_products"], 3)
        self.assertGreaterEqual(report["auto_seo"]["published_count"], 1)
        self.assertIn("cta_variant", report["analytics"]["dimensions"])
        self.assertIn("click_position", report["analytics"]["dimensions"])
        self.assertTrue(report["priority_queue"])


if __name__ == "__main__":
    unittest.main()
