# IBVAP Modes 1-3 Integrated Dashboard (v2)

This package integrates:
- Mode 1: YOLO26m + ByteTrack person/vehicle tracking
- Mode 2: OpenCV LBPH face recognition with local enrollment folders
- Mode 3: User-supplied YOLO plate detector + PaddleOCR
- One Tkinter dashboard with all three mode buttons
- MP4/video, webcam, and RTSP input selection
- Evidence screenshots saved every 5 seconds while a mode runs

## Important
The dashboard now displays the processed live frame INSIDE the dashboard rather than only launching a separate OpenCV window.

## Paths
The package expects yolo26m.pt beside dashboard.py.
Put your ANPR .pt models into anpr_detection/.

## Run
From the extracted folder:
powershell
& "C:\Users\R RAHUL\AppData\Local\Programs\Python\Python310\python.exe" dashboard.py

## Mode 2
Put authorized reference images under:
face_data\Person_A\*.jpg
face_data\Person_B\*.jpg

Then choose Mode 2. The first run can train the LBPH model.

This prototype is for authorized, controlled use. LBPH output is a recognition distance-derived score, not a calibrated probability.

## Evidence
evidence\mode_1\YYYYMMDD\...
evidence\mode_2\YYYYMMDD\...
evidence\mode_3\YYYYMMDD\...

This is the base integration. PostgreSQL, the common event engine, alerts/email, zones, speed/direction, RAG, and Mode 4 are intentionally not yet included.


## Mode 2 workflow

Click `MODE 2 - FACE RECOGNITION`.

You will now get two separate actions:

1. `TRAIN / UPDATE FACE DATABASE`
2. `RUN WITH VIDEO / WEBCAM / RTSP`

Create authorized face folders first:

```text
face_data/
├── Person_A/
│   ├── 001.jpg
│   ├── 002.jpg
│   └── 003.jpg
└── Person_B/
    ├── 001.jpg
    ├── 002.jpg
    └── 003.jpg
```

Then click `TRAIN / UPDATE FACE DATABASE`.

After successful training, click `RUN WITH VIDEO / WEBCAM / RTSP`.

If recognition is selected before training, the dashboard asks whether you want to train first. It no longer immediately fails with "No face images found" unless the user actually chooses training without putting images in `face_data`.


## Mode 2 automatic registration
Click Mode 2 -> `CAPTURE 50 IMAGES + TRAIN`, enter a name, and the webcam automatically captures 50 face samples and trains the local LBPH model. After completion, run recognition using video, webcam, or RTSP. Known faces display `NAME | AUTHORISED`; unknown faces display `UNKNOWN | NOT AUTHORISED`.


## Updated Mode 2

Mode 2 now registers a person by automatically capturing **150 face images** from webcam after entering the person's name. It then automatically trains the LBPH model.

## Evidence format

All meaningful events are stored under:

```text
evidence/
├── events.csv
├── EVENT_FORMAT_EXAMPLE.json
└── CAM-01/
    ├── vehicle_tracking/
    ├── face_recognition/
    └── anpr/
```

Every saved evidence image has a companion JSON record. The CSV contains:

```text
cam_no,mode,timestamp,event,screenshot_location,specifications
```

The `specifications` column contains JSON so the CSV retains the requested structured format.


## Final six-table database/RAG integration
See `README_DB_RAG.md` and `database/schema.sql`. This build connects Modes 1–3 event generation to PostgreSQL, evidence, `event_documents`, pgvector semantic retrieval, FastAPI, and Ollama grounded answers.


## Mode 4
The dashboard includes Mode 4 for intrusion and loitering/security events using the same PostgreSQL/evidence/RAG pipeline.
