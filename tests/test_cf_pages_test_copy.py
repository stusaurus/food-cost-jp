import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from build_cf_pages_test_copy import BLOCKED_HOST, build, clean_html

ORIGIN = "https://food-test.pages.dev/"

PAGE = """<!doctype html><html lang="ja"><head>
<link rel="canonical" href="https://stusaurus.github.io/food-cost-jp/categories/rice/">
<link rel="preconnect" href="https://www.googletagmanager.com">
<script async src="https://www.googletagmanager.com/gtag/js?id=G-TEST"></script>
<script>window.dataLayer=[];</script>
<script type="application/ld+json">{"offers":{"url":"https://hb.afl.rakuten.co.jp/x"}}</script>
</head><body class="page">
<a href="/food-cost-jp/guides/rice/">ガイド</a>
<a class="buy" href="https://hb.afl.rakuten.co.jp/ichiba/abc?pc=x" rel="sponsored">楽天で見る<img src="https://thumbnail.image.rakuten.co.jp/a.jpg" alt="米"></a>
<div data-product-url="https://hb.afl.rakuten.co.jp/ichiba/abc" data-id="1">商品</div>
<a href="https://px.a8.net/svt/ejp?a8mat=1">A8</a><img border="0" width="1" height="1" src="https://www19.a8.net/0.gif?a8mat=1" alt="">
<a href="https://ck.jp.ap.valuecommerce.com/servlet/referral?sid=1">Yahoo!</a>
<a href="https://store.shopping.yahoo.co.jp/shop/item.html">店</a>
<noscript><iframe src="https://www.googletagmanager.com/ns.html?id=GTM-X"></iframe></noscript>
</body></html>"""


class CleanHtmlTests(unittest.TestCase):
    def setUp(self):
        self.out = clean_html(PAGE)

    def test_no_ads_shop_links_or_analytics_remain(self):
        self.assertIsNone(BLOCKED_HOST.search(self.out))
        self.assertNotIn("<script", self.out.lower())

    def test_link_text_and_internal_links_are_kept(self):
        self.assertIn("楽天で見る", self.out)
        self.assertIn('href="/food-cost-jp/guides/rice/"', self.out)
        self.assertIn('data-id="1"', self.out)

    def test_canonical_still_points_to_the_real_site(self):
        self.assertIn('href="https://stusaurus.github.io/food-cost-jp/categories/rice/"', self.out)

    def test_visitors_are_told_this_is_a_test_copy(self):
        self.assertIn("テスト用のコピー", self.out)
        self.assertIn('<a href="https://stusaurus.github.io/food-cost-jp/categories/rice/">', self.out)


class BuildTests(unittest.TestCase):
    def test_build_mirrors_paths_and_rewrites_only_the_sitemap_host(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, out = Path(tmp, "src"), Path(tmp, "out")
            (src / "categories" / "rice").mkdir(parents=True)
            (src / "index.html").write_text(PAGE, encoding="utf-8")
            (src / "404.html").write_text(PAGE, encoding="utf-8")
            (src / "categories" / "rice" / "index.html").write_text(PAGE, encoding="utf-8")
            (src / "googlef35e71acece62b67.html").write_text("google-site-verification: googlef35e71acece62b67.html", encoding="utf-8")
            (src / "sitemap.xml").write_text(
                '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                "<url><loc>https://stusaurus.github.io/food-cost-jp/</loc></url>"
                "<url><loc>https://stusaurus.github.io/food-cost-jp/categories/rice/</loc></url></urlset>",
                encoding="utf-8",
            )
            build(src, out, ORIGIN)

            sitemap = (out / "food-cost-jp" / "sitemap.xml").read_text(encoding="utf-8")
            self.assertIn("<loc>https://food-test.pages.dev/food-cost-jp/categories/rice/</loc>", sitemap)
            self.assertNotIn("stusaurus.github.io", sitemap)
            robots = (out / "robots.txt").read_text(encoding="utf-8")
            self.assertIn("Sitemap: https://food-test.pages.dev/food-cost-jp/sitemap.xml", robots)
            self.assertTrue((out / "food-cost-jp" / "categories" / "rice" / "index.html").exists())
            self.assertTrue((out / "googlef35e71acece62b67.html").exists())
            self.assertTrue((out / "404.html").exists())
            for path in out.rglob("*"):
                if path.is_file():
                    self.assertIsNone(BLOCKED_HOST.search(path.read_text(encoding="utf-8")), path)

    def test_build_refuses_an_origin_that_is_not_https_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit):
                build(Path(tmp), Path(tmp, "out"), "https://food-test.pages.dev/food-cost-jp/")


if __name__ == "__main__":
    unittest.main()
