import { useEffect, useState } from "react"
import { useParams, Link } from "react-router-dom"
import { fetchJson, API_BASE_URL } from "../services/api/client"
import { ArrowLeft, Search, ImageOff, Tag, Clock, Camera, MapPin, Layers, Hash, Percent } from "lucide-react"

function eventBadge(type: string) {
  const t = (type || "").toUpperCase()
  if (t === "INTRUSION") return "event-badge event-badge-intrusion"
  if (t === "LOITERING") return "event-badge event-badge-loitering"
  if (t.includes("PLATE") || t.includes("ANPR")) return "event-badge event-badge-anpr"
  if (t.includes("FACE")) return "event-badge event-badge-face"
  return "event-badge event-badge-detection"
}

function MetaRow({ icon: Icon, label, value, mono = false }: {
  icon: any; label: string; value: string; mono?: boolean
}) {
  return (
    <div className="flex items-start gap-3 py-3 border-b border-border/50 last:border-0">
      <div className="w-7 h-7 rounded-lg bg-muted/50 flex items-center justify-center shrink-0 mt-0.5">
        <Icon className="w-3.5 h-3.5 text-muted-foreground" />
      </div>
      <div className="flex-1 min-w-0">
        <p className="text-[11px] uppercase tracking-wider text-muted-foreground font-medium mb-0.5">{label}</p>
        <p className={`text-sm font-medium text-foreground ${mono ? "font-mono" : ""} break-all`}>{value}</p>
      </div>
    </div>
  )
}

export default function EventDetails() {
  const { eventId } = useParams()
  const [event,   setEvent]   = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [error,   setError]   = useState(false)
  const [imgError, setImgError] = useState(false)

  useEffect(() => {
    setLoading(true)
    setError(false)
    setEvent(null)
    setImgError(false)

    fetchJson(`/api/events/${eventId}`)
      .then(setEvent)
      .catch(() => setError(true))
      .finally(() => setLoading(false))
  }, [eventId])

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64 gap-3 text-muted-foreground">
        <div className="w-5 h-5 border-2 border-primary border-t-transparent rounded-full animate-spin" />
        Loading event details…
      </div>
    )
  }

  if (error || !event) {
    return (
      <div className="flex flex-col items-center justify-center h-64 gap-4 text-muted-foreground">
        <Tag className="w-10 h-10 opacity-30" />
        <p className="text-sm">Event not found or could not be loaded.</p>
        <Link to="/events" className="btn-secondary text-xs">
          <ArrowLeft className="w-3.5 h-3.5" />
          Back to Event Logs
        </Link>
      </div>
    )
  }

  const ev = event
  const evidencePath = ev.evidence?.[0]?.snapshot_path ?? null
  const imageUrl = evidencePath ? `${API_BASE_URL}/${evidencePath}` : null

  const vehicleEntries = ev.vehicles && ev.vehicles.length > 0 ? ev.vehicles : null

  return (
    <div className="space-y-6 max-w-5xl">

      {/* Breadcrumb + header */}
      <div className="flex items-start justify-between gap-4">
        <div className="flex items-start gap-4">
          <Link
            to="/events"
            className="w-8 h-8 rounded-lg border border-border hover:bg-muted flex items-center justify-center transition-colors shrink-0 mt-1"
          >
            <ArrowLeft className="w-4 h-4" />
          </Link>
          <div>
            <div className="flex items-center gap-2.5 flex-wrap">
              <h2 className="page-title">Event Details</h2>
              <span className={eventBadge(ev.event_type)}>{ev.event_type}</span>
            </div>
            <p className="text-xs text-muted-foreground font-mono mt-1">{ev.event_id}</p>
          </div>
        </div>

        <Link
          to={`/investigation?q=Tell me more about event ${ev.event_id}`}
          className="btn-primary shrink-0"
        >
          <Search className="w-4 h-4" />
          Investigate
        </Link>
      </div>

      <div className="grid md:grid-cols-2 gap-6">

        {/* Metadata card */}
        <div className="rounded-xl border border-border bg-card shadow-sm">
          <div className="px-5 py-4 border-b border-border">
            <h3 className="text-sm font-semibold text-foreground">Event Metadata</h3>
          </div>
          <div className="px-5 pb-2">
            <MetaRow icon={Clock}  label="Timestamp"   value={new Date(ev.timestamp).toLocaleString()} mono />
            <MetaRow icon={Camera} label="Camera ID"   value={ev.camera_id} mono />
            <MetaRow icon={Layers} label="Mode"        value={(ev.mode || "").replace(/_/g, " ")} />
            <MetaRow icon={MapPin} label="Zone"        value={ev.camera_status || ev.specifications?.zone || "—"} />
            <MetaRow icon={Tag}    label="Object Type" value={ev.object_type || "—"} />
            <MetaRow icon={Hash}   label="Track ID"    value={ev.track_id !== null ? String(ev.track_id) : "—"} mono />
            <MetaRow
              icon={Percent}
              label="Confidence"
              value={ev.confidence ? `${(ev.confidence * 100).toFixed(1)}%` : "—"}
            />
          </div>

          {ev.specifications?.description && (
            <div className="px-5 pb-5 pt-2 border-t border-border/50">
              <p className="text-[11px] uppercase tracking-wider text-muted-foreground font-medium mb-1.5">Description</p>
              <p className="text-sm text-foreground leading-relaxed">{ev.specifications.description}</p>
            </div>
          )}
        </div>

        {/* Evidence snapshot */}
        <div className="rounded-xl border border-border bg-card shadow-sm">
          <div className="px-5 py-4 border-b border-border flex items-center justify-between">
            <h3 className="text-sm font-semibold text-foreground">Evidence Snapshot</h3>
            {ev.evidence && ev.evidence.length > 0 && (
              <span className="text-xs text-muted-foreground">{ev.evidence.length} file{ev.evidence.length !== 1 ? "s" : ""}</span>
            )}
          </div>

          <div className="p-4">
            {imageUrl && !imgError ? (
              <div className="rounded-lg overflow-hidden border border-border bg-black aspect-video flex items-center justify-center">
                <img
                  src={imageUrl}
                  alt="Event Evidence Snapshot"
                  className="object-contain w-full h-full"
                  onError={() => setImgError(true)}
                />
              </div>
            ) : (
              <div className="rounded-lg border border-border/50 bg-muted/20 aspect-video flex flex-col items-center justify-center gap-3 text-muted-foreground">
                <ImageOff className="w-8 h-8 opacity-40" />
                <p className="text-xs">
                  {imgError ? "Could not load snapshot image." : "No evidence snapshot available."}
                </p>
              </div>
            )}
          </div>

          {/* Additional evidence entries */}
          {ev.evidence && ev.evidence.length > 1 && (
            <div className="px-4 pb-4 space-y-1">
              {ev.evidence.slice(1).map((e: any, i: number) => (
                <div key={i} className="flex items-center justify-between text-xs p-2 rounded border border-border/50 bg-muted/20">
                  <span className="font-mono text-muted-foreground truncate">{e.snapshot_path}</span>
                  <span className="text-muted-foreground/60 shrink-0 ml-2">{new Date(e.created_at).toLocaleString()}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Vehicle data (Mode 3 / ANPR) */}
      {vehicleEntries && (
        <div className="rounded-xl border border-border bg-card shadow-sm">
          <div className="px-5 py-4 border-b border-border">
            <h3 className="text-sm font-semibold text-foreground">Vehicle Records</h3>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-muted/40 border-b border-border text-xs uppercase text-muted-foreground">
                <tr>
                  {["Track ID", "Vehicle Type", "Plate Number", "OCR Confidence"].map(h => (
                    <th key={h} className="px-4 py-3 text-left">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {vehicleEntries.map((v: any, i: number) => (
                  <tr key={i} className="border-b border-border/40 last:border-0">
                    <td className="px-4 py-3 font-mono text-xs text-muted-foreground">{v.track_id ?? "—"}</td>
                    <td className="px-4 py-3 text-xs capitalize">{v.vehicle_type || "—"}</td>
                    <td className="px-4 py-3 font-mono text-xs font-semibold text-purple-400">{v.plate_number || "—"}</td>
                    <td className="px-4 py-3 text-xs text-muted-foreground">
                      {v.ocr_confidence ? `${(v.ocr_confidence * 100).toFixed(1)}%` : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
