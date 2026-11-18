# IBVAP — PostgreSQL + pgvector + RAG + Ollama

This version uses the simplified final six-table schema:

1. cameras
2. detections
3. vehicles
4. events
5. evidence
6. event_documents

## Architecture

```text
Modes 1/2/3
   |
   v
AI event
   |
   +--> PostgreSQL events
   +--> detections / vehicles
   +--> evidence
   |
   +--> event_documents
          |
          +--> Ollama embedding
          +--> pgvector
```

Investigation:

```text
User question
   |
   v
FastAPI /api/investigate
   |
   v
Ollama embedding
   |
   v
pgvector semantic search
   |
   v
event_id(s)
   |
   v
PostgreSQL authoritative lookup
   |
   v
events + evidence + vehicles
   |
   v
Ollama
   |
   v
Grounded answer
```

Ollama never receives unrestricted database access.

## Database

Create a PostgreSQL database named `ibvap`, then enable pgvector and the six tables:

```powershell
& "C:\Users\R RAHUL\AppData\Local\Programs\Python\Python310\python.exe" database\setup_database.py
```

Set PostgreSQL connection values in environment variables or `.env.example`.

## Ollama

Install/start Ollama and pull:

```text
llama3.1
nomic-embed-text
```

The schema uses `VECTOR(768)` because `nomic-embed-text` is expected to produce 768-dimensional embeddings.

If another embedding model is selected, change the vector dimension in `database/schema.sql` to match that model before creating the table/index.

## Start everything

```powershell
run_ibvap_full.bat
```

Or start separately:

```powershell
run_investigation_api.bat
```

and:

```powershell
run_dashboard.bat
```

## Evidence

Meaningful mode events are saved to:

```text
evidence/
├── events.csv
├── snapshots/
│   ├── mode_1/
│   ├── mode_2/
│   └── mode_3/
└── CAM-01/
```

PostgreSQL stores the authoritative event and snapshot path. `event_documents` stores the derived text and embedding used for semantic retrieval.

## CSV

The local evidence CSV retains:

```text
cam_no
mode
timestamp
event
screenshot_location
specifications
```

The database is the authoritative source for investigation. CSV is an operational/export record.

## Important schema limitation

The simplified `vehicles` table contains `track_id` but not `camera_id`. Therefore track IDs are assumed to be unique enough for the intended deployment. If multiple cameras can reuse the same track IDs simultaneously, add `camera_id` to `vehicles` in a later schema revision.
