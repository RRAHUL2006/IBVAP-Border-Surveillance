let selectedSource = "webcam";
let currentJobId = null;
let statusTimer = null;
let uploadedSource = null;

let zonePoints = [];

let roiCanvas = null;
let roiContext = null;
let roiImage = new Image();

let roiNaturalWidth = 0;
let roiNaturalHeight = 0;


/* ============================================================
   INITIALIZATION
============================================================ */

document.addEventListener("DOMContentLoaded", () => {

    const params = new URLSearchParams(
        window.location.search
    );

    const requestedMode = params.get("mode");

    if (requestedMode) {

        const modeSelect =
            document.getElementById("mode");

        if (
            modeSelect &&
            [...modeSelect.options].some(
                option =>
                    option.value === requestedMode
            )
        ) {

            modeSelect.value = requestedMode;
        }
    }


    /* --------------------------------------------------------
       ROI CANVAS
    -------------------------------------------------------- */

    roiCanvas =
        document.getElementById("roiCanvas");

    if (roiCanvas) {

        roiContext =
            roiCanvas.getContext("2d");
    }


    /* --------------------------------------------------------
       INITIAL UI
    -------------------------------------------------------- */

    updateModeUI();
    updateSourceUI();
    updateSuspiciousActivityUI();


    /* --------------------------------------------------------
       MODE CHANGE
    -------------------------------------------------------- */

    const modeElement =
        document.getElementById("mode");

    if (modeElement) {

        modeElement.addEventListener(
            "change",
            () => {

                updateModeUI();
                updateSuspiciousActivityUI();

                // Mode change means old ROI is no longer relevant
                if (
                    modeElement.value !== "MODE_4"
                ) {

                    resetROI();
                }
            }
        );
    }


    /* --------------------------------------------------------
       VIDEO FILE
    -------------------------------------------------------- */

    const videoFile =
        document.getElementById("videoFile");

    if (videoFile) {

        videoFile.addEventListener(
            "change",
            handleFileSelection
        );
    }


    /* --------------------------------------------------------
       SOURCE BUTTONS
    -------------------------------------------------------- */

    document
        .querySelectorAll(".source-btn")
        .forEach(button => {

            button.addEventListener(
                "click",
                () => {

                    if (currentJobId) {
                        return;
                    }

                    selectedSource =
                        button.dataset.source;

                    document
                        .querySelectorAll(
                            ".source-btn"
                        )
                        .forEach(btn =>
                            btn.classList
                                .remove("active")
                        );

                    button.classList
                        .add("active");

                    updateSourceUI();

                    resetROI();
                }
            );

        });


    /* --------------------------------------------------------
       SUSPICIOUS ACTIVITY TOGGLE
    -------------------------------------------------------- */

    const suspiciousToggle =
        document.getElementById(
            "suspiciousActivityEnabled"
        );

    if (suspiciousToggle) {

        suspiciousToggle.addEventListener(
            "change",
            updateSuspiciousActivityUI
        );
    }


    /* --------------------------------------------------------
       ROI BUTTONS
    -------------------------------------------------------- */

    const previewBtn =
        document.getElementById(
            "previewBtn"
        );

    if (previewBtn) {

        previewBtn.addEventListener(
            "click",
            openROIPreview
        );
    }


    const clearRoiBtn =
        document.getElementById(
            "clearRoiBtn"
        );

    if (clearRoiBtn) {

        clearRoiBtn.addEventListener(
            "click",
            resetROI
        );
    }


    const closeRoiBtn =
        document.getElementById(
            "closeRoiBtn"
        );

    if (closeRoiBtn) {

        closeRoiBtn.addEventListener(
            "click",
            closeROIModal
        );
    }


    const resetRoiBtn =
        document.getElementById(
            "resetRoiBtn"
        );

    if (resetRoiBtn) {

        resetRoiBtn.addEventListener(
            "click",
            resetModalROI
        );
    }


    const confirmRoiBtn =
        document.getElementById(
            "confirmRoiBtn"
        );

    if (confirmRoiBtn) {

        confirmRoiBtn.addEventListener(
            "click",
            confirmROI
        );
    }


    if (roiCanvas) {

        roiCanvas.addEventListener(
            "click",
            handleCanvasClick
        );
    }

});


/* ============================================================
   MODE UI
============================================================ */

function updateModeUI() {

    const modeElement =
        document.getElementById("mode");

    if (!modeElement) {
        return;
    }

    const mode =
        modeElement.value;

    const roiPanel =
        document.getElementById("roiPanel");


    /* --------------------------------------------------------
       MODE 4 ROI
    -------------------------------------------------------- */

    if (roiPanel) {

        if (mode === "MODE_4") {

            roiPanel.classList.remove(
                "hidden"
            );

        } else {

            roiPanel.classList.add(
                "hidden"
            );
        }
    }


    /* --------------------------------------------------------
       MODE 1 SUSPICIOUS ACTIVITY
    -------------------------------------------------------- */

    updateSuspiciousActivityUI();
}


/* ============================================================
   SUSPICIOUS ACTIVITY UI
============================================================ */

function updateSuspiciousActivityUI() {

    const modeElement =
        document.getElementById("mode");

    const panel =
        document.getElementById(
            "suspiciousActivityPanel"
        );

    const toggle =
        document.getElementById(
            "suspiciousActivityEnabled"
        );

    const badge =
        document.getElementById(
            "suspiciousStatusBadge"
        );

    const featureList =
        document.getElementById(
            "suspiciousFeatureList"
        );

    const liveStatus =
        document.getElementById(
            "suspiciousLiveStatus"
        );


    if (
        !modeElement ||
        !panel ||
        !toggle
    ) {
        return;
    }


    const isMode1 =
        modeElement.value === "MODE_1";


    /* --------------------------------------------------------
       ONLY SHOW SUSPICIOUS ACTIVITY IN MODE 1
    -------------------------------------------------------- */

    if (!isMode1) {

        panel.classList.add(
            "hidden"
        );

        if (liveStatus) {

            liveStatus.classList.add(
                "hidden"
            );
        }

        return;
    }


    panel.classList.remove(
        "hidden"
    );


    const enabled =
        toggle.checked;


    /* --------------------------------------------------------
       BADGE
    -------------------------------------------------------- */

    if (badge) {

        if (enabled) {

            badge.textContent =
                "ON";

            badge.style.background =
                "rgba(34,197,94,.12)";

            badge.style.color =
                "#4ade80";

        } else {

            badge.textContent =
                "OFF";

            badge.style.background =
                "rgba(148,163,184,.12)";

            badge.style.color =
                "#94a3b8";
        }
    }


    /* --------------------------------------------------------
       FEATURE INDICATORS
    -------------------------------------------------------- */

    if (featureList) {

        const features =
            featureList.querySelectorAll(
                ".suspicious-feature"
            );

        features.forEach(feature => {

            const indicator =
                feature.querySelector(
                    "span:first-child"
                );

            if (indicator) {

                indicator.style.background =
                    enabled
                        ? "#22c55e"
                        : "#94a3b8";
            }

            feature.style.opacity =
                enabled
                    ? "1"
                    : "0.65";
        });
    }


    /* --------------------------------------------------------
       LIVE STATUS
    -------------------------------------------------------- */

    if (liveStatus) {

        if (
            enabled &&
            currentJobId
        ) {

            liveStatus.classList.remove(
                "hidden"
            );

        } else {

            liveStatus.classList.add(
                "hidden"
            );
        }
    }
}


/* ============================================================
   SOURCE UI
============================================================ */

function updateSourceUI() {

    const webcam =
        document.getElementById(
            "webcamSource"
        );

    const rtsp =
        document.getElementById(
            "rtspSource"
        );

    const upload =
        document.getElementById(
            "uploadSource"
        );


    if (
        !webcam ||
        !rtsp ||
        !upload
    ) {
        return;
    }


    webcam.classList.add(
        "hidden"
    );

    rtsp.classList.add(
        "hidden"
    );

    upload.classList.add(
        "hidden"
    );


    if (
        selectedSource === "webcam"
    ) {

        webcam.classList.remove(
            "hidden"
        );

    }

    else if (
        selectedSource === "rtsp"
    ) {

        rtsp.classList.remove(
            "hidden"
        );

    }

    else if (
        selectedSource === "upload"
    ) {

        upload.classList.remove(
            "hidden"
        );
    }

}


/* ============================================================
   FILE UPLOAD
============================================================ */

async function handleFileSelection(event) {

    const file =
        event.target.files[0];


    if (!file) {

        uploadedSource = null;

        setUploadStatus(
            ""
        );

        return;
    }


    const allowed = [
        ".mp4",
        ".avi",
        ".mov",
        ".mkv",
        ".webm"
    ];


    const extension =
        "." +
        file.name
            .split(".")
            .pop()
            .toLowerCase();


    if (
        !allowed.includes(
            extension
        )
    ) {

        uploadedSource = null;

        setUploadStatus(
            "Unsupported video format."
        );

        return;
    }


    setUploadStatus(
        "Uploading video..."
    );


    try {

        const formData =
            new FormData();

        formData.append(
            "file",
            file
        );


        const response =
            await fetch(
                "/api/processing/upload",
                {
                    method: "POST",
                    body: formData
                }
            );


        const data =
            await parseResponse(
                response
            );


        if (!response.ok) {

            throw new Error(
                data.detail ||
                data.error ||
                "Upload failed."
            );
        }


        uploadedSource =
            data.source;


        setUploadStatus(
            `Uploaded: ${data.original_name}`
        );


    } catch (error) {

        uploadedSource = null;

        setUploadStatus(
            `Upload failed: ${error.message}`
        );
    }

}


/* ============================================================
   SOURCE RESOLUTION
============================================================ */

/* ============================================================
   SOURCE RESOLUTION
============================================================ */

function getSource() {

    // --------------------------------------------------------
    // WEBCAM
    // --------------------------------------------------------
    if (selectedSource === "webcam") {

        const webcamElement =
            document.getElementById("webcamIndex");

        if (!webcamElement) {
            return "webcam";
        }

        const index =
            webcamElement.value.trim();

        return index === ""
            ? "webcam"
            : index;
    }


    // --------------------------------------------------------
    // RTSP
    // --------------------------------------------------------
    if (selectedSource === "rtsp") {

        const rtspElement =
            document.getElementById("rtspUrl");

        if (!rtspElement) {
            return null;
        }

        return rtspElement.value.trim();
    }


    // --------------------------------------------------------
    // UPLOADED VIDEO
    // --------------------------------------------------------
    if (selectedSource === "upload") {

        return uploadedSource;
    }


    return null;
}
/* ============================================================
   ROI PREVIEW
============================================================ */

async function openROIPreview() {

    if (currentJobId) {
        return;
    }


    if (
        document
            .getElementById("mode")
            .value !== "MODE_4"
    ) {

        showError(
            "ROI selection is only available for MODE 4."
        );

        return;
    }


    const source =
        getSource();


    if (!source) {

        showError(
            "Select a valid video source first."
        );

        return;
    }


    if (
        selectedSource === "rtsp" &&
        !source.startsWith("rtsp://") &&
        !source.startsWith("http://") &&
        !source.startsWith("https://")
    ) {

        showError(
            "Please enter a valid RTSP URL."
        );

        return;
    }


    try {

        const response =
            await fetch(
                "/api/processing/preview",
                {
                    method: "POST",

                    headers: {
                        "Content-Type":
                            "application/json"
                    },

                    body: JSON.stringify({
                        source: source
                    })
                }
            );


        const data =
            await parseResponse(
                response
            );


        if (!response.ok) {

            throw new Error(
                data.detail ||
                data.error ||
                "Unable to preview source."
            );
        }


        const imageData =
            data.image;


        if (!imageData) {

            throw new Error(
                "Preview image was not returned."
            );
        }


        openROIModal(
            imageData
        );


    } catch (error) {

        showError(
            `ROI preview failed: ${error.message}`
        );
    }

}


/* ============================================================
   ROI MODAL
============================================================ */

function openROIModal(
    base64Image
) {

    const modal =
        document.getElementById(
            "roiModal"
        );


    zonePoints = [];


    roiImage =
        new Image();


    roiImage.onload = () => {

        roiNaturalWidth =
            roiImage.naturalWidth;

        roiNaturalHeight =
            roiImage.naturalHeight;


        roiCanvas.width =
            roiNaturalWidth;

        roiCanvas.height =
            roiNaturalHeight;


        redrawROI();


        modal.classList.remove(
            "hidden"
        );

    };


    roiImage.onerror = () => {

        showError(
            "Unable to load preview image."
        );

    };


    roiImage.src =
        "data:image/jpeg;base64," +
        base64Image;

}


/* ============================================================
   DRAW ROI
============================================================ */

function handleCanvasClick(
    event
) {

    if (
        !roiImage.complete ||
        !roiNaturalWidth ||
        !roiNaturalHeight
    ) {

        return;
    }


    const rect =
        roiCanvas.getBoundingClientRect();


    const scaleX =
        roiNaturalWidth /
        rect.width;

    const scaleY =
        roiNaturalHeight /
        rect.height;


    const x =
        Math.round(
            (event.clientX - rect.left) *
            scaleX
        );


    const y =
        Math.round(
            (event.clientY - rect.top) *
            scaleY
        );


    zonePoints.push([
        x,
        y
    ]);


    redrawROI();

}


/* ============================================================
   REDRAW ROI
============================================================ */

function redrawROI() {

    if (!roiContext) {
        return;
    }


    roiContext.clearRect(
        0,
        0,
        roiCanvas.width,
        roiCanvas.height
    );


    roiContext.drawImage(
        roiImage,
        0,
        0
    );


    if (
        zonePoints.length === 0
    ) {

        updateModalROIStatus();

        return;
    }


    /*
       Draw translucent restricted area.
    */

    if (
        zonePoints.length >= 3
    ) {

        roiContext.beginPath();

        roiContext.moveTo(
            zonePoints[0][0],
            zonePoints[0][1]
        );


        for (
            let i = 1;
            i < zonePoints.length;
            i++
        ) {

            roiContext.lineTo(
                zonePoints[i][0],
                zonePoints[i][1]
            );

        }


        roiContext.closePath();


        roiContext.fillStyle =
            "rgba(220, 38, 38, 0.22)";

        roiContext.fill();

    }


    /*
       Draw polygon lines.
    */

    roiContext.beginPath();

    roiContext.moveTo(
        zonePoints[0][0],
        zonePoints[0][1]
    );


    for (
        let i = 1;
        i < zonePoints.length;
        i++
    ) {

        roiContext.lineTo(
            zonePoints[i][0],
            zonePoints[i][1]
        );

    }


    if (
        zonePoints.length >= 3
    ) {

        roiContext.closePath();
    }


    roiContext.strokeStyle =
        "#ef4444";

    roiContext.lineWidth =
        Math.max(
            3,
            roiNaturalWidth / 400
        );

    roiContext.stroke();


    /*
       Draw points.
    */

    zonePoints.forEach(
        (point, index) => {

            roiContext.beginPath();

            roiContext.arc(
                point[0],
                point[1],
                Math.max(
                    6,
                    roiNaturalWidth / 120
                ),
                0,
                Math.PI * 2
            );


            roiContext.fillStyle =
                "#facc15";

            roiContext.fill();


            roiContext.strokeStyle =
                "#020617";

            roiContext.lineWidth =
                2;

            roiContext.stroke();


            roiContext.fillStyle =
                "#020617";

            roiContext.font =
                "bold 14px Arial";

            roiContext.fillText(
                String(index + 1),
                point[0] + 9,
                point[1] - 9
            );

        }
    );


    updateModalROIStatus();

}


/* ============================================================
   ROI STATUS
============================================================ */

function updateModalROIStatus() {

    const status =
        document.getElementById(
            "roiModalStatus"
        );


    if (!status) {
        return;
    }


    const count =
        zonePoints.length;


    if (
        count < 3
    ) {

        status.textContent =
            `${count} point${count === 1 ? "" : "s"} selected — minimum 3 required`;

        return;
    }


    status.textContent =
        `${count} points selected — restricted zone ready`;

}


/* ============================================================
   CONFIRM ROI
============================================================ */

function confirmROI() {

    if (
        zonePoints.length < 3
    ) {

        alert(
            "Please select at least 3 points for the restricted zone."
        );

        return;
    }


    closeROIModal();


    updateROIStatus();


    hideError();

}


/* ============================================================
   CLOSE ROI MODAL
============================================================ */

function closeROIModal() {

    const modal =
        document.getElementById(
            "roiModal"
        );

    if (modal) {

        modal.classList.add(
            "hidden"
        );
    }

}


/* ============================================================
   RESET MODAL ROI
============================================================ */

function resetModalROI() {

    zonePoints = [];

    redrawROI();

}


/* ============================================================
   RESET SAVED ROI
============================================================ */

function resetROI() {

    zonePoints = [];

    updateROIStatus();

}


/* ============================================================
   UPDATE ROI UI
============================================================ */

function updateROIStatus() {

    const badge =
        document.getElementById(
            "roiStatusBadge"
        );

    const pointCount =
        document.getElementById(
            "roiPointCount"
        );

    const clearBtn =
        document.getElementById(
            "clearRoiBtn"
        );


    if (
        !badge ||
        !pointCount ||
        !clearBtn
    ) {

        return;
    }


    if (
        zonePoints.length >= 3
    ) {

        badge.textContent =
            "READY";

        badge.style.background =
            "rgba(34,197,94,.12)";

        badge.style.color =
            "#4ade80";


        pointCount.textContent =
            `${zonePoints.length} ROI points selected`;


        clearBtn.style.display =
            "block";


    } else {

        badge.textContent =
            "NOT SET";

        badge.style.background =
            "rgba(245,158,11,.12)";

        badge.style.color =
            "#fbbf24";


        pointCount.textContent =
            "No ROI selected";


        clearBtn.style.display =
            "none";
    }

}


/* ============================================================
   START PROCESSING
============================================================ */

async function startProcessing() {

    if (currentJobId) {
        return;
    }


    const mode =
        document.getElementById(
            "mode"
        ).value;


    const source =
        getSource();


    const cameraId =
        document
            .getElementById(
                "cameraId"
            )
            .value
            .trim() ||
        "CAM-01";


    /*
       ---------------------------------------------------------
       MODE 1 SUSPICIOUS ACTIVITY
       ---------------------------------------------------------
    */

    const suspiciousToggle =
        document.getElementById(
            "suspiciousActivityEnabled"
        );


    const suspiciousActivityEnabled =
        mode === "MODE_1" &&
        suspiciousToggle
            ? suspiciousToggle.checked
            : false;


    hideError();


    /* --------------------------------------------------------
       SOURCE VALIDATION
    -------------------------------------------------------- */

    if (!source) {

        showError(
            "Please configure a video source."
        );

        return;
    }


    /* --------------------------------------------------------
       RTSP VALIDATION
    -------------------------------------------------------- */

    if (
        selectedSource === "rtsp" &&
        !source.startsWith("rtsp://") &&
        !source.startsWith("http://") &&
        !source.startsWith("https://")
    ) {

        showError(
            "Please enter a valid RTSP URL."
        );

        return;
    }


    /*
       ---------------------------------------------------------
       MODE 4 REQUIRES ROI
       ---------------------------------------------------------
    */

    if (
        mode === "MODE_4" &&
        zonePoints.length < 3
    ) {

        showError(
            "MODE 4 requires a restricted ROI. Click 'Preview & Draw Restricted Zone' first."
        );

        return;
    }


    setUIRunning(true);


    setStatus(
        "STARTING",
        "starting"
    );


    try {

        const response =
            await fetch(
                "/api/processing/start",
                {
                    method: "POST",

                    headers: {
                        "Content-Type":
                            "application/json"
                    },

                    /*
                       ------------------------------------------------
                       REQUEST SENT TO FASTAPI
                       ------------------------------------------------

                       MODE 1:

                       suspicious_activity_enabled
                           true / false

                       MODE 2/3/4:

                       false

                       ------------------------------------------------
                    */

                    body: JSON.stringify({

                        mode:
                            mode,

                        source:
                            source,

                        camera_id:
                            cameraId,

                        zone_points:
                            mode === "MODE_4"
                                ? zonePoints
                                : null,

                        suspicious_activity_enabled:
                            suspiciousActivityEnabled

                    })
                }
            );


        const data =
            await parseResponse(
                response
            );


        if (!response.ok) {

            throw new Error(
                data.detail ||
                data.error ||
                "Failed to start processing."
            );
        }


        currentJobId =
            data.job_id;


        /* ----------------------------------------------------
           JOB DISPLAY
        ---------------------------------------------------- */

        document
            .getElementById(
                "jobIdDisplay"
            )
            .textContent =
            currentJobId;


        document
            .getElementById(
                "activeJob"
            )
            .textContent =
            currentJobId;


        document
            .getElementById(
                "activeMode"
            )
            .textContent =
            mode;


        document
            .getElementById(
                "activeCamera"
            )
            .textContent =
            cameraId;


        /* ----------------------------------------------------
           STATUS
        ---------------------------------------------------- */

        setStatus(
            data.status ||
            "STARTING",
            "starting"
        );


        /* ----------------------------------------------------
           SHOW SUSPICIOUS STATUS
        ---------------------------------------------------- */

        updateSuspiciousActivityUI();


        startStatusPolling();

        waitForStream();


    } catch (error) {

        currentJobId = null;

        setUIRunning(false);

        setStatus(
            "FAILED",
            "error"
        );

        showError(
            error.message
        );

    }

}


/* ============================================================
   WAIT FOR STREAM
============================================================ */

function waitForStream() {

    if (!currentJobId) {
        return;
    }


    const video =
        document.getElementById(
            "liveVideo"
        );


    const placeholder =
        document.getElementById(
            "videoPlaceholder"
        );


    const streamUrl =
        `/stream/${currentJobId}`;


    video.onload = () => {

        placeholder.classList.add(
            "hidden"
        );

        video.classList.remove(
            "hidden"
        );

    };


    video.onerror = () => {

        console.log(
            "Waiting for stream..."
        );

    };


    video.src =
        streamUrl +
        "?t=" +
        Date.now();

}


/* ============================================================
   STATUS POLLING
============================================================ */

function startStatusPolling() {

    stopStatusPolling();

    checkStatus();

    statusTimer =
        setInterval(
            checkStatus,
            1500
        );

}


/* ============================================================
   STOP STATUS POLLING
============================================================ */

function stopStatusPolling() {

    if (statusTimer) {

        clearInterval(
            statusTimer
        );

        statusTimer = null;
    }

}


/* ============================================================
   CHECK STATUS
============================================================ */

async function checkStatus() {

    if (!currentJobId) {
        return;
    }


    try {

        const response =
            await fetch(
                `/api/processing/${currentJobId}`
            );


        const data =
            await parseResponse(
                response
            );


        if (!response.ok) {

            throw new Error(
                data.detail ||
                "Unable to retrieve job status."
            );
        }


        const status =
            data.status;


        setStatus(
            status,
            status.toLowerCase()
        );


        /*
           -------------------------------------------------------
           Synchronize suspicious activity state
           with backend response.
           -------------------------------------------------------
        */

        const suspiciousToggle =
            document.getElementById(
                "suspiciousActivityEnabled"
            );


        if (
            suspiciousToggle &&
            data.mode === "MODE_1" &&
            typeof data.suspicious_activity_enabled
                !== "undefined"
        ) {

            suspiciousToggle.checked =
                Boolean(
                    data.suspicious_activity_enabled
                );

            updateSuspiciousActivityUI();
        }


        /* -------------------------------------------------------
           FAILED
        ------------------------------------------------------- */

        if (
            status === "FAILED"
        ) {

            stopStatusPolling();

            showError(
                data.error ||
                "Processing failed."
            );

            setUIRunning(
                false
            );

            currentJobId = null;

            updateSuspiciousActivityUI();
        }


        /* -------------------------------------------------------
           COMPLETED / STOPPED
        ------------------------------------------------------- */

        if (
            status === "COMPLETED" ||
            status === "STOPPED"
        ) {

            stopStatusPolling();

            setUIRunning(
                false
            );

            currentJobId = null;

            updateSuspiciousActivityUI();
        }


    } catch (error) {

        console.error(
            "Status error:",
            error
        );

    }

}


/* ============================================================
   STOP PROCESSING
============================================================ */

async function stopProcessing() {

    if (!currentJobId) {
        return;
    }


    const jobId =
        currentJobId;


    try {

        setStatus(
            "STOPPING",
            "stopping"
        );


        await fetch(
            `/api/processing/${jobId}/stop`,
            {
                method: "POST"
            }
        );


    } catch (error) {

        console.error(
            "Stop error:",
            error
        );

    }

}


/* ============================================================
   UI RUNNING STATE
============================================================ */

function setUIRunning(
    running
) {

    const startBtn =
        document.getElementById(
            "startBtn"
        );


    const stopBtn =
        document.getElementById(
            "stopBtn"
        );


    if (startBtn) {

        startBtn.disabled =
            running;
    }


    if (stopBtn) {

        stopBtn.disabled =
            !running;
    }


    /* --------------------------------------------------------
       SOURCE BUTTONS
    -------------------------------------------------------- */

    document
        .querySelectorAll(
            ".source-btn"
        )
        .forEach(
            btn =>
                btn.disabled =
                    running
        );


    /* --------------------------------------------------------
       MODE
    -------------------------------------------------------- */

    const mode =
        document.getElementById(
            "mode"
        );

    if (mode) {

        mode.disabled =
            running;
    }


    /* --------------------------------------------------------
       CAMERA ID
    -------------------------------------------------------- */

    const cameraId =
        document.getElementById(
            "cameraId"
        );

    if (cameraId) {

        cameraId.disabled =
            running;
    }


    /* --------------------------------------------------------
       PREVIEW BUTTON
    -------------------------------------------------------- */

    const previewBtn =
        document.getElementById(
            "previewBtn"
        );

    if (previewBtn) {

        previewBtn.disabled =
            running;
    }


    /* --------------------------------------------------------
       SUSPICIOUS ACTIVITY TOGGLE
    -------------------------------------------------------- */

    const suspiciousToggle =
        document.getElementById(
            "suspiciousActivityEnabled"
        );

    if (suspiciousToggle) {

        /*
           Do not allow changing the pipeline
           while the job is running.

           Select the option BEFORE starting.
        */

        suspiciousToggle.disabled =
            running;
    }


    /* --------------------------------------------------------
       LIVE SUSPICIOUS STATUS
    -------------------------------------------------------- */

    updateSuspiciousActivityUI();


    /* --------------------------------------------------------
       VIDEO
    -------------------------------------------------------- */

    if (!running) {

        const liveVideo =
            document.getElementById(
                "liveVideo"
            );

        const placeholder =
            document.getElementById(
                "videoPlaceholder"
            );


        if (liveVideo) {

            liveVideo.classList.add(
                "hidden"
            );

            liveVideo.src = "";
        }


        if (placeholder) {

            placeholder.classList.remove(
                "hidden"
            );
        }
    }

}


/* ============================================================
   STATUS DISPLAY
============================================================ */

function setStatus(
    text,
    state
) {

    const statusText =
        document.getElementById(
            "statusText"
        );


    if (!statusText) {
        return;
    }


    let colorClass =
        "status-idle";


    if (
        state === "running"
    ) {

        colorClass =
            "status-running";

    }

    else if (
        state === "starting" ||
        state === "stopping"
    ) {

        colorClass =
            "status-warning";

    }

    else if (
        state === "failed" ||
        state === "error"
    ) {

        colorClass =
            "status-error";
    }


    statusText.innerHTML = `
        <span class="status-dot ${colorClass}"></span>
        ${escapeHtml(text || "IDLE")}
    `;

}


/* ============================================================
   ERROR
============================================================ */

function showError(
    message
) {

    const box =
        document.getElementById(
            "errorBox"
        );


    if (!box) {
        return;
    }


    box.textContent =
        message;


    box.classList.remove(
        "hidden"
    );

}


/* ============================================================
   HIDE ERROR
============================================================ */

function hideError() {

    const box =
        document.getElementById(
            "errorBox"
        );

    if (box) {

        box.classList.add(
            "hidden"
        );
    }

}


/* ============================================================
   UPLOAD STATUS
============================================================ */

function setUploadStatus(
    message
) {

    const element =
        document.getElementById(
            "uploadStatus"
        );


    if (!element) {
        return;
    }


    element.textContent =
        message;

}


/* ============================================================
   RESPONSE PARSER
============================================================ */

async function parseResponse(
    response
) {

    const text =
        await response.text();


    if (!text) {
        return {};
    }


    try {

        return JSON.parse(
            text
        );

    } catch {

        return {
            error:
                text.substring(
                    0,
                    500
                )
        };

    }

}


/* ============================================================
   HTML ESCAPE
============================================================ */

function escapeHtml(
    value
) {

    return String(value)
        .replace(
            /&/g,
            "&amp;"
        )
        .replace(
            /</g,
            "&lt;"
        )
        .replace(
            />/g,
            "&gt;"
        )
        .replace(
            /"/g,
            "&quot;"
        )
        .replace(
            /'/g,
            "&#039;"
        );

}