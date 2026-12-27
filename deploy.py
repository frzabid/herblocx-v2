"""Deploy HerBlocXRegistryV2 to Polygon Amoy and grant all five actor roles to the deployer wallet.

Usage:  python deploy.py
Output: deployment.json (contract address + tx hashes) -> cite these in the article.
"""
import json
from datetime import datetime, timezone

from common import Chain, deploy

chain = Chain("amoy")
print(f"Wallet  : {chain.account}\nSaldo   : {chain.balance():.4f} POL\nChain ID: {chain.w3.eth.chain_id}")
if chain.balance() < 0.05:
    raise SystemExit("Saldo kurang dari 0.05 POL. Isi dari faucet Polygon Amoy dulu.")

reg, d, grants = deploy(chain)
out = {
    "network": "polygon-amoy",
    "chain_id": chain.w3.eth.chain_id,
    "contract": reg.address,
    "deployer": chain.account,
    "deployed_at_utc": datetime.now(timezone.utc).isoformat(),
    "deploy_tx": d["tx_hash"],
    "deploy_gas": d["gas_used"],
    "role_grant_txs": [g["tx_hash"] for g in grants],
}
json.dump(out, open("deployment.json", "w"), indent=2)
print(f"\nKontrak : {reg.address}")
print(f"Explorer: https://amoy.polygonscan.com/address/{reg.address}")
print("Tersimpan di deployment.json")
