"""HerBlocX Data Canonicalization Standard (HDCS) v1.0: converter and validator.

Rules (summary):
 1. JSON UTF-8, canonicalized with RFC 8785, hashed with SHA-256
 2. field names: lowercase ASCII snake_case, unit as suffix
 3. numbers: integers only, smallest unit, |x| <= 2**53 - 1
 4. dates YYYY-MM-DD, timestamps YYYY-MM-DDTHH:MM:SSZ (UTC)
 5. text: Unicode NFC, no leading/trailing spaces, no control characters
 6. unknown values: field omitted (no null, no "")
 7. booleans: true/false
 8. excluded from hash: sha256_hash, hashed_at
 9. every record carries "hdcs_version": "1.0"
10. record_key = keccak256("<table>:<record_id>")
"""
import re
import unicodedata

HDCS_VERSION = "1.0"
MAX_SAFE_INT = 2 ** 53 - 1
EXCLUDED = ("sha256_hash", "hashed_at")
NAME_RE = re.compile(r"^[a-z][a-z0-9]*(_[a-z0-9]+)*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
DATE_FIELDS = {"tanggal", "terdaftar", "berlaku_sampai", "berangkat", "tanggal_panen"}

# (old suffix or name, new name builder, multiplier)
UNIT_RULES = [
    ("_kg", lambda k: k[:-3] + "_g", 1000),
    ("_pct", lambda k: k[:-4] + "_bp", 100),
    ("_ha", lambda k: k[:-3] + "_m2", 10000),
    ("_usd", lambda k: k + "_cent", 100),
    ("suhu_c", lambda k: "suhu_c_x10", 10),
    ("koordinat", lambda k: "koordinat_microdeg", 1_000_000),
    ("angka_lempeng_total", lambda k: "angka_lempeng_total_cfu_g", 1),
    ("_idr", lambda k: k, 1),
]


def _to_int(v, mult):
    if isinstance(v, list):
        return [_to_int(x, mult) for x in v]
    return int(round(v * mult))


def to_hdcs(record: dict) -> dict:
    """Convert a raw database-style record to HDCS v1.0."""
    out = {}
    for k, v in record.items():
        if k in EXCLUDED or v is None or v == "":
            continue
        if isinstance(v, str):
            out[k] = unicodedata.normalize("NFC", v.strip())
            continue
        if isinstance(v, bool) or (isinstance(v, int) and not isinstance(v, bool)):
            out[k] = v
            continue
        for suffix, rename, mult in UNIT_RULES:
            if k.endswith(suffix) or k == suffix:
                out[rename(k)] = _to_int(v, mult)
                break
        else:
            raise ValueError(f"no HDCS unit rule for field '{k}' ({v!r})")
    out["hdcs_version"] = HDCS_VERSION
    return out


def validate(record: dict) -> list:
    """Return a list of HDCS violations (empty list = compliant)."""
    errs = []
    if record.get("hdcs_version") != HDCS_VERSION:
        errs.append("hdcs_version missing or not 1.0")

    def check(path, v):
        if v is None:
            errs.append(f"{path}: null not allowed (omit the field)")
        elif isinstance(v, bool):
            pass
        elif isinstance(v, float):
            errs.append(f"{path}: float not allowed ({v!r}), use integer in smallest unit")
        elif isinstance(v, int):
            if abs(v) > MAX_SAFE_INT:
                errs.append(f"{path}: integer outside safe range")
        elif isinstance(v, str):
            if v == "":
                errs.append(f"{path}: empty string (omit the field)")
            if v != v.strip():
                errs.append(f"{path}: leading/trailing whitespace")
            if unicodedata.normalize("NFC", v) != v:
                errs.append(f"{path}: text not Unicode NFC")
            if any(unicodedata.category(c) == "Cc" for c in v):
                errs.append(f"{path}: control character")
        elif isinstance(v, list):
            for i, x in enumerate(v):
                check(f"{path}[{i}]", x)
        elif isinstance(v, dict):
            for k2, x in v.items():
                check(f"{path}.{k2}", x)
        else:
            errs.append(f"{path}: unsupported type {type(v).__name__}")

    for k, v in record.items():
        if k in EXCLUDED:
            continue
        if not NAME_RE.match(k):
            errs.append(f"{k}: field name not lowercase snake_case ASCII")
        if k in DATE_FIELDS and not (isinstance(v, str) and (DATE_RE.match(v) or TS_RE.match(v))):
            errs.append(f"{k}: date must be YYYY-MM-DD or YYYY-MM-DDTHH:MM:SSZ")
        check(k, v)
    return errs
