import re
import cv2
import torch

from collections import Counter, defaultdict
from ultralytics import YOLO
from paddleocr import PaddleOCR


class Mode3ANPRProcessor:
    """
    MODE 3 — ANPR + OCR

    Pipeline:

        Video Frame
            ↓
        YOLO License Plate Detection
            ↓
        Simple IoU Tracking
            ↓
        Plate Crop
            ↓
        OCR Preprocessing
            ↓
        PaddleOCR
            ↓
        OCR History
            ↓
        Stable Plate Voting
            ↓
        Confirmed Plate Event

    Features:
    - YOLO license plate detection
    - PaddleOCR recognition
    - CPU/GPU detection
    - OCR preprocessing variants
    - Temporal OCR history
    - Stable plate voting
    - Live OCR text
    - YOLO confidence
    - OCR confidence
    - Track ID
    - Confirmed plate events
    - FastAPI-compatible process(frame)
    """

    def __init__(
        self,
        model_path,
        conf=0.40,
        ocr_conf=0.50,
        ocr_interval=5,
        min_observations=5,
        agreement=0.60,
    ):

        self.model_path = str(model_path)

        self.conf = float(conf)

        self.ocr_conf = float(ocr_conf)

        self.ocr_interval = max(
            1,
            int(ocr_interval)
        )

        self.min_observations = max(
            1,
            int(min_observations)
        )

        self.agreement = float(
            agreement
        )

        # ====================================================
        # YOLO DEVICE
        # ====================================================

        if torch.cuda.is_available():

            self.device = 0

            print(
                "MODE 3 YOLO: CUDA GPU available"
            )

            try:
                print(
                    "MODE 3 GPU:",
                    torch.cuda.get_device_name(0)
                )
            except Exception:
                pass

        else:

            self.device = "cpu"

            print(
                "MODE 3 YOLO: CUDA not available, using CPU"
            )

        # ====================================================
        # LOAD YOLO MODEL
        # ====================================================

        print(
            f"MODE 3: Loading plate model: "
            f"{self.model_path}"
        )

        self.model = YOLO(
            self.model_path
        )

        print(
            "MODE 3: Plate YOLO model loaded."
        )

        # ====================================================
        # PADDLEOCR
        # ====================================================

        self.paddle_device = "cpu"

        try:

            import paddle

            if paddle.is_compiled_with_cuda():

                self.paddle_device = "gpu:0"

                print(
                    "MODE 3 PaddleOCR: CUDA available"
                )

                try:
                    print(
                        "MODE 3 Paddle GPU:",
                        paddle.device.cuda.get_device_name(0)
                    )
                except Exception:
                    pass

            else:

                print(
                    "MODE 3 PaddleOCR: CUDA not available"
                )

        except Exception as e:

            print(
                "MODE 3: Paddle device detection error:",
                e
            )

            self.paddle_device = "cpu"


        # ====================================================
        # CREATE PADDLEOCR
        # ====================================================

        try:

            self.ocr = PaddleOCR(
                lang="en",
                device=self.paddle_device
            )

            print(
                f"MODE 3: PaddleOCR running on "
                f"{self.paddle_device}"
            )

        except Exception as e:

            print(
                "MODE 3: PaddleOCR GPU initialization failed."
            )

            print(
                "Reason:",
                e
            )

            print(
                "MODE 3: Falling back to CPU."
            )

            self.paddle_device = "cpu"

            try:

                self.ocr = PaddleOCR(
                    lang="en",
                    device="cpu"
                )

            except Exception as cpu_error:

                raise RuntimeError(
                    "PaddleOCR could not be initialized.\n"
                    f"GPU error: {e}\n"
                    f"CPU error: {cpu_error}"
                )


        # ====================================================
        # TRACKING
        # ====================================================

        self.tracks = {}

        self.next_id = 0


        # ====================================================
        # OCR HISTORY
        # ====================================================

        self.history = defaultdict(list)


        # ====================================================
        # LIVE OCR
        # ====================================================

        self.live_ocr = {}

        self.live_ocr_conf = {}


        # ====================================================
        # CONFIRMED PLATES
        # ====================================================

        self.confirmed = set()

        self.confirmed_by_track = {}


        # ====================================================
        # REQUIRED BY FASTAPI PROCESSING WORKER
        # ====================================================

        self.last_events = []


        # ====================================================
        # FRAME COUNTER
        #
        # FastAPI calls process(frame), so we maintain
        # the frame number internally.
        # ====================================================

        self.frame_no = 0


    # ========================================================
    # IOU
    # ========================================================

    @staticmethod
    def iou(a, b):

        x1 = max(
            a[0],
            b[0]
        )

        y1 = max(
            a[1],
            b[1]
        )

        x2 = min(
            a[2],
            b[2]
        )

        y2 = min(
            a[3],
            b[3]
        )

        iw = max(
            0,
            x2 - x1
        )

        ih = max(
            0,
            y2 - y1
        )

        inter = (
            iw * ih
        )

        aa = (
            max(
                0,
                a[2] - a[0]
            )
            *
            max(
                0,
                a[3] - a[1]
            )
        )

        bb = (
            max(
                0,
                b[2] - b[0]
            )
            *
            max(
                0,
                b[3] - b[1]
            )
        )

        union = (
            aa
            +
            bb
            -
            inter
        )

        if union <= 0:
            return 0.0

        return (
            inter / union
        )


    # ========================================================
    # CLEAN OCR TEXT
    # ========================================================

    @staticmethod
    def clean(s):

        return re.sub(
            r"[^A-Z0-9]",
            "",
            str(s)
            .upper()
            .replace(
                " ",
                ""
            )
            .replace(
                "-",
                ""
            )
        )


    # ========================================================
    # PLATE FORMAT CHECK
    # ========================================================

    @classmethod
    def looks_like_plate(
        cls,
        s
    ):

        s = cls.clean(s)

        return (
            6 <= len(s) <= 12
            and bool(
                re.search(
                    r"[A-Z]",
                    s
                )
            )
            and bool(
                re.search(
                    r"[0-9]",
                    s
                )
            )
        )


    # ========================================================
    # OCR PREPROCESSING
    # ========================================================

    @staticmethod
    def preprocess_variants(
        img
    ):

        if (
            img is None
            or img.size == 0
        ):
            return []

        # ----------------------------------------------------
        # BORDER
        # ----------------------------------------------------

        img = cv2.copyMakeBorder(
            img,
            10,
            10,
            10,
            10,
            cv2.BORDER_REPLICATE
        )


        # ----------------------------------------------------
        # UPSCALE
        # ----------------------------------------------------

        img = cv2.resize(
            img,
            None,
            fx=3,
            fy=3,
            interpolation=cv2.INTER_CUBIC
        )


        # ----------------------------------------------------
        # GRAYSCALE
        # ----------------------------------------------------

        gray = cv2.cvtColor(
            img,
            cv2.COLOR_BGR2GRAY
        )


        # ----------------------------------------------------
        # CLAHE
        # ----------------------------------------------------

        clahe = cv2.createCLAHE(
            clipLimit=2.0,
            tileGridSize=(8, 8)
        )

        gray = clahe.apply(
            gray
        )


        # ----------------------------------------------------
        # VARIANT 1 — CLAHE
        # ----------------------------------------------------

        variant1 = cv2.cvtColor(
            gray,
            cv2.COLOR_GRAY2BGR
        )


        # ----------------------------------------------------
        # VARIANT 2 — OTSU
        # ----------------------------------------------------

        otsu = cv2.threshold(
            gray,
            0,
            255,
            cv2.THRESH_BINARY
            +
            cv2.THRESH_OTSU
        )[1]

        variant2 = cv2.cvtColor(
            otsu,
            cv2.COLOR_GRAY2BGR
        )


        # ----------------------------------------------------
        # VARIANT 3 — ADAPTIVE
        # ----------------------------------------------------

        adaptive = cv2.adaptiveThreshold(
            gray,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            31,
            7
        )

        variant3 = cv2.cvtColor(
            adaptive,
            cv2.COLOR_GRAY2BGR
        )


        return [
            variant1,
            variant2,
            variant3
        ]


    # ========================================================
    # PARSE PADDLE OCR
    # ========================================================

    @staticmethod
    def parse_ocr(
        result
    ):

        texts = []

        scores = []


        def rec(o):

            if o is None:
                return


            # ------------------------------------------------
            # DICTIONARY
            # ------------------------------------------------

            if isinstance(
                o,
                dict
            ):

                rt = o.get(
                    "rec_texts"
                )

                rs = o.get(
                    "rec_scores"
                )


                if rt is not None:

                    if isinstance(
                        rt,
                        (list, tuple)
                    ):

                        for x in rt:

                            if x is not None:
                                texts.append(
                                    str(x)
                                )

                    else:

                        texts.append(
                            str(rt)
                        )


                if rs is not None:

                    if isinstance(
                        rs,
                        (list, tuple)
                    ):

                        for x in rs:

                            try:

                                scores.append(
                                    float(x)
                                )

                            except Exception:
                                pass

                    else:

                        try:

                            scores.append(
                                float(rs)
                            )

                        except Exception:
                            pass


                for v in o.values():

                    if isinstance(
                        v,
                        (
                            dict,
                            list,
                            tuple
                        )
                    ):

                        rec(v)

                return


            # ------------------------------------------------
            # LIST / TUPLE
            # ------------------------------------------------

            if isinstance(
                o,
                (list, tuple)
            ):

                # Classic PaddleOCR:
                #
                # [
                #   bbox,
                #   ["ABC123", 0.95]
                # ]
                if (
                    len(o) == 2
                    and isinstance(
                        o[1],
                        (list, tuple)
                    )
                    and len(o[1]) >= 2
                    and isinstance(
                        o[1][0],
                        str
                    )
                ):

                    texts.append(
                        str(
                            o[1][0]
                        )
                    )

                    try:

                        scores.append(
                            float(
                                o[1][1]
                            )
                        )

                    except Exception:
                        pass

                    return


                for x in o:
                    rec(x)

                return


            # ------------------------------------------------
            # PADDLE RESULT OBJECT
            # ------------------------------------------------

            try:

                if hasattr(
                    o,
                    "json"
                ):

                    j = (
                        o.json()
                        if callable(
                            o.json
                        )
                        else o.json
                    )

                    rec(j)

                    return

            except Exception:
                pass


            # ------------------------------------------------
            # OBJECT ATTRIBUTES
            # ------------------------------------------------

            try:

                if hasattr(
                    o,
                    "rec_texts"
                ):

                    rt = o.rec_texts

                    if isinstance(
                        rt,
                        (list, tuple)
                    ):

                        for x in rt:

                            if x is not None:
                                texts.append(
                                    str(x)
                                )

                    elif rt is not None:

                        texts.append(
                            str(rt)
                        )


                if hasattr(
                    o,
                    "rec_scores"
                ):

                    rs = o.rec_scores

                    if isinstance(
                        rs,
                        (list, tuple)
                    ):

                        for x in rs:

                            try:

                                scores.append(
                                    float(x)
                                )

                            except Exception:
                                pass

                    elif rs is not None:

                        try:

                            scores.append(
                                float(rs)
                            )

                        except Exception:
                            pass

            except Exception:
                pass


        rec(result)


        texts = [
            t.strip()
            for t in texts
            if t
            and str(t).strip()
        ]


        avg_score = (
            sum(scores)
            /
            len(scores)
            if scores
            else 0.0
        )


        return (
            "".join(texts),
            avg_score
        )


    # ========================================================
    # OCR CROP
    # ========================================================

    def _ocr_crop(
        self,
        crop
    ):

        best_text = ""

        best_conf = 0.0


        variants = (
            self.preprocess_variants(
                crop
            )
        )


        for variant in variants:

            try:

                result = self.ocr.predict(
                    variant
                )

            except Exception:

                try:

                    result = self.ocr.ocr(
                        variant
                    )

                except Exception:

                    continue


            text, conf = (
                self.parse_ocr(
                    result
                )
            )


            text = self.clean(
                text
            )


            if (
                self.looks_like_plate(
                    text
                )
                and conf > best_conf
            ):

                best_text = text

                best_conf = conf


        return (
            best_text,
            best_conf
        )


    # ========================================================
    # STABLE OCR
    # ========================================================

    def stable(
        self,
        tid
    ):

        vals = self.history.get(
            tid,
            []
        )


        if len(vals) < self.min_observations:

            return (
                "",
                0.0
            )


        counts = Counter(
            [
                x[0]
                for x in vals
            ]
        )


        if not counts:

            return (
                "",
                0.0
            )


        text, n = (
            counts.most_common(1)[0]
        )


        agreement_ratio = (
            n
            /
            len(vals)
        )


        if (
            agreement_ratio
            <
            self.agreement
        ):

            return (
                "",
                0.0
            )


        confidences = [
            c
            for t, c in vals
            if t == text
        ]


        avg_conf = (
            sum(confidences)
            /
            len(confidences)
            if confidences
            else 0.0
        )


        return (
            text,
            avg_conf
        )


    # ========================================================
    # DRAW TEXT
    # ========================================================

    @staticmethod
    def draw_text_box(
        image,
        text,
        position,
        color,
        scale=0.55,
        thickness=2
    ):

        x, y = position

        font = (
            cv2.FONT_HERSHEY_SIMPLEX
        )


        (
            tw,
            th
        ), baseline = cv2.getTextSize(
            text,
            font,
            scale,
            thickness
        )


        bg_x1 = x - 5

        bg_y1 = (
            y
            -
            th
            -
            8
        )

        bg_x2 = (
            x
            +
            tw
            +
            5
        )

        bg_y2 = (
            y
            +
            baseline
            +
            3
        )


        cv2.rectangle(
            image,
            (
                bg_x1,
                bg_y1
            ),
            (
                bg_x2,
                bg_y2
            ),
            (0, 0, 0),
            -1
        )


        cv2.putText(
            image,
            text,
            (
                x,
                y
            ),
            font,
            scale,
            color,
            thickness,
            cv2.LINE_AA
        )


    # ========================================================
    # MAIN PROCESS
    # ========================================================

    def process(
        self,
        frame,
        frame_no=None
    ):
        """
        FastAPI calls:

            processor.process(frame)

        Therefore frame_no is optional.

        If frame_no is not provided, this method maintains
        its own internal frame counter.
        """

        # ----------------------------------------------------
        # FRAME NUMBER
        # ----------------------------------------------------

        if frame_no is None:

            self.frame_no += 1

            frame_no = self.frame_no

        else:

            self.frame_no = int(
                frame_no
            )


        # ----------------------------------------------------
        # RESET EVENTS
        # ----------------------------------------------------

        self.last_events = []


        # ====================================================
        # YOLO PLATE DETECTION
        # ====================================================

        try:

            results = self.model(
                frame,
                conf=self.conf,
                device=self.device,
                verbose=False
            )

        except Exception as e:

            raise RuntimeError(
                f"MODE 3 YOLO inference failed: {e}"
            )


        dets = []


        if (
            results
            and results[0].boxes
            is not None
        ):

            for b in results[0].boxes:

                xy = (
                    b.xyxy[0]
                    .detach()
                    .cpu()
                    .numpy()
                )


                x1, y1, x2, y2 = map(
                    int,
                    xy
                )


                c = float(
                    b.conf[0]
                    .detach()
                    .cpu()
                    .item()
                )


                # Clamp bounding box
                x1 = max(
                    0,
                    x1
                )

                y1 = max(
                    0,
                    y1
                )

                x2 = min(
                    frame.shape[1] - 1,
                    x2
                )

                y2 = min(
                    frame.shape[0] - 1,
                    y2
                )


                if (
                    x2 <= x1
                    or y2 <= y1
                ):
                    continue


                dets.append(
                    (
                        [
                            x1,
                            y1,
                            x2,
                            y2
                        ],
                        c
                    )
                )


        # ====================================================
        # SIMPLE IOU TRACKING
        # ====================================================

        new_tracks = {}

        used_tracks = set()


        for box, confidence in dets:

            best_track = -1

            best_iou = 0.0


            for tid, previous in (
                self.tracks.items()
            ):

                if tid in used_tracks:
                    continue


                score = self.iou(
                    box,
                    previous["box"]
                )


                if (
                    score > 0.30
                    and score > best_iou
                ):

                    best_iou = score

                    best_track = tid


            if best_track < 0:

                best_track = (
                    self.next_id
                )

                self.next_id += 1


            new_tracks[
                best_track
            ] = {

                "box": box,

                "conf": confidence
            }


            used_tracks.add(
                best_track
            )


        self.tracks = (
            new_tracks
        )


        # ====================================================
        # OUTPUT FRAME
        # ====================================================

        out = frame.copy()


        # ====================================================
        # PROCESS EACH PLATE
        # ====================================================

        for tid, detection in (
            self.tracks.items()
        ):

            x1, y1, x2, y2 = (
                detection["box"]
            )

            yolo_confidence = (
                detection["conf"]
            )


            # ------------------------------------------------
            # OCR
            # ------------------------------------------------

            if (
                frame_no
                %
                self.ocr_interval
                ==
                0
            ):

                crop = frame[
                    y1:y2,
                    x1:x2
                ]


                text, ocr_confidence = (
                    self._ocr_crop(
                        crop
                    )
                )


                if (
                    text
                    and
                    ocr_confidence
                    >=
                    self.ocr_conf
                ):

                    self.live_ocr[
                        tid
                    ] = text


                    self.live_ocr_conf[
                        tid
                    ] = ocr_confidence


                    self.history[
                        tid
                    ].append(
                        (
                            text,
                            ocr_confidence
                        )
                    )


                    # Keep recent history only
                    self.history[
                        tid
                    ] = (
                        self.history[
                            tid
                        ][-30:]
                    )


            # ------------------------------------------------
            # STABLE RESULT
            # ------------------------------------------------

            final_text, final_conf = (
                self.stable(
                    tid
                )
            )


            # ------------------------------------------------
            # LIVE RESULT
            # ------------------------------------------------

            live_text = (
                self.live_ocr.get(
                    tid,
                    ""
                )
            )


            live_conf = (
                self.live_ocr_conf.get(
                    tid,
                    0.0
                )
            )


            # ------------------------------------------------
            # BOX COLOR
            # ------------------------------------------------

            if final_text:

                box_color = (
                    0,
                    255,
                    0
                )

            elif live_text:

                box_color = (
                    0,
                    255,
                    255
                )

            else:

                box_color = (
                    0,
                    165,
                    255
                )


            # =================================================
            # PLATE BOX
            # =================================================

            cv2.rectangle(
                out,
                (
                    x1,
                    y1
                ),
                (
                    x2,
                    y2
                ),
                box_color,
                2
            )


            # =================================================
            # TRACK ID
            # =================================================

            self.draw_text_box(
                out,
                f"ID: {tid}",
                (
                    x1,
                    max(
                        25,
                        y1 - 45
                    )
                ),
                box_color,
                0.52,
                2
            )


            # =================================================
            # YOLO CONFIDENCE
            # =================================================

            self.draw_text_box(
                out,
                f"YOLO: {yolo_confidence:.2f}",
                (
                    x1,
                    max(
                        48,
                        y1 - 18
                    )
                ),
                box_color,
                0.50,
                2
            )


            # =================================================
            # OCR RESULT
            # =================================================

            if live_text:

                self.draw_text_box(
                    out,
                    f"OCR: {live_text}",
                    (
                        x1,
                        min(
                            out.shape[0] - 45,
                            y2 + 25
                        )
                    ),
                    (
                        0,
                        255,
                        255
                    ),
                    0.62,
                    2
                )


                self.draw_text_box(
                    out,
                    f"OCR CONF: {live_conf:.2f}",
                    (
                        x1,
                        min(
                            out.shape[0] - 18,
                            y2 + 50
                        )
                    ),
                    (
                        0,
                        255,
                        255
                    ),
                    0.50,
                    2
                )

            else:

                self.draw_text_box(
                    out,
                    "OCR: scanning...",
                    (
                        x1,
                        min(
                            out.shape[0] - 20,
                            y2 + 25
                        )
                    ),
                    (
                        0,
                        165,
                        255
                    ),
                    0.50,
                    2
                )


            # =================================================
            # CONFIRMED PLATE
            # =================================================

            if final_text:

                self.draw_text_box(
                    out,
                    f"CONFIRMED: {final_text}",
                    (
                        x1,
                        max(
                            75,
                            y1 - 70
                        )
                    ),
                    (
                        0,
                        255,
                        0
                    ),
                    0.62,
                    2
                )


                self.draw_text_box(
                    out,
                    f"CONF: {final_conf:.2f}",
                    (
                        x1,
                        max(
                            98,
                            y1 - 92
                        )
                    ),
                    (
                        0,
                        255,
                        0
                    ),
                    0.50,
                    2
                )


            # =================================================
            # GENERATE EVENT
            # =================================================

            if (
                final_text
                and
                final_text
                not in self.confirmed
            ):

                event = {

                    "event":
                        "PLATE_DETECTED",

                    "plate_number":
                        final_text,

                    "yolo_confidence":
                        round(
                            float(
                                yolo_confidence
                            ),
                            4
                        ),

                    "ocr_confidence":
                        round(
                            float(
                                final_conf
                            ),
                            4
                        ),

                    "track_id":
                        tid,

                    "vehicle_type":
                        "vehicle",

                    "confidence":
                        round(
                            float(
                                yolo_confidence
                            ),
                            4
                        ),

                    "bbox":
                        [
                            x1,
                            y1,
                            x2,
                            y2
                        ],

                    "frame_no":
                        frame_no,

                    "model":
                        self.model_path,

                    "ocr_engine":
                        "PaddleOCR",
                }


                self.last_events.append(
                    event
                )


                self.confirmed.add(
                    final_text
                )


                self.confirmed_by_track[
                    tid
                ] = final_text


        # ====================================================
        # HEADER
        # ====================================================

        cv2.putText(
            out,
            "IBVAP MODE 3 | ANPR + OCR",
            (
                15,
                30
            ),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (
                0,
                255,
                255
            ),
            2,
            cv2.LINE_AA
        )


        # ====================================================
        # CONFIRMED PLATE COUNT
        # ====================================================

        cv2.putText(
            out,
            f"Confirmed plates: {len(self.confirmed)}",
            (
                15,
                60
            ),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.60,
            (
                0,
                255,
                255
            ),
            2,
            cv2.LINE_AA
        )


        # ====================================================
        # DEVICE
        # ====================================================

        yolo_device_text = (
            "GPU"
            if self.device == 0
            else "CPU"
        )


        cv2.putText(
            out,
            (
                f"YOLO: {yolo_device_text}"
                f" | PaddleOCR: "
                f"{self.paddle_device}"
            ),
            (
                15,
                88
            ),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.52,
            (
                0,
                255,
                255
            ),
            2,
            cv2.LINE_AA
        )


        # ====================================================
        # LIVE OCR COUNT
        # ====================================================

        active_ocr = len(
            [
                value
                for value
                in self.live_ocr.values()
                if value
            ]
        )


        cv2.putText(
            out,
            f"Live OCR results: {active_ocr}",
            (
                15,
                115
            ),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.50,
            (
                0,
                255,
                255
            ),
            2,
            cv2.LINE_AA
        )


        # ====================================================
        # FRAME NUMBER
        # ====================================================

        cv2.putText(
            out,
            f"Frame: {frame_no}",
            (
                15,
                142
            ),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.48,
            (
                0,
                255,
                255
            ),
            2,
            cv2.LINE_AA
        )


        # ====================================================
        # RETURN ANNOTATED FRAME
        # ====================================================

        return out