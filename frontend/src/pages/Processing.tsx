import { useState, useEffect, useRef, useCallback } from "react"
import { useSearchParams } from "react-router-dom"
import { fetchJson, uploadVideo, API_BASE_URL } from "../services/api/client"
import {
  MonitorPlay, Square, Upload, Webcam, Wifi,
  FileVideo, X, Loader2, CheckCircle2, AlertTriangle,
  RefreshCw, Settings2, ShieldAlert, ScanFace, CarFront, Users
} from "lucide-react"

// ── Types ────────────────────────────────────────────────────────────────

type SourceType = "file" | "webcam" | "rtsp"
type ModeId = "MODE_1" | "MODE_2" | "MODE_3" | "MODE_4"
type JobStatus = "IDLE" | "STARTING" | "RUNNING" | "STOPPING" | "STOPPED" | "FAILED" | "COMPLETED"

interface UploadedFile {
  serverRef: string
  originalName: string
  sizeBytes: number
  source: string
}

interface JobInfo {
  jobId:     string
  status:    JobStatus
  mode:      string
  source:    string
  camera_id: string
  error:     string | null
}

// ── Mode metadata ────────────────────────────────────────────────────────

const MODES = [
  { id: "MODE_1" as ModeId, label: "Mode 1",  subtitle: "Person & Vehicle", icon: Users,      color: "sky" },
  { id: "MODE_2" as ModeId, label: "Mode 2",  subtitle: "Face Recognition", icon: ScanFace,   color: "purple" },
  { id: "MODE_3" as ModeId, label: "Mode 3",  subtitle: "ANPR + OCR",       icon: CarFront,   color: "amber" },
  { id: "MODE_4" as ModeId, label: "Mode 4",  subtitle: "Intrusion",        icon: ShieldAlert,color: "red" },
]

const MODE_COLOR: Record<string, string> = {
  sky:    "border-sky-500/40 bg-sky-500/10 text-sky-400",
  purple: "border-purple-500/40 bg-purple-500/10 text-purple-400",
  amber:  "border-amber-500/40 bg-amber-500/10 text-amber-400",
  red:    "border-red-500/40 bg-red-500/10 text-red-400",
}

// ── Helpers ──────────────────────────────────────────────────────────────

function fmtBytes(b: number): string {
  if (b < 1024)       return `${b} B`
  if (b < 1048576)    return `${(b / 1024).toFixed(1)} KB`
  return `${(b / 1048576).toFixed(1)} MB`
}

function StatusChip({ status }: { status: string }) {
  const cls: Record<string, string> = {
    IDLE:      "proc-state proc-state-idle",
    STARTING:  "proc-state proc-state-starting",
    RUNNING:   "proc-state proc-state-running",
    STOPPING:  "proc-state proc-state-stopping",
    STOPPED:   "proc-state proc-state-stopped",
    FAILED:    "proc-state proc-state-failed",
    COMPLETED: "proc-state proc-state-completed",
  }
  const icons: Record<string, JSX.Element> = {
    RUNNING:  <span className="w-1.5 h-1.5 rounded-full bg-green-400 pulse-running" />,
    STARTING: <Loader2 className="w-3 h-3 animate-spin" />,
    STOPPING: <Loader2 className="w-3 h-3 animate-spin" />,
    FAILED:   <AlertTriangle className="w-3 h-3" />,
  }
  return (
    <span className={cls[status] || "proc-state proc-state-idle"}>
      {icons[status] ?? null}
      {status}
    </span>
  )
}

// ── Main component ────────────────────────────────────────────────────────

export default function Processing() {
  const [searchParams] = useSearchParams()
  const initialMode = (searchParams.get("mode") || "MODE_1") as ModeId

  const [mode,        setMode]        = useState<ModeId>(initialMode)
  const [sourceType,  setSourceType]  = useState<SourceType>("file")
  const [cameraId,    setCameraId]    = useState("CAM-01")
  const [rtspUrl,     setRtspUrl]     = useState("")
  const [zonePoints,  setZonePoints]  = useState([[100,100],[500,100],[500,500],[100,500]])

  // Video file state
  const [uploadedFile,    setUploadedFile]    = useState<UploadedFile | null>(null)
  const [uploading,       setUploading]       = useState(false)
  const [uploadError,     setUploadError]     = useState<string | null>(null)
  const [isDragOver,      setIsDragOver]      = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)

  // Job state
  const [job,     setJob]     = useState<JobInfo | null>(null)
  const [status,  setStatus]  = useState<JobStatus>("IDLE")

  // Poll job status while active
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null)

  const stopPolling = () => {
    if (pollRef.current) { clearInterval(pollRef.current); pollRef.current = null }
  }

  const startPolling = useCallback((jobId: string) => {
    stopPolling()
    pollRef.current = setInterval(async () => {
      try {
        const data = await fetchJson(`/api/processing/${jobId}`)
        setStatus(data.status)
        setJob(prev => prev ? { ...prev, status: data.status, error: data.error } : prev)
        if (!["RUNNING","STARTING","STOPPING"].includes(data.status)) {
          stopPolling()
        }
      } catch {
        stopPolling()
      }
    }, 2000)
  }, [])

  useEffect(() => () => stopPolling(), [])

  // ── File upload handling ──────────────────────────────────────────────

  const handleFile = async (file: File) => {
    setUploadError(null)
    const allowed = [".mp4", ".avi", ".mov", ".mkv", ".webm"]
    const ext = file.name.substring(file.name.lastIndexOf(".")).toLowerCase()
    if (!allowed.includes(ext)) {
      setUploadError(`Unsupported format "${ext}". Accepted: ${allowed.join(", ")}`)
      return
    }
    setUploading(true)
    try {
      const result = await uploadVideo(file)
      setUploadedFile({
        serverRef:    result.server_ref,
        originalName: result.original_name,
        sizeBytes:    result.size_bytes,
        source:       result.source,
      })
    } catch (err: any) {
      setUploadError(err.message || "Upload failed")
    } finally {
      setUploading(false)
    }
  }

  const onFileInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0]
    if (f) handleFile(f)
  }

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault()
    setIsDragOver(false)
    const f = e.dataTransfer.files?.[0]
    if (f) handleFile(f)
  }

  const clearFile = () => {
    setUploadedFile(null)
    setUploadError(null)
    if (fileInputRef.current) fileInputRef.current.value = ""
  }

  // ── Job lifecycle ────────────────────────────────────────────────────

  const resolveSource = (): string => {
    if (sourceType === "file")   return uploadedFile?.source ?? ""
    if (sourceType === "webcam") return "webcam"
    return rtspUrl
  }

  const canStart = (): boolean => {
    if (status === "RUNNING" || status === "STARTING") return false
    if (sourceType === "file")   return !!uploadedFile
    if (sourceType === "webcam") return true
    return rtspUrl.trim().startsWith("rtsp://")
  }

  const startProcessing = async () => {
    const source = resolveSource()
    if (!source) return

    setStatus("STARTING")
    try {
      const data = await fetchJson("/api/processing/start", {
        method: "POST",
        body: JSON.stringify({
          mode,
          source,
          camera_id: cameraId,
          zone_points: mode === "MODE_4" ? zonePoints : null,
        }),
      })
      const newJob: JobInfo = {
        jobId:     data.job_id,
        status:    "STARTING",
        mode,
        source,
        camera_id: cameraId,
        error:     null,
      }
      setJob(newJob)
      startPolling(data.job_id)
    } catch (err: any) {
      setStatus("FAILED")
      setJob(prev => prev ? { ...prev, error: err.message } : { jobId: "", status: "FAILED", mode, source: resolveSource(), camera_id: cameraId, error: err.message })
    }
  }

  const stopProcessing = async () => {
    if (!job?.jobId) return
    setStatus("STOPPING")
    try {
      await fetchJson(`/api/processing/${job.jobId}/stop`, { method: "POST" })
    } catch {/* best effort */}
  }

  const resetToIdle = () => {
    stopPolling()
    setJob(null)
    setStatus("IDLE")
    clearFile()
  }

  // ── Render ────────────────────────────────────────────────────────────

  const isActive = status === "RUNNING" || status === "STARTING" || status === "STOPPING"
  const modeMeta = MODES.find(m => m.id === mode)

  return (
    <div className="space-y-6">

      {/* Page heading */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="page-title">AI Processing</h2>
          <p className="text-sm text-muted-foreground mt-1">
            Configure source, select AI mode, then start processing.
          </p>
        </div>
        <StatusChip status={status} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-[360px_1fr] gap-6 items-start">

        {/* ── Left panel ─────────────────────────────────────────── */}
        <div className="space-y-4">

          {/* Processing Mode */}
          <PanelCard title="Processing Mode" icon={Settings2}>
            <div className="grid grid-cols-2 gap-2">
              {MODES.map(m => {
                const Icon = m.icon
                const active = mode === m.id
                return (
                  <button
                    key={m.id}
                    onClick={() => !isActive && setMode(m.id)}
                    disabled={isActive}
                    className={`mode-btn ${active ? "mode-btn-active" : "mode-btn-inactive"}`}
                  >
                    <Icon className="w-4 h-4" />
                    <span className="text-xs font-semibold">{m.label}</span>
                    <span className="text-[10px] leading-tight">{m.subtitle}</span>
                  </button>
                )
              })}
            </div>
          </PanelCard>

          {/* Video Source */}
          <PanelCard title="Video Source" icon={MonitorPlay}>

            {/* Source type tabs */}
            <div className="flex gap-1 p-1 rounded-lg bg-muted/50 border border-border">
              {[
                { key: "file" as SourceType,   label: "Video File", icon: FileVideo },
                { key: "webcam" as SourceType, label: "Webcam",     icon: Webcam },
                { key: "rtsp" as SourceType,   label: "RTSP",       icon: Wifi },
              ].map(({ key, label, icon: Icon }) => (
                <button
                  key={key}
                  onClick={() => !isActive && setSourceType(key)}
                  disabled={isActive}
                  className={`source-tab flex-1 ${sourceType === key ? "source-tab-active" : "source-tab-inactive"}`}
                >
                  <Icon className="w-3 h-3 shrink-0" />
                  <span className="text-[11px]">{label}</span>
                </button>
              ))}
            </div>

            {/* Source-specific UI */}
            {sourceType === "file" && (
              <VideoFileSelector
                uploaded={uploadedFile}
                uploading={uploading}
                error={uploadError}
                isDragOver={isDragOver}
                disabled={isActive}
                fileInputRef={fileInputRef}
                onFileInputChange={onFileInputChange}
                onDrop={onDrop}
                onDragOver={(e) => { e.preventDefault(); if (!isActive) setIsDragOver(true) }}
                onDragLeave={() => setIsDragOver(false)}
                onClear={clearFile}
                onChooseClick={() => !isActive && fileInputRef.current?.click()}
              />
            )}

            {sourceType === "webcam" && (
              <div className="rounded-lg border border-border bg-muted/20 p-4 space-y-2">
                <p className="text-sm font-medium text-foreground">Webcam</p>
                <p className="text-xs text-muted-foreground">
                  Default system webcam (index 0) will be opened <strong>only</strong> when you click
                  Start Processing. The webcam is never activated by selecting this option.
                </p>
                <div className="flex items-center gap-2 text-xs text-amber-400 bg-amber-400/10 border border-amber-400/20 rounded p-2">
                  <AlertTriangle className="w-3 h-3 shrink-0" />
                  Camera opens only on explicit Start
                </div>
              </div>
            )}

            {sourceType === "rtsp" && (
              <div className="space-y-3">
                <div>
                  <label className="text-xs font-medium text-muted-foreground block mb-1.5">RTSP URL</label>
                  <input
                    type="text"
                    className="field-input"
                    placeholder="rtsp://user:pass@192.168.1.1:554/stream"
                    value={rtspUrl}
                    onChange={e => setRtspUrl(e.target.value)}
                    disabled={isActive}
                  />
                </div>
                <p className="text-xs text-muted-foreground">
                  FastAPI connects to RTSP — the browser never connects directly.
                </p>
              </div>
            )}
          </PanelCard>

          {/* Camera ID */}
          <PanelCard title="Camera Identity" icon={Settings2}>
            <div>
              <label className="text-xs font-medium text-muted-foreground block mb-1.5">Camera ID</label>
              <input
                type="text"
                className="field-input"
                placeholder="CAM-01"
                value={cameraId}
                onChange={e => setCameraId(e.target.value)}
                disabled={isActive}
              />
              <p className="text-xs text-muted-foreground mt-1.5">
                Used as the camera reference for events stored in the database.
              </p>
            </div>
          </PanelCard>

          {/* Mode-4 ROI */}
          {mode === "MODE_4" && (
            <PanelCard title="Restricted Area (ROI)" icon={ShieldAlert}>
              <p className="text-xs text-muted-foreground">
                Default rectangular zone is pre-configured. Zone editing in the video
                canvas will be added in a future release. Current zone: 4 polygon points.
              </p>
              <div className="rounded border border-border bg-muted/20 p-2 text-xs font-mono text-muted-foreground">
                {zonePoints.map((p, i) => `[${p[0]},${p[1]}]`).join("  ")}
              </div>
            </PanelCard>
          )}

          {/* Process control */}
          <PanelCard title="Process Control" icon={MonitorPlay}>
            <div className="space-y-2">
              <button
                onClick={startProcessing}
                disabled={!canStart()}
                className="btn-primary w-full"
              >
                {status === "STARTING" ? <Loader2 className="w-4 h-4 animate-spin" /> : <MonitorPlay className="w-4 h-4" />}
                Start Processing
              </button>
              <button
                onClick={stopProcessing}
                disabled={status !== "RUNNING" && status !== "STARTING"}
                className="btn-danger w-full"
              >
                <Square className="w-4 h-4" />
                Stop Processing
              </button>
              {(status === "STOPPED" || status === "FAILED" || status === "COMPLETED") && (
                <button onClick={resetToIdle} className="btn-secondary w-full">
                  <RefreshCw className="w-3.5 h-3.5" />
                  Reset
                </button>
              )}
            </div>

            {/* Job error display */}
            {job?.error && (
              <div className="mt-3 p-3 rounded-lg border border-red-500/30 bg-red-500/5 text-xs text-red-400 leading-relaxed">
                <strong>Error:</strong> {job.error}
              </div>
            )}
          </PanelCard>

        </div>

        {/* ── Right panel: Video area + Result panel ─────────────── */}
        <div className="flex flex-col gap-4 sticky top-0">

          {/* Video viewport */}
          <div className="w-full aspect-video min-h-[360px] lg:min-h-[440px] rounded-xl border border-border bg-black relative overflow-hidden flex items-center justify-center">
            {status === "RUNNING" && job?.jobId ? (
              <img
                src={`${API_BASE_URL}/api/processing/${job.jobId}/stream`}
                className="w-full h-full object-contain"
                alt="AI Processing Stream"
                onError={() => setStatus("FAILED")}
              />
            ) : (
              <VideoPlaceholder status={status} error={job?.error ?? null} />
            )}

            {/* Mode badge overlay */}
            {modeMeta && (
              <div className={`absolute top-3 left-3 inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold border ${MODE_COLOR[modeMeta.color]}`}>
                <modeMeta.icon className="w-3 h-3" />
                {modeMeta.subtitle}
              </div>
            )}
          </div>

          {/* Result summary panel — shows when job exists */}
          {job && (
            <div className="rounded-xl border border-border bg-card p-4 shadow-sm">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-xs">
                <ResultField label="Status">
                  <StatusChip status={status} />
                </ResultField>
                <ResultField label="Job ID">
                  <span className="font-mono text-muted-foreground truncate">{job.jobId.slice(0, 8)}…</span>
                </ResultField>
                <ResultField label="Mode">
                  <span>{MODES.find(m => m.id === job.mode)?.subtitle ?? job.mode}</span>
                </ResultField>
                <ResultField label="Source">
                  <span className="truncate">
                    {job.source.startsWith("upload:")
                      ? uploadedFile?.originalName ?? job.source
                      : job.source === "webcam"
                      ? "Default Webcam"
                      : job.source}
                  </span>
                </ResultField>
              </div>
            </div>
          )}

        </div>
      </div>
    </div>
  )
}

// ── Sub-components ──────────────────────────────────────────────────────

function PanelCard({ title, icon: Icon, children }: { title: string; icon: any; children: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-border bg-card shadow-sm">
      <div className="px-4 py-3 border-b border-border flex items-center gap-2">
        <Icon className="w-3.5 h-3.5 text-muted-foreground" />
        <span className="section-title">{title}</span>
      </div>
      <div className="p-4 space-y-3">
        {children}
      </div>
    </div>
  )
}

function VideoFileSelector({
  uploaded, uploading, error, isDragOver, disabled,
  fileInputRef, onFileInputChange, onDrop, onDragOver, onDragLeave, onClear, onChooseClick,
}: {
  uploaded:           UploadedFile | null
  uploading:          boolean
  error:              string | null
  isDragOver:         boolean
  disabled:           boolean
  fileInputRef:       React.RefObject<HTMLInputElement | null>
  onFileInputChange:  (e: React.ChangeEvent<HTMLInputElement>) => void
  onDrop:             (e: React.DragEvent) => void
  onDragOver:         (e: React.DragEvent) => void
  onDragLeave:        () => void
  onClear:            () => void
  onChooseClick:      () => void
}) {
  if (uploaded) {
    return (
      <div className="rounded-lg border border-green-500/30 bg-green-500/5 p-4 space-y-2">
        <div className="flex items-start justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <CheckCircle2 className="w-4 h-4 text-green-400 shrink-0" />
            <div>
              <p className="text-sm font-medium text-foreground">{uploaded.originalName}</p>
              <p className="text-xs text-muted-foreground">{fmtBytes(uploaded.sizeBytes)}</p>
            </div>
          </div>
          {!disabled && (
            <button onClick={onClear} className="text-muted-foreground hover:text-foreground transition-colors shrink-0 mt-0.5">
              <X className="w-4 h-4" />
            </button>
          )}
        </div>
        {!disabled && (
          <button onClick={onClear} className="btn-secondary w-full text-xs">
            <RefreshCw className="w-3 h-3" />
            Change Video
          </button>
        )}
      </div>
    )
  }

  return (
    <div className="space-y-2">
      <input
        ref={fileInputRef}
        type="file"
        accept=".mp4,.avi,.mov,.mkv,.webm,video/*"
        className="hidden"
        onChange={onFileInputChange}
        disabled={disabled || uploading}
      />

      <div
        className={`drop-zone select-none ${isDragOver ? "drop-zone-hover" : ""} ${disabled ? "opacity-50 cursor-not-allowed" : ""}`}
        onDrop={onDrop}
        onDragOver={onDragOver}
        onDragLeave={onDragLeave}
        onClick={onChooseClick}
      >
        {uploading ? (
          <div className="flex flex-col items-center gap-3 py-2">
            <Loader2 className="w-8 h-8 text-primary animate-spin" />
            <p className="text-sm text-muted-foreground">Uploading to server…</p>
          </div>
        ) : (
          <div className="flex flex-col items-center gap-3 py-2">
            <div className="w-12 h-12 rounded-xl border border-border bg-muted/40 flex items-center justify-center">
              <Upload className="w-5 h-5 text-muted-foreground" />
            </div>
            <div>
              <p className="text-sm font-medium text-foreground">Upload surveillance video</p>
              <p className="text-xs text-muted-foreground mt-1">Drag & drop a video here, or</p>
            </div>
            <button
              type="button"
              className="btn-secondary text-xs pointer-events-none"
            >
              <FileVideo className="w-3.5 h-3.5" />
              Choose Video
            </button>
            <p className="text-[10px] text-muted-foreground/60">MP4 · AVI · MOV · MKV · WEBM</p>
          </div>
        )}
      </div>

      {error && (
        <div className="flex items-start gap-2 text-xs text-red-400 bg-red-400/10 border border-red-400/20 rounded-lg p-2.5">
          <AlertTriangle className="w-3 h-3 shrink-0 mt-0.5" />
          {error}
        </div>
      )}
    </div>
  )
}

function VideoPlaceholder({ status, error }: { status: string; error: string | null }) {
  const content: Record<string, { icon: JSX.Element; text: string; sub?: string }> = {
    IDLE: {
      icon: <MonitorPlay className="w-10 h-10 text-muted-foreground/40" />,
      text: "Select a source and start processing.",
      sub:  "The video stream will appear here.",
    },
    STARTING: {
      icon: <Loader2 className="w-10 h-10 text-amber-400 animate-spin" />,
      text: "Starting AI processing…",
      sub:  "Loading model and opening video source.",
    },
    STOPPING: {
      icon: <Loader2 className="w-10 h-10 text-amber-400 animate-spin" />,
      text: "Stopping…",
      sub:  "Releasing capture device.",
    },
    STOPPED: {
      icon: <Square className="w-10 h-10 text-muted-foreground/40" />,
      text: "Processing stopped.",
      sub:  "Click Reset to start a new job.",
    },
    COMPLETED: {
      icon: <CheckCircle2 className="w-10 h-10 text-green-400/60" />,
      text: "Processing completed.",
      sub:  "Video file reached end of stream.",
    },
    FAILED: {
      icon: <AlertTriangle className="w-10 h-10 text-red-400/60" />,
      text: "Processing failed.",
      sub:  error ?? "An unknown error occurred.",
    },
  }

  const c = content[status] || content.IDLE
  return (
    <div className="absolute inset-0 flex flex-col items-center justify-center gap-4 text-center p-8">
      {c.icon}
      <div>
        <p className="text-sm font-medium text-muted-foreground">{c.text}</p>
        {c.sub && <p className="text-xs text-muted-foreground/60 mt-1">{c.sub}</p>}
      </div>
    </div>
  )
}

function ResultField({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-muted-foreground/60 uppercase text-[10px] tracking-wider font-medium">{label}</span>
      <div className="text-xs font-medium text-foreground">{children}</div>
    </div>
  )
}
