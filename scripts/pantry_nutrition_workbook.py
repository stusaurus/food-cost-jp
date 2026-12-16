"""Read-only Excel comparison. Never writes or approves nutrition evidence.

Inspect the actual official workbook first. An explicit reviewed column mapping
is required; no guessed layout, fuzzy food match, or assumed nutrient units.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
from pantry_nutrition_audit import FIELDS, normalized

REQUIRED = ("number", "name", *FIELDS)

def food_number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int) and 0 < value <= 99999:
        return f"{value:05d}"
    if isinstance(value, str) and re.fullmatch(r"\d{5}", value.strip()):
        return value.strip()
    return None

def compare_rows(reference, rows):
    """Rows contain eight explicitly mapped cells; report only, no approvals."""
    indexed = {}
    for row in rows:
        number = food_number(row[0])
        if number:
            indexed.setdefault(number, []).append(row)
    result = []
    for (category, label), (number, name, url, values) in reference.items():
        matches = indexed.get(number, [])
        item = {"category": category, "label": label, "number": number,
                "candidate_name": name, "status": "missing"}
        if len(matches) > 1:
            item["status"] = "ambiguous"
        elif len(matches) == 1:
            row = matches[0]
            item["workbook_name"] = str(row[1] or "")
            item["raw"] = dict(zip(FIELDS, [str(v) if v is not None else None for v in row[2:]]))
            try:
                if not item["workbook_name"].strip():
                    raise ValueError("missing name")
                actual = tuple(normalized(str(v)) for v in row[2:])
                expected = tuple(None if v is None else normalized(v) for v in values)
                item["status"] = "values-match-identity-review-required" if actual == expected else "values-mismatch"
            except (TypeError, ValueError):
                item["status"] = "invalid-values"
        result.append(item)
    return result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("--mapping", type=Path)
    args = parser.parse_args()
    from openpyxl import load_workbook
    from openpyxl.utils.cell import column_index_from_string
    from pantry_nutrition import REFERENCE
    digest = hashlib.sha256(args.workbook.read_bytes()).hexdigest()
    workbook = load_workbook(args.workbook, read_only=True, data_only=False)
    try:
        if args.mapping is None:
            print(json.dumps({"sha256": digest, "sheets": [
                {"name": ws.title, "preview": [[str(c) if c is not None else None for c in r]
                    for r in ws.iter_rows(min_row=1, max_row=12, max_col=80, values_only=True)]}
                for ws in workbook.worksheets]}, ensure_ascii=False, indent=2))
            return 0
        mapping = json.loads(args.mapping.read_text(encoding="utf-8"))
        if mapping.get("basis_g") != 100 or mapping.get("units") != {"energy":"kcal", **{f:"g" for f in FIELDS if f != "energy"}}:
            raise ValueError("reviewed edible 100g basis and units required")
        columns = mapping["columns"]
        if set(columns) != set(REQUIRED):
            raise ValueError("exact eight column mappings required")
        indexes = [column_index_from_string(columns[f]) for f in REQUIRED]
        if len(set(indexes)) != len(REQUIRED):
            raise ValueError("duplicate column")
        ws = workbook[mapping["sheet"]]
        header_row = mapping["header_row"]
        first_row = mapping["first_data_row"]
        if type(header_row) is not int or type(first_row) is not int or not 1 <= header_row < first_row:
            raise ValueError("invalid header/data rows")
        headers = mapping["headers"]
        if set(headers) != set(REQUIRED) or any(not isinstance(v,str) or not v.strip() for v in headers.values()):
            raise ValueError("reviewed non-empty header texts required")
        for f, index in zip(REQUIRED,indexes):
            if str(ws.cell(header_row,index).value or "").strip() != headers[f]:
                raise ValueError("header mismatch: "+f)
        def selected():
            for cells in ws.iter_rows(min_row=first_row,max_col=max(indexes)):
                chosen = [cells[i-1] for i in indexes]
                if any(c.data_type == "f" for c in chosen):
                    continue
                yield [c.value for c in chosen]
        rows = compare_rows(REFERENCE, selected())
        print(json.dumps({"sha256":digest,"sheet":ws.title,"rows":rows,
                          "note":"No public approvals written. Review food identity and errata independently."},
                         ensure_ascii=False,indent=2))
        return 0
    finally:
        workbook.close()

if __name__ == "__main__":
    raise SystemExit(main())
