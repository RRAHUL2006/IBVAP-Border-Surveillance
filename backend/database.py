
import os
from contextlib import contextmanager
import psycopg2
try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass
from psycopg2.extras import RealDictCursor, Json

def _dsn():
    return os.getenv("IBVAP_DATABASE_URL") or (
        f"dbname={os.getenv('POSTGRES_DB', 'ibvap')} "
        f"user={os.getenv('POSTGRES_USER', 'postgres')} "
        f"password={os.getenv('POSTGRES_PASSWORD', '')} "
        f"host={os.getenv('POSTGRES_HOST', 'localhost')} "
        f"port={os.getenv('POSTGRES_PORT', '5432')}"
    )

@contextmanager
def connection():
    conn = psycopg2.connect(_dsn())
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def vector_literal(values):
    if values is None:
        return None
    return "[" + ",".join(f"{float(v):.10g}" for v in values) + "]"

def fetch_event_bundles(event_ids):
    if not event_ids:
        return []
    with connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT
                    e.event_id, e.camera_id, e.mode, e.timestamp,
                    e.event_type, e.object_type, e.track_id, e.confidence,
                    c.zone, c.status AS camera_status
                FROM events e
                LEFT JOIN cameras c ON c.camera_id = e.camera_id
                WHERE e.event_id = ANY(%s)
                ORDER BY e.timestamp DESC
            """, (list(event_ids),))
            events = [dict(r) for r in cur.fetchall()]

            cur.execute("""
                SELECT event_id, evidence_id, snapshot_path, created_at
                FROM evidence
                WHERE event_id = ANY(%s)
                ORDER BY created_at DESC
            """, (list(event_ids),))
            evidence = [dict(r) for r in cur.fetchall()]

            tracks = [e["track_id"] for e in events if e.get("track_id") is not None]
            vehicles = []
            if tracks:
                cur.execute("""
                    SELECT vehicle_id, track_id, vehicle_type,
                           plate_number, ocr_confidence
                    FROM vehicles
                    WHERE track_id = ANY(%s)
                """, (tracks,))
                vehicles = [dict(r) for r in cur.fetchall()]

            by_event = {}
            for e in events:
                e["evidence"] = [x for x in evidence if x["event_id"] == e["event_id"]]
                e["vehicles"] = [
                    x for x in vehicles
                    if e.get("track_id") is not None and x["track_id"] == e["track_id"]
                ]
                by_event[e["event_id"]] = e

            return [by_event[eid] for eid in event_ids if eid in by_event]

def fetch_events_by_ids(event_ids):
    return fetch_event_bundles(event_ids)
