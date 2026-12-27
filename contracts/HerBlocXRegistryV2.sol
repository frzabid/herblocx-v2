// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";
import {Pausable} from "@openzeppelin/contracts/utils/Pausable.sol";

/**
 * @title  HerBlocX Registry v2
 * @notice Hash-anchoring registry for herbal export supply-chain records.
 *         Only SHA-256 digests of off-chain records are stored on-chain.
 *
 * Changes from v1:
 *  - Per-actor write access (FARMER, LAB, EXPORTER, LOGISTICS, CUSTOMS) via AccessControl
 *  - Record identity = bytes32 recordKey = keccak256(tableName, recordId), computed off-chain
 *    (fixes the duplicate-ID overwrite bug and keeps plain-text IDs off the public chain)
 *  - Versioning: every update links to the previous hash of the same record
 *  - Same validation for single and batch writes; batch limited to 50
 *  - Compact storage (one packed slot + two hashes per record)
 */
contract HerBlocXRegistryV2 is AccessControl, Pausable {
    // ── Roles ──────────────────────────────────────────────
    bytes32 public constant FARMER_ROLE    = keccak256("FARMER_ROLE");
    bytes32 public constant LAB_ROLE       = keccak256("LAB_ROLE");
    bytes32 public constant EXPORTER_ROLE  = keccak256("EXPORTER_ROLE");
    bytes32 public constant LOGISTICS_ROLE = keccak256("LOGISTICS_ROLE");
    bytes32 public constant CUSTOMS_ROLE   = keccak256("CUSTOMS_ROLE");

    // ── Data types (supply-chain entities) ─────────────────
    enum DataType {
        FARMER_PROFILE,     // 0  FARMER
        PLANTATION,         // 1  FARMER
        HARVEST,            // 2  FARMER
        POST_HARVEST,       // 3  FARMER
        PROCESSING,         // 4  EXPORTER
        LAB_TEST,           // 5  LAB
        CERTIFICATION,      // 6  LAB
        PACKAGING,          // 7  EXPORTER
        PRODUCT_BATCH,      // 8  EXPORTER
        TRADE_TRANSACTION,  // 9  EXPORTER
        SHIPMENT,           // 10 LOGISTICS
        EXPORT_DOCUMENT,    // 11 CUSTOMS
        BUYER_PROFILE,      // 12 EXPORTER
        SUPPLIER_PROFILE    // 13 EXPORTER
    }
    uint8 public constant DATA_TYPE_COUNT = 14;
    uint256 public constant MAX_BATCH = 50;

    // ── Storage ────────────────────────────────────────────
    struct HashRecord {
        // slot 0 (31 bytes packed)
        address  submittedBy;
        uint40   timestamp;     // 0 = not stored
        uint32   version;       // 1, 2, 3, ...
        DataType dataType;
        bool     revoked;
        // slot 1, 2
        bytes32  recordKey;     // keccak256(tableName, recordId)
        bytes32  previousHash;  // 0x0 for version 1
    }

    mapping(bytes32 => HashRecord) private _records;    // dataHash  => record
    mapping(bytes32 => bytes32)    private _latestHash; // recordKey => newest dataHash
    mapping(uint8 => bytes32)      public  writerRole;  // dataType  => role allowed to write it
    uint256 public totalRecords;

    // ── Events ─────────────────────────────────────────────
    event HashAnchored(
        bytes32 indexed dataHash,
        bytes32 indexed recordKey,
        DataType indexed dataType,
        uint32  version,
        bytes32 previousHash,
        address submittedBy
    );
    event HashRevoked(bytes32 indexed dataHash, address indexed revokedBy, string reason);
    event WriterRoleSet(uint8 indexed dataType, bytes32 role);

    // ── Errors ─────────────────────────────────────────────
    error EmptyHash();
    error EmptyRecordKey();
    error HashAlreadyStored(bytes32 dataHash);
    error InvalidDataType(uint8 dataType);
    error NotAllowedForDataType(address caller, uint8 dataType);
    error DataTypeMismatch(bytes32 recordKey);
    error BatchEmpty();
    error BatchTooLarge(uint256 size);
    error LengthMismatch();
    error HashNotFound(bytes32 dataHash);
    error AlreadyRevoked(bytes32 dataHash);
    error EmptyReason();

    constructor(address admin) {
        _grantRole(DEFAULT_ADMIN_ROLE, admin);

        bytes32[14] memory defaults = [
            FARMER_ROLE, FARMER_ROLE, FARMER_ROLE, FARMER_ROLE,
            EXPORTER_ROLE, LAB_ROLE, LAB_ROLE, EXPORTER_ROLE,
            EXPORTER_ROLE, EXPORTER_ROLE, LOGISTICS_ROLE, CUSTOMS_ROLE,
            EXPORTER_ROLE, EXPORTER_ROLE
        ];
        for (uint8 i = 0; i < DATA_TYPE_COUNT; i++) {
            writerRole[i] = defaults[i];
        }
    }

    // ============================================================
    //  WRITE
    // ============================================================

    /// @notice Anchor one record hash. A new hash for an existing recordKey becomes its next version.
    function anchor(bytes32 dataHash, bytes32 recordKey, uint8 dataType) external whenNotPaused {
        _anchor(dataHash, recordKey, dataType);
    }

    /// @notice Anchor up to 50 record hashes in one transaction.
    function anchorBatch(
        bytes32[] calldata dataHashes,
        bytes32[] calldata recordKeys,
        uint8[]   calldata dataTypes
    ) external whenNotPaused {
        uint256 n = dataHashes.length;
        if (n == 0) revert BatchEmpty();
        if (n > MAX_BATCH) revert BatchTooLarge(n);
        if (recordKeys.length != n || dataTypes.length != n) revert LengthMismatch();
        for (uint256 i = 0; i < n; ) {
            _anchor(dataHashes[i], recordKeys[i], dataTypes[i]);
            unchecked { ++i; }
        }
    }

    /// @notice Mark a hash as invalid (e.g. proven fraudulent). The record stays for audit.
    function revoke(bytes32 dataHash, string calldata reason) external onlyRole(DEFAULT_ADMIN_ROLE) {
        HashRecord storage r = _records[dataHash];
        if (r.timestamp == 0) revert HashNotFound(dataHash);
        if (r.revoked) revert AlreadyRevoked(dataHash);
        if (bytes(reason).length == 0) revert EmptyReason();
        r.revoked = true;
        emit HashRevoked(dataHash, msg.sender, reason);
    }

    function _anchor(bytes32 dataHash, bytes32 recordKey, uint8 dataType) internal {
        if (dataHash == bytes32(0)) revert EmptyHash();
        if (recordKey == bytes32(0)) revert EmptyRecordKey();
        if (dataType >= DATA_TYPE_COUNT) revert InvalidDataType(dataType);
        if (!hasRole(writerRole[dataType], msg.sender)) revert NotAllowedForDataType(msg.sender, dataType);
        if (_records[dataHash].timestamp != 0) revert HashAlreadyStored(dataHash);

        bytes32 prev = _latestHash[recordKey];
        uint32 version = 1;
        if (prev != bytes32(0)) {
            HashRecord storage p = _records[prev];
            if (uint8(p.dataType) != dataType) revert DataTypeMismatch(recordKey);
            version = p.version + 1;
        }

        _records[dataHash] = HashRecord({
            submittedBy:  msg.sender,
            timestamp:    uint40(block.timestamp),
            version:      version,
            dataType:     DataType(dataType),
            revoked:      false,
            recordKey:    recordKey,
            previousHash: prev
        });
        _latestHash[recordKey] = dataHash;
        unchecked { ++totalRecords; }

        emit HashAnchored(dataHash, recordKey, DataType(dataType), version, prev, msg.sender);
    }

    // ============================================================
    //  READ (free, anyone)
    // ============================================================

    /**
     * @notice Verify a recomputed hash.
     * @return exists   hash was anchored
     * @return valid    anchored and not revoked
     * @return isLatest it is the newest version of its record
     */
    function verify(bytes32 dataHash)
        external
        view
        returns (
            bool exists,
            bool valid,
            bool isLatest,
            bytes32 recordKey,
            uint32 version,
            uint8 dataType,
            uint40 timestamp,
            address submittedBy
        )
    {
        HashRecord storage r = _records[dataHash];
        exists = r.timestamp != 0;
        valid = exists && !r.revoked;
        isLatest = exists && _latestHash[r.recordKey] == dataHash;
        return (exists, valid, isLatest, r.recordKey, r.version, uint8(r.dataType), r.timestamp, r.submittedBy);
    }

    function latestHash(bytes32 recordKey) external view returns (bytes32) {
        return _latestHash[recordKey];
    }

    function previousHash(bytes32 dataHash) external view returns (bytes32) {
        return _records[dataHash].previousHash;
    }

    // ============================================================
    //  ADMIN
    // ============================================================

    function setWriterRole(uint8 dataType, bytes32 role) external onlyRole(DEFAULT_ADMIN_ROLE) {
        if (dataType >= DATA_TYPE_COUNT) revert InvalidDataType(dataType);
        writerRole[dataType] = role;
        emit WriterRoleSet(dataType, role);
    }

    function pause() external onlyRole(DEFAULT_ADMIN_ROLE) { _pause(); }
    function unpause() external onlyRole(DEFAULT_ADMIN_ROLE) { _unpause(); }
}
