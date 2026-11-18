async function loadDashboard() {

    try {

        const [eventsResponse, camerasResponse] =
            await Promise.all([
                fetch("/api/events?limit=1000"),
                fetch("/api/cameras")
            ]);

        if (!eventsResponse.ok || !camerasResponse.ok) {
            throw new Error("FastAPI request failed");
        }

        const events = await eventsResponse.json();
        const cameras = await camerasResponse.json();

        document.getElementById("cameraCount").textContent =
            cameras.length;

        document.getElementById("eventCount").textContent =
            events.length;

        const objectEvents = events.filter(
            event => event.mode === "object_tracking"
        );

        const securityEvents = events.filter(
            event =>
                event.event_type === "INTRUSION" ||
                event.event_type === "LOITERING"
        );

        document.getElementById("objectCount").textContent =
            objectEvents.length;

        document.getElementById("securityCount").textContent =
            securityEvents.length;

    } catch (error) {

        console.error(
            "Dashboard loading failed:",
            error
        );

    }
}


loadDashboard();

setInterval(
    loadDashboard,
    8000
);
