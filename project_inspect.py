from pathlib import Path
import json
import re

ROOT = Path.cwd()

IGNORE_DIRS = {
    "node_modules",
    ".git",
    "__pycache__",
    ".venv",
    "venv",
    "env",
    ".idea",
    ".vscode",
    "dist",
    "build",
    "coverage",
    ".next",
    ".cache",
}

IMPORTANT_EXTENSIONS = {
    ".html",
    ".css",
    ".scss",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".py",
    ".json",
    ".txt",
    ".md",
    ".yml",
    ".yaml",
    ".sql",
}

IMPORTANT_FILENAMES = {
    "package.json",
    "requirements.txt",
    "requirements_all_modes.txt",
    "requirements_backend.txt",
    "requirements_mode1.txt",
    "vite.config.ts",
    "vite.config.js",
    "tailwind.config.js",
    "postcss.config.js",
    "docker-compose.yml",
    "Dockerfile",
}

# Don't inspect potentially huge/generated evidence/model files
SKIP_NAME_PATTERNS = [
    "_DETECTED_",
]

SKIP_DIR_PATTERNS = [
    "evidence",
    "node_modules",
    ".git",
    "__pycache__",
]


def should_skip_dir(path: Path):
    return any(part.lower() in {x.lower() for x in IGNORE_DIRS}
               for part in path.parts)


def should_skip_file(path: Path):
    name = path.name.lower()

    for pattern in SKIP_NAME_PATTERNS:
        if pattern.lower() in name:
            return True

    # Skip very large files
    try:
        if path.stat().st_size > 2 * 1024 * 1024:
            return True
    except:
        pass

    return False


def get_files():
    result = []

    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue

        relative = path.relative_to(ROOT)

        if should_skip_dir(relative.parent):
            continue

        if should_skip_file(path):
            continue

        if (
            path.suffix.lower() in IMPORTANT_EXTENSIONS
            or path.name in IMPORTANT_FILENAMES
        ):
            result.append(path)

    return sorted(result, key=lambda x: str(x).lower())


def file_info(path):
    try:
        size = path.stat().st_size
    except:
        size = 0

    return {
        "path": str(path.relative_to(ROOT)),
        "name": path.name,
        "extension": path.suffix,
        "size_bytes": size,
        "size_kb": round(size / 1024, 2),
    }


def read_text(path, max_chars=50000):
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
        return text[:max_chars]
    except Exception as e:
        return f"[READ ERROR] {e}"


def classify_file(path):
    name = path.name.lower()
    rel = str(path.relative_to(ROOT)).lower()

    if name in {"package.json"}:
        return "frontend dependency/config"

    if name.startswith("requirements"):
        return "python dependency/config"

    if "dashboard" in name:
        return "dashboard"

    if "event" in name:
        return "event handling"

    if "api" in rel:
        return "api"

    if "socket" in rel or "websocket" in rel:
        return "websocket"

    if "rabbit" in rel or "queue" in rel:
        return "message queue"

    if "database" in rel or "db" in rel:
        return "database"

    if path.suffix.lower() in {".tsx", ".jsx"}:
        return "frontend page/component"

    if path.suffix.lower() == ".py":
        return "backend/AI"

    if path.suffix.lower() == ".css":
        return "frontend styling"

    return "configuration/source"


def extract_connections(text):
    """
    Try to identify connection technologies from source code.
    This does NOT execute the code.
    """

    technologies = []

    patterns = {
        "Flask": r"\bfrom\s+flask\b|\bimport\s+flask\b",
        "FastAPI": r"\bfrom\s+fastapi\b|\bimport\s+fastapi\b",
        "WebSocket": r"websocket|WebSocket|socket\.io",
        "RabbitMQ": r"rabbitmq|pika|aio-pika",
        "REST API": r"axios|fetch\(|requests\.(get|post|put|delete)|@app\.route",
        "OpenCV": r"cv2|opencv",
        "YOLO": r"ultralytics|YOLO\(",
        "PaddleOCR": r"paddleocr|PaddleOCR",
        "EasyOCR": r"easyocr",
        "SQLite": r"sqlite",
        "PostgreSQL": r"postgresql|psycopg",
        "MySQL": r"mysql|pymysql",
        "MongoDB": r"mongodb|pymongo",
        "Vite": r"vite",
        "React": r"react|React",
        "Tailwind": r"tailwind",
    }

    for technology, pattern in patterns.items():
        if re.search(pattern, text, re.IGNORECASE):
            technologies.append(technology)

    return technologies


def build_report():
    files = get_files()

    report = {
        "project_root": str(ROOT),
        "total_relevant_files": len(files),
        "files": [],
        "technologies_detected": set(),
    }

    for path in files:
        text = read_text(path)

        connections = extract_connections(text)

        for item in connections:
            report["technologies_detected"].add(item)

        info = file_info(path)
        info["category"] = classify_file(path)
        info["connections_detected"] = connections

        report["files"].append(info)

    report["technologies_detected"] = sorted(
        report["technologies_detected"]
    )

    return report


def print_tree():
    print("\n" + "=" * 80)
    print("PROJECT STRUCTURE")
    print("=" * 80)

    files = get_files()

    tree = {}

    for file in files:
        relative = file.relative_to(ROOT)
        parts = relative.parts

        current = tree

        for part in parts:
            current = current.setdefault(part, {})

    def print_node(node, prefix=""):
        items = sorted(node.items(), key=lambda x: x[0].lower())

        for index, (name, children) in enumerate(items):
            last = index == len(items) - 1

            connector = "└── " if last else "├── "

            print(prefix + connector + name)

            if children:
                new_prefix = prefix + ("    " if last else "│   ")
                print_node(children, new_prefix)

    print_node(tree)


def print_summary(report):
    print("\n" + "=" * 80)
    print("DASHBOARD ANALYSIS SUMMARY")
    print("=" * 80)

    print("\nProject:")
    print(report["project_root"])

    print("\nRelevant files:")
    print(report["total_relevant_files"])

    print("\nDetected technologies:")
    for technology in report["technologies_detected"]:
        print("  •", technology)

    print("\nImportant files:")

    for file in report["files"]:
        category = file["category"]

        if category in {
            "frontend page/component",
            "dashboard",
            "api",
            "event handling",
            "message queue",
            "backend/AI",
            "frontend dependency/config",
            "python dependency/config",
        }:
            print(
                f"  {file['path']} "
                f"[{category}]"
            )


def save_report(report):
    output = ROOT / "dashboard_analysis.json"

    with output.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print("\nAnalysis saved to:")
    print(output)


def main():
    print("Inspecting:", ROOT)

    print_tree()

    report = build_report()

    print_summary(report)

    save_report(report)

    print("\n" + "=" * 80)
    print("DONE")
    print("=" * 80)

    print(
        "\nUpload dashboard_analysis.json to me."
    )

    print(
        "\nFor the next step, also upload these source files "
        "if available:"
    )

    print("""
frontend/src/App.tsx
frontend/src/App.css
frontend/src/index.css
frontend/src/layouts/AppShell.tsx

frontend/src/pages/Dashboard.tsx
frontend/src/pages/EventDetails.tsx
frontend/src/pages/EventLogs.tsx
frontend/src/pages/Investigator.tsx
frontend/src/pages/Processing.tsx
frontend/src/pages/Settings.tsx

frontend/src/services/api/client.ts

package.json
requirements_backend.txt
requirements_all_modes.txt
INTEGRATION_PLAN.md
EVENT_FORMAT_EXAMPLE.json
""")


if __name__ == "__main__":
    main()