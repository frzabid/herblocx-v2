"""HerBlocX v2 helpers: RFC 8785 canonicalization, SHA-256 hashing, record keys."""
import hashlib
import json

import rfc8785
from web3 import Web3

# DataType enum in HerBlocXRegistryV2.sol
DATA_TYPES = {
    "petani": 0,          # FARMER_PROFILE
    "kebun": 1,           # PLANTATION
    "panen": 2,           # HARVEST
    "pasca_panen": 3,     # POST_HARVEST
    "pengolahan": 4,      # PROCESSING
    "pengujian": 5,       # LAB_TEST
    "sertifikasi": 6,     # CERTIFICATION
    "pengemasan": 7,      # PACKAGING
    "batch_produk": 8,    # PRODUCT_BATCH
    "transaksi": 9,       # TRADE_TRANSACTION
    "pengiriman": 10,     # SHIPMENT
    "dokumen_ekspor": 11, # EXPORT_DOCUMENT
    "buyer": 12,          # BUYER_PROFILE
    "supplier": 13,       # SUPPLIER_PROFILE
}

HASH_EXCLUDED_FIELDS = ("sha256_hash", "hashed_at")


def canonical_bytes(record: dict) -> bytes:
    """RFC 8785 (JCS) canonical form, excluding hash bookkeeping fields."""
    clean = {k: v for k, v in record.items() if k not in HASH_EXCLUDED_FIELDS}
    return rfc8785.dumps(clean)


def canonical_bytes_v1(record: dict) -> bytes:
    """v1 method (json.dumps), kept only for the comparison experiment."""
    clean = {k: v for k, v in record.items() if k not in HASH_EXCLUDED_FIELDS}
    return json.dumps(clean, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, default=str).encode("utf-8")


def sha256_record(record: dict, method: str = "jcs") -> bytes:
    data = canonical_bytes(record) if method == "jcs" else canonical_bytes_v1(record)
    return hashlib.sha256(data).digest()


def record_key(table: str, record_id: str) -> bytes:
    """keccak256("<table>:<record_id>") -> bytes32. Unique per table, hides the plain ID on-chain."""
    return Web3.keccak(text=f"{table}:{record_id}")
