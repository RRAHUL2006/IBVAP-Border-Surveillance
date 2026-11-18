# Mode 2 — Automatic 50-Image Face Registration

## New workflow

1. Open `dashboard.py`.
2. Click `MODE 2 - FACE RECOGNITION`.
3. Click `CAPTURE 50 IMAGES + TRAIN`.
4. Enter the person's name.
5. The webcam opens automatically.
6. Keep the person's face visible and look at the camera.
7. The system automatically captures 50 face crops.
8. LBPH training starts automatically.
9. A `Training completed` message appears.
10. Mode 2 can then be run using video, webcam or RTSP.

## Stored data

```text
face_data/
└── PersonName/
    ├── 001.jpg
    ├── ...
    └── 050.jpg

models/
├── face_lbph.yml
└── face_labels.json
```

## Recognition display

Known person:

`PersonName | AUTHORISED`

Unknown person:

`UNKNOWN | NOT AUTHORISED`

The current recognizer is OpenCV LBPH. Its threshold is a recognition distance threshold, not a calibrated probability.

Mode 2 captures 150 face images automatically from the webcam.
