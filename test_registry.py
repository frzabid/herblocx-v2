"""Functional tests for HerBlocXRegistryV2 on a local EVM (eth-tester / py-evm)."""
import json

from eth_tester import EthereumTester, PyEVMBackend
from web3 import Web3
from web3.providers.eth_tester import EthereumTesterProvider

from herblocx_lib import DATA_TYPES, record_key, sha256_record

art = json.load(open("build/HerBlocXRegistryV2.json"))
w3 = Web3(EthereumTesterProvider(EthereumTester(PyEVMBackend())))
admin, farmer, lab, exporter, logistics, customs, outsider = w3.eth.accounts[:7]

C = w3.eth.contract(abi=art["abi"], bytecode=art["bytecode"])
tx = C.constructor(admin).transact({"from": admin})
r = w3.eth.wait_for_transaction_receipt(tx)
reg = w3.eth.contract(address=r.contractAddress, abi=art["abi"])
print(f"deploy gas: {r.gasUsed:,}")

for role, who in [("FARMER_ROLE", farmer), ("LAB_ROLE", lab), ("EXPORTER_ROLE", exporter),
                  ("LOGISTICS_ROLE", logistics), ("CUSTOMS_ROLE", customs)]:
    reg.functions.grantRole(getattr(reg.functions, role)().call(), who).transact({"from": admin})

results = []


def check(name, cond):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name)


def reverts(fn, sender):
    try:
        fn.transact({"from": sender})
        return False
    except Exception:
        return True


def send(fn, sender):
    return w3.eth.wait_for_transaction_receipt(fn.transact({"from": sender}))


panen = {"panen_id": "HRV-2024-001", "kebun_id": "KBN-FRM001-001", "komoditas": "Jahe merah",
         "berat_kg": 500, "tanggal_panen": "2024-05-01"}
h1 = sha256_record(panen)
k_panen = record_key("panen", panen["panen_id"])

# 1. Authorised actor can anchor its own data type
rc = send(reg.functions.anchor(h1, k_panen, DATA_TYPES["panen"]), farmer)
print(f"  anchor gas: {rc.gasUsed:,}")
ex, valid, latest, rk, ver, dt, ts, by = reg.functions.verify(h1).call()
check("farmer anchors HARVEST record (v1)", ex and valid and latest and ver == 1 and by == farmer)

# 2. Role separation: lab cannot write harvest data; outsider cannot write anything
h_fake = sha256_record({**panen, "berat_kg": 900})
check("lab blocked from HARVEST", reverts(reg.functions.anchor(h_fake, k_panen, DATA_TYPES["panen"]), lab))
check("outsider blocked", reverts(reg.functions.anchor(h_fake, k_panen, DATA_TYPES["panen"]), outsider))

# 3. Tamper detection: one field changed -> hash not found
tampered = {**panen, "berat_kg": 501}
ex_t, *_ = reg.functions.verify(sha256_record(tampered)).call()
check("1-unit change in berat_kg not verified", not ex_t)

# 4. Key order / whitespace do not matter (canonicalization)
reordered = {k: panen[k] for k in reversed(list(panen))}
check("reordered keys give same hash", sha256_record(reordered) == h1)

# 5. Versioning: legitimate update links to previous hash
panen_v2 = {**panen, "berat_kg": 480, "catatan": "koreksi timbangan"}
h2 = sha256_record(panen_v2)
send(reg.functions.anchor(h2, k_panen, DATA_TYPES["panen"]), farmer)
_, _, latest1, *_ = reg.functions.verify(h1).call()
_, _, latest2, _, ver2, *_ = reg.functions.verify(h2).call()
check("update becomes v2 and links to v1",
      ver2 == 2 and latest2 and not latest1 and reg.functions.previousHash(h2).call() == h1)

# 6. Same record ID in two tables no longer collides (v1 bug)
petani = {"petani_id": "FRM-2024-001", "nama": "Budi"}
dash = {"petani_id": "FRM-2024-001", "total_panen_kg": 1200}
k1, k2 = record_key("petani", "FRM-2024-001"), record_key("petani_dashboard", "FRM-2024-001")
send(reg.functions.anchor(sha256_record(petani), k1, DATA_TYPES["petani"]), farmer)
check("same ID in different tables -> different keys", k1 != k2 and
      reg.functions.latestHash(k1).call() == sha256_record(petani))

# 7. Duplicate hash rejected
check("duplicate hash rejected", reverts(reg.functions.anchor(h1, k_panen, DATA_TYPES["panen"]), farmer))

# 8. Data type cannot change within one record key
check("data-type switch on same key rejected",
      reverts(reg.functions.anchor(sha256_record({"x": 1}), k_panen, DATA_TYPES["pasca_panen"]), farmer))

# 9. Batch: valid batch of 10, oversize batch rejected
lab_recs = [{"pengujian_id": f"TST-2024-{i:03d}", "kadar_air_pct": 9 + i / 10} for i in range(1, 11)]
hs = [sha256_record(x) for x in lab_recs]
ks = [record_key("pengujian", x["pengujian_id"]) for x in lab_recs]
rcb = send(reg.functions.anchorBatch(hs, ks, [DATA_TYPES["pengujian"]] * 10), lab)
print(f"  batch(10) gas: {rcb.gasUsed:,}  ({rcb.gasUsed // 10:,} per record)")
check("lab batch of 10 anchored", all(reg.functions.verify(h).call()[0] for h in hs))
big = [sha256_record({"n": i}) for i in range(51)]
check("batch of 51 rejected", reverts(reg.functions.anchorBatch(
    big, [record_key("pengujian", str(i)) for i in range(51)], [5] * 51), lab))
check("length mismatch rejected", reverts(reg.functions.anchorBatch(hs[:2], ks[:1], [5, 5]), lab))

# 10. Revoke: only admin, record stays but becomes invalid
check("non-admin cannot revoke", reverts(reg.functions.revoke(hs[0], "uji"), lab))
send(reg.functions.revoke(hs[0], "Hasil uji lab terbukti dipalsukan"), admin)
ex_r, valid_r, *_ = reg.functions.verify(hs[0]).call()
check("revoked hash still exists but invalid", ex_r and not valid_r)

# 11. Pause blocks writes
send(reg.functions.pause(), admin)
check("paused contract blocks anchor",
      reverts(reg.functions.anchor(sha256_record({"y": 2}), k_panen, DATA_TYPES["panen"]), farmer))
send(reg.functions.unpause(), admin)

check("totalRecords counts all anchors", reg.functions.totalRecords().call() == 13)

passed = sum(ok for _, ok in results)
print(f"\n{passed}/{len(results)} tests passed")
