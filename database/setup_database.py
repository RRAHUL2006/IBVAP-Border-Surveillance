import os
from pathlib import Path

import psycopg2
from dotenv import load_dotenv


# ============================================================
# PROJECT ROOT
# ============================================================

ROOT = Path(__file__).resolve().parents[1]


# ============================================================
# LOAD .ENV FROM PROJECT ROOT
# ============================================================

ENV_FILE = ROOT / ".env"

if not ENV_FILE.exists():
    raise FileNotFoundError(
        f".env file not found:\n{ENV_FILE}"
    )

load_dotenv(
    ENV_FILE,
    override=True
)


# ============================================================
# LOAD DATABASE SCHEMA
# ============================================================

SCHEMA_FILE = (
    ROOT
    / "database"
    / "schema.sql"
)

if not SCHEMA_FILE.exists():
    raise FileNotFoundError(
        f"schema.sql not found:\n{SCHEMA_FILE}"
    )

schema = SCHEMA_FILE.read_text(
    encoding="utf-8"
)


# ============================================================
# DATABASE CONNECTION
# ============================================================

def dsn():

    database = os.getenv(
        "POSTGRES_DB",
        "ibvap"
    )

    user = os.getenv(
        "POSTGRES_USER",
        "postgres"
    )

    password = os.getenv(
        "POSTGRES_PASSWORD",
        ""
    )

    host = os.getenv(
        "POSTGRES_HOST",
        "127.0.0.1"
    )

    port = os.getenv(
        "POSTGRES_PORT",
        "5432"
    )

    return (
        f"dbname={database} "
        f"user={user} "
        f"password={password} "
        f"host={host} "
        f"port={port}"
    )


# ============================================================
# SAFE CONNECTION DISPLAY
# ============================================================

def masked_dsn():

    password = os.getenv(
        "POSTGRES_PASSWORD",
        ""
    )

    return dsn().replace(
        password,
        "***"
    )


# ============================================================
# MAIN
# ============================================================

def main():

    print()
    print("=" * 60)
    print("IBVAP DATABASE SETUP")
    print("=" * 60)

    print(
        f"Project root : {ROOT}"
    )

    print(
        f".env file    : {ENV_FILE}"
    )

    print(
        f"Target       : {masked_dsn()}"
    )

    print()

    # --------------------------------------------------------
    # Validate required settings
    # --------------------------------------------------------

    required = [
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "POSTGRES_HOST",
        "POSTGRES_PORT",
    ]

    missing = [
        key
        for key in required
        if not os.getenv(key)
    ]

    if missing:

        raise RuntimeError(
            "Missing database settings in .env: "
            + ", ".join(missing)
        )

    # --------------------------------------------------------
    # Connect
    # --------------------------------------------------------

    print(
        "Connecting to PostgreSQL..."
    )

    with psycopg2.connect(
        dsn()
    ) as conn:

        print(
            "PostgreSQL connection: OK"
        )

        with conn.cursor() as cur:

            print(
                "Applying IBVAP database schema..."
            )

            cur.execute(
                schema
            )

        conn.commit()

    print()
    print(
        "SUCCESS: PostgreSQL schema and pgvector are ready."
    )
    print()


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    main()