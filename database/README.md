# PostgreSQL + pgvector integration

This folder is the next integration layer for IBVAP. The existing Modes 1–3 are kept intact.

Place the final database schema supplied for the project in this folder as `schema.sql` before running the database initialization.

Required architecture:

User question -> FastAPI -> RAG/event_documents -> event_id -> PostgreSQL authoritative lookup -> Ollama -> grounded answer.
