# Sistema Integral para la Educación - RBAC

Sistema de gestión escolar basado en Control de Acceso Basado en Roles (RBAC), desarrollado como demostración académica. Permite la administración modular de usuarios, materias, horarios y calificaciones con persistencia en bases de datos relacionales.

---

## 🛠 Tecnologías Utilizadas

* **Backend:** Python, FastAPI, SQLite, Pydantic.
* **Frontend:** HTML5, CSS3, JavaScript (Vanilla con Fetch API y gestión de sesiones mediante `sessionStorage`).
* **Control de Acceso (RBAC):** Cinco perfiles: Alumno, Maestro, Control Escolar, Soporte y Dirección.

---

## 📂 Estructura del Proyecto

```text
.
├── backend
│   ├── database.db          # Base de datos SQLite generada
│   ├── init_db.py           # Script de inicialización y siembra (seed)
│   ├── main.py              # API REST principal con FastAPI
│   ├── schema.sql           # Definición de tablas relacionales
│   └── seed.sql             # Datos iniciales de prueba
├── frontend
│   ├── css/                 # Estilos globales y temas
│   ├── js/                  # Módulos de autenticación (auth.js)
│   ├── login.html           # Acceso al portal SPA
│   ├── portal.html          # Portal SPA con navegación según perfil
│   ├── dashboard.html       # Redirección de compatibilidad al portal
│   ├── manage_users.html    # Módulo CRUD de usuarios (Control Escolar/Soporte)
│   ├── manage_subjects.html # Catálogo y gestión de materias
│   ├── manage_schedules.html# Gestión de horarios y aulas
│   └── student_info.html    # Vistas de expediente y kardex académico
└── readme.md
```
## ⚙️ Guía de Instalación y Configuración

### 1. Prerrequisitos
Asegúrate de tener instalado **Python 3.10+** en tu equipo.

### 2. Crear entorno virtual e instalar dependencias
Abre tu terminal en la **raíz del proyecto**, crea un entorno virtual e instala las dependencias del backend:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install fastapi uvicorn pydantic bcrypt
```

3. Inicializar la base de datos

Con el entorno virtual activado, ejecuta el script para crear `database.db` con el esquema y los datos iniciales. **Este script reemplaza la base de datos existente**; ejecútalo solo para una instalación nueva o si deseas restablecer los datos:
```Bash
python backend/init_db.py
```
Si ya tienes datos y las contraseñas iniciales aún están en texto plano, no reinicialices la base: la API las convierte a bcrypt cuando el usuario inicia sesión correctamente.
## 🚀 ¿Cómo Ejecutar el Sistema?

Para trabajar con el sistema completo, mantén dos terminales abiertas en paralelo:
Paso A: Encender el Servidor Backend (FastAPI)

Desde la raíz del proyecto, activa el entorno virtual (si aún no está activo) y entra a backend:

```Bash
    source .venv/bin/activate
    cd backend
```
Inicia el servidor en modo desarrollo:
 ```Bash
    uvicorn main:app --reload
```
API disponible en: http://127.0.0.1:8000

Documentación interactiva (Swagger): http://127.0.0.1:8000/docs

Paso B: Levantar el Frontend (Interfaz Web)

Abre otra pestaña o ventana en tu terminal y ubícate en la carpeta frontend:
```Bash
cd frontend
```
Levanta un servidor local estático (o usa la extensión Live Server de VS Code):
```Bash
python -m http.server 5500
```
Abre en tu navegador http://127.0.0.1:5500/portal.html (o http://127.0.0.1:5500/login.html).

3. Abre tu navegador favorito (Firefox / Chrome) e ingresa a:
👉 http://127.0.0.1:5500/portal.html

## 🔑 Usuarios de Prueba del Sistema
El sistema cuenta con perfiles precargados para probar los diferentes niveles de jerarquía (RBAC):

|Usuario|Contraseña|Nivel / Rol|Permisos Principales|
|-------|----------|-----------|--------------------|
|Alumno1|1111|Nivel 1 (Alumno)|Visualización de expediente y kardex personal.|
|Maestro1|2222|Nivel 2 (Maestro)|Consulta de grupos y asignaciones académicas.|
|super1|3333|Nivel 3 (Control Escolar)|CRUD de usuarios, materias y horarios.|
|admin|4444|Nivel 4 (Soporte)|Administración técnica y auditoría.|

El nivel 5 (Dirección) se agrega sin usuarios precargados. Al iniciar FastAPI, los roles 3 y 4 existentes se renombran de forma no destructiva; los usuarios y sus datos conservan sus IDs y relaciones.

El portal registra en SQLite las materias, grupos, horarios, inscripciones, calificaciones, asistencia y expedientes editados. Al iniciar el backend se agregan las columnas faltantes sin reinicializar la base de datos. No ejecutes `backend/init_db.py` sobre una instalación existente: reemplaza su base de datos.
