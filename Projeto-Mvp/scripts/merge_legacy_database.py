"""Importa os dados do banco Notaê antigo para o banco ativo, preservando cópias."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
import shutil
import sqlite3
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
from backend.database import DATABASE_PATH, PROJECT_ROOT, initialize_database


LEGACY_PATH = PROJECT_ROOT / "legacy" / "Notae.db"


def backup_active_database() -> Path | None:
    if not DATABASE_PATH.exists():
        return None

    backup_dir = PROJECT_ROOT / "data" / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_path = backup_dir / f"database-before-merge-{timestamp}.db"
    shutil.copy2(DATABASE_PATH, backup_path)
    return backup_path


def import_table(
    source: sqlite3.Connection,
    target: sqlite3.Connection,
    table: str,
    columns: tuple[str, ...],
) -> int:
    quoted_columns = ", ".join(f'"{column}"' for column in columns)
    placeholders = ", ".join("?" for _ in columns)
    rows = source.execute(
        f'SELECT {quoted_columns} FROM "{table}" ORDER BY id'
    ).fetchall()
    target.executemany(
        f'INSERT OR IGNORE INTO "{table}" ({quoted_columns}) VALUES ({placeholders})',
        rows,
    )
    return len(rows)


def archive_unlinked_records(connection: sqlite3.Connection) -> tuple[int, int]:
    connection.execute(
        """CREATE TABLE IF NOT EXISTS archived_auth_tokens (
            token_hash TEXT PRIMARY KEY, user_id INTEGER, expires_at INTEGER, created_at TEXT
        )"""
    )
    connection.execute(
        """CREATE TABLE IF NOT EXISTS archived_student_profiles (
            user_id INTEGER PRIMARY KEY, linguagens REAL, ciencias_humanas REAL,
            ciencias_natureza REAL, matematica REAL, redacao REAL,
            cidade TEXT, estado TEXT, updated_at TEXT
        )"""
    )
    token_count = connection.execute(
        """INSERT OR IGNORE INTO archived_auth_tokens
           SELECT token_hash, user_id, expires_at, created_at FROM auth_tokens
           WHERE user_id NOT IN (SELECT id FROM users)"""
    ).rowcount
    profile_count = connection.execute(
        """INSERT OR IGNORE INTO archived_student_profiles
           SELECT user_id, linguagens, ciencias_humanas, ciencias_natureza,
                  matematica, redacao, cidade, estado, updated_at
           FROM student_profiles
           WHERE user_id NOT IN (SELECT id FROM users)"""
    ).rowcount
    connection.execute(
        "DELETE FROM auth_tokens WHERE user_id NOT IN (SELECT id FROM users)"
    )
    connection.execute(
        "DELETE FROM student_profiles WHERE user_id NOT IN (SELECT id FROM users)"
    )
    return max(token_count, 0), max(profile_count, 0)


def main() -> None:
    if not LEGACY_PATH.is_file():
        if DATABASE_PATH.is_file():
            connection = sqlite3.connect(DATABASE_PATH)
            try:
                tables = {
                    row[0]
                    for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }
                if {"alunos", "cursos_ies"}.issubset(tables):
                    print("O banco ativo já contém as tabelas unificadas; nada a importar.")
                    return
            finally:
                connection.close()
        raise SystemExit(f"Banco legado não encontrado: {LEGACY_PATH}")

    backup_path = backup_active_database()
    initialize_database()

    source = sqlite3.connect(f"file:{LEGACY_PATH.as_posix()}?mode=ro", uri=True)
    source.row_factory = sqlite3.Row
    target = sqlite3.connect(DATABASE_PATH)
    target.row_factory = sqlite3.Row
    target.execute("PRAGMA foreign_keys = OFF")
    try:
        target.execute("BEGIN IMMEDIATE")
        archived_tokens, archived_profiles = archive_unlinked_records(target)

        student_count = import_table(
            source,
            target,
            "alunos",
            ("id", "nome", "nota_enem", "cidade", "cpf", "idade", "telefone", "email", "senha"),
        )
        course_count = import_table(
            source,
            target,
            "cursos_ies",
            ("id", "instituicao", "curso", "nota_corte", "cidade"),
        )
        target.commit()

        integrity = target.execute("PRAGMA integrity_check").fetchone()[0]
        foreign_key_errors = target.execute("PRAGMA foreign_key_check").fetchall()
        if integrity != "ok" or foreign_key_errors:
            raise RuntimeError(
                f"Verificação do banco falhou: integrity={integrity}, "
                f"foreign_key_errors={len(foreign_key_errors)}"
            )

        student_total = target.execute("SELECT COUNT(*) FROM alunos").fetchone()[0]
        course_total = target.execute("SELECT COUNT(*) FROM cursos_ies").fetchone()[0]
        print(f"Alunos importados: {student_count}; total preservado: {student_total}")
        print(f"Cursos encontrados no legado: {course_count}; catálogo unificado: {course_total}")
        print(
            "Registros sem conta vinculada arquivados: "
            f"{archived_tokens} tokens e {archived_profiles} perfis."
        )
        print(f"Banco legado mantido em: {LEGACY_PATH}")
        if backup_path:
            print(f"Cópia do banco ativo anterior: {backup_path}")
    except Exception:
        target.rollback()
        raise
    finally:
        source.close()
        target.close()


if __name__ == "__main__":
    main()
