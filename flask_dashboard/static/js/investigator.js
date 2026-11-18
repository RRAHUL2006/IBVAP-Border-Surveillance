(function () {
    "use strict";

    const form = document.getElementById("investigator-form");
    const queryInput = document.getElementById("investigator-query");

    const submitButton = document.getElementById("investigator-submit");
    const buttonIcon = document.getElementById("investigator-button-icon");
    const buttonText = document.getElementById("investigator-button-text");

    const phaseBox = document.getElementById("investigator-phase");
    const phaseText = document.getElementById("investigator-phase-text");

    const loadingBox = document.getElementById("investigator-loading");
    const loadingTitle = document.getElementById("loading-title");
    const loadingDescription = document.getElementById("loading-description");

    const errorBox = document.getElementById("investigator-error");
    const errorText = document.getElementById("investigator-error-text");

    const noResultsBox = document.getElementById("investigator-no-results");

    const resultBox = document.getElementById("investigator-result");
    const resultQuestion = document.getElementById("result-question");
    const resultAnswer = document.getElementById("result-answer");
    const resultEventCount = document.getElementById("result-event-count");

    const reportWrapper = document.getElementById("result-report-wrapper");
    const resultReport = document.getElementById("result-report");

    const retrievedEventsList =
        document.getElementById("retrieved-events-list");

    const exampleButtons =
        document.querySelectorAll(".example-query");

    let investigationRunning = false;
    let phaseTimer1 = null;
    let phaseTimer2 = null;

    function hide(element) {
        if (element) {
            element.classList.add("hidden");
        }
    }

    function show(element) {
        if (element) {
            element.classList.remove("hidden");
        }
    }

    function setPhase(type, message) {
        if (!phaseBox || !phaseText) {
            return;
        }

        phaseBox.className = "investigator-phase " + type;
        phaseText.textContent = message;
    }

    function clearTimers() {
        if (phaseTimer1) {
            clearTimeout(phaseTimer1);
            phaseTimer1 = null;
        }

        if (phaseTimer2) {
            clearTimeout(phaseTimer2);
            phaseTimer2 = null;
        }
    }

    function setLoadingState(loading) {
        investigationRunning = loading;

        if (loading) {
            show(loadingBox);

            submitButton.disabled = true;
            queryInput.disabled = true;

            buttonIcon.textContent = "◌";
            buttonText.textContent = "Investigating...";
        } else {
            hide(loadingBox);

            submitButton.disabled = false;
            queryInput.disabled = false;

            buttonIcon.textContent = "⌕";
            buttonText.textContent = "Investigate";
        }
    }

    function resetOutput() {
        hide(errorBox);
        hide(noResultsBox);
        hide(resultBox);

        if (resultAnswer) {
            resultAnswer.textContent = "";
        }

        if (resultReport) {
            resultReport.textContent = "";
        }

        if (retrievedEventsList) {
            retrievedEventsList.innerHTML = "";
        }

        if (reportWrapper) {
            hide(reportWrapper);
        }
    }

    function escapeHtml(value) {
        if (value === null || value === undefined) {
            return "";
        }

        const div = document.createElement("div");
        div.textContent = String(value);
        return div.innerHTML;
    }

    function formatText(value) {
        if (value === null || value === undefined) {
            return "";
        }

        const escaped = escapeHtml(value);

        return escaped
            .replace(/\r\n/g, "\n")
            .replace(/\r/g, "\n")
            .replace(/\n/g, "<br>");
    }

    function formatConfidence(value) {
        if (value === null || value === undefined || value === "") {
            return "—";
        }

        const number = Number(value);

        if (Number.isNaN(number)) {
            return escapeHtml(value);
        }

        const percentage =
            number <= 1
                ? number * 100
                : number;

        return percentage.toFixed(1) + "%";
    }

    function formatTimestamp(value) {
        if (!value) {
            return "Unknown time";
        }

        try {
            const date = new Date(value);

            if (Number.isNaN(date.getTime())) {
                return String(value);
            }

            return date.toLocaleString();
        } catch (error) {
            return String(value);
        }
    }

    function getEventValue(event, keys, fallback = "—") {
        for (const key of keys) {
            if (
                event &&
                event[key] !== undefined &&
                event[key] !== null &&
                event[key] !== ""
            ) {
                return event[key];
            }
        }

        return fallback;
    }

    function renderRetrievedEvents(events) {
        if (!retrievedEventsList) {
            return;
        }

        retrievedEventsList.innerHTML = "";

        if (!Array.isArray(events) || events.length === 0) {
            retrievedEventsList.innerHTML = `
                <div class="retrieved-empty">
                    No event records were returned.
                </div>
            `;

            return;
        }

        events.forEach((event, index) => {

            const eventId = getEventValue(
                event,
                ["event_id", "eventId", "id"],
                "Unknown event"
            );

            const cameraId = getEventValue(
                event,
                ["camera_id", "cameraId"],
                "Unknown camera"
            );

            const mode = getEventValue(
                event,
                ["mode"],
                "—"
            );

            const eventType = getEventValue(
                event,
                ["event_type", "eventType", "type"],
                "Unknown event"
            );

            const objectType = getEventValue(
                event,
                ["object_type", "objectType"],
                "—"
            );

            const trackId = getEventValue(
                event,
                ["track_id", "trackId"],
                "—"
            );

            const confidence = getEventValue(
                event,
                ["confidence", "score"],
                null
            );

            const timestamp = getEventValue(
                event,
                ["timestamp", "time", "created_at"],
                null
            );

            const item = document.createElement("div");

            item.className = "retrieved-event";

            item.innerHTML = `
                <div class="retrieved-event-number">
                    ${index + 1}
                </div>

                <div class="retrieved-event-main">

                    <div class="retrieved-event-top">

                        <span class="retrieved-event-type">
                            ${escapeHtml(eventType)}
                        </span>

                        <span class="retrieved-event-camera">
                            ${escapeHtml(cameraId)}
                        </span>

                    </div>

                    <div class="retrieved-event-meta">

                        <span>
                            ${escapeHtml(formatTimestamp(timestamp))}
                        </span>

                        <span>
                            Mode: ${escapeHtml(mode)}
                        </span>

                        <span>
                            Object: ${escapeHtml(objectType)}
                        </span>

                        <span>
                            Track: ${escapeHtml(trackId)}
                        </span>

                        <span>
                            Confidence: ${formatConfidence(confidence)}
                        </span>

                    </div>

                    <div class="retrieved-event-id">
                        ${escapeHtml(eventId)}
                    </div>

                </div>
            `;

            retrievedEventsList.appendChild(item);
        });
    }

    function renderResult(data, question) {

        const events =
            Array.isArray(data.events)
                ? data.events
                : [];

        const answer =
            data.answer ||
            data.report ||
            "No investigation answer was returned.";

        const report =
            data.report || "";

        if (resultQuestion) {
            resultQuestion.textContent = question;
        }

        if (resultAnswer) {
            resultAnswer.innerHTML = formatText(answer);
        }

        if (resultEventCount) {
            resultEventCount.textContent =
                events.length +
                (events.length === 1 ? " event" : " events");
        }

        if (
            report &&
            report.trim() &&
            report.trim() !== answer.trim()
        ) {
            if (resultReport) {
                resultReport.innerHTML = formatText(report);
            }

            show(reportWrapper);
        } else {
            hide(reportWrapper);
        }

        renderRetrievedEvents(events);

        show(resultBox);
    }

    function getErrorMessage(response, payload, rawText) {

        if (
            payload &&
            typeof payload === "object" &&
            payload.detail
        ) {
            return String(payload.detail);
        }

        if (
            payload &&
            typeof payload === "object" &&
            payload.message
        ) {
            return String(payload.message);
        }

        if (rawText) {
            const cleaned = rawText
                .replace(/<[^>]*>/g, " ")
                .replace(/\s+/g, " ")
                .trim();

            if (cleaned) {
                return cleaned.substring(0, 500);
            }
        }

        return `Investigation request failed with HTTP ${response.status}.`;
    }

    async function runInvestigation(question) {

        const cleanedQuestion = String(question || "").trim();

        if (!cleanedQuestion) {
            queryInput.focus();
            setPhase(
                "error",
                "Please enter a question before investigating."
            );
            return;
        }

        if (investigationRunning) {
            return;
        }

        clearTimers();
        resetOutput();

        setLoadingState(true);

        setPhase(
            "searching",
            "Searching event database..."
        );

        loadingTitle.textContent =
            "Searching event database...";

        loadingDescription.textContent =
            "Finding relevant surveillance records.";

        phaseTimer1 = setTimeout(() => {

            setPhase(
                "retrieving",
                "Retrieving relevant evidence..."
            );

            loadingTitle.textContent =
                "Retrieving evidence...";

            loadingDescription.textContent =
                "Collecting the most relevant investigation records.";

        }, 800);

        phaseTimer2 = setTimeout(() => {

            setPhase(
                "generating",
                "Generating grounded answer..."
            );

            loadingTitle.textContent =
                "Generating grounded answer...";

            loadingDescription.textContent =
                "The investigation service is analysing the retrieved evidence.";

        }, 1800);

        try {

            const response = await fetch(
                "/api/investigate",
                {
                    method: "POST",

                    headers: {
                        "Content-Type": "application/json",
                        "Accept": "application/json"
                    },

                    body: JSON.stringify({
                        question: cleanedQuestion,
                        limit: 8
                    })
                }
            );

            const rawText = await response.text();

            let data = null;

            if (rawText) {
                try {
                    data = JSON.parse(rawText);
                } catch (parseError) {

                    throw new Error(
                        getErrorMessage(
                            response,
                            null,
                            rawText
                        )
                    );
                }
            }

            if (!response.ok) {
                throw new Error(
                    getErrorMessage(
                        response,
                        data,
                        rawText
                    )
                );
            }

            clearTimers();

            if (
                !data ||
                !Array.isArray(data.events) ||
                data.events.length === 0
            ) {

                setPhase(
                    "no-results",
                    "No matching events found"
                );

                hide(resultBox);
                hide(errorBox);
                show(noResultsBox);

                return;
            }

            if (
                data.answer ===
                "Insufficient evidence in the database."
            ) {

                setPhase(
                    "insufficient",
                    "Insufficient evidence"
                );

                if (resultAnswer) {
                    resultAnswer.innerHTML =
                        formatText(data.answer);
                }

                renderResult(data, cleanedQuestion);

                return;
            }

            renderResult(
                data,
                cleanedQuestion
            );

            setPhase(
                "done",
                "Answer ready"
            );

        } catch (error) {

            clearTimers();

            const message =
                error && error.message
                    ? error.message
                    : "Unable to complete the investigation.";

            const lower =
                message.toLowerCase();

            if (
                lower.includes("ollama") ||
                lower.includes("unavailable") ||
                lower.includes("502")
            ) {

                setPhase(
                    "unavailable",
                    "AI service unavailable"
                );

                if (errorText) {
                    errorText.textContent =
                        "The investigation service or Ollama is currently unavailable. Check that FastAPI and Ollama are running.";
                }

            } else {

                setPhase(
                    "error",
                    "An error occurred"
                );

                if (errorText) {
                    errorText.textContent =
                        message;
                }
            }

            show(errorBox);

        } finally {

            clearTimers();
            setLoadingState(false);

        }
    }

    if (form) {

        form.addEventListener(
            "submit",
            function (event) {

                event.preventDefault();

                runInvestigation(
                    queryInput.value
                );
            }
        );
    }

    exampleButtons.forEach(
        function (button) {

            button.addEventListener(
                "click",
                function () {

                    const query =
                        button.dataset.query || "";

                    queryInput.value = query;

                    queryInput.focus();

                    runInvestigation(query);
                }
            );
        }
    );

    queryInput.addEventListener(
        "keydown",
        function (event) {

            if (
                event.key === "Enter" &&
                !event.shiftKey
            ) {
                event.preventDefault();

                if (!investigationRunning) {
                    form.dispatchEvent(
                        new Event("submit")
                    );
                }
            }
        }
    );

    queryInput.focus();

})();