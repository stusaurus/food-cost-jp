"""Read-only candidate research; never changes published catalog or recipe data."""
import argparse
from contextlib import contextmanager
from datetime import datetime
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError
from zoneinfo import ZoneInfo

import build_site as b
from product_quality import normalize, COMMON_EXCLUDED

SPECS = {
    "cake-flour": ("薄力粉", ("薄力粉 1kg", "薄力小麦粉 500g", "薄力小麦粉 まとめ買い"),
                   r"薄力(?:小麦)?粉", r"強力粉|中力粉|全粒粉|米粉|ミックス|天ぷら粉|お好み焼き粉"),
    "dry-somen": ("乾燥そうめん", ("そうめん 乾麺 500g", "手延べそうめん 1kg", "手延べ素麺 送料無料"),
                  r"(?=.*(?:そうめん|素麺))(?=.*(?:乾麺|乾燥|手延べ))",
                  r"生麺|半生|生そうめん|冷凍|つゆ付|つゆ付き|スープ付|にゅうめん|即席"),
    "dry-udon": ("乾燥うどん", ("うどん 乾麺 500g", "乾燥うどん 1kg", "うどん 乾麺 送料無料"),
                 r"(?=.*うどん)(?=.*(?:乾麺|乾燥))",
                 r"生麺|半生|冷凍|ゆで|茹で|つゆ付|スープ付|即席|カップ|調理済"),
    "dried-wakame": ("乾燥わかめ", ("乾燥 カットわかめ 50g", "乾燥わかめ 100g"),
                     r"(?=.*(?:わかめ|ワカメ|若布))(?=.*乾燥)",
                     r"塩蔵|生わかめ|茎わかめ|めかぶ|ふりかけ|スープ|味付|混ぜご飯"),
}
# Exact listing reviewed on Rakuten 2026-12-04: the API title omits 18 packs.
# Do not reconstruct a missing multiplier from a price, JAN or product name.
REVIEWED_PACKS = {"beisia:10206317": ("cake-flour", 200, 18)}
RESTRICTED = re.compile(
    r"選べ|選択|よりどり|詰め.?合|アソート|セット内容|福袋|ふるさと納税|返礼品|"
    r"定期|初回限定|会員限定|訳あり|賞味期限間近|サンプル|おまけ|増量|ギフト|"
    r"固形量|内容総量|送料無料条件|配送不可|発送不可", re.I)
AMOUNT = r"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)\s*(kg|g)(?=x\s*\d|[^A-Za-z0-9.]|$)"
COUNT = r"(?:袋|個|パック|箱|ケース|セット|束|本|缶|食|枚|点|入)"
PACKAGE = re.compile(AMOUNT + r"(?:\s*(?:入り|入))?(?:\s*x\s*(\d+)\s*" + COUNT + r"(?:入り|入)?)?", re.I)


def reject(category, title):
    text = normalize(title)
    _, _, required, excluded = SPECS[category]
    if RESTRICTED.search(text) or COMMON_EXCLUDED.search(text):
        return "restricted_or_selectable_product"
    if re.search(excluded, text, re.I):
        return "wrong_product_type"
    if not re.search(required, text, re.I):
        return "missing_category_evidence"
    return None


def parse(title, category):
    """Only one stated weight and at most one explicit pack multiplier."""
    text = normalize(title)
    if reject(category, text):
        return None
    if re.search(r"\d\s*(?:kg|g)\s*(?:あたり|当たり|当り|[~/～-]|\+|から)", text, re.I):
        return None
    matches = list(PACKAGE.finditer(text))
    if len(matches) != 1:
        return None
    m = matches[0]
    grams = float(m.group(1)) * (1000 if m.group(2).lower() == "kg" else 1)
    count = int(m.group(3) or 1)
    remainder = text[:m.start()] + " " + text[m.end():]
    # Unparsed package counts, multipliers or different capacity units fail closed.
    if re.search(r"x\s*\d|\d\s*x|\d+\s*" + COUNT + r"|\d+\s*(?:ml|l|mg)(?![A-Za-z])", remainder, re.I):
        return None
    if not 1 <= grams <= 10000 or not 1 <= count <= 100 or grams * count > 50000:
        return None
    return dict(unit_weight_g=grams, total_weight_g=grams * count, count=count,
                component_counts=[count], confidence=0.99, evidence=m.group(0))


def categories():
    return [dict(id=cid, name=spec[0], queries=list(spec[1]), primary="per_100g",
                 primary_label="100gあたり") for cid, spec in SPECS.items()]


@contextmanager
def candidate_rules():
    # Reuse existing normalization, shipping checks, deduplication and price gates
    # within this process only. Restore every binding even on failure.
    old_rules, old_reject, old_parse, old_prices, old_normalize = (
        b.NEW_RULES, b.new_rejection, b.parse_new_quantity, b.unit_prices,
        b.normalize_item_with_reason)

    def reviewed_normalize(raw, category):
        item, reason = old_normalize(raw, category)
        if reason or not item:
            return item, reason
        expected = REVIEWED_PACKS.get(item["id"])
        if expected and category["id"] == expected[0]:
            q = item["quantity"]
            if (q.get("unit_weight_g"), q.get("count")) != expected[1:]:
                return None, "reviewed_pack_count_conflict"
        return item, reason
    try:
        b.NEW_RULES = {**old_rules, **{cid: None for cid in SPECS}}
        b.new_rejection = lambda cid, title: reject(cid, title) if cid in SPECS else old_reject(cid, title)
        b.parse_new_quantity = lambda title, cid: parse(title, cid) if cid in SPECS else old_parse(title, cid)
        b.unit_prices = lambda price, q, cid: (
            dict(per_100g=price * 100 / q["total_weight_g"], per_kg=price * 1000 / q["total_weight_g"])
            if cid in SPECS else old_prices(price, q, cid))
        b.normalize_item_with_reason = reviewed_normalize
        yield
    finally:
        b.NEW_RULES, b.new_rejection, b.parse_new_quantity, b.unit_prices = (
            old_rules, old_reject, old_parse, old_prices)
        b.normalize_item_with_reason = old_normalize


def snapshot_counts(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {"generated_at": data["generated_at"], "categories": {
        cid: {"included_listings": len(rows.get("included", [])),
              "other_listings": len(rows.get("shipping_unknown", []))}
        for cid, rows in data["categories"].items()}}


@contextmanager
def paced_fetch(interval=4.0, clock=time.monotonic, sleep=time.sleep):
    """Pace all search starts across categories; stop network calls on HTTP 429."""
    original = b.fetch
    last_start = None
    throttled = False

    def fetch(query):
        nonlocal last_start, throttled
        if throttled:
            raise RuntimeError("Probe stopped after HTTP 429; search not attempted")
        if last_start is not None:
            sleep(max(0.0, interval - (clock() - last_start)))
        last_start = clock()
        try:
            return original(query)
        except HTTPError as exc:
            if exc.code == 429:
                throttled = True
            raise

    try:
        b.fetch = fetch
        yield
    finally:
        b.fetch = original


def run(collect=None):
    collect = collect or b.collect
    report = {}
    with candidate_rules(), paced_fetch():
        for category in categories():
            included, other, audit = collect(category)
            # Raw listing counts are not distinct SKU counts or approved comparisons.
            report[category["id"]] = {
                "name": category["name"], "queries": category["queries"],
                "audit": audit, "minimum_candidate_count_met":
                    audit["fetch_errors"] == 0 and len(included) >= 3,
                "included_candidates": included, "other_candidates": other}
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="pantry-candidate-report.json")
    parser.add_argument("--snapshot", default="data/products.json")
    args = parser.parse_args()
    if not b.APP_ID or not b.ACCESS_KEY:
        raise SystemExit("Missing Rakuten application credentials; no live probe performed.")
    report = {"checked_at": datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(),
              "baseline": snapshot_counts(args.snapshot), "candidates": run(),
              "publication": "not_approved", "distinct_sku_count": None}
    Path(args.output).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for cid, row in report["candidates"].items():
        print(cid, row["audit"]["displayed_included"], "included candidates;",
              row["audit"]["fetch_errors"], "fetch errors")
        for item in row["included_candidates"]:
            print("REVIEW_CANDIDATE", cid, json.dumps({
                k: item[k] for k in ("id", "raw_name", "price", "quantity", "shop")
            }, ensure_ascii=False))
    if any(row["audit"]["fetch_errors"] for row in report["candidates"].values()):
        raise SystemExit("Incomplete live probe; do not treat partial data as coverage.")


if __name__ == "__main__":
    main()
