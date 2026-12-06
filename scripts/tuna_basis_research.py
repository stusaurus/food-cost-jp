"""Inspect tuna can search evidence without writing catalog data."""
import json
import re
import unicodedata
import build_site as b
from pantry_category_probe import paced_fetch

QUERIES = ("ツナ缶 油漬け", "ツナ缶 水煮", "シーチキン 固形量", "ツナ缶 内容総量")
BASIS = re.compile(r"(?:固形量|内容総量|内容量|総内容量)\s*[:：]?\s*[0-9]+(?:\.[0-9]+)?\s*(?:g|kg|グラム)", re.I)

def main():
    if not b.APP_ID or not b.ACCESS_KEY:
        raise SystemExit("Missing credentials")
    seen = set()
    with paced_fetch():
        for query in QUERIES:
            rows = b.fetch(query)
            print("QUERY", query, len(rows))
            for raw in rows:
                item = raw.get("Item", raw)
                code = item.get("itemCode")
                if not code or code in seen:
                    continue
                seen.add(code)
                caption = unicodedata.normalize("NFKC", str(item.get("itemCaption", "")))
                title = str(item.get("itemName", ""))
                print("TUNA", json.dumps(dict(code=code, title=title, price=item.get("itemPrice"),
                    postage_flag=item.get("postageFlag"), caption_basis=BASIS.findall(caption)),
                    ensure_ascii=False))
    print("DISTINCT_LISTINGS", len(seen))

if __name__ == "__main__":
    main()
