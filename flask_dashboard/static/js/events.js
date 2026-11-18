let allEvents = [];

let refreshTimer = null;


// =====================================
// INITIALIZATION
// =====================================

document.addEventListener(
    "DOMContentLoaded",
    () => {

        document
            .getElementById("eventSearch")
            .addEventListener(
                "input",
                applyFilters
            );

        document
            .getElementById("modeFilter")
            .addEventListener(
                "change",
                applyFilters
            );

        document
            .getElementById("eventTypeFilter")
            .addEventListener(
                "change",
                applyFilters
            );

        document
            .getElementById("refreshEvents")
            .addEventListener(
                "click",
                loadEvents
            );

        loadEvents();

        /*
         * Keep the event table synchronized with
         * the backend.
         */
        refreshTimer = setInterval(
            loadEvents,
            8000
        );

    }
);


// =====================================
// LOAD EVENTS
// =====================================

async function loadEvents() {

    try {

        const response = await fetch(
            "/api/events?limit=1000",
            {
                cache: "no-store"
            }
        );


        const data =
            await response.json();


        if (!response.ok) {

            throw new Error(
                data.detail ||
                data.error ||
                "Unable to load events."
            );

        }


        if (!Array.isArray(data)) {

            throw new Error(
                "Invalid event response from API."
            );

        }


        allEvents = data;

        updateEventTypeFilter();

        applyFilters();

        updateLastUpdate();

    }

    catch (error) {

        console.error(
            "Event loading failed:",
            error
        );

        showTableError(
            error.message
        );

    }

}


// =====================================
// EVENT TYPE FILTER
// =====================================

function updateEventTypeFilter() {

    const select =
        document.getElementById(
            "eventTypeFilter"
        );


    const currentValue =
        select.value;


    const eventTypes =
        [
            ...new Set(
                allEvents
                    .map(event =>
                        event.event_type
                    )
                    .filter(Boolean)
            )
        ]
        .sort();


    select.innerHTML =
        `<option value="">All Event Types</option>`;


    eventTypes.forEach(
        eventType => {

            const option =
                document.createElement(
                    "option"
                );

            option.value =
                eventType;

            option.textContent =
                eventType;

            select.appendChild(
                option
            );

        }
    );


    if (
        eventTypes.includes(
            currentValue
        )
    ) {

        select.value =
            currentValue;

    }

}


// =====================================
// FILTER
// =====================================

function applyFilters() {

    const search =
        document
            .getElementById(
                "eventSearch"
            )
            .value
            .trim()
            .toLowerCase();


    const mode =
        document
            .getElementById(
                "modeFilter"
            )
            .value;


    const eventType =
        document
            .getElementById(
                "eventTypeFilter"
            )
            .value;


    const filtered =
        allEvents.filter(
            event => {

                const searchable = [
                    event.event_id,
                    event.camera_id,
                    event.event_type,
                    event.object_type,
                    event.mode,
                    event.track_id
                ]
                .filter(
                    value =>
                        value !== null &&
                        value !== undefined
                )
                .join(" ")
                .toLowerCase();


                const matchesSearch =
                    !search ||
                    searchable.includes(
                        search
                    );


                const matchesMode =
                    !mode ||
                    event.mode === mode;


                const matchesEventType =
                    !eventType ||
                    event.event_type === eventType;


                return (
                    matchesSearch &&
                    matchesMode &&
                    matchesEventType
                );

            }
        );


    renderEvents(
        filtered
    );


    document
        .getElementById(
            "totalEvents"
        )
        .textContent =
        allEvents.length;


    document
        .getElementById(
            "visibleEvents"
        )
        .textContent =
        filtered.length;

}


// =====================================
// RENDER
// =====================================

function renderEvents(
    events
) {

    const tbody =
        document.getElementById(
            "eventsTableBody"
        );


    const empty =
        document.getElementById(
            "emptyEvents"
        );


    if (!events.length) {

        tbody.innerHTML = "";

        empty.classList.remove(
            "hidden"
        );

        return;

    }


    empty.classList.add(
        "hidden"
    );


    tbody.innerHTML =
        events
            .map(
                event =>
                    createEventRow(
                        event
                    )
            )
            .join("");

}


// =====================================
// EVENT ROW
// =====================================

function createEventRow(
    event
) {

    const eventId =
        escapeHtml(
            event.event_id || "â€”"
        );


    const timestamp =
        formatTimestamp(
            event.timestamp
        );


    const camera =
        escapeHtml(
            event.camera_id || "â€”"
        );


    const mode =
        formatMode(
            event.mode
        );


    const eventType =
        escapeHtml(
            event.event_type || "â€”"
        );


    const objectType =
        escapeHtml(
            event.object_type || "â€”"
        );


    const trackId =
        escapeHtml(
            event.track_id !== null &&
            event.track_id !== undefined
                ? event.track_id
                : "â€”"
        );


    const confidence =
        formatConfidence(
            event.confidence
        );


    const encodedId =
        encodeURIComponent(
            event.event_id || ""
        );


    return `
        <tr
            class="event-row"
            onclick="openEvent('${encodedId}')">

            <td class="timestamp-cell">
                ${timestamp}
            </td>

            <td>
                <span class="event-id">
                    ${eventId}
                </span>
            </td>

            <td>
                ${camera}
            </td>

            <td>
                <span class="mode-badge">
                    ${mode}
                </span>
            </td>

            <td>
                <span class="event-type">
                    ${eventType}
                </span>
            </td>

            <td>
                ${objectType}
            </td>

            <td>
                <span class="track-id">
                    ${trackId}
                </span>
            </td>

            <td>
                ${confidence}
            </td>

            <td>
                <span class="view-event">
                    â†’
                </span>
            </td>

        </tr>
    `;

}


// =====================================
// OPEN EVENT
// =====================================

function openEvent(
    eventId
) {

    if (!eventId) {
        return;
    }

    window.location.href =
        `/events/${eventId}`;

}


// =====================================
// FORMATTING
// =====================================

function formatMode(
    mode
) {

    if (!mode) {
        return "â€”";
    }


    const labels = {

        "object_tracking":
            "MODE 1",

        "mode_2":
            "MODE 2",

        "mode_3":
            "MODE 3",

        "mode_4":
            "MODE 4"

    };


    return escapeHtml(
        labels[mode] || mode
    );

}


function formatConfidence(
    confidence
) {

    if (
        confidence === null ||
        confidence === undefined
    ) {
        return "â€”";
    }


    const value =
        Number(confidence);


    if (Number.isNaN(value)) {
        return "â€”";
    }


    return `${(
        value * 100
    ).toFixed(1)}%`;

}


function formatTimestamp(
    timestamp
) {

    if (!timestamp) {
        return "â€”";
    }


    const date =
        new Date(timestamp);


    if (
        Number.isNaN(
            date.getTime()
        )
    ) {

        return escapeHtml(
            String(timestamp)
        );

    }


    return date.toLocaleString(
        undefined,
        {
            year: "numeric",
            month: "2-digit",
            day: "2-digit",
            hour: "2-digit",
            minute: "2-digit",
            second: "2-digit"
        }
    );

}


function updateLastUpdate() {

    document
        .getElementById(
            "lastUpdate"
        )
        .textContent =
        new Date()
            .toLocaleTimeString();

}


// =====================================
// ERROR
// =====================================

function showTableError(
    message
) {

    const tbody =
        document.getElementById(
            "eventsTableBody"
        );


    tbody.innerHTML = `
        <tr>
            <td
                colspan="9"
                class="error-cell">

                Unable to load events:
                ${escapeHtml(message)}

            </td>
        </tr>
    `;

}


// =====================================
// HTML SAFETY
// =====================================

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


// =====================================
// AUTO REFRESH EVENT LOGS
// =====================================

setInterval(() => {
    loadEvents();
}, 5000);

