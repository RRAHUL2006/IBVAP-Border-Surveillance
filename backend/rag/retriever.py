
from backend.database import connection, vector_literal
from psycopg2.extras import RealDictCursor

def search_event_documents(query_embedding, limit=8):
    vector = vector_literal(query_embedding)
    with connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT
                    document_id,
                    event_id,
                    content,
                    zone,
                    description,
                    specifications,
                    1 - (embedding <=> %s::vector) AS similarity
                FROM event_documents
                WHERE embedding IS NOT NULL
                ORDER BY embedding <=> %s::vector
                LIMIT %s
            """, (vector, vector, int(limit)))
            return [dict(r) for r in cur.fetchall()]
