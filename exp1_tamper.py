"""Experiment 1 (RQ1): tamper detection of the SHA-256 + on-chain anchoring pipeline.

1. Anchor the JCS SHA-256 hash of every dataset record.
2. For each record create TAMPERED variants (positive class) and BENIGN variants
   (same content, different representation; negative class).
3. Recompute the hash of every variant and call verify(); "flagged" = not (exists and valid).
4. Report confusion matrix, precision/recall/F1 and detection rate per tamper type.

Usage: python exp1_tamper.py --network local|amoy [--sample N]
"""
import argparse
import copy
import csv
import json
import os
import random

from common import Chain, get_registry
from herblocx_lib import DATA_TYPES, record_key, sha256_record

p = argparse.ArgumentParser()
p.add_argument("--network", default="local")
p.add_argument("--data", default="data_hdcs", help="data folder")
p.add_argument("--sample", type=int, default=0, help="records per table (0 = all)")
args = p.parse_args()

rng = random.Random(7)
ID_FIELDS = json.load(open(f"{args.data}/id_fields.json"))
records = []
for table, idf in ID_FIELDS.items():
    rows = json.load(open(f"{args.data}/{table}.json", encoding="utf-8"))
    if args.sample:
        rows = rows[: args.sample]
    records += [(table, idf, r) for r in rows]

chain = Chain(args.network)
reg = get_registry(chain)

# 1. Anchor originals in batches of 50
items = [(sha256_record(r), record_key(t, r[idf]), DATA_TYPES[t]) for t, idf, r in records]
for i in range(0, len(items), 50):
    chunk = items[i:i + 50]
    res = chain.send(reg.functions.anchorBatch([c[0] for c in chunk], [c[1] for c in chunk], [c[2] for c in chunk]))
    assert res["status"] == 1, res
print(f"anchored {len(items)} records")


# 2. Variant generators
def fields(rec, idf, kind):
    return [k for k, v in rec.items() if k != idf and isinstance(v, kind) and not isinstance(v, bool)]


def t_numeric(rec, idf):
    ks = fields(rec, idf, (int, float))
    if not ks:
        return None
    k, r = rng.choice(ks), copy.deepcopy(rec)
    r[k] = r[k] + 1 if isinstance(r[k], int) else round(r[k] + 0.01, 6)
    return r


def t_char(rec, idf):
    ks = [k for k in fields(rec, idf, str) if rec[k]]
    if not ks:
        return None
    k, r = rng.choice(ks), copy.deepcopy(rec)
    s = list(r[k]); j = rng.randrange(len(s))
    s[j] = "X" if s[j] != "X" else "Y"
    r[k] = "".join(s)
    return r


def t_delete(rec, idf):
    ks = [k for k in rec if k != idf]
    r = copy.deepcopy(rec); del r[rng.choice(ks)]
    return r


def t_add(rec, idf):
    r = copy.deepcopy(rec); r["catatan"] = ""
    return r


def t_type(rec, idf):
    ks = fields(rec, idf, (int, float))
    if not ks:
        return None
    k, r = rng.choice(ks), copy.deepcopy(rec)
    r[k] = str(r[k])
    return r


def t_idswap(rec, idf):
    r = copy.deepcopy(rec)
    r[idf] = r[idf][:-1] + ("9" if r[idf][-1] != "9" else "8")
    return r


def b_reorder(rec, idf):
    ks = list(rec); rng.shuffle(ks)
    return {k: rec[k] for k in ks}


def b_roundtrip(rec, idf):
    return json.loads(json.dumps(rec, indent=4, ensure_ascii=True))


TAMPER = {"numeric_change": t_numeric, "char_change": t_char, "field_delete": t_delete,
          "field_add": t_add, "type_change": t_type, "id_change": t_idswap}
BENIGN = {"key_reorder": b_reorder, "json_roundtrip": b_roundtrip}

rows, tp = [], 0
for table, idf, rec in records:
    for name, fn in list(TAMPER.items()) + list(BENIGN.items()):
        v = fn(rec, idf)
        if v is None:
            continue
        ex, valid, *_ = reg.functions.verify(sha256_record(v)).call()
        rows.append({"table": table, "record_id": rec[idf], "variant": name,
                     "tampered": int(name in TAMPER), "flagged": int(not (ex and valid))})

# 3. Metrics
TP = sum(r["tampered"] and r["flagged"] for r in rows)
FN = sum(r["tampered"] and not r["flagged"] for r in rows)
FP = sum((not r["tampered"]) and r["flagged"] for r in rows)
TN = sum((not r["tampered"]) and not r["flagged"] for r in rows)
prec = TP / (TP + FP) if TP + FP else 0
rec_ = TP / (TP + FN) if TP + FN else 0
f1 = 2 * prec * rec_ / (prec + rec_) if prec + rec_ else 0

os.makedirs("results", exist_ok=True)
with open(f"results/exp1_{args.network}.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

per = {}
for r in rows:
    d = per.setdefault(r["variant"], [0, 0]); d[0] += r["flagged"]; d[1] += 1
summary = {"records": len(records), "variants": len(rows),
           "confusion": {"TP": TP, "FN": FN, "FP": FP, "TN": TN},
           "precision": prec, "recall": rec_, "f1": f1,
           "flag_rate_by_variant": {k: {"flagged": a, "total": b, "rate": a / b} for k, (a, b) in per.items()}}
json.dump(summary, open(f"results/exp1_{args.network}_summary.json", "w"), indent=2)

print(f"variants: {len(rows)}  TP={TP} FN={FN} FP={FP} TN={TN}")
print(f"precision={prec:.4f} recall={rec_:.4f} F1={f1:.4f}")
for k, (a, b) in per.items():
    print(f"  {k:<15} flagged {a}/{b} ({a / b:.1%})")
