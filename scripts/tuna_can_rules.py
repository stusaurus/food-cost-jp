"""Conservative tuna research rules. Not connected to the published catalogue."""
from dataclasses import dataclass
import re
import unicodedata


def norm(value):
    return unicodedata.normalize("NFKC", value or "").lower()


TUNA = re.compile(r"ツナ|シーチキン|まぐろ|マグロ|鮪")
OIL = re.compile(r"(?:油|オイル)漬")
WATER = re.compile(r"水煮|ノンオイル|オイル(?:不使用|無添加)|油不使用")
EXCLUDE = re.compile(r"ふるさと納税|パウチ|選べる|選択|アソート|食べ比べ|ツナマヨ|明太|大和煮|味噌煮|味付|ガーリック|ギフト|贈答|ペット|キャット|さば|サバ|鯖|牛タン")
WEIGHT = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)\s*g(?![a-z])")
LABEL = re.compile(r"(固形量|内容総量|総内容量|内容量)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*g(?![a-z])")
COUNT = re.compile(r"(?<![\d.])(\d+)\s*(?:缶|個|コ)(?!あたり|当たり)")


@dataclass(frozen=True)
class ReviewedPack:
    """Independent, manually verified SKU evidence, including exact listing count."""
    item_code: str
    medium: str
    cans: int
    total_g: int | None
    solid_g: int | None
    source: str


def assess(item_code, title, caption, reviewed=None):
    """Return (quantity, reason). Never infer unlabeled weight or an absent count."""
    t, c = norm(title), norm(caption)
    if not TUNA.search(t) or not re.search(r"缶|かんづめ|つな缶", t):
        return None, "not_confirmed_tuna_can"
    if EXCLUDE.search(t):
        return None, "excluded_product"
    oil, water = bool(OIL.search(t)), bool(WATER.search(t))
    if oil == water:
        return None, "ambiguous_medium"
    medium = "oil" if oil else "water"
    # Only an independently reviewed exact listing can become a candidate.
    if not reviewed or reviewed.item_code != item_code or not reviewed.source.strip():
        return None, "missing_reviewed_pack"
    if reviewed.medium != medium:
        return None, "medium_conflict"
    if not isinstance(reviewed.cans, int) or isinstance(reviewed.cans, bool) or not 1 <= reviewed.cans <= 240:
        return None, "invalid_count"
    counts = {int(x) for x in COUNT.findall(t)}
    if counts != {reviewed.cans}:
        return None, "count_conflict"
    # Reject nesting / alternative pack counts instead of multiplying guesses.
    if re.search(r"(?:缶|個|コ)\s*(?:入り?)?\s*[)）]?\s*[×x*]\s*\d|\d\s*(?:箱|ケース|セット|パック)", t):
        return None, "nested_pack"
    evidence = {}
    for label, value in LABEL.findall(t + "\n" + c):
        key = {"固形量":"solid", "内容総量":"total", "総内容量":"total", "内容量":"unspecified"}[label]
        evidence.setdefault(key, set()).add(float(value))
    weights = {"total": reviewed.total_g, "solid": reviewed.solid_g}
    for key, value in weights.items():
        if value is not None and (not isinstance(value, int) or isinstance(value, bool) or not 10 <= value <= 2000):
            return None, "invalid_weight"
        if key in evidence and evidence[key] != {value}:
            return None, "weight_conflict"
    if not any(weights[k] is not None and evidence.get(k) == {weights[k]} for k in weights):
        return None, "missing_explicit_basis"
    if reviewed.total_g is not None and reviewed.solid_g is not None and reviewed.solid_g > reviewed.total_g:
        return None, "impossible_weight"
    known = {v for v in weights.values() if v is not None}
    if not set(map(float, WEIGHT.findall(t))) <= known:
        return None, "title_weight_conflict"
    if not evidence.get("unspecified", set()) <= known:
        return None, "unspecified_weight_conflict"
    # A reviewed value alone does not make a missing label rankable.
    amounts = {key: value * reviewed.cans for key, value in weights.items()
               if value is not None and evidence.get(key) == {value}}
    return {"medium": medium, "cans": reviewed.cans, "grams": amounts,
            "source": reviewed.source}, None


def comparison_keys(quantity, price):
    """Separate rank groups. No shipping inference: caller must apply existing gate."""
    if not isinstance(price, int) or isinstance(price, bool) or price <= 0:
        raise ValueError("invalid price")
    return {(quantity["medium"], basis): price * 100 / grams
            for basis, grams in quantity["grams"].items()}
