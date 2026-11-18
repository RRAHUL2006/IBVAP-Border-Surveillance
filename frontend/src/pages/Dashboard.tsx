import { useEffect, useState } from "react"
import { useNavigate } from "react-router-dom"
import { fetchJson } from "../services/api/client"
import {
  Activity, Camera, Target, AlertTriangle,
  Users, CarFront, ScanFace, ShieldAlert, ArrowRight,
  DatabaseIcon
} from "lucide-react"

interface DashboardStats {
  cameras:    number
  events:     number
  detections: number
  alerts:     number
}

type DbState = "loading" | "unavailable" | "ok"

const MODES = [
  {
    id:    "MODE_1",
    num:   "01",
    title: "Person & Vehicle Tracking",
    desc:  "Detect, track and classify people and vehicles across camera zones.",
    tags:  ["Multi-object", "Real-time", "YOLO"],
    icon:  Users,
    color: "sky",
  },
  {
    id:    "MODE_2",
    num:   "02",
    title: "Face Recognition",
    desc:  "Detect and identify registered faces in live or recorded footage.",
    tags:  ["Face DB", "Biometric", "Embeddings"],
    icon:  ScanFace,
    color: "purple",
  },
  {
    id:    "MODE_3",
    num:   "03",
    title: "ANPR + OCR",
    desc:  "Detect vehicle plates and extract plate numbers via OCR.",
    tags:  ["License Plate", "OCR", "YOLO"],
    icon:  CarFront,
    color: "amber",
  },
  {
    id:    "MODE_4",
    num:   "04",
    title: "Intrusion Security",
    desc:  "Detect restricted-zone intrusion, loitering and security events.",
    tags:  ["ROI Zones", "Alerts", "Security"],
    icon:  ShieldAlert,
    color: "red",
  },
]

const COLOR_MAP: Record<string, { badge: string; icon: string; card: string }> = {
  sky:    { badge: "bg-sky-500/10 text-sky-400 border-sky-500/20",    icon: "text-sky-400",    card: "hover:border-sky-500/30" },
  purple: { badge: "bg-purple-500/10 text-purple-400 border-purple-500/20", icon: "text-purple-400", card: "hover:border-purple-500/30" },
  amber:  { badge: "bg-amber-500/10 text-amber-400 border-amber-500/20", icon: "text-amber-400",  card: "hover:border-amber-500/30" },
  red:    { badge: "bg-red-500/10 text-red-400 border-red-500/20",    icon: "text-red-400",    card: "hover:border-red-500/30" },
}

export default function Dashboard() {
  const navigate = useNavigate()
  const [stats, setStats] = useState<DashboardStats>({ cameras: 0, events: 0, detections: 0, alerts: 0 })
  const [dbState, setDbState] = useState<DbState>("loading")
  const [recentEvents, setRecentEvents] = useState<any[]>([])

  useEffect(() => {
    const load = async () => {
      try {
        const [eventsData, camerasData] = await Promise.all([
          fetchJson("/api/events?limit=100"),
          fetchJson("/api/cameras"),
        ])
        setStats({
          cameras:    camerasData.length ?? 0,
          events:     eventsData.length ?? 0,
          detections: eventsData.filter((e: any) => e.mode === "object_tracking").length,
          alerts:     eventsData.filter((e: any) => e.event_type === "INTRUSION" || e.event_type === "LOITERING").length,
        })
        setRecentEvents(eventsData.slice(0, 5))
        setDbState("ok")
      } catch {
        setDbState("unavailable")
      }
    }
    load()
  }, [])

  const openMode = (modeId: string) => {
    navigate(`/processing?mode=${modeId}`)
  }

  const STAT_CARDS = [
    { label: "CCTV Cameras",    value: stats.cameras,    icon: Camera,        color: "text-sky-400" },
    { label: "Total Events",    value: stats.events,     icon: Activity,      color: "text-green-400" },
    { label: "Object Detections", value: stats.detections, icon: Target,       color: "text-blue-400" },
    { label: "Security Alerts", value: stats.alerts,     icon: AlertTriangle, color: "text-red-400" },
  ]

  return (
    <div className="space-y-8">

      {/* Page heading */}
      <div>
        <h2 className="page-title">Command Center</h2>
        <p className="text-sm text-muted-foreground mt-1">
          Surveillance intelligence overview — select a mode to begin AI processing.
        </p>
      </div>

      {/* Summary stats */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {STAT_CARDS.map(({ label, value, icon: Icon, color }) => (
          <div
            key={label}
            className="rounded-xl border border-border bg-card p-5 flex flex-col gap-3 card-hover"
          >
            <div className="flex items-center justify-between">
              <span className="section-title">{label}</span>
              <Icon className={`h-4 w-4 ${color}`} />
            </div>
            {dbState === "unavailable" ? (
              <span className="text-2xl font-bold text-muted-foreground">—</span>
            ) : dbState === "loading" ? (
              <span className="text-2xl font-bold text-muted-foreground animate-pulse">…</span>
            ) : (
              <span className="text-2xl font-bold text-foreground">{value}</span>
            )}
          </div>
        ))}
      </div>

      {/* DB Unavailable banner */}
      {dbState === "unavailable" && (
        <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-5 flex flex-col sm:flex-row items-start sm:items-center gap-4">
          <DatabaseIcon className="w-6 h-6 text-red-400 shrink-0" />
          <div className="flex-1">
            <p className="font-semibold text-red-400">Database Unavailable</p>
            <p className="text-sm text-muted-foreground mt-0.5">
              Unable to retrieve event data because the PostgreSQL database is unavailable.
            </p>
          </div>
          <button
            onClick={() => { setDbState("loading"); window.location.reload() }}
            className="btn-secondary text-xs shrink-0"
          >
            Retry
          </button>
        </div>
      )}

      {/* AI Mode cards */}
      <div>
        <h3 className="section-title mb-4">AI Processing Modes</h3>
        <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-4">
          {MODES.map((m) => {
            const { badge, icon: iconCls, card } = COLOR_MAP[m.color]
            const Icon = m.icon
            return (
              <div
                key={m.id}
                className={`rounded-xl border border-border bg-card p-5 flex flex-col gap-4 transition-all duration-200 hover:-translate-y-0.5 hover:shadow-lg hover:shadow-black/20 ${card} cursor-pointer group`}
                onClick={() => openMode(m.id)}
              >
                <div className="flex items-start justify-between">
                  <div className={`w-10 h-10 rounded-lg bg-muted/50 flex items-center justify-center border border-border ${iconCls}`}>
                    <Icon className="w-5 h-5" />
                  </div>
                  <span className="font-mono text-xs text-muted-foreground/60 pt-1">MODE {m.num}</span>
                </div>

                <div className="flex-1">
                  <p className="font-semibold text-sm text-foreground leading-snug">{m.title}</p>
                  <p className="text-xs text-muted-foreground mt-1.5 leading-relaxed">{m.desc}</p>
                </div>

                <div className="flex flex-wrap gap-1.5">
                  {m.tags.map(t => (
                    <span key={t} className={`text-[10px] font-medium px-2 py-0.5 rounded border ${badge}`}>{t}</span>
                  ))}
                </div>

                <button className="btn-secondary w-full text-xs group-hover:border-inherit">
                  Open Mode <ArrowRight className="w-3 h-3" />
                </button>
              </div>
            )
          })}
        </div>
      </div>

      {/* Recent events preview */}
      {dbState === "ok" && recentEvents.length > 0 && (
        <div>
          <div className="flex items-center justify-between mb-3">
            <h3 className="section-title">Recent Events</h3>
            <a href="/events" className="text-xs text-primary hover:underline flex items-center gap-1">
              View All <ArrowRight className="w-3 h-3" />
            </a>
          </div>
          <div className="rounded-xl border border-border bg-card overflow-hidden">
            <table className="w-full text-sm">
              <tbody>
                {recentEvents.map((e, i) => (
                  <tr key={e.event_id || i} className="border-b border-border/50 last:border-0 hover:bg-muted/30 transition-colors">
                    <td className="px-4 py-3 font-mono text-xs text-muted-foreground whitespace-nowrap">
                      {new Date(e.timestamp).toLocaleString()}
                    </td>
                    <td className="px-4 py-3 text-xs font-medium">{e.camera_id}</td>
                    <td className="px-4 py-3">
                      <EventTypeBadge type={e.event_type} />
                    </td>
                    <td className="px-4 py-3 text-xs capitalize text-muted-foreground">{e.object_type || "—"}</td>
                    <td className="px-4 py-3">
                      <a href={`/events/${e.event_id}`} className="text-xs text-primary hover:underline">Details</a>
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

function EventTypeBadge({ type }: { type: string }) {
  const t = (type || "").toUpperCase()
  if (t === "INTRUSION") return <span className="event-badge event-badge-intrusion">{type}</span>
  if (t === "LOITERING") return <span className="event-badge event-badge-loitering">{type}</span>
  if (t.includes("VEHICLE") || t.includes("PERSON") || t.includes("TRACK")) return <span className="event-badge event-badge-detection">{type}</span>
  if (t.includes("PLATE") || t.includes("ANPR")) return <span className="event-badge event-badge-anpr">{type}</span>
  if (t.includes("FACE")) return <span className="event-badge event-badge-face">{type}</span>
  return <span className="event-badge event-badge-default">{type}</span>
}
