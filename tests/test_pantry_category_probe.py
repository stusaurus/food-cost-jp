import sys
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import pantry_category_probe as p
import build_site as b


class CandidateProbeTests(unittest.TestCase):
    def test_explicit_packs(self):
        for cid, title, grams in [
            ("cake-flour", "薄力粉 1kg×3袋", 3000),
            ("dry-somen", "手延べそうめん 500g", 500),
            ("dry-udon", "うどん 乾麺 250g×4袋", 1000),
            ("dried-wakame", "乾燥カットわかめ 50g×2袋", 100),
        ]:
            with self.subTest(cid=cid):
                self.assertEqual(p.parse(title, cid)["total_weight_g"], grams)

    def test_ambiguous_or_wrong_products(self):
        cases = [
            ("cake-flour", "薄力粉 500g 2袋"),
            ("cake-flour", "薄力粉 500g×2"),
            ("cake-flour", "薄力粉 500g×2袋×3箱"),
            ("cake-flour", "薄力粉 500g 1kg 選べる"),
            ("cake-flour", "薄力粉 100gあたり 1kg"),
            ("cake-flour", "薄力粉 ホットケーキミックス 500g"),
            ("dry-somen", "手延べそうめん 半生 500g"),
            ("dry-udon", "うどん 500g"),
            ("dry-udon", "うどん 乾麺 500g つゆ付き"),
            ("dried-wakame", "乾燥わかめ 塩蔵 100g"),
            ("dried-wakame", "乾燥わかめ 50g 2缶"),
        ]
        for cid, title in cases:
            with self.subTest(title=title):
                self.assertIsNone(p.parse(title, cid))

    def test_reuses_existing_shipping_and_price_checks(self):
        category = p.categories()[0]
        row = dict(itemName="薄力粉 500g×2袋", itemPrice=800,
                   itemCode="shop:1", itemUrl="https://item.rakuten.co.jp/shop/1/",
                   shopName="shop", postageFlag=0)
        with p.candidate_rules():
            item, reason = b.normalize_item_with_reason(row, category)
            self.assertIsNone(reason)
            self.assertEqual(item["unit_prices"]["per_100g"], 80)
            self.assertTrue(item["postage_included"])
            item, reason = b.normalize_item_with_reason(
                dict(row, itemCaption="北海道は別途送料が必要です。"), category)
            self.assertIsNone(reason)
            self.assertFalse(item["postage_included"])

    def test_reviewed_hidden_pack_count(self):
        category = p.categories()[0]
        row = dict(itemName="ニップン ハート 薄力小麦粉 200g", itemPrice=3402,
                   itemCode="beisia:10206317", itemUrl="https://item.rakuten.co.jp/beisia/4902170046795-18/",
                   shopName="ベイシア楽天市場店", postageFlag=0)
        with p.candidate_rules():
            item, reason = b.normalize_item_with_reason(row, category)
            self.assertIsNone(item)
            self.assertEqual(reason, "reviewed_pack_count_conflict")
            item, reason = b.normalize_item_with_reason(
                dict(row, itemName=row["itemName"] + "×18袋"), category)
            self.assertIsNone(reason)
            self.assertEqual(item["quantity"]["total_weight_g"], 3600)
            item, reason = b.normalize_item_with_reason(
                dict(row, itemCode="other:123"), category)
            self.assertIsNone(reason)
            self.assertEqual(item["quantity"]["count"], 1)

    def test_dry_udon_explicit_dry_evidence(self):
        self.assertEqual(p.parse("干しうどん 200g×5束 ゆで時間8分", "dry-udon")["total_weight_g"], 1000)
        for title in ("干しうどん 200g 半生", "うどん 乾麺 500g ゆで麺", "乾燥うどん 500g つゆ セット", "うどん 乾麺 200g×2", "うどん 乾麺 200g 300g"):
            self.assertIsNone(p.parse(title, "dry-udon"))

    def test_scope_restored_on_failure(self):
        old = (b.NEW_RULES, b.new_rejection, b.parse_new_quantity, b.unit_prices, b.normalize_item_with_reason)
        with self.assertRaises(RuntimeError):
            with p.candidate_rules():
                raise RuntimeError("test")
        self.assertEqual(old, (b.NEW_RULES, b.new_rejection, b.parse_new_quantity, b.unit_prices, b.normalize_item_with_reason))

    def test_pacing_across_queries_and_categories(self):
        now = [0.0]
        starts = []
        def fake_sleep(seconds):
            now[0] += seconds
        def fetch(query):
            starts.append(now[0])
            return []
        with patch.object(b, "fetch", fetch):
            with p.paced_fetch(clock=lambda: now[0], sleep=fake_sleep):
                b.fetch("flour")
                now[0] += 1.1
                b.fetch("somen")
                b.fetch("wakame")
            self.assertIs(b.fetch, fetch)
        self.assertEqual(starts, [0.0, 4.0, 8.0])

    def test_http_429_stops_remaining_network_calls(self):
        calls = []
        def fetch(query):
            calls.append(query)
            raise HTTPError("https://example.invalid", 429, "limited", {}, None)
        with patch.object(b, "fetch", fetch):
            with p.paced_fetch(sleep=lambda _: None):
                with self.assertRaises(HTTPError):
                    b.fetch("first")
                with self.assertRaisesRegex(RuntimeError, "not attempted"):
                    b.fetch("second")
            self.assertIs(b.fetch, fetch)
        self.assertEqual(calls, ["first"])

    def test_partial_fetch_does_not_pass_gate(self):
        report = p.run(lambda c: ([{}, {}, {}], [], {"fetch_errors": 1}))
        self.assertTrue(all(not v["minimum_candidate_count_met"] for v in report.values()))


if __name__ == "__main__":
    unittest.main()
