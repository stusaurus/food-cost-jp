"""Ensure the water-cost decision page is generated, linked and honest."""
import tempfile
import unittest
from pathlib import Path

from scripts import water_server_compare as w


class WaterServerCompareTests(unittest.TestCase):
    def test_page_has_canonical_and_official_a8_creative(self):
        page = w.page()
        self.assertIn('<link rel="canonical" href="' + w.URL + '">', page)
        self.assertIn('ペットボトル', page)
        self.assertIn('ウォーターサーバー', page)
        self.assertIn('1年間に実際に払う費用', page)
        self.assertIn("Math.ceil(L * 12 / (b * c))", page)
        self.assertIn("inputs[\"server-per-liter\"]", page)
        self.assertIn('results.classList.add("visible")', page)
        self.assertIn('広告｜A8.netアフィリエイト', page)
        self.assertIn('サーバーの契約条件を確認する', page)
        self.assertIn(w.A8_EVERY_FRECIOUS_AD, page)
        self.assertEqual(page.count(w.A8_EVERY_FRECIOUS_AD), 1)
        self.assertEqual(page.count('https://px.a8.net/svt/ejp?'), 2)  # in creative and tracking selector
        self.assertIn('<img border="0" width="1" height="1" src="https://www17.a8.net/0.gif?', page)
        self.assertIn('"affiliate_click"', page)
        self.assertIn('"water_server_cost_comparison"', page)
        self.assertIn("window.foodCostOperatorTest", page)
        self.assertNotIn('shizukuria', page.lower())
        self.assertNotIn('nosh', page.lower())

    def test_changed_inputs_invalidate_old_annual_result_and_respect_yen_step(self):
        page = w.page()
        self.assertIn('fields.forEach(id => {', page)
        self.assertIn('results.classList.remove("visible");', page)
        self.assertIn('$(id).addEventListener("input", () => { invalidate(); clearSource(); });', page)
        self.assertIn('$(id).addEventListener("change", () => { invalidate(); clearSource(); });', page)
        self.assertIn('fields.some(id => !$(id).checkValidity())', page)
        self.assertIn("金額・ケース本数は整数で入力してください", page)
        self.assertEqual(page.count(w.A8_EVERY_FRECIOUS_AD), 1)

    def test_example_rates_and_monthly_metrics_do_not_claim_live_vendor_prices(self):
        page = w.page()
        self.assertIn('id="example" type="button"', page)
        self.assertIn('id="example-warning" class="notice" hidden', page)
        self.assertIn('現在の販売価格・各社の契約料金ではありません', page)
        self.assertIn('id="bottle-monthly"', page)
        self.assertIn('id="server-monthly"', page)
        self.assertIn('id="bottle-effective"', page)
        self.assertIn('id="server-effective"', page)
        self.assertIn('"case-price": 900', page)
        self.assertIn('money(bottledYear / 12)', page)
        self.assertIn('amount / used', page)
        self.assertIn('月ごとの支払額は均等ではありません', page)
        # Keep the independent source-owned A8 creative, not guessed plan rates.
        self.assertEqual(page.count(w.A8_EVERY_FRECIOUS_AD), 1)

    def test_verified_water_offer_selector_uses_only_safe_exact_prices_and_sizes(self):
        from datetime import datetime
        base = {
            "name": "送料込2L水 <特価>",
            "id": "shop:2l",
            "price": 1836,
            "url": "https://hb.afl.rakuten.co.jp/hgc/valid/?pc=safe",
            "postage_included": True, "shipping_status": "included",
            "quantity": {"count": 12, "unit_volume_ml": 2000,
                         "total_volume_ml": 24000, "confidence": 0.99},
        }
        other_size = {**base, "name": "500ml×48本",
                      "id": "shop:500ml", "price": 2610,
                      "quantity": {"count": 48, "unit_volume_ml": 500,
                                   "total_volume_ml": 24000, "confidence": 0.99}}
        expensive_same_size = {**base, "name": "同容量で高い",
                               "price": 1888}
        not_included = {**base, "name": "送料不明", "price": 100,
                        "postage_included": False, "shipping_status": "unknown"}
        wrong_total = {**base, "name": "本数不一致", "price": 100,
                       "quantity": {"count": 24, "unit_volume_ml": 2000,
                                    "total_volume_ml": 24000, "confidence": 0.99}}
        low_confidence = {**base, "name": "数量不確定", "price": 100,
                          "quantity": {"count": 12, "unit_volume_ml": 2000,
                                       "total_volume_ml": 24000, "confidence": 0.2}}
        invalid_link = {**base, "name": "非楽天リンク", "price": 100,
                        "url": "https://example.com/wrong"}
        page = w.page(water_offers=[
            not_included, wrong_total, low_confidence, invalid_link,
            expensive_same_size, other_size, base
        ], checked_at=datetime(2026, 11, 21, 8, 39))
        self.assertEqual(page.count("data-water-offer data-bottle-liters="), 2)
        self.assertIn("2026-11-21 08:39 JST", page)
        self.assertIn('data-bottle-liters="2" data-case-count="12" data-case-price="1836"', page)
        self.assertIn('data-bottle-liters="0.5" data-case-count="48" data-case-price="2610"', page)
        self.assertIn("¥1,836／購入セット", page)
        self.assertIn("¥76.5／L", page)
        self.assertIn('id="water-budget-threshold"', page)
        self.assertIn("¥1,836</strong><small style=\"display:block\">年¥22,032・12セット", page)
        self.assertIn("¥3,672</strong><small style=\"display:block\">年¥44,064・24セット", page)
        self.assertIn("¥5,508</strong><small style=\"display:block\">年¥66,096・36セット", page)
        self.assertIn("サーバーの実際の契約料金ではありません", page)
        self.assertIn("送料込2L水 &lt;特価&gt;", page)
        for removed in ("送料不明", "本数不一致", "数量不確定", "非楽天リンク", "同容量で高い"):
            self.assertNotIn(removed, page)
        self.assertEqual(page.count('data-water-rakuten-offer data-product-id='), 2)
        self.assertIn('rel="nofollow sponsored noopener"', page)
        self.assertEqual(page.count(w.A8_EVERY_FRECIOUS_AD), 1)
        self.assertIn('window.gtag("event", "water_offer_prefill"', page)
        self.assertIn('click_position: "water_cost_verified_offer"', page)

    def test_budget_rounds_up_whole_cases_and_down_monthly_cap(self):
        choice = {"volume": 2000, "count": 7, "price": 1001, "total": 14000}
        # 288 L/year requires 21 cases, not 20.57.
        page = w.water_budget_markup([choice], "確認時点")
        self.assertIn("¥1,751</strong>", page)
        self.assertIn("年¥21,021・21セット", page)
        self.assertIn("円未満切り捨て", page)

    def test_break_even_is_the_first_bottle_count_that_costs_more_than_the_server(self):
        from fractions import Fraction
        self.assertEqual(w.SERVER_MONTHLY, 3701)
        for price, bottles in ((80, 47), (100, 38), (120, 31), (150, 25),
                               (200, 19), (Fraction(1100, 6), 21)):
            self.assertEqual(w.break_even_bottles(price), bottles)
            self.assertGreater(bottles * price, w.SERVER_MONTHLY)
            self.assertLessEqual((bottles - 1) * price, w.SERVER_MONTHLY)
        # An exact tie is not "cheaper": 3,701 yen / 1 yen needs one more bottle.
        self.assertEqual(w.break_even_bottles(1), 3702)
        self.assertEqual(w.liters_per_day(38), 2.5)
        self.assertEqual(w.liters_per_day(21), 1.4)

    def two_liter_offer(self):
        return {
            "name": "天然水 2L×6本", "id": "shop:water", "price": 1100,
            "url": "https://hb.afl.rakuten.co.jp/hgc/valid/?pc=safe",
            "postage_included": True, "shipping_status": "included",
            "quantity": {"count": 6, "unit_volume_ml": 2000,
                         "total_volume_ml": 12000, "confidence": 0.99},
        }

    def test_answer_comes_first_and_uses_the_listed_two_liter_price(self):
        page = w.page(water_offers=[self.two_liter_offer()])
        self.assertIn('結論：2Lのペットボトルで、<span class="keep">月21〜38本</span>が分かれ目です', page)
        self.assertIn('data-bottles="21"', page)
        self.assertIn('約183円', page)
        self.assertIn('月38本以上', page)
        self.assertLess(page.index('id="answer-title"'), page.index('id="a8-every-frecious-ad"'))
        self.assertLess(page.index('id="a8-every-frecious-ad"'), page.index('id="water-budget-threshold"'))
        self.assertLess(page.index('id="a8-every-frecious-ad"'), page.index('id="bottle-title"'))
        self.assertEqual(page.count(w.A8_EVERY_FRECIOUS_AD), 1)

    def test_answer_without_a_listed_two_liter_price_uses_no_store_price(self):
        half_liter = self.two_liter_offer()
        half_liter["quantity"] = {"count": 24, "unit_volume_ml": 500,
                                  "total_volume_ml": 12000, "confidence": 0.99}
        for offers in (None, [], [half_liter]):
            page = w.page(water_offers=offers)
            self.assertIn('結論：2Lのペットボトルが1本100円なら、<span class="keep">月38本</span>が分かれ目です', page)
            self.assertNotIn('data-bottles="21"', page)
            self.assertNotIn('このサイトの掲載商品', page.split('id="a8-every-frecious-ad"')[0])

    def test_answer_states_its_source_date_cancellation_fee_and_ad_relationship(self):
        answer = w.page(water_offers=[self.two_liter_offer()]).split('id="a8-every-frecious-ad"')[0]
        self.assertIn('レンタル料3,300円', answer)
        self.assertIn('電気代 約401円', answer)
        self.assertIn('月3,701円', answer)
        self.assertIn('公式サイトの表記', answer)
        self.assertIn(w.SERVER_EXAMPLE["checked"] + "確認", answer)
        self.assertIn('3年未満で解約すると40,000円', answer)
        self.assertIn('84,412円', answer)
        self.assertIn('水道代とキャンペーンの割引は入れていません', answer)
        self.assertIn('このサイトは every frecious の広告を載せています', answer)
        self.assertIn('送料とフィルター代はレンタル料に含まれます', answer)

    def test_answer_does_not_hide_that_the_electricity_figure_is_the_best_case(self):
        # 3,300 + 1,000 yen a month, at 100 yen a bottle: 43 bottles only tie.
        self.assertEqual(w.break_even_bottles(100, w.SERVER_MONTHLY_WITHOUT_ECO), 44)
        answer = w.page().split('id="a8-every-frecious-ad"')[0]
        self.assertIn('401円は、省エネ機能をすべて使った場合のメーカーの試算です', answer)
        self.assertIn('使わずに月1,000円かかるなら、1本100円の家の分かれ目は月38本から月44本に上がります', answer)
        self.assertIn('「最大約60%カット」という説明から逆算した目安', answer)

    def test_answer_is_limited_to_servers_that_use_tap_water(self):
        answer = w.page().split('id="a8-every-frecious-ad"')[0]
        self.assertIn('水道水を入れて使うタイプのサーバーと比べた答えです', answer.split('<table')[0])
        self.assertIn('天然水が届くタイプは水代が別にかかるので、分かれ目は変わります', answer)

    def test_search_description_states_the_answer_without_a_daily_price(self):
        import re
        texts = {re.search(r'<meta name="description" content="([^"]*)">', w.page(water_offers=o)).group(1)
                 for o in (None, [self.two_liter_offer()])}
        self.assertEqual(len(texts), 1)
        self.assertIn('1本100円なら、月38本以上で水道水を使うタイプのウォーターサーバーが安い計算', texts.pop())

    def test_no_valid_water_offers_keep_manual_planner_without_fabricated_prices(self):
        page = w.page(water_offers=[{
            "name": "送料別の格安水", "price": 100,
            "postage_included": False, "shipping_status": "unknown",
            "quantity": {"count": 12, "unit_volume_ml": 2000, "total_volume_ml": 24000},
            "url": "https://hb.afl.rakuten.co.jp/hgc/valid/"
        }])
        self.assertNotIn('data-water-offer data-bottle-liters=', page)
        self.assertNotIn('id="water-budget-threshold"', page)
        self.assertNotIn("送料別の格安水", page)
        self.assertIn('id="calculate"', page)
        self.assertIn('id="example"', page)
        self.assertEqual(page.count(w.A8_EVERY_FRECIOUS_AD), 1)

    def test_reuses_the_existing_ga4_head_in_generated_page(self):
        ga = '<script>window.gtag=function(){return true};window.foodCostOperatorTest=true;</script>'
        page = w.page(ga)
        self.assertEqual(page.count(ga), 1)
        self.assertLess(page.index(ga), page.index('</head>'))
        self.assertEqual(page.count(w.A8_EVERY_FRECIOUS_AD), 1)

    def test_publishes_page_and_links_idempotently(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/"categories/mineral-water").mkdir(parents=True)
            (root/"index.html").write_text('<html><body><main><h1>食品</h1></main></body></html>')
            (root/"categories/mineral-water/index.html").write_text(
                '<html><body><main><h1>水</h1></main></body></html>')
            (root/"sitemap.xml").write_text(
                '<?xml version="1.0"?><urlset><url><loc>https://example.invalid/</loc></url></urlset>')
            self.assertEqual(w.publish(root), root/"guides"/w.SLUG/"index.html")
            self.assertEqual(w.publish(root), root/"guides"/w.SLUG/"index.html")
            for target in ("index.html", "categories/mineral-water/index.html"):
                text = (root/target).read_text()
                self.assertEqual(text.count(w.MARKER), 1)
                self.assertIn("/food-cost-jp/guides/"+w.SLUG+"/",text)
            self.assertEqual((root/"sitemap.xml").read_text().count(w.URL),1)
            published = (root/"guides"/w.SLUG/"index.html").read_text()
            self.assertIn(w.A8_EVERY_FRECIOUS_AD, published)
            self.assertEqual(published.count('a8mat=4BGCF1+53DLEY+2B8Y+15OK2A'), 2)

    def test_fails_closed_for_unexpected_missing_page(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/"index.html").write_text('<html></html>')
            (root/"sitemap.xml").write_text('<urlset></urlset>')
            with self.assertRaises(ValueError):
                w.publish(root)


if __name__ == "__main__":
    unittest.main()
