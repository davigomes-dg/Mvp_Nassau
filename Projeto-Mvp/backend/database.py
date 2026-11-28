"""Configuração e conexão com o banco de dados SQLite."""
from contextlib import contextmanager
from pathlib import Path
import sqlite3

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_PATH = PROJECT_ROOT / "data" / "database.db"
SCHEMA_PATH = PROJECT_ROOT / "data" / "schema.sql"


@contextmanager
def get_connection():
    """Abre uma conexão SQLite e garante commit, rollback e fechamento."""
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 10000")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database():
    """Cria o esquema ativo e carrega o catálogo de cursos de referência."""
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    course_seed = PROJECT_ROOT / "data" / "cursos_ies_seed.sql"
    with get_connection() as connection:
        connection.executescript(schema)
        _ensure_course_columns(connection)
        if course_seed.exists():
            connection.executescript(course_seed.read_text(encoding="utf-8"))


def _ensure_course_columns(connection):
    """Completa colunas de catálogo em bancos criados pela estrutura anterior."""
    existing = {
        row["name"] for row in connection.execute("PRAGMA table_info(cursos_ies)")
    }
    for name, declaration in (
        ("uf", "TEXT"),
        ("turno", "TEXT"),
        ("pesos_json", "TEXT"),
        ("slug", "TEXT"),
    ):
        if name not in existing:
            connection.execute(f"ALTER TABLE cursos_ies ADD COLUMN {name} {declaration}")
