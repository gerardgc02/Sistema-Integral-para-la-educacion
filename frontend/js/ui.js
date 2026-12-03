/**
 * @file ui.js
 * @brief Utilidades compartidas de interfaz: tema, barra superior y consola.
 */

const SYSTEM_MODULES = [
  {
    id: "MOD_LIBRARY",
    title: "Biblioteca",
    desc: "Catálogo de recursos, libros digitales y material de apoyo.",
    icon: "📚",
    allowedLevels: [1, 2, 3, 4, 5],
    route: () => "work_in_progress.html?mod=Biblioteca"
  },
  {
    id: "MOD_GRADES",
    title: "Calificaciones",
    desc: "Registro y consulta de evaluaciones y notas.",
    icon: "📊",
    allowedLevels: [1, 2, 3, 4, 5],
    route: (level) => (level === 1 ? "grades.html" : "manage_grades.html")
  },
  {
    id: "MOD_SCHEDULE",
    title: "Horario",
    desc: "Calendario de clases y espacios asignados.",
    icon: "🗓️",
    allowedLevels: [1, 2, 3, 4, 5],
    route: () => "schedule.html"
  },
  {
    id: "MOD_STUDENT_INFO",
    title: "Información del Alumno",
    desc: "Datos personales, expediente académico y estatus de inscripción.",
    icon: "👤",
    allowedLevels: [1, 4, 5],
    route: () => "student_info.html"
  },
  {
    id: "MOD_STUDENT_TASKS",
    title: "Tareas (Alumnos)",
    desc: "Entrega de trabajos pendientes y revisión de fechas límite.",
    icon: "📝",
    allowedLevels: [1],
    route: () => "work_in_progress.html?mod=Tareas%20(Alumnos)"
  },
  {
    id: "MOD_ENROLLED_SUBJECTS",
    title: "Materias Cursadas",
    desc: "Listado de asignaturas activas en el periodo actual.",
    icon: "📖",
    allowedLevels: [1],
    route: () => "subjects.html"
  },
  {
    id: "MOD_TEACHER_INFO",
    title: "Información del Maestro",
    desc: "Datos de contacto, cubículo, departamento y asignaciones.",
    icon: "🧑‍🏫",
    allowedLevels: [2, 4],
    route: () => "work_in_progress.html?mod=Información%20del%20Maestro"
  },
  {
    id: "MOD_ASSIGNMENT_MGMT",
    title: "Creación y Asignación de Tareas",
    desc: "Publicación de actividades, rúbricas y fechas de entrega para grupos.",
    icon: "📋",
    allowedLevels: [2],
    route: () => "work_in_progress.html?mod=Creación%20y%20Asignación%20de%20Tareas"
  },
  {
    id: "MOD_TAUGHT_SUBJECTS",
    title: "Materias Impartidas",
    desc: "Gestión de grupos, listas de asistencia y temarios a cargo.",
    icon: "🏫",
    allowedLevels: [2],
    route: () => "work_in_progress.html?mod=Materias%20Impartidas"
  },
  {
    id: "MOD_USER_MGMT",
    title: "Gestión de Alumnos y Maestros",
    desc: "Alta, edición y baja de cuentas de estudiantes y personal docente.",
    icon: "👥",
    allowedLevels: [3, 4],
    route: () => "manage_users.html"
  },
  {
    id: "MOD_SUBJECT_MGMT",
    title: "Catálogo de Materias",
    desc: "Alta, edición y baja de asignaturas, claves, créditos y semestre.",
    icon: "📚",
    allowedLevels: [3, 4],
    route: () => "manage_subjects.html"
  },
  {
    id: "MOD_SCHEDULE_MGMT",
    title: "Gestión de Horarios y Aulas",
    desc: "Asignación de días, horas, salones y laboratorios para los grupos.",
    icon: "📅",
    allowedLevels: [3, 4],
    route: () => "manage_schedules.html"
  }
];

/**
 * @brief Aplica el tema guardado (`"light"` o `"dark"`) y enlaza el botón de alternancia.
 * @param {string} [buttonId="theme-toggle-btn"] ID del botón en el DOM.
 * @return {boolean} `true` si el tema activo es claro, `false` si es oscuro.
 */
function initTheme(buttonId = "theme-toggle-btn") {
  const savedTheme = localStorage.getItem(THEME_STORAGE_KEY);
  if (savedTheme === "dark") {
    document.body.classList.add("dark-theme");
  }

  const toggleBtn = document.getElementById(buttonId);
  if (toggleBtn) {
    toggleBtn.addEventListener("click", () => {
      const isDark = document.body.classList.toggle("dark-theme");
      localStorage.setItem(THEME_STORAGE_KEY, isDark ? "dark" : "light");
    });
  }

  return !document.body.classList.contains("dark-theme");
}

/**
 * @brief Pobla los datos de sesión en la barra superior y conecta el botón de cerrar sesión.
 * @param {Object} session Objeto de sesión activa.
 * @param {string} [logoutButtonId="logout-btn"] ID del botón de cierre de sesión.
 */
function renderUserTopbar(session, logoutButtonId = "logout-btn") {
  if (!session) return;

  const meta =
    typeof ROLE_META !== "undefined" && ROLE_META[session.level]
      ? ROLE_META[session.level]
      : { name: session.roleName || "Usuario", color: "#64748b" };

  const nameEl = document.getElementById("display-name");
  const roleEl = document.getElementById("display-role");
  const badgeEl = document.getElementById("display-badge");
  const logoutBtn = document.getElementById(logoutButtonId);

  if (nameEl) {
    nameEl.textContent = session.fullName || session.user;
  }
  if (roleEl) {
    roleEl.textContent = `Usuario: ${session.user} | Perfil: ${meta.name}`;
  }
  if (badgeEl) {
    badgeEl.textContent = `LVL ${session.level} - ${meta.name.toUpperCase()}`;
    if (meta.color) {
      badgeEl.style.background = meta.color;
    }
  }
  if (logoutBtn && typeof logoutUser === "function") {
    logoutBtn.addEventListener("click", logoutUser);
  }

  renderApplicationSidebar(session, meta);
}

/**
 * @brief Renderiza navegación lateral con los módulos disponibles para el rol actual.
 * @param {Object} session Sesión activa del usuario.
 * @param {Object} meta Metadatos visuales del rol.
 */
function renderApplicationSidebar(session, meta) {
  const sidebar = document.createElement("aside");
  sidebar.className = "app-sidebar";
  sidebar.setAttribute("aria-label", "Navegación principal");
  sidebar.innerHTML = `
    <div class="app-sidebar__brand">
      <a href="dashboard.html" aria-label="SIGEMS, inicio">
        <span class="app-sidebar__brand-mark" aria-hidden="true">🎓</span>
        <span><strong>SIGEMS</strong><small>Portal escolar</small></span>
      </a>
    </div>
    <div class="app-sidebar__profile">
      <div class="app-sidebar__avatar" aria-hidden="true"></div>
      <div class="app-sidebar__identity">
        <strong class="app-sidebar__name"></strong>
        <span class="app-sidebar__role"></span>
      </div>
      <span class="app-sidebar__online" aria-label="En línea"></span>
    </div>
    <div class="app-sidebar__section-label">MENÚ PRINCIPAL</div>
    <nav class="app-sidebar__nav"></nav>
    <div class="app-sidebar__footer">
      <button class="app-sidebar__logout" type="button">↪ <span>Cerrar sesión</span></button>
    </div>
  `;

  const fullName = session.fullName || session.user;
  const initials = fullName
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part.charAt(0))
    .join("")
    .toUpperCase();
  sidebar.querySelector(".app-sidebar__avatar").textContent = initials;
  sidebar.querySelector(".app-sidebar__name").textContent = fullName;
  sidebar.querySelector(".app-sidebar__role").textContent = meta.name;

  const nav = sidebar.querySelector(".app-sidebar__nav");
  const activeLocation = `${window.location.pathname}${window.location.search}`;
  const homeLink = document.createElement("a");
  homeLink.className = "app-sidebar__link";
  homeLink.href = "dashboard.html";
  homeLink.innerHTML = '<span class="app-sidebar__icon" aria-hidden="true">⌂</span><span>Panel principal</span>';
  if (window.location.pathname.endsWith("/dashboard.html")) {
    homeLink.classList.add("is-active");
    homeLink.setAttribute("aria-current", "page");
  }
  nav.appendChild(homeLink);

  SYSTEM_MODULES
    .filter((module) => module.allowedLevels.includes(session.level))
    .forEach((module) => {
      const link = document.createElement("a");
      link.className = "app-sidebar__link";
      link.href = module.route(session.level);
      link.innerHTML =
        `<span class="app-sidebar__icon" aria-hidden="true">${module.icon}</span>` +
        `<span>${module.title}</span>`;
      const target = new URL(link.href, window.location.href);
      if (`${target.pathname}${target.search}` === activeLocation) {
        link.classList.add("is-active");
        link.setAttribute("aria-current", "page");
      }
      nav.appendChild(link);
    });

  const overlay = document.createElement("button");
  overlay.className = "app-sidebar-overlay";
  overlay.type = "button";
  overlay.setAttribute("aria-label", "Cerrar menú de navegación");

  const toggleButton = document.createElement("button");
  toggleButton.className = "app-sidebar-toggle";
  toggleButton.type = "button";
  toggleButton.setAttribute("aria-label", "Abrir menú de navegación");
  toggleButton.setAttribute("aria-expanded", "false");
  toggleButton.innerHTML = '<span aria-hidden="true">☰</span>';

  const closeSidebar = () => {
    document.body.classList.remove("sidebar-open");
    toggleButton.setAttribute("aria-expanded", "false");
    toggleButton.setAttribute("aria-label", "Abrir menú de navegación");
  };
  const toggleSidebar = () => {
    const isOpen = document.body.classList.toggle("sidebar-open");
    toggleButton.setAttribute("aria-expanded", String(isOpen));
    toggleButton.setAttribute(
      "aria-label",
      isOpen ? "Cerrar menú de navegación" : "Abrir menú de navegación"
    );
  };

  overlay.addEventListener("click", closeSidebar);
  toggleButton.addEventListener("click", toggleSidebar);
  sidebar.querySelector(".app-sidebar__logout").addEventListener("click", logoutUser);
  sidebar.querySelectorAll(".app-sidebar__link").forEach((link) => {
    link.addEventListener("click", closeSidebar);
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeSidebar();
  });

  const topbar = document.querySelector(".topbar");
  if (topbar) {
    const pageHeading = document.createElement("div");
    pageHeading.className = "app-page-heading";
    const title = document.createElement("strong");
    title.textContent = document.title.split(/[|–-]/)[0].trim() || "SIGEMS";
    const subtitle = document.createElement("small");
    subtitle.textContent = "Portal escolar";
    pageHeading.append(title, subtitle);
    topbar.prepend(toggleButton, pageHeading);
  }

  document.body.classList.add("has-sidebar");
  document.body.prepend(overlay, sidebar);
}

/**
 * @brief Imprime un mensaje con hora local en el elemento de consola (`#system-console`).
 * @param {string} msg Texto a mostrar.
 * @param {string} [consoleId="system-console"] ID del contenedor de consola.
 */
function logToConsole(msg, consoleId = "system-console") {
  const consoleEl = document.getElementById(consoleId);
  if (!consoleEl) return;
  const timestamp = new Date().toLocaleTimeString();
  consoleEl.textContent = `[${timestamp}] ${msg}`;
}