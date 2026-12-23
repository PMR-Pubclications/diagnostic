PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS cases (
    case_id TEXT PRIMARY KEY,
    created_utc TEXT NOT NULL,
    legal_authority_ref TEXT NOT NULL,
    collector_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('OPEN', 'STAGED', 'EXPORTED', 'CLOSED'))
);

CREATE TABLE IF NOT EXISTS network_evidence (
    evidence_id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
    src_ip TEXT NOT NULL,
    src_port INTEGER,
    dst_ip TEXT NOT NULL,
    dst_port INTEGER,
    protocol TEXT NOT NULL,
    iface TEXT NOT NULL,
    observed_start_utc TEXT NOT NULL,
    observed_end_utc TEXT NOT NULL,
    behavior_category TEXT NOT NULL,
    event_count INTEGER NOT NULL DEFAULT 1,
    pcap_file TEXT NOT NULL,
    pcap_sha256 TEXT NOT NULL,
    audit_chain_tail_sha256 TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS provider_corroboration (
    corroboration_id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
    records_status TEXT NOT NULL CHECK (records_status IN ('PENDING', 'RECEIVED', 'PARTIAL', 'UNAVAILABLE')),
    provider_name TEXT,
    asn TEXT,
    lease_or_cgnat_match TEXT,
    cpe_type TEXT,
    cpe_mac_address TEXT,
    cpe_serial_or_ont_id TEXT,
    billing_account_id TEXT,
    bill_payer_name TEXT,
    last_known_billing_address TEXT,
    account_status TEXT
);

CREATE TABLE IF NOT EXISTS bot_attestations (
    attestation_id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
    bot_id TEXT NOT NULL CHECK (bot_id IN ('Warden', 'Handyman', 'Engineer')),
    bundle_sha256 TEXT NOT NULL,
    timestamp_utc TEXT NOT NULL,
    nonce TEXT NOT NULL,
    signature_alg TEXT NOT NULL,
    signature_hex TEXT NOT NULL,
    UNIQUE(case_id, bot_id, nonce)
);

CREATE TABLE IF NOT EXISTS blockchain_anchors (
    anchor_id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
    bundle_sha256 TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('PENDING', 'ANCHORED', 'FAILED')),
    network TEXT,
    tx_hash TEXT,
    block_height INTEGER,
    anchored_utc TEXT
);

CREATE TABLE IF NOT EXISTS packet_exports (
    export_id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
    exported_utc TEXT NOT NULL,
    packet_path TEXT NOT NULL,
    packet_sha256 TEXT NOT NULL,
    target_channel TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_evidence_case_ip ON network_evidence(case_id, src_ip);
CREATE INDEX IF NOT EXISTS idx_attestations_case ON bot_attestations(case_id);
