import base64
import cv2
import json
import logging
import os
import shutil
import subprocess
import threading
import queue
import time
import uuid

from pathlib import Path
from typing import Dict, Optional, Any
from datetime import datetime

from fastapi import (
    APIRouter,
    HTTPException,
    BackgroundTasks,
    Request,
    UploadFile,
    File,
    Form,
)

from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from pydantic import BaseModel

from common.evidence import EvidenceManager
from backend.event_store import save_event_bundle

from modes.mode1_tracking import Mode1Processor
from modes.mode2_face import Mode2FaceProcessor
from modes.mode3_anpr import Mode3ANPRProcessor
from modes.mode4_security import Mode4SecurityProcessor


# ============================================================
# LOGGING
# ============================================================

logger = logging.getLogger(__name__)


# ============================================================
# ROUTER
# ============================================================

router = APIRouter(
    prefix="/api/processing",
    tags=["processing"],
)


# ============================================================
# UPLOAD CONFIGURATION
# ============================================================

UPLOAD_DIR = Path("uploads")

UPLOAD_DIR.mkdir(
    parents=True,
    exist_ok=True,
)

ALLOWED_VIDEO_EXTENSIONS = {
    ".mp4",
    ".avi",
    ".mov",
    ".mkv",
    ".webm",
}


# ============================================================
# VLC RTSP CONFIGURATION
# ============================================================

# VLC is used only for RTSP sources because the camera requires
# authentication and OpenCV/FFmpeg may return 401 Unauthorized.
#
# The browser/UI does NOT connect to the RTSP camera directly.
# VLC authenticates with the camera and exposes a local MJPEG
# stream which OpenCV can consume.

VLC_PATH = os.environ.get(
    "IBVAP_VLC_PATH",
    r"D:\Downloads\VLC\vlc.exe",
)

RTSP_USERNAME = os.environ.get(
    "IBVAP_RTSP_USERNAME",
    "admin",
)

RTSP_PASSWORD = os.environ.get(
    "IBVAP_RTSP_PASSWORD",
    "",
)

VLC_NETWORK_CACHING = int(
    os.environ.get(
        "IBVAP_VLC_NETWORK_CACHING",
        "300",
    )
)

VLC_START_TIMEOUT = float(
    os.environ.get(
        "IBVAP_VLC_START_TIMEOUT",
        "15",
    )
)


def _find_vlc() -> Optional[str]:
    """
    Find VLC executable.

    Priority:
        1. IBVAP_VLC_PATH
        2. Configured default path
        3. VLC available in PATH
        4. Common Windows installation paths
    """

    candidates = [
        VLC_PATH,
        shutil.which("vlc"),
        r"C:\Program Files\VideoLAN\VLC\vlc.exe",
        r"C:\Program Files (x86)\VideoLAN\VLC\vlc.exe",
        r"D:\Downloads\VLC\vlc.exe",
    ]

    seen = set()

    for candidate in candidates:

        if not candidate:
            continue

        candidate = os.path.expandvars(
            os.path.expanduser(candidate)
        )

        if candidate in seen:
            continue

        seen.add(candidate)

        if os.path.isfile(candidate):
            return candidate

    return None


def _is_rtsp_source(source: str) -> bool:
    """Return True when source is an RTSP URL."""

    return (
        isinstance(source, str)
        and source.strip().lower().startswith("rtsp://")
    )


def _build_authenticated_rtsp_url(
    source: str,
) -> str:
    """
    Add the configured RTSP credentials to the URL.

    The camera uses:
        username = admin
        password = blank

    If credentials are already present in the source URL,
    the original URL is preserved.
    """

    source = source.strip()

    # Already has user information.
    remainder = source[len("rtsp://"):]

    authority = remainder.split("/", 1)[0]

    if "@" in authority:
        return source

    from urllib.parse import quote

    username = quote(
        RTSP_USERNAME,
        safe="",
    )

    password = quote(
        RTSP_PASSWORD,
        safe="",
    )

    return (
        f"rtsp://{username}:{password}@"
        f"{remainder}"
    )


def _start_vlc_rtsp(
    source: str,
    port: int = 8080,
    stream_name: str = "stream",
):
    """
    Start VLC as an RTSP -> local MJPEG bridge.

    Returns:
        (vlc_process, local_stream_url)

    VLC command:

        RTSP camera
             ↓
        VLC authentication
             ↓
        HTTP MJPEG
             ↓
        OpenCV
    """

    vlc_exe = _find_vlc()

    if not vlc_exe:
        raise RuntimeError(
            "VLC was not found. "
            "Install VLC or set IBVAP_VLC_PATH. "
            f"Expected path: {VLC_PATH}"
        )

    authenticated_url = (
        _build_authenticated_rtsp_url(source)
    )

    local_stream_url = (
        f"http://127.0.0.1:{port}/{stream_name}"
    )

    sout = (
        "#transcode{"
        "vcodec=MJPG,"
        "acodec=none"
        "}:http{"
        f"mux=mpjpeg,dst=:{port}/{stream_name}"
        "}"
    )

    command = [
        vlc_exe,
        "-I",
        "dummy",
        "--no-video-title-show",
        "--rtsp-tcp",
        f"--network-caching={VLC_NETWORK_CACHING}",
        authenticated_url,
        "--sout",
        sout,
        "--sout-keep",
    ]

    logger.info(
        "Starting VLC RTSP bridge"
    )

    logger.info(
        "VLC executable: %s",
        vlc_exe,
    )

    # Do not print the password into the log.
    safe_url = (
        source
        if RTSP_PASSWORD == ""
        else source
    )

    logger.info(
        "RTSP source: %s",
        safe_url,
    )

    logger.info(
        "Local VLC stream: %s",
        local_stream_url,
    )

    creationflags = 0

    if os.name == "nt":
        creationflags = (
            getattr(
                subprocess,
                "CREATE_NO_WINDOW",
                0,
            )
        )

    try:

        process = subprocess.Popen(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            creationflags=creationflags,
        )

    except Exception as exc:

        raise RuntimeError(
            f"Failed to start VLC: {exc}"
        ) from exc

    logger.info(
        "VLC process started: PID=%s",
        process.pid,
    )

    return (
        process,
        local_stream_url,
    )


def _stop_vlc(
    vlc_process,
):
    """Safely terminate a VLC process."""

    if vlc_process is None:
        return

    try:

        if vlc_process.poll() is None:

            logger.info(
                "Stopping VLC process PID=%s",
                vlc_process.pid,
            )

            vlc_process.terminate()

            try:

                vlc_process.wait(
                    timeout=3
                )

            except subprocess.TimeoutExpired:

                logger.warning(
                    "VLC did not terminate normally; killing it."
                )

                vlc_process.kill()

                try:
                    vlc_process.wait(
                        timeout=2
                    )
                except Exception:
                    pass

    except Exception as exc:

        logger.warning(
            "VLC cleanup failed: %s",
            exc,
        )


def _open_source(
    source: str,
    vlc_port: int = 8080,
):
    """
    Open a processing source.

    RTSP:
        VLC -> local MJPEG -> OpenCV

    Everything else:
        OpenCV directly.

    Returns:
        (cap, vlc_process)
    """

    vlc_process = None

    if _is_rtsp_source(source):

        vlc_process, local_url = (
            _start_vlc_rtsp(
                source,
                port=vlc_port,
                stream_name="stream",
            )
        )

        cap = None

        # Give VLC time to authenticate with the camera
        # and create the local HTTP endpoint.
        deadline = (
            time.time()
            + VLC_START_TIMEOUT
        )

        while time.time() < deadline:

            if vlc_process.poll() is not None:

                _stop_vlc(
                    vlc_process
                )

                raise RuntimeError(
                    "VLC exited while opening "
                    "the RTSP camera. "
                    "Check the RTSP URL and "
                    "camera credentials."
                )

            candidate = (
                cv2.VideoCapture(
                    local_url
                )
            )

            if candidate.isOpened():

                # Wait for an actual frame.
                for _ in range(20):

                    ok, frame = (
                        candidate.read()
                    )

                    if (
                        ok
                        and frame is not None
                        and frame.size > 0
                    ):

                        logger.info(
                            "VLC RTSP stream connected: "
                            "%sx%s",
                            frame.shape[1],
                            frame.shape[0],
                        )

                        # The successful frame is consumed
                        # here. The next read starts the
                        # normal processing loop.
                        return (
                            candidate,
                            vlc_process,
                        )

                    time.sleep(0.05)

                candidate.release()

            time.sleep(0.25)

        _stop_vlc(
            vlc_process
        )

        raise RuntimeError(
            "VLC started but the RTSP stream "
            "did not become available within "
            f"{VLC_START_TIMEOUT:.1f} seconds."
        )

    cap = cv2.VideoCapture(
        source
    )

    if not cap.isOpened():

        try:
            cap.release()
        except Exception:
            pass

        raise RuntimeError(
            f"Could not open video source: {source}"
        )

    return (
        cap,
        None,
    )


# ============================================================
# JOB MANAGER
# ============================================================

class JobManager:
    """
    Manages active processing jobs.

    Only one processing job is allowed at a time.
    """

    def __init__(self):

        self.active_jobs: Dict[
            str,
            Dict[str, Any]
        ] = {}

        self._lock = threading.Lock()

    def start_job(
        self,
        job_id: str,
        job_info: Dict[str, Any],
    ):

        with self._lock:

            self.active_jobs[
                job_id
            ] = job_info

    def stop_job(
        self,
        job_id: str,
    ):

        with self._lock:

            if job_id in self.active_jobs:

                self.active_jobs[
                    job_id
                ][
                    "stop_event"
                ].set()

                self.active_jobs[
                    job_id
                ][
                    "status"
                ] = "STOPPING"

    def get_job(
        self,
        job_id: str,
    ) -> Optional[
        Dict[str, Any]
    ]:

        return self.active_jobs.get(
            job_id
        )

    def stop_all(self):

        """
        Stop all running jobs.

        Called during application shutdown.
        """

        with self._lock:

            for (
                job_id,
                job_info
            ) in self.active_jobs.items():

                if job_info[
                    "status"
                ] in (
                    "RUNNING",
                    "STARTING",
                ):

                    job_info[
                        "stop_event"
                    ].set()

                    job_info[
                        "status"
                    ] = "STOPPING"


# ============================================================
# GLOBAL MANAGERS
# ============================================================

job_manager = JobManager()

evidence_manager = EvidenceManager(
    "evidence"
)


# ============================================================
# REQUEST MODELS
# ============================================================

class StartProcessingRequest(
    BaseModel
):

    # --------------------------------------------------------
    # Existing fields
    # --------------------------------------------------------

    mode: str

    source: str

    camera_id: str = "CAM-01"

    zone_points: Optional[
        list
    ] = None

    # --------------------------------------------------------
    # MODE 1
    # Optional Suspicious Activity Detection
    #
    # False = normal Mode 1
    # True  = Mode 1 + suspicious activity
    #
    # IMPORTANT:
    # This does NOT create another pipeline.
    # It is passed into the same Mode1Processor.
    # --------------------------------------------------------

    suspicious_activity_enabled: bool = False


class PreviewProcessingRequest(
    BaseModel
):

    source: str


# ============================================================
# SOURCE RESOLUTION
# ============================================================

def _resolve_source(
    source: str
):

    """
    Resolve the logical source string
    into something cv2.VideoCapture can open.

    Returns:

        (
            cv2_source,
            upload_path_to_cleanup
        )
    """

    upload_path = None

    # --------------------------------------------------------
    # WEBCAM
    # --------------------------------------------------------

    if (
        source == "webcam"
        or source == "0"
    ):

        cv2_src = 0

    # --------------------------------------------------------
    # RTSP / HTTP STREAM
    # --------------------------------------------------------

    elif (
        source.startswith(
            "rtsp://"
        )
        or source.startswith(
            "http://"
        )
        or source.startswith(
            "https://"
        )
    ):

        cv2_src = source

    # --------------------------------------------------------
    # UPLOADED VIDEO
    # --------------------------------------------------------

    elif source.startswith(
        "upload:"
    ):

        filename = source[
            len("upload:"):
        ]

        file_path = (
            UPLOAD_DIR /
            filename
        )

        if not file_path.exists():

            raise FileNotFoundError(
                f"Uploaded file not found: "
                f"{filename}"
            )

        cv2_src = str(
            file_path
        )

        upload_path = file_path

    # --------------------------------------------------------
    # CAMERA INDEX
    # --------------------------------------------------------

    elif source.isdigit():

        cv2_src = int(
            source
        )

    # --------------------------------------------------------
    # FALLBACK FILE PATH
    # --------------------------------------------------------

    else:

        cv2_src = source

    return (
        cv2_src,
        upload_path
    )


# ============================================================
# MODE 4 ROI PREVIEW
# ============================================================

@router.post(
    "/preview"
)
def preview_processing_source(
    req: PreviewProcessingRequest,
):

    """
    Capture a single frame from the selected
    source.

    This endpoint exists specifically for
    MODE 4 ROI drawing.

    The browser receives the frame as Base64 JPEG.

    IMPORTANT:
    This endpoint does NOT modify the database.
    """

    cap = None

    vlc_process = None

    upload_path = None

    try:

        # ----------------------------------------------------
        # Resolve source
        # ----------------------------------------------------

        cv2_src, upload_path = (
            _resolve_source(
                req.source
            )
        )

        logger.info(
            f"Opening preview source: "
            f"{req.source}"
        )

        # ----------------------------------------------------
        # Open source
        # ----------------------------------------------------
        #
        # RTSP sources are opened through VLC so that
        # camera authentication is handled correctly.
        #

        if _is_rtsp_source(req.source):

            try:

                cap, vlc_process = _open_source(
                    req.source,
                    vlc_port=8090,
                )

            except Exception as exc:

                raise HTTPException(
                    status_code=400,
                    detail=str(exc),
                )

        else:

            cap = cv2.VideoCapture(
                cv2_src
            )

            if not cap.isOpened():

                raise HTTPException(
                    status_code=400,
                    detail=(
                        "Could not open video source: "
                        f"{req.source}"
                    ),
                )

        # ----------------------------------------------------
        # Read frame
        # ----------------------------------------------------

        frame = None

        for attempt in range(
            10
        ):

            ok, candidate = (
                cap.read()
            )

            if (
                ok
                and candidate is not None
                and candidate.size > 0
            ):

                frame = candidate

                break

            time.sleep(
                0.05
            )

        if frame is None:

            raise HTTPException(
                status_code=400,
                detail=(
                    "Unable to read a frame "
                    "from the selected source."
                ),
            )

        # ----------------------------------------------------
        # Encode JPEG
        # ----------------------------------------------------

        success, encoded = (
            cv2.imencode(
                ".jpg",
                frame,
                [
                    int(
                        cv2.IMWRITE_JPEG_QUALITY
                    ),
                    90,
                ],
            )
        )

        if not success:

            raise HTTPException(
                status_code=500,
                detail=(
                    "Unable to encode "
                    "preview frame."
                ),
            )

        # ----------------------------------------------------
        # Base64 encode
        # ----------------------------------------------------

        image_base64 = (
            base64.b64encode(
                encoded.tobytes()
            )
            .decode(
                "utf-8"
            )
        )

        logger.info(
            "Preview frame captured: "
            f"{frame.shape[1]}x{frame.shape[0]}"
        )

        return {
            "success": True,

            "width": int(
                frame.shape[1]
            ),

            "height": int(
                frame.shape[0]
            ),

            "image": image_base64,
        }

    except HTTPException:

        raise

    except Exception as exc:

        logger.exception(
            "Preview source failed"
        )

        raise HTTPException(
            status_code=500,
            detail=str(
                exc
            ),
        )

    finally:

        # ----------------------------------------------------
        # Release capture
        # ----------------------------------------------------

        if cap is not None:

            try:

                cap.release()

            except Exception:

                pass

        _stop_vlc(
            vlc_process
        )


# ============================================================
# PROCESSING WORKER
# ============================================================

def processing_worker(
    job_id: str,
    mode: str,
    source: str,
    camera_id: str,
    zone_points: Optional[list],
    suspicious_activity_enabled: bool,
    stop_event: threading.Event,
    frame_queue: queue.Queue,
):

    """
    Background worker.

    Pipeline:

        Video Source
             ↓
        AI Processor
             ↓
        Events
             ↓
        Evidence
             ↓
        Existing DB
             ↓
        JPEG Stream

    MODE 1:

        Video
          ↓
        YOLO
          ↓
        ByteTrack
          ↓
        Normal tracking
          +
        Optional suspicious activity
          ↓
        Same event pipeline
    """

    job_info = (
        job_manager.get_job(
            job_id
        )
    )

    if not job_info:

        logger.error(
            f"Job not found: {job_id}"
        )

        return

    processor = None

    cap = None

    vlc_process = None

    upload_path = None

    # ========================================================
    # LOAD AI PROCESSOR
    # ========================================================

    try:

        if mode == "MODE_1":

            logger.info(
                "Loading MODE 1 processor"
            )

            logger.info(
                "Suspicious Activity: "
                +
                (
                    "ENABLED"
                    if suspicious_activity_enabled
                    else "DISABLED"
                )
            )

            # ------------------------------------------------
            # IMPORTANT
            #
            # ONE Mode1Processor
            # ONE YOLO
            # ONE ByteTrack
            #
            # Suspicious activity uses the SAME detections.
            # ------------------------------------------------

            processor = Mode1Processor(
                model_path="yolo26m.pt",
                suspicious_activity_enabled=(
                    suspicious_activity_enabled
                ),
                heartbeat_interval=float(
                    os.environ.get(
                        "IBVAP_EVENT_HEARTBEAT_SECONDS",
                        "30",
                    )
                ),
            )

        elif mode == "MODE_2":

            processor = Mode2FaceProcessor()

        elif mode == "MODE_3":

            processor = Mode3ANPRProcessor(
                model_path=(
                    r"models\license_plate_best.pt"
                )
            )

        elif mode == "MODE_4":

            processor = Mode4SecurityProcessor(
                model_path="yolo26m.pt",
                zone_points=zone_points,
            )

        else:

            raise ValueError(
                f"Unsupported mode: {mode}"
            )

    except Exception as e:

        logger.exception(
            f"Failed to load processor "
            f"for {mode}"
        )

        job_info[
            "status"
        ] = "FAILED"

        job_info[
            "error"
        ] = str(e)

        return

    # ========================================================
    # RESOLVE VIDEO SOURCE
    # ========================================================

    try:

        cv2_src, upload_path = (
            _resolve_source(
                source
            )
        )

    except Exception as e:

        logger.exception(
            "Source resolution failed"
        )

        job_info[
            "status"
        ] = "FAILED"

        job_info[
            "error"
        ] = str(e)

        return

    # ========================================================
    # OPEN VIDEO SOURCE
    # ========================================================
    #
    # RTSP:
    #     Camera -> VLC -> local MJPEG -> OpenCV
    #
    # Files/webcams:
    #     OpenCV directly
    #

    try:

        if _is_rtsp_source(source):

            cap, vlc_process = (
                _open_source(
                    source,
                    vlc_port=8080,
                )
            )

            job_info[
                "vlc_process"
            ] = vlc_process

        else:

            cap = cv2.VideoCapture(
                cv2_src
            )

            if not cap.isOpened():

                raise RuntimeError(
                    "Could not open source: "
                    f"{source}"
                )

    except Exception as e:

        logger.exception(
            "Could not open video source"
        )

        job_info[
            "status"
        ] = "FAILED"

        job_info[
            "error"
        ] = str(e)

        _stop_vlc(
            vlc_process
        )

        # Cleanup upload
        if (
            upload_path
            and upload_path.exists()
        ):

            try:

                upload_path.unlink()

            except Exception:

                pass

        return

    job_info[
        "status"
    ] = "RUNNING"

    frame_no = 0

    # Periodic "[EVENT PIPELINE] alive" liveness log - see usage
    # below, near the event handling block.
    pipeline_heartbeat_deadline = None

    # ========================================================
    # PROCESSING LOOP
    # ========================================================
    # RTSP is a continuous source. A temporary cap.read()
    # failure must not be treated as end-of-video.
    # ========================================================

    is_rtsp = _is_rtsp_source(source)
    consecutive_read_failures = 0
    RTSP_RETRY_LIMIT = 10
    RTSP_RECONNECT_DELAY = 0.5

    try:

        while not stop_event.is_set():

            ok, frame = cap.read()

            # ------------------------------------------------
            # Handle failed frame reads
            # ------------------------------------------------

            if not ok or frame is None or frame.size == 0:

                if not is_rtsp:
                    # Finite video/file reached its end.
                    job_info["status"] = "COMPLETED"

                    logger.info(
                        f"Video source completed for job {job_id}"
                    )

                    break

                # RTSP is continuous: retry instead of completing.
                consecutive_read_failures += 1

                logger.warning(
                    f"RTSP frame read failed for job {job_id} "
                    f"(attempt {consecutive_read_failures}/"
                    f"{RTSP_RETRY_LIMIT})"
                )

                time.sleep(RTSP_RECONNECT_DELAY)

                # ------------------------------------------------
                # Reconnect VLC after repeated failures
                # ------------------------------------------------

                if (
                    consecutive_read_failures >= RTSP_RETRY_LIMIT
                    and not stop_event.is_set()
                ):

                    logger.warning(
                        f"RTSP stream disconnected for job {job_id}. "
                        f"Restarting VLC RTSP bridge..."
                    )

                    try:
                        if cap is not None:
                            cap.release()
                    except Exception:
                        pass

                    cap = None

                    _stop_vlc(vlc_process)
                    vlc_process = None
                    job_info["vlc_process"] = None

                    # Keep the job alive and retry until the user
                    # explicitly stops it.
                    while not stop_event.is_set():

                        try:
                            logger.info(
                                f"Attempting RTSP reconnect "
                                f"for job {job_id}"
                            )

                            cap, vlc_process = _open_source(
                                source,
                                vlc_port=8080,
                            )

                            job_info["vlc_process"] = vlc_process
                            consecutive_read_failures = 0

                            logger.info(
                                f"RTSP reconnect successful "
                                f"for job {job_id}"
                            )

                            break

                        except Exception as reconnect_error:

                            logger.warning(
                                f"RTSP reconnect failed "
                                f"for job {job_id}: "
                                f"{reconnect_error}"
                            )

                            cap = None
                            vlc_process = None
                            job_info["vlc_process"] = None

                            time.sleep(2.0)

                    if stop_event.is_set():
                        break

                continue

            # Valid frame received.
            consecutive_read_failures = 0

            frame_no += 1

            # ------------------------------------------------
            # AI PROCESSING
            # ------------------------------------------------

            annotated = (
                processor.process(
                    frame
                )
            )

            # ------------------------------------------------
            # Timestamp
            # ------------------------------------------------

            stamp = datetime.now()

            # =================================================
            # EVENTS
            # =================================================

            events_this_frame = len(
                processor.last_events
            )

            if events_this_frame:

                logger.info(
                    "[EVENT PIPELINE] last_events count = %s "
                    "(job=%s mode=%s camera=%s)",
                    events_this_frame,
                    job_id,
                    mode,
                    camera_id,
                )

            # Periodic liveness log so it's obvious in the logs
            # that the pipeline is still running even when there
            # is nothing new to save (e.g. an empty scene).
            if (
                pipeline_heartbeat_deadline is None
                or time.time() >= pipeline_heartbeat_deadline
            ):

                logger.info(
                    "[EVENT PIPELINE] alive - job=%s mode=%s "
                    "frame=%s last_events count = %s",
                    job_id,
                    mode,
                    frame_no,
                    events_this_frame,
                )

                pipeline_heartbeat_deadline = (
                    time.time() + 10.0
                )

            if processor.last_events:

                for ev in processor.last_events:

                    # -----------------------------------------
                    # Copy event
                    # -----------------------------------------

                    event_data = dict(
                        ev
                    )

                    event_name = (
                        event_data.pop(
                            "event",
                            "UNKNOWN_EVENT"
                        )
                    )

                    specs = dict(
                        event_data
                    )

                    logger.info(
                        "[AI EVENT] job=%s mode=%s camera=%s "
                        "event=%s track_id=%s",
                        job_id,
                        mode,
                        camera_id,
                        event_name,
                        specs.get("track_id"),
                    )

                    # -----------------------------------------
                    # Preserve MODE 4 zone
                    # -----------------------------------------

                    if not specs.get(
                        "zone"
                    ):

                        specs[
                            "zone"
                        ] = "UNKNOWN"

                    # -----------------------------------------
                    # Description
                    # -----------------------------------------

                    specs[
                        "description"
                    ] = (
                        f"{event_name} "
                        f"generated by "
                        f"{mode}"
                    )

                    # -----------------------------------------
                    # Mark suspicious activity events
                    # -----------------------------------------

                    if (
                        mode == "MODE_1"
                        and
                        specs.get(
                            "suspicious_activity",
                            False
                        )
                    ):

                        specs[
                            "event_category"
                        ] = (
                            "SUSPICIOUS_ACTIVITY"
                        )

                    # -----------------------------------------
                    # DB mode
                    # -----------------------------------------

                    db_mode = (
                        "object_tracking"
                        if mode == "MODE_1"
                        else mode.lower()
                    )

                    # =================================================
                    # EVIDENCE
                    # =================================================

                    try:

                        (
                            _,
                            saved_image,
                            _
                        ) = evidence_manager.record(
                            annotated,
                            camera_id,
                            db_mode,
                            event_name,
                            specs,
                            stamp,
                        )

                    except Exception as evidence_error:

                        logger.error(
                            "Evidence recording "
                            f"failed: {evidence_error}"
                        )

                        saved_image = None

                    # =================================================
                    # SCREENSHOT LOCATION
                    # =================================================

                    screenshot_location = ""

                    if saved_image:

                        screenshot_location = (
                            str(
                                saved_image
                            )
                            .replace(
                                "\\",
                                "/"
                            )
                        )

                        if (
                            "evidence/"
                            in screenshot_location
                        ):

                            screenshot_location = (
                                "evidence/"
                                +
                                screenshot_location.split(
                                    "evidence/",
                                    1
                                )[-1]
                            )

                    # =================================================
                    # EXISTING DATABASE SAVE
                    # =================================================

                    try:

                        saved_event_id = (
                            save_event_bundle(
                                camera_id,
                                db_mode,
                                event_name,
                                specs,
                                screenshot_location,
                                stamp,
                            )
                        )

                        logger.info(
                            "[DB EVENT] Saved event_id = %s "
                            "(event=%s camera=%s mode=%s)",
                            saved_event_id,
                            event_name,
                            camera_id,
                            db_mode,
                        )

                    except Exception as db_err:

                        logger.error(
                            "[DB ERROR] save_event_bundle failed "
                            "for event=%s camera=%s mode=%s: %s",
                            event_name,
                            camera_id,
                            db_mode,
                            db_err,
                        )

            # =================================================
            # JPEG STREAM
            # =================================================

            ret, buffer = (
                cv2.imencode(
                    ".jpg",
                    annotated
                )
            )

            if ret:

                # ---------------------------------------------
                # Remove old frame
                # ---------------------------------------------

                if frame_queue.full():

                    try:

                        frame_queue.get_nowait()

                    except queue.Empty:

                        pass

                # ---------------------------------------------
                # Add latest frame
                # ---------------------------------------------

                try:

                    frame_queue.put_nowait(
                        buffer.tobytes()
                    )

                except queue.Full:

                    pass

            # =================================================
            # CPU PROTECTION
            # =================================================

            time.sleep(
                0.01
            )

    except Exception as e:

        logger.exception(
            f"Error in processing task "
            f"{job_id}"
        )

        job_info[
            "status"
        ] = "FAILED"

        job_info[
            "error"
        ] = str(e)

    finally:

        # ====================================================
        # RELEASE CAPTURE
        # ====================================================

        if cap is not None:

            try:

                cap.release()

                logger.info(
                    f"Released capture "
                    f"for job {job_id}"
                )

            except Exception:

                pass

        # ====================================================
        # STOP VLC RTSP BRIDGE
        # ====================================================

        _stop_vlc(
            vlc_process
        )

        job_info[
            "vlc_process"
        ] = None

        # ====================================================
        # TERMINAL STATE
        # ====================================================

        if job_info[
            "status"
        ] not in (
            "FAILED",
            "COMPLETED",
        ):

            job_info[
                "status"
            ] = "STOPPED"

        # ====================================================
        # DELETE TEMP UPLOAD
        # ====================================================

        if (
            upload_path
            and upload_path.exists()
        ):

            try:

                upload_path.unlink()

                logger.info(
                    f"Deleted uploaded "
                    f"file: {upload_path}"
                )

            except Exception as cleanup_err:

                logger.warning(
                    "Could not delete upload "
                    f"{upload_path}: "
                    f"{cleanup_err}"
                )


# ============================================================
# VIDEO UPLOAD
# ============================================================

@router.post(
    "/upload"
)
async def upload_video(
    file: UploadFile = File(...)
):

    """
    Receive video from browser.

    The browser sends file bytes.

    The backend stores a temporary copy.

    Returns:

        server_ref
        original_name
        size_bytes
        source
    """

    ext = Path(
        file.filename or ""
    ).suffix.lower()

    if ext not in (
        ALLOWED_VIDEO_EXTENSIONS
    ):

        raise HTTPException(
            status_code=400,
            detail=(
                f"Unsupported video "
                f"format '{ext}'. "
                f"Accepted: "
                f"{', '.join(ALLOWED_VIDEO_EXTENSIONS)}"
            ),
        )

    # ========================================================
    # UNIQUE SERVER FILE
    # ========================================================

    server_ref = (
        f"{uuid.uuid4().hex}"
        f"{ext}"
    )

    dest = (
        UPLOAD_DIR /
        server_ref
    )

    # ========================================================
    # SAVE FILE
    # ========================================================

    try:

        with dest.open(
            "wb"
        ) as f:

            shutil.copyfileobj(
                file.file,
                f
            )

    finally:

        await file.close()

    # ========================================================
    # FILE SIZE
    # ========================================================

    size_bytes = (
        dest.stat().st_size
    )

    return {

        "server_ref":
            server_ref,

        "original_name":
            file.filename,

        "size_bytes":
            size_bytes,

        "source":
            f"upload:{server_ref}",
    }


# ============================================================
# START PROCESSING
# ============================================================

@router.post(
    "/start"
)
def start_processing(
    req: StartProcessingRequest
):

    # ========================================================
    # ONLY ONE JOB
    # ========================================================

    for (
        j_info
    ) in job_manager.active_jobs.values():

        if j_info[
            "status"
        ] in (
            "RUNNING",
            "STARTING",
        ):

            raise HTTPException(
                status_code=400,
                detail=(
                    "A processing job "
                    "is already running."
                ),
            )

    # ========================================================
    # MODE VALIDATION
    # ========================================================

    allowed_modes = {
        "MODE_1",
        "MODE_2",
        "MODE_3",
        "MODE_4",
    }

    if req.mode not in allowed_modes:

        raise HTTPException(
            status_code=400,
            detail=(
                f"Unsupported mode: "
                f"{req.mode}"
            ),
        )

    # ========================================================
    # MODE 4 ROI VALIDATION
    # ========================================================

    if req.mode == "MODE_4":

        if (
            req.zone_points is None
            or len(req.zone_points) < 3
        ):

            raise HTTPException(
                status_code=400,
                detail=(
                    "MODE 4 requires at least "
                    "3 ROI points."
                ),
            )

    # ========================================================
    # MODE 1 SUSPICIOUS ACTIVITY
    # ========================================================

    # Only Mode 1 uses this option.
    #
    # For MODE 2/3/4 it is ignored.
    #
    # This keeps the request backward compatible.

    suspicious_activity_enabled = (
        bool(
            req.suspicious_activity_enabled
        )
        if req.mode == "MODE_1"
        else False
    )

    # ========================================================
    # CREATE JOB
    # ========================================================

    job_id = str(
        uuid.uuid4()
    )

    stop_event = (
        threading.Event()
    )

    frame_queue = queue.Queue(
        maxsize=2
    )

    job_info = {

        "job_id":
            job_id,

        "mode":
            req.mode,

        "source":
            req.source,

        "camera_id":
            req.camera_id,

        # ----------------------------------------------------
        # MODE 1 setting
        # ----------------------------------------------------

        "suspicious_activity_enabled":
            suspicious_activity_enabled,

        "status":
            "STARTING",

        "error":
            None,

        "stop_event":
            stop_event,

        "frame_queue":
            frame_queue,

        # VLC process used for RTSP sources.
        "vlc_process":
            None,
    }

    job_manager.start_job(
        job_id,
        job_info
    )

    # ========================================================
    # START BACKGROUND THREAD
    # ========================================================

    thread = threading.Thread(

        target=processing_worker,

        args=(

            job_id,

            req.mode,

            req.source,

            req.camera_id,

            req.zone_points,

            suspicious_activity_enabled,

            stop_event,

            frame_queue,

        ),

        daemon=True,
    )

    thread.start()

    return {

        "job_id":
            job_id,

        "status":
            "STARTING",

        "mode":
            req.mode,

        "suspicious_activity_enabled":
            suspicious_activity_enabled,
    }


# ============================================================
# STOP PROCESSING
# ============================================================

@router.post(
    "/{job_id}/stop"
)
def stop_processing(
    job_id: str
):

    job = (
        job_manager.get_job(
            job_id
        )
    )

    if not job:

        raise HTTPException(
            status_code=404,
            detail="Job not found",
        )

    job_manager.stop_job(
        job_id
    )

    return {

        "job_id":
            job_id,

        "status":
            "STOPPING",
    }


# ============================================================
# JOB STATUS
# ============================================================

@router.get(
    "/{job_id}"
)
def get_job_status(
    job_id: str
):

    job = (
        job_manager.get_job(
            job_id
        )
    )

    if not job:

        raise HTTPException(
            status_code=404,
            detail="Job not found",
        )

    return {

        "job_id":
            job["job_id"],

        "mode":
            job["mode"],

        "source":
            job["source"],

        "camera_id":
            job["camera_id"],

        "status":
            job["status"],

        "error":
            job["error"],

        # ----------------------------------------------------
        # MODE 1 suspicious activity status
        # ----------------------------------------------------

        "suspicious_activity_enabled":
            job.get(
                "suspicious_activity_enabled",
                False
            ),
    }


# ============================================================
# FRAME GENERATOR
# ============================================================

def frame_generator(
    job_id: str
):

    job = (
        job_manager.get_job(
            job_id
        )
    )

    if not job:

        return

    frame_queue = (
        job["frame_queue"]
    )

    stop_event = (
        job["stop_event"]
    )

    # ========================================================
    # WAIT FOR PROCESSOR
    # ========================================================

    deadline = (
        time.time() + 10
    )

    while (
        job["status"]
        == "STARTING"
        and not stop_event.is_set()
        and time.time() < deadline
    ):

        time.sleep(
            0.1
        )

    # ========================================================
    # STREAM FRAMES
    # ========================================================

    while (
        job["status"]
        == "RUNNING"
        and not stop_event.is_set()
    ):

        try:

            frame = (
                frame_queue.get(
                    timeout=0.15
                )
            )

            yield (

                b"--frame\r\n"

                b"Content-Type: "
                b"image/jpeg\r\n\r\n"

                + frame +

                b"\r\n"

            )

        except queue.Empty:

            continue


# ============================================================
# STREAM ENDPOINT
# ============================================================

@router.get(
    "/{job_id}/stream"
)
def stream_processing(
    job_id: str
):

    job = (
        job_manager.get_job(
            job_id
        )
    )

    if not job:

        raise HTTPException(
            status_code=404,
            detail="Job not found",
        )

    return StreamingResponse(

        frame_generator(
            job_id
        ),

        media_type=(
            "multipart/x-mixed-replace; "
            "boundary=frame"
        ),
    )


# ============================================================
# LIST JOBS
# ============================================================

@router.get(
    "/"
)
def list_jobs():

    jobs = []

    for job in (
        job_manager.active_jobs.values()
    ):

        jobs.append({

            "job_id":
                job["job_id"],

            "mode":
                job["mode"],

            "source":
                job["source"],

            "camera_id":
                job["camera_id"],

            "status":
                job["status"],

            "suspicious_activity_enabled":
                job.get(
                    "suspicious_activity_enabled",
                    False
                ),
        })

    return {
        "jobs":
            jobs
    }