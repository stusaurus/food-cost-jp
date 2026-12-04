"""Read-only candidate research; never changes published catalog or recipe data."""
import argparse
from contextlib import contextmanager
from datetime import datetime
import json
from pathlib import Path
import time
from urllib.error import HTTPError
from zoneinfo import ZoneInfo

import build_site as b

from pantry_food_rules import SPECS, REVIEWED_PACKS, reject, parse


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
    # Render enabled categories using fresh live results without publication.
    for category in b.CATEGORIES:
        cid = category["id"]
        if cid not in report["candidates"]:
            continue
        row = report["candidates"][cid]
        if row["minimum_candidate_count_met"]:
            filename = "wakame-preview.html" if cid == "dried-wakame" else f"{cid}-preview.html"
            Path(filename).write_text(b.category_page(
                category, row["included_candidates"], row["other_candidates"],
                datetime.fromisoformat(report["checked_at"])), encoding="utf-8")
    if any(row["audit"]["fetch_errors"] for row in report["candidates"].values()):
        raise SystemExit("Incomplete live probe; do not treat partial data as coverage.")


if __name__ == "__main__":
    main()
