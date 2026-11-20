/**
 * @file dashboard.js
 * @brief Renderizado de módulos según nivel RBAC y navegación para `dashboard.html`.
 */

/**
 * @brief Catálogo maestro de módulos y reglas de acceso por nivel (`1` a `4`).
 */
const SYSTEM_MODULES = [
  {
    id: "MOD_LIBRARY",
    title: "Biblioteca",
    desc: "Catálogo de recursos, libros digitales y material de apoyo.",
    allowedLevels: [1, 2, 3, 4],
    route: () => "work_in_progress.html?mod=Biblioteca"
  },
  {
    id: "MOD_GRADES",
    title: "Calificaciones",
    desc: "Registro y consulta de evaluaciones y notas.",
    allowedLevels: [1, 2, 3, 4],
    route: (level) => (level === 1 ? "grades.html" : "manage_grades.html")
  },
  {
    id: "MOD_SCHEDULE",
    title: "Horario",
    desc: "Calendario de clases y espacios asignados.",
    allowedLevels: [1, 2, 3, 4],
    route: () => "schedule.html"
  },
  {
    id: "MOD_STUDENT_INFO",
    title: "Información del Alumno",
    desc: "Datos personales, expediente académico y estatus de inscripción.",
    allowedLevels: [1, 4],
    route: () => "student_info.html"
  },
  {
    id: "MOD_STUDENT_TASKS",
    title: "Tareas (Alumnos)",
    desc: "Entrega de trabajos pendientes y revisión de fechas límite.",
    allowedLevels: [1],
    route: () => "work_in_progress.html?mod=Tareas%20(Alumnos)"
  },
  {
    id: "MOD_ENROLLED_SUBJECTS",
    title: "Materias Cursadas",
    desc: "Listado de asignaturas activas en el periodo actual.",
    allowedLevels: [1],
    route: () => "subjects.html"
  },
  {
    id: "MOD_TEACHER_INFO",
    title: "Información del Maestro",
    desc: "Datos de contacto, cubículo, departamento y asignaciones.",
    allowedLevels: [2, 4],
    route: () => "work_in_progress.html?mod=Información%20del%20Maestro"
  },
  {
    id: "MOD_ASSIGNMENT_MGMT",
    title: "Creación y Asignación de Tareas",
    desc: "Publicación de actividades, rúbricas y fechas de entrega para grupos.",
    allowedLevels: [2],
    route: () => "work_in_progress.html?mod=Creación%20y%20Asignación%20de%20Tareas"
  },
  {
    id: "MOD_TAUGHT_SUBJECTS",
    title: "Materias Impartidas",
    desc: "Gestión de grupos, listas de asistencia y temarios a cargo.",
    allowedLevels: [2],
    route: () => "work_in_progress.html?mod=Materias%20Impartidas"
  },
  {
    id: "MOD_USER_MGMT",
    title: "Gestión de Alumnos y Maestros",
    desc: "Alta, edición y baja de cuentas de estudiantes y personal docente.",
    allowedLevels: [3, 4],
    route: () => "manage_users.html"
  },
  {
    id: "MOD_SUBJECT_MGMT",
    title: "Catálogo de Materias",
    desc: "Alta, edición y baja de asignaturas, claves, créditos y semestre.",
    allowedLevels: [3, 4],
    route: () => "manage_subjects.html"
  },
  {
    id: "MOD_SCHEDULE_MGMT",
    title: "Gestión de Horarios y Aulas",
    desc: "Asignación de días, horas, salones y laboratorios para los grupos.",
    allowedLevels: [3, 4],
    route: () => "manage_schedules.html"
  }
];

/**
 * @brief Renderiza en `#modules-container` las tarjetas de módulos autorizados para el usuario.
 * @param {Object} session Sesión activa del usuario.
 */
function renderModules(session) {
  const grid = document.getElementById("modules-container");
  if (!grid) return;

  grid.innerHTML = "";

  SYSTEM_MODULES
    .filter((mod) => mod.allowedLevels.includes(session.level))
    .forEach((mod) => {
      const card = document.createElement("div");
      card.className = "module-card";

      card.innerHTML = `
        <div>
          <div class="module-header">
            <strong>${mod.title}</strong>
            <span class="perm-tag perm-rw">Disponible</span>
          </div>
          <p style="font-size:0.85rem; color:var(--text-muted); margin-top:10px;">${mod.desc}</p>
        </div>
        <div class="module-actions">
          <button class="active-btn" type="button">Acceder al Módulo</button>
        </div>
      `;

      const actionBtn = card.querySelector("button");
      actionBtn.addEventListener("click", () => {
        logToConsole(`Abriendo el módulo [${mod.id}] con credenciales de Nivel ${session.level}.`);
        window.location.href = mod.route(session.level);
      });

      grid.appendChild(card);
    });
}

document.addEventListener("DOMContentLoaded", () => {
  initTheme();

  const session = requireAuth();
  if (!session) return;

  renderUserTopbar(session);

  const meta = ROLE_META[session.level] || { name: "Usuario" };
  logToConsole(`Sesión iniciada como ${session.user} (Nivel ${session.level} - ${meta.name}).`);
  renderModules(session);
});