import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))

from build_site import CATEGORIES, REGIONAL_POSTAGE, norm, normalize_item_with_reason, reviewed_regional_postage, REVIEWED_REGIONAL_POSTAGE


class ShippingExclusionTests(unittest.TestCase):
    def category(self):
        return next(c for c in CATEGORIES if c["id"] == "mineral-water")

    def raw(self, title):
        return {
            "itemName": title,
            "itemPrice": 4980,
            "postageFlag": 0,
            "affiliateUrl": "https://hb.afl.rakuten.co.jp/hgc/test/?pc=https%3A%2F%2Fitem.rakuten.co.jp%2Fonestep%2Fs01176%2F",
            "itemCode": "onestep:s01176",
            "shopName": "よろずやマルシェ",
        }

    def test_exclusions_are_not_guaranteed_shipping_included(self):
        names = [
            "ボルヴィック 500ml 48本 軟水 天然水 ミネラルウォーター ボルビック volvic『送料無料（一部地域除く）』",
            "ミネラルウォーター 500ml×48本 送料無料 ※一部地域を除く",
            "ミネラルウォーター 500ml×48本 送料無料（北海道・沖縄を除く）",
            "ミネラルウォーター 500ml×48本 送料込み（離島対象外）",
            "ミネラルウォーター 500ml×48本 送料無料（沖縄・離島除外）",
            "ミネラルウォーター 500ml×48本 送料無料(遠方除く)",
            "ミネラルウォーター 500ml×48本 送料込み（遠隔地は対象外）",
        ]
        for name in names:
            with self.subTest(name=name):
                self.assertIsNotNone(REGIONAL_POSTAGE.search(norm(name)))
                item, reason = normalize_item_with_reason(self.raw(name), self.category())
                self.assertIsNone(reason)
                self.assertEqual(item["quantity"]["count"], 48)
                self.assertEqual(item["price"], 4980)
                self.assertEqual(item["id"], "onestep:s01176")
                self.assertEqual(item["url"], self.raw(name)["affiliateUrl"])
                self.assertFalse(item["postage_included"])
                self.assertEqual(item["shipping_status"], "extra_or_unknown")

    def test_ordinary_free_shipping_remains_included(self):
        name = "ミネラルウォーター 500ml×48本 送料無料"
        self.assertIsNone(REGIONAL_POSTAGE.search(norm(name)))
        item, reason = normalize_item_with_reason(self.raw(name), self.category())
        self.assertIsNone(reason)
        self.assertTrue(item["postage_included"])
        self.assertEqual(item["shipping_status"], "included")

    def test_existing_extra_postage_patterns_stay_excluded(self):
        for name in ("袋麺 30食 北海道は別途700円", "米10kg 九州は別途送料"):
            with self.subTest(name=name):
                self.assertIsNotNone(REGIONAL_POSTAGE.search(norm(name)))

    def test_reviewed_exact_product_shipping_exception(self):
        from urllib.parse import urlencode
        category = next(c for c in CATEGORIES if c["id"] == "bag-noodles")
        for item_id, path in REVIEWED_REGIONAL_POSTAGE.items():
            raw = self.raw("サッポロ一番 みそラーメン 5食×6袋入×3ケース")
            raw["itemCode"] = item_id
            raw["affiliateUrl"] = "https://hb.afl.rakuten.co.jp/hgc/test/?" + urlencode(
                {"pc": "https://item.rakuten.co.jp" + path})
            self.assertTrue(reviewed_regional_postage(item_id, raw["affiliateUrl"]))
            item, reason = normalize_item_with_reason(raw, category)
            self.assertIsNone(reason)
            self.assertEqual(item["shipping_status"], "extra_or_unknown")
            self.assertEqual(item["quantity"]["count"], 90)
            self.assertFalse(reviewed_regional_postage("other:1", raw["affiliateUrl"]))
            self.assertFalse(reviewed_regional_postage(item_id, "https://item.rakuten.co.jp/okusuya/other/"))

    def test_caption_regional_shipping(self):
        from build_site import caption_shipping_evidence
        for caption in (
            "商品説明<br>送料無料（遠方除く）<br>内容量500ml",
            "北海道は別途送料がかかります。",
            "沖縄は追加送料800円",
            "送料無料の商品も、遠方加算させていただきます。",
            "離島は送料を加算します。",
        ):
            with self.subTest(caption=caption):
                raw = self.raw("ミネラルウォーター 500ml×48本 送料無料")
                raw["itemCaption"] = caption
                item, reason = normalize_item_with_reason(raw, self.category())
                self.assertIsNone(reason)
                self.assertEqual(item["shipping_status"], "extra_or_unknown")
                self.assertTrue(item["shipping_caption_evidence"])
                self.assertEqual(item["quantity"]["count"],48)
                self.assertEqual(caption_shipping_evidence(item["shipping_caption_evidence"]), item["shipping_caption_evidence"])
        for caption in ("送料無料でお届けします。北海道産天然水です。","北海道産の天然水です。","送料込みです。"):
            self.assertEqual(caption_shipping_evidence(caption),"")
            raw = self.raw("ミネラルウォーター 500ml×48本 送料無料")
            raw["itemCaption"] = caption
            item, reason = normalize_item_with_reason(raw, self.category())
            self.assertIsNone(reason)
            self.assertTrue(item["postage_included"])
            self.assertNotIn("shipping_caption_evidence",item)

if __name__ == "__main__":
    unittest.main()
