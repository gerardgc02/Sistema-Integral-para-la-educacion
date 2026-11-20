/**
 * @file ui.js
 * @brief Utilidades compartidas de interfaz: tema, barra superior y consola.
 */

/**
 * @brief Aplica el tema guardado (`"light"` o `"dark"`) y enlaza el botón de alternancia.
 * @param {string} [buttonId="theme-toggle-btn"] ID del botón en el DOM.
 * @return {boolean} `true` si el tema activo es claro, `false` si es oscuro.
 */
function initTheme(buttonId = "theme-toggle-btn") {
  const savedTheme = localStorage.getItem(THEME_STORAGE_KEY);
  if (savedTheme === "light") {
    document.body.classList.add("light-theme");
  }

  const toggleBtn = document.getElementById(buttonId);
  if (toggleBtn) {
    toggleBtn.addEventListener("click", () => {
      const isLight = document.body.classList.toggle("light-theme");
      localStorage.setItem(THEME_STORAGE_KEY, isLight ? "light" : "dark");
    });
  }

  return document.body.classList.contains("light-theme");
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