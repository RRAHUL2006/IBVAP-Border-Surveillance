import re
import cv2
import torch
from collections import Counter, defaultdict
from ultralytics import YOLO
from paddleocr import PaddleOCR


class Mode3ANPRProcessor:
    """License plate detection using the project's newly trained YOLO model.

    PaddleOCR is used only after a plate crop is detected. Multiple OCR
    observations are temporally voted so a single bad OCR frame does not
    immediately become the authoritative plate number.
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
        self.conf = conf
        self.ocr_conf = ocr_conf
        self.ocr_interval = max(1, ocr_interval)
        self.min_observations = max(1, min_observations)
        self.agreement = agreement
        self.device = 0 if torch.cuda.is_available() else "cpu"
        self.model = YOLO(self.model_path)

        import paddle
        paddle_device = "gpu:0" if paddle.is_compiled_with_cuda() else "cpu"
        try:
            self.ocr = PaddleOCR(lang="en", device=paddle_device)
        except Exception:
            self.ocr = PaddleOCR(lang="en", device="cpu")
            paddle_device = "cpu"
        self.paddle_device = paddle_device

        self.tracks = {}
        self.next_id = 0
        self.history = defaultdict(list)
        self.confirmed = set()
        self.confirmed_by_track = {}

    @staticmethod
    def iou(a, b):
        x1 = max(a[0], b[0])
        y1 = max(a[1], b[1])
        x2 = min(a[2], b[2])
        y2 = min(a[3], b[3])
        iw = max(0, x2 - x1)
        ih = max(0, y2 - y1)
        inter = iw * ih
        aa = max(0, a[2] - a[0]) * max(0, a[3] - a[1])
        bb = max(0, b[2] - b[0]) * max(0, b[3] - b[1])
        union = aa + bb - inter
        return inter / union if union > 0 else 0.0

    @staticmethod
    def clean(s):
        return re.sub(
            r"[^A-Z0-9]",
            "",
            str(s).upper().replace(" ", "").replace("-", ""),
        )

    @classmethod
    def looks_like_plate(cls, s):
        s = cls.clean(s)
        return (
            6 <= len(s) <= 12
            and bool(re.search(r"[A-Z]", s))
            and bool(re.search(r"[0-9]", s))
        )

    @staticmethod
    def preprocess_variants(img):
        if img is None or img.size == 0:
            return []

        img = cv2.copyMakeBorder(
            img, 10, 10, 10, 10, cv2.BORDER_REPLICATE
        )
        img = cv2.resize(
            img, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC
        )
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        gray = clahe.apply(gray)

        variants = [
            cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR),
            cv2.cvtColor(
                cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1],
                cv2.COLOR_GRAY2BGR,
            ),
            cv2.cvtColor(
                cv2.adaptiveThreshold(
                    gray,
                    255,
                    cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                    cv2.THRESH_BINARY,
                    31,
                    7,
                ),
                cv2.COLOR_GRAY2BGR,
            ),
        ]
        return variants

    @staticmethod
    def parse_ocr(result):
        texts, scores = [], []

        def rec(o):
            if o is None:
                return
            if isinstance(o, dict):
                rt = o.get("rec_texts")
                rs = o.get("rec_scores")
                if rt is not None:
                    texts.extend(
                        [str(x) for x in rt]
                        if isinstance(rt, (list, tuple))
                        else [str(rt)]
                    )
                if rs is not None:
                    scores.extend(
                        [float(x) for x in rs]
                        if isinstance(rs, (list, tuple))
                        else [float(rs)]
                    )
                for v in o.values():
                    if isinstance(v, (dict, list, tuple)):
                        rec(v)
            elif isinstance(o, (list, tuple)):
                if (
                    len(o) == 2
                    and isinstance(o[1], (list, tuple))
                    and len(o[1]) >= 2
                    and isinstance(o[1][0], str)
                ):
                    texts.append(str(o[1][0]))
                    try:
                        scores.append(float(o[1][1]))
                    except Exception:
                        pass
                    return
                for x in o:
                    rec(x)
            else:
                try:
                    if hasattr(o, "json"):
                        j = o.json() if callable(o.json) else o.json
                        rec(j)
                        return
                except Exception:
                    pass
                try:
                    if hasattr(o, "rec_texts"):
                        rt = o.rec_texts
                        texts.extend(
                            [str(x) for x in rt]
                            if isinstance(rt, (list, tuple))
                            else [str(rt)]
                        )
                    if hasattr(o, "rec_scores"):
                        rs = o.rec_scores
                        scores.extend(
                            [float(x) for x in rs]
                            if isinstance(rs, (list, tuple))
                            else [float(rs)]
                        )
                except Exception:
                    pass

        rec(result)
        texts = [t.strip() for t in texts if t and str(t).strip()]
        return "".join(texts), (sum(scores) / len(scores) if scores else 0.0)

    def _ocr_crop(self, crop):
        best_text, best_conf = "", 0.0
        for variant in self.preprocess_variants(crop):
            try:
                result = self.ocr.predict(variant)
            except Exception:
                try:
                    result = self.ocr.ocr(variant)
                except Exception:
                    continue
            text, conf = self.parse_ocr(result)
            text = self.clean(text)
            if self.looks_like_plate(text) and conf > best_conf:
                best_text, best_conf = text, conf
        return best_text, best_conf

    def stable(self, tid):
        vals = self.history.get(tid, [])
        if len(vals) < self.min_observations:
            return "", 0.0
        text, n = Counter([x[0] for x in vals]).most_common(1)[0]
        if n / len(vals) < self.agreement:
            return "", 0.0
        cs = [c for t, c in vals if t == text]
        return text, sum(cs) / len(cs) if cs else 0.0

    def process(self, frame, frame_no):
        self.last_events = []
        results = self.model(
            frame,
            conf=self.conf,
            device=self.device,
            verbose=False,
        )

        dets = []
        if results and results[0].boxes is not None:
            for b in results[0].boxes:
                xy = b.xyxy[0].detach().cpu().numpy()
                x1, y1, x2, y2 = map(int, xy)
                c = float(b.conf[0].detach().cpu().item())
                dets.append(([x1, y1, x2, y2], c))

        new = {}
        used = set()
        for box, c in dets:
            best = -1
            best_i = 0.0
            for tid, d in self.tracks.items():
                if tid in used:
                    continue
                score = self.iou(box, d["box"])
                if score > 0.30 and score > best_i:
                    best_i = score
                    best = tid
            if best < 0:
                best = self.next_id
                self.next_id += 1
            new[best] = {"box": box, "conf": c}
            used.add(best)
        self.tracks = new

        out = frame.copy()
        for tid, d in self.tracks.items():
            x1, y1, x2, y2 = d["box"]
            c = d["conf"]

            if frame_no % self.ocr_interval == 0:
                crop = frame[max(0, y1):max(0, y2), max(0, x1):max(0, x2)]
                text, oc = self._ocr_crop(crop)
                if text and oc >= self.ocr_conf:
                    self.history[tid].append((text, oc))
                    self.history[tid] = self.history[tid][-30:]

            final, fc = self.stable(tid)
            color = (0, 255, 0) if final else (0, 255, 255)
            cv2.rectangle(out, (x1, y1), (x2, y2), color, 2)
            label = (
                f"{final} | OCR {fc:.2f}"
                if final
                else f"Plate | YOLO {c:.2f}"
            )
            cv2.putText(
                out,
                label,
                (x1, max(25, y1 - 10)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.62,
                color,
                2,
                cv2.LINE_AA,
            )
            cv2.putText(
                out,
                f"ID: {tid}",
                (x1, max(25, y1 - 35)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.52,
                color,
                2,
                cv2.LINE_AA,
            )

            if final and final not in self.confirmed:
                self.last_events.append({
                    "event": "PLATE_DETECTED",
                    "plate_number": final,
                    "yolo_confidence": round(float(c), 4),
                    "ocr_confidence": round(float(fc), 4),
                    "track_id": tid,
                    "vehicle_type": "vehicle",
                    "confidence": round(float(c), 4),
                    "bbox": [x1, y1, x2, y2],
                    "model": self.model_path,
                    "ocr_engine": "PaddleOCR",
                })
                self.confirmed.add(final)
                self.confirmed_by_track[tid] = final

        cv2.putText(
            out,
            "IBVAP MODE 3 | ANPR + NEW PLATE MODEL + PaddleOCR",
            (15, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (0, 255, 255),
            2,
        )
        cv2.putText(
            out,
            f"Confirmed plates: {len(self.confirmed)}",
            (15, 60),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.60,
            (0, 255, 255),
            2,
        )
        cv2.putText(
            out,
            f"YOLO: {'GPU' if self.device == 0 else 'CPU'} | PaddleOCR: {self.paddle_device}",
            (15, 88),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.52,
            (0, 255, 255),
            2,
        )
        return out
