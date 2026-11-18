import { useEffect, useState, useRef } from "react"
import { fetchJson } from "../services/api/client"
import { Link } from "react-router-dom"
import { Search, RefreshCw, DatabaseIcon, ChevronRight, Filter } from "lucide-react"

type DbState = "loading" | "unavailable" | "ok"

function eventBadge(type: string) {
  const t = (type || "").toUpperCase()
  if (t === "INTRUSION") return "event-badge event-badge-intrusion"
  if (t === "LOITERING") return "event-badge event-badge-loitering"
  if (t.includes("PLATE") || t.includes("ANPR")) return "event-badge event-badge-anpr"
  if (t.includes("FACE")) return "event-badge event-badge-face"
  if (t.includes("VEHICLE") || t.includes("PERSON") || t.includes("TRACK")) return "event-badge event-badge-detection"
  return "event-badge event-badge-default"
}

function modePill(mode: string) {
  const m = (mode || "").toLowerCase()
  if (m.includes("object") || m === "mode_1") return "bg-sky-500/10 text-sky-400 border-sky-500/20"
  if (m.includes("face") || m === "mode_2")   return "bg-purple-500/10 text-purple-400 border-purple-500/20"
  if (m.includes("anpr") || m === "mode_3")   return "bg-amber-500/10 text-amber-400 border-amber-500/20"
  if (m.includes("security") || m === "mode_4") return "bg-red-500/10 text-red-400 border-red-500/20"
  return "bg-muted text-muted-foreground border-border"
}

function fmtMode(mode: string) {
  return mode.replace(/_/g, " ").replace(/\bmode\b/gi, "Mode") || "—"
}

export default function EventLogs() {
  const [events,   setEvents]   = useState<any[]>([])
  const [filtered, setFiltered] = useState<any[]>([])
  const [dbState,  setDbState]  = useState<DbState>("loading")
  const [query,    setQuery]    = useState("")
  const [refreshing, setRefreshing] = useState(false)
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null)

  const loadEvents = async (showRefreshing = false) => {
    if (showRefreshing) setRefreshing(true)
    try {
      const data = await fetchJson("/api/events?limit=100")
      setEvents(data || [])
      setDbState("ok")
    } catch {
      setDbState("unavailable")
    } finally {
      if (showRefreshing) setRefreshing(false)
    }
  }

  useEffect(() => {
    loadEvents()
    intervalRef.current = setInterval(() => loadEvents(), 8000)
    return () => { if (intervalRef.current) clearInterval(intervalRef.current) }
  }, [])

  useEffect(() => {
    if (!query.trim()) {
      setFiltered(events)
      return
    }
    const q = query.toLowerCase()
    setFiltered(events.filter(e =>
      e.event_id?.toLowerCase().includes(q)   ||
      e.camera_id?.toLowerCase().includes(q)  ||
      e.event_type?.toLowerCase().includes(q) ||
      e.object_type?.toLowerCase().includes(q)||
      e.mode?.toLowerCase().includes(q)
    ))
  }, [query, events])

  return (
    <div className="flex flex-col h-full gap-6">

      {/* Heading */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="page-title">Event Logs</h2>
          <p className="text-sm text-muted-foreground mt-1">
            Review AI-detected events across all cameras and operational modes.
          </p>
        </div>
        <button
          onClick={() => loadEvents(true)}
          disabled={refreshing}
          className="btn-secondary"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {/* DB Unavailable */}
      {dbState === "unavailable" && (
        <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-6 flex flex-col sm:flex-row items-start sm:items-center gap-4">
          <DatabaseIcon className="w-6 h-6 text-red-400 shrink-0" />
          <div className="flex-1">
            <p className="font-semibold text-red-400">Database Unavailable</p>
            <p className="text-sm text-muted-foreground mt-0.5">
              Unable to retrieve event data because the PostgreSQL database is unavailable.
              Check that PostgreSQL is running and the connection is configured correctly.
            </p>
          </div>
          <button onClick={() => loadEvents(true)} className="btn-secondary shrink-0">
            <RefreshCw className="w-3.5 h-3.5" />
            Retry
          </button>
        </div>
      )}

      {/* Search / filter */}
      {dbState === "ok" && (
        <div className="flex items-center gap-3">
          <div className="relative flex-1 max-w-xs">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted-foreground pointer-events-none" />
            <input
              type="text"
              className="field-input pl-9"
              placeholder="Search events, cameras, types…"
              value={query}
              onChange={e => setQuery(e.target.value)}
            />
          </div>
          <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <Filter className="w-3 h-3" />
            {filtered.length} of {events.length} events
          </div>
        </div>
      )}

      {/* Table */}
      <div className="flex-1 min-h-0 rounded-xl border border-border bg-card overflow-hidden flex flex-col">
        <div className="overflow-auto flex-1">
          <table className="w-full text-sm">
            <thead className="sticky top-0 z-10 bg-muted/80 backdrop-blur border-b border-border">
              <tr>
                {["Timestamp", "Camera", "Mode", "Event Type", "Object", "Confidence", ""].map(h => (
                  <th key={h} className="px-4 py-3 text-left text-[11px] font-semibold uppercase tracking-wider text-muted-foreground whitespace-nowrap">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {dbState === "loading" ? (
                <tr>
                  <td colSpan={7} className="px-4 py-12 text-center text-muted-foreground text-sm">
                    <div className="flex flex-col items-center gap-3">
                      <div className="w-6 h-6 border-2 border-primary border-t-transparent rounded-full animate-spin" />
                      Loading events…
                    </div>
                  </td>
                </tr>
              ) : dbState === "unavailable" ? (
                <tr>
                  <td colSpan={7} className="px-4 py-12 text-center text-muted-foreground text-sm">
                    No data — database unavailable
                  </td>
                </tr>
              ) : filtered.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-12 text-center text-muted-foreground text-sm">
                    {query ? "No events match your search." : "No events found. Run an AI processing job to generate events."}
                  </td>
                </tr>
              ) : (
                filtered.map((e, idx) => (
                  <tr
                    key={e.event_id || idx}
                    className="border-b border-border/40 hover:bg-muted/30 transition-colors group"
                  >
                    <td className="px-4 py-3 font-mono text-xs text-muted-foreground whitespace-nowrap">
                      {new Date(e.timestamp).toLocaleString()}
                    </td>
                    <td className="px-4 py-3 text-xs font-medium font-mono">{e.camera_id}</td>
                    <td className="px-4 py-3">
                      <span className={`inline-flex items-center rounded border px-2 py-0.5 text-[10px] font-semibold ${modePill(e.mode)}`}>
                        {fmtMode(e.mode)}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <span className={eventBadge(e.event_type)}>{e.event_type}</span>
                    </td>
                    <td className="px-4 py-3 text-xs capitalize text-muted-foreground">
                      {e.object_type || "—"}
                    </td>
                    <td className="px-4 py-3 text-xs text-muted-foreground font-mono">
                      {e.confidence ? `${(e.confidence * 100).toFixed(1)}%` : "—"}
                    </td>
                    <td className="px-4 py-3">
                      <Link
                        to={`/events/${e.event_id}`}
                        className="inline-flex items-center gap-1 text-xs text-primary hover:underline font-medium opacity-0 group-hover:opacity-100 transition-opacity"
                      >
                        Details
                        <ChevronRight className="w-3 h-3" />
                      </Link>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Footer */}
        {dbState === "ok" && events.length > 0 && (
          <div className="px-4 py-2.5 border-t border-border bg-muted/30 text-xs text-muted-foreground flex items-center justify-between">
            <span>Showing {filtered.length} event{filtered.length !== 1 ? "s" : ""}</span>
            <span className="flex items-center gap-1">
              <span className="w-1.5 h-1.5 rounded-full bg-green-400" />
              Auto-refreshing
            </span>
          </div>
        )}
      </div>
    </div>
  )
}
