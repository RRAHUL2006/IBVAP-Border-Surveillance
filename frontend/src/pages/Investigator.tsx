import { useState, useEffect, useRef } from "react"
import { useSearchParams, Link } from "react-router-dom"
import { fetchJson } from "../services/api/client"
import { Search, Bot, User, Loader2, AlertTriangle, Database, ChevronRight, Sparkles } from "lucide-react"

type InvestigatorPhase =
  | "READY"
  | "SEARCHING"
  | "RETRIEVING"
  | "GENERATING"
  | "DONE"
  | "NO_RESULTS"
  | "INSUFFICIENT"
  | "UNAVAILABLE"
  | "ERROR"

const PHASE_LABELS: Record<InvestigatorPhase, string> = {
  READY:        "Ready — enter a question below",
  SEARCHING:    "Searching event database…",
  RETRIEVING:   "Retrieving evidence…",
  GENERATING:   "Generating grounded answer…",
  DONE:         "Answer ready",
  NO_RESULTS:   "No matching events found",
  INSUFFICIENT: "Insufficient evidence",
  UNAVAILABLE:  "AI service unavailable",
  ERROR:        "An error occurred",
}

const EXAMPLE_QUERIES = [
  "What happened around CAM-01?",
  "Show recent intrusion events",
  "Were any vehicles detected after midnight?",
  "Summarise all loitering events",
]

export default function Investigator() {
  const [searchParams] = useSearchParams()
  const initialQuery = searchParams.get("q") || ""

  const [query,   setQuery]   = useState(initialQuery)
  const [phase,   setPhase]   = useState<InvestigatorPhase>("READY")
  const [result,  setResult]  = useState<any>(null)
  const [error,   setError]   = useState<string | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (initialQuery.trim()) {
      runInvestigation(initialQuery)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const runInvestigation = async (q: string) => {
    if (!q.trim()) return
    setResult(null)
    setError(null)
    setPhase("SEARCHING")

    try {
      // Phase progression for UX feedback
      const timer1 = setTimeout(() => setPhase("RETRIEVING"), 800)
      const timer2 = setTimeout(() => setPhase("GENERATING"), 1800)

      const data = await fetchJson("/api/investigate", {
        method: "POST",
        body: JSON.stringify({ question: q.trim(), limit: 8 }),
      })

      clearTimeout(timer1)
      clearTimeout(timer2)

      if (!data.events || data.events.length === 0) {
        setPhase("NO_RESULTS")
        return
      }
      if (data.answer === "Insufficient evidence in the database.") {
        setPhase("INSUFFICIENT")
        return
      }

      setResult({ ...data, query: q.trim() })
      setPhase("DONE")
    } catch (err: any) {
      const msg = err.message || ""
      if (msg.toLowerCase().includes("502") || msg.toLowerCase().includes("unavailable") || msg.toLowerCase().includes("ollama")) {
        setPhase("UNAVAILABLE")
      } else {
        setPhase("ERROR")
        setError(msg)
      }
    }
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    runInvestigation(query)
  }

  const isLoading = phase === "SEARCHING" || phase === "RETRIEVING" || phase === "GENERATING"

  return (
    <div className="flex flex-col h-full gap-6 max-w-4xl mx-auto">

      {/* Header */}
      <div>
        <div className="flex items-center gap-2.5 mb-1">
          <div className="w-8 h-8 rounded-lg bg-purple-500/15 border border-purple-500/30 flex items-center justify-center">
            <Sparkles className="w-4 h-4 text-purple-400" />
          </div>
          <h2 className="page-title">AI Investigator</h2>
        </div>
        <p className="text-sm text-muted-foreground">
          Semantic investigation powered by pgvector + Ollama — answers grounded in retrieved IBVAP records.
        </p>
      </div>

      {/* Query form */}
      <form onSubmit={handleSubmit} className="flex gap-2">
        <div className="relative flex-1">
          <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground pointer-events-none" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={e => setQuery(e.target.value)}
            placeholder="e.g. 'What happened around CAM-01 at 2 AM?' or 'Show intrusion events'"
            className="field-input h-11 pl-10 pr-4 text-sm"
            disabled={isLoading}
          />
        </div>
        <button
          type="submit"
          disabled={isLoading || !query.trim()}
          className="btn-primary h-11 px-5"
        >
          {isLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Search className="w-4 h-4" />}
          Investigate
        </button>
      </form>

      {/* Phase / status bar */}
      <div className="flex items-center gap-2 text-xs text-muted-foreground">
        {isLoading && <div className="w-3 h-3 border border-primary border-t-transparent rounded-full animate-spin" />}
        <span>{PHASE_LABELS[phase]}</span>
      </div>

      {/* Example queries — shown only when READY and no result */}
      {phase === "READY" && !result && (
        <div className="space-y-2">
          <p className="text-xs text-muted-foreground/60">Try an example:</p>
          <div className="flex flex-wrap gap-2">
            {EXAMPLE_QUERIES.map(q => (
              <button
                key={q}
                onClick={() => { setQuery(q); runInvestigation(q) }}
                className="text-xs px-3 py-1.5 rounded-full border border-border hover:border-primary/40 hover:bg-primary/5 text-muted-foreground hover:text-foreground transition-all duration-150"
              >
                {q}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Unavailable / error states */}
      {(phase === "UNAVAILABLE" || phase === "NO_RESULTS" || phase === "INSUFFICIENT" || phase === "ERROR") && (
        <StateMessage phase={phase} error={error} />
      )}

      {/* Results */}
      {result && phase === "DONE" && (
        <div className="flex-1 min-h-0 overflow-y-auto space-y-6 pb-6">

          {/* Question bubble */}
          <div className="flex gap-3 items-start">
            <div className="w-8 h-8 rounded-full bg-muted border border-border flex items-center justify-center shrink-0">
              <User className="w-4 h-4 text-muted-foreground" />
            </div>
            <div className="bg-muted/60 border border-border px-4 py-3 rounded-xl rounded-tl-none max-w-2xl">
              <p className="text-sm">{result.query}</p>
            </div>
          </div>

          {/* AI answer bubble */}
          <div className="flex gap-3 items-start">
            <div className="w-8 h-8 rounded-full bg-purple-500/15 border border-purple-500/30 flex items-center justify-center shrink-0">
              <Bot className="w-4 h-4 text-purple-400" />
            </div>
            <div className="flex-1 max-w-2xl">
              {/* Grounding label */}
              <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[10px] font-semibold bg-purple-500/10 border border-purple-500/20 text-purple-400 mb-3">
                <Database className="w-2.5 h-2.5" />
                Grounded in Retrieved Evidence
              </div>

              <div className="bg-card border border-border px-5 py-4 rounded-xl rounded-tl-none shadow-sm">
                <div className="text-sm text-foreground leading-relaxed whitespace-pre-wrap">
                  {result.answer}
                </div>
              </div>
            </div>
          </div>

          {/* Retrieved events */}
          {result.events && result.events.length > 0 && (
            <div className="rounded-xl border border-border bg-card shadow-sm">
              <div className="px-5 py-3 border-b border-border flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Database className="w-3.5 h-3.5 text-muted-foreground" />
                  <span className="text-sm font-semibold">Retrieved Evidence</span>
                  <span className="text-xs text-muted-foreground">({result.events.length} records)</span>
                </div>
              </div>
              <div className="divide-y divide-border/50">
                {result.events.map((ev: any, idx: number) => (
                  <div key={idx} className="px-5 py-3 flex items-center justify-between gap-4 hover:bg-muted/20 transition-colors group">
                    <div className="flex items-start gap-3 flex-1 min-w-0">
                      <div className="w-1.5 h-1.5 rounded-full bg-purple-400 shrink-0 mt-2" />
                      <div className="flex-1 min-w-0">
                        <p className="font-mono text-xs text-primary truncate">{ev.event_id}</p>
                        <p className="text-xs text-muted-foreground mt-0.5">
                          {ev.event_type} · {ev.camera_id} · {ev.object_type || "—"}
                        </p>
                      </div>
                    </div>
                    <div className="flex items-center gap-3 shrink-0">
                      <span className="text-xs text-muted-foreground font-mono hidden sm:block">
                        {new Date(ev.timestamp).toLocaleString()}
                      </span>
                      <Link
                        to={`/events/${ev.event_id}`}
                        className="inline-flex items-center gap-1 text-xs text-primary hover:underline opacity-0 group-hover:opacity-100 transition-opacity"
                      >
                        Details <ChevronRight className="w-3 h-3" />
                      </Link>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

function StateMessage({ phase, error }: { phase: InvestigatorPhase; error: string | null }) {
  const configs: Partial<Record<InvestigatorPhase, { icon: any; title: string; body: string; cls: string }>> = {
    UNAVAILABLE: {
      icon: AlertTriangle,
      title: "AI Service Unavailable",
      body: "The Ollama language model service is not reachable. Start Ollama locally to enable AI investigation.",
      cls: "border-amber-500/30 bg-amber-500/5 text-amber-400",
    },
    NO_RESULTS: {
      icon: Search,
      title: "No Results Found",
      body: "No matching events were found for your query. Try different keywords or run an AI processing job first.",
      cls: "border-border bg-muted/20 text-muted-foreground",
    },
    INSUFFICIENT: {
      icon: Database,
      title: "Insufficient Evidence",
      body: "Events were retrieved but the database does not contain enough evidence to answer this question.",
      cls: "border-border bg-muted/20 text-muted-foreground",
    },
    ERROR: {
      icon: AlertTriangle,
      title: "Investigation Error",
      body: error || "An unexpected error occurred while processing your query.",
      cls: "border-red-500/30 bg-red-500/5 text-red-400",
    },
  }
  const c = configs[phase]
  if (!c) return null
  const Icon = c.icon
  return (
    <div className={`rounded-xl border p-5 flex items-start gap-4 ${c.cls}`}>
      <Icon className="w-5 h-5 shrink-0 mt-0.5" />
      <div>
        <p className="font-semibold text-sm">{c.title}</p>
        <p className="text-sm mt-1 opacity-80">{c.body}</p>
      </div>
    </div>
  )
}
