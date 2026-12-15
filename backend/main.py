## @file main.py
## @brief API RESTful con FastAPI y SQLite para el Sistema Escolar RBAC.
## @details Gestiona autenticación con `bcrypt`, administración de usuarios,
##          catálogo de materias, horarios, asistencia, bitácora de auditoría
##          y calificaciones, con manejo centralizado de errores y logging.
## @version 1.1.0

import hmac
import json
import logging
import math
import sqlite3
import os
import tempfile
import uuid

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal, Optional

import bcrypt
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from pydantic import BaseModel, Field


PDF_DIRECTORY = Path(__file__).resolve().parent / "uploads" / "library"
TASK_PDF_DIRECTORY = Path(__file__).resolve().parent / "uploads" / "tasks"
MAX_PDF_SIZE = 500 * 1024 * 1024

## @defgroup logging_config Configuración de Logging
## @{

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
## Instancia principal del logger para la API RBAC.
logger = logging.getLogger("rbac_api")

## @}


## @defgroup security_utils Utilidades de Contraseñas (bcrypt)
## @{

## @brief Genera un hash seguro de contraseña utilizando `bcrypt`.
## @param plain_password Contraseña en texto plano a hashear.
## @return Cadena UTF-8 con el hash generado (incluye salt).
def hash_password(plain_password: str) -> str:
    hashed = bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt())
    return hashed.decode("utf-8")


def is_bcrypt_hash(value: str) -> bool:
    return value.startswith(("$2a$", "$2b$", "$2y$"))


## @brief Verifica si una contraseña en texto plano coincide con un hash `bcrypt`.
## @param plain_password Contraseña ingresada por el usuario.
## @param stored_hash Hash almacenado en base de datos.
## @return `True` si coincide, `False` si no coincide o si el formato del hash es inválido.
def verify_password(plain_password: str, stored_hash: str) -> bool:
    # Legacy seed passwords are re-hashed after a successful login.
    if not is_bcrypt_hash(stored_hash):
        return hmac.compare_digest(
            plain_password.encode("utf-8"),
            stored_hash.encode("utf-8"),
        )

    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            stored_hash.encode("utf-8"),
        )
    except ValueError:
        return False

## @}


## @defgroup app_setup Aplicación FastAPI y Conexión a Base de Datos
## @{

## Instancia principal de la aplicación FastAPI.
app = FastAPI(
    title="Sistema Escolar RBAC - API",
    description="API RESTful conectada a SQLite para gestión escolar basada en roles.",
    version="1.1.0",
)

# Middleware CORS abierto para desarrollo y consumo desde cliente web.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

## Ruta o nombre del archivo de base de datos SQLite.
DB_NAME = str(Path(__file__).resolve().with_name("database.db"))


## @brief Context manager para abrir y cerrar conexiones SQLite de forma segura.
## @details Configura `row_factory = sqlite3.Row` para acceder a columnas por nombre
##          y activa `PRAGMA foreign_keys = ON;` en cada conexión.
## @return Objeto `sqlite3.Connection` listo para ejecutar consultas.
@contextmanager
def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
    finally:
        conn.close()


def _migrate_exam_question_types(conn: sqlite3.Connection) -> None:
    definition = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'exam_questions'"
    ).fetchone()
    if not definition or "'open_response'" in definition["sql"]:
        return

    conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        conn.execute("BEGIN")
        conn.execute(
            """
            CREATE TABLE exam_questions_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exam_id TEXT NOT NULL,
                position INTEGER NOT NULL,
                question_type TEXT NOT NULL
                    CHECK (question_type IN ('multiple_choice', 'true_false', 'open_response')),
                prompt TEXT NOT NULL,
                options_json TEXT NOT NULL,
                correct_index INTEGER NOT NULL CHECK (correct_index >= 0),
                points REAL NOT NULL CHECK (points > 0),
                UNIQUE (exam_id, position),
                FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            """
            INSERT INTO exam_questions_new (
                id, exam_id, position, question_type, prompt, options_json, correct_index, points
            )
            SELECT id, exam_id, position, question_type, prompt, options_json, correct_index, points
            FROM exam_questions
            """
        )
        conn.execute("DROP TABLE exam_questions")
        conn.execute("ALTER TABLE exam_questions_new RENAME TO exam_questions")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


def _migrate_assessment_weight_columns(conn: sqlite3.Connection) -> None:
    for table in ("exams", "academic_tasks"):
        columns = {
            row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
        }
        if "unit_number" not in columns:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN unit_number INTEGER")
        if "weight_percent" not in columns:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN weight_percent REAL")
        definition = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?",
            (table,),
        ).fetchone()
        if definition and "unit_numberisnullorunit_numberbetween1and4" in "".join(
            definition["sql"].split()
        ).lower():
            _rebuild_assessment_unit_limit(conn, table)


def _rebuild_assessment_unit_limit(conn: sqlite3.Connection, table: str) -> None:
    definitions = {
        "exams": (
            """
            CREATE TABLE exams_unit_limit_migration (
                id TEXT PRIMARY KEY,
                subject_id INTEGER NOT NULL,
                teacher_id INTEGER NOT NULL,
                semester_period TEXT NOT NULL,
                title TEXT NOT NULL,
                instructions TEXT NOT NULL DEFAULT '',
                opens_at TEXT NOT NULL,
                closes_at TEXT NOT NULL,
                duration_minutes INTEGER NOT NULL CHECK (duration_minutes > 0),
                attempts_allowed INTEGER NOT NULL CHECK (attempts_allowed > 0),
                status TEXT NOT NULL DEFAULT 'draft'
                    CHECK (status IN ('draft', 'published')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                published_at TEXT,
                unit_number INTEGER CHECK (unit_number IS NULL OR unit_number BETWEEN 1 AND 12),
                weight_percent REAL CHECK (
                    weight_percent IS NULL OR (weight_percent > 0 AND weight_percent <= 100)
                ),
                FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE,
                FOREIGN KEY (teacher_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """,
            """
            id, subject_id, teacher_id, semester_period, title, instructions,
            opens_at, closes_at, duration_minutes, attempts_allowed, status,
            created_at, updated_at, published_at, unit_number, weight_percent
            """,
            (
                "CREATE INDEX IF NOT EXISTS idx_exams_teacher "
                "ON exams (teacher_id, status, opens_at)"
            ),
        ),
        "academic_tasks": (
            """
            CREATE TABLE academic_tasks_unit_limit_migration (
                id TEXT PRIMARY KEY,
                subject_id INTEGER NOT NULL,
                teacher_id INTEGER NOT NULL,
                semester_period TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                task_type TEXT NOT NULL CHECK (task_type IN ('pdf', 'quiz')),
                due_at TEXT NOT NULL,
                max_points REAL NOT NULL CHECK (max_points > 0),
                unit_number INTEGER CHECK (unit_number IS NULL OR unit_number BETWEEN 1 AND 12),
                weight_percent REAL CHECK (
                    weight_percent IS NULL OR (weight_percent > 0 AND weight_percent <= 100)
                ),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE,
                FOREIGN KEY (teacher_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """,
            """
            id, subject_id, teacher_id, semester_period, title, description,
            task_type, due_at, max_points, unit_number, weight_percent, created_at
            """,
            (
                "CREATE INDEX IF NOT EXISTS idx_academic_tasks_teacher "
                "ON academic_tasks (teacher_id, due_at)"
            ),
        ),
    }
    if table not in definitions:
        raise ValueError(f"Unsupported assessment table migration: {table}")

    create_sql, columns, index_sql = definitions[table]
    migration_table = f"{table}_unit_limit_migration"
    conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        conn.execute("BEGIN")
        conn.execute(create_sql)
        conn.execute(
            f"INSERT INTO {migration_table} ({columns}) SELECT {columns} FROM {table}"
        )
        conn.execute(f"DROP TABLE {table}")
        conn.execute(f"ALTER TABLE {migration_table} RENAME TO {table}")
        conn.execute(index_sql)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


@app.on_event("startup")
def migrate_roles():
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS portal_state (
                resource TEXT PRIMARY KEY,
                records_json TEXT NOT NULL,
                revision INTEGER NOT NULL DEFAULT 0,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS library_books (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                author TEXT NOT NULL,
                category TEXT NOT NULL,
                year TEXT,
                pages INTEGER,
                summary TEXT NOT NULL,
                original_filename TEXT NOT NULL,
                stored_filename TEXT NOT NULL UNIQUE,
                file_size INTEGER NOT NULL,
                uploaded_by INTEGER NOT NULL,
                uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (uploaded_by) REFERENCES users(id)
            )
            """
        )
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS exams (
                id TEXT PRIMARY KEY,
                subject_id INTEGER NOT NULL,
                teacher_id INTEGER NOT NULL,
                semester_period TEXT NOT NULL,
                title TEXT NOT NULL,
                instructions TEXT NOT NULL DEFAULT '',
                opens_at TEXT NOT NULL,
                closes_at TEXT NOT NULL,
                duration_minutes INTEGER NOT NULL CHECK (duration_minutes > 0),
                attempts_allowed INTEGER NOT NULL CHECK (attempts_allowed > 0),
                status TEXT NOT NULL DEFAULT 'draft'
                    CHECK (status IN ('draft', 'published')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                published_at TEXT,
                unit_number INTEGER CHECK (unit_number IS NULL OR unit_number BETWEEN 1 AND 12),
                weight_percent REAL CHECK (
                    weight_percent IS NULL OR (weight_percent > 0 AND weight_percent <= 100)
                ),
                FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE,
                FOREIGN KEY (teacher_id) REFERENCES users(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS exam_questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exam_id TEXT NOT NULL,
                position INTEGER NOT NULL,
                question_type TEXT NOT NULL
                    CHECK (question_type IN ('multiple_choice', 'true_false', 'open_response')),
                prompt TEXT NOT NULL,
                options_json TEXT NOT NULL,
                correct_index INTEGER NOT NULL CHECK (correct_index >= 0),
                points REAL NOT NULL CHECK (points > 0),
                UNIQUE (exam_id, position),
                FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS exam_attempts (
                id TEXT PRIMARY KEY,
                exam_id TEXT NOT NULL,
                student_id INTEGER NOT NULL,
                attempt_number INTEGER NOT NULL CHECK (attempt_number > 0),
                started_at TEXT NOT NULL,
                submitted_at TEXT,
                status TEXT NOT NULL DEFAULT 'in_progress'
                    CHECK (status IN ('in_progress', 'submitted', 'expired')),
                score REAL,
                points_earned REAL,
                total_points REAL,
                UNIQUE (exam_id, student_id, attempt_number),
                FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE,
                FOREIGN KEY (student_id) REFERENCES users(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS exam_attempt_answers (
                attempt_id TEXT NOT NULL,
                question_id INTEGER NOT NULL,
                answer_index INTEGER NOT NULL CHECK (answer_index >= 0),
                is_correct INTEGER,
                points_awarded REAL NOT NULL DEFAULT 0,
                answered_at TEXT NOT NULL,
                PRIMARY KEY (attempt_id, question_id),
                FOREIGN KEY (attempt_id) REFERENCES exam_attempts(id) ON DELETE CASCADE,
                FOREIGN KEY (question_id) REFERENCES exam_questions(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS exam_attempt_open_answers (
                attempt_id TEXT NOT NULL,
                question_id INTEGER NOT NULL,
                answer_text TEXT NOT NULL,
                points_awarded REAL,
                feedback TEXT NOT NULL DEFAULT '',
                answered_at TEXT NOT NULL,
                graded_at TEXT,
                PRIMARY KEY (attempt_id, question_id),
                FOREIGN KEY (attempt_id) REFERENCES exam_attempts(id) ON DELETE CASCADE,
                FOREIGN KEY (question_id) REFERENCES exam_questions(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_exams_teacher
                ON exams (teacher_id, status, opens_at);
            CREATE INDEX IF NOT EXISTS idx_exam_attempts_student
                ON exam_attempts (student_id, exam_id, attempt_number);
            CREATE INDEX IF NOT EXISTS idx_exam_open_answers_attempt
                ON exam_attempt_open_answers (attempt_id, question_id);
            CREATE TABLE IF NOT EXISTS academic_tasks (
                id TEXT PRIMARY KEY,
                subject_id INTEGER NOT NULL,
                teacher_id INTEGER NOT NULL,
                semester_period TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                task_type TEXT NOT NULL CHECK (task_type IN ('pdf', 'quiz')),
                due_at TEXT NOT NULL,
                max_points REAL NOT NULL CHECK (max_points > 0),
                unit_number INTEGER CHECK (unit_number IS NULL OR unit_number BETWEEN 1 AND 12),
                weight_percent REAL CHECK (
                    weight_percent IS NULL OR (weight_percent > 0 AND weight_percent <= 100)
                ),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE,
                FOREIGN KEY (teacher_id) REFERENCES users(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS academic_task_questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT NOT NULL,
                position INTEGER NOT NULL,
                question_type TEXT NOT NULL
                    CHECK (question_type IN ('multiple_choice', 'true_false', 'open_response')),
                prompt TEXT NOT NULL,
                options_json TEXT NOT NULL,
                correct_index INTEGER,
                points REAL NOT NULL CHECK (points > 0),
                UNIQUE (task_id, position),
                FOREIGN KEY (task_id) REFERENCES academic_tasks(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS academic_task_submissions (
                id TEXT PRIMARY KEY,
                task_id TEXT NOT NULL,
                student_id INTEGER NOT NULL,
                submitted_at TEXT NOT NULL,
                is_late INTEGER NOT NULL DEFAULT 0 CHECK (is_late IN (0, 1)),
                status TEXT NOT NULL DEFAULT 'pending_review'
                    CHECK (status IN ('pending_review', 'graded')),
                score REAL,
                feedback TEXT NOT NULL DEFAULT '',
                original_filename TEXT,
                stored_filename TEXT UNIQUE,
                file_size INTEGER,
                note TEXT NOT NULL DEFAULT '',
                UNIQUE (task_id, student_id),
                FOREIGN KEY (task_id) REFERENCES academic_tasks(id) ON DELETE CASCADE,
                FOREIGN KEY (student_id) REFERENCES users(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS academic_task_answers (
                submission_id TEXT NOT NULL,
                question_id INTEGER NOT NULL,
                answer_index INTEGER,
                answer_text TEXT NOT NULL DEFAULT '',
                is_correct INTEGER,
                points_awarded REAL,
                feedback TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (submission_id, question_id),
                FOREIGN KEY (submission_id) REFERENCES academic_task_submissions(id) ON DELETE CASCADE,
                FOREIGN KEY (question_id) REFERENCES academic_task_questions(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS subject_unit_configurations (
                subject_id INTEGER NOT NULL,
                semester_period TEXT NOT NULL,
                unit_count INTEGER NOT NULL DEFAULT 4 CHECK (unit_count BETWEEN 1 AND 12),
                PRIMARY KEY (subject_id, semester_period),
                FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_academic_tasks_teacher
                ON academic_tasks (teacher_id, due_at);
            CREATE INDEX IF NOT EXISTS idx_academic_task_submissions_student
                ON academic_task_submissions (student_id, task_id);
            CREATE INDEX IF NOT EXISTS idx_academic_task_answers_submission
                ON academic_task_answers (submission_id, question_id);
            """
        )
        _migrate_assessment_weight_columns(conn)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                details TEXT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                schedule_id INTEGER NOT NULL,
                student_id INTEGER NOT NULL,
                date TEXT NOT NULL,
                status TEXT NOT NULL,
                FOREIGN KEY (schedule_id) REFERENCES schedules(id) ON DELETE CASCADE,
                FOREIGN KEY (student_id) REFERENCES users(id) ON DELETE CASCADE,
                UNIQUE(schedule_id, student_id, date)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS user_profiles (
                user_id INTEGER PRIMARY KEY,
                contact_email TEXT UNIQUE,
                phone TEXT,
                birth_date TEXT,
                address TEXT,
                emergency_contact_name TEXT,
                emergency_contact_phone TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS employee_profiles (
                user_id INTEGER PRIMARY KEY,
                employee_code TEXT NOT NULL UNIQUE,
                department TEXT,
                job_title TEXT,
                hire_date TEXT,
                employment_status TEXT NOT NULL DEFAULT 'active'
                    CHECK (employment_status IN ('active', 'leave', 'inactive')),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS teacher_profiles (
                user_id INTEGER PRIMARY KEY,
                specialty TEXT,
                academic_degree TEXT,
                professional_license TEXT,
                FOREIGN KEY (user_id) REFERENCES employee_profiles(user_id) ON DELETE CASCADE
            )
            """
        )
        user_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()
        }
        if "is_active" not in user_columns:
            conn.execute("ALTER TABLE users ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")
        profile_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(student_profiles)").fetchall()
        }
        if "group_name" not in profile_columns:
            conn.execute("ALTER TABLE student_profiles ADD COLUMN group_name TEXT")
        if "curp" not in profile_columns:
            conn.execute("ALTER TABLE student_profiles ADD COLUMN curp TEXT")
        student_profile_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(student_profiles)").fetchall()
        }
        student_profile_additions = {
            "admission_date": "TEXT",
            "enrollment_status": (
                "TEXT NOT NULL DEFAULT 'active' "
                "CHECK (enrollment_status IN ('active', 'graduated', 'temporary_leave', 'withdrawn'))"
            ),
            "previous_school": "TEXT",
            "shift": "TEXT",
        }
        for column, definition in student_profile_additions.items():
            if column not in student_profile_columns:
                conn.execute(f"ALTER TABLE student_profiles ADD COLUMN {column} {definition}")
        _migrate_exam_question_types(conn)
        subject_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(subjects)").fetchall()
        }
        if "group_name" not in subject_columns:
            conn.execute("ALTER TABLE subjects ADD COLUMN group_name TEXT")
        conn.execute(
            "INSERT OR IGNORE INTO user_profiles (user_id) SELECT id FROM users"
        )
        conn.execute(
            """
            UPDATE user_profiles
            SET phone = COALESCE(
                    phone,
                    (SELECT phone FROM student_profiles WHERE user_id = user_profiles.user_id)
                ),
                emergency_contact_name = COALESCE(
                    emergency_contact_name,
                    (SELECT emergency_contact FROM student_profiles WHERE user_id = user_profiles.user_id)
                )
            WHERE user_id IN (SELECT user_id FROM student_profiles)
            """
        )

        roles = conn.execute("SELECT id, name FROM roles").fetchall()
        if not roles:
            conn.commit()
            return

        role_names = {row["id"]: row["name"] for row in roles}
        role_updates = {
            3: ("control", "Gestión académica y trámites escolares"),
            4: ("soporte", "Administración técnica y auditoría del sistema"),
        }

        for role_id, (name, description) in role_updates.items():
            if role_id not in role_names:
                continue
            conflict = conn.execute(
                "SELECT id FROM roles WHERE name = ? AND id != ?",
                (name, role_id),
            ).fetchone()
            if conflict:
                raise RuntimeError(f"El nombre de rol '{name}' ya está asignado al ID {conflict['id']}.")
            conn.execute(
                "UPDATE roles SET name = ?, description = ? WHERE id = ?",
                (name, description, role_id),
            )

        direction_role = conn.execute(
            "SELECT id FROM roles WHERE name = 'direccion'"
        ).fetchone()
        if not direction_role:
            occupied_id = conn.execute("SELECT name FROM roles WHERE id = 5").fetchone()
            if occupied_id:
                raise RuntimeError(
                    f"No se puede agregar Dirección: el ID de rol 5 pertenece a '{occupied_id['name']}'."
                )
            conn.execute(
                "INSERT INTO roles (id, name, description) VALUES (?, ?, ?)",
                (5, "direccion", "Supervisión académica, alertas y comunicados"),
            )

        conn.commit()


## @brief Construye una respuesta JSON estandarizada para errores de la API.
## @param status_code Código de estado HTTP (por ejemplo, 400, 401, 404, 500).
## @param code Código de error interno legible por máquina.
## @param message Mensaje descriptivo del error para el cliente.
## @param detail Detalle técnico adicional opcional.
## @return `JSONResponse` con estructura `{"error": {"code", "message", ...}}`.
def error_response(
    status_code: int,
    code: str,
    message: str,
    detail: Optional[str] = None,
) -> JSONResponse:
    payload = {
        "error": {
            "code": code,
            "message": message,
        }
    }
    if detail:
        payload["error"]["detail"] = detail
    return JSONResponse(status_code=status_code, content=payload)

## @}


## @defgroup error_handlers Manejadores Globales de Errores
## @{

## @brief Captura excepciones `HTTPException` y devuelve el formato de error estándar.
## @param request Petición HTTP entrante.
## @param exc Excepción HTTP lanzada por un endpoint o middleware.
## @return `JSONResponse` con código HTTP correspondiente y `code = "HTTP_<status>"`.
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    logger.warning(
        "HTTP %s en %s %s -> %s",
        exc.status_code,
        request.method,
        request.url.path,
        exc.detail,
    )
    return error_response(
        status_code=exc.status_code,
        code=f"HTTP_{exc.status_code}",
        message=str(exc.detail),
    )


## @brief Captura errores de validación de Pydantic (`RequestValidationError`).
## @param request Petición HTTP entrante.
## @param exc Excepción con los errores de validación de campos.
## @return `JSONResponse` con estado `422` y arreglo `fields` con el detalle por campo.
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errores = [
        {
            "field": ".".join(str(loc) for loc in err["loc"]),
            "msg": err["msg"],
            "type": err["type"],
        }
        for err in exc.errors()
    ]
    logger.warning(
        "Error de validación en %s %s -> %s",
        request.method,
        request.url.path,
        errores,
    )
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Datos de entrada inválidos o incompletos.",
                "fields": errores,
            }
        },
    )


## @brief Captura errores de SQLite (`sqlite3.Error`) y mapea violaciones o fallos operativos.
## @param request Petición HTTP entrante.
## @param exc Excepción lanzada por `sqlite3`.
## @return `JSONResponse` con estado `400` para `IntegrityError` o `500` para errores operativos/generales.
@app.exception_handler(sqlite3.Error)
async def sqlite_exception_handler(request: Request, exc: sqlite3.Error):
    logger.error(
        "Error de SQLite en %s %s: %s",
        request.method,
        request.url.path,
        exc,
        exc_info=True,
    )
    if isinstance(exc, sqlite3.IntegrityError):
        return error_response(
            status_code=400,
            code="DB_INTEGRITY_ERROR",
            message="Violación de restricción en base de datos (clave única, foránea o nula).",
            detail=str(exc),
        )
    if isinstance(exc, sqlite3.OperationalError):
        return error_response(
            status_code=500,
            code="DB_OPERATIONAL_ERROR",
            message="Error operativo en SQLite (tabla inexistente, columna inválida o BD bloqueada).",
            detail=str(exc),
        )
    return error_response(
        status_code=500,
        code="DB_ERROR",
        message="Error interno de base de datos.",
        detail=str(exc),
    )


## @brief Captura cualquier excepción no controlada (`Exception`) para evitar fugas de traza crudas.
## @param request Petición HTTP entrante.
## @param exc Excepción no manejada.
## @return `JSONResponse` con estado `500` y `code = "INTERNAL_SERVER_ERROR"`.
@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.critical(
        "Excepción no controlada en %s %s: %s",
        request.method,
        request.url.path,
        exc,
        exc_info=True,
    )
    return error_response(
        status_code=500,
        code="INTERNAL_SERVER_ERROR",
        message="Ocurrió un error inesperado en el servidor.",
        detail=str(exc),
    )

## @}


## @defgroup root_endpoint Ruta Raíz
## @{

## @brief Endpoint de verificación de estado de la API (`GET /`).
## @return Diccionario con estado `"online"`, nombre del sistema y ruta `/docs`.
@app.get("/")
def read_root():
    return {
        "status": "online",
        "system": "Sistema Escolar RBAC API",
        "docs": "/docs",
    }


class PortalStateUpdate(BaseModel):
    records: list[dict[str, Any]]
    revision: int = Field(..., ge=0)


class ExamQuestionPayload(BaseModel):
    question_type: Literal["multiple_choice", "true_false", "open_response"]
    prompt: str = Field(..., min_length=1, max_length=2000)
    options: list[str] = Field(default_factory=list)
    correct_index: Optional[int] = Field(None, ge=0)
    points: float = Field(1, gt=0)


class ExamPayload(BaseModel):
    teacher_id: int
    subject_id: int
    semester_period: str = Field(..., min_length=1, max_length=50)
    title: str = Field(..., min_length=1, max_length=200)
    instructions: str = Field("", max_length=5000)
    opens_at: datetime
    closes_at: datetime
    duration_minutes: int = Field(..., ge=1)
    attempts_allowed: int = Field(..., ge=1)
    questions: list[ExamQuestionPayload] = Field(..., min_length=1)


class ExamStudentPayload(BaseModel):
    student_id: int


class ExamAnswerPayload(BaseModel):
    question_id: int
    answer_index: Optional[int] = Field(None, ge=0)
    answer_text: Optional[str] = Field(None, max_length=10000)


class ExamAnswersPayload(BaseModel):
    student_id: int
    answers: list[ExamAnswerPayload]


class OpenAnswerGradePayload(BaseModel):
    teacher_id: int
    points: float = Field(..., ge=0)
    feedback: str = Field("", max_length=5000)


class TaskPayload(BaseModel):
    teacher_id: int
    subject_id: int
    semester_period: str = Field(..., min_length=1, max_length=50)
    title: str = Field(..., min_length=1, max_length=200)
    description: str = Field("", max_length=5000)
    task_type: Literal["pdf", "quiz"]
    due_at: datetime
    max_points: Optional[float] = Field(None, gt=0)
    questions: list[ExamQuestionPayload] = Field(default_factory=list)


class TaskAnswerPayload(BaseModel):
    question_id: int
    answer_index: Optional[int] = Field(None, ge=0)
    answer_text: Optional[str] = Field(None, max_length=10000)


class TaskQuizSubmissionPayload(BaseModel):
    student_id: int
    answers: list[TaskAnswerPayload]


class TaskGradePayload(BaseModel):
    teacher_id: int
    points: float = Field(..., ge=0)
    feedback: str = Field("", max_length=5000)


class AssessmentWeightItem(BaseModel):
    assessment_type: Literal["task", "exam"]
    assessment_id: str = Field(..., min_length=1, max_length=100)
    unit_number: Optional[int] = Field(None, ge=1, le=12)
    weight_percent: Optional[float] = Field(None, gt=0, le=100)


class AssessmentWeightsPayload(BaseModel):
    teacher_id: int
    subject_id: int
    semester_period: str = Field(..., min_length=1, max_length=50)
    assessments: list[AssessmentWeightItem]


class SubjectUnitCountPayload(BaseModel):
    user_id: int
    subject_id: int
    semester_period: str = Field(..., min_length=1, max_length=50)
    unit_count: int = Field(..., ge=1, le=12)


PORTAL_STATE_RESOURCES = {
    "assignments",
    "libraryBooks",
    "studentRecords",
    "tramites",
    "notices",
}


@app.get("/api/portal-state")
def get_portal_state():
    with get_db() as conn:
        rows = conn.execute(
            "SELECT resource, records_json, revision FROM portal_state"
        ).fetchall()
    result = {
        resource: {"records": [], "revision": 0}
        for resource in PORTAL_STATE_RESOURCES
    }
    for row in rows:
        if row["resource"] in result:
            result[row["resource"]] = {
                "records": json.loads(row["records_json"]),
                "revision": row["revision"],
            }
    return result


@app.put("/api/portal-state/{resource}")
def update_portal_state(resource: str, payload: PortalStateUpdate):
    if resource not in PORTAL_STATE_RESOURCES:
        raise HTTPException(status_code=404, detail="Recurso de portal no encontrado.")

    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        current = conn.execute(
            "SELECT revision FROM portal_state WHERE resource = ?",
            (resource,),
        ).fetchone()
        current_revision = current["revision"] if current else 0
        if payload.revision != current_revision:
            raise HTTPException(
                status_code=409,
                detail="Los datos cambiaron en otra sesión. Recarga el módulo antes de guardar.",
            )

        next_revision = current_revision + 1
        conn.execute(
            """
            INSERT INTO portal_state (resource, records_json, revision, updated_at)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(resource) DO UPDATE SET
                records_json = excluded.records_json,
                revision = excluded.revision,
                updated_at = CURRENT_TIMESTAMP
            """,
            (resource, json.dumps(payload.records, ensure_ascii=False), next_revision),
        )
        conn.commit()
    return {"message": "Datos guardados.", "revision": next_revision}


def _library_book_response(row: sqlite3.Row) -> dict[str, Any]:
    size = row["file_size"]
    if size < 1024 * 1024:
        formatted_size = f"{size / 1024:.1f} KB"
    else:
        formatted_size = f"{size / (1024 * 1024):.1f} MB"
    return {
        "id": row["id"],
        "title": row["title"],
        "author": row["author"],
        "category": row["category"],
        "year": row["year"] or "",
        "pages": row["pages"] or 0,
        "summary": row["summary"],
        "fileName": row["original_filename"],
        "size": formatted_size,
        "uploadedBy": row["uploaded_by_name"],
        "uploadedAt": row["uploaded_at"],
        "pdfUrl": f"/api/library/{row['id']}/file",
    }


async def _store_library_pdf(upload: UploadFile) -> tuple[str, str, int, Path]:
    PDF_DIRECTORY.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{uuid.uuid4().hex}.pdf"
    destination = PDF_DIRECTORY / stored_filename
    temp_path: Optional[Path] = None
    size = 0
    header = bytearray()
    original_filename = Path((upload.filename or "libro.pdf").replace("\\", "/")).name
    original_filename = original_filename[:255] or "libro.pdf"

    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=PDF_DIRECTORY, prefix=".upload-", suffix=".tmp", delete=False
        ) as temp_file:
            temp_path = Path(temp_file.name)
            while chunk := await upload.read(64 * 1024):
                size += len(chunk)
                if size > MAX_PDF_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail="El PDF supera el límite de 500 MB.",
                    )
                if len(header) < 1024:
                    header.extend(chunk[: 1024 - len(header)])
                temp_file.write(chunk)

        if size == 0 or b"%PDF-" not in header:
            raise HTTPException(status_code=400, detail="El archivo seleccionado no es un PDF válido.")

        os.replace(temp_path, destination)
        return original_filename, stored_filename, size, destination
    finally:
        await upload.close()
        if temp_path and temp_path.exists():
            temp_path.unlink()


def _get_library_book(conn: sqlite3.Connection, book_id: str) -> Optional[sqlite3.Row]:
    return conn.execute(
        """
        SELECT b.*, u.full_name AS uploaded_by_name
        FROM library_books b
        JOIN users u ON u.id = b.uploaded_by
        WHERE b.id = ?
        """,
        (book_id,),
    ).fetchone()


@app.get("/api/library")
def get_library_books():
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT b.*, u.full_name AS uploaded_by_name
            FROM library_books b
            JOIN users u ON u.id = b.uploaded_by
            ORDER BY b.uploaded_at DESC, b.title COLLATE NOCASE
            """
        ).fetchall()
    return [_library_book_response(row) for row in rows]


@app.post("/api/library", status_code=201)
async def create_library_book(
    file: UploadFile = File(...),
    title: str = Form(..., min_length=1, max_length=200),
    author: str = Form(..., min_length=1, max_length=200),
    category: str = Form(..., min_length=1, max_length=100),
    year: str = Form(""),
    pages: int = Form(..., gt=0),
    summary: str = Form(..., min_length=1, max_length=5000),
    uploaded_by: int = Form(...),
):
    title, author, category, summary = (
        value.strip() for value in (title, author, category, summary)
    )
    if not all((title, author, category, summary)):
        raise HTTPException(status_code=400, detail="Completa todos los campos obligatorios.")

    with get_db() as conn:
        uploader = conn.execute(
            "SELECT id FROM users WHERE id = ? AND role_id IN (2, 4) AND is_active = 1",
            (uploaded_by,),
        ).fetchone()
        if not uploader:
            raise HTTPException(
                status_code=403,
                detail="Solo una cuenta activa de Docencia o Soporte puede publicar libros.",
            )

        original_filename, stored_filename, size, saved_path = await _store_library_pdf(file)
        book_id = f"LIB-{uuid.uuid4().hex}"
        try:
            conn.execute(
                """
                INSERT INTO library_books (
                    id, title, author, category, year, pages, summary,
                    original_filename, stored_filename, file_size, uploaded_by
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    book_id,
                    title,
                    author,
                    category,
                    year.strip(),
                    pages,
                    summary,
                    original_filename,
                    stored_filename,
                    size,
                    uploaded_by,
                ),
            )
            conn.commit()
        except Exception:
            saved_path.unlink(missing_ok=True)
            raise

        return _library_book_response(_get_library_book(conn, book_id))


@app.get("/api/library/{book_id}/file")
def get_library_pdf(book_id: str):
    with get_db() as conn:
        book = conn.execute(
            "SELECT stored_filename FROM library_books WHERE id = ?",
            (book_id,),
        ).fetchone()
    if not book:
        raise HTTPException(status_code=404, detail="Libro no encontrado.")

    pdf_path = PDF_DIRECTORY / book["stored_filename"]
    if not pdf_path.is_file():
        logger.error("No se encontró el PDF asociado al libro %s", book_id)
        raise HTTPException(status_code=404, detail="El archivo PDF de este libro no está disponible.")
    return FileResponse(
        pdf_path,
        media_type="application/pdf",
        headers={"Content-Disposition": "inline"},
    )


@app.put("/api/library/{book_id}")
async def update_library_book(
    book_id: str,
    title: Optional[str] = Form(None, max_length=200),
    author: Optional[str] = Form(None, max_length=200),
    category: Optional[str] = Form(None, max_length=100),
    year: Optional[str] = Form(None),
    pages: Optional[int] = Form(None, gt=0),
    summary: Optional[str] = Form(None, max_length=5000),
    file: Optional[UploadFile] = File(None),
):
    with get_db() as conn:
        current = _get_library_book(conn, book_id)
        if not current:
            raise HTTPException(status_code=404, detail="Libro no encontrado.")

        values = {
            "title": title,
            "author": author,
            "category": category,
            "year": year,
            "pages": pages,
            "summary": summary,
        }
        for field in ("title", "author", "category", "summary"):
            if values[field] is not None:
                values[field] = values[field].strip()
                if not values[field]:
                    raise HTTPException(status_code=400, detail="Los campos de texto no pueden quedar vacíos.")

        stored_filename = current["stored_filename"]
        original_filename = current["original_filename"]
        file_size = current["file_size"]
        saved_path: Optional[Path] = None
        old_path = PDF_DIRECTORY / stored_filename
        if file is not None:
            original_filename, stored_filename, file_size, saved_path = await _store_library_pdf(file)

        try:
            conn.execute(
                """
                UPDATE library_books
                SET title = ?, author = ?, category = ?, year = ?, pages = ?, summary = ?,
                    original_filename = ?, stored_filename = ?, file_size = ?
                WHERE id = ?
                """,
                (
                    values["title"] if values["title"] is not None else current["title"],
                    values["author"] if values["author"] is not None else current["author"],
                    values["category"] if values["category"] is not None else current["category"],
                    values["year"] if values["year"] is not None else current["year"],
                    values["pages"] if values["pages"] is not None else current["pages"],
                    values["summary"] if values["summary"] is not None else current["summary"],
                    original_filename,
                    stored_filename,
                    file_size,
                    book_id,
                ),
            )
            conn.commit()
        except Exception:
            if saved_path:
                saved_path.unlink(missing_ok=True)
            raise

        if saved_path and old_path != saved_path:
            old_path.unlink(missing_ok=True)
        return _library_book_response(_get_library_book(conn, book_id))


@app.delete("/api/library/{book_id}")
def delete_library_book(book_id: str):
    with get_db() as conn:
        book = conn.execute(
            "SELECT stored_filename FROM library_books WHERE id = ?",
            (book_id,),
        ).fetchone()
        if not book:
            raise HTTPException(status_code=404, detail="Libro no encontrado.")
        conn.execute("DELETE FROM library_books WHERE id = ?", (book_id,))
        conn.commit()

    pdf_path = PDF_DIRECTORY / book["stored_filename"]
    try:
        pdf_path.unlink(missing_ok=True)
    except OSError as error:
        logger.exception("No se pudo eliminar el archivo PDF del libro %s", book_id)
        raise HTTPException(status_code=500, detail="El libro se eliminó, pero no se pudo borrar su archivo PDF.") from error
    return {"message": "Libro eliminado correctamente."}


def _utc_datetime(value: datetime, context: str = "examen") -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise HTTPException(status_code=422, detail=f"Las fechas de {context} deben incluir zona horaria.")
    return value.astimezone(timezone.utc)


def _stored_datetime(value: datetime) -> str:
    return _utc_datetime(value).isoformat()


def _parse_stored_datetime(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def _exam_deadline(exam: sqlite3.Row, started_at: str) -> datetime:
    timed_deadline = _parse_stored_datetime(started_at) + timedelta(minutes=exam["duration_minutes"])
    return min(timed_deadline, _parse_stored_datetime(exam["closes_at"]))


def _exam_record(conn: sqlite3.Connection, exam_id: str) -> Optional[sqlite3.Row]:
    return conn.execute(
        """
        SELECT e.*, s.name AS subject_name, s.code AS subject_code,
               u.full_name AS teacher_name
        FROM exams e
        JOIN subjects s ON s.id = e.subject_id
        JOIN users u ON u.id = e.teacher_id
        WHERE e.id = ?
        """,
        (exam_id,),
    ).fetchone()


def _normalise_questions(
    questions: list[ExamQuestionPayload],
    activity_name: str,
) -> list[dict[str, Any]]:
    if not questions:
        raise HTTPException(status_code=400, detail=f"Agrega al menos un reactivo para {activity_name}.")

    result = []
    for position, question in enumerate(questions):
        prompt = question.prompt.strip()
        if not prompt:
            raise HTTPException(status_code=400, detail=f"El reactivo {position + 1} no tiene pregunta.")
        if not math.isfinite(question.points):
            raise HTTPException(status_code=400, detail=f"Los puntos del reactivo {position + 1} no son válidos.")

        if question.question_type == "open_response":
            options = []
            correct_index = 0
        elif question.question_type == "true_false":
            options = ["Verdadero", "Falso"]
            if question.correct_index not in (0, 1):
                raise HTTPException(status_code=400, detail=f"Selecciona la respuesta correcta del reactivo {position + 1}.")
            correct_index = question.correct_index
        else:
            options = [option.strip() for option in question.options]
            if len(options) < 2 or any(not option for option in options):
                raise HTTPException(status_code=400, detail=f"El reactivo {position + 1} requiere al menos dos opciones completas.")
            if question.correct_index is None or question.correct_index >= len(options):
                raise HTTPException(status_code=400, detail=f"La respuesta correcta del reactivo {position + 1} no es válida.")
            correct_index = question.correct_index

        result.append({
            "position": position,
            "question_type": question.question_type,
            "prompt": prompt,
            "options": options,
            "correct_index": correct_index,
            "points": question.points,
        })
    return result


def _insert_task_questions(
    conn: sqlite3.Connection,
    task_id: str,
    questions: list[dict[str, Any]],
) -> None:
    conn.executemany(
        """
        INSERT INTO academic_task_questions (
            task_id, position, question_type, prompt, options_json, correct_index, points
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                task_id,
                question["position"],
                question["question_type"],
                question["prompt"],
                json.dumps(question["options"], ensure_ascii=False),
                question["correct_index"] if question["question_type"] != "open_response" else None,
                question["points"],
            )
            for question in questions
        ],
    )


def _insert_exam_questions(
    conn: sqlite3.Connection,
    exam_id: str,
    questions: list[dict[str, Any]],
) -> None:
    conn.executemany(
        """
        INSERT INTO exam_questions (
            exam_id, position, question_type, prompt, options_json, correct_index, points
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                exam_id,
                question["position"],
                question["question_type"],
                question["prompt"],
                json.dumps(question["options"], ensure_ascii=False),
                question["correct_index"],
                question["points"],
            )
            for question in questions
        ],
    )


def _exam_questions(
    conn: sqlite3.Connection,
    exam_id: str,
    include_answer_key: bool,
) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT id, position, question_type, prompt, options_json, correct_index, points
        FROM exam_questions
        WHERE exam_id = ?
        ORDER BY position
        """,
        (exam_id,),
    ).fetchall()
    result = []
    for row in rows:
        question = {
            "id": row["id"],
            "position": row["position"],
            "questionType": row["question_type"],
            "prompt": row["prompt"],
            "options": json.loads(row["options_json"]),
            "points": row["points"],
        }
        if include_answer_key and row["question_type"] != "open_response":
            question["correctIndex"] = row["correct_index"]
        result.append(question)
    return result


def _pending_manual_review_count(conn: sqlite3.Connection, attempt_id: str) -> int:
    attempt = conn.execute(
        "SELECT status FROM exam_attempts WHERE id = ?", (attempt_id,)
    ).fetchone()
    if not attempt or attempt["status"] == "in_progress":
        return 0
    return conn.execute(
        """
        SELECT COUNT(*)
        FROM exam_attempt_open_answers
        WHERE attempt_id = ? AND points_awarded IS NULL
        """,
        (attempt_id,),
    ).fetchone()[0]


def _attempt_result(
    row: sqlite3.Row,
    pending_manual_review: int = 0,
) -> dict[str, Any]:
    return {
        "id": row["id"],
        "attemptNumber": row["attempt_number"],
        "status": row["status"],
        "startedAt": row["started_at"],
        "submittedAt": row["submitted_at"],
        "score": row["score"],
        "pointsEarned": row["points_earned"],
        "totalPoints": row["total_points"],
        "pendingManualReview": pending_manual_review,
    }


def _exam_attempt_evidence(
    conn: sqlite3.Connection,
    exam_id: str,
) -> list[dict[str, Any]]:
    attempts = conn.execute(
        """
        SELECT a.*, u.full_name AS student_name, p.student_code
        FROM exam_attempts a
        JOIN users u ON u.id = a.student_id
        LEFT JOIN student_profiles p ON p.user_id = a.student_id
        WHERE a.exam_id = ?
        ORDER BY a.started_at, u.full_name, a.attempt_number
        """,
        (exam_id,),
    ).fetchall()
    evidence = []
    for attempt in attempts:
        answer_rows = conn.execute(
            """
            SELECT a.question_id, a.answer_index, a.is_correct, a.points_awarded,
                   q.prompt, q.options_json, q.correct_index
            FROM exam_attempt_answers a
            JOIN exam_questions q ON q.id = a.question_id
            WHERE a.attempt_id = ?
            """,
            (attempt["id"],),
        ).fetchall()
        answer_by_question = {row["question_id"]: row for row in answer_rows}
        open_answer_rows = conn.execute(
            """
            SELECT question_id, answer_text, points_awarded, feedback
            FROM exam_attempt_open_answers
            WHERE attempt_id = ?
            """,
            (attempt["id"],),
        ).fetchall()
        open_answer_by_question = {row["question_id"]: row for row in open_answer_rows}
        answers = []
        for question in conn.execute(
            """
            SELECT id, question_type, prompt, options_json, correct_index, points
            FROM exam_questions WHERE exam_id = ? ORDER BY position
            """,
            (exam_id,),
        ).fetchall():
            if question["question_type"] == "open_response":
                saved = open_answer_by_question.get(question["id"])
                answers.append({
                    "questionId": question["id"],
                    "questionType": question["question_type"],
                    "isOpenResponse": True,
                    "prompt": question["prompt"],
                    "answer": saved["answer_text"] if saved else "Sin responder",
                    "correctAnswer": None,
                    "isCorrect": None,
                    "pointsAwarded": saved["points_awarded"] if saved else 0,
                    "points": question["points"],
                    "pendingReview": bool(saved and saved["points_awarded"] is None and attempt["status"] != "in_progress"),
                    "feedback": saved["feedback"] if saved else "",
                })
            else:
                saved = answer_by_question.get(question["id"])
                options = json.loads(question["options_json"])
                answers.append({
                    "questionId": question["id"],
                    "questionType": question["question_type"],
                    "isOpenResponse": False,
                    "prompt": question["prompt"],
                    "answer": options[saved["answer_index"]] if saved else "Sin responder",
                    "correctAnswer": options[question["correct_index"]],
                    "isCorrect": bool(saved["is_correct"]) if saved else False,
                    "pointsAwarded": saved["points_awarded"] if saved else 0,
                    "points": question["points"],
                    "pendingReview": False,
                    "feedback": "",
                })
        item = _attempt_result(
            attempt,
            _pending_manual_review_count(conn, attempt["id"]),
        )
        item.update({
            "studentId": attempt["student_id"],
            "studentName": attempt["student_name"],
            "studentCode": attempt["student_code"] or "",
            "answers": answers,
        })
        evidence.append(item)
    return evidence


def _student_attempt_evidence(
    conn: sqlite3.Connection,
    exam_id: str,
    attempt_id: str,
) -> list[dict[str, Any]]:
    objective_answers = conn.execute(
        "SELECT question_id, answer_index, points_awarded FROM exam_attempt_answers WHERE attempt_id = ?",
        (attempt_id,),
    ).fetchall()
    objective_by_question = {row["question_id"]: row for row in objective_answers}
    open_answers = conn.execute(
        """
        SELECT question_id, answer_text, points_awarded, feedback
        FROM exam_attempt_open_answers
        WHERE attempt_id = ?
        """,
        (attempt_id,),
    ).fetchall()
    open_by_question = {row["question_id"]: row for row in open_answers}
    questions = conn.execute(
        """
        SELECT id, question_type, prompt, options_json, points
        FROM exam_questions WHERE exam_id = ? ORDER BY position
        """,
        (exam_id,),
    ).fetchall()

    evidence = []
    for question in questions:
        is_open = question["question_type"] == "open_response"
        saved = (open_by_question if is_open else objective_by_question).get(question["id"])
        if is_open:
            answer = saved["answer_text"] if saved else "Sin responder"
            points_awarded = saved["points_awarded"] if saved else 0
            feedback = saved["feedback"] if saved else ""
        else:
            options = json.loads(question["options_json"])
            answer = options[saved["answer_index"]] if saved else "Sin responder"
            points_awarded = saved["points_awarded"] if saved else 0
            feedback = ""
        evidence.append({
            "questionId": question["id"],
            "questionType": question["question_type"],
            "prompt": question["prompt"],
            "answer": answer,
            "pointsAwarded": points_awarded,
            "points": question["points"],
            "pendingReview": bool(is_open and saved and points_awarded is None),
            "feedback": feedback,
        })
    return evidence


def _exam_response(
    conn: sqlite3.Connection,
    exam: sqlite3.Row,
    role_id: int,
    user_id: int,
) -> dict[str, Any]:
    result = {
        "id": exam["id"],
        "subjectId": exam["subject_id"],
        "subjectName": exam["subject_name"],
        "subjectCode": exam["subject_code"],
        "teacherId": exam["teacher_id"],
        "teacherName": exam["teacher_name"],
        "semesterPeriod": exam["semester_period"],
        "title": exam["title"],
        "instructions": exam["instructions"],
        "opensAt": exam["opens_at"],
        "closesAt": exam["closes_at"],
        "durationMinutes": exam["duration_minutes"],
        "attemptsAllowed": exam["attempts_allowed"],
        "unitNumber": exam["unit_number"],
        "weightPercent": exam["weight_percent"],
        "status": exam["status"],
        "createdAt": exam["created_at"],
        "publishedAt": exam["published_at"],
        "questionsCount": conn.execute(
            "SELECT COUNT(*) FROM exam_questions WHERE exam_id = ?", (exam["id"],)
        ).fetchone()[0],
    }

    if role_id == 1:
        attempts = conn.execute(
            """
            SELECT id, attempt_number, status, started_at, submitted_at, score,
                   points_earned, total_points
            FROM exam_attempts
            WHERE exam_id = ? AND student_id = ?
            ORDER BY attempt_number
            """,
            (exam["id"], user_id),
        ).fetchall()
        result["attempts"] = []
        for attempt in attempts:
            attempt_result = _attempt_result(
                attempt,
                _pending_manual_review_count(conn, attempt["id"]),
            )
            if attempt["status"] != "in_progress":
                attempt_result["answers"] = _student_attempt_evidence(
                    conn,
                    exam["id"],
                    attempt["id"],
                )
            result["attempts"].append(attempt_result)
        result["attemptsUsed"] = len(attempts)
        result["attemptsRemaining"] = max(0, exam["attempts_allowed"] - len(attempts))
        active = next((attempt for attempt in attempts if attempt["status"] == "in_progress"), None)
        result["activeAttempt"] = None
        if active:
            deadline = _exam_deadline(exam, active["started_at"])
            result["activeAttempt"] = {
                "id": active["id"],
                "startedAt": active["started_at"],
                "deadlineAt": deadline.isoformat(),
            }
    else:
        result["questions"] = _exam_questions(conn, exam["id"], include_answer_key=True)
        result["attempts"] = _exam_attempt_evidence(conn, exam["id"])
    return result


def _validate_exam_teacher(
    conn: sqlite3.Connection,
    teacher_id: int,
    subject_id: int,
    semester_period: str,
) -> None:
    teacher = conn.execute(
        "SELECT id FROM users WHERE id = ? AND role_id = 2 AND is_active = 1",
        (teacher_id,),
    ).fetchone()
    if not teacher:
        raise HTTPException(status_code=403, detail="Solo un docente activo puede crear este examen.")
    assignment = conn.execute(
        """
        SELECT 1 FROM schedules
        WHERE user_id = ? AND subject_id = ? AND semester_period = ?
        LIMIT 1
        """,
        (teacher_id, subject_id, semester_period),
    ).fetchone()
    if not assignment:
        raise HTTPException(status_code=403, detail="La materia y el periodo no están asignados a este docente.")


def _validated_exam_data(conn: sqlite3.Connection, payload: ExamPayload) -> dict[str, Any]:
    title = payload.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="El examen requiere un título.")
    opens_at = _utc_datetime(payload.opens_at)
    closes_at = _utc_datetime(payload.closes_at)
    if closes_at <= opens_at:
        raise HTTPException(status_code=400, detail="La fecha de cierre debe ser posterior a la apertura.")
    semester_period = payload.semester_period.strip()
    _validate_exam_teacher(conn, payload.teacher_id, payload.subject_id, semester_period)
    return {
        "title": title,
        "instructions": payload.instructions.strip(),
        "opens_at": opens_at.isoformat(),
        "closes_at": closes_at.isoformat(),
        "questions": _normalise_questions(payload.questions, "el examen"),
    }


@app.get("/api/exams")
def get_exams(user_id: int):
    with get_db() as conn:
        user = conn.execute(
            "SELECT id, role_id FROM users WHERE id = ? AND is_active = 1",
            (user_id,),
        ).fetchone()
        if not user:
            raise HTTPException(status_code=403, detail="La cuenta no está activa.")

        role_id = user["role_id"]
        if role_id == 2:
            rows = conn.execute(
                """
                SELECT e.*, s.name AS subject_name, s.code AS subject_code,
                       u.full_name AS teacher_name
                FROM exams e
                JOIN subjects s ON s.id = e.subject_id
                JOIN users u ON u.id = e.teacher_id
                WHERE e.teacher_id = ?
                ORDER BY e.opens_at DESC
                """,
                (user_id,),
            ).fetchall()
        elif role_id == 1:
            rows = conn.execute(
                """
                SELECT DISTINCT e.*, s.name AS subject_name, s.code AS subject_code,
                       u.full_name AS teacher_name
                FROM exams e
                JOIN subjects s ON s.id = e.subject_id
                JOIN users u ON u.id = e.teacher_id
                JOIN student_grades g ON g.subject_id = e.subject_id
                    AND g.semester_period = e.semester_period
                    AND g.user_id = ?
                WHERE e.status = 'published'
                ORDER BY e.opens_at
                """,
                (user_id,),
            ).fetchall()
        elif role_id in (3, 4, 5):
            rows = conn.execute(
                """
                SELECT e.*, s.name AS subject_name, s.code AS subject_code,
                       u.full_name AS teacher_name
                FROM exams e
                JOIN subjects s ON s.id = e.subject_id
                JOIN users u ON u.id = e.teacher_id
                ORDER BY e.created_at DESC
                """
            ).fetchall()
        else:
            raise HTTPException(status_code=403, detail="Este perfil no puede consultar exámenes.")

        return [_exam_response(conn, exam, role_id, user_id) for exam in rows]


@app.post("/api/exams", status_code=201)
def create_exam(payload: ExamPayload):
    with get_db() as conn:
        values = _validated_exam_data(conn, payload)
        exam_id = f"EX-{uuid.uuid4().hex}"
        conn.execute(
            """
            INSERT INTO exams (
                id, subject_id, teacher_id, semester_period, title, instructions,
                opens_at, closes_at, duration_minutes, attempts_allowed
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                exam_id,
                payload.subject_id,
                payload.teacher_id,
                payload.semester_period.strip(),
                values["title"],
                values["instructions"],
                values["opens_at"],
                values["closes_at"],
                payload.duration_minutes,
                payload.attempts_allowed,
            ),
        )
        _insert_exam_questions(conn, exam_id, values["questions"])
        conn.commit()
        return {"id": exam_id, "status": "draft", "message": "Examen guardado como borrador."}


@app.put("/api/exams/{exam_id}")
def update_exam(exam_id: str, payload: ExamPayload):
    with get_db() as conn:
        exam = conn.execute(
            "SELECT teacher_id, status FROM exams WHERE id = ?", (exam_id,)
        ).fetchone()
        if not exam:
            raise HTTPException(status_code=404, detail="Examen no encontrado.")
        if exam["teacher_id"] != payload.teacher_id:
            raise HTTPException(status_code=403, detail="El examen no pertenece a este docente.")
        if exam["status"] != "draft":
            raise HTTPException(status_code=409, detail="Solo se pueden modificar exámenes en borrador.")

        values = _validated_exam_data(conn, payload)
        conn.execute(
            """
            UPDATE exams
            SET subject_id = ?, semester_period = ?, title = ?, instructions = ?,
                opens_at = ?, closes_at = ?, duration_minutes = ?, attempts_allowed = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                payload.subject_id,
                payload.semester_period.strip(),
                values["title"],
                values["instructions"],
                values["opens_at"],
                values["closes_at"],
                payload.duration_minutes,
                payload.attempts_allowed,
                exam_id,
            ),
        )
        conn.execute("DELETE FROM exam_questions WHERE exam_id = ?", (exam_id,))
        _insert_exam_questions(conn, exam_id, values["questions"])
        conn.commit()
    return {"id": exam_id, "status": "draft", "message": "Borrador actualizado."}


@app.post("/api/exams/{exam_id}/publish")
def publish_exam(exam_id: str, teacher_id: int):
    with get_db() as conn:
        exam = conn.execute(
            "SELECT teacher_id, subject_id, semester_period, status FROM exams WHERE id = ?",
            (exam_id,),
        ).fetchone()
        if not exam:
            raise HTTPException(status_code=404, detail="Examen no encontrado.")
        if exam["teacher_id"] != teacher_id:
            raise HTTPException(status_code=403, detail="El examen no pertenece a este docente.")
        _validate_exam_teacher(conn, teacher_id, exam["subject_id"], exam["semester_period"])
        if exam["status"] != "draft":
            raise HTTPException(status_code=409, detail="El examen ya fue publicado.")
        if conn.execute(
            "SELECT 1 FROM exam_questions WHERE exam_id = ? LIMIT 1", (exam_id,)
        ).fetchone() is None:
            raise HTTPException(status_code=400, detail="Agrega reactivos antes de publicar el examen.")
        conn.execute(
            """
            UPDATE exams
            SET status = 'published', published_at = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (datetime.now(timezone.utc).isoformat(), exam_id),
        )
        conn.commit()
    return {"id": exam_id, "status": "published", "message": "Examen publicado."}


def _student_attempt_payload(
    conn: sqlite3.Connection,
    attempt: sqlite3.Row,
    exam: sqlite3.Row,
) -> dict[str, Any]:
    answers = conn.execute(
        "SELECT question_id, answer_index FROM exam_attempt_answers WHERE attempt_id = ?",
        (attempt["id"],),
    ).fetchall()
    answer_by_question = {row["question_id"]: row["answer_index"] for row in answers}
    open_answers = conn.execute(
        "SELECT question_id, answer_text FROM exam_attempt_open_answers WHERE attempt_id = ?",
        (attempt["id"],),
    ).fetchall()
    open_answer_by_question = {row["question_id"]: row["answer_text"] for row in open_answers}
    return {
        "id": attempt["id"],
        "examId": attempt["exam_id"],
        "attemptNumber": attempt["attempt_number"],
        "startedAt": attempt["started_at"],
        "deadlineAt": _exam_deadline(exam, attempt["started_at"]).isoformat(),
        "title": exam["title"],
        "instructions": exam["instructions"],
        "questions": [
            {
                **question,
                "answerIndex": answer_by_question.get(question["id"]),
                "answerText": open_answer_by_question.get(question["id"], ""),
            }
            for question in _exam_questions(conn, exam["id"], include_answer_key=False)
        ],
    }


def _finalize_exam_attempt(
    conn: sqlite3.Connection,
    attempt: sqlite3.Row,
    status: str,
) -> dict[str, Any]:
    questions = conn.execute(
        "SELECT id, question_type, correct_index, points FROM exam_questions WHERE exam_id = ?",
        (attempt["exam_id"],),
    ).fetchall()
    answers = conn.execute(
        "SELECT question_id, answer_index FROM exam_attempt_answers WHERE attempt_id = ?",
        (attempt["id"],),
    ).fetchall()
    answer_by_question = {row["question_id"]: row["answer_index"] for row in answers}

    for question in questions:
        if question["question_type"] == "open_response":
            continue
        answer_index = answer_by_question.get(question["id"])
        correct = answer_index == question["correct_index"] if answer_index is not None else False
        points = question["points"] if correct else 0.0
        conn.execute(
            """
            UPDATE exam_attempt_answers
            SET is_correct = ?, points_awarded = ?
            WHERE attempt_id = ? AND question_id = ?
            """,
            (int(correct), points, attempt["id"], question["id"]),
        )

    submitted_at = datetime.now(timezone.utc).isoformat()
    conn.execute(
        """
        UPDATE exam_attempts
        SET status = ?, submitted_at = ?
        WHERE id = ?
        """,
        (status, submitted_at, attempt["id"]),
    )
    updated = _refresh_exam_attempt_grade(conn, attempt["id"])
    result = _attempt_result(
        updated,
        _pending_manual_review_count(conn, attempt["id"]),
    )
    result["finished"] = True
    return result


def _refresh_exam_attempt_grade(
    conn: sqlite3.Connection,
    attempt_id: str,
) -> sqlite3.Row:
    total = conn.execute(
        """
        SELECT COALESCE(SUM(points), 0)
        FROM exam_questions q
        JOIN exam_attempts a ON a.exam_id = q.exam_id
        WHERE a.id = ?
        """,
        (attempt_id,),
    ).fetchone()[0]
    earned = conn.execute(
        """
        SELECT COALESCE(SUM(points_awarded), 0)
        FROM exam_attempt_answers
        WHERE attempt_id = ?
        """,
        (attempt_id,),
    ).fetchone()[0]
    earned += conn.execute(
        """
        SELECT COALESCE(SUM(points_awarded), 0)
        FROM exam_attempt_open_answers
        WHERE attempt_id = ?
        """,
        (attempt_id,),
    ).fetchone()[0]
    pending = _pending_manual_review_count(conn, attempt_id)
    score = round((earned / total) * 10, 2) if total and not pending else None
    conn.execute(
        """
        UPDATE exam_attempts
        SET score = ?, points_earned = ?, total_points = ?
        WHERE id = ?
        """,
        (score, earned, total, attempt_id),
    )
    return conn.execute(
        "SELECT * FROM exam_attempts WHERE id = ?", (attempt_id,)
    ).fetchone()


@app.post("/api/exams/{exam_id}/attempts", status_code=201)
def start_exam_attempt(exam_id: str, payload: ExamStudentPayload):
    with get_db() as conn:
        student = conn.execute(
            "SELECT id FROM users WHERE id = ? AND role_id = 1 AND is_active = 1",
            (payload.student_id,),
        ).fetchone()
        if not student:
            raise HTTPException(status_code=403, detail="Solo un alumno activo puede iniciar el examen.")
        exam = _exam_record(conn, exam_id)
        if not exam or exam["status"] != "published":
            raise HTTPException(status_code=404, detail="Examen no disponible.")
        enrolled = conn.execute(
            """
            SELECT 1 FROM student_grades
            WHERE user_id = ? AND subject_id = ? AND semester_period = ?
            """,
            (payload.student_id, exam["subject_id"], exam["semester_period"]),
        ).fetchone()
        if not enrolled:
            raise HTTPException(status_code=403, detail="No estás inscrito en la materia de este examen.")

        now = datetime.now(timezone.utc)
        active = conn.execute(
            """
            SELECT * FROM exam_attempts
            WHERE exam_id = ? AND student_id = ? AND status = 'in_progress'
            ORDER BY attempt_number DESC LIMIT 1
            """,
            (exam_id, payload.student_id),
        ).fetchone()
        if active:
            if now > _exam_deadline(exam, active["started_at"]):
                result = _finalize_exam_attempt(conn, active, "expired")
                conn.commit()
                return result
            return _student_attempt_payload(conn, active, exam)

        opens_at = _parse_stored_datetime(exam["opens_at"])
        closes_at = _parse_stored_datetime(exam["closes_at"])
        if now < opens_at or now > closes_at:
            raise HTTPException(status_code=409, detail="El examen no está dentro de su periodo disponible.")

        attempts_used = conn.execute(
            "SELECT COUNT(*) FROM exam_attempts WHERE exam_id = ? AND student_id = ?",
            (exam_id, payload.student_id),
        ).fetchone()[0]
        if attempts_used >= exam["attempts_allowed"]:
            raise HTTPException(status_code=409, detail="Ya utilizaste todos los intentos permitidos.")

        attempt_id = uuid.uuid4().hex
        started_at = now.isoformat()
        conn.execute(
            """
            INSERT INTO exam_attempts (id, exam_id, student_id, attempt_number, started_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (attempt_id, exam_id, payload.student_id, attempts_used + 1, started_at),
        )
        conn.commit()
        attempt = conn.execute("SELECT * FROM exam_attempts WHERE id = ?", (attempt_id,)).fetchone()
        return _student_attempt_payload(conn, attempt, exam)


def _attempt_for_student(
    conn: sqlite3.Connection,
    attempt_id: str,
    student_id: int,
) -> tuple[sqlite3.Row, sqlite3.Row]:
    student = conn.execute(
        "SELECT id FROM users WHERE id = ? AND role_id = 1 AND is_active = 1",
        (student_id,),
    ).fetchone()
    if not student:
        raise HTTPException(status_code=403, detail="La cuenta de alumno no está activa.")
    attempt = conn.execute(
        "SELECT * FROM exam_attempts WHERE id = ? AND student_id = ?",
        (attempt_id, student_id),
    ).fetchone()
    if not attempt:
        raise HTTPException(status_code=404, detail="Intento de examen no encontrado.")
    exam = _exam_record(conn, attempt["exam_id"])
    return attempt, exam


@app.put("/api/exam-attempts/{attempt_id}/answers")
def save_exam_answers(attempt_id: str, payload: ExamAnswersPayload):
    with get_db() as conn:
        attempt, exam = _attempt_for_student(conn, attempt_id, payload.student_id)
        if attempt["status"] != "in_progress":
            raise HTTPException(status_code=409, detail="Este intento ya fue enviado.")
        if datetime.now(timezone.utc) > _exam_deadline(exam, attempt["started_at"]):
            result = _finalize_exam_attempt(conn, attempt, "expired")
            conn.commit()
            return result

        questions = {
            row["id"]: row
            for row in conn.execute(
                "SELECT id, question_type, options_json FROM exam_questions WHERE exam_id = ?",
                (attempt["exam_id"],),
            ).fetchall()
        }
        seen = set()
        answered_at = datetime.now(timezone.utc).isoformat()
        for answer in payload.answers:
            if answer.question_id in seen:
                raise HTTPException(status_code=400, detail="No envíes respuestas duplicadas para el mismo reactivo.")
            seen.add(answer.question_id)
            question = questions.get(answer.question_id)
            if not question:
                raise HTTPException(status_code=400, detail="El examen incluye un reactivo inválido.")
            if question["question_type"] == "open_response":
                if answer.answer_index is not None:
                    raise HTTPException(status_code=400, detail="Una respuesta abierta no puede enviarse como opción.")
                answer_text = answer.answer_text or ""
                if not answer_text.strip():
                    conn.execute(
                        "DELETE FROM exam_attempt_open_answers WHERE attempt_id = ? AND question_id = ?",
                        (attempt_id, answer.question_id),
                    )
                else:
                    conn.execute(
                        """
                        INSERT INTO exam_attempt_open_answers (
                            attempt_id, question_id, answer_text, answered_at
                        ) VALUES (?, ?, ?, ?)
                        ON CONFLICT(attempt_id, question_id) DO UPDATE SET
                            answer_text = excluded.answer_text,
                            points_awarded = NULL,
                            feedback = '',
                            answered_at = excluded.answered_at,
                            graded_at = NULL
                        """,
                        (attempt_id, answer.question_id, answer_text, answered_at),
                    )
                continue
            if answer.answer_text is not None:
                raise HTTPException(status_code=400, detail="Este reactivo requiere una opción de respuesta.")
            if answer.answer_index is None:
                conn.execute(
                    "DELETE FROM exam_attempt_answers WHERE attempt_id = ? AND question_id = ?",
                    (attempt_id, answer.question_id),
                )
                continue
            options = json.loads(question["options_json"])
            if answer.answer_index >= len(options):
                raise HTTPException(status_code=400, detail="Una respuesta seleccionada no es válida.")
            conn.execute(
                """
                INSERT INTO exam_attempt_answers (
                    attempt_id, question_id, answer_index, answered_at
                ) VALUES (?, ?, ?, ?)
                ON CONFLICT(attempt_id, question_id) DO UPDATE SET
                    answer_index = excluded.answer_index,
                    answered_at = excluded.answered_at,
                    is_correct = NULL,
                    points_awarded = 0
                """,
                (attempt_id, answer.question_id, answer.answer_index, answered_at),
            )
        conn.commit()
    return {"saved": True, "savedAt": answered_at}


@app.post("/api/exam-attempts/{attempt_id}/submit")
def submit_exam_attempt(attempt_id: str, payload: ExamStudentPayload):
    with get_db() as conn:
        attempt, exam = _attempt_for_student(conn, attempt_id, payload.student_id)
        if attempt["status"] != "in_progress":
            return _attempt_result(
                attempt,
                _pending_manual_review_count(conn, attempt_id),
            )
        status = (
            "expired"
            if datetime.now(timezone.utc) > _exam_deadline(exam, attempt["started_at"])
            else "submitted"
        )
        result = _finalize_exam_attempt(conn, attempt, status)
        conn.commit()
    return result


@app.put("/api/exam-attempts/{attempt_id}/open-answers/{question_id}/grade")
def grade_open_exam_answer(
    attempt_id: str,
    question_id: int,
    payload: OpenAnswerGradePayload,
):
    with get_db() as conn:
        teacher = conn.execute(
            "SELECT id FROM users WHERE id = ? AND role_id = 2 AND is_active = 1",
            (payload.teacher_id,),
        ).fetchone()
        if not teacher:
            raise HTTPException(status_code=403, detail="Solo un docente activo puede calificar respuestas.")
        attempt = conn.execute(
            """
            SELECT a.*, e.teacher_id
            FROM exam_attempts a
            JOIN exams e ON e.id = a.exam_id
            WHERE a.id = ?
            """,
            (attempt_id,),
        ).fetchone()
        if not attempt:
            raise HTTPException(status_code=404, detail="Intento de examen no encontrado.")
        if attempt["teacher_id"] != payload.teacher_id:
            raise HTTPException(status_code=403, detail="El examen no pertenece a este docente.")
        if attempt["status"] == "in_progress":
            raise HTTPException(status_code=409, detail="No se puede calificar un intento que sigue en curso.")

        question = conn.execute(
            """
            SELECT question_type, points
            FROM exam_questions
            WHERE id = ? AND exam_id = ?
            """,
            (question_id, attempt["exam_id"]),
        ).fetchone()
        if not question or question["question_type"] != "open_response":
            raise HTTPException(status_code=404, detail="Reactivo abierto no encontrado.")
        if not math.isfinite(payload.points) or payload.points > question["points"]:
            raise HTTPException(
                status_code=400,
                detail=f"La calificación debe estar entre 0 y {question['points']} puntos.",
            )
        answer = conn.execute(
            """
            SELECT answer_text FROM exam_attempt_open_answers
            WHERE attempt_id = ? AND question_id = ?
            """,
            (attempt_id, question_id),
        ).fetchone()
        if not answer or not answer["answer_text"].strip():
            raise HTTPException(status_code=409, detail="El alumno no respondió este reactivo abierto.")

        conn.execute(
            """
            UPDATE exam_attempt_open_answers
            SET points_awarded = ?, feedback = ?, graded_at = ?
            WHERE attempt_id = ? AND question_id = ?
            """,
            (
                payload.points,
                payload.feedback.strip(),
                datetime.now(timezone.utc).isoformat(),
                attempt_id,
                question_id,
            ),
        )
        updated = _refresh_exam_attempt_grade(conn, attempt_id)
        pending = _pending_manual_review_count(conn, attempt_id)
        conn.commit()
    return _attempt_result(updated, pending)


def _validate_task_teacher(
    conn: sqlite3.Connection,
    teacher_id: int,
    subject_id: int,
    semester_period: str,
) -> None:
    teacher = conn.execute(
        "SELECT id FROM users WHERE id = ? AND role_id = 2 AND is_active = 1",
        (teacher_id,),
    ).fetchone()
    if not teacher:
        raise HTTPException(status_code=403, detail="Solo un docente activo puede crear esta tarea.")
    assignment = conn.execute(
        """
        SELECT 1 FROM schedules
        WHERE user_id = ? AND subject_id = ? AND semester_period = ?
        LIMIT 1
        """,
        (teacher_id, subject_id, semester_period),
    ).fetchone()
    if not assignment:
        raise HTTPException(status_code=403, detail="La materia y el periodo no están asignados a este docente.")


def _validate_task_student(
    conn: sqlite3.Connection,
    student_id: int,
    task: sqlite3.Row,
) -> None:
    student = conn.execute(
        "SELECT id FROM users WHERE id = ? AND role_id = 1 AND is_active = 1",
        (student_id,),
    ).fetchone()
    if not student:
        raise HTTPException(status_code=403, detail="Solo un alumno activo puede entregar esta tarea.")
    enrollment = conn.execute(
        """
        SELECT 1 FROM student_grades
        WHERE user_id = ? AND subject_id = ? AND semester_period = ?
        LIMIT 1
        """,
        (student_id, task["subject_id"], task["semester_period"]),
    ).fetchone()
    if not enrollment:
        raise HTTPException(status_code=403, detail="El alumno no está inscrito en esta materia y periodo.")


def _academic_task_record(
    conn: sqlite3.Connection,
    task_id: str,
) -> Optional[sqlite3.Row]:
    return conn.execute(
        """
        SELECT t.*, s.name AS subject_name, s.code AS subject_code,
               u.full_name AS teacher_name
        FROM academic_tasks t
        JOIN subjects s ON s.id = t.subject_id
        JOIN users u ON u.id = t.teacher_id
        WHERE t.id = ?
        """,
        (task_id,),
    ).fetchone()


def _academic_task_questions(
    conn: sqlite3.Connection,
    task_id: str,
    include_answer_key: bool,
) -> list[dict[str, Any]]:
    questions = []
    for row in conn.execute(
        """
        SELECT id, position, question_type, prompt, options_json, correct_index, points
        FROM academic_task_questions
        WHERE task_id = ?
        ORDER BY position
        """,
        (task_id,),
    ).fetchall():
        question = {
            "id": row["id"],
            "position": row["position"],
            "questionType": row["question_type"],
            "prompt": row["prompt"],
            "options": json.loads(row["options_json"]),
            "points": row["points"],
        }
        if include_answer_key and row["question_type"] != "open_response":
            question["correctIndex"] = row["correct_index"]
        questions.append(question)
    return questions


def _academic_task_submission_record(
    conn: sqlite3.Connection,
    submission_id: str,
) -> Optional[sqlite3.Row]:
    return conn.execute(
        """
        SELECT sub.*, u.full_name AS student_name, p.student_code,
               t.task_type, t.teacher_id, t.max_points, t.id AS parent_task_id
        FROM academic_task_submissions sub
        JOIN users u ON u.id = sub.student_id
        LEFT JOIN student_profiles p ON p.user_id = sub.student_id
        JOIN academic_tasks t ON t.id = sub.task_id
        WHERE sub.id = ?
        """,
        (submission_id,),
    ).fetchone()


def _academic_task_submission_response(
    conn: sqlite3.Connection,
    row: sqlite3.Row,
    include_answer_key: bool,
) -> dict[str, Any]:
    answers = []
    answer_rows = conn.execute(
        """
        SELECT a.question_id, a.answer_index, a.answer_text, a.is_correct,
               a.points_awarded, a.feedback, q.question_type, q.prompt,
               q.options_json, q.correct_index, q.points
        FROM academic_task_answers a
        JOIN academic_task_questions q ON q.id = a.question_id
        WHERE a.submission_id = ?
        ORDER BY q.position
        """,
        (row["id"],),
    ).fetchall()
    for answer in answer_rows:
        is_open = answer["question_type"] == "open_response"
        options = json.loads(answer["options_json"])
        item = {
            "questionId": answer["question_id"],
            "questionType": answer["question_type"],
            "prompt": answer["prompt"],
            "answer": answer["answer_text"] if is_open else options[answer["answer_index"]],
            "points": answer["points"],
            "pointsAwarded": answer["points_awarded"],
            "pendingReview": bool(is_open and answer["points_awarded"] is None),
            "feedback": answer["feedback"],
        }
        if not is_open:
            item["isCorrect"] = bool(answer["is_correct"])
            if include_answer_key:
                item["correctAnswer"] = options[answer["correct_index"]]
        answers.append(item)

    pending_count = sum(answer["pendingReview"] for answer in answers)
    return {
        "id": row["id"],
        "taskId": row["task_id"],
        "studentId": row["student_id"],
        "studentName": row["student_name"],
        "studentCode": row["student_code"] or "",
        "submittedAt": row["submitted_at"],
        "isLate": bool(row["is_late"]),
        "status": row["status"],
        "score": row["score"],
        "maxPoints": row["max_points"],
        "feedback": row["feedback"],
        "note": row["note"],
        "fileName": row["original_filename"] or "",
        "fileSize": row["file_size"],
        "fileUrl": (
            f"/tasks/submissions/{row['id']}/file"
            if row["stored_filename"]
            else None
        ),
        "answers": answers,
        "pendingReviewCount": pending_count,
    }


def _academic_task_response(
    conn: sqlite3.Connection,
    task: sqlite3.Row,
    role_id: int,
    user_id: int,
) -> dict[str, Any]:
    include_answer_key = role_id != 1
    result = {
        "id": task["id"],
        "subjectId": task["subject_id"],
        "subjectName": task["subject_name"],
        "subjectCode": task["subject_code"],
        "teacherId": task["teacher_id"],
        "teacherName": task["teacher_name"],
        "semesterPeriod": task["semester_period"],
        "title": task["title"],
        "description": task["description"],
        "taskType": task["task_type"],
        "dueAt": task["due_at"],
        "maxPoints": task["max_points"],
        "unitNumber": task["unit_number"],
        "weightPercent": task["weight_percent"],
        "createdAt": task["created_at"],
        "questions": _academic_task_questions(conn, task["id"], include_answer_key),
    }
    if role_id == 1:
        submissions = conn.execute(
            """
            SELECT id FROM academic_task_submissions
            WHERE task_id = ? AND student_id = ?
            """,
            (task["id"], user_id),
        ).fetchall()
    else:
        submissions = conn.execute(
            """
            SELECT id FROM academic_task_submissions
            WHERE task_id = ?
            ORDER BY submitted_at, student_id
            """,
            (task["id"],),
        ).fetchall()
    result["submissions"] = [
        _academic_task_submission_response(
            conn,
            _academic_task_submission_record(conn, submission["id"]),
            include_answer_key,
        )
        for submission in submissions
    ]
    return result


async def _store_academic_task_pdf(
    upload: UploadFile,
) -> tuple[str, str, int, Path]:
    TASK_PDF_DIRECTORY.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{uuid.uuid4().hex}.pdf"
    destination = TASK_PDF_DIRECTORY / stored_filename
    temp_path: Optional[Path] = None
    size = 0
    header = bytearray()
    original_filename = Path((upload.filename or "entrega.pdf").replace("\\", "/")).name
    original_filename = original_filename[:255] or "entrega.pdf"

    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=TASK_PDF_DIRECTORY, prefix=".upload-", suffix=".tmp", delete=False
        ) as temp_file:
            temp_path = Path(temp_file.name)
            while chunk := await upload.read(64 * 1024):
                size += len(chunk)
                if size > MAX_PDF_SIZE:
                    raise HTTPException(status_code=413, detail="El PDF supera el límite de 500 MB.")
                if len(header) < 1024:
                    header.extend(chunk[: 1024 - len(header)])
                temp_file.write(chunk)

        if size == 0 or b"%PDF-" not in header:
            raise HTTPException(status_code=400, detail="El archivo seleccionado no es un PDF válido.")
        os.replace(temp_path, destination)
        return original_filename, stored_filename, size, destination
    finally:
        await upload.close()
        if temp_path and temp_path.exists():
            temp_path.unlink()


def _submission_is_late(task: sqlite3.Row) -> bool:
    return datetime.now(timezone.utc) > _parse_stored_datetime(task["due_at"])


def _refresh_academic_task_submission(
    conn: sqlite3.Connection,
    submission_id: str,
) -> sqlite3.Row:
    pending = conn.execute(
        """
        SELECT COUNT(*)
        FROM academic_task_answers a
        JOIN academic_task_questions q ON q.id = a.question_id
        WHERE a.submission_id = ?
          AND q.question_type = 'open_response'
          AND a.points_awarded IS NULL
        """,
        (submission_id,),
    ).fetchone()[0]
    if pending:
        conn.execute(
            "UPDATE academic_task_submissions SET status = 'pending_review', score = NULL WHERE id = ?",
            (submission_id,),
        )
    else:
        score = conn.execute(
            "SELECT COALESCE(SUM(points_awarded), 0) FROM academic_task_answers WHERE submission_id = ?",
            (submission_id,),
        ).fetchone()[0]
        conn.execute(
            "UPDATE academic_task_submissions SET status = 'graded', score = ? WHERE id = ?",
            (score, submission_id),
        )
    return _academic_task_submission_record(conn, submission_id)


def _validated_task_submission(
    conn: sqlite3.Connection,
    task_id: str,
    student_id: int,
    expected_type: str,
) -> sqlite3.Row:
    task = _academic_task_record(conn, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Tarea no encontrada.")
    if task["task_type"] != expected_type:
        raise HTTPException(status_code=409, detail="El tipo de entrega no corresponde a esta tarea.")
    _validate_task_student(conn, student_id, task)
    existing = conn.execute(
        "SELECT 1 FROM academic_task_submissions WHERE task_id = ? AND student_id = ?",
        (task_id, student_id),
    ).fetchone()
    if existing:
        raise HTTPException(status_code=409, detail="Ya existe una entrega para esta tarea.")
    return task


@app.get("/api/tasks")
def get_academic_tasks(user_id: int):
    with get_db() as conn:
        user = conn.execute(
            "SELECT id, role_id FROM users WHERE id = ? AND is_active = 1",
            (user_id,),
        ).fetchone()
        if not user:
            raise HTTPException(status_code=403, detail="La cuenta no está activa.")
        role_id = user["role_id"]
        if role_id == 2:
            rows = conn.execute(
                """
                SELECT t.*, s.name AS subject_name, s.code AS subject_code,
                       u.full_name AS teacher_name
                FROM academic_tasks t
                JOIN subjects s ON s.id = t.subject_id
                JOIN users u ON u.id = t.teacher_id
                WHERE t.teacher_id = ?
                ORDER BY t.due_at, t.created_at DESC
                """,
                (user_id,),
            ).fetchall()
        elif role_id == 1:
            rows = conn.execute(
                """
                SELECT DISTINCT t.*, s.name AS subject_name, s.code AS subject_code,
                       u.full_name AS teacher_name
                FROM academic_tasks t
                JOIN subjects s ON s.id = t.subject_id
                JOIN users u ON u.id = t.teacher_id
                JOIN student_grades g ON g.subject_id = t.subject_id
                    AND g.semester_period = t.semester_period
                    AND g.user_id = ?
                ORDER BY t.due_at, t.created_at DESC
                """,
                (user_id,),
            ).fetchall()
        elif role_id in (3, 4, 5):
            rows = conn.execute(
                """
                SELECT t.*, s.name AS subject_name, s.code AS subject_code,
                       u.full_name AS teacher_name
                FROM academic_tasks t
                JOIN subjects s ON s.id = t.subject_id
                JOIN users u ON u.id = t.teacher_id
                ORDER BY t.created_at DESC
                """
            ).fetchall()
        else:
            raise HTTPException(status_code=403, detail="Este perfil no puede consultar tareas.")
        return [_academic_task_response(conn, task, role_id, user_id) for task in rows]


@app.post("/api/tasks", status_code=201)
def create_academic_task(payload: TaskPayload):
    title = payload.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="La tarea requiere un título.")
    description = payload.description.strip()
    semester_period = payload.semester_period.strip()
    due_at = _stored_datetime(payload.due_at)

    if payload.task_type == "pdf":
        if payload.max_points is None or not math.isfinite(payload.max_points):
            raise HTTPException(status_code=400, detail="Indica un puntaje máximo válido para la tarea.")
        if payload.questions:
            raise HTTPException(status_code=400, detail="Una tarea de entrega PDF no puede incluir reactivos.")
        max_points = payload.max_points
        questions = []
    else:
        if payload.max_points is not None:
            raise HTTPException(status_code=400, detail="El puntaje del cuestionario se calcula con sus reactivos.")
        questions = _normalise_questions(payload.questions, "la tarea")
        max_points = sum(question["points"] for question in questions)
        if not math.isfinite(max_points):
            raise HTTPException(status_code=400, detail="El puntaje total de la tarea no es válido.")

    with get_db() as conn:
        _validate_task_teacher(conn, payload.teacher_id, payload.subject_id, semester_period)
        task_id = f"TK-{uuid.uuid4().hex}"
        conn.execute(
            """
            INSERT INTO academic_tasks (
                id, subject_id, teacher_id, semester_period, title, description,
                task_type, due_at, max_points
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                task_id,
                payload.subject_id,
                payload.teacher_id,
                semester_period,
                title,
                description,
                payload.task_type,
                due_at,
                max_points,
            ),
        )
        if questions:
            _insert_task_questions(conn, task_id, questions)
        conn.commit()
        return {"id": task_id, "status": "published", "maxPoints": max_points}


@app.post("/api/tasks/{task_id}/submissions/pdf", status_code=201)
async def submit_academic_task_pdf(
    task_id: str,
    student_id: int = Form(...),
    note: str = Form("", max_length=1000),
    file: UploadFile = File(...),
):
    with get_db() as conn:
        task = _validated_task_submission(conn, task_id, student_id, "pdf")

    original_filename, stored_filename, size, file_path = await _store_academic_task_pdf(file)
    submission_id = f"TS-{uuid.uuid4().hex}"
    try:
        with get_db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            task = _validated_task_submission(conn, task_id, student_id, "pdf")
            submitted_at = datetime.now(timezone.utc).isoformat()
            conn.execute(
                """
                INSERT INTO academic_task_submissions (
                    id, task_id, student_id, submitted_at, is_late, status,
                    original_filename, stored_filename, file_size, note
                ) VALUES (?, ?, ?, ?, ?, 'pending_review', ?, ?, ?, ?)
                """,
                (
                    submission_id,
                    task_id,
                    student_id,
                    submitted_at,
                    int(_submission_is_late(task)),
                    original_filename,
                    stored_filename,
                    size,
                    note.strip(),
                ),
            )
            conn.commit()
            result = _academic_task_submission_response(
                conn,
                _academic_task_submission_record(conn, submission_id),
                include_answer_key=False,
            )
    except Exception:
        file_path.unlink(missing_ok=True)
        raise
    return result


@app.post("/api/tasks/{task_id}/submissions/quiz", status_code=201)
def submit_academic_task_quiz(task_id: str, payload: TaskQuizSubmissionPayload):
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        task = _validated_task_submission(conn, task_id, payload.student_id, "quiz")
        questions = conn.execute(
            """
            SELECT id, question_type, options_json, correct_index, points
            FROM academic_task_questions
            WHERE task_id = ? ORDER BY position
            """,
            (task_id,),
        ).fetchall()
        answer_by_question = {answer.question_id: answer for answer in payload.answers}
        question_ids = {question["id"] for question in questions}
        if len(answer_by_question) != len(payload.answers) or set(answer_by_question) != question_ids:
            raise HTTPException(status_code=400, detail="Responde cada reactivo una sola vez.")

        submitted_at = datetime.now(timezone.utc).isoformat()
        has_open_questions = any(question["question_type"] == "open_response" for question in questions)
        submission_id = f"TS-{uuid.uuid4().hex}"
        status = "pending_review" if has_open_questions else "graded"
        conn.execute(
            """
            INSERT INTO academic_task_submissions (
                id, task_id, student_id, submitted_at, is_late, status, score
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                submission_id,
                task_id,
                payload.student_id,
                submitted_at,
                int(_submission_is_late(task)),
                status,
                None if has_open_questions else 0,
            ),
        )
        for question in questions:
            answer = answer_by_question[question["id"]]
            if question["question_type"] == "open_response":
                answer_text = (answer.answer_text or "").strip()
                if not answer_text:
                    raise HTTPException(status_code=400, detail="Responde todas las preguntas abiertas.")
                conn.execute(
                    """
                    INSERT INTO academic_task_answers (
                        submission_id, question_id, answer_text
                    ) VALUES (?, ?, ?)
                    """,
                    (submission_id, question["id"], answer_text),
                )
                continue

            if answer.answer_index is None:
                raise HTTPException(status_code=400, detail="Selecciona una respuesta para cada reactivo.")
            options = json.loads(question["options_json"])
            if answer.answer_index >= len(options):
                raise HTTPException(status_code=400, detail="Una respuesta seleccionada no es válida.")
            is_correct = answer.answer_index == question["correct_index"]
            points_awarded = question["points"] if is_correct else 0
            conn.execute(
                """
                INSERT INTO academic_task_answers (
                    submission_id, question_id, answer_index, is_correct, points_awarded
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    submission_id,
                    question["id"],
                    answer.answer_index,
                    int(is_correct),
                    points_awarded,
                ),
            )
        if not has_open_questions:
            score = conn.execute(
                "SELECT COALESCE(SUM(points_awarded), 0) FROM academic_task_answers WHERE submission_id = ?",
                (submission_id,),
            ).fetchone()[0]
            conn.execute(
                "UPDATE academic_task_submissions SET score = ? WHERE id = ?",
                (score, submission_id),
            )
        conn.commit()
        result = _academic_task_submission_record(conn, submission_id)
        return _academic_task_submission_response(conn, result, include_answer_key=False)


@app.put("/api/tasks/submissions/{submission_id}/grade")
def grade_academic_task_pdf(submission_id: str, payload: TaskGradePayload):
    with get_db() as conn:
        submission = _academic_task_submission_record(conn, submission_id)
        if not submission:
            raise HTTPException(status_code=404, detail="Entrega de tarea no encontrada.")
        if submission["teacher_id"] != payload.teacher_id:
            raise HTTPException(status_code=403, detail="La entrega no pertenece a este docente.")
        if submission["task_type"] != "pdf":
            raise HTTPException(status_code=409, detail="Califica las respuestas abiertas por reactivo.")
        if not math.isfinite(payload.points) or payload.points > submission["max_points"]:
            raise HTTPException(
                status_code=400,
                detail=f"La calificación debe estar entre 0 y {submission['max_points']} puntos.",
            )
        conn.execute(
            """
            UPDATE academic_task_submissions
            SET score = ?, feedback = ?, status = 'graded'
            WHERE id = ?
            """,
            (payload.points, payload.feedback.strip(), submission_id),
        )
        conn.commit()
        updated = _academic_task_submission_record(conn, submission_id)
        return _academic_task_submission_response(conn, updated, include_answer_key=True)


@app.put("/api/tasks/submissions/{submission_id}/answers/{question_id}/grade")
def grade_academic_task_open_answer(
    submission_id: str,
    question_id: int,
    payload: TaskGradePayload,
):
    with get_db() as conn:
        submission = _academic_task_submission_record(conn, submission_id)
        if not submission:
            raise HTTPException(status_code=404, detail="Entrega de tarea no encontrada.")
        if submission["teacher_id"] != payload.teacher_id:
            raise HTTPException(status_code=403, detail="La entrega no pertenece a este docente.")
        if submission["task_type"] != "quiz":
            raise HTTPException(status_code=409, detail="Esta entrega no contiene reactivos.")
        question = conn.execute(
            """
            SELECT question_type, points
            FROM academic_task_questions
            WHERE id = ? AND task_id = ?
            """,
            (question_id, submission["task_id"]),
        ).fetchone()
        if not question or question["question_type"] != "open_response":
            raise HTTPException(status_code=404, detail="Reactivo abierto no encontrado.")
        if not math.isfinite(payload.points) or payload.points > question["points"]:
            raise HTTPException(
                status_code=400,
                detail=f"La calificación debe estar entre 0 y {question['points']} puntos.",
            )
        answer = conn.execute(
            """
            SELECT answer_text FROM academic_task_answers
            WHERE submission_id = ? AND question_id = ?
            """,
            (submission_id, question_id),
        ).fetchone()
        if not answer or not answer["answer_text"].strip():
            raise HTTPException(status_code=409, detail="El alumno no respondió este reactivo abierto.")
        conn.execute(
            """
            UPDATE academic_task_answers
            SET points_awarded = ?, feedback = ?
            WHERE submission_id = ? AND question_id = ?
            """,
            (payload.points, payload.feedback.strip(), submission_id, question_id),
        )
        updated = _refresh_academic_task_submission(conn, submission_id)
        conn.commit()
        return _academic_task_submission_response(conn, updated, include_answer_key=True)


@app.get("/api/tasks/submissions/{submission_id}/file")
def get_academic_task_submission_file(submission_id: str, user_id: int):
    with get_db() as conn:
        submission = conn.execute(
            """
            SELECT sub.student_id, sub.stored_filename, sub.original_filename,
                   t.teacher_id
            FROM academic_task_submissions sub
            JOIN academic_tasks t ON t.id = sub.task_id
            WHERE sub.id = ?
            """,
            (submission_id,),
        ).fetchone()
        if not submission or not submission["stored_filename"]:
            raise HTTPException(status_code=404, detail="Archivo de entrega no encontrado.")
        user = conn.execute(
            "SELECT role_id FROM users WHERE id = ? AND is_active = 1",
            (user_id,),
        ).fetchone()
        if not user:
            raise HTTPException(status_code=403, detail="La cuenta no está activa.")
        role_id = user["role_id"]
        allowed = (
            (role_id == 1 and submission["student_id"] == user_id)
            or (role_id == 2 and submission["teacher_id"] == user_id)
            or role_id in (3, 4, 5)
        )
        if not allowed:
            raise HTTPException(status_code=403, detail="No tienes permiso para consultar esta entrega.")

    path = TASK_PDF_DIRECTORY / submission["stored_filename"]
    if not path.is_file():
        raise HTTPException(status_code=404, detail="El archivo de entrega ya no está disponible.")
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=submission["original_filename"],
    )


## @}


## @defgroup pydantic_models Modelos de Entrada (Pydantic)
## @{

## @brief Credenciales para inicio de sesión.
class LoginPayload(BaseModel):
    ## Nombre de usuario.
    username: str
    ## Contraseña en texto plano.
    password: str


## @brief Payload para registrar un nuevo usuario.
class UserCreate(BaseModel):
    ## Nombre de usuario único (3 a 50 caracteres).
    username: str = Field(..., min_length=3, max_length=50)
    ## Contraseña (6 a 72 caracteres por límite de `bcrypt`).
    password: str = Field(..., min_length=6, max_length=72)
    ## Nombre completo del usuario.
    full_name: str = Field(..., min_length=1)
    ## Identificador del rol asignado (`roles.id`).
    role_id: int


class UserUpdate(BaseModel):
    username: Optional[str] = Field(None, min_length=3, max_length=50)
    password: Optional[str] = Field(None, min_length=6, max_length=72)
    full_name: Optional[str] = Field(None, min_length=1)
    role_id: Optional[int] = None
    is_active: Optional[bool] = None


class StudentProfileUpdate(BaseModel):
    full_name: str = Field(..., min_length=1)
    student_code: str = Field(..., min_length=1)
    program: str = Field(..., min_length=1)
    current_semester: int = Field(..., ge=1, le=12)
    group_name: Optional[str] = None
    curp: Optional[str] = None
    tutor_name: Optional[str] = None


## @brief Payload para crear una materia en el catálogo.
class SubjectCreate(BaseModel):
    ## Clave única de la materia.
    code: str
    ## Nombre de la materia.
    name: str
    ## Número de créditos académicos.
    credits: int
    ## Semestre o nivel en el plan de estudios.
    semester_level: int
    group_name: Optional[str] = None


class SubjectUpdate(BaseModel):
    code: str
    name: str
    credits: int
    semester_level: int
    group_name: Optional[str] = None


## @brief Payload para asignar un horario/clase (`POST /api/schedules`).
class ScheduleCreate(BaseModel):
    ## ID del usuario (docente o responsable) asociado al horario.
    user_id: int
    ## ID de la materia (`subjects.id`).
    subject_id: int
    ## Periodo escolar (por ejemplo, `"2026-1"`).
    semester_period: str
    ## Día de la semana.
    day_of_week: str
    ## Hora de inicio.
    start_time: str
    ## Hora de finalización.
    end_time: str
    ## Aula o salón asignado.
    room: str


## @brief Payload para actualizar un horario existente (`PUT /api/schedules/{schedule_id}`).
class ScheduleUpdate(BaseModel):
    ## ID del usuario asociado al horario.
    user_id: int
    ## ID de la materia (`subjects.id`).
    subject_id: int
    ## Periodo escolar.
    semester_period: str
    ## Día de la semana.
    day_of_week: str
    ## Hora de inicio.
    start_time: str
    ## Hora de finalización.
    end_time: str
    ## Aula o salón asignado.
    room: str


## @brief Payload para registrar una entrada en la bitácora de auditoría.
class AuditLogCreate(BaseModel):
    ## ID del usuario que ejecuta la acción.
    user_id: int
    ## Nombre o clave de la acción realizada.
    action: str
    ## Descripción o detalles adicionales opcionales.
    details: Optional[str] = None


## @brief Payload para registrar o actualizar asistencia (`POST /api/attendance`).
class AttendanceCreate(BaseModel):
    ## ID del horario (`schedules.id`).
    schedule_id: int
    ## ID del alumno (`users.id`).
    student_id: int
    ## Fecha del registro de asistencia.
    date: str
    ## Estado de asistencia (por ejemplo, `"Presente"`, `"Falta"`, `"Retardo"`).
    status: str


## @brief Payload para crear o actualizar calificaciones por unidad (`POST /api/grades`).
class GradeCreate(BaseModel):
    ## ID del alumno (`users.id`).
    user_id: int
    ## ID de la materia (`subjects.id`).
    subject_id: int
    ## Periodo escolar.
    semester_period: str
    ## Calificación de la unidad 1.
    unit_1: Optional[float] = None
    ## Calificación de la unidad 2.
    unit_2: Optional[float] = None
    ## Calificación de la unidad 3.
    unit_3: Optional[float] = None
    ## Calificación de la unidad 4.
    unit_4: Optional[float] = None
    ## Estado académico del registro (por defecto `"Cursando"`).
    status: str = "Cursando"


## @brief Payload para modificar calificaciones existentes (`PUT /api/grades/{grade_id}`).
class GradeUpdate(BaseModel):
    ## Calificación de la unidad 1.
    unit_1: Optional[float] = None
    ## Calificación de la unidad 2.
    unit_2: Optional[float] = None
    ## Calificación de la unidad 3.
    unit_3: Optional[float] = None
    ## Calificación de la unidad 4.
    unit_4: Optional[float] = None
    ## Estado académico del registro.
    status: str = "Cursando"

## @}


## @defgroup auth_endpoints Endpoints de Autenticación
## @{

## @brief Autentica a un usuario mediante `username` y `password` (`POST /api/login`).
## @param payload Credenciales de acceso (`LoginPayload`).
## @return Datos básicos del usuario autenticado (`id`, `user`, `fullName`, `level`, `roleName`).
## @throws HTTPException `401` si el usuario no existe o la contraseña no es válida.
@app.post("/api/login")
def login(payload: LoginPayload):
    clean_user = payload.username.strip()
    with get_db() as conn:
        user = conn.execute(
            """
            SELECT u.id, u.username, u.password_hash, u.full_name, u.role_id,
                   u.is_active, r.name as role_name
            FROM users u
            JOIN roles r ON u.role_id = r.id
            WHERE u.username = ?
            """,
            (clean_user,),
        ).fetchone()

        if not user or not user["is_active"] or not verify_password(payload.password, user["password_hash"]):
            logger.warning("Intento de login fallido para usuario '%s'", clean_user)
            raise HTTPException(status_code=401, detail="Credenciales inválidas o usuario no encontrado.")

        if not is_bcrypt_hash(user["password_hash"]):
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ? AND password_hash = ?",
                (hash_password(payload.password), user["id"], user["password_hash"]),
            )
            conn.commit()

    return {
        "id": user["id"],
        "user": user["username"],
        "fullName": user["full_name"],
        "level": user["role_id"],
        "roleName": user["role_name"],
    }

## @}


## @defgroup users_endpoints Gestión de Usuarios (CRUD)
## @{

## @brief Lista todos los usuarios registrados junto con su rol (`GET /api/users`).
## @return Lista de diccionarios con `id`, `user`, `fullName`, `level` y `roleName`.
@app.get("/api/users")
def get_users():
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT u.id, u.username as user, u.full_name as fullName,
                   u.role_id as level, r.name as roleName, u.is_active as active
            FROM users u
            JOIN roles r ON u.role_id = r.id
            """
        ).fetchall()
    return [dict(row) for row in rows]


@app.get("/api/students")
def get_students():
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT u.id, u.username, u.full_name AS fullName,
                   p.student_code AS studentCode, p.program,
                   p.current_semester AS currentSemester,
                   p.cumulative_gpa AS cumulativeGpa,
                   p.group_name AS groupName,
                   p.curp AS curp,
                   p.tutor_name AS tutorName, p.phone,
                   p.emergency_contact AS emergencyContact
            FROM users u
            LEFT JOIN student_profiles p ON p.user_id = u.id
            WHERE u.role_id = 1
            ORDER BY u.full_name
            """
        ).fetchall()
    return [dict(row) for row in rows]


@app.put("/api/students/{student_id}")
def update_student_profile(student_id: int, payload: StudentProfileUpdate):
    with get_db() as conn:
        student = conn.execute(
            "SELECT id FROM users WHERE id = ? AND role_id = 1",
            (student_id,),
        ).fetchone()
        if not student:
            raise HTTPException(status_code=404, detail="Alumno no encontrado.")
        try:
            conn.execute(
                "UPDATE users SET full_name = ? WHERE id = ?",
                (payload.full_name.strip(), student_id),
            )
            profile = conn.execute(
                "SELECT id FROM student_profiles WHERE user_id = ?",
                (student_id,),
            ).fetchone()
            values = (
                payload.student_code.strip(),
                payload.program.strip(),
                payload.current_semester,
                payload.group_name.strip() if payload.group_name else None,
                payload.curp.strip().upper() if payload.curp else None,
                payload.tutor_name.strip() if payload.tutor_name else None,
            )
            if profile:
                conn.execute(
                    """
                    UPDATE student_profiles
                    SET student_code = ?, program = ?, current_semester = ?,
                        group_name = ?, curp = ?, tutor_name = ?
                    WHERE user_id = ?
                    """,
                    (*values, student_id),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO student_profiles
                        (user_id, student_code, program, current_semester, group_name, curp, tutor_name)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (student_id, *values),
                )
            conn.commit()
        except sqlite3.IntegrityError as exc:
            conn.rollback()
            raise HTTPException(
                status_code=400,
                detail=f"La matrícula ya existe o los datos del expediente no son válidos: {exc}",
            )
    return {"message": f"Expediente del alumno {student_id} actualizado."}


## @brief Crea un nuevo usuario con contraseña hasheada en `bcrypt` (`POST /api/users`).
## @param payload Datos del usuario a crear (`UserCreate`).
## @return Mensaje de confirmación y el `id` generado.
## @throws HTTPException `400` si el `username` ya existe o el `role_id` no es válido.
@app.post("/api/users")
def create_user(payload: UserCreate):
    hashed_pw = hash_password(payload.password)
    with get_db() as conn:
        try:
            cursor = conn.execute(
                "INSERT INTO users (username, password_hash, full_name, role_id) VALUES (?, ?, ?, ?)",
                (payload.username.strip(), hashed_pw, payload.full_name.strip(), payload.role_id),
            )
            conn.commit()
            new_id = cursor.lastrowid
        except sqlite3.IntegrityError as e:
            logger.warning("Fallo al crear usuario '%s': %s", payload.username, e)
            raise HTTPException(
                status_code=400,
                detail="El nombre de usuario ya está registrado o el rol no existe.",
            )
    return {"message": "Usuario creado con éxito", "id": new_id}


## @brief Elimina un usuario por su identificador (`DELETE /api/users/{user_id}`).
## @param user_id Identificador numérico del usuario en la tabla `users`.
## @return Mensaje confirmando la eliminación.
## @throws HTTPException `404` si no existe un usuario con `user_id`.
@app.delete("/api/users/{user_id}")
def delete_user(user_id: int):
    with get_db() as conn:
        cursor = conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        conn.commit()
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail=f"Usuario con ID {user_id} no encontrado.")
    return {"message": f"Usuario con ID {user_id} eliminado."}


@app.put("/api/users/{user_id}")
def update_user(user_id: int, payload: UserUpdate):
    values = payload.dict(exclude_unset=True)
    if not values:
        raise HTTPException(status_code=400, detail="No se proporcionaron cambios para guardar.")

    updates = {}
    if "username" in values:
        updates["username"] = values["username"].strip()
    if "full_name" in values:
        updates["full_name"] = values["full_name"].strip()
    if "role_id" in values:
        updates["role_id"] = values["role_id"]
    if "is_active" in values:
        updates["is_active"] = int(values["is_active"])
    if "password" in values:
        updates["password_hash"] = hash_password(values["password"])

    assignments = ", ".join(f"{column} = ?" for column in updates)
    parameters = [*updates.values(), user_id]
    with get_db() as conn:
        cursor = conn.execute(
            f"UPDATE users SET {assignments} WHERE id = ?",
            parameters,
        )
        conn.commit()
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail=f"Usuario con ID {user_id} no encontrado.")
    return {"message": f"Usuario con ID {user_id} actualizado."}

## @}


## @defgroup subjects_endpoints Catálogo de Materias
## @{

## @brief Obtiene el catálogo completo de materias (`GET /api/subjects`).
## @return Lista de materias con `id`, `code`, `name`, `credits` y `semester`.
@app.get("/api/subjects")
def get_subjects():
    with get_db() as conn:
        rows = conn.execute(
            """SELECT id, code, name, credits, semester_level as semester,
                      group_name as groupName FROM subjects"""
        ).fetchall()
    return [dict(row) for row in rows]


@app.get("/api/subject-units")
def get_subject_unit_configurations(user_id: int):
    with get_db() as conn:
        user = conn.execute(
            "SELECT id, role_id FROM users WHERE id = ? AND is_active = 1",
            (user_id,),
        ).fetchone()
        if not user:
            raise HTTPException(status_code=403, detail="La cuenta no está activa.")
        role_id = user["role_id"]
        query = """
            SELECT DISTINCT schedule.subject_id AS subjectId,
                   schedule.semester_period AS semesterPeriod,
                   COALESCE(configuration.unit_count, 4) AS unitCount,
                   subject.code AS subjectCode, subject.name AS subjectName
            FROM schedules schedule
            JOIN subjects subject ON subject.id = schedule.subject_id
            LEFT JOIN subject_unit_configurations configuration
                ON configuration.subject_id = schedule.subject_id
                AND configuration.semester_period = schedule.semester_period
        """
        if role_id == 2:
            rows = conn.execute(
                query + " WHERE schedule.user_id = ? ORDER BY subject.name, schedule.semester_period",
                (user_id,),
            ).fetchall()
        elif role_id == 1:
            rows = conn.execute(
                query
                + """
                JOIN student_grades enrollment
                    ON enrollment.subject_id = schedule.subject_id
                    AND enrollment.semester_period = schedule.semester_period
                    AND enrollment.user_id = ?
                ORDER BY subject.name, schedule.semester_period
                """,
                (user_id,),
            ).fetchall()
        elif role_id in (3, 4, 5):
            rows = conn.execute(
                query + " ORDER BY subject.name, schedule.semester_period"
            ).fetchall()
        else:
            raise HTTPException(status_code=403, detail="Este perfil no puede consultar unidades.")
    return [dict(row) for row in rows]


@app.put("/api/subject-units")
def update_subject_unit_configuration(payload: SubjectUnitCountPayload):
    semester_period = payload.semester_period.strip()
    if not semester_period:
        raise HTTPException(status_code=400, detail="Indica un periodo escolar válido.")

    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        user = conn.execute(
            "SELECT id, role_id FROM users WHERE id = ? AND is_active = 1",
            (payload.user_id,),
        ).fetchone()
        if not user or user["role_id"] not in (3, 4, 5):
            raise HTTPException(
                status_code=403,
                detail="Solo Control Escolar o un administrador puede configurar las unidades.",
            )
        assigned_period = conn.execute(
            """
            SELECT 1 FROM schedules
            WHERE subject_id = ? AND semester_period = ?
            LIMIT 1
            """,
            (payload.subject_id, semester_period),
        ).fetchone()
        if not assigned_period:
            raise HTTPException(
                status_code=404,
                detail="No existe una asignación de horario para esa materia y periodo.",
            )
        out_of_range = conn.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM academic_tasks
                 WHERE subject_id = ? AND semester_period = ? AND unit_number > ?) +
                (SELECT COUNT(*) FROM exams
                 WHERE subject_id = ? AND semester_period = ? AND unit_number > ?)
            """,
            (
                payload.subject_id,
                semester_period,
                payload.unit_count,
                payload.subject_id,
                semester_period,
                payload.unit_count,
            ),
        ).fetchone()[0]
        if out_of_range:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"No se puede reducir a {payload.unit_count} unidades: "
                    "hay tareas o exámenes asignados a unidades superiores. Reasígnalos primero."
                ),
            )
        conn.execute(
            """
            INSERT INTO subject_unit_configurations (subject_id, semester_period, unit_count)
            VALUES (?, ?, ?)
            ON CONFLICT(subject_id, semester_period)
            DO UPDATE SET unit_count = excluded.unit_count
            """,
            (payload.subject_id, semester_period, payload.unit_count),
        )
        conn.commit()
    return {
        "message": "Número de unidades actualizado.",
        "subjectId": payload.subject_id,
        "semesterPeriod": semester_period,
        "unitCount": payload.unit_count,
    }


## @brief Registra una nueva materia en el catálogo (`POST /api/subjects`).
## @details Normaliza `code` eliminando espacios y convirtiéndolo a mayúsculas.
## @param payload Datos de la materia (`SubjectCreate`).
## @return Mensaje de confirmación y el `id` asignado.
## @throws HTTPException `400` si la clave (`code`) de la materia ya está registrada.
@app.post("/api/subjects")
def create_subject(payload: SubjectCreate):
    clean_code = payload.code.strip().upper()
    with get_db() as conn:
        try:
            cursor = conn.execute(
                """
                INSERT INTO subjects (code, name, credits, semester_level, group_name)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    clean_code,
                    payload.name.strip(),
                    payload.credits,
                    payload.semester_level,
                    payload.group_name.strip() if payload.group_name else None,
                ),
            )
            conn.commit()
            new_id = cursor.lastrowid
        except sqlite3.IntegrityError as e:
            logger.warning("Fallo al crear materia '%s': %s", clean_code, e)
            raise HTTPException(status_code=400, detail="La clave de materia ya existe.")
    return {"message": "Materia registrada con éxito", "id": new_id}


@app.put("/api/subjects/{subject_id}")
def update_subject(subject_id: int, payload: SubjectUpdate):
    with get_db() as conn:
        try:
            cursor = conn.execute(
                """
                UPDATE subjects
                SET code = ?, name = ?, credits = ?, semester_level = ?, group_name = ?
                WHERE id = ?
                """,
                (
                    payload.code.strip().upper(),
                    payload.name.strip(),
                    payload.credits,
                    payload.semester_level,
                    payload.group_name.strip() if payload.group_name else None,
                    subject_id,
                ),
            )
            conn.commit()
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=400, detail=f"Clave de materia duplicada: {exc}")
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Materia no encontrada.")
    return {"message": f"Materia con ID {subject_id} actualizada."}


@app.delete("/api/subjects/{subject_id}")
def delete_subject(subject_id: int):
    with get_db() as conn:
        subject = conn.execute("SELECT id FROM subjects WHERE id = ?", (subject_id,)).fetchone()
        if not subject:
            raise HTTPException(status_code=404, detail="Materia no encontrada.")
        dependencies = conn.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM student_grades WHERE subject_id = ?) +
                (SELECT COUNT(*) FROM schedules WHERE subject_id = ?) AS total
            """,
            (subject_id, subject_id),
        ).fetchone()["total"]
        if dependencies:
            raise HTTPException(
                status_code=409,
                detail="No se puede eliminar una materia con calificaciones u horarios asociados.",
            )
        conn.execute("DELETE FROM subjects WHERE id = ?", (subject_id,))
        conn.commit()
    return {"message": f"Materia con ID {subject_id} eliminada."}

## @}


## @defgroup schedules_endpoints Horarios y Aulas
## @{

## @brief Obtiene todos los horarios con información de usuario y materia (`GET /api/schedules`).
## @return Lista de registros de horario con datos combinados de `schedules`, `users` y `subjects`.
@app.get("/api/schedules")
def get_schedules():
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT s.id, s.user_id, s.subject_id, s.semester_period,
                   u.username as studentUser, u.full_name as teacherName,
                   sub.code as subjectCode, sub.name as subjectName, sub.semester_level as semester,
                   s.day_of_week as day, s.start_time as startTime, s.end_time as endTime, s.room
            FROM schedules s
            JOIN users u ON s.user_id = u.id
            JOIN subjects sub ON s.subject_id = sub.id
            """
        ).fetchall()
    return [dict(row) for row in rows]


## @brief Crea una nueva asignación de horario y clase (`POST /api/schedules`).
## @param payload Datos del horario (`ScheduleCreate`).
## @return Mensaje de confirmación y el `id` creado.
## @throws HTTPException `400` si falla alguna restricción de integridad en SQLite.
@app.post("/api/schedules")
def create_schedule(payload: ScheduleCreate):
    with get_db() as conn:
        try:
            cursor = conn.execute(
                """
                INSERT INTO schedules (user_id, subject_id, semester_period, day_of_week, start_time, end_time, room)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.user_id,
                    payload.subject_id,
                    payload.semester_period,
                    payload.day_of_week,
                    payload.start_time,
                    payload.end_time,
                    payload.room,
                ),
            )
            conn.commit()
            new_id = cursor.lastrowid
        except sqlite3.IntegrityError as e:
            raise HTTPException(status_code=400, detail=f"Error de integridad en base de datos: {e}")
    return {"message": "Horario y clase asignados con éxito", "id": new_id}


## @brief Actualiza un horario existente por ID (`PUT /api/schedules/{schedule_id}`).
## @param schedule_id Identificador del horario a actualizar.
## @param payload Nuevos datos del horario (`ScheduleUpdate`).
## @return Mensaje de confirmación.
## @throws HTTPException `404` si el horario no existe; `400` si hay error de integridad.
@app.put("/api/schedules/{schedule_id}")
def update_schedule(schedule_id: int, payload: ScheduleUpdate):
    with get_db() as conn:
        try:
            cursor = conn.execute(
                """
                UPDATE schedules
                SET user_id = ?, subject_id = ?, semester_period = ?, day_of_week = ?,
                    start_time = ?, end_time = ?, room = ?
                WHERE id = ?
                """,
                (
                    payload.user_id,
                    payload.subject_id,
                    payload.semester_period,
                    payload.day_of_week,
                    payload.start_time,
                    payload.end_time,
                    payload.room,
                    schedule_id,
                ),
            )
            conn.commit()
            if cursor.rowcount == 0:
                raise HTTPException(status_code=404, detail="Horario no encontrado.")
        except sqlite3.IntegrityError as e:
            raise HTTPException(status_code=400, detail=f"Error de integridad: {e}")
    return {"message": f"Horario con ID {schedule_id} actualizado con éxito."}


## @brief Elimina una asignación de horario por ID (`DELETE /api/schedules/{schedule_id}`).
## @param schedule_id Identificador del horario a eliminar.
## @return Mensaje de confirmación.
## @throws HTTPException `404` si no se encuentra el horario.
@app.delete("/api/schedules/{schedule_id}")
def delete_schedule(schedule_id: int):
    with get_db() as conn:
        cursor = conn.execute("DELETE FROM schedules WHERE id = ?", (schedule_id,))
        conn.commit()
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail=f"Horario con ID {schedule_id} no encontrado.")
    return {"message": f"Asignación de horario con ID {schedule_id} eliminado."}

## @}


## @defgroup audit_attendance_endpoints Bitácora de Auditoría y Asistencia
## @{

## @brief Consulta los registros recientes de la bitácora de auditoría (`GET /api/audit-logs`).
## @param limit Cantidad máxima de registros a devolver (por defecto `50`).
## @return Lista ordenada descendentemente por `timestamp` con datos de usuario y acción.
@app.get("/api/audit-logs")
def get_audit_logs(limit: int = 50):
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT a.id, u.username, u.full_name, a.action, a.details, a.timestamp
            FROM audit_logs a
            JOIN users u ON a.user_id = u.id
            ORDER BY a.timestamp DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]


## @brief Registra un evento en la bitácora de auditoría (`POST /api/audit-logs`).
## @param payload Datos del evento (`AuditLogCreate`).
## @return Mensaje de confirmación y el `id` del log creado.
## @throws HTTPException `400` si el `user_id` no existe o los datos violan restricciones.
@app.post("/api/audit-logs")
def create_audit_log(payload: AuditLogCreate):
    with get_db() as conn:
        try:
            cursor = conn.execute(
                "INSERT INTO audit_logs (user_id, action, details) VALUES (?, ?, ?)",
                (payload.user_id, payload.action, payload.details),
            )
            conn.commit()
            new_id = cursor.lastrowid
        except sqlite3.IntegrityError as e:
            raise HTTPException(status_code=400, detail=f"Usuario o datos inválidos para auditoría: {e}")
    return {"message": "Log registrado con éxito", "id": new_id}


## @brief Consulta registros de asistencia para un horario (`GET /api/attendance/{schedule_id}`).
## @param schedule_id Identificador del horario (`schedules.id`).
## @param date Fecha opcional (`YYYY-MM-DD`) para filtrar un día específico.
## @return Lista de registros de asistencia coincidentes.
@app.get("/api/attendance/{schedule_id}")
def get_attendance(schedule_id: int, date: Optional[str] = None):
    with get_db() as conn:
        if date:
            rows = conn.execute(
                "SELECT * FROM attendance WHERE schedule_id = ? AND date = ?",
                (schedule_id, date),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM attendance WHERE schedule_id = ?",
                (schedule_id,),
            ).fetchall()
    return [dict(row) for row in rows]


## @brief Inserta o reemplaza un pase de lista (`POST /api/attendance`).
## @details Utiliza `INSERT OR REPLACE` apoyado en la restricción única `(schedule_id, student_id, date)`.
## @param payload Datos de asistencia (`AttendanceCreate`).
## @return Mensaje de confirmación.
## @throws HTTPException `400` si el horario o el alumno no existen en la base de datos.
@app.post("/api/attendance")
def save_attendance(payload: AttendanceCreate):
    with get_db() as conn:
        try:
            conn.execute(
                """
                INSERT OR REPLACE INTO attendance (schedule_id, student_id, date, status)
                VALUES (?, ?, ?, ?)
                """,
                (payload.schedule_id, payload.student_id, payload.date, payload.status),
            )
            conn.commit()
        except sqlite3.IntegrityError as e:
            raise HTTPException(status_code=400, detail=f"Horario o alumno inexistente: {e}")
    return {"message": "Asistencia guardada correctamente."}

## @}


## @defgroup grades_endpoints Calificaciones y Kardex
## @{

@app.put("/api/grades/assessment-weights")
def update_assessment_weights(payload: AssessmentWeightsPayload):
    semester_period = payload.semester_period.strip()
    if not semester_period:
        raise HTTPException(status_code=400, detail="Indica un periodo escolar válido.")

    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        _validate_task_teacher(
            conn,
            payload.teacher_id,
            payload.subject_id,
            semester_period,
        )
        unit_configuration = conn.execute(
            """
            SELECT unit_count FROM subject_unit_configurations
            WHERE subject_id = ? AND semester_period = ?
            """,
            (payload.subject_id, semester_period),
        ).fetchone()
        unit_count = unit_configuration["unit_count"] if unit_configuration else 4
        task_ids = {
            ("task", row["id"])
            for row in conn.execute(
                """
                SELECT id FROM academic_tasks
                WHERE teacher_id = ? AND subject_id = ? AND semester_period = ?
                """,
                (payload.teacher_id, payload.subject_id, semester_period),
            ).fetchall()
        }
        exam_ids = {
            ("exam", row["id"])
            for row in conn.execute(
                """
                SELECT id FROM exams
                WHERE teacher_id = ? AND subject_id = ? AND semester_period = ?
                    AND status = 'published'
                """,
                (payload.teacher_id, payload.subject_id, semester_period),
            ).fetchall()
        }
        expected = task_ids | exam_ids
        received = [
            (assessment.assessment_type, assessment.assessment_id)
            for assessment in payload.assessments
        ]
        if len(received) != len(set(received)) or set(received) != expected:
            raise HTTPException(
                status_code=400,
                detail="La lista de tareas y exámenes no coincide con las evaluaciones vigentes de la materia.",
            )

        unit_weights: dict[int, float] = {}
        for assessment in payload.assessments:
            if (assessment.unit_number is None) != (assessment.weight_percent is None):
                raise HTTPException(
                    status_code=400,
                    detail="Cada evaluación debe tener unidad y ponderación, o quedar sin asignar.",
                )
            if assessment.weight_percent is None:
                continue
            if not math.isfinite(assessment.weight_percent):
                raise HTTPException(status_code=400, detail="La ponderación debe ser un número válido.")
            unit_number = assessment.unit_number
            if unit_number is None:
                raise HTTPException(
                    status_code=400,
                    detail="Cada ponderación debe estar asociada a una unidad.",
                )
            if unit_number > unit_count:
                raise HTTPException(
                    status_code=400,
                    detail=f"La materia solo tiene configuradas {unit_count} unidades.",
                )
            unit_weights[unit_number] = unit_weights.get(unit_number, 0) + assessment.weight_percent

        for unit_number, total_weight in unit_weights.items():
            if not math.isclose(total_weight, 100, rel_tol=0, abs_tol=1e-6):
                raise HTTPException(
                    status_code=400,
                    detail=f"Las ponderaciones de la unidad {unit_number} deben sumar exactamente 100%.",
                )

        for assessment in payload.assessments:
            table = "academic_tasks" if assessment.assessment_type == "task" else "exams"
            conn.execute(
                f"""
                UPDATE {table}
                SET unit_number = ?, weight_percent = ?
                WHERE id = ?
                """,
                (
                    assessment.unit_number,
                    assessment.weight_percent,
                    assessment.assessment_id,
                ),
            )
        conn.commit()

    return {
        "message": "Ponderaciones guardadas correctamente.",
        "configuredUnits": sorted(unit_weights),
    }


## @brief Obtiene calificaciones, opcionalmente filtradas por alumno (`GET /api/grades`).
## @param student_id ID opcional del alumno (`users.id`) para filtrar su historial.
## @return Lista de calificaciones por unidad y materia.
@app.get("/api/grades")
def get_grades(student_id: Optional[int] = None):
    with get_db() as conn:
        query = """
            SELECT g.id, g.user_id, u_student.full_name as studentName,
                   g.subject_id, sub.code as subjectCode, sub.name as subjectName, sub.credits,
                   g.semester_period, g.unit_1, g.unit_2, g.unit_3, g.unit_4, g.status
            FROM student_grades g
            JOIN users u_student ON g.user_id = u_student.id
            JOIN subjects sub ON g.subject_id = sub.id
        """
        if student_id:
            rows = conn.execute(query + " WHERE g.user_id = ?", (student_id,)).fetchall()
        else:
            rows = conn.execute(query).fetchall()
    return [dict(row) for row in rows]


## @brief Crea o actualiza un registro de calificaciones (`POST /api/grades`).
## @details Busca si ya existe un registro para `(user_id, subject_id, semester_period)`;
##          si existe lo actualiza, y si no lo inserta.
## @param payload Datos de calificaciones (`GradeCreate`).
## @return Diccionario con `message` e `id` del registro afectado.
## @throws HTTPException `400` si hay error de integridad referencial en SQLite.
@app.post("/api/grades")
def save_grade(payload: GradeCreate):
    with get_db() as conn:
        try:
            existing = conn.execute(
                """
                SELECT id FROM student_grades
                WHERE user_id = ? AND subject_id = ? AND semester_period = ?
                """,
                (payload.user_id, payload.subject_id, payload.semester_period),
            ).fetchone()

            if existing:
                conn.execute(
                    """
                    UPDATE student_grades
                    SET unit_1 = ?, unit_2 = ?, unit_3 = ?, unit_4 = ?, status = ?
                    WHERE id = ?
                    """,
                    (
                        payload.unit_1,
                        payload.unit_2,
                        payload.unit_3,
                        payload.unit_4,
                        payload.status,
                        existing["id"],
                    ),
                )
                msg = "Calificaciones actualizadas con éxito."
                new_id = existing["id"]
            else:
                cursor = conn.execute(
                    """
                    INSERT INTO student_grades
                        (user_id, subject_id, semester_period, unit_1, unit_2, unit_3, unit_4, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        payload.user_id,
                        payload.subject_id,
                        payload.semester_period,
                        payload.unit_1,
                        payload.unit_2,
                        payload.unit_3,
                        payload.unit_4,
                        payload.status,
                    ),
                )
                msg = "Calificación registrada con éxito."
                new_id = cursor.lastrowid

            conn.commit()
        except sqlite3.IntegrityError as e:
            raise HTTPException(status_code=400, detail=f"Error de integridad en base de datos: {e}")

    return {"message": msg, "id": new_id}


## @brief Actualiza las unidades y estado de un registro de calificación (`PUT /api/grades/{grade_id}`).
## @param grade_id Identificador del registro en `student_grades`.
## @param payload Nuevos valores de calificaciones y estado (`GradeUpdate`).
## @return Mensaje de confirmación.
## @throws HTTPException `404` si no existe el registro; `400` si ocurre un error de integridad.
@app.put("/api/grades/{grade_id}")
def update_grade(grade_id: int, payload: GradeUpdate):
    with get_db() as conn:
        try:
            cursor = conn.execute(
                """
                UPDATE student_grades
                SET unit_1 = ?, unit_2 = ?, unit_3 = ?, unit_4 = ?, status = ?
                WHERE id = ?
                """,
                (payload.unit_1, payload.unit_2, payload.unit_3, payload.unit_4, payload.status, grade_id),
            )
            conn.commit()
            if cursor.rowcount == 0:
                raise HTTPException(status_code=404, detail="Registro de calificaciones no encontrado.")
        except sqlite3.IntegrityError as e:
            raise HTTPException(status_code=400, detail=f"Error de integridad: {e}")
    return {"message": f"Calificaciones con ID {grade_id} actualizadas con éxito."}


## @brief Elimina un registro de calificaciones por ID (`DELETE /api/grades/{grade_id}`).
## @param grade_id Identificador del registro en `student_grades`.
## @return Mensaje de confirmación.
## @throws HTTPException `404` si no se encuentra el registro.
@app.delete("/api/grades/{grade_id}")
def delete_grade(grade_id: int):
    with get_db() as conn:
        cursor = conn.execute("DELETE FROM student_grades WHERE id = ?", (grade_id,))
        conn.commit()
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail=f"Registro de calificaciones con ID {grade_id} no encontrado.")
    return {"message": f"Registro de calificaciones con ID {grade_id} eliminado."}

## @}
