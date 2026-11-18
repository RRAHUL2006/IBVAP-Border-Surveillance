# IBVAP PostgreSQL + pgvector setup

This build uses exactly these six application tables:

1. cameras
2. detections
3. vehicles
4. events
5. evidence
6. event_documents

## 1. Create the database

Create a PostgreSQL database named `ibvap`.

Example in psql:

```sql
CREATE DATABASE ibvap;
```

Then connect to `ibvap`.

## 2. Create the six tables

Run:

```powershell
psql -U postgres -d ibvap -f database\schema.sql
```

Or:

```powershell
& "C:\Users\R RAHUL\AppData\Local\Programs\Python\Python310\python.exe" database\setup_database.py
```

The Python setup script assumes the `ibvap` database already exists.

## 3. Configure connection

Set these environment variables:

```text
POSTGRES_DB=ibvap
POSTGRES_USER=postgres
POSTGRES_PASSWORD=YOUR_PASSWORD
POSTGRES_HOST=127.0.0.1
POSTGRES_PORT=5432
```

Or use:

```text
IBVAP_DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@127.0.0.1:5432/ibvap
```

## 4. Start Ollama

The application uses Ollama for both embeddings and grounded answer generation.

Recommended models:

```text
nomic-embed-text
llama3.1
```

The database uses `VECTOR(768)` for `nomic-embed-text`.

## 5. Start API

```powershell
run_investigation_api.bat
```

Check:

```text
http://127.0.0.1:8000/api/health
```

## 6. Start dashboard

```powershell
run_dashboard.bat
```

Or:

```powershell
run_ibvap_full.bat
```

## 7. Investigation

Inside the dashboard:

`INVESTIGATION ASSISTANT`

Question:

```text
What vehicles were detected on CAM-01?
```

Pipeline:

```text
Question
  -> Ollama embedding
  -> pgvector event_documents search
  -> event_id
  -> PostgreSQL authoritative lookup
  -> events/evidence/vehicles
  -> Ollama grounded answer
```

Ollama is not given unrestricted database access.
