import cv2
import time
import torch
import numpy as np
from ultralytics import YOLO


class Mode4SecurityProcessor:
    """Mode 4: YOLO security detection with a user-drawn polygon ROI.

    The restricted zone is supplied by the dashboard as a list of (x, y)
    points. A tracked object's bottom-center point is tested against that
    polygon. Intrusion and loitering events include the exact ROI points so
    the investigation layer can explain which restricted area was used.
    """

    CLASSES = {
        0: "person",
        2: "car",
        3: "motorcycle",
        5: "bus",
        7: "truck",
    }

    def __init__(
        self,
        model_path="yolo26m.pt",
        conf=0.35,
        imgsz=960,
        zone_points=None,
        cooldown=8.0,
        loiter_seconds=10.0,
    ):
        self.device = 0 if torch.cuda.is_available() else "cpu"
        self.model = YOLO(str(model_path))
        self.conf = conf
        self.imgsz = imgsz
        self.cooldown = cooldown
        self.loiter_seconds = loiter_seconds
        self.last_events = []
        self.last_emit = {}
        self.inside_since = {}
        self.next_fallback_id = 1
        self.zone_points = self._normalise_points(zone_points)

    @staticmethod
    def _normalise_points(points):
        if not points or len(points) < 3:
            return None
        try:
            return [(int(p[0]), int(p[1])) for p in points]
        except Exception:
            return None

    def set_zone(self, points):
        points = self._normalise_points(points)
        if not points or len(points) < 3:
            raise ValueError("Restricted ROI must contain at least 3 points.")
        self.zone_points = points
        self.inside_since.clear()
        self.last_emit.clear()

    def _inside(self, box):
        if not self.zone_points:
            return False
        x1, y1, x2, y2 = box
        # Bottom-center is a better ground-contact proxy for people/vehicles.
        point = ((x1 + x2) / 2.0, float(y2))
        return cv2.pointPolygonTest(
            np.asarray(self.zone_points, dtype=np.int32), point, False
        ) >= 0

    def _draw_zone(self, frame):
        out = frame.copy()
        if not self.zone_points:
            cv2.putText(
                out,
                "NO RESTRICTED ROI - SELECT ONE BEFORE RUNNING",
                (15, 35),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.65,
                (0, 0, 255),
                2,
                cv2.LINE_AA,
            )
            return out

        pts = np.asarray(self.zone_points, dtype=np.int32)
        overlay = out.copy()
        cv2.fillPoly(overlay, [pts], (0, 0, 180))
        out = cv2.addWeighted(overlay, 0.18, out, 0.82, 0)
        cv2.polylines(out, [pts], True, (0, 0, 255), 3, cv2.LINE_AA)

        for i, (x, y) in enumerate(self.zone_points, start=1):
            cv2.circle(out, (x, y), 5, (0, 255, 255), -1)
            cv2.putText(
                out,
                str(i),
                (x + 7, y - 7),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (0, 255, 255),
                2,
                cv2.LINE_AA,
            )

        x, y = self.zone_points[0]
        cv2.putText(
            out,
            "RESTRICTED ZONE (USER ROI)",
            (x, max(25, y - 12)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.62,
            (0, 0, 255),
            2,
            cv2.LINE_AA,
        )
        return out

    def process(self, frame):
        self.last_events = []
        if not self.zone_points:
            out = frame.copy()
            cv2.putText(
                out,
                "Select a restricted ROI before starting Mode 4",
                (15, 35),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 0, 255),
                2,
                cv2.LINE_AA,
            )
            return out

        results = self.model.track(
            frame,
            persist=True,
            tracker="bytetrack.yaml",
            classes=list(self.CLASSES.keys()),
            conf=self.conf,
            imgsz=self.imgsz,
            device=self.device,
            verbose=False,
        )

        out = self._draw_zone(frame)
        now = time.time()
        active = set()

        result = results[0]
        if result.boxes is not None and len(result.boxes):
            boxes = result.boxes.xyxy.cpu().numpy()
            confs = result.boxes.conf.cpu().numpy()
            clss = result.boxes.cls.cpu().numpy().astype(int)
            ids = (
                result.boxes.id.cpu().numpy().astype(int)
                if result.boxes.id is not None
                else [-1] * len(boxes)
            )

            for box, conf, cls_id, tid in zip(boxes, confs, clss, ids):
                name = self.CLASSES.get(int(cls_id))
                if not name:
                    continue

                x1, y1, x2, y2 = map(int, box)
                tid = int(tid)
                if tid < 0:
                    tid = self.next_fallback_id
                    self.next_fallback_id += 1

                active.add(tid)
                inside = self._inside((x1, y1, x2, y2))
                color = (0, 0, 255) if inside else (255, 255, 255)

                if inside:
                    self.inside_since.setdefault(tid, now)
                    duration = now - self.inside_since[tid]
                    roi = [list(p) for p in self.zone_points]

                    key = (name, tid, "INTRUSION")
                    if now - self.last_emit.get(key, 0) >= self.cooldown:
                        self.last_emit[key] = now
                        self.last_events.append({
                            "event": "INTRUSION",
                            "object_type": name,
                            "track_id": tid,
                            "confidence": round(float(conf), 4),
                            "bbox": [x1, y1, x2, y2],
                            "zone": "RESTRICTED_USER_ROI",
                            "roi_points": roi,
                            "description": f"{name} entered the user-defined restricted zone",
                        })

                    lkey = (name, tid, "LOITERING")
                    if (
                        duration >= self.loiter_seconds
                        and now - self.last_emit.get(lkey, 0) >= self.cooldown
                    ):
                        self.last_emit[lkey] = now
                        self.last_events.append({
                            "event": "LOITERING",
                            "object_type": name,
                            "track_id": tid,
                            "confidence": round(float(conf), 4),
                            "bbox": [x1, y1, x2, y2],
                            "zone": "RESTRICTED_USER_ROI",
                            "roi_points": roi,
                            "loiter_seconds": round(duration, 1),
                            "description": f"{name} remained in the user-defined restricted zone",
                        })
                else:
                    self.inside_since.pop(tid, None)

                cv2.rectangle(out, (x1, y1), (x2, y2), color, 2)
                cv2.putText(
                    out,
                    f"{name} | ID {tid} | {conf:.2f}",
                    (x1, max(22, y1 - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    color,
                    2,
                    cv2.LINE_AA,
                )

        for tid in list(self.inside_since):
            if tid not in active:
                self.inside_since.pop(tid, None)

        cv2.putText(
            out,
            "IBVAP MODE 4 | INTRUSION + SUSPICIOUS ACTIVITY",
            (15, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.68,
            (0, 255, 255),
            2,
        )
        cv2.putText(
            out,
            f"Security events: {len(self.last_events)}",
            (15, 60),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.62,
            (0, 255, 255),
            2,
        )
        cv2.putText(
            out,
            f"YOLO: {'GPU' if self.device == 0 else 'CPU'} | ROI: USER-DRAWN",
            (15, 88),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (0, 255, 255),
            2,
        )
        return out
