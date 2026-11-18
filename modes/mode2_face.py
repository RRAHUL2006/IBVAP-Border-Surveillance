import os
import cv2
import json
import pickle
import time
import numpy as np
from pathlib import Path

try:
    from insightface.app import FaceAnalysis
except ImportError:
    raise ImportError(
        "InsightFace is not installed.\n"
        "Run:\n"
        "pip install insightface onnxruntime-gpu opencv-python numpy"
    )

ROOT = Path(__file__).resolve().parent.parent
FACE_DIR = ROOT / "faces"
MODEL_DIR = ROOT / "models"
EMBEDDING_FILE = MODEL_DIR / "face_embeddings.pkl"

FACE_DIR.mkdir(parents=True, exist_ok=True)
MODEL_DIR.mkdir(parents=True, exist_ok=True)

FACE_DET_SIZE = (640, 640)

# Recognition threshold.
# Higher = stricter recognition.
FACE_MATCH_THRESHOLD = 0.45

# Number of registration samples.
DEFAULT_SAMPLE_COUNT = 150

# Prevent repeated events for the same person.
EVENT_INTERVAL = 2.0


def cosine_similarity(a, b):
    a = np.asarray(a, dtype=np.float32)
    b = np.asarray(b, dtype=np.float32)

    na = np.linalg.norm(a)
    nb = np.linalg.norm(b)

    if na == 0 or nb == 0:
        return 0.0

    return float(np.dot(a, b) / (na * nb))


def normalize_embedding(embedding):
    embedding = np.asarray(embedding, dtype=np.float32)
    norm = np.linalg.norm(embedding)

    if norm == 0:
        return embedding

    return embedding / norm


def create_face_app():
    """
    Load InsightFace Buffalo_L.

    CUDA is preferred automatically.
    CPU is used as fallback.
    """

    providers = []

    try:
        import onnxruntime as ort

        available = ort.get_available_providers()

        if "CUDAExecutionProvider" in available:
            providers.append("CUDAExecutionProvider")

        providers.append("CPUExecutionProvider")

    except Exception:
        providers = ["CPUExecutionProvider"]

    print("\n========================================")
    print("IBVAP FACE RECOGNITION")
    print("Model: InsightFace Buffalo_L")
    print("========================================")
    print("ONNX providers:", providers)

    app = FaceAnalysis(
        name="buffalo_l",
        providers=providers
    )

    ctx_id = 0 if "CUDAExecutionProvider" in providers else -1

    app.prepare(
        ctx_id=ctx_id,
        det_size=FACE_DET_SIZE
    )

    print("Buffalo_L loaded successfully.")
    print(
        "Execution:",
        "GPU" if ctx_id == 0 else "CPU"
    )
    print("========================================\n")

    return app


_FACE_APP = None


def get_face_app():
    global _FACE_APP

    if _FACE_APP is None:
        _FACE_APP = create_face_app()

    return _FACE_APP


def load_embeddings():
    if not EMBEDDING_FILE.exists():
        return {}

    try:
        with open(EMBEDDING_FILE, "rb") as f:
            data = pickle.load(f)

        if not isinstance(data, dict):
            return {}

        return data

    except Exception as e:
        print("Could not load face embeddings:", e)
        return {}


def save_embeddings(data):
    MODEL_DIR.mkdir(parents=True, exist_ok=True)

    temp_file = EMBEDDING_FILE.with_suffix(".tmp")

    with open(temp_file, "wb") as f:
        pickle.dump(data, f)

    os.replace(temp_file, EMBEDDING_FILE)


def detect_faces(frame):
    app = get_face_app()

    if frame is None or frame.size == 0:
        return []

    try:
        faces = app.get(frame)
        return faces
    except Exception as e:
        print("Face detection error:", e)
        return []


def get_embedding(face):
    """
    Return normalized Buffalo_L embedding.
    """

    embedding = getattr(face, "embedding", None)

    if embedding is None:
        return None

    return normalize_embedding(embedding)


def largest_face(faces):
    if not faces:
        return None

    def area(face):
        box = face.bbox.astype(int)

        x1, y1, x2, y2 = box

        return max(0, x2 - x1) * max(0, y2 - y1)

    return max(faces, key=area)


def clean_name(name):
    name = str(name).strip()

    allowed = []

    for c in name:
        if c.isalnum() or c in " _-":
            allowed.append(c)

    name = "".join(allowed)

    return name.strip()


def capture_face_samples(
    name,
    sample_count=DEFAULT_SAMPLE_COUNT,
    camera_index=0
):
    """
    Capture face samples using webcam.

    The images are stored under:

        faces/
            PERSON_NAME/
                001.jpg
                002.jpg
                ...

    Buffalo_L is used later to create the embeddings.
    """

    name = clean_name(name)

    if not name:
        raise ValueError("Invalid person name.")

    person_dir = FACE_DIR / name
    person_dir.mkdir(parents=True, exist_ok=True)

    # Remove old samples.
    for file in person_dir.glob("*.jpg"):
        try:
            file.unlink()
        except Exception:
            pass

    print("\n========================================")
    print("FACE REGISTRATION")
    print("Person:", name)
    print("Samples:", sample_count)
    print("Model: Buffalo_L")
    print("========================================")

    cap = cv2.VideoCapture(camera_index)

    if not cap.isOpened():
        raise RuntimeError(
            f"Could not open webcam index {camera_index}."
        )

    app = get_face_app()

    count = 0
    last_capture = 0.0

    window = "IBVAP - FACE REGISTRATION"

    while count < sample_count:

        ok, frame = cap.read()

        if not ok:
            break

        display = frame.copy()

        faces = []

        try:
            faces = app.get(frame)
        except Exception:
            faces = []

        selected = largest_face(faces)

        if selected is not None:

            box = selected.bbox.astype(int)

            x1, y1, x2, y2 = box

            x1 = max(0, x1)
            y1 = max(0, y1)
            x2 = min(frame.shape[1], x2)
            y2 = min(frame.shape[0], y2)

            cv2.rectangle(
                display,
                (x1, y1),
                (x2, y2),
                (0, 255, 0),
                2
            )

            cv2.putText(
                display,
                "FACE DETECTED",
                (x1, max(25, y1 - 10)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 255, 0),
                2
            )

            now = time.time()

            # Small delay between samples.
            if now - last_capture >= 0.08:
                # Save a padded face crop so Buffalo_L can reliably
                # detect the face again during embedding generation.
                bw = max(1, x2 - x1)
                bh = max(1, y2 - y1)
                pad_x = int(bw * 0.25)
                pad_y = int(bh * 0.35)

                sx1 = max(0, x1 - pad_x)
                sy1 = max(0, y1 - pad_y)
                sx2 = min(frame.shape[1], x2 + pad_x)
                sy2 = min(frame.shape[0], y2 + pad_y)

                crop = frame[sy1:sy2, sx1:sx2]

                if (
                    crop is not None
                    and crop.size > 0
                    and crop.shape[0] >= 60
                    and crop.shape[1] >= 60
                ):
                    count += 1
                    filename = person_dir / f"{count:03d}.jpg"
                    cv2.imwrite(str(filename), crop)
                    last_capture = now

                    last_capture = now

        else:

            cv2.putText(
                display,
                "NO FACE DETECTED",
                (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 0, 255),
                2
            )

        cv2.putText(
            display,
            f"Person: {name}",
            (20, 80),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (255, 255, 255),
            2
        )

        cv2.putText(
            display,
            f"Captured: {count}/{sample_count}",
            (20, 115),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (255, 255, 255),
            2
        )

        cv2.putText(
            display,
            "Press Q to cancel",
            (20, 150),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (255, 255, 255),
            2
        )

        cv2.imshow(window, display)

        key = cv2.waitKey(1) & 0xFF

        if key in (ord("q"), ord("Q"), 27):
            break

    cap.release()

    try:
        cv2.destroyWindow(window)
    except Exception:
        cv2.destroyAllWindows()

    print(
        f"Captured {count}/{sample_count} images for {name}"
    )

    if count < 10:
        raise RuntimeError(
            f"Only {count} usable face images were captured. "
            "Please register the person again."
        )

    # Automatically create Buffalo_L embeddings.
    images, people = build_face_database()

    print(
        f"Face database updated: "
        f"{images} images, {people} people"
    )

    return name, count


def build_face_database():
    """
    Create the Buffalo_L embedding database from all
    registered face images.
    """

    app = get_face_app()

    database = {}

    total_images = 0

    people_dirs = [
        p for p in FACE_DIR.iterdir()
        if p.is_dir()
    ]

    for person_dir in sorted(people_dirs):

        person_name = person_dir.name

        embeddings = []

        image_files = []

        for ext in ("*.jpg", "*.jpeg", "*.png"):
            image_files.extend(person_dir.glob(ext))

        for image_path in sorted(image_files):

            image = cv2.imread(str(image_path))

            if image is None:
                continue

            try:
                faces = app.get(image)
            except Exception:
                continue

            face = largest_face(faces)

            if face is None:
                continue

            embedding = get_embedding(face)

            if embedding is None:
                continue

            embeddings.append(embedding)
            total_images += 1

        if not embeddings:
            print(
                f"WARNING: No valid face embeddings for {person_name}"
            )
            continue

        # Average all embeddings for the person.
        mean_embedding = np.mean(
            np.stack(embeddings),
            axis=0
        )

        mean_embedding = normalize_embedding(
            mean_embedding
        )

        database[person_name] = {
            "embedding": mean_embedding,
            "samples": len(embeddings)
        }

        print(
            f"Registered: {person_name} "
            f"({len(embeddings)} embeddings)"
        )

    save_embeddings(database)

    if not database:
        raise RuntimeError(
            "No valid Buffalo_L face embeddings could be created. "
            "The 150 images were captured, but Buffalo_L could not "
            "redetect a face in the saved samples. "
            "Please register again after this fix."
        )

    return total_images, len(database)


def recognize_face(face, database):
    """
    Compare one detected face against the registered
    Buffalo_L embeddings.
    """

    embedding = get_embedding(face)

    if embedding is None:
        return {
            "name": "UNKNOWN",
            "similarity": 0.0,
            "authorized": False
        }

    best_name = "UNKNOWN"
    best_similarity = -1.0

    for person_name, data in database.items():

        stored_embedding = data.get("embedding")

        if stored_embedding is None:
            continue

        similarity = cosine_similarity(
            embedding,
            stored_embedding
        )

        if similarity > best_similarity:
            best_similarity = similarity
            best_name = person_name

    authorized = (
        best_similarity >= FACE_MATCH_THRESHOLD
        and best_name != "UNKNOWN"
    )

    if not authorized:
        best_name = "UNKNOWN"

    return {
        "name": best_name,
        "similarity": float(max(0.0, best_similarity)),
        "authorized": authorized
    }


class Mode2FaceProcessor:

    def __init__(
        self,
        threshold=FACE_MATCH_THRESHOLD
    ):

        self.threshold = float(threshold)

        self.last_events = []

        self.last_seen = {}

        self.database = load_embeddings()

        if not self.database:
            print(
                "WARNING: Face database is empty."
            )
        else:
            print(
                f"Loaded {len(self.database)} registered people."
            )

        self.app = get_face_app()

    def reload_database(self):
        self.database = load_embeddings()

    def process(self, frame):

        self.last_events = []

        if frame is None:
            return frame

        # Detect all faces.
        try:
            faces = self.app.get(frame)
        except Exception as e:
            print("Buffalo_L detection error:", e)
            return frame

        output = frame.copy()

        if not faces:
            cv2.putText(
                output,
                "NO FACE",
                (20, 35),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 0, 255),
                2
            )

            return output

        # If database changed after processor creation,
        # reload it.
        if not self.database and EMBEDDING_FILE.exists():
            self.reload_database()

        for face_index, face in enumerate(faces):

            box = face.bbox.astype(int)

            x1, y1, x2, y2 = box

            x1 = max(0, x1)
            y1 = max(0, y1)
            x2 = min(frame.shape[1] - 1, x2)
            y2 = min(frame.shape[0] - 1, y2)

            result = recognize_face(
                face,
                self.database
            )

            name = result["name"]
            similarity = result["similarity"]
            authorized = result["authorized"]

            percentage = similarity * 100.0

            if authorized:

                label = (
                    f"{name} | "
                    f"{percentage:.1f}% | AUTHORIZED"
                )

                box_color = (0, 200, 0)

                event_name = "AUTHORIZED_PERSON"

            else:

                label = (
                    f"UNKNOWN | "
                    f"{percentage:.1f}% | UNAUTHORIZED"
                )

                box_color = (0, 0, 255)

                event_name = "UNAUTHORIZED_PERSON"

            cv2.rectangle(
                output,
                (x1, y1),
                (x2, y2),
                box_color,
                3
            )

            text_y = max(30, y1 - 10)

            cv2.rectangle(
                output,
                (x1, max(0, text_y - 28)),
                (
                    min(
                        output.shape[1] - 1,
                        x1 + 430
                    ),
                    text_y + 5
                ),
                box_color,
                -1
            )

            cv2.putText(
                output,
                label,
                (x1 + 5, text_y),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (255, 255, 255),
                2,
                cv2.LINE_AA
            )

            # Face number.
            cv2.putText(
                output,
                f"Face {face_index + 1}",
                (x1, y2 + 22 if y2 + 22 < output.shape[0] else y2 - 5),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                box_color,
                2
            )

            # Generate event with a cooldown.
            event_key = (
                event_name,
                name if authorized else "UNKNOWN"
            )

            now = time.time()

            previous = self.last_seen.get(
                event_key,
                0
            )

            if now - previous >= EVENT_INTERVAL:

                self.last_seen[event_key] = now

                event = {
                    "event": event_name,
                    "person_name": name,
                    "authorized": bool(authorized),
                    "face_index": face_index + 1,
                    "similarity": round(
                        similarity,
                        4
                    ),
                    "confidence": round(
                        percentage,
                        2
                    ),
                    "match_threshold": self.threshold,
                    "bbox": {
                        "x1": int(x1),
                        "y1": int(y1),
                        "x2": int(x2),
                        "y2": int(y2)
                    }
                }

                self.last_events.append(event)

        # Overall face counter.
        cv2.putText(
            output,
            f"FACES: {len(faces)}",
            (20, 35),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (255, 255, 255),
            2,
            cv2.LINE_AA
        )

        authorized_count = 0
        unauthorized_count = 0

        for face in faces:

            result = recognize_face(
                face,
                self.database
            )

            if result["authorized"]:
                authorized_count += 1
            else:
                unauthorized_count += 1

        cv2.putText(
            output,
            f"AUTHORIZED: {authorized_count}",
            (20, 70),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (0, 255, 0),
            2,
            cv2.LINE_AA
        )

        cv2.putText(
            output,
            f"UNAUTHORIZED: {unauthorized_count}",
            (20, 105),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (0, 0, 255),
            2,
            cv2.LINE_AA
        )

        return output


if __name__ == "__main__":

    print("Testing Buffalo_L face recognition...")

    app = get_face_app()

    print("Buffalo_L is working.")

    database = load_embeddings()

    print(
        "Registered people:",
        list(database.keys())
    )
