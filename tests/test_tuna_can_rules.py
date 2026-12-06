import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from tuna_can_rules import ReviewedPack, assess, comparison_keys

class TunaRules(unittest.TestCase):
    def setUp(self):
        self.title = "ツナ缶 オイル漬け 70g×10缶"
        self.caption = "内容総量90g 固形量70g"
        self.review = ReviewedPack("shop:1", "oil", 10, 90, 70, "manufacturer fixture")

    def check(self, title=None, caption=None, review=None, code="shop:1"):
        return assess(code, title if title is not None else self.title,
                      caption if caption is not None else self.caption,
                      self.review if review is None else review)

    def test_distinct_denominators(self):
        q, reason = self.check()
        self.assertIsNone(reason)
        self.assertEqual(q["grams"], {"total":900,"solid":700})
        self.assertEqual(comparison_keys(q, 900), {("oil","total"):100, ("oil","solid"):90000/700})

    def test_water_separate(self):
        q, reason = self.check(title="ツナ缶 水煮 70g×10缶",
            review=ReviewedPack("shop:1","water",10,90,70,"fixture"))
        self.assertIsNone(reason)
        self.assertEqual(set(comparison_keys(q,900)), {("water","total"),("water","solid")})

    def test_total_only(self):
        q, reason = self.check(caption="内容総量90g", title="ツナ缶 油漬け 90g×10缶")
        self.assertIsNone(reason)
        self.assertEqual(q["grams"], {"total":900})

    def test_solid_only(self):
        q, reason = self.check(caption="固形量70g")
        self.assertIsNone(reason)
        self.assertEqual(q["grams"], {"solid":700})

    def test_unlabeled(self):
        self.assertEqual(self.check(caption="内容量70g")[1], "missing_explicit_basis")

    def test_no_review(self):
        self.assertEqual(assess("shop:1",self.title,self.caption)[1],"missing_reviewed_pack")

    def test_wrong_listing(self):
        self.assertEqual(self.check(code="shop:2")[1],"missing_reviewed_pack")

    def test_weight_conflict(self):
        self.assertEqual(self.check(caption="内容総量80g 固形量70g")[1],"weight_conflict")

    def test_multiple_weights(self):
        self.assertEqual(self.check(caption=self.caption+" 内容総量80g")[1],"weight_conflict")

    def test_title_conflict(self):
        self.assertEqual(self.check(title="ツナ缶 油漬け 80g×10缶")[1],"title_weight_conflict")

    def test_count_conflicts(self):
        for title in ["ツナ缶 油漬け 70g", "ツナ缶 油漬け 70g×12缶", "ツナ缶 油漬け 70g×10缶 20缶"]:
            with self.subTest(title=title):
                self.assertEqual(self.check(title=title)[1],"count_conflict")

    def test_nested_pack(self):
        self.assertEqual(self.check(title=self.title+"×2箱")[1],"nested_pack")

    def test_medium_conflicts(self):
        self.assertEqual(self.check(title=self.title+" 水煮")[1],"ambiguous_medium")
        self.assertEqual(self.check(title="ツナ缶 水煮 70g×10缶")[1],"medium_conflict")

    def test_exclusions(self):
        for word in ["パウチ","ふるさと納税","選べる","ツナマヨ","明太","ギフト","さば"]:
            with self.subTest(word=word):
                self.assertEqual(self.check(title=self.title+" "+word)[1],"excluded_product")

    def test_non_tuna(self):
        self.assertEqual(self.check(title="コーン缶 70g×10缶")[1],"not_confirmed_tuna_can")

    def test_invalid_price(self):
        q,_ = self.check()
        for price in [0,-1,True,1.5]:
            with self.assertRaises(ValueError):
                comparison_keys(q,price)

if __name__ == "__main__":
    unittest.main()
