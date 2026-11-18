import logging
import os
import uuid
import json
from contextlib import contextmanager
from datetime import datetime

import psycopg2
from psycopg2.extras import RealDictCursor

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass


logger = logging.getLogger(__name__)


# ============================================================
# POSTGRESQL CONNECTION
# ============================================================
#
# ROOT-CAUSE FIX (event pipeline going silent):
#
# Every function in this file used to do:
#
#     with get_connection() as conn:
#         ...
#
# psycopg2 connections used as a context manager only manage the
# TRANSACTION (COMMIT on success / ROLLBACK on exception) - they do
# NOT close the underlying socket. The connection was only ever
# closed indirectly, whenever Python's garbage collector happened
# to reclaim the local `conn` variable. Under sustained load (a
# processing job calling save_event_bundle() many times a minute,
# for hours), this is unsafe: any exception path, reference cycle
# from an exception traceback, or GC delay could leave the
# connection open. `backend/database.py` (used by the read path,
# /api/events) already did this correctly with `finally:
# conn.close()`; this file did not, which made the WRITE path the
# fragile half of the pipeline while the READ path kept working -
# exactly the "DB is fine, API works, but no new rows" symptom.
#
# Fix: a single context manager that guarantees COMMIT/ROLLBACK
# *and* CLOSE, used everywhere in this file.
# ============================================================

def _dsn():
    database_url = os.getenv("IBVAP_DATABASE_URL")

    if database_url:
        return database_url

    return (
        f"dbname={os.getenv('POSTGRES_DB', 'ibvap')} "
        f"user={os.getenv('POSTGRES_USER', 'postgres')} "
        f"password={os.getenv('POSTGRES_PASSWORD', '')} "
        f"host={os.getenv('POSTGRES_HOST', '127.0.0.1')} "
        f"port={os.getenv('POSTGRES_PORT', '5432')}"
    )


def get_connection():
    """
    Raw PostgreSQL connection (SQLite is NOT used anywhere in this
    file). Kept for backward compatibility with any external caller
    that imports this function directly, but internally every
    function below uses the `connection()` context manager instead,
    which is guaranteed to close the socket.
    """

    return psycopg2.connect(_dsn())


@contextmanager
def connection():
    """
    Open a PostgreSQL connection, commit on success, rollback on
    error, and ALWAYS close the connection afterwards. This is the
    connection helper every function in this file should use.
    """

    conn = psycopg2.connect(_dsn())

    try:
        yield conn
        conn.commit()

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# ============================================================
# EVENT ID
# ============================================================

def _event_id(camera_id):
    now = datetime.now().strftime("%Y%m%d%H%M%S%f")

    return (
        f"EVT-{camera_id}-{now}-"
        f"{uuid.uuid4().hex[:6]}"
    )


# ============================================================
# NORMALIZE OBJECT TYPE
# ============================================================

def _resolve_object_type(
    mode,
    event,
    specifications
):
    """
    Resolve a valid object_type for every IBVAP mode.

    Mode 1:
        Person / vehicle detection.

    Mode 2:
        Face recognition.

    Mode 3:
        ANPR / license plate.

    Mode 4:
        Intrusion / security.
    """

    specifications = specifications or {}

    # --------------------------------------------------------
    # Explicit object type
    # --------------------------------------------------------

    explicit_object_type = (
        specifications.get("object_type")
        or specifications.get("vehicle_type")
        or specifications.get("class_name")
    )

    if explicit_object_type:
        return str(
            explicit_object_type
        ).strip().lower()

    # --------------------------------------------------------
    # Normalize mode/event
    # --------------------------------------------------------

    mode_text = str(
        mode or ""
    ).strip().lower()

    event_text = str(
        event or ""
    ).strip().lower()

    # --------------------------------------------------------
    # MODE 2
    # --------------------------------------------------------

    if (
        mode_text in {
            "mode 2",
            "mode2",
            "face recognition",
            "face_recognition",
            "face-recognition",
            "facerecognition",
        }
        or "face" in mode_text
        or "recogn" in mode_text
    ):
        return "face"

    # --------------------------------------------------------
    # MODE 3
    # --------------------------------------------------------

    if (
        mode_text in {
            "mode 3",
            "mode3",
            "anpr",
            "plate",
            "plate + ocr",
            "plate_ocr",
            "license plate",
            "license_plate",
        }
        or "anpr" in mode_text
        or "plate" in mode_text
    ):
        return "license_plate"

    # --------------------------------------------------------
    # MODE 4
    # --------------------------------------------------------

    if (
        mode_text in {
            "mode 4",
            "mode4",
            "intrusion",
            "intrusion security",
            "intrusion_security",
            "security",
        }
        or "intrusion" in mode_text
        or "security" in mode_text
    ):
        return "person"

    # --------------------------------------------------------
    # EVENT FALLBACKS
    # --------------------------------------------------------

    if (
        "face" in event_text
        or "recogn" in event_text
    ):
        return "face"

    if (
        "plate" in event_text
        or "anpr" in event_text
        or "license" in event_text
    ):
        return "license_plate"

    if (
        "intrusion" in event_text
        or "person" in event_text
    ):
        return "person"

    return "unknown"


# ============================================================
# RAG DOCUMENT TEXT
# ============================================================

def _document_text(
    camera_id,
    mode,
    timestamp,
    event_type,
    object_type,
    track_id,
    confidence,
    zone,
    specifications,
    evidence_path
):
    parts = [
        f"Camera {camera_id}.",
        f"Zone: {zone or 'unknown'}.",
        f"Mode: {mode}.",
        f"Time: {timestamp}.",
        f"Event: {event_type}.",
        f"Object type: {object_type}.",
    ]

    if track_id is not None:
        parts.append(
            f"Track ID: {track_id}."
        )

    if confidence is not None:
        parts.append(
            "Detection/recognition confidence: "
            f"{confidence}."
        )

    if specifications:
        parts.append(
            "Specifications: "
            + json.dumps(
                specifications,
                default=str
            )
            + "."
        )

    if evidence_path:
        parts.append(
            f"Evidence snapshot: {evidence_path}."
        )

    return " ".join(parts)


# ============================================================
# OLLAMA EMBEDDING
# ============================================================

try:
    from backend.rag.embeddings import embed_text
except Exception as exc:
    print(
        f"[RAG] Could not import Ollama embeddings: {exc}"
    )
    embed_text = None


# ============================================================
# DATABASE INITIALIZATION
# ============================================================

def init_database():
    """
    Verify PostgreSQL connectivity.

    This function DOES NOT create a SQLite database.

    PostgreSQL schema should be created by:

        database/setup_database.py
    """

    try:
        with connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT current_database(), "
                    "current_user;"
                )

                database_name, database_user = (
                    cur.fetchone()
                )

                print(
                    "[DB-POSTGRES] Connected successfully"
                )

                print(
                    f"[DB-POSTGRES] Database: "
                    f"{database_name}"
                )

                print(
                    f"[DB-POSTGRES] User: "
                    f"{database_user}"
                )

    except Exception as exc:
        logger.error(
            "[DB ERROR] PostgreSQL connection failed: %s",
            exc,
        )


# ============================================================
# SAVE EVENT BUNDLE
# ============================================================

def save_event_bundle(
    cam_no,
    mode,
    event,
    specifications=None,
    snapshot_path=None,
    event_time=None
):
    """
    Save the complete IBVAP event bundle into PostgreSQL.

    PostgreSQL tables used:

        cameras
        events
        detections
        vehicles
        evidence
        event_documents

    Ollama is used to generate the embedding for
    event_documents.embedding.
    """

    event_time = event_time or datetime.now()

    specifications = (
        specifications or {}
    )

    event_id = _event_id(cam_no)

    object_type = _resolve_object_type(
        mode,
        event,
        specifications
    )

    # --------------------------------------------------------
    # Extract information
    # --------------------------------------------------------

    track_id = specifications.get(
        "track_id"
    )

    confidence = specifications.get(
        "confidence"
    )

    bbox = (
        specifications.get("bbox")
        or specifications.get("bounding_box")
    )

    plate = (
        specifications.get("plate_number")
        or specifications.get("plate")
        or specifications.get("plate_text")
    )

    ocr_conf = specifications.get(
        "ocr_confidence"
    )

    zone = (
        specifications.get("zone")
        or os.getenv(
            "IBVAP_DEFAULT_ZONE",
            "UNKNOWN"
        )
    )

    description = specifications.get(
        "description",
        f"{event} detected by "
        f"{mode} on {cam_no}"
    )

    # --------------------------------------------------------
    # Create RAG document
    # --------------------------------------------------------

    content = _document_text(
        cam_no,
        mode,
        event_time,
        event,
        object_type,
        track_id,
        confidence,
        zone,
        specifications,
        snapshot_path
    )

    # --------------------------------------------------------
    # Ollama embedding
    # --------------------------------------------------------

    embedding = None

    if embed_text is not None:

        try:

            embedding = embed_text(
                content
            )

            if embedding is not None:

                logger.info(
                    "[RAG] Ollama embedding generated "
                    "(%d dims) for event %s",
                    len(embedding),
                    event_id,
                )

        except Exception as exc:

            # Ollama being unavailable or slow must NEVER block
            # the event from being saved to PostgreSQL.
            logger.warning(
                "[RAG] Ollama embedding skipped for %s: %s",
                event_id,
                exc,
            )

            embedding = None

    # --------------------------------------------------------
    # PostgreSQL vector literal
    # --------------------------------------------------------

    embedding_value = None

    if embedding is not None:

        embedding_value = (
            "["
            + ",".join(
                str(float(v))
                for v in embedding
            )
            + "]"
        )

    timestamp = event_time

    # ========================================================
    # POSTGRESQL TRANSACTION
    # ========================================================

    with connection() as conn:

        with conn.cursor() as cur:

            # ------------------------------------------------
            # CAMERA
            # ------------------------------------------------

            cur.execute(
                """
                INSERT INTO cameras(
                    camera_id,
                    zone,
                    status,
                    updated_at
                )
                VALUES(
                    %s,
                    %s,
                    %s,
                    %s
                )
                ON CONFLICT(camera_id)
                DO UPDATE SET
                    zone = EXCLUDED.zone,
                    status = EXCLUDED.status,
                    updated_at = EXCLUDED.updated_at
                """,
                (
                    str(cam_no),
                    str(zone),
                    "ONLINE",
                    timestamp
                )
            )

            # ------------------------------------------------
            # EVENT
            # ------------------------------------------------

            cur.execute(
                """
                INSERT INTO events(
                    event_id,
                    camera_id,
                    mode,
                    timestamp,
                    event_type,
                    object_type,
                    track_id,
                    confidence
                )
                VALUES(
                    %s,
                    %s,
                    %s,
                    %s,
                    %s,
                    %s,
                    %s,
                    %s
                )
                """,
                (
                    event_id,
                    str(cam_no),
                    str(mode),
                    timestamp,
                    str(event),
                    str(object_type),
                    track_id,
                    confidence
                )
            )

            # ------------------------------------------------
            # DETECTION
            # ------------------------------------------------

            if bbox is not None:

                cur.execute(
                    """
                    INSERT INTO detections(
                        camera_id,
                        timestamp,
                        object_type,
                        track_id,
                        confidence,
                        bbox,
                        event_id
                    )
                    VALUES(
                        %s,
                        %s,
                        %s,
                        %s,
                        %s,
                        %s,
                        %s
                    )
                    """,
                    (
                        str(cam_no),
                        timestamp,
                        str(object_type),
                        track_id,
                        confidence,
                        json.dumps(
                            bbox,
                            default=str
                        ),
                        event_id
                    )
                )

            # ------------------------------------------------
            # VEHICLE
            # ------------------------------------------------

            vehicle_types = {
                "car",
                "truck",
                "bus",
                "motorcycle",
                "motorbike",
                "bicycle"
            }

            if (
                object_type in vehicle_types
                or plate
            ):

                vehicle_type = (
                    specifications.get(
                        "vehicle_type"
                    )
                    or (
                        object_type
                        if object_type
                        in vehicle_types
                        else None
                    )
                )

                cur.execute(
                    """
                    INSERT INTO vehicles(
                        track_id,
                        vehicle_type,
                        plate_number,
                        ocr_confidence,
                        event_id
                    )
                    VALUES(
                        %s,
                        %s,
                        %s,
                        %s,
                        %s
                    )
                    """,
                    (
                        track_id,
                        vehicle_type,
                        plate,
                        ocr_conf,
                        event_id
                    )
                )

            # ------------------------------------------------
            # EVIDENCE
            # ------------------------------------------------

            if snapshot_path:

                cur.execute(
                    """
                    INSERT INTO evidence(
                        event_id,
                        snapshot_path
                    )
                    VALUES(
                        %s,
                        %s
                    )
                    """,
                    (
                        event_id,
                        str(snapshot_path)
                    )
                )

            # ------------------------------------------------
            # EVENT DOCUMENT + PGVECTOR
            # ------------------------------------------------

            specifications_json = json.dumps(
                specifications,
                default=str
            )

            if embedding_value is not None:

                cur.execute(
                    """
                    INSERT INTO event_documents(
                        event_id,
                        content,
                        embedding,
                        zone,
                        description,
                        specifications
                    )
                    VALUES(
                        %s,
                        %s,
                        %s::vector,
                        %s,
                        %s,
                        %s
                    )
                    ON CONFLICT(event_id)
                    DO UPDATE SET
                        content =
                            EXCLUDED.content,
                        embedding =
                            EXCLUDED.embedding,
                        zone =
                            EXCLUDED.zone,
                        description =
                            EXCLUDED.description,
                        specifications =
                            EXCLUDED.specifications
                    """,
                    (
                        event_id,
                        content,
                        embedding_value,
                        str(zone),
                        str(description),
                        specifications_json
                    )
                )

            else:

                cur.execute(
                    """
                    INSERT INTO event_documents(
                        event_id,
                        content,
                        zone,
                        description,
                        specifications
                    )
                    VALUES(
                        %s,
                        %s,
                        %s,
                        %s,
                        %s
                    )
                    ON CONFLICT(event_id)
                    DO UPDATE SET
                        content =
                            EXCLUDED.content,
                        zone =
                            EXCLUDED.zone,
                        description =
                            EXCLUDED.description,
                        specifications =
                            EXCLUDED.specifications
                    """,
                    (
                        event_id,
                        content,
                        str(zone),
                        str(description),
                        specifications_json
                    )
                )

    logger.info(
        "[DB EVENT] Saved event_id = %s | mode=%s | event=%s | "
        "object_type=%s | camera=%s",
        event_id,
        mode,
        event,
        object_type,
        cam_no,
    )

    return event_id


# ============================================================
# GET RECENT EVENTS
# ============================================================

def get_recent_events(limit=100):

    limit = max(
        1,
        int(limit)
    )

    with connection() as conn:

        with conn.cursor(
            cursor_factory=RealDictCursor
        ) as cur:

            cur.execute(
                """
                SELECT
                    *
                FROM events
                ORDER BY timestamp DESC
                LIMIT %s
                """,
                (limit,)
            )

            rows = cur.fetchall()

    return [
        dict(row)
        for row in rows
    ]


# ============================================================
# SEARCH EVENTS
# ============================================================

def search_events(
    text,
    limit=100
):

    text = str(
        text or ""
    ).strip()

    limit = max(
        1,
        int(limit)
    )

    if not text:
        return get_recent_events(
            limit
        )

    pattern = f"%{text}%"

    with connection() as conn:

        with conn.cursor(
            cursor_factory=RealDictCursor
        ) as cur:

            cur.execute(
                """
                SELECT
                    *
                FROM events
                WHERE
                    event_type ILIKE %s
                    OR object_type ILIKE %s
                    OR camera_id ILIKE %s
                    OR mode ILIKE %s
                ORDER BY timestamp DESC
                LIMIT %s
                """,
                (
                    pattern,
                    pattern,
                    pattern,
                    pattern,
                    limit
                )
            )

            rows = cur.fetchall()

    return [
        dict(row)
        for row in rows
    ]


# ============================================================
# STARTUP CHECK
# ============================================================

if __name__ == "__main__":

    print(
        "========================================"
    )

    print(
        "IBVAP POSTGRESQL EVENT STORE"
    )

    print(
        "========================================"
    )

    print(
        "Database: PostgreSQL"
    )

    print(
        "SQLite: DISABLED"
    )

    try:

        init_database()

        events = get_recent_events(
            10
        )

        print(
            "Recent events:",
            len(events)
        )

    except Exception as exc:

        print(
            "PostgreSQL error:"
        )

        print(exc)