"""Experiment 3 (RQ3): gas cost and confirmation latency vs batch size.

For each batch size n in SIZES, send REPS anchorBatch transactions of n new records,
plus REPS single-record version updates. Records gas used, latency (send -> receipt),
fee, block and tx hash. Fits gas = a + b*n by least squares.

Usage: python exp3_cost.py --network local|amoy [--reps 5] [--dry-run]
       --dry-run (amoy) prints the estimated POL needed and exits.
"""
import argparse
import csv
import hashlib
import json
import os
import statistics as st
import time

import numpy as np

from common import Chain, get_registry
from herblocx_lib import record_key

SIZES = [1, 5, 10, 25, 50]
p = argparse.ArgumentParser()
p.add_argument("--network", default="local")
p.add_argument("--reps", type=int, default=5)
p.add_argument("--dry-run", action="store_true")
args = p.parse_args()

chain = Chain(args.network)
run_id = str(int(time.time()))   # unique hashes per run, so re-runs never collide


def h(*parts):
    return hashlib.sha256("|".join(map(str, (run_id,) + parts)).encode()).digest()


n_records = args.reps * (sum(SIZES) + 2)
if args.network == "amoy":
    est_gas = args.reps * sum(60_000 + 80_000 * n for n in SIZES) + args.reps * 2 * 130_000
    gp = chain.w3.eth.gas_price
    need = float(chain.w3.from_wei(est_gas * gp, "ether"))
    print(f"Perkiraan: {est_gas:,} gas x {gp / 1e9:.1f} gwei = {need:.4f} POL (saldo {chain.balance():.4f} POL)")
    if args.dry_run:
        raise SystemExit
    if chain.balance() < need * 1.2:
        raise SystemExit("Saldo kurang. Isi faucet atau kurangi --reps.")

reg = get_registry(chain)
DT = 5  # LAB_TEST
rows = []
for rep in range(args.reps):
    for n in SIZES:
        hs = [h("b", n, rep, i) for i in range(n)]
        ks = [record_key("exp3", f"{run_id}-b{n}-r{rep}-{i}") for i in range(n)]
        r = chain.send(reg.functions.anchorBatch(hs, ks, [DT] * n))
        rows.append({"scenario": "batch_new", "n": n, "rep": rep, **r})
        print(f"rep {rep} n={n:>2} gas={r['gas_used']:>9,} latency={r['latency_s']:.2f}s")
    # single new record, then a version update of that same record
    k = record_key("exp3", f"{run_id}-single-{rep}")
    r1 = chain.send(reg.functions.anchor(h("s", rep, 1), k, DT))
    r2 = chain.send(reg.functions.anchor(h("s", rep, 2), k, DT))
    rows.append({"scenario": "single_new", "n": 1, "rep": rep, **r1})
    rows.append({"scenario": "single_update_v2", "n": 1, "rep": rep, **r2})

os.makedirs("results", exist_ok=True)
with open(f"results/exp3_{args.network}.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

batch = [r for r in rows if r["scenario"] == "batch_new"]
x = np.array([r["n"] for r in batch], float)
y = np.array([r["gas_used"] for r in batch], float)
b, a = np.polyfit(x, y, 1)
yhat = a + b * x
r2 = 1 - ((y - yhat) ** 2).sum() / ((y - y.mean()) ** 2).sum()

summary = {"network": args.network, "reps": args.reps, "run_id": run_id,
           "regression_gas": {"intercept_a": a, "slope_b_per_record": b, "r2": r2}, "by_size": {}}
print(f"\nRegresi: gas = {a:,.0f} + {b:,.0f} x n   (R^2 = {r2:.5f})")
print(f"{'n':>3} {'gas mean':>12} {'gas/record':>11} {'latency mean (s)':>17} {'latency sd':>11}")
for n in SIZES:
    g = [r["gas_used"] for r in batch if r["n"] == n]
    lat = [r["latency_s"] for r in batch if r["n"] == n]
    sd = st.stdev(lat) if len(lat) > 1 else 0.0
    summary["by_size"][n] = {"gas_mean": st.mean(g), "gas_per_record": st.mean(g) / n,
                             "latency_mean_s": st.mean(lat), "latency_sd_s": sd,
                             "fee_mean_native": st.mean(r["fee_native"] for r in batch if r["n"] == n)}
    print(f"{n:>3} {st.mean(g):>12,.0f} {st.mean(g) / n:>11,.0f} {st.mean(lat):>17.2f} {sd:>11.2f}")
for sc in ["single_new", "single_update_v2"]:
    g = [r["gas_used"] for r in rows if r["scenario"] == sc]
    summary[sc] = {"gas_mean": st.mean(g)}
    print(f"{sc:<17} gas mean {st.mean(g):,.0f}")
json.dump(summary, open(f"results/exp3_{args.network}_summary.json", "w"), indent=2, default=float)
