# Mode 4 — Intrusion + Suspicious Activity

Mode 4 uses YOLO tracking together with a **manually drawn polygon restricted zone**.

## Restricted-zone workflow

1. Select the video, webcam, or RTSP source.
2. The first frame opens in an OpenCV ROI window.
3. Left-click to add polygon vertices.
4. Press **ENTER** to confirm the zone.
5. Press **R** to reset the points.
6. Press **C** to clear the current polygon.
7. Press **ESC** to cancel.

The confirmed polygon is displayed on the live video as `RESTRICTED ZONE (USER ROI)`.

## Detection rule

A tracked person or vehicle is considered inside the restricted area when its bottom-center point lies inside the user-defined polygon. This is more useful for camera scenes with irregular security areas than the previous fixed rectangle.

Events:
- `INTRUSION` — tracked person/vehicle enters the restricted ROI.
- `LOITERING` — tracked person/vehicle remains inside the ROI for the configured duration.

Each event stores the ROI points in its specifications, allowing the Investigation Assistant to explain the zone used during the event.
