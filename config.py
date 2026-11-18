from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = PROJECT_ROOT / "outputs" / "mode1"

# Main object-detection model
MODEL_PATH = PROJECT_ROOT / "yolo26m.pt"

# Newly trained license-plate detector used by Mode 3.
PLATE_MODEL_PATH = PROJECT_ROOT / "models" / "license_plate_best.pt"

CONFIDENCE = 0.35
IOU = 0.50
IMAGE_SIZE = 960
TRACKER = "bytetrack.yaml"
DEVICE = None

# Mode 3
PLATE_CONFIDENCE = 0.40
PLATE_OCR_CONFIDENCE = 0.50
PLATE_OCR_INTERVAL = 5
PLATE_MIN_OBSERVATIONS = 5
PLATE_OCR_AGREEMENT = 0.60
