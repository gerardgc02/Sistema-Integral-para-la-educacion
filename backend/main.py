## @file main.py
## @brief API RESTful con FastAPI y SQLite para el Sistema Escolar RBAC.
## @details Gestiona autenticación con `bcrypt`, administración de usuarios,
##          catálogo de materias, horarios, asistencia, bitácora de auditoría
##          y calificaciones, con manejo centralizado de errores y logging.
## @version 1.1.0

import hmac
import json
import logging
import sqlite3
import os
import tempfile
import uuid

from contextlib import contextmanager
from pathlib import Path
from typing import Any, Optional

import bcrypt
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from pydantic import BaseModel, Field


PDF_DIRECTORY = Path(__file__).resolve().parent / "uploads" / "library"
MAX_PDF_SIZE = 25 * 1024 * 1024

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
                        detail="El PDF supera el límite de 25 MB.",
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
