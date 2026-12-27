"""Category pages answer first with their own shipping-included offers."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from build_site import CATEGORIES, render_shelf_answer

OATMEAL = next(x for x in CATEGORIES if x["id"] == "oatmeal")


def offer(key, grams, price, shipping="included", name="テスト"):
    per = price / grams * 100
    return {"id": key, "raw_name": name, "name": f"{name} {key}", "price": price, "shop": "店",
            "url": f"https://hb.afl.rakuten.co.jp/{key}", "image": "", "shipping_status": shipping,
            "quantity": {"total_weight_g": grams, "count": 1},
            "unit_prices": {"per_100g": per, "per_kg": per * 10}}


class ShelfAnswerTests(unittest.TestCase):
    def test_unit_price_and_payment_are_separate_answers(self):
        rows = [offer("bulk", 5000, 4000), offer("small", 500, 900), offer("mid", 1000, 1500),
                offer("unknown", 5000, 100, "unknown")]
        html = render_shelf_answer(OATMEAL, rows)
        self.assertEqual(html.count('rel="nofollow sponsored noopener"'), 2)
        self.assertLess(html.index('data-product-id="bulk"'), html.index('data-product-id="small"'))
        self.assertNotIn('data-product-id="unknown"', html)
        self.assertIn("¥80.0", html)
        self.assertIn("少なく買うなら¥900から", html)
        self.assertIn("PR", html)

    def test_same_offer_is_shown_once_and_outlet_is_labelled(self):
        rows = [offer("best", 5000, 800, name="訳あり"), offer("b", 500, 900), offer("c", 500, 950)]
        html = render_shelf_answer(OATMEAL, rows)
        self.assertEqual(html.count("data-product-id="), 1)
        self.assertIn("訳あり品です", html)

    def test_too_few_confirmed_offers_shows_nothing(self):
        self.assertEqual(render_shelf_answer(OATMEAL, [offer("a", 500, 900), offer("b", 500, 950)]), "")
        self.assertEqual(render_shelf_answer(OATMEAL, []), "")


if __name__ == "__main__":
    unittest.main()
