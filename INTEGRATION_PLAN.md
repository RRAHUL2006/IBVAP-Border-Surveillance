# IBVAP Integration Plan

The supplied working Modes 1–3 remain the base project.

Next layers:

1. PostgreSQL — authoritative source of surveillance facts.
2. pgvector — semantic retrieval from `event_documents`.
3. RAG — returns relevant `event_id` values.
4. PostgreSQL — authoritative lookup using those event IDs.
5. Ollama — explains only the retrieved authoritative evidence.
6. FastAPI — exposes `/api/investigate` and health endpoints.
7. Investigation UI — added after the database schema is wired.
8. Mode 4 — intrusion and suspicious activity, writing to the same event/evidence pipeline.

Do not replace the working Modes 1–3. They are the foundation of this package.

IMPORTANT: the final supplied database schema must be copied into `database/schema.sql` before enabling database initialization. The schema-specific embedding dimension and any exact column names must be taken from that schema rather than guessed.
