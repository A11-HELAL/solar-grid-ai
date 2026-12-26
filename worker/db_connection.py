"""Database connection helper for worker jobs."""

import os

import psycopg


def get_connection() -> psycopg.Connection:
    """Open a PostgreSQL connection using the DATABASE_URL environment variable."""
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL environment variable is not set.")
    return psycopg.connect(database_url, connect_timeout=5)