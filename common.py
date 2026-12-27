"""Connection + transaction helpers shared by deploy and experiment scripts.

network="local": in-memory EVM (eth-tester); a fresh registry is deployed each run.
network="amoy" : Polygon Amoy testnet; settings from .env, contract from deployment.json.
"""
import json
import os
import time

from web3 import Web3

ART = json.load(open(os.path.join(os.path.dirname(__file__), "build", "HerBlocXRegistryV2.json")))
ROLES = ["FARMER_ROLE", "LAB_ROLE", "EXPORTER_ROLE", "LOGISTICS_ROLE", "CUSTOMS_ROLE"]


class Chain:
    def __init__(self, network: str):
        self.network = network
        if network == "local":
            from eth_tester import EthereumTester, PyEVMBackend
            from web3.providers.eth_tester import EthereumTesterProvider
            self.w3 = Web3(EthereumTesterProvider(EthereumTester(PyEVMBackend())))
            self.account = self.w3.eth.accounts[0]
            self.key = None
        elif network == "amoy":
            from dotenv import load_dotenv
            load_dotenv()
            rpc, key = os.getenv("RPC_URL"), os.getenv("PRIVATE_KEY")
            if not rpc or not key:
                raise SystemExit("Isi RPC_URL dan PRIVATE_KEY di file .env (lihat .env.example)")
            self.w3 = Web3(Web3.HTTPProvider(rpc, request_kwargs={"timeout": 120}))
            # Amoy is a POA chain: block extraData exceeds 32 bytes, web3.py rejects it without this
            from web3.middleware import ExtraDataToPOAMiddleware
            self.w3.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)
            if not self.w3.is_connected():
                raise SystemExit("Gagal terhubung ke RPC_URL")
            acct = self.w3.eth.account.from_key(key)
            self.account, self.key = acct.address, key
        else:
            raise SystemExit("network harus 'local' atau 'amoy'")

    def balance(self) -> float:
        return float(self.w3.from_wei(self.w3.eth.get_balance(self.account), "ether"))

    def send(self, fn=None, deploy_ctor=None) -> dict:
        """Send a transaction; return gas, latency (s), block, tx hash, status, fee (native token)."""
        call = deploy_ctor if deploy_ctor is not None else fn
        t0 = time.perf_counter()
        if self.key is None:
            tx_hash = call.transact({"from": self.account})
        else:
            tx = call.build_transaction({
                "from": self.account,
                "nonce": self.w3.eth.get_transaction_count(self.account, "pending"),
                "chainId": self.w3.eth.chain_id,
            })
            signed = self.w3.eth.account.sign_transaction(tx, self.key)
            tx_hash = self.w3.eth.send_raw_transaction(signed.raw_transaction)
        rc = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=300, poll_latency=0.5)
        latency = time.perf_counter() - t0
        price = rc.get("effectiveGasPrice", 0) or 0
        return {"tx_hash": tx_hash.hex(), "status": rc.status, "gas_used": rc.gasUsed, "block": rc.blockNumber,
                "latency_s": round(latency, 3), "fee_native": float(self.w3.from_wei(rc.gasUsed * price, "ether")),
                "contract": rc.get("contractAddress")}


def deploy(chain: Chain):
    C = chain.w3.eth.contract(abi=ART["abi"], bytecode=ART["bytecode"])
    r = chain.send(deploy_ctor=C.constructor(chain.account))
    reg = chain.w3.eth.contract(address=r["contract"], abi=ART["abi"])
    grants = []
    for role in ROLES:
        role_id = getattr(reg.functions, role)().call()
        grants.append(chain.send(reg.functions.grantRole(role_id, chain.account)))
    return reg, r, grants


def get_registry(chain: Chain):
    if chain.network == "local":
        reg, _, _ = deploy(chain)
        return reg
    dep = json.load(open("deployment.json"))
    return chain.w3.eth.contract(address=dep["contract"], abi=ART["abi"])
