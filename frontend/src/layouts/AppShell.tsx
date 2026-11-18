import { Link, Outlet, useLocation } from "react-router-dom"
import { useEffect, useState } from "react"
import { Activity, LayoutDashboard, MonitorPlay, Search, Settings, ShieldCheck, Database, Cpu, Brain } from "lucide-react"
import { cn } from "../lib/utils"
import { fetchJson } from "../services/api/client"

const NAV_ITEMS = [
  { name: "Dashboard",       path: "/dashboard",    icon: LayoutDashboard },
  { name: "AI Processing",   path: "/processing",   icon: MonitorPlay },
  { name: "Event Logs",      path: "/events",       icon: Activity },
  { name: "AI Investigator", path: "/investigation",icon: Search },
  { name: "Settings",        path: "/settings",     icon: Settings },
]

interface HealthState {
  api:      "ok" | "error" | "checking"
  database: "ok" | "error" | "checking"
  ollama:   "ok" | "unavailable" | "checking"
}

function healthDot(s: string) {
  if (s === "ok")          return "status-dot status-dot-green"
  if (s === "checking")    return "status-dot status-dot-amber"
  return "status-dot status-dot-red"
}

function overallHealth(h: HealthState): { label: string; cls: string } {
  if (h.api === "checking") return { label: "Checking…",      cls: "status-dot status-dot-amber" }
  if (h.api === "error")    return { label: "API Offline",    cls: "status-dot status-dot-red" }
  if (h.database === "error") return { label: "DB Offline",   cls: "status-dot status-dot-red" }
  if (h.ollama === "unavailable") return { label: "Degraded", cls: "status-dot status-dot-amber" }
  return { label: "System Healthy", cls: "status-dot status-dot-green" }
}

export default function AppShell() {
  const location = useLocation()
  const [health, setHealth] = useState<HealthState>({ api: "checking", database: "checking", ollama: "checking" })

  useEffect(() => {
    const check = async () => {
      try {
        const data = await fetchJson("/api/health")
        setHealth({
          api:      "ok",
          database: data.database === "ok" ? "ok" : "error",
          ollama:   data.ollama === "ok" ? "ok" : "unavailable",
        })
      } catch {
        setHealth({ api: "error", database: "checking", ollama: "checking" })
      }
    }
    check()
    const t = setInterval(check, 15_000)
    return () => clearInterval(t)
  }, [])

  const { label: overallLabel, cls: overallCls } = overallHealth(health)
  const activeName = NAV_ITEMS.find(i => location.pathname.startsWith(i.path))?.name || "Command Center"

  return (
    <div className="flex h-screen w-full bg-background overflow-hidden">

      {/* ── Sidebar ─────────────────────────────────────────────── */}
      <aside className="w-64 shrink-0 border-r border-border flex flex-col bg-card">
        {/* Logo */}
        <div className="h-16 px-5 border-b border-border flex items-center gap-3 shrink-0">
          <div className="flex items-center justify-center w-8 h-8 rounded-lg bg-primary/20 border border-primary/30">
            <ShieldCheck className="w-4 h-4 text-primary" />
          </div>
          <div>
            <span className="text-base font-bold tracking-tight text-foreground">IBVAP</span>
            <span className="block text-[10px] text-muted-foreground leading-none">Intelligence Platform</span>
          </div>
        </div>

        {/* Navigation */}
        <nav className="flex-1 px-3 py-4 space-y-0.5 overflow-y-auto">
          <p className="section-title px-2 mb-3">Navigation</p>
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon
            const isActive = location.pathname.startsWith(item.path)
            return (
              <Link
                key={item.path}
                to={item.path}
                className={cn(
                  "flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-all duration-150",
                  isActive
                    ? "bg-primary/12 text-primary border border-primary/20"
                    : "text-muted-foreground hover:text-foreground hover:bg-muted border border-transparent"
                )}
              >
                <Icon className={cn("h-4 w-4 shrink-0", isActive ? "text-primary" : "")} />
                {item.name}
                {isActive && <span className="ml-auto w-1.5 h-1.5 rounded-full bg-primary" />}
              </Link>
            )
          })}
        </nav>

        {/* Health mini-panel */}
        <div className="px-4 py-4 border-t border-border space-y-2 shrink-0">
          <p className="section-title">Services</p>
          {[
            { label: "API",         icon: Cpu,      state: health.api      },
            { label: "Database",    icon: Database, state: health.database },
            { label: "AI Engine",   icon: Brain,    state: health.ollama   },
          ].map(({ label, icon: Icon, state }) => (
            <div key={label} className="flex items-center justify-between text-xs py-0.5">
              <span className="flex items-center gap-1.5 text-muted-foreground">
                <Icon className="w-3 h-3" />
                {label}
              </span>
              <span className={healthDot(state)} />
            </div>
          ))}
          <div className="pt-1 text-[10px] text-muted-foreground/60">
            IBVAP v2.1.0
          </div>
        </div>
      </aside>

      {/* ── Main ────────────────────────────────────────────────── */}
      <main className="flex-1 flex flex-col min-h-0 overflow-hidden">
        {/* Header */}
        <header className="h-16 shrink-0 border-b border-border bg-card/60 backdrop-blur flex items-center px-6 z-10">
          <div className="flex-1 flex justify-between items-center">
            <h1 className="text-sm font-semibold text-foreground">{activeName}</h1>
            <div className="flex items-center gap-2 text-xs text-muted-foreground">
              <span className={overallCls} />
              <span>{overallLabel}</span>
            </div>
          </div>
        </header>

        {/* Page content */}
        <div className="flex-1 overflow-y-auto p-6">
          <Outlet />
        </div>
      </main>
    </div>
  )
}
