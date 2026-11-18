
import csv
import json
from pathlib import Path
from datetime import datetime

CSV_FIELDS = [
    "cam_no", "mode", "timestamp", "event",
    "screenshot_location", "specifications"
]

class EvidenceManager:
    def __init__(self, root="evidence"):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.csv_path = self.root / "events.csv"

        if not self.csv_path.exists():
            with self.csv_path.open("w", newline="", encoding="utf-8") as f:
                csv.DictWriter(f, fieldnames=CSV_FIELDS).writeheader()

    def record(self, frame, cam_no, mode, event, specifications=None,
               event_time=None, save_image=True):
        event_time = event_time or datetime.now()
        timestamp = event_time.strftime("%Y-%m-%d %H:%M:%S")
        stamp = event_time.strftime("%Y%m%d_%H%M%S_%f")

        safe_cam = "".join(
            c if c.isalnum() or c in "-_" else "_"
            for c in str(cam_no)
        )
        safe_event = "".join(
            c if c.isalnum() or c in "-_" else "_"
            for c in str(event)
        )

        mode_dir = self.root / safe_cam / mode
        mode_dir.mkdir(parents=True, exist_ok=True)

        screenshot_location = ""
        image_path = None

        if save_image and frame is not None:
            image_path = mode_dir / f"{safe_cam}_{safe_event}_{stamp}.jpg"

            import cv2
            if cv2.imwrite(str(image_path), frame):
                screenshot_location = str(
                    Path("evidence") /
                    safe_cam /
                    mode /
                    image_path.name
                ).replace("/", "\\")

        payload = {
            "cam_no": str(cam_no),
            "mode": str(mode),
            "timestamp": timestamp,
            "event": str(event),
            "screenshot_location": screenshot_location,
            "specifications": specifications or {}
        }

        # One JSON file beside every evidence image.
        json_path = None
        if image_path is not None:
            json_path = image_path.with_suffix(".json")
            json_path.write_text(
                json.dumps(payload, indent=4),
                encoding="utf-8"
            )

        with self.csv_path.open("a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
            writer.writerow({
                "cam_no": payload["cam_no"],
                "mode": payload["mode"],
                "timestamp": payload["timestamp"],
                "event": payload["event"],
                "screenshot_location": payload["screenshot_location"],
                "specifications": json.dumps(
                    payload["specifications"],
                    separators=(",", ":")
                )
            })

        return payload, image_path, json_path
