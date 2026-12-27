"""Convert data/ (raw database export) into data_hdcs/ (HDCS v1.0) and validate every record."""
import json, os
from hdcs import to_hdcs, validate

ids = json.load(open("data/id_fields.json"))
os.makedirs("data_hdcs", exist_ok=True)
total = bad = 0
for t in ids:
    rows = [to_hdcs(r) for r in json.load(open(f"data/{t}.json", encoding="utf-8"))]
    for r in rows:
        total += 1
        e = validate(r)
        if e:
            bad += 1; print(t, r[ids[t]], e)
    json.dump(rows, open(f"data_hdcs/{t}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
json.dump(ids, open("data_hdcs/id_fields.json", "w"), indent=2)
print(f"{total} records converted, {bad} HDCS violations")
