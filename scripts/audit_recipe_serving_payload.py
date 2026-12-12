"""Check that compact server estimates are a byte-for-value migration, not new math."""
import argparse
import gzip
import json
from html.parser import HTMLParser
from pathlib import Path

class Estimates(HTMLParser):
    def __init__(self):
        super().__init__()
        self.slug = None
        self.payloads = {}

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "article" and "data-recipe" in attrs:
            self.slug = attrs["data-recipe"]
        if tag == "details" and "data-recipe-servings" in attrs:
            if not self.slug or self.slug in self.payloads:
                raise ValueError("missing or duplicate recipe identity")
            self.payloads[self.slug] = json.loads(attrs["data-recipe-servings"])

def unpack(payload):
    if isinstance(payload, list):
        return payload
    if payload["v"] != 1 or len(payload["p"]) != 6:
        raise ValueError("unexpected serving format")
    t = payload["t"]

    def get(ref, nullable=False):
        if nullable and ref is None:
            return None
        if type(ref) is not int or not 0 <= ref < len(t) or not isinstance(t[ref], str):
            raise ValueError("invalid compact string reference")
        return t[ref]

    def rows(raw, width):
        if any(len(row) != width for row in raw):
            raise ValueError("invalid compact row width")
        return [[get(n) for n in row] for row in raw]

    return [
        {"rows": rows(r, 3), "used": get(u, True), "purchase": get(p, True), "nutrients": rows(n, 2)}
        for r, u, p, n in payload["p"]
    ]

def audit(before, after):
    result = {}
    for file in ("index.html", "deals/index.html"):
        a, b = [Path(root, file).read_bytes() for root in (before, after)]
        x, y = Estimates(), Estimates()
        for parser, page in ((x, a), (y, b)):
            parser.feed(page.decode())
        detail_page = Path(after, "recipes/index.html")
        if detail_page.is_file() and 'data-recipe-collection=' in b.decode():
            full = Estimates()
            full.feed(detail_page.read_text())
            for slug, summary in y.payloads.items():
                if slug not in full.payloads or unpack(summary) != unpack(full.payloads[slug]):
                    raise ValueError(f"featured recipes disagree with shared collection: {file} {slug}")
            y = full
        if not x.payloads or set(x.payloads.keys()) - set(y.payloads.keys()):
            raise ValueError(f"lost recipes in {file}")
        for slug, data in x.payloads.items():
            if unpack(data) != unpack(y.payloads[slug]):
                raise ValueError(f"changed numeric or display value: {file} {slug}")
        result[file] = {
            "verified_existing_recipes": len(x.payloads), "candidate_recipes": len(y.payloads),
            "bytes_before": len(a), "bytes_after": len(b),
            "gzip_before": len(gzip.compress(a, mtime=0)), "gzip_after": len(gzip.compress(b, mtime=0)),
        }
    return result

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("before")
    parser.add_argument("after")
    args = parser.parse_args()
    print(json.dumps(audit(args.before, args.after), ensure_ascii=False, indent=2))
