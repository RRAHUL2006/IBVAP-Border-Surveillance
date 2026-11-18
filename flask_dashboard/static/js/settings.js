(function () {
    "use strict";

    const checkButton =
        document.getElementById("health-check-button");

    const checkIcon =
        document.getElementById("health-check-icon");

    const checkText =
        document.getElementById("health-check-text");

    const lastCheck =
        document.getElementById("last-health-check");

    const overallStatus =
        document.getElementById("overall-status");

    const overallTitle =
        document.getElementById("overall-status-title");

    const overallDescription =
        document.getElementById("overall-status-description");

    const services = {
        api: {
            icon: document.getElementById("api-service-icon"),
            status: document.getElementById("api-service-status"),
            detail: document.getElementById("api-service-detail")
        },

        database: {
            icon: document.getElementById("database-service-icon"),
            status: document.getElementById("database-service-status"),
            detail: document.querySelector(
                "#database-service-icon"
            )?.closest(".service-row")?.querySelector(".service-detail")
        },

        ollama: {
            icon: document.getElementById("ollama-service-icon"),
            status: document.getElementById("ollama-service-status"),
            detail: document.querySelector(
                "#ollama-service-icon"
            )?.closest(".service-row")?.querySelector(".service-detail")
        }
    };

    let checking = false;

    function setServiceState(service, state, detail) {

        if (!service) {
            return;
        }

        const normalized =
            String(state || "unknown").toLowerCase();

        const isOnline =
            normalized === "ok" ||
            normalized === "online";

        const isUnavailable =
            normalized === "unavailable" ||
            normalized === "offline";

        let label = "Error";
        let cssClass = "error";

        if (isOnline) {
            label = "Online";
            cssClass = "online";
        } else if (isUnavailable) {
            label = "Unavailable";
            cssClass = "warning";
        }

        if (service.icon) {
            service.icon.className =
                "service-icon " + cssClass;
        }

        if (service.status) {
            service.status.className =
                "service-status " + cssClass;

            service.status.textContent =
                label;
        }

        if (service.detail && detail) {
            service.detail.textContent =
                detail;
        }
    }

    function setCheckingState() {

        Object.values(services).forEach(function (service) {

            if (!service) {
                return;
            }

            if (service.icon) {
                service.icon.className =
                    "service-icon checking";
            }

            if (service.status) {
                service.status.className =
                    "service-status checking";

                service.status.textContent =
                    "Checking";
            }
        });

        overallStatus.className =
            "overall-status checking";

        overallTitle.textContent =
            "Checking system...";

        overallDescription.textContent =
            "Connecting to the IBVAP API.";
    }

    function updateOverallStatus(data) {

        const apiOk =
            data &&
            (
                data.status === "ok" ||
                data.status === "online"
            );

        const databaseOk =
            data &&
            (
                data.database === "ok" ||
                data.database === "online"
            );

        const ollamaOk =
            data &&
            (
                data.ollama === "ok" ||
                data.ollama === "online"
            );

        if (apiOk && databaseOk && ollamaOk) {

            overallStatus.className =
                "overall-status healthy";

            overallTitle.textContent =
                "System Healthy";

            overallDescription.textContent =
                "All connected IBVAP services are operational.";

            return;
        }

        if (apiOk && ollamaOk) {

            overallStatus.className =
                "overall-status degraded";

            overallTitle.textContent =
                "System Degraded";

            overallDescription.textContent =
                "The API and AI engine are available, but one service needs attention.";

            return;
        }

        if (!apiOk) {

            overallStatus.className =
                "overall-status error";

            overallTitle.textContent =
                "API Unavailable";

            overallDescription.textContent =
                "The Flask dashboard cannot communicate normally with FastAPI.";

            return;
        }

        overallStatus.className =
            "overall-status degraded";

        overallTitle.textContent =
            "System Degraded";

        overallDescription.textContent =
            "One or more IBVAP services are unavailable.";
    }

    function setRequestError(message) {

        overallStatus.className =
            "overall-status error";

        overallTitle.textContent =
            "Backend Unavailable";

        overallDescription.textContent =
            message ||
            "Unable to contact the IBVAP backend.";

        setServiceState(
            services.api,
            "error",
            "FastAPI could not be reached."
        );

        setServiceState(
            services.database,
            "error",
            "Status could not be retrieved."
        );

        setServiceState(
            services.ollama,
            "unavailable",
            "Status could not be retrieved."
        );
    }

    async function checkHealth() {

        if (checking) {
            return;
        }

        checking = true;

        setCheckingState();

        if (checkButton) {
            checkButton.disabled = true;
        }

        if (checkIcon) {
            checkIcon.classList.add("spinning");
        }

        if (checkText) {
            checkText.textContent =
                "Checking...";
        }

        try {

            const response = await fetch(
                "/api/health",
                {
                    method: "GET",
                    headers: {
                        "Accept": "application/json"
                    },
                    cache: "no-store"
                }
            );

            const rawText =
                await response.text();

            let data = null;

            try {
                data = rawText
                    ? JSON.parse(rawText)
                    : null;
            } catch (error) {
                throw new Error(
                    rawText ||
                    "The backend returned an invalid response."
                );
            }

            if (!response.ok) {

                throw new Error(
                    data?.detail ||
                    data?.message ||
                    `HTTP ${response.status}`
                );
            }

            setServiceState(
                services.api,
                data.status,
                data.service ||
                "ibvap-investigation-api"
            );

            setServiceState(
                services.database,
                data.database,
                "Existing PostgreSQL connection"
            );

            setServiceState(
                services.ollama,
                data.ollama,
                "Used for RAG investigation"
            );

            updateOverallStatus(data);

            if (lastCheck) {

                lastCheck.textContent =
                    "Last check: " +
                    new Date().toLocaleTimeString();
            }

        } catch (error) {

            console.error(
                "Health check failed:",
                error
            );

            setRequestError(
                error?.message ||
                "Unable to contact FastAPI."
            );

            if (lastCheck) {

                lastCheck.textContent =
                    "Last check failed: " +
                    new Date().toLocaleTimeString();
            }

        } finally {

            checking = false;

            if (checkButton) {
                checkButton.disabled = false;
            }

            if (checkIcon) {
                checkIcon.classList.remove("spinning");
            }

            if (checkText) {
                checkText.textContent =
                    "Check";
            }
        }
    }

    if (checkButton) {

        checkButton.addEventListener(
            "click",
            checkHealth
        );
    }

    checkHealth();

})();