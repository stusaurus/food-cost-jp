"""Build an ad-free test copy of the published food site for Cloudflare Pages.

Purpose: check whether Google processes this site's sitemap when it is served
from a host other than stusaurus.github.io. The copy keeps the same paths
(/food-cost-jp/...) so only the host differs, keeps every canonical pointing
to the real GitHub Pages site, and removes scripts, analytics, affiliate and
shop links so no advertising appears on an unregistered site.

Usage (Cloudflare Pages build command):
    python3 scripts/build_cf_pages_test_copy.py --origin https://<project>.pages.dev/
"""
import argparse
import re
import shutil
import sys
from pathlib import Path

REAL_BASE = "https://stusaurus.github.io/food-cost-jp/"
SUBDIR = "food-cost-jp"
PAGE_DIRS = ("categories", "guides", "deals")
TOP_FILES = ("index.html", "404.html")
VERIFICATION_FILE = "googlef35e71acece62b67.html"

BLOCKED_HOST = re.compile(
    r"https?://(?:[a-z0-9-]+\.)*(?:a8\.net|valuecommerce\.(?:com|ne\.jp)|rakuten\.co\.jp"
    r"|yahoo\.co\.jp|googletagmanager\.com|google-analytics\.com|tavenal\.com|moshimo\.com)",
    re.I,
)
_HOST = BLOCKED_HOST.pattern
_SCRIPT = re.compile(r"<script\b[^>]*>.*?</script\s*>", re.I | re.S)
_NOSCRIPT = re.compile(r"<noscript\b[^>]*>.*?</noscript\s*>", re.I | re.S)
_BLOCKED_LINK_TAG = re.compile(r"<link\b[^>]*" + _HOST + r"[^>]*>", re.I)
_BLOCKED_IMG = re.compile(r"<img\b[^>]*" + _HOST + r"[^>]*>", re.I)
_BLOCKED_ANCHOR = re.compile(r"<a\b[^>]*href=[\"']" + _HOST + r"[^>]*>(.*?)</a\s*>", re.I | re.S)
_BLOCKED_ATTR = re.compile(r"\s[\w:-]+=(\"[^\"]*" + _HOST + r"[^\"]*\"|'[^']*" + _HOST + r"[^']*')", re.I)
_CANONICAL = re.compile(r"<link\b[^>]*rel=[\"']canonical[\"'][^>]*href=[\"']([^\"']+)[\"']", re.I)
_BODY = re.compile(r"(<body\b[^>]*>)", re.I)

NOTE = (
    '<p style="margin:0;padding:10px 16px;background:#fff4d6;color:#3a2a00;font-size:14px;line-height:1.6">'
    'このページはテスト用のコピーです。最新の価格と購入先は、本物のサイトでご確認ください：'
    '<a href="{url}">食品コスパ比較</a></p>'
)


def clean_html(html: str) -> str:
    """Remove scripts, analytics, ads and shop links; add a test-copy note."""
    canonical = _CANONICAL.search(html)
    real_url = canonical.group(1) if canonical else REAL_BASE
    out = _SCRIPT.sub("", html)
    out = _NOSCRIPT.sub("", out)
    out = _BLOCKED_LINK_TAG.sub("", out)
    out = _BLOCKED_IMG.sub("", out)
    out = _BLOCKED_ANCHOR.sub(lambda m: "<span>" + m.group(1) + "</span>", out)
    out = _BLOCKED_ATTR.sub("", out)
    out = _BODY.sub(lambda m: m.group(1) + NOTE.format(url=real_url), out, count=1)
    return out


def build(src: Path, out: Path, origin: str) -> None:
    if not re.fullmatch(r"https://[a-z0-9.-]+/", origin):
        raise SystemExit("--origin must be an https site root such as https://name.pages.dev/")
    if out.exists():
        shutil.rmtree(out)
    site = out / SUBDIR
    site.mkdir(parents=True)
    test_base = origin + SUBDIR + "/"

    pages = [src / name for name in TOP_FILES if (src / name).exists()]
    for d in PAGE_DIRS:
        if (src / d).is_dir():
            pages += sorted((src / d).rglob("*.html"))
    for page in pages:
        target = site / page.relative_to(src)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(clean_html(page.read_text(encoding="utf-8")), encoding="utf-8")

    sitemap = (src / "sitemap.xml").read_text(encoding="utf-8")
    (site / "sitemap.xml").write_text(sitemap.replace(REAL_BASE, test_base), encoding="utf-8")
    (out / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nSitemap: {test_base}sitemap.xml\n", encoding="utf-8"
    )
    if (src / VERIFICATION_FILE).exists():
        shutil.copy(src / VERIFICATION_FILE, out / VERIFICATION_FILE)
    if (site / "404.html").exists():
        shutil.copy(site / "404.html", out / "404.html")
    (out / "index.html").write_text(
        '<!doctype html><html lang="ja"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>テスト用コピー</title></head><body>"
        f'<p>食品コスパ比較のテスト用コピーです。<a href="/{SUBDIR}/">コピーを見る</a> ／ '
        f'<a href="{REAL_BASE}">本物のサイト</a></p></body></html>',
        encoding="utf-8",
    )

    leaks = [p for p in out.rglob("*") if p.is_file() and BLOCKED_HOST.search(p.read_text(encoding="utf-8"))]
    if leaks:
        raise SystemExit("Blocked ad/shop/analytics URL left in: " + ", ".join(map(str, leaks[:5])))
    print(f"Test copy built: {len(pages)} pages -> {out}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--origin", required=True, help="https://<project>.pages.dev/")
    parser.add_argument("--src", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--out", default="cf-pages-test")
    args = parser.parse_args()
    build(Path(args.src), Path(args.out), args.origin)


if __name__ == "__main__":
    sys.exit(main())
