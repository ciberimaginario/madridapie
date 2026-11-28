"""
Acceso a la BD DuckDB de Madrid Vertical.

DuckDB maneja connections locales por thread. Usamos un factory de conexiones
read-only para permitir lecturas concurrentes desde gunicorn con múltiples workers.
"""
import duckdb
from contextlib import contextmanager
from flask import current_app


@contextmanager
def get_db():
    """Context manager que devuelve una conexión read-only a la DB."""
    conn = duckdb.connect(current_app.config["DB_PATH"], read_only=True)
    try:
        yield conn
    finally:
        conn.close()


def query_df(sql, params=None):
    """Ejecuta una query y devuelve un DataFrame."""
    with get_db() as db:
        if params:
            return db.execute(sql, params).df()
        return db.execute(sql).df()


def query_one(sql, params=None):
    """Ejecuta una query y devuelve la primera fila como dict."""
    with get_db() as db:
        if params:
            result = db.execute(sql, params).fetchone()
        else:
            result = db.execute(sql).fetchone()
        if not result:
            return None
        columns = [d[0] for d in db.description]
        return dict(zip(columns, result))


def query_all(sql, params=None):
    """Ejecuta una query y devuelve todas las filas como lista de dicts."""
    with get_db() as db:
        if params:
            cursor = db.execute(sql, params)
        else:
            cursor = db.execute(sql)
        columns = [d[0] for d in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]
