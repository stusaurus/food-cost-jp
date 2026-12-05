"""Batch comparison of candidate values with independently reviewed source records.

This is an offline comparison, not an automatic source downloader or a proof
that an arbitrary input file is official. Review food identity and source
material independently before adding evidence. Never generate evidence from
REFERENCE itself. The public generator fails closed on missing/invalid data.
"""
import argparse
from datetime import date
from decimal import Decimal
import json
from pathlib import Path
import re
from urllib.parse import urlsplit, parse_qs

VERSION = "日本食品標準成分表（八訂）増補2023年"
FIELDS = ("energy", "protein", "fat", "carbohydrate", "fiber", "salt")
DEFAULT_EVIDENCE = Path(__file__).with_name("pantry_nutrition_evidence.json")

def normalized(raw):
    if not isinstance(raw, str):
        raise ValueError("source value must be a string")
    value = raw.strip()
    if value.startswith("(") and value.endswith(")"):
        value = value[1:-1]
    if value in ("Tr", "-"):
        return None
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value):
        raise ValueError("unrecognized source value")
    return Decimal(value)

def audit_records(reference, evidence):
    if not isinstance(evidence, dict) or evidence.get("version") != VERSION:
        raise ValueError("wrong source version")
    records = evidence.get("rows")
    if not isinstance(records, list):
        raise ValueError("missing evidence rows")
    indexed = {}
    for row in records:
        if not isinstance(row, dict):
            raise ValueError("invalid evidence row")
        key = (row.get("category"), row.get("label"))
        if not all(isinstance(v, str) and v for v in key) or key in indexed:
            raise ValueError("invalid or duplicate evidence identity")
        indexed[key] = row
    results = []
    approvals = {}
    for key, candidate in reference.items():
        row = indexed.get(key)
        status, reason = "missing", "source evidence not recorded"
        if row is not None:
            try:
                number, name, url, values = candidate
                parsed = urlsplit(row["url"])
                item = parse_qs(parsed.query).get("ITEM_NO", [])
                if (parsed.scheme != "https" or parsed.netloc != "fooddb.mext.go.jp"
                        or parsed.path != "/details/details.pl" or len(item) != 1
                        or number not in item[0].split("_")
                        or row["url"] != url or row["number"] != number
                        or row["candidate_name"] != name
                        or not isinstance(row["source_name"], str) or not row["source_name"].strip()
                        or row["identity_reviewed"] is not True or type(row["basis_g"]) is not int
                        or row["basis_g"] != 100):
                    raise ValueError("food identity, source URL or basis mismatch")
                checked = date.fromisoformat(row["checked"]).isoformat()
                raw = row["raw"]
                if not isinstance(raw, dict) or set(raw) != set(FIELDS):
                    raise ValueError("missing or unexpected nutrient fields")
                actual = tuple(normalized(raw[field]) for field in FIELDS)
                expected = tuple(None if v is None else normalized(v) for v in values)
                if len(expected) != len(FIELDS) or actual != expected:
                    raise ValueError("nutrient values mismatch")
                approvals[key] = (candidate, checked)
                status, reason = "match", "reviewed identity and six source values match"
            except (KeyError, ValueError, TypeError, AttributeError) as exc:
                status, reason = "mismatch", str(exc)
        results.append({"category": key[0], "label": key[1], "number": candidate[0],
                        "status": status, "reason": reason})
    for key in indexed.keys() - reference.keys():
        results.append({"category": key[0], "label": key[1], "status": "unused",
                        "reason": "evidence has no candidate"})
    return approvals, results

def reviewed_references(reference, path=DEFAULT_EVIDENCE):
    try:
        evidence = json.loads(Path(path).read_text(encoding="utf-8"))
        return audit_records(reference, evidence)[0]
    except (OSError, ValueError, TypeError):
        return {}

def main():
    from pantry_nutrition import REFERENCE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, default=DEFAULT_EVIDENCE)
    parser.add_argument("--require-complete", action="store_true")
    args = parser.parse_args()
    try:
        evidence = json.loads(args.evidence.read_text(encoding="utf-8"))
        approvals, results = audit_records(REFERENCE, evidence)
    except (OSError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 2
    counts = {s: sum(r["status"] == s for r in results)
              for s in ("match", "missing", "mismatch", "unused")}
    print(json.dumps({"counts": counts, "rows": results}, ensure_ascii=False, indent=2))
    return int(bool(counts["mismatch"] or counts["unused"] or
                    (args.require_complete and len(approvals) != len(REFERENCE))))

if __name__ == "__main__":
    raise SystemExit(main())
