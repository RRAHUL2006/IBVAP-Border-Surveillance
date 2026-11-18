# ============================================================
# ANPR SYSTEM
# YOLO License Plate Detection + PaddleOCR GPU Recognition
#
# GPU:
#   YOLO        -> PyTorch CUDA -> RTX 4050
#   PaddleOCR   -> PaddlePaddle GPU -> RTX 4050
#
# IMPORTANT:
#   torch is imported BEFORE paddleocr to reduce Windows
#   CUDA/cuDNN DLL conflicts.
# ============================================================

import os
import re
import csv
import argparse
import warnings
from collections import defaultdict, Counter
from datetime import datetime

# ============================================================
# IMPORTANT WINDOWS CUDA DLL WORKAROUND
# ============================================================

# Import torch BEFORE PaddleOCR.
# This can help with Windows CUDA/cuDNN DLL loading conflicts.
try:
    import torch
except Exception as e:
    torch = None
    print(f"[WARNING] Could not import PyTorch: {e}")

import cv2

# YOLO
from ultralytics import YOLO

# PaddleOCR
from paddleocr import PaddleOCR


# ============================================================
# CONFIGURATION
# ============================================================

DEFAULT_MODEL = (
    r"C:\Users\R RAHUL\OneDrive\Desktop\sih peoject"
    r"\anpr detection\best26s.pt"
)

# YOLO
DEFAULT_CONF = 0.40
DEFAULT_IOU = 0.45

# PaddleOCR
OCR_CONF_THRESHOLD = 0.50

# IMPORTANT:
# OCR is NOT run on every frame.
#
# Example:
#   OCR_INTERVAL = 5
#
# means OCR runs every 5th frame.
# This greatly reduces CPU/GPU workload.
OCR_INTERVAL = 5

# Number of OCR observations required before
# confirming a plate.
MIN_OBSERVATIONS = 5

# Minimum agreement ratio for temporal voting.
#
# Example:
# 5 observations:
# ABC123
# ABC123
# ABC123
# ABC128
# ABC123
#
# ABC123 = 4/5 = 0.80
#
# Since 0.80 > 0.60, it is accepted.
MIN_AGREEMENT = 0.60

# Tracking IoU threshold.
TRACK_IOU_THRESHOLD = 0.30

# Track can disappear for this many frames.
MAX_TRACK_MISSES = 15

# OCR resize factor.
OCR_SCALE = 3

# Maximum OCR history per track.
MAX_OCR_MEMORY = 30

# Output folders.
PLATE_FOLDER = "plate_snapshots"
OUTPUT_FOLDER = "output"

os.makedirs(PLATE_FOLDER, exist_ok=True)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)


# ============================================================
# ARGUMENTS
# ============================================================

parser = argparse.ArgumentParser(
    description="ANPR - YOLO License Plate Detection + PaddleOCR GPU"
)

parser.add_argument(
    "--video",
    required=True,
    help="Input video path"
)

parser.add_argument(
    "--model",
    default=DEFAULT_MODEL,
    help="YOLO license plate model"
)

parser.add_argument(
    "--conf",
    type=float,
    default=DEFAULT_CONF,
    help="YOLO confidence threshold"
)

parser.add_argument(
    "--ocr-conf",
    type=float,
    default=OCR_CONF_THRESHOLD,
    help="Minimum OCR confidence"
)

parser.add_argument(
    "--ocr-interval",
    type=int,
    default=OCR_INTERVAL,
    help="Run OCR every N frames"
)

parser.add_argument(
    "--min-observations",
    type=int,
    default=MIN_OBSERVATIONS,
    help="Minimum OCR observations before confirmation"
)

parser.add_argument(
    "--agreement",
    type=float,
    default=MIN_AGREEMENT,
    help="Minimum OCR agreement ratio"
)

parser.add_argument(
    "--display",
    action="store_true",
    help="Display annotated video"
)

parser.add_argument(
    "--no-display",
    action="store_true",
    help="Disable video display"
)

args = parser.parse_args()


# ============================================================
# VALIDATE ARGUMENTS
# ============================================================

if args.ocr_interval < 1:
    args.ocr_interval = 1

if args.min_observations < 1:
    args.min_observations = 1

if not 0.0 <= args.agreement <= 1.0:
    args.agreement = MIN_AGREEMENT


# ============================================================
# STARTUP
# ============================================================

print()
print("==============================================")
print("        ANPR SYSTEM STARTING")
print("==============================================")


# ============================================================
# GPU DIAGNOSTICS
# ============================================================

print()
print("GPU INFORMATION")
print("----------------------------------------------")

# PyTorch GPU
if torch is not None:

    try:
        print(f"[INFO] PyTorch version : {torch.__version__}")
        print(
            f"[INFO] CUDA available : "
            f"{torch.cuda.is_available()}"
        )

        if torch.cuda.is_available():

            print(
                f"[INFO] PyTorch CUDA   : "
                f"{torch.version.cuda}"
            )

            print(
                f"[INFO] GPU            : "
                f"{torch.cuda.get_device_name(0)}"
            )

            YOLO_DEVICE = 0

        else:

            print("[WARNING] PyTorch CUDA is not available.")
            YOLO_DEVICE = "cpu"

    except Exception as e:

        print(
            f"[WARNING] PyTorch GPU diagnostic failed: {e}"
        )

        YOLO_DEVICE = "cpu"

else:

    print("[WARNING] PyTorch unavailable.")
    YOLO_DEVICE = "cpu"


# Paddle GPU diagnostics
try:

    import paddle

    print(
        f"[INFO] PaddlePaddle   : "
        f"{paddle.__version__}"
    )

    paddle_cuda = paddle.is_compiled_with_cuda()

    print(
        f"[INFO] Paddle CUDA    : "
        f"{paddle_cuda}"
    )

    if paddle_cuda:

        try:

            print(
                f"[INFO] Paddle device  : "
                f"{paddle.device.get_device()}"
            )

        except Exception:

            pass

        PADDLE_DEVICE = "gpu:0"

    else:

        print(
            "[WARNING] PaddlePaddle was not compiled with CUDA."
        )

        PADDLE_DEVICE = "cpu"

except Exception as e:

    print(
        f"[WARNING] Paddle diagnostic failed: {e}"
    )

    PADDLE_DEVICE = "cpu"


print("----------------------------------------------")
print(
    f"[INFO] YOLO device    : {YOLO_DEVICE}"
)
print(
    f"[INFO] Paddle device  : {PADDLE_DEVICE}"
)
print("----------------------------------------------")


# ============================================================
# LOAD YOLO
# ============================================================

print()
print(f"[INFO] YOLO model: {args.model}")

if not os.path.exists(args.model):

    raise FileNotFoundError(
        f"\nYOLO model not found:\n{args.model}\n"
        "Please check the model path."
    )


model = YOLO(args.model)

print("[OK] YOLO model loaded")


# ============================================================
# LOAD PADDLE OCR
# ============================================================

print()
print("[INFO] Loading PaddleOCR...")

try:
    ocr = PaddleOCR(
    lang="en",
    device="cpu"
)
    PADDLE_DEVICE = "cpu"
    print("[OK] PaddleOCR running on CPU")

    print(
        f"[OK] PaddleOCR loaded on {PADDLE_DEVICE}"
    )

except Exception as e:

    print()
    print("==============================================")
    print("[ERROR] PaddleOCR initialization failed")
    print("==============================================")
    print(e)
    print()
    print(
        "[IMPORTANT] If this is a Windows WinError 127 "
        "cuDNN error, the problem is the Paddle CUDA "
        "DLL environment, not the ANPR code."
    )
    print()
    raise


# ============================================================
# VIDEO VALIDATION
# ============================================================

if not os.path.exists(args.video):

    raise FileNotFoundError(
        f"\nInput video not found:\n{args.video}"
    )


cap = cv2.VideoCapture(args.video)

if not cap.isOpened():

    raise RuntimeError(
        f"Could not open video:\n{args.video}"
    )


# ============================================================
# VIDEO INFORMATION
# ============================================================

fps = cap.get(cv2.CAP_PROP_FPS)

if fps <= 0:
    fps = 25.0

width = int(
    cap.get(cv2.CAP_PROP_FRAME_WIDTH)
)

height = int(
    cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
)

total_frames = int(
    cap.get(cv2.CAP_PROP_FRAME_COUNT)
)

duration = (
    total_frames / fps
    if fps > 0
    else 0
)


print()
print("==============================================")
print("VIDEO INFORMATION")
print("==============================================")
print(f"Resolution : {width} x {height}")
print(f"FPS        : {fps:.2f}")
print(f"Frames     : {total_frames}")
print(f"Duration   : {duration:.2f} seconds")
print("==============================================")
print()


# ============================================================
# OUTPUT VIDEO
# ============================================================

timestamp = datetime.now().strftime(
    "%Y%m%d_%H%M%S"
)

output_video = os.path.join(
    OUTPUT_FOLDER,
    f"anpr_output_{timestamp}.mp4"
)

csv_file = os.path.join(
    OUTPUT_FOLDER,
    f"anpr_results_{timestamp}.csv"
)


fourcc = cv2.VideoWriter_fourcc(
    *"mp4v"
)

out = cv2.VideoWriter(
    output_video,
    fourcc,
    fps,
    (width, height)
)

if not out.isOpened():

    raise RuntimeError(
        "Could not create output video."
    )


# ============================================================
# CSV
# ============================================================

csv_fp = open(
    csv_file,
    "w",
    newline="",
    encoding="utf-8"
)

csv_writer = csv.writer(csv_fp)

csv_writer.writerow(
    [
        "timestamp",
        "frame_no",
        "time_s",
        "track_id",
        "plate_text",
        "yolo_conf",
        "ocr_conf",
        "x1",
        "y1",
        "x2",
        "y2",
        "snapshot"
    ]
)


# ============================================================
# TRACK STRUCTURE
# ============================================================

tracks = {}

next_track_id = 0


# ============================================================
# PLATE MEMORY
# ============================================================

plate_memory = defaultdict(list)

plate_confidence_memory = defaultdict(list)

# Latest valid OCR result for immediate on-screen display.
latest_ocr_text = defaultdict(str)
latest_ocr_confidence = defaultdict(float)

confirmed_plates = set()

track_last_seen = {}


# ============================================================
# HELPER: IOU
# ============================================================

def calculate_iou(box_a, box_b):

    x1 = max(
        box_a[0],
        box_b[0]
    )

    y1 = max(
        box_a[1],
        box_b[1]
    )

    x2 = min(
        box_a[2],
        box_b[2]
    )

    y2 = min(
        box_a[3],
        box_b[3]
    )

    intersection_width = max(
        0,
        x2 - x1
    )

    intersection_height = max(
        0,
        y2 - y1
    )

    intersection = (
        intersection_width *
        intersection_height
    )

    area_a = (
        max(
            0,
            box_a[2] - box_a[0]
        )
        *
        max(
            0,
            box_a[3] - box_a[1]
        )
    )

    area_b = (
        max(
            0,
            box_b[2] - box_b[0]
        )
        *
        max(
            0,
            box_b[3] - box_b[1]
        )
    )

    union = (
        area_a +
        area_b -
        intersection
    )

    if union <= 0:

        return 0.0

    return intersection / union


# ============================================================
# HELPER: CLEAN OCR TEXT
# ============================================================

def clean_plate_text(text):

    if not text:

        return ""

    text = str(text).upper()

    # Remove spaces.
    text = text.replace(" ", "")

    # Remove hyphens and separators.
    text = text.replace("-", "")

    # Keep only A-Z and 0-9.
    text = re.sub(
        r"[^A-Z0-9]",
        "",
        text
    )

    return text


# ============================================================
# HELPER: OCR CORRECTION
# ============================================================

def correct_common_ocr_errors(text):

    if not text:

        return ""

    text = text.upper()

    # Conservative corrections only.
    #
    # Do NOT globally replace:
    # O -> 0
    # I -> 1
    # Z -> 2
    #
    # because Indian registration numbers contain
    # both letters and numbers.

    text = text.replace(
        "—",
        "-"
    )

    text = text.replace(
        "_",
        ""
    )

    return text


# ============================================================
# HELPER: PLATE FORMAT CHECK
# ============================================================

def looks_like_plate(text):

    if not text:

        return False

    text = clean_plate_text(text)

    # Basic Indian registration plate length.
    if len(text) < 6:

        return False

    if len(text) > 12:

        return False

    has_letter = bool(
        re.search(
            r"[A-Z]",
            text
        )
    )

    has_number = bool(
        re.search(
            r"[0-9]",
            text
        )
    )

    if not has_letter:

        return False

    if not has_number:

        return False

    return True


# ============================================================
# HELPER: PREPROCESS PLATE
# ============================================================

def preprocess_plate(plate):

    if plate is None:

        return None

    if plate.size == 0:

        return None

    # Add border.
    plate = cv2.copyMakeBorder(
        plate,
        10,
        10,
        10,
        10,
        cv2.BORDER_REPLICATE
    )

    # Resize.
    plate = cv2.resize(
        plate,
        None,
        fx=OCR_SCALE,
        fy=OCR_SCALE,
        interpolation=cv2.INTER_CUBIC
    )

    # Grayscale.
    gray = cv2.cvtColor(
        plate,
        cv2.COLOR_BGR2GRAY
    )

    # CLAHE.
    clahe = cv2.createCLAHE(
        clipLimit=2.0,
        tileGridSize=(8, 8)
    )

    gray = clahe.apply(gray)

    # Mild blur.
    gray = cv2.GaussianBlur(
        gray,
        (3, 3),
        0
    )

    # Convert back to BGR.
    processed = cv2.cvtColor(
        gray,
        cv2.COLOR_GRAY2BGR
    )

    return processed


# ============================================================
# HELPER: SAFE FLOAT
# ============================================================

def safe_float(value):

    try:

        return float(value)

    except Exception:

        return 0.0


# ============================================================
# HELPER: EXTRACT OCR TEXT
# ============================================================

def extract_ocr_text(result):

    texts = []

    confidences = []

    if result is None:

        return "", 0.0

    # --------------------------------------------------------
    # Recursive parser
    # --------------------------------------------------------

    def parse_object(obj):

        if obj is None:

            return

        # Dictionary.
        if isinstance(obj, dict):

            # PaddleOCR 3.x format.
            rec_texts = obj.get(
                "rec_texts",
                None
            )

            rec_scores = obj.get(
                "rec_scores",
                None
            )

            if rec_texts is not None:

                if isinstance(
                    rec_texts,
                    (list, tuple)
                ):

                    for text in rec_texts:

                        if text:

                            texts.append(
                                str(text)
                            )

                else:

                    if rec_texts:

                        texts.append(
                            str(rec_texts)
                        )

            if rec_scores is not None:

                if isinstance(
                    rec_scores,
                    (list, tuple)
                ):

                    for score in rec_scores:

                        confidences.append(
                            safe_float(score)
                        )

                else:

                    confidences.append(
                        safe_float(
                            rec_scores
                        )
                    )

            # Older format keys.
            for key in [
                "text",
                "texts"
            ]:

                value = obj.get(
                    key,
                    None
                )

                if value:

                    if isinstance(
                        value,
                        (list, tuple)
                    ):

                        for item in value:

                            if item:

                                texts.append(
                                    str(item)
                                )

                    else:

                        texts.append(
                            str(value)
                        )

            for key in [
                "score",
                "scores",
                "rec_score"
            ]:

                value = obj.get(
                    key,
                    None
                )

                if value is not None:

                    if isinstance(
                        value,
                        (list, tuple)
                    ):

                        for item in value:

                            confidences.append(
                                safe_float(item)
                            )

                    else:

                        confidences.append(
                            safe_float(value)
                        )

            # Parse nested values too.
            for value in obj.values():

                if isinstance(
                    value,
                    (
                        dict,
                        list,
                        tuple
                    )
                ):

                    parse_object(value)

            return

        # List / tuple.
        if isinstance(
            obj,
            (list, tuple)
        ):

            # Older PaddleOCR structure:
            #
            # [
            #   [
            #      [box, [text, score]],
            #      ...
            #   ]
            # ]

            if (
                len(obj) == 2
                and isinstance(
                    obj[1],
                    (list, tuple)
                )
                and len(obj[1]) >= 2
                and isinstance(
                    obj[1][0],
                    str
                )
            ):

                texts.append(
                    str(obj[1][0])
                )

                confidences.append(
                    safe_float(
                        obj[1][1]
                    )
                )

                return

            for item in obj:

                parse_object(item)

            return

        # PaddleOCR result object.
        #
        # PaddleOCR 3.x may return OCRResult-like
        # objects that behave differently from dicts.

        try:

            if hasattr(
                obj,
                "json"
            ):

                json_data = obj.json

                if callable(
                    json_data
                ):

                    json_data = json_data()

                parse_object(
                    json_data
                )

                return

        except Exception:

            pass

        # Object attributes.
        try:

            if hasattr(
                obj,
                "rec_texts"
            ):

                rec_texts = obj.rec_texts

                if rec_texts is not None:

                    if isinstance(
                        rec_texts,
                        (list, tuple)
                    ):

                        for text in rec_texts:

                            if text:

                                texts.append(
                                    str(text)
                                )

                    elif rec_texts:

                        texts.append(
                            str(rec_texts)
                        )

            if hasattr(
                obj,
                "rec_scores"
            ):

                rec_scores = obj.rec_scores

                if rec_scores is not None:

                    if isinstance(
                        rec_scores,
                        (list, tuple)
                    ):

                        for score in rec_scores:

                            confidences.append(
                                safe_float(score)
                            )

                    else:

                        confidences.append(
                            safe_float(
                                rec_scores
                            )
                        )

        except Exception:

            pass


    # Parse.
    try:

        parse_object(result)

    except Exception as e:

        print(
            f"[OCR PARSE WARNING] {e}"
        )


    # --------------------------------------------------------
    # Remove duplicate text entries.
    # --------------------------------------------------------

    cleaned_texts = []

    for text in texts:

        if not text:

            continue

        text = str(text).strip()

        if text:

            cleaned_texts.append(
                text
            )


    if not cleaned_texts:

        return "", 0.0


    # Combine multiple OCR text lines.
    combined_text = "".join(
        cleaned_texts
    )


    # Average confidence.
    if confidences:

        confidence = (
            sum(confidences)
            /
            len(confidences)
        )

    else:

        confidence = 0.0


    return (
        combined_text,
        confidence
    )


# ============================================================
# HELPER: STABLE PLATE
# ============================================================

def get_stable_plate(track_id):

    values = plate_memory.get(
        track_id,
        []
    )

    if len(values) < args.min_observations:

        return "", 0.0


    counter = Counter(values)

    final_text, count = (
        counter.most_common(1)[0]
    )


    agreement = (
        count /
        len(values)
    )


    if agreement < args.agreement:

        return "", 0.0


    confidence_values = []

    for text, conf in zip(
        plate_memory[track_id],
        plate_confidence_memory[
            track_id
        ]
    ):

        if text == final_text:

            confidence_values.append(
                conf
            )


    if confidence_values:

        avg_conf = (
            sum(
                confidence_values
            )
            /
            len(
                confidence_values
            )
        )

    else:

        avg_conf = 0.0


    return (
        final_text,
        avg_conf
    )


# ============================================================
# MAIN PROCESSING LOOP
# ============================================================

frame_no = 0

print(
    "[INFO] Processing video..."
)

print(
    f"[INFO] OCR interval: "
    f"every {args.ocr_interval} frames"
)

print(
    f"[INFO] OCR minimum confidence: "
    f"{args.ocr_conf}"
)

print(
    "[INFO] Press Q to stop."
)

print()


try:

    while True:

        ret, frame = cap.read()

        if not ret:

            break


        frame_no += 1


        current_time = (
            frame_no /
            fps
        )


        # ====================================================
        # YOLO PLATE DETECTION
        # ====================================================

        try:

            results = model(
                frame,
                conf=args.conf,
                iou=DEFAULT_IOU,
                device=0,
                verbose=False
            )

        except Exception as e:

            print(
                f"[YOLO ERROR] {e}"
            )

            continue


        detections = []


        if (
            results
            and
            results[0].boxes is not None
        ):

            for box in results[0].boxes:

                try:

                    xyxy = (
                        box
                        .xyxy[0]
                        .detach()
                        .cpu()
                        .numpy()
                    )


                    x1, y1, x2, y2 = map(
                        int,
                        xyxy
                    )


                    yolo_conf = float(
                        box
                        .conf[0]
                        .detach()
                        .cpu()
                        .item()
                    )


                    # Clamp coordinates.
                    x1 = max(
                        0,
                        min(
                            x1,
                            width - 1
                        )
                    )

                    y1 = max(
                        0,
                        min(
                            y1,
                            height - 1
                        )
                    )

                    x2 = max(
                        0,
                        min(
                            x2,
                            width - 1
                        )
                    )

                    y2 = max(
                        0,
                        min(
                            y2,
                            height - 1
                        )
                    )


                    if (
                        x2 <= x1
                        or
                        y2 <= y1
                    ):

                        continue


                    detections.append(
                        (
                            [
                                x1,
                                y1,
                                x2,
                                y2
                            ],
                            yolo_conf
                        )
                    )


                except Exception:

                    continue


        # ====================================================
        # TRACKING
        # ====================================================

        new_tracks = {}

        used_track_ids = set()


        for bbox, yolo_conf in detections:

            best_id = None

            best_iou = 0.0


            for track_id, track_data in tracks.items():

                if track_id in used_track_ids:

                    continue


                old_bbox = (
                    track_data["bbox"]
                )


                score = calculate_iou(
                    bbox,
                    old_bbox
                )


                if (
                    score >
                    TRACK_IOU_THRESHOLD
                    and
                    score >
                    best_iou
                ):

                    best_iou = score

                    best_id = track_id


            # New track.
            if best_id is None:

                best_id = next_track_id

                next_track_id += 1


            new_tracks[best_id] = {

                "bbox": bbox,

                "conf": yolo_conf
            }


            used_track_ids.add(
                best_id
            )


            track_last_seen[
                best_id
            ] = frame_no


        # ====================================================
        # REMOVE OLD TRACKS
        # ====================================================

        old_ids = []


        for track_id in tracks:

            last_seen = (
                track_last_seen.get(
                    track_id,
                    frame_no
                )
            )


            if (
                frame_no -
                last_seen
                >
                MAX_TRACK_MISSES
            ):

                old_ids.append(
                    track_id
                )


        for track_id in old_ids:

            tracks.pop(
                track_id,
                None
            )


            plate_memory.pop(
                track_id,
                None
            )


            plate_confidence_memory.pop(
                track_id,
                None
            )

            latest_ocr_text.pop(
                track_id,
                None
            )

            latest_ocr_confidence.pop(
                track_id,
                None
            )


            track_last_seen.pop(
                track_id,
                None
            )


        tracks = new_tracks


        # ====================================================
        # OCR DECISION
        # ====================================================

        run_ocr_this_frame = (
            frame_no %
            args.ocr_interval
            == 0
        )


        # ====================================================
        # PROCESS EACH PLATE
        # ====================================================

        for track_id, track_data in tracks.items():

            x1, y1, x2, y2 = (
                track_data["bbox"]
            )


            yolo_conf = (
                track_data["conf"]
            )


            # ------------------------------------------------
            # CROP PLATE
            # ------------------------------------------------

            crop = frame[
                y1:y2,
                x1:x2
            ]


            if crop.size == 0:

                continue


            # ------------------------------------------------
            # OCR
            # ------------------------------------------------

            if run_ocr_this_frame:

                processed = (
                    preprocess_plate(
                        crop
                    )
                )


                if processed is not None:

                    try:

                        # PaddleOCR 3.x.
                        ocr_result = (
                            ocr.predict(
                                processed
                            )
                        )

                    except AttributeError:

                        # Older compatibility.
                        ocr_result = (
                            ocr.ocr(
                                processed
                            )
                        )

                    except Exception as e:

                        print(
                            f"[OCR ERROR] "
                            f"Track {track_id}: "
                            f"{e}"
                        )

                        ocr_result = None


                    if ocr_result is not None:

                        raw_text, ocr_conf = (
                            extract_ocr_text(
                                ocr_result
                            )
                        )


                        text = (
                            clean_plate_text(
                                raw_text
                            )
                        )


                        text = (
                            correct_common_ocr_errors(
                                text
                            )
                        )


                        # ------------------------------------
                        # OCR FILTER
                        # ------------------------------------

                        if (
                            text
                            and
                            ocr_conf
                            >=
                            args.ocr_conf
                            and
                            looks_like_plate(
                                text
                            )
                        ):

                            # Store the newest valid OCR reading immediately.
                            latest_ocr_text[track_id] = text
                            latest_ocr_confidence[track_id] = ocr_conf

                            plate_memory[
                                track_id
                            ].append(
                                text
                            )


                            plate_confidence_memory[
                                track_id
                            ].append(
                                ocr_conf
                            )


                            # Keep memory bounded.
                            if (
                                len(
                                    plate_memory[
                                        track_id
                                    ]
                                )
                                >
                                MAX_OCR_MEMORY
                            ):

                                plate_memory[
                                    track_id
                                ] = (
                                    plate_memory[
                                        track_id
                                    ][
                                        -MAX_OCR_MEMORY:
                                    ]
                                )


                                plate_confidence_memory[
                                    track_id
                                ] = (
                                    plate_confidence_memory[
                                        track_id
                                    ][
                                        -MAX_OCR_MEMORY:
                                    ]
                                )


        # ====================================================
        # DRAW ALL TRACKS
        # ====================================================

        for track_id, track_data in tracks.items():

            x1, y1, x2, y2 = (
                track_data["bbox"]
            )


            yolo_conf = (
                track_data["conf"]
            )


            # Get stable plate.
            final_text, stable_conf = (
                get_stable_plate(
                    track_id
                )
            )

            # Display the latest OCR result immediately. If enough
            # observations agree, use the temporally confirmed result.
            display_text = final_text or latest_ocr_text.get(track_id, "")
            display_conf = stable_conf if final_text else latest_ocr_confidence.get(track_id, 0.0)

            # ------------------------------------------------
            # COLOR + LABEL
            # ------------------------------------------------

            if final_text:

                # Green = confirmed plate.
                color = (
                    0,
                    255,
                    0
                )

            elif display_text:

                # Yellow = OCR read a plate, but temporal confirmation
                # has not been reached yet.
                color = (
                    0,
                    255,
                    255
                )

            else:

                color = (
                    0,
                    255,
                    255
                )

            if display_text:
                label = (
                    f"{display_text} "
                    f"| OCR {display_conf:.2f}"
                )
            else:
                label = (
                    f"Plate "
                    f"| YOLO {yolo_conf:.2f}"
                )


            # ------------------------------------------------
            # BOX
            # ------------------------------------------------

            cv2.rectangle(
                frame,
                (x1, y1),
                (x2, y2),
                color,
                2
            )


            # ------------------------------------------------
            # TRACK ID
            # ------------------------------------------------

            cv2.putText(
                frame,
                f"ID: {track_id}",
                (
                    x1,
                    max(
                        20,
                        y1 - 35
                    )
                ),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                color,
                2
            )


            # ------------------------------------------------
            # PLATE NUMBER ABOVE THE BOUNDING BOX
            # ------------------------------------------------

            text_y = max(28, y1 - 12)

            if display_text:
                (tw, th), baseline = cv2.getTextSize(
                    label,
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.75,
                    2
                )

                cv2.rectangle(
                    frame,
                    (max(0, x1), max(0, text_y - th - baseline - 6)),
                    (min(width - 1, x1 + tw + 10), min(height - 1, text_y + 4)),
                    (0, 0, 0),
                    -1
                )

            cv2.putText(
                frame,
                label,
                (x1 + 5, text_y),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.75,
                color,
                2,
                cv2.LINE_AA
            )


            # =================================================
            # CONFIRMED PLATE
            # =================================================

            if (
                final_text
                and
                final_text
                not in
                confirmed_plates
            ):

                confirmed_plates.add(
                    final_text
                )


                # ---------------------------------------------
                # SAFE DIRECTORY NAME
                # ---------------------------------------------

                safe_text = re.sub(
                    r"[^A-Z0-9_-]",
                    "_",
                    final_text
                )


                plate_dir = os.path.join(
                    PLATE_FOLDER,
                    safe_text
                )


                os.makedirs(
                    plate_dir,
                    exist_ok=True
                )


                # ---------------------------------------------
                # SNAPSHOT
                # ---------------------------------------------

                snapshot_name = (
                    f"{safe_text}_"
                    f"{timestamp}_"
                    f"frame_{frame_no}.jpg"
                )


                snapshot_path = os.path.join(
                    plate_dir,
                    snapshot_name
                )


                cv2.imwrite(
                    snapshot_path,
                    crop
                )


                # ---------------------------------------------
                # VIDEO TIMESTAMP
                # ---------------------------------------------

                hours = int(
                    current_time //
                    3600
                )

                minutes = int(
                    (
                        current_time %
                        3600
                    ) //
                    60
                )

                seconds = (
                    current_time
                    %
                    60
                )


                video_time = (
                    f"{hours:02d}:"
                    f"{minutes:02d}:"
                    f"{seconds:06.3f}"
                )


                # ---------------------------------------------
                # CSV
                # ---------------------------------------------

                csv_writer.writerow(
                    [
                        video_time,
                        frame_no,
                        f"{current_time:.3f}",
                        track_id,
                        final_text,
                        f"{yolo_conf:.4f}",
                        f"{stable_conf:.4f}",
                        x1,
                        y1,
                        x2,
                        y2,
                        snapshot_path
                    ]
                )


                csv_fp.flush()


                # ---------------------------------------------
                # TERMINAL
                # ---------------------------------------------

                print()
                print(
                    "=============================================="
                )

                print(
                    "[CONFIRMED PLATE]"
                )

                print(
                    f"Plate      : {final_text}"
                )

                print(
                    f"Track ID   : {track_id}"
                )

                print(
                    f"YOLO Conf  : {yolo_conf:.3f}"
                )

                print(
                    f"OCR Conf   : {stable_conf:.3f}"
                )

                print(
                    f"Frame      : {frame_no}"
                )

                print(
                    f"Time       : "
                    f"{current_time:.2f}s"
                )

                print(
                    f"Snapshot   : "
                    f"{snapshot_path}"
                )

                print(
                    "=============================================="
                )


        # ====================================================
        # TOP STATUS
        # ====================================================

        cv2.putText(
            frame,
            f"ANPR | Frame: {frame_no}/{total_frames}",
            (20, 35),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.75,
            (0, 255, 255),
            2
        )


        cv2.putText(
            frame,
            f"Confirmed Plates: "
            f"{len(confirmed_plates)}",
            (20, 70),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (0, 255, 255),
            2
        )


        cv2.putText(
            frame,
            f"YOLO: GPU | OCR: "
            f"{PADDLE_DEVICE}",
            (20, 105),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.60,
            (0, 255, 255),
            2
        )


        cv2.putText(
            frame,
            f"OCR every {args.ocr_interval} frames",
            (20, 135),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (255, 255, 255),
            2
        )


        # ====================================================
        # WRITE OUTPUT
        # ====================================================

        out.write(frame)


        # ====================================================
        # DISPLAY
        # ====================================================

        if not args.no_display:

            cv2.imshow(
                "ANPR - License Plate Recognition",
                frame
            )


            key = (
                cv2.waitKey(1)
                &
                0xFF
            )


            if key == ord("q"):

                print(
                    "\n[INFO] Stopped by user."
                )

                break


finally:

    # ========================================================
    # CLEANUP
    # ========================================================

    cap.release()

    out.release()

    csv_fp.close()

    cv2.destroyAllWindows()


# ============================================================
# FINAL SUMMARY
# ============================================================

print()
print(
    "=============================================="
)

print(
    "          ANPR PROCESSING COMPLETE"
)

print(
    "=============================================="
)

print(
    f"Total confirmed plates : "
    f"{len(confirmed_plates)}"
)

print(
    f"Output video           : "
    f"{output_video}"
)

print(
    f"CSV results            : "
    f"{csv_file}"
)

print(
    f"Plate snapshots        : "
    f"{PLATE_FOLDER}/"
)

print(
    "=============================================="
)


if confirmed_plates:

    print()
    print(
        "Detected plates:"
    )

    for plate in sorted(
        confirmed_plates
    ):

        print(
            f"  ✓ {plate}"
        )

else:

    print()
    print(
        "[WARNING] No plates were confirmed."
    )

    print(
        "Try:"
    )

    print(
        "  --conf 0.25"
    )

    print(
        "  --ocr-conf 0.30"
    )