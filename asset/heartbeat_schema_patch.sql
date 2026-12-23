CREATE TABLE IF NOT EXISTS shift_heartbeats (
    heartbeat_id INTEGER PRIMARY KEY AUTOINCREMENT,
    shift_id TEXT NOT NULL UNIQUE,
    window_start_utc TEXT NOT NULL,
    window_end_utc TEXT NOT NULL,
    recorded_utc TEXT NOT NULL,
    collector_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('NO_MALICIOUS_ACTIVITY', 'INCIDENTS_OBSERVED')),
    summary_message TEXT NOT NULL,
    incident_count INTEGER NOT NULL DEFAULT 0,
    packet_path TEXT NOT NULL,
    packet_sha256 TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_heartbeats_window ON shift_heartbeats(window_start_utc, window_end_utc);
