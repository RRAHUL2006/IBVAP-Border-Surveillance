import logging
import os
from collections import Counter
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# ============================================================
# LOGGING
# ============================================================
#
# Without this, Python's root logger defaults to WARNING, which
# would silently swallow every logger.info(...) call in this
# codebase - including the [AI EVENT] / [EVENT PIPELINE] /
# [DB EVENT] / [DB ERROR] diagnostic logs added to
# api/routers/processing.py, modes/mode1_tracking.py, and
# backend/event_store.py. Configure logging as early as possible
# (module import time) so those lines are actually visible in the
# console / uvicorn logs.
#
# Override with the IBVAP_LOG_LEVEL env var if you ever want less
# noise (e.g. IBVAP_LOG_LEVEL=WARNING).
# ============================================================

logging.basicConfig(
    level=os.environ.get("IBVAP_LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    force=True,
)

from backend.rag.embeddings import embed_text
from backend.rag.retriever import search_event_documents
from backend.database import fetch_event_bundles, connection
from backend.rag.ollama_client import generate_grounded_answer

from fastapi.middleware.cors import CORSMiddleware

from api.routers import processing
from api.routers.processing import job_manager


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Ensure all active processing jobs are stopped cleanly on server shutdown."""
    yield
    job_manager.stop_all()


app = FastAPI(
    title="IBVAP Investigation API",
    version="2.2.0",
    lifespan=lifespan,
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(processing.router)


# Serve evidence snapshots
evidence_dir = Path("evidence")
evidence_dir.mkdir(exist_ok=True)

app.mount(
    "/evidence",
    StaticFiles(directory=str(evidence_dir)),
    name="evidence",
)


class InvestigationRequest(BaseModel):
    question: str = Field(min_length=1)
    limit: int = Field(default=8, ge=1, le=30)


def _clean_report_metadata(events):
    """
    Create deterministic investigation metadata directly from
    authoritative PostgreSQL event records.

    IMPORTANT:
    This function is the source of truth for the numbers shown
    in the investigation response.
    """

    if not events:
        return None

    timestamps = [
        e.get("timestamp")
        for e in events
        if e.get("timestamp")
    ]

    timestamps = sorted(timestamps)

    tracks = sorted(
        {
            str(e["track_id"])
            for e in events
            if e.get("track_id") is not None
        }
    )

    event_types = sorted(
        {
            str(e["event_type"])
            for e in events
            if e.get("event_type")
        }
    )

    cameras = sorted(
        {
            str(e["camera_id"])
            for e in events
            if e.get("camera_id")
        }
    )

    object_types = Counter(
        str(e["object_type"])
        for e in events
        if e.get("object_type")
    )

    evidence_count = sum(
        len(e.get("evidence") or [])
        for e in events
    )

    plate_numbers = []
    ocr_confidences = []

    for e in events:

        for vehicle in e.get("vehicles") or []:

            if vehicle.get("plate_number"):
                plate_numbers.append(
                    str(vehicle["plate_number"])
                )

            if vehicle.get("ocr_confidence") is not None:
                try:
                    ocr_confidences.append(
                        float(vehicle["ocr_confidence"])
                    )
                except (TypeError, ValueError):
                    pass

    return {
        "camera": (
            cameras[0]
            if len(cameras) == 1
            else ", ".join(cameras) or "Unknown"
        ),

        "count": len(events),

        "first_detection": (
            timestamps[0]
            if timestamps
            else "Not available"
        ),

        "last_detection": (
            timestamps[-1]
            if timestamps
            else "Not available"
        ),

        "tracks": tracks,

        "event_types": event_types,

        "object_types": dict(object_types),

        "evidence_count": evidence_count,

        "plates": sorted(set(plate_numbers)),

        "ocr_confidence": (
            round(
                sum(ocr_confidences)
                / len(ocr_confidences),
                4,
            )
            if ocr_confidences
            else None
        ),
    }


def build_clean_investigation_report(
    events,
    narrative=None,
):
    """
    Build the final investigation report.

    ALL structured values come from PostgreSQL.

    The LLM contributes ONLY the narrative.
    """

    if not events:
        return "Insufficient evidence in the database."

    meta = _clean_report_metadata(events)

    lines = []

    # Camera
    lines.append(
        f"CAMERA: {meta['camera']}"
    )

    lines.append("")

    # Investigation summary
    lines.append("INVESTIGATION SUMMARY")

    if narrative:
        lines.append(narrative.strip())
    else:
        lines.append(
            "Database evidence was retrieved successfully."
        )

    # Exact detections
    lines.append("")

    object_parts = []

    for name, count in meta["object_types"].items():

        suffix = "detection" if count == 1 else "detections"

        object_parts.append(
            f"{count} {name} {suffix}"
        )

    if object_parts:

        lines.append(
            "DETECTIONS: "
            + ", ".join(object_parts)
        )

    else:

        event_word = (
            "event"
            if meta["count"] == 1
            else "events"
        )

        lines.append(
            f"DETECTIONS: "
            f"{meta['count']} investigation {event_word}"
        )

    # First detection
    lines.append("")

    lines.append(
        "FIRST DETECTION: "
        + str(meta["first_detection"])
    )

    # Last detection
    lines.append("")

    lines.append(
        "LAST DETECTION: "
        + str(meta["last_detection"])
    )

    # Tracks
    lines.append("")

    lines.append(
        "DETECTED TRACKS: "
        + (
            ", ".join(meta["tracks"])
            if meta["tracks"]
            else "Not available"
        )
    )

    # Event types
    lines.append("")

    lines.append(
        "EVENT TYPES: "
        + (
            ", ".join(meta["event_types"])
            if meta["event_types"]
            else "Not available"
        )
    )

    # Evidence
    lines.append("")

    snapshot_word = (
        "snapshot"
        if meta["evidence_count"] == 1
        else "snapshots"
    )

    lines.append(
        f"EVIDENCE: "
        f"{meta['evidence_count']} "
        f"{snapshot_word} available"
    )

    # Plates
    if meta["plates"]:

        lines.append("")

        lines.append(
            "PLATE: "
            + ", ".join(meta["plates"])
        )

        if meta["ocr_confidence"] is not None:

            lines.append(
                "OCR CONFIDENCE: "
                f"{meta['ocr_confidence']:.2f}"
            )

    # Restricted zone / security events
    security_events = {
        e.get("event_type")
        for e in events
        if e.get("event_type")
        in {
            "INTRUSION",
            "LOITERING",
            "intrusion",
            "loitering",
        }
    }

    if security_events:

        lines.append("")

        lines.append(
            "RESTRICTED ZONE: User-defined ROI"
        )

        lines.append(
            "SECURITY EVENT: "
            + ", ".join(
                sorted(
                    str(x)
                    for x in security_events
                )
            )
        )

    # Database
    lines.append("")

    lines.append(
        "DATABASE: PostgreSQL + pgvector"
    )

    # AI
    lines.append("")

    lines.append(
        "AI REASONING: Ollama llama3.1:8b"
    )

    return "\n".join(lines)


@app.get("/api/health")
def health():

    db = "ok"

    try:

        with connection():
            pass

    except Exception as exc:

        db = f"error: {exc}"

    # Ollama health check
    ollama_status = "ok"

    try:

        import urllib.request

        ollama_url = (
            "http://127.0.0.1:11434"
        )

        request = urllib.request.urlopen(
            f"{ollama_url}/api/tags",
            timeout=2,
        )

        request.close()

    except Exception:

        ollama_status = "unavailable"

    return {
        "status": "ok",
        "service": "ibvap-investigation-api",
        "database": db,
        "ollama": ollama_status,
    }


@app.post("/api/investigate")
def investigate(
    request: InvestigationRequest,
):
    """
    Complete investigation pipeline:

        Question
            â†“
        Embedding
            â†“
        pgvector retrieval
            â†“
        PostgreSQL authoritative events
            â†“
        Deterministic summary
            â†“
        Ollama narrative
            â†“
        Final report
    """

    question = request.question.strip()

    try:

        # -------------------------------------------------
        # 1. Embed the question
        # -------------------------------------------------

        embedding = embed_text(question)

        # -------------------------------------------------
        # 2. Semantic retrieval
        # -------------------------------------------------

        hits = search_event_documents(
            embedding,
            request.limit,
        )

        # -------------------------------------------------
        # 3. Extract event IDs
        # -------------------------------------------------

        event_ids = list(
            dict.fromkeys(
                h["event_id"]
                for h in hits
                if h.get("event_id")
            )
        )

        # -------------------------------------------------
        # 4. Fetch authoritative PostgreSQL events
        # -------------------------------------------------

        events = fetch_event_bundles(event_ids)

        if not events:

            return {
                "answer": (
                    "Insufficient evidence "
                    "in the database."
                ),

                "report": (
                    "Insufficient evidence "
                    "in the database."
                ),

                "event_ids": [],

                "events": [],

                "retrieved_documents": hits,

                "summary": None,
            }

        # -------------------------------------------------
        # 5. BUILD AUTHORITATIVE SUMMARY FIRST
        # -------------------------------------------------

        authoritative_summary = (
            _clean_report_metadata(events)
        )

        # -------------------------------------------------
        # 6. Give the LLM the summary + events
        #
        #    The LLM is NOT allowed to calculate
        #    structured values.
        # -------------------------------------------------

        llm_evidence = {
            "authoritative_summary": (
                authoritative_summary
            ),
            "events": events,
        }

        narrative = generate_grounded_answer(
            question,
            llm_evidence,
        )

        # -------------------------------------------------
        # 7. Build final answer from PostgreSQL summary
        #    + LLM narrative
        # -------------------------------------------------

        final_answer = (
            build_clean_investigation_report(
                events,
                narrative=narrative,
            )
        )

        # -------------------------------------------------
        # 8. Return complete response
        # -------------------------------------------------

        return {
            "answer": final_answer,

            "report": final_answer,

            "summary": authoritative_summary,

            "event_ids": event_ids,

            "events": events,

            "retrieved_documents": hits,
        }

    except Exception as exc:

        raise HTTPException(
            status_code=500,
            detail=str(exc),
        )


@app.get("/api/events")
def recent_events(
    limit: int = 50,
):

    with connection() as conn:

        from psycopg2.extras import (
            RealDictCursor
        )

        with conn.cursor(
            cursor_factory=RealDictCursor
        ) as cur:

            cur.execute(
                """
                SELECT
                    event_id,
                    camera_id,
                    mode,
                    timestamp,
                    event_type,
                    object_type,
                    track_id,
                    confidence
                FROM events
                ORDER BY timestamp DESC
                LIMIT %s
                """,
                (
                    min(
                        max(limit, 1), 1000,
                    ),
                ),
            )

            return [
                dict(x)
                for x in cur.fetchall()
            ]


@app.get("/api/events/{event_id}")
def event(event_id: str):

    rows = fetch_event_bundles(
        [event_id]
    )

    if not rows:

        raise HTTPException(
            status_code=404,
            detail="Event not found",
        )

    return rows[0]


@app.get("/api/cameras")
def get_cameras():

    with connection() as conn:

        from psycopg2.extras import (
            RealDictCursor
        )

        with conn.cursor(
            cursor_factory=RealDictCursor
        ) as cur:

            cur.execute(
                """
                SELECT
                    camera_id,
                    zone,
                    status
                FROM cameras
                """
            )

            return [
                dict(x)
                for x in cur.fetchall()
            ]
