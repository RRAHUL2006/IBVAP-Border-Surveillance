import cv2
import torch
import time
import math
import os
import logging
import subprocess
from collections import defaultdict, deque
from ultralytics import YOLO


logger = logging.getLogger(__name__)


# ============================================================
# COCO CLASSES
# ============================================================

PERSON = 0
BICYCLE = 1
CAR = 2
MOTORCYCLE = 3
BUS = 5
TRUCK = 7

CLASSES = {
    PERSON: "person",
    BICYCLE: "bicycle",
    CAR: "car",
    MOTORCYCLE: "motorcycle",
    BUS: "bus",
    TRUCK: "truck",
}

VEHICLE_NAMES = {
    "bicycle",
    "car",
    "motorcycle",
    "bus",
    "truck",
}


# ============================================================
# VLC CONFIGURATION
# ============================================================

VLC_PATH = r"D:\Downloads\VLC\vlc.exe"

RTSP_URL = "rtsp://admin:@192.168.1.8:554/ch0_0.264"

LOCAL_STREAM_URL = "http://127.0.0.1:8080/stream"


# ============================================================
# MODE 1 PROCESSOR
# ============================================================

class Mode1Processor:

    def __init__(
        self,
        model_path="yolo26m.pt",
        conf=0.35,
        imgsz=960,
        suspicious_activity_enabled=False,
        running_speed=10.0,
        speed_limit=60.0,
        pixel_to_meter=0.05,
        fps=30.0,
        crowd_threshold=15,
        crowd_increase=5,
        wrong_way_frames=8,
        traffic_direction="IN",
        alert_cooldown=5.0,
        heartbeat_interval=30.0,
    ):

        # ====================================================
        # DEVICE
        # ====================================================

        self.device = (
            0 if torch.cuda.is_available()
            else "cpu"
        )

        print("=" * 60)
        print("IBVAP MODE 1 INITIALIZATION")
        print("=" * 60)

        print("PyTorch version :", torch.__version__)
        print("CUDA available  :", torch.cuda.is_available())

        if torch.cuda.is_available():
            print(
                "GPU             :",
                torch.cuda.get_device_name(0)
            )
            print("YOLO device     : cuda:0")
        else:
            print("GPU             : NONE")
            print("YOLO device     : CPU")

        # ====================================================
        # YOLO
        # ====================================================

        print("\nLoading YOLO model...")

        self.model = YOLO(model_path)

        print("YOLO model loaded.")

        self.conf = conf
        self.imgsz = imgsz

        # ====================================================
        # VLC
        # ====================================================

        self.vlc_process = None
        self.cap = None

        # ====================================================
        # COUNTERS
        # ====================================================

        self.total_ids = set()
        self.class_counts = defaultdict(int)

        self.last_events = []

        # ====================================================
        # SUSPICIOUS ACTIVITY
        # ====================================================

        self.suspicious_activity_enabled = bool(
            suspicious_activity_enabled
        )

        self.running_speed = float(running_speed)
        self.speed_limit = float(speed_limit)
        self.pixel_to_meter = float(pixel_to_meter)
        self.fps = max(float(fps), 1.0)

        self.crowd_threshold = int(crowd_threshold)
        self.crowd_increase = int(crowd_increase)

        self.wrong_way_frames = int(
            wrong_way_frames
        )

        self.traffic_direction = str(
            traffic_direction
        ).upper()

        self.alert_cooldown = float(
            alert_cooldown
        )

        # ====================================================
        # HEARTBEAT / PRESENCE RE-DETECTION
        # ====================================================
        #
        # ROOT CAUSE of the Event Logs page going quiet:
        #
        # Below, a "<NAME>_DETECTED" event is appended to
        # self.last_events only the FIRST time a given
        # (track_id, class) pair is ever seen (see the
        # `first_seen` check in process()). self.total_ids is
        # never cleared during a job, and ByteTrack (persist=True)
        # keeps re-assigning the SAME track_id to an object that
        # stays continuously/near-continuously visible.
        #
        # Consequence: once every currently-visible person/vehicle
        # has fired its one-time "_DETECTED" event, last_events
        # stays permanently empty on every later frame UNLESS a
        # brand-new object enters the scene, or (opt-in, per job)
        # suspicious-activity behaviour is detected. save_event_bundle()
        # is then simply never called again - not because the DB,
        # API, or frontend are broken, but because no new AI event
        # is ever produced upstream.
        #
        # Fix: in addition to the existing one-time "_DETECTED"
        # event (kept, unchanged, for backward compatibility),
        # periodically re-affirm objects that are STILL being
        # tracked with a lightweight "<NAME>_PRESENT" heartbeat
        # event, throttled per track_id so it doesn't flood the
        # database. This keeps the event pipeline (and therefore
        # the Event Logs UI) alive for as long as the camera is
        # actually seeing something, exactly like a real
        # surveillance system.
        # ====================================================

        self.heartbeat_interval = float(
            heartbeat_interval
        )

        self.last_heartbeat_time = {}

        # ====================================================
        # TRACK HISTORY
        # ====================================================

        self.position_history = defaultdict(
            lambda: deque(maxlen=30)
        )

        self.time_history = defaultdict(
            lambda: deque(maxlen=30)
        )

        self.speed_history = defaultdict(
            lambda: deque(maxlen=10)
        )

        self.wrong_way_counter = defaultdict(int)

        # ====================================================
        # ALERTS
        # ====================================================

        self.last_alert_time = {}

        self.previous_crowd_count = 0

        self.frame_number = 0

    # ========================================================
    # START VLC RTSP
    # ========================================================

    def start_stream(self):

        print("\n" + "=" * 60)
        print("STARTING VLC RTSP STREAM")
        print("=" * 60)

        if not os.path.isfile(VLC_PATH):
            raise FileNotFoundError(
                f"VLC not found: {VLC_PATH}"
            )

        vlc_command = [
            VLC_PATH,

            "-I",
            "dummy",

            "--rtsp-tcp",

            "--network-caching=300",

            RTSP_URL,

            "--sout",
            "#transcode{vcodec=MJPG,acodec=none}:"
            "http{mux=mpjpeg,dst=:8080/stream}",

            "--sout-keep",
        ]

        print("RTSP:", RTSP_URL)

        self.vlc_process = subprocess.Popen(
            vlc_command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        print("VLC started.")

        time.sleep(5)

        print("Opening local stream:")

        print(LOCAL_STREAM_URL)

        self.cap = cv2.VideoCapture(
            LOCAL_STREAM_URL
        )

        self.cap.set(
            cv2.CAP_PROP_BUFFERSIZE,
            1
        )

        for attempt in range(10):

            ret, frame = self.cap.read()

            if ret and frame is not None:

                print(
                    "Video stream connected."
                )

                return True

            print(
                f"Waiting for stream "
                f"{attempt + 1}/10..."
            )

            time.sleep(1)

        print(
            "ERROR: VLC stream could not be read."
        )

        return False

    # ========================================================
    # STOP STREAM
    # ========================================================

    def stop_stream(self):

        if self.cap is not None:

            self.cap.release()

            self.cap = None

        if self.vlc_process is not None:

            try:
                self.vlc_process.terminate()
                self.vlc_process.wait(
                    timeout=3
                )
            except Exception:

                try:
                    self.vlc_process.kill()
                except Exception:
                    pass

            self.vlc_process = None

        try:
            cv2.destroyAllWindows()
        except cv2.error:
            pass

    # ========================================================
    # ENABLE SUSPICIOUS ACTIVITY
    # ========================================================

    def set_suspicious_activity(
        self,
        enabled
    ):

        self.suspicious_activity_enabled = (
            bool(enabled)
        )

        print(
            "[MODE 1] Suspicious Activity:",
            "ON"
            if enabled
            else "OFF"
        )

    # ========================================================
    # RESET
    # ========================================================

    def reset(self):

        self.total_ids.clear()
        self.class_counts.clear()
        self.last_events.clear()

        self.position_history.clear()
        self.time_history.clear()
        self.speed_history.clear()

        self.wrong_way_counter.clear()
        self.last_alert_time.clear()
        self.last_heartbeat_time.clear()

        self.previous_crowd_count = 0
        self.frame_number = 0

    # ========================================================
    # ALERT COOLDOWN
    # ========================================================

    def _can_alert(
        self,
        alert_type,
        track_id=-1
    ):

        now = time.time()

        key = (
            str(alert_type),
            int(track_id)
        )

        previous = self.last_alert_time.get(
            key
        )

        if previous is None:

            self.last_alert_time[key] = now

            return True

        if (
            now - previous
            >= self.alert_cooldown
        ):

            self.last_alert_time[key] = now

            return True

        return False

    # ========================================================
    # HEARTBEAT COOLDOWN (periodic re-detection)
    # ========================================================

    def _can_heartbeat(
        self,
        track_id
    ):

        now = time.time()

        previous = self.last_heartbeat_time.get(
            track_id
        )

        if previous is None:

            self.last_heartbeat_time[track_id] = now

            return True

        if (
            now - previous
            >= self.heartbeat_interval
        ):

            self.last_heartbeat_time[track_id] = now

            return True

        return False

    # ========================================================
    # SPEED
    # ========================================================

    def _calculate_speed(
        self,
        track_id,
        center_x,
        center_y
    ):

        now = time.time()

        history = self.position_history[
            track_id
        ]

        times = self.time_history[
            track_id
        ]

        history.append(
            (
                float(center_x),
                float(center_y)
            )
        )

        times.append(now)

        if len(history) < 2:
            return 0.0

        px, py = history[-2]

        previous_time = times[-2]

        distance_pixels = math.sqrt(
            (center_x - px) ** 2
            +
            (center_y - py) ** 2
        )

        delta_time = (
            now - previous_time
        )

        if delta_time <= 0:
            return 0.0

        distance_meters = (
            distance_pixels
            *
            self.pixel_to_meter
        )

        speed_mps = (
            distance_meters
            /
            delta_time
        )

        speed_kmh = (
            speed_mps
            *
            3.6
        )

        self.speed_history[
            track_id
        ].append(speed_kmh)

        speeds = self.speed_history[
            track_id
        ]

        return sum(speeds) / len(speeds)

    # ========================================================
    # WRONG WAY
    # ========================================================

    def _detect_wrong_way(
        self,
        track_id
    ):

        history = self.position_history[
            track_id
        ]

        if len(history) < self.wrong_way_frames:
            return False

        recent = list(history)[
            -self.wrong_way_frames:
        ]

        _, start_y = recent[0]
        _, end_y = recent[-1]

        delta_y = end_y - start_y

        if abs(delta_y) < 5:

            self.wrong_way_counter[
                track_id
            ] = 0

            return False

        wrong = False

        if self.traffic_direction == "IN":

            if delta_y < 0:
                wrong = True

        elif self.traffic_direction == "OUT":

            if delta_y > 0:
                wrong = True

        if wrong:

            self.wrong_way_counter[
                track_id
            ] += 1

        else:

            self.wrong_way_counter[
                track_id
            ] = 0

        return (
            self.wrong_way_counter[
                track_id
            ]
            >= self.wrong_way_frames
        )

    # ========================================================
    # RUNNING
    # ========================================================

    def _check_running(
        self,
        track_id,
        speed
    ):

        return speed > self.running_speed

    # ========================================================
    # CROWD
    # ========================================================

    def _check_crowd(
        self,
        current_person_count
    ):

        increase = (
            current_person_count
            -
            self.previous_crowd_count
        )

        detected = (
            current_person_count
            >= self.crowd_threshold
            and
            increase
            >= self.crowd_increase
        )

        self.previous_crowd_count = (
            current_person_count
        )

        return detected, increase

    # ========================================================
    # ADD EVENT
    # ========================================================

    def _add_suspicious_event(
        self,
        event_name,
        track_id,
        object_type,
        confidence,
        bbox,
        speed=0.0,
        extra=None
    ):

        event = {
            "event": event_name,

            "track_id": int(track_id),

            "object_type": object_type,

            "confidence": round(
                float(confidence),
                4
            ),

            "bbox": [
                int(v)
                for v in bbox
            ],

            "speed": round(
                float(speed),
                2
            ),

            "suspicious_activity": True,

            "frame_no": int(
                self.frame_number
            ),
        }

        if extra:
            event.update(extra)

        self.last_events.append(event)

        logger.info(
            "[AI EVENT] %s (suspicious) track_id=%s "
            "object=%s conf=%.2f speed=%.2f frame=%s",
            event_name,
            track_id,
            object_type,
            float(confidence),
            float(speed),
            self.frame_number,
        )

    # ========================================================
    # DRAW ALERT
    # ========================================================

    def _draw_alert(
        self,
        frame,
        text,
        x,
        y
    ):

        cv2.putText(
            frame,
            text,
            (
                int(x),
                int(y)
            ),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (0, 0, 255),
            2,
            cv2.LINE_AA,
        )

    # ========================================================
    # MAIN PROCESS
    # ========================================================

    def process(self, frame):

        self.last_events = []

        self.frame_number += 1

        # ====================================================
        # ONE YOLO + BYTE TRACK CALL
        # ====================================================

        results = self.model.track(

            frame,

            persist=True,

            tracker="bytetrack.yaml",

            classes=list(
                CLASSES.keys()
            ),

            conf=self.conf,

            imgsz=self.imgsz,

            device=self.device,

            verbose=False,
        )

        result = results[0]

        annotated = frame.copy()

        current_person_count = 0

        current_vehicle_count = 0

        current_detections = []

        # ====================================================
        # PARSE RESULTS
        # ====================================================

        if (
            result.boxes is not None
            and
            len(result.boxes) > 0
        ):

            xyxy = (
                result.boxes.xyxy
                .cpu()
                .numpy()
            )

            confs = (
                result.boxes.conf
                .cpu()
                .numpy()
            )

            classes = (
                result.boxes.cls
                .cpu()
                .numpy()
                .astype(int)
            )

            if result.boxes.id is not None:

                ids = (
                    result.boxes.id
                    .cpu()
                    .numpy()
                    .astype(int)
                )

            else:

                ids = [
                    -1
                    for _ in xyxy
                ]

            # =================================================
            # OBJECT LOOP
            # =================================================

            for (
                box,
                conf,
                cls_id,
                track_id
            ) in zip(
                xyxy,
                confs,
                classes,
                ids
            ):

                name = CLASSES.get(
                    int(cls_id)
                )

                if name is None:
                    continue

                x1, y1, x2, y2 = map(
                    int,
                    box
                )

                # Clamp coordinates

                x1 = max(
                    0,
                    min(
                        x1,
                        frame.shape[1] - 1
                    )
                )

                y1 = max(
                    0,
                    min(
                        y1,
                        frame.shape[0] - 1
                    )
                )

                x2 = max(
                    0,
                    min(
                        x2,
                        frame.shape[1] - 1
                    )
                )

                y2 = max(
                    0,
                    min(
                        y2,
                        frame.shape[0] - 1
                    )
                )

                track_id = int(
                    track_id
                )

                # =================================================
                # CURRENT FRAME COUNTS
                # =================================================

                if name == "person":

                    current_person_count += 1

                elif name in VEHICLE_NAMES:

                    current_vehicle_count += 1

                # =================================================
                # UNIQUE TRACK COUNTS
                # =================================================

                if track_id >= 0:

                    unique_key = (
                        track_id,
                        name
                    )

                    first_seen = (
                        unique_key
                        not in
                        self.total_ids
                    )

                    self.total_ids.add(
                        unique_key
                    )

                    if first_seen:

                        self.class_counts[
                            name
                        ] += 1

                        self.last_events.append({
                            "event":
                                f"{name.upper()}_DETECTED",

                            "track_id":
                                track_id,

                            "object_type":
                                name,

                            "confidence":
                                round(
                                    float(conf),
                                    4
                                ),

                            "bbox": [
                                x1,
                                y1,
                                x2,
                                y2
                            ],

                            "frame_no":
                                self.frame_number
                        })

                        logger.info(
                            "[AI EVENT] %s_DETECTED "
                            "track_id=%s conf=%.2f frame=%s",
                            name.upper(),
                            track_id,
                            float(conf),
                            self.frame_number,
                        )

                    elif self._can_heartbeat(
                        track_id
                    ):

                        # ---------------------------------------
                        # PRESENCE HEARTBEAT
                        #
                        # Object is still in view but already had
                        # its one-time "_DETECTED" event. Re-affirm
                        # it periodically so the event pipeline
                        # (and the DB / Event Logs UI) keeps
                        # receiving activity instead of going
                        # silent while it's still being tracked.
                        # ---------------------------------------

                        self.last_events.append({
                            "event":
                                f"{name.upper()}_PRESENT",

                            "track_id":
                                track_id,

                            "object_type":
                                name,

                            "confidence":
                                round(
                                    float(conf),
                                    4
                                ),

                            "bbox": [
                                x1,
                                y1,
                                x2,
                                y2
                            ],

                            "frame_no":
                                self.frame_number,

                            "heartbeat":
                                True
                        })

                        logger.info(
                            "[AI EVENT] %s_PRESENT (heartbeat) "
                            "track_id=%s conf=%.2f frame=%s",
                            name.upper(),
                            track_id,
                            float(conf),
                            self.frame_number,
                        )

                # =================================================
                # CENTER
                # =================================================

                center_x = (
                    x1 + x2
                ) / 2

                center_y = (
                    y1 + y2
                ) / 2

                # =================================================
                # SPEED
                # =================================================

                speed = 0.0

                if (
                    self.suspicious_activity_enabled
                    and
                    track_id >= 0
                ):

                    speed = (
                        self._calculate_speed(
                            track_id,
                            center_x,
                            center_y
                        )
                    )

                current_detections.append({
                    "track_id":
                        track_id,

                    "name":
                        name,

                    "confidence":
                        float(conf),

                    "bbox": [
                        x1,
                        y1,
                        x2,
                        y2
                    ],

                    "speed":
                        speed,

                    "center": (
                        center_x,
                        center_y
                    )
                })

                # =================================================
                # SUSPICIOUS ACTIVITY
                # =================================================

                if (
                    self.suspicious_activity_enabled
                    and
                    track_id >= 0
                ):

                    # ---------------------------------------------
                    # RUNNING PERSON
                    # ---------------------------------------------

                    if name == "person":

                        if self._check_running(
                            track_id,
                            speed
                        ):

                            if self._can_alert(
                                "RUNNING",
                                track_id
                            ):

                                self._add_suspicious_event(
                                    "RUNNING_PERSON",
                                    track_id,
                                    "person",
                                    conf,
                                    [
                                        x1,
                                        y1,
                                        x2,
                                        y2
                                    ],
                                    speed
                                )

                                self._draw_alert(
                                    annotated,
                                    "RUNNING",
                                    x1,
                                    max(
                                        50,
                                        y1 - 30
                                    )
                                )

                    # ---------------------------------------------
                    # VEHICLE OVERSPEED
                    # ---------------------------------------------

                    if name in VEHICLE_NAMES:

                        if speed > self.speed_limit:

                            if self._can_alert(
                                "OVERSPEEDING",
                                track_id
                            ):

                                self._add_suspicious_event(
                                    "OVERSPEEDING",
                                    track_id,
                                    name,
                                    conf,
                                    [
                                        x1,
                                        y1,
                                        x2,
                                        y2
                                    ],
                                    speed
                                )

                                self._draw_alert(
                                    annotated,
                                    (
                                        f"OVERSPEED "
                                        f"{speed:.1f} km/h"
                                    ),
                                    x1,
                                    max(
                                        50,
                                        y1 - 30
                                    )
                                )

                    # ---------------------------------------------
                    # WRONG WAY
                    # ---------------------------------------------

                    if name in VEHICLE_NAMES:

                        if self._detect_wrong_way(
                            track_id
                        ):

                            if self._can_alert(
                                "WRONG_WAY",
                                track_id
                            ):

                                self._add_suspicious_event(
                                    "WRONG_WAY",
                                    track_id,
                                    name,
                                    conf,
                                    [
                                        x1,
                                        y1,
                                        x2,
                                        y2
                                    ],
                                    speed,
                                    {
                                        "direction":
                                            self.traffic_direction
                                    }
                                )

                                self._draw_alert(
                                    annotated,
                                    "WRONG WAY",
                                    x1,
                                    max(
                                        50,
                                        y1 - 30
                                    )
                                )

                # =================================================
                # NORMAL BOX
                # =================================================

                cv2.rectangle(
                    annotated,
                    (x1, y1),
                    (x2, y2),
                    (255, 255, 255),
                    2
                )

                label = (
                    f"{name} | "
                    f"ID {track_id} | "
                    f"{conf:.2f}"
                )

                if (
                    self.suspicious_activity_enabled
                    and
                    track_id >= 0
                ):

                    label += (
                        f" | "
                        f"{speed:.1f} km/h"
                    )

                cv2.putText(
                    annotated,
                    label,
                    (
                        x1,
                        max(
                            25,
                            y1 - 8
                        )
                    ),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    (255, 255, 255),
                    2,
                    cv2.LINE_AA
                )

        # ====================================================
        # CROWD
        # ====================================================

        crowd_detected = False
        crowd_increase = 0

        if self.suspicious_activity_enabled:

            (
                crowd_detected,
                crowd_increase
            ) = self._check_crowd(
                current_person_count
            )

            if crowd_detected:

                if self._can_alert(
                    "CROWD",
                    -1
                ):

                    self._add_suspicious_event(
                        "CROWD_DETECTED",
                        -1,
                        "person",
                        1.0,
                        [0, 0, 0, 0],
                        0.0,
                        {
                            "person_count":
                                current_person_count,

                            "increase":
                                crowd_increase
                        }
                    )

                    self._draw_alert(
                        annotated,
                        (
                            f"CROWD ALERT "
                            f"({current_person_count})"
                        ),
                        15,
                        frame.shape[0] - 55
                    )

        # ====================================================
        # VEHICLE TOTAL
        # ====================================================

        vehicle_total = (
            self.class_counts["car"]
            +
            self.class_counts["truck"]
            +
            self.class_counts["motorcycle"]
            +
            self.class_counts["bus"]
            +
            self.class_counts["bicycle"]
        )

        # ====================================================
        # STATUS
        # ====================================================

        lines = [

            "IBVAP MODE 1",

            (
                f"Persons: "
                f"{self.class_counts['person']}"
            ),

            (
                f"Vehicles: "
                f"{vehicle_total}"
            ),

            (
                f"Car: "
                f"{self.class_counts['car']}  "
                f"Truck: "
                f"{self.class_counts['truck']}"
            ),

            (
                f"Motorcycle: "
                f"{self.class_counts['motorcycle']}  "
                f"Bus: "
                f"{self.class_counts['bus']}"
            ),

            (
                f"Suspicious: "
                +
                (
                    "ON"
                    if self.suspicious_activity_enabled
                    else "OFF"
                )
            )
        ]

        for i, line in enumerate(lines):

            cv2.putText(
                annotated,
                line,
                (
                    15,
                    28 + i * 27
                ),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.62,
                (0, 255, 255),
                2,
                cv2.LINE_AA
            )

        return annotated

    # ========================================================
    # STATISTICS
    # ========================================================

    def stats(self):

        vehicle_total = (
            self.class_counts["car"]
            +
            self.class_counts["truck"]
            +
            self.class_counts["motorcycle"]
            +
            self.class_counts["bus"]
            +
            self.class_counts["bicycle"]
        )

        return {

            "persons":
                self.class_counts["person"],

            "vehicles":
                vehicle_total,

            "cars":
                self.class_counts["car"],

            "motorcycles":
                self.class_counts["motorcycle"],

            "buses":
                self.class_counts["bus"],

            "trucks":
                self.class_counts["truck"],

            "bicycles":
                self.class_counts["bicycle"],

            "suspicious_activity":
                self.suspicious_activity_enabled,

            "frame_no":
                self.frame_number,

            "events":
                self.last_events,
        }


# ============================================================
# SIMPLE RTSP RUNNER
# ============================================================

if __name__ == "__main__":

    processor = Mode1Processor(
        model_path="yolo26m.pt",
        conf=0.35,
        imgsz=960,

        suspicious_activity_enabled=False,

        running_speed=10.0,

        speed_limit=60.0,

        pixel_to_meter=0.05,

        fps=30.0,

        crowd_threshold=15,

        crowd_increase=5,

        wrong_way_frames=8,

        traffic_direction="IN",

        alert_cooldown=5.0,
    )

    # --------------------------------------------------------
    # START VLC
    # --------------------------------------------------------

    if not processor.start_stream():

        print("Could not start RTSP stream.")
        sys.exit(1)

    # --------------------------------------------------------
    # PROCESS STREAM
    # --------------------------------------------------------

    print("\nYOLO PERSON/VEHICLE TRACKING STARTED")
    print("Press Q to stop.\n")

    try:

        while True:

            ret, frame = (
                processor.cap.read()
            )

            if not ret or frame is None:

                print(
                    "Frame read failed."
                )

                time.sleep(0.1)

                continue

            # ------------------------------------------------
            # YOLO + TRACKING + ANALYSIS
            # ------------------------------------------------

            annotated = processor.process(
                frame
            )

            # ------------------------------------------------
            # DISPLAY
            # ------------------------------------------------

            cv2.imshow(
                "IBVAP Mode 1 - RTSP",
                annotated
            )

            key = (
                cv2.waitKey(1)
                &
                0xFF
            )

            if key == ord("q"):

                break

    finally:

        processor.stop_stream()

        print("\nFinal statistics:")

        print(
            processor.stats()
        )

        print(
            "Program stopped."
        )