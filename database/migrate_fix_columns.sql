-- ============================================================
-- IBVAP Migration: fix missing columns that broke event saves
-- Run this ONCE on your existing live PostgreSQL database:
--
--   psql -U postgres -d ibvap -f migrate_fix_columns.sql
--
-- Safe to run multiple times (uses IF NOT EXISTS / IF EXISTS).
-- ============================================================

-- 1. cameras: add updated_at (was missing → crashed every INSERT)
ALTER TABLE cameras
    ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP;

-- 2. detections: add event_id (was missing → crashed INSERT)
ALTER TABLE detections
    ADD COLUMN IF NOT EXISTS event_id TEXT;

ALTER TABLE detections
    DROP CONSTRAINT IF EXISTS fk_detections_event;

ALTER TABLE detections
    ADD CONSTRAINT fk_detections_event
    FOREIGN KEY (event_id) REFERENCES events(event_id) ON DELETE CASCADE;

-- 3. vehicles: add event_id (was missing → crashed INSERT)
ALTER TABLE vehicles
    ADD COLUMN IF NOT EXISTS event_id TEXT;

ALTER TABLE vehicles
    DROP CONSTRAINT IF EXISTS fk_vehicles_event;

ALTER TABLE vehicles
    ADD CONSTRAINT fk_vehicles_event
    FOREIGN KEY (event_id) REFERENCES events(event_id) ON DELETE CASCADE;

-- Verify
SELECT column_name FROM information_schema.columns
WHERE table_name = 'cameras' ORDER BY ordinal_position;

SELECT column_name FROM information_schema.columns
WHERE table_name = 'detections' ORDER BY ordinal_position;

SELECT column_name FROM information_schema.columns
WHERE table_name = 'vehicles' ORDER BY ordinal_position;
