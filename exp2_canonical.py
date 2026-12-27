"""Experiment 2 (RQ2): effect of canonicalization and data standardization on verification consistency.

Scenario: a producer hashes a record in Python (backend); an independent verifier re-hashes the
same JSON text in JavaScript (e.g. a buyer's web app). A "false mismatch" = identical data, different
hashes, so a genuine record would fail verification.

Methods (Python side vs JS side):
  naive : json.dumps(sort_keys, compact)                vs JSON.stringify(sorted keys)
  patch : naive + integral floats converted to int       vs JSON.stringify(sorted keys)
  jcs   : rfc8785                                        vs canonicalize (RFC 8785)

Data sets:
  raw        : 420 records as a database would export them (decimal columns as floats)
  hdcs       : the same 420 records converted to HDCS v1.0 (integers in smallest unit)
  edge_cases : 19 value edge cases; also checked against the HDCS validator
Usage: python exp2_canonical.py
"""
import hashlib
import json
import os
import subprocess
import tempfile

import rfc8785

from hdcs import validate
from herblocx_lib import canonical_bytes, canonical_bytes_v1


def load(folder):
    ids = json.load(open(f"{folder}/id_fields.json"))
    out = []
    for t, idf in ids.items():
        for r in json.load(open(f"{folder}/{t}.json", encoding="utf-8")):
            out.append({"id": f"{t}:{r[idf]}", "group": t, "record": r})
    return out


EDGE = {
    "integral_float": 500.0, "small_float": 0.1, "sum_float": 0.1 + 0.2, "tiny_float": 1e-7,
    "large_float": 1e21, "sci_float": 2.5e-5, "negative_zero": -0.0, "big_int": 9007199254740993,
    "currency_idr": 42500.0, "percent": 12.50, "unicode_name": "Kunyit — curcuma longa",
    "accented": "Café Jamu", "emoji": "jahe 🌿", "escaped_quote": 'kode "A1"', "newline": "baris1\nbaris2",
    "nested_list": [1.0, 2.5, 3], "empty_string": "", "null_value": None, "bool": True,
}
SETS = {
    "raw": load("data"),
    "hdcs": load("data_hdcs"),
    "edge_cases": [{"id": f"edge:{k}", "group": "edge_case", "record": {"value": v}} for k, v in EDGE.items()],
}


def int_patch(v):
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, list):
        return [int_patch(x) for x in v]
    if isinstance(v, dict):
        return {k: int_patch(x) for k, x in v.items()}
    return v


def sha(b):
    return hashlib.sha256(b).hexdigest()


def py_hashes(items):
    out = {}
    for it in items:
        rec = json.loads(json.dumps(it["record"], ensure_ascii=False))   # same JSON text as the verifier
        try:
            jcs = sha(canonical_bytes(rec))
        except rfc8785.CanonicalizationError:
            jcs = None                                                    # rejected explicitly
        out[it["id"]] = {"naive": sha(canonical_bytes_v1(rec)), "patch": sha(canonical_bytes_v1(int_patch(rec))),
                         "jcs": jcs}
    return out


def js_hashes(items):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump([{"id": i["id"], "record": i["record"]} for i in items], f, ensure_ascii=False)
        path = f.name
    res = subprocess.run(["node", "canon_js.js", path], capture_output=True, text=True, check=True)
    os.unlink(path)
    return {r["id"]: r for r in json.loads(res.stdout)}


rows = []
for name, items in SETS.items():
    py, js = py_hashes(items), js_hashes(items)
    for it in items:
        p, j = py[it["id"]], js[it["id"]]
        rows.append({"set": name, "group": it["group"], "id": it["id"],
                     "naive_mismatch": int(p["naive"] != j["naive"]),
                     "patch_mismatch": int(p["patch"] != j["naive"]),
                     "jcs_rejected": int(p["jcs"] is None),
                     "jcs_mismatch": int(p["jcs"] is not None and p["jcs"] != j["jcs"]),
                     "hdcs_valid": int(not validate({**it["record"], "hdcs_version": "1.0"}))})

os.makedirs("results", exist_ok=True)
json.dump(rows, open("results/exp2_rows.json", "w"), indent=1)

summary = {}
print(f"{'set':<11}{'n':>5}{'naive':>8}{'patch':>8}{'JCS':>6}{'JCS rejected':>14}")
for s in SETS:
    sub = [r for r in rows if r["set"] == s]
    d = {"n": len(sub)}
    for m in ["naive_mismatch", "patch_mismatch", "jcs_mismatch", "jcs_rejected"]:
        d[m] = sum(r[m] for r in sub)
    summary[s] = d
    print(f"{s:<11}{d['n']:>5}{d['naive_mismatch']:>8}{d['patch_mismatch']:>8}{d['jcs_mismatch']:>6}{d['jcs_rejected']:>14}")

edge = [r for r in rows if r["set"] == "edge_cases"]
summary["edge_detail"] = {r["id"].split(":", 1)[1]: {k: r[k] for k in
                          ["naive_mismatch", "patch_mismatch", "jcs_mismatch", "jcs_rejected", "hdcs_valid"]} for r in edge}
json.dump(summary, open("results/exp2_summary.json", "w"), indent=2)

print("\nedge case        naive patch  JCS  HDCS-valid")
for k, v in summary["edge_detail"].items():
    jcs = "rej" if v["jcs_rejected"] else v["jcs_mismatch"]
    print(f"{k:<16}{v['naive_mismatch']:>6}{v['patch_mismatch']:>6}{jcs:>5}{v['hdcs_valid']:>8}")
