-- IBVAP PostgreSQL schema  (corrected – all columns match event_store.py)
CREATE EXTENSION IF NOT EXISTS vector;

-- ── cameras ──────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS cameras (
    camera_id  TEXT PRIMARY KEY,
    zone       TEXT,
    status     TEXT,
    updated_at TIMESTAMP                          -- required by save_event_bundle
);

-- ── detections ───────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS detections (
    detection_id BIGSERIAL PRIMARY KEY,
    camera_id    TEXT             NOT NULL REFERENCES cameras(camera_id),
    timestamp    TIMESTAMP        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    object_type  TEXT,
    track_id     BIGINT,
    confidence   DOUBLE PRECISION,
    bbox         JSONB,
    event_id     TEXT                           -- FK added after events table
);

-- ── vehicles ─────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS vehicles (
    vehicle_id     BIGSERIAL PRIMARY KEY,
    track_id       BIGINT,
    vehicle_type   TEXT,
    plate_number   TEXT,
    ocr_confidence DOUBLE PRECISION,
    event_id       TEXT                         -- FK added after events table
);

-- ── events ───────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS events (
    event_id    TEXT             PRIMARY KEY,
    camera_id   TEXT             NOT NULL REFERENCES cameras(camera_id),
    mode        TEXT             NOT NULL,
    timestamp   TIMESTAMP        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    event_type  TEXT             NOT NULL,
    object_type TEXT,
    track_id    BIGINT,
    confidence  DOUBLE PRECISION
);

-- Add FK now that events exists
ALTER TABLE detections
    ADD CONSTRAINT IF NOT EXISTS fk_detections_event
    FOREIGN KEY (event_id) REFERENCES events(event_id) ON DELETE CASCADE;

ALTER TABLE vehicles
    ADD CONSTRAINT IF NOT EXISTS fk_vehicles_event
    FOREIGN KEY (event_id) REFERENCES events(event_id) ON DELETE CASCADE;

-- ── evidence ─────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS evidence (
    evidence_id   BIGSERIAL PRIMARY KEY,
    event_id      TEXT      NOT NULL REFERENCES events(event_id) ON DELETE CASCADE,
    snapshot_path TEXT      NOT NULL,
    created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ── event_documents (RAG / pgvector) ─────────────────────────
-- nomic-embed-text → 768 dims.  Change vector(768) if you switch models.
CREATE TABLE IF NOT EXISTS event_documents (
    document_id BIGSERIAL PRIMARY KEY,
    event_id    TEXT NOT NULL UNIQUE REFERENCES events(event_id) ON DELETE CASCADE,
    content     TEXT NOT NULL,
    embedding   VECTOR(768),
    zone        TEXT,
    description TEXT,
    specifications JSONB
);

-- ── indexes ──────────────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_detections_camera_time
    ON detections(camera_id, timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_events_camera_time
    ON events(camera_id, timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_events_type_time
    ON events(event_type, timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_vehicles_track
    ON vehicles(track_id);

CREATE INDEX IF NOT EXISTS idx_evidence_event
    ON evidence(event_id);

CREATE INDEX IF NOT EXISTS idx_event_documents_event
    ON event_documents(event_id);

CREATE INDEX IF NOT EXISTS idx_event_documents_embedding
    ON event_documents USING hnsw (embedding vector_cosine_ops);
