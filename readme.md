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
python -m pip install fastapi uvicorn pydantic bcrypt python-multipart
```

### 3. Inicializar una base de datos nueva

Desde la raíz del proyecto, ejecuta el inicializador para crear la base y cargar los datos de demostración. Si `backend/database.db` ya existe, el script se detiene sin modificarla:
```Bash
python backend/init_db.py
```
Para reemplazarla intencionalmente, debes indicar explícitamente `--reset`; esta opción elimina todos los datos:
```Bash
python backend/init_db.py --reset
```
No uses `--reset` sobre una instalación existente. Las migraciones de arranque del backend agregan tablas y columnas faltantes sin reinicializar la base.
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
|Maestro2|5555|Nivel 2 (Maestro)|Cuenta docente de demostración.|
|Maestro3|6666|Nivel 2 (Maestro)|Cuenta docente de demostración.|
|Alumno2|7777|Nivel 1 (Alumno)|Expediente y kardex de demostración.|
|Alumno3|8888|Nivel 1 (Alumno)|Expediente y kardex de demostración.|
|direccion1|Direccion2026!|Nivel 5 (Dirección)|Supervisión académica de demostración.|
|control2|Control2026!|Nivel 3 (Control Escolar)|Cuenta administrativa de demostración.|
|control3|Control2026#|Nivel 3 (Control Escolar)|Cuenta administrativa de demostración.|
|soporte2|Soporte2026!|Nivel 4 (Soporte)|Administración técnica de demostración.|
|soporte3|Soporte2026#|Nivel 4 (Soporte)|Administración técnica de demostración.|

Al iniciar FastAPI, los roles 3 y 4 existentes se renombran de forma no destructiva; los usuarios y sus datos conservan sus IDs y relaciones.

Los perfiles comunes contienen contacto y datos opcionales; los perfiles de alumno amplían matrícula, programa, semestre, grupo, tutor e ingreso. El personal usa `employee_profiles`, y `teacher_profiles` agrega especialidad, grado académico y cédula profesional. Los correos de las cuentas de prueba usan el dominio reservado `.invalid`.

El portal registra en SQLite las materias, grupos, horarios, inscripciones, calificaciones, asistencia y expedientes editados. El arranque del backend aplica las migraciones compatibles con bases existentes. Los nuevos registros de demostración de `seed.sql` solo se cargan al inicializar una base nueva.

Los docentes y Soporte pueden publicar libros PDF en la Biblioteca Virtual. Soporte conserva la edición y eliminación; los docentes pueden consultar el acervo y subir nuevos libros. Los metadatos se guardan en SQLite y los archivos en `backend/uploads/library/`; el backend crea la tabla y el directorio al iniciar y acepta PDF de hasta 500 MiB (524,288,000 bytes). En Nginx, configura `client_max_body_size 550M` y asegúrate de contar con espacio temporal suficiente para las subidas. Incluye los directorios `backend/uploads/library/` y `backend/uploads/tasks/` en los respaldos junto con `backend/database.db`.

### Exámenes y evidencias académicas

Los docentes crean exámenes desde **Exámenes**, agregan tantos reactivos de opción múltiple, verdadero/falso o respuesta abierta como necesiten, y configuran apertura, cierre, duración e intentos. El examen queda como borrador hasta que el docente lo publica. El alumno inscrito lo encuentra en **Mis Exámenes**, recibe avisos mientras está disponible y puede reanudar un intento activo; sus respuestas se guardan automáticamente. Las preguntas cerradas se califican al entregar o al agotarse el tiempo; las abiertas quedan pendientes hasta que el docente las revise y asigne puntos. Entonces se publica la calificación final y la retroalimentación. Control Escolar, Dirección y Soporte pueden consultar los exámenes y el detalle de los intentos como evidencia.

Para que una asignatura aparezca al docente, asígnale materia y periodo en **Carga de Materias y Grupos**. Para que el alumno reciba el examen, debe tener una inscripción en esa misma materia y periodo. En una base nueva, usa esas pantallas para asignar el horario docente e inscribir al alumno antes de probar el flujo.

### Tareas y entregas

El docente publica cada tarea como entrega de PDF o como cuestionario y define su fecha y hora límite. Los alumnos inscritos pueden enviar un PDF de hasta 500 MiB o contestar reactivos de opción múltiple, verdadero/falso y respuesta abierta. Las preguntas cerradas se califican automáticamente; las respuestas abiertas y los PDF quedan pendientes para revisión y calificación docente. Las entregas posteriores al vencimiento se aceptan y quedan marcadas como tardías. Las entregas, respuestas y calificaciones se guardan en SQLite; los PDF se almacenan en `backend/uploads/tasks/`.

### Calificaciones por unidad

Control Escolar configura entre 1 y 12 unidades por materia y periodo desde **Carga de Materias y Grupos**; las configuraciones existentes usan cuatro unidades hasta que se cambien. En **Calificaciones por Unidad**, el docente asigna las tareas y los exámenes publicados a una unidad y distribuye el 100% de cada unidad entre sus actividades. Las actividades nuevas quedan sin asignar hasta que el docente las pondere. No se permite reducir el número de unidades mientras haya evaluaciones asignadas por encima del nuevo límite. El promedio de unidad se calcula sobre las actividades ya calificadas, normalizando el peso disponible; las pendientes o no entregadas se excluyen temporalmente. Para los exámenes con varios intentos cuenta la mejor calificación. El promedio acumulado es el promedio simple de las unidades con calificación. Los alumnos consultan en su boleta los promedios por unidad, el acumulado y el detalle de tareas y exámenes.
 