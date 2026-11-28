"""API de catálogo e simulação dos cursos armazenados no SQLite unificado."""
import json

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from backend.database import get_connection, initialize_database


app = FastAPI(
    title="API Notaê — cursos e simulação",
    description=(
        "Catálogo de cursos e notas de corte de referência em Sergipe. "
        "A simulação ponderada considera apenas cursos com pesos cadastrados."
    ),
    version="2.0.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5500", "http://localhost:5500"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)


class NotasEnemInput(BaseModel):
    linguagens: float = Field(..., ge=0, le=1000)
    humanas: float = Field(..., ge=0, le=1000)
    natureza: float = Field(..., ge=0, le=1000)
    matematica: float = Field(..., ge=0, le=1000)
    redacao: float = Field(..., ge=0, le=1000)
    cidade: str | None = "Aracaju"
    uf: str | None = "SE"


def _course_from_row(row):
    weights = json.loads(row["pesos_json"]) if row["pesos_json"] else None
    return {
        "id": str(row["id"]),
        "slug": row["slug"],
        "nome": row["curso"],
        "instituicao": row["instituicao"],
        "nota_corte_referencia": float(row["nota_corte"]),
        "cidade": row["cidade"],
        "uf": row["uf"],
        "turno": row["turno"],
        "pesos": weights,
    }


def _query_courses(turno: str | None = None, cidade: str | None = None,
                   weighted_only: bool = False):
    conditions = []
    parameters = []
    if turno:
        conditions.append("lower(COALESCE(turno, '')) LIKE ?")
        parameters.append(f"%{turno.lower()}%")
    if cidade:
        conditions.append("lower(cidade) = lower(?)")
        parameters.append(cidade.strip())
    if weighted_only:
        conditions.append("pesos_json IS NOT NULL AND trim(pesos_json) <> ''")

    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    with get_connection() as connection:
        rows = connection.execute(
            "SELECT id, slug, curso, instituicao, nota_corte, cidade, uf, turno, pesos_json "
            "FROM cursos_ies" + where + " ORDER BY instituicao, curso, id",
            parameters,
        ).fetchall()
    return [_course_from_row(row) for row in rows]


@app.on_event("startup")
def ensure_database_ready():
    initialize_database()


@app.get("/")
def info_catalogo():
    with get_connection() as connection:
        total_courses, institutions = connection.execute(
            "SELECT COUNT(*), COUNT(DISTINCT instituicao) FROM cursos_ies"
        ).fetchone()
    return {
        "catalogo": "Sergipe",
        "total_cursos": total_courses,
        "total_instituicoes": institutions,
    }


@app.get("/cursos")
def listar_cursos(turno: str | None = None, cidade: str | None = None):
    courses = _query_courses(turno=turno, cidade=cidade)
    return {
        "unidade": "Catálogo de instituições em Sergipe",
        "total_cursos": len(courses),
        "cursos": courses,
    }


@app.get("/cursos/{curso_id}")
def detalhar_curso(curso_id: str):
    with get_connection() as connection:
        if curso_id.isdecimal():
            row = connection.execute(
                "SELECT id, slug, curso, instituicao, nota_corte, cidade, uf, turno, pesos_json "
                "FROM cursos_ies WHERE id = ?",
                (int(curso_id),),
            ).fetchone()
        else:
            row = connection.execute(
                "SELECT id, slug, curso, instituicao, nota_corte, cidade, uf, turno, pesos_json "
                "FROM cursos_ies WHERE lower(slug) = lower(?)",
                (curso_id,),
            ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Curso não encontrado.")
    return _course_from_row(row)


@app.post("/simular")
def simular_cursos(payload: NotasEnemInput):
    scores = {
        "linguagens": payload.linguagens,
        "humanas": payload.humanas,
        "natureza": payload.natureza,
        "matematica": payload.matematica,
        "redacao": payload.redacao,
    }
    weighted_courses = _query_courses(weighted_only=True)
    simulations = []

    for course in weighted_courses:
        weights = course["pesos"]
        weighted_average = round(
            sum(scores[area] * weights[area] for area in weights)
            / sum(weights.values()),
            2,
        )
        cutoff = course["nota_corte_referencia"]
        difference = round(weighted_average - cutoff, 2)
        simulations.append(
            {
                "curso_id": course["id"],
                "curso": course["nome"],
                "instituicao": course["instituicao"],
                "cidade": course["cidade"],
                "uf": course["uf"],
                "turno": course["turno"],
                "media_ponderada": weighted_average,
                "nota_corte_referencia": cutoff,
                "alcanca_corte": weighted_average >= cutoff,
                "diferenca_pontos": difference,
            }
        )

    units = sorted(
        {
            f"{course['instituicao']} — {course['cidade']}/{course['uf']}"
            for course in weighted_courses
        }
    )
    return {
        "unidade": ", ".join(units),
        "local_informado": f"{payload.cidade or ''} - {payload.uf or ''}".strip(" -"),
        "observacao": (
            "A simulação ponderada inclui somente cursos com pesos cadastrados. "
            "O catálogo completo está disponível em /cursos."
        ),
        "resultados": simulations,
    }
