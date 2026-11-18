import { useState, useEffect } from "react"
import { fetchJson, API_BASE_URL } from "../services/api/client"
import { Database, Server, Brain, RefreshCw, Info, Settings as SettingsIcon, User, Sliders } from "lucide-react"

interface HealthData {
  status:   string
  service:  string
  database: string
  ollama:   string
}

function ServiceRow({ icon: Icon, label, state, detail }: {
  icon: any; label: string; state: string; detail?: string
}) {
  const isOk   = state === "ok" || state === "online"
  const isWarn = state === "unavailable"

  return (
    <div className="flex items-center justify-between py-3 border-b border-border/50 last:border-0">
      <div className="flex items-center gap-3">
        <div className={`w-8 h-8 rounded-lg flex items-center justify-center border ${isOk ? "bg-green-500/10 border-green-500/20" : isWarn ? "bg-amber-500/10 border-amber-500/20" : "bg-red-500/10 border-red-500/20"}`}>
          <Icon className={`w-3.5 h-3.5 ${isOk ? "text-green-400" : isWarn ? "text-amber-400" : "text-red-400"}`} />
        </div>
        <div>
          <p className="text-sm font-medium text-foreground">{label}</p>
          {detail && <p className="text-xs text-muted-foreground">{detail}</p>}
        </div>
      </div>
      <span className={`text-xs font-semibold uppercase tracking-wider ${isOk ? "text-green-400" : isWarn ? "text-amber-400" : "text-red-400"}`}>
        {isOk ? "Online" : isWarn ? "Unavailable" : state}
      </span>
    </div>
  )
}

function InfoRow({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex items-center justify-between py-2.5 border-b border-border/50 last:border-0">
      <span className="text-xs text-muted-foreground">{label}</span>
      <span className={`text-xs font-medium text-foreground ${mono ? "font-mono" : ""}`}>{value}</span>
    </div>
  )
}

export default function Settings() {
  const [health,     setHealth]     = useState<HealthData | null>(null)
  const [checking,   setChecking]   = useState(false)
  const [lastCheck,  setLastCheck]  = useState<Date | null>(null)

  const checkHealth = async () => {
    setChecking(true)
    try {
      const data = await fetchJson("/api/health")
      setHealth(data)
      setLastCheck(new Date())
    } catch {
      setHealth({ status: "error", service: "ibvap-investigation-api", database: "error", ollama: "unavailable" })
      setLastCheck(new Date())
    } finally {
      setChecking(false)
    }
  }

  useEffect(() => { checkHealth() }, [])

  const overallHealthy = health && health.status === "ok" && health.database === "ok"
  const overallLabel = !health ? "Checking…" : overallHealthy ? "System Healthy" : health?.database !== "ok" ? "Database Offline" : "Degraded"
  const overallColor = !health ? "text-muted-foreground" : overallHealthy ? "text-green-400" : health?.status !== "ok" ? "text-red-400" : "text-amber-400"

  return (
    <div className="max-w-2xl space-y-6">

      {/* Heading */}
      <div>
        <h2 className="page-title">Settings</h2>
        <p className="text-sm text-muted-foreground mt-1">
          System diagnostics, connection status, and operator configuration.
        </p>
      </div>

      {/* System status */}
      <div className="rounded-xl border border-border bg-card shadow-sm">
        <div className="px-5 py-4 border-b border-border flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Server className="w-4 h-4 text-muted-foreground" />
            <h3 className="text-sm font-semibold">Connection Status</h3>
          </div>
          <div className="flex items-center gap-3">
            {lastCheck && (
              <span className="text-xs text-muted-foreground/60">
                Last check: {lastCheck.toLocaleTimeString()}
              </span>
            )}
            <button onClick={checkHealth} disabled={checking} className="btn-secondary text-xs h-7 px-3">
              <RefreshCw className={`w-3 h-3 ${checking ? "animate-spin" : ""}`} />
              Check
            </button>
          </div>
        </div>

        {/* Overall indicator */}
        {health && (
          <div className={`px-5 py-3 border-b border-border/50 flex items-center gap-2 ${overallHealthy ? "bg-green-500/5" : "bg-amber-500/5"}`}>
            <span className={`w-2 h-2 rounded-full ${overallHealthy ? "bg-green-400 shadow-[0_0_6px_rgba(34,197,94,0.6)]" : "bg-amber-400 shadow-[0_0_6px_rgba(251,191,36,0.6)]"}`} />
            <span className={`text-sm font-semibold ${overallColor}`}>{overallLabel}</span>
          </div>
        )}

        <div className="px-5 pb-1">
          {health ? (
            <>
              <ServiceRow
                icon={Server}
                label="API Service"
                state={health.status}
                detail={health.service}
              />
              <ServiceRow
                icon={Database}
                label="PostgreSQL Database"
                state={health.database}
                detail="pgvector enabled"
              />
              <ServiceRow
                icon={Brain}
                label="Ollama / AI Engine"
                state={health.ollama}
                detail="Used for RAG investigation"
              />
            </>
          ) : (
            <div className="py-6 text-center text-sm text-muted-foreground">
              <div className="w-5 h-5 border-2 border-primary border-t-transparent rounded-full animate-spin mx-auto mb-3" />
              Checking services…
            </div>
          )}
        </div>
      </div>

      {/* System information */}
      <div className="rounded-xl border border-border bg-card shadow-sm">
        <div className="px-5 py-4 border-b border-border flex items-center gap-2">
          <Info className="w-4 h-4 text-muted-foreground" />
          <h3 className="text-sm font-semibold">System Information</h3>
        </div>
        <div className="px-5 pb-1">
          <InfoRow label="Platform"        value="IBVAP Intelligence Platform" />
          <InfoRow label="Version"         value="2.1.0" />
          <InfoRow label="API Endpoint"    value={API_BASE_URL} mono />
          <InfoRow label="Database"        value="PostgreSQL 18.6 + pgvector 0.8.6" />
          <InfoRow label="Vector Model"    value="nomic-embed-text (768-dim)" />
          <InfoRow label="AI Model"        value="Ollama (configurable via OLLAMA_MODEL)" />
        </div>
      </div>

      {/* Processing defaults */}
      <div className="rounded-xl border border-border bg-card shadow-sm">
        <div className="px-5 py-4 border-b border-border flex items-center gap-2">
          <Sliders className="w-4 h-4 text-muted-foreground" />
          <h3 className="text-sm font-semibold">Processing Defaults</h3>
        </div>
        <div className="px-5 pb-1">
          <InfoRow label="Default Camera ID" value="CAM-01" mono />
          <InfoRow label="Max Concurrent Jobs" value="1 (single-job safety)" />
          <InfoRow label="Frame Queue Size"    value="2 frames" />
          <InfoRow label="Frame Delay"         value="10 ms" />
          <InfoRow label="Video Upload Formats" value=".mp4 · .avi · .mov · .mkv · .webm" />
          <InfoRow label="Upload Storage"      value="uploads/ (auto-cleaned after job)" />
        </div>
      </div>

      {/* Operator info */}
      <div className="rounded-xl border border-border bg-card shadow-sm">
        <div className="px-5 py-4 border-b border-border flex items-center gap-2">
          <User className="w-4 h-4 text-muted-foreground" />
          <h3 className="text-sm font-semibold">Operator Information</h3>
        </div>
        <div className="px-5 py-4 text-sm text-muted-foreground">
          <p>
            IBVAP is deployed locally for authorised security operations. Operator credentials and
            environment secrets are managed via the <code className="font-mono text-xs bg-muted px-1.5 py-0.5 rounded">.env</code> file at the project root.
          </p>
          <p className="mt-2 text-xs">
            Database credentials, Ollama URL, and model settings are not exposed in this interface.
          </p>
        </div>
      </div>

    </div>
  )
}
