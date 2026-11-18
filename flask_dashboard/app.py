from flask import Flask, render_template, request, Response, jsonify
import requests

app = Flask(__name__)

FASTAPI_URL = "http://127.0.0.1:8000"


# ============================================================
# PAGE ROUTES
# ============================================================

@app.route("/")
def index():
    return render_template("dashboard.html")


@app.route("/dashboard")
def dashboard():
    return render_template("dashboard.html")


@app.route("/processing")
def processing():
    return render_template("processing.html")


@app.route("/events")
def events():
    return render_template("events.html")


@app.route("/events/<event_id>")
def event_details(event_id):
    return render_template(
        "event_details.html",
        event_id=event_id
    )


@app.route("/investigator")
def investigator():
    return render_template("investigator.html")


@app.route("/settings")
def settings():
    return render_template("settings.html")


# ============================================================
# SECURE DATA TRANSFER
# ============================================================

@app.route("/secure-transfer")
def secure_transfer():
    """
    Secure Data Transfer page.

    This page is responsible for:
        1. Selecting a daily snapshot/database
        2. Encrypting the snapshot
        3. Creating an encrypted PNG package
        4. Generating a separate encryption key
        5. Downloading the encrypted package
        6. Downloading the key separately

    IMPORTANT:
        The live database is NOT modified.
    """

    return render_template("secure_transfer.html")


# ============================================================
# COMMAND CENTRE
# ============================================================

@app.route("/command-centre")
def command_centre():
    """
    Command Centre page.

    This page is responsible for:
        1. Receiving the encrypted PNG
        2. Receiving the separate encryption key
        3. Extracting encrypted data
        4. Authenticating the encrypted package
        5. Decrypting the snapshot
        6. Allowing the decrypted snapshot to be downloaded

    IMPORTANT:
        The original encrypted package is not modified.
    """

    return render_template("command_centre.html")


# ============================================================
# FASTAPI PROXY
# ============================================================

@app.route("/api/<path:endpoint>", methods=["GET", "POST"])
def api_proxy(endpoint):
    """
    Proxy Flask frontend requests to the existing FastAPI backend.

    Flask
        ↓
    FastAPI
        ↓
    Existing processing/database services
    """

    url = f"{FASTAPI_URL}/api/{endpoint}"

    try:

        # ----------------------------------------------------
        # GET REQUEST
        # ----------------------------------------------------

        if request.method == "GET":

            response = requests.get(
                url,
                params=request.args,
                timeout=30
            )

        # ----------------------------------------------------
        # POST REQUEST
        # ----------------------------------------------------

        else:

            content_type = request.content_type or ""

            # -----------------------------------------------
            # MULTIPART / FILE UPLOAD
            # -----------------------------------------------

            if "multipart/form-data" in content_type:

                files = {}

                for key, file in request.files.items():

                    files[key] = (
                        file.filename,
                        file.stream,
                        file.content_type
                    )

                response = requests.post(
                    url,
                    files=files,
                    data=request.form,
                    timeout=120
                )

            # -----------------------------------------------
            # JSON REQUEST
            # -----------------------------------------------

            else:

                response = requests.post(
                    url,
                    json=request.get_json(silent=True),
                    timeout=120
                )

        # ----------------------------------------------------
        # RETURN FASTAPI RESPONSE
        # ----------------------------------------------------

        return Response(
            response.content,
            status=response.status_code,
            content_type=response.headers.get(
                "Content-Type",
                "application/json"
            )
        )

    # ========================================================
    # ERROR HANDLING
    # ========================================================

    except requests.exceptions.ConnectionError:

        return jsonify({
            "error": "FastAPI backend is not running",
            "backend": FASTAPI_URL
        }), 503

    except requests.exceptions.Timeout:

        return jsonify({
            "error": "FastAPI backend request timed out"
        }), 504

    except Exception as exc:

        return jsonify({
            "error": str(exc)
        }), 500


# ============================================================
# LIVE MJPEG STREAM PROXY
# ============================================================

@app.route("/stream/<job_id>")
def stream(job_id):
    """
    Proxy the FastAPI MJPEG stream.

    Browser:
        /stream/<job_id>

    Flask:
        ↓

    FastAPI:
        /api/processing/<job_id>/stream
    """

    url = f"{FASTAPI_URL}/api/processing/{job_id}/stream"

    try:

        upstream = requests.get(
            url,
            stream=True,
            timeout=(10, None)
        )

        # ----------------------------------------------------
        # CHECK UPSTREAM RESPONSE
        # ----------------------------------------------------

        if upstream.status_code != 200:

            return jsonify({
                "error": "Unable to open processing stream",
                "status": upstream.status_code
            }), upstream.status_code

        # ----------------------------------------------------
        # STREAM GENERATOR
        # ----------------------------------------------------

        def generate():

            try:

                for chunk in upstream.iter_content(
                    chunk_size=8192
                ):

                    if chunk:
                        yield chunk

            finally:

                upstream.close()

        # ----------------------------------------------------
        # RETURN MJPEG STREAM
        # ----------------------------------------------------

        return Response(
            generate(),
            status=200,
            content_type=upstream.headers.get(
                "Content-Type",
                "multipart/x-mixed-replace; boundary=frame"
            )
        )

    # ========================================================
    # ERROR HANDLING
    # ========================================================

    except requests.exceptions.ConnectionError:

        return jsonify({
            "error": "FastAPI backend is not running"
        }), 503

    except Exception as exc:

        return jsonify({
            "error": str(exc)
        }), 500


# ============================================================
# MAIN
# ============================================================

if __name__ == "__main__":

    print("=" * 60)
    print("IBVAP Flask Dashboard")
    print("=" * 60)

    print("Flask UI     : http://127.0.0.1:5000")
    print("FastAPI      : http://127.0.0.1:8000")

    print()
    print("Pages:")
    print("Dashboard    : http://127.0.0.1:5000/dashboard")
    print("Processing   : http://127.0.0.1:5000/processing")
    print("Events       : http://127.0.0.1:5000/events")
    print("Investigator : http://127.0.0.1:5000/investigator")
    print("Settings     : http://127.0.0.1:5000/settings")

    print()
    print("Security:")
    print("Secure Transfer : http://127.0.0.1:5000/secure-transfer")
    print("Command Centre  : http://127.0.0.1:5000/command-centre")

    print("=" * 60)

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True,
        threaded=True
    )
