import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_moved_stubs as moved  # noqa: E402
from build_site import SITE_URL  # noqa: E402

OLD = "https://stusaurus.github.io/food-cost-jp/"
NEW = "https://choice-kurashi.com/food-cost-jp/"


class MovedStubsTest(unittest.TestCase):
    def test_site_url_is_new_address(self):
        self.assertEqual(SITE_URL, NEW)
        self.assertEqual(moved.OLD_SITE_URL, OLD)

    def test_new_url_mapping(self):
        self.assertEqual(moved.new_url_for("index.html"), NEW)
        self.assertEqual(moved.new_url_for("categories/rice/index.html"), NEW + "categories/rice/")
        self.assertEqual(moved.new_url_for("guides/a.html"), NEW + "guides/a.html")

    def test_stub_points_to_new_page(self):
        page = moved.stub_page(NEW + "categories/rice/")
        self.assertIn(f'<link rel="canonical" href="{NEW}categories/rice/">', page)
        self.assertIn(f'<meta http-equiv="refresh" content="0; url={NEW}categories/rice/">', page)
        self.assertIn(f'<a href="{NEW}categories/rice/">', page)
        self.assertIn("location.search", page)
        self.assertIn("location.hash", page)
        self.assertNotIn("noindex", page)
        self.assertNotIn("stusaurus.github.io", page)

    def test_not_found_keeps_path_and_is_noindex(self):
        page = moved.not_found_page()
        self.assertIn('"/food-cost-jp/"', page)
        self.assertIn('"https://choice-kurashi.com"+p+location.search+location.hash', page)
        self.assertIn("noindex", page)

    def test_build_mirrors_pages_and_keeps_old_sitemap_urls(self):
        with tempfile.TemporaryDirectory() as tmp:
            site, out = Path(tmp, "site"), Path(tmp, "moved")
            (site / "categories" / "rice").mkdir(parents=True)
            (site / "index.html").write_text("<html>top</html>", encoding="utf-8")
            (site / "404.html").write_text("<html>404</html>", encoding="utf-8")
            (site / "categories" / "rice" / "index.html").write_text("<html>rice</html>", encoding="utf-8")
            (site / "sitemap.xml").write_text(
                f"<urlset><url><loc>{NEW}</loc></url><url><loc>{NEW}categories/rice/</loc></url></urlset>",
                encoding="utf-8",
            )
            self.assertEqual(moved.build(site, out), 2)
            self.assertIn(f'href="{NEW}"', (out / "index.html").read_text(encoding="utf-8"))
            self.assertIn(f'href="{NEW}categories/rice/"',
                          (out / "categories" / "rice" / "index.html").read_text(encoding="utf-8"))
            self.assertIn("noindex", (out / "404.html").read_text(encoding="utf-8"))
            sitemap = (out / "sitemap.xml").read_text(encoding="utf-8")
            self.assertIn(f"<loc>{OLD}categories/rice/</loc>", sitemap)
            self.assertNotIn(NEW, sitemap)

    def test_build_fails_closed_without_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp, "site")
            site.mkdir()
            with self.assertRaises(SystemExit):
                moved.build(site, Path(tmp, "moved"))


if __name__ == "__main__":
    unittest.main()
