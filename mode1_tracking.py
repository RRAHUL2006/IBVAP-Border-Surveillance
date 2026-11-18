import argparse
import json
import time
from pathlib import Path
from datetime import datetime

import cv2
import torch
from ultralytics import YOLO


# COCO classes used by YOLO26m
PERSON = 0
BICYCLE = 1
CAR = 2
MOTORCYCLE = 3
BUS = 5
TRUCK = 7

TRACK_CLASSES = {
    PERSON: "person",
    BICYCLE: "bicycle",
    CAR: "car",
    MOTORCYCLE: "motorcycle",
    BUS: "bus",
    TRUCK: "truck",
}

VEHICLE_CLASS_IDS = {BICYCLE, CAR, MOTORCYCLE, BUS, TRUCK}


def choose_source():
    print("\n========== IBVAP MODE 1 ==========")
    print("PERSON & VEHICLE TRACKING")
    print("==================================")
    print("1. Person test video")
    print("2. Vehicle test video")
    print("3. Enter another video path")
    print("4. Webcam")
    print("5. RTSP / IP camera")
    print("0. Exit")

    while True:
        choice = input("\nSelect input source: ").strip()

        if choice == "1":
            return r"D:\Downloads\WhatsApp Video 2026-08-25 at 1.19.19 PM.mp4"

        if choice == "2":
            return r"C:\Users\R RAHUL\OneDrive\Desktop\park\WhatsApp Video 2025-11-21 at 11.56.09 AM.mp4"

        if choice == "3":
            path = input("Enter video path: ").strip().strip('"')
            return path

        if choice == "4":
            index = input("Enter webcam index [0]: ").strip()
            return int(index) if index else 0

        if choice == "5":
            return input("Enter RTSP/IP camera URL: ").strip().strip('"')

        if choice == "0":
            return None

        print("Invalid choice. Please select 0-5.")


class Mode1Tracker:
    def __init__(
        self,
        model_path="yolo26m.pt",
        conf=0.35,
        iou=0.5,
        imgsz=960,
        tracker="bytetrack.yaml",
        device=None,
        output_dir="outputs/mode1",
        save_video=True,
        display=True,
        max_det=100,
    ):
        self.model_path = model_path
        self.conf = conf
        self.iou = iou
        self.imgsz = imgsz
        self.tracker = tracker
        self.device = device if device is not None else (0 if torch.cuda.is_available() else "cpu")
        self.output_dir = Path(output_dir)
        self.save_video = save_video
        self.display = display
        self.max_det = max_det

        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.model = YOLO(self.model_path)

        self.total_seen_ids = set()
        self.first_seen = {}
        self.last_seen = {}
        self.previous_centers = {}
        self.counts = {name: 0 for name in TRACK_CLASSES.values()}
        self.event_file = None
        self.video_writer = None

    def reset_state(self):
        self.total_seen_ids.clear()
        self.first_seen.clear()
        self.last_seen.clear()
        self.previous_centers.clear()
        self.counts = {name: 0 for name in TRACK_CLASSES.values()}

    def create_event(self, frame_no, track_id, class_name, confidence, bbox, center):
        now = datetime.now().isoformat(timespec="milliseconds")
        return {
            "event_type": "object_tracking",
            "timestamp": now,
            "mode": "person_vehicle_tracking",
            "frame_no": frame_no,
            "track_id": int(track_id),
            "object_type": class_name,
            "confidence": round(float(confidence), 4),
            "bbox": {
                "x1": int(bbox[0]),
                "y1": int(bbox[1]),
                "x2": int(bbox[2]),
                "y2": int(bbox[3]),
            },
            "center": {"x": int(center[0]), "y": int(center[1])},
        }

    def draw_detection(self, frame, bbox, track_id, class_name, confidence):
        x1, y1, x2, y2 = map(int, bbox)
        label = f"{class_name} | ID {track_id} | {confidence:.2f}"

        cv2.rectangle(frame, (x1, y1), (x2, y2), (255, 255, 255), 2)

        (tw, th), _ = cv2.getTextSize(
            label, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2
        )
        cv2.rectangle(frame, (x1, max(0, y1 - th - 10)), (x1 + tw + 8, y1), (0, 0, 0), -1)
        cv2.putText(
            frame,
            label,
            (x1 + 4, y1 - 6),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )

    def draw_dashboard(self, frame, fps, frame_no):
        vehicle_total = sum(
            self.counts[name]
            for name in ("bicycle", "car", "motorcycle", "bus", "truck")
        )

        lines = [
            f"IBVAP MODE 1 | YOLO26m + ByteTrack",
            f"FPS: {fps:.1f} | Frame: {frame_no}",
            f"Persons: {self.counts['person']}",
            f"Vehicles: {vehicle_total}",
            f"Cars: {self.counts['car']}  Motorcycles: {self.counts['motorcycle']}",
            f"Bus: {self.counts['bus']}  Truck: {self.counts['truck']}",
        ]

        x, y = 15, 30
        for i, line in enumerate(lines):
            yy = y + i * 27
            cv2.putText(
                frame,
                line,
                (x, yy),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.65,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )

    def run(self, source):
        self.reset_state()

        cap = cv2.VideoCapture(source)
        if not cap.isOpened():
            raise RuntimeError(f"Could not open source: {source}")

        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 1280
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 720
        fps_source = cap.get(cv2.CAP_PROP_FPS)
        if not fps_source or fps_source <= 1:
            fps_source = 25.0

        source_name = "webcam" if isinstance(source, int) else "camera_or_video"
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_video = self.output_dir / f"mode1_{source_name}_{timestamp}.mp4"
        output_jsonl = self.output_dir / f"mode1_events_{timestamp}.jsonl"

        if self.save_video:
            fourcc = cv2.VideoWriter_fourcc(*"mp4v")
            self.video_writer = cv2.VideoWriter(
                str(output_video), fourcc, fps_source, (width, height)
            )

        frame_no = 0
        last_time = time.perf_counter()

        try:
            with open(output_jsonl, "w", encoding="utf-8") as self.event_file:
                while True:
                    ok, frame = cap.read()
                    if not ok:
                        break

                    frame_no += 1
                    current_time = time.perf_counter()
                    elapsed = current_time - last_time
                    fps = 1.0 / elapsed if elapsed > 0 else 0.0
                    last_time = current_time

                    results = self.model.track(
                        frame,
                        persist=True,
                        tracker=self.tracker,
                        classes=list(TRACK_CLASSES.keys()),
                        conf=self.conf,
                        iou=self.iou,
                        imgsz=self.imgsz,
                        device=self.device,
                        max_det=self.max_det,
                        verbose=False,
                    )

                    result = results[0]

                    if result.boxes is not None and len(result.boxes) > 0:
                        boxes = result.boxes
                        xyxy = boxes.xyxy.cpu().numpy()
                        confs = boxes.conf.cpu().numpy()
                        classes = boxes.cls.cpu().numpy().astype(int)

                        if boxes.id is not None:
                            track_ids = boxes.id.cpu().numpy().astype(int)
                        else:
                            track_ids = [-1] * len(xyxy)

                        for bbox, conf, cls_id, track_id in zip(
                            xyxy, confs, classes, track_ids
                        ):
                            if cls_id not in TRACK_CLASSES:
                                continue

                            class_name = TRACK_CLASSES[cls_id]
                            x1, y1, x2, y2 = bbox
                            center = (
                                int((x1 + x2) / 2),
                                int((y1 + y2) / 2),
                            )

                            # Unique-ID counting: an ID is counted once.
                            if track_id >= 0:
                                if track_id not in self.total_seen_ids:
                                    self.total_seen_ids.add(track_id)
                                    self.counts[class_name] += 1
                                    self.first_seen[track_id] = frame_no

                                self.last_seen[track_id] = frame_no

                            event = self.create_event(
                                frame_no,
                                track_id,
                                class_name,
                                conf,
                                bbox,
                                center,
                            )
                            self.event_file.write(json.dumps(event) + "\n")

                            self.draw_detection(
                                frame, bbox, track_id, class_name, conf
                            )

                    self.draw_dashboard(frame, fps, frame_no)

                    if self.video_writer is not None:
                        self.video_writer.write(frame)

                    if self.display:
                        cv2.imshow("IBVAP - Mode 1 - Person & Vehicle Tracking", frame)
                        key = cv2.waitKey(1) & 0xFF

                        if key == ord("q") or key == 27:
                            print("Stopping...")
                            break
                        elif key == ord("p"):
                            cv2.waitKey(0)

        finally:
            cap.release()

            if self.video_writer is not None:
                self.video_writer.release()
                self.video_writer = None

            cv2.destroyAllWindows()

        print("\n========== MODE 1 COMPLETE ==========")
        print(f"Unique tracked persons: {self.counts['person']}")
        print(f"Unique tracked bicycles: {self.counts['bicycle']}")
        print(f"Unique tracked cars: {self.counts['car']}")
        print(f"Unique tracked motorcycles: {self.counts['motorcycle']}")
        print(f"Unique tracked buses: {self.counts['bus']}")
        print(f"Unique tracked trucks: {self.counts['truck']}")
        print(f"Unique vehicles: {sum(self.counts[n] for n in ('bicycle','car','motorcycle','bus','truck'))}")
        print(f"Events: {output_jsonl}")

        if self.save_video:
            print(f"Video:  {output_video}")


def parse_args():
    parser = argparse.ArgumentParser(
        description="IBVAP Mode 1 - Person & Vehicle Tracking"
    )

    parser.add_argument("--source", default=None, help="Video path, webcam index, or RTSP URL")
    parser.add_argument("--model", default="yolo26m.pt", help="YOLO model path")
    parser.add_argument("--conf", type=float, default=0.35)
    parser.add_argument("--iou", type=float, default=0.50)
    parser.add_argument("--imgsz", type=int, default=960)
    parser.add_argument("--tracker", default="bytetrack.yaml")
    parser.add_argument("--device", default=None, help="0 for GPU, cpu for CPU")
    parser.add_argument("--output-dir", default="outputs/mode1")
    parser.add_argument("--no-save", action="store_true")
    parser.add_argument("--no-display", action="store_true")
    return parser.parse_args()


def normalize_source(source):
    if source is None:
        return choose_source()

    if source.isdigit():
        return int(source)

    return source


def main():
    args = parse_args()

    source = normalize_source(args.source)
    if source is None:
        print("Exited.")
        return

    print("\nIBVAP Mode 1 starting...")
    print(f"Source : {source}")
    print(f"Model  : {args.model}")

    if torch.cuda.is_available():
        print(f"Device : CUDA - {torch.cuda.get_device_name(0)}")
    else:
        print("Device : CPU")

    tracker = Mode1Tracker(
        model_path=args.model,
        conf=args.conf,
        iou=args.iou,
        imgsz=args.imgsz,
        tracker=args.tracker,
        device=args.device,
        output_dir=args.output_dir,
        save_video=not args.no_save,
        display=not args.no_display,
    )

    tracker.run(source)


if __name__ == "__main__":
    main()
