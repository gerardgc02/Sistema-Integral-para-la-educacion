/**
 * @file login.js
 * @brief Lógica de inicio de sesión y carga de perfiles rápidos en `login.html`.
 */

/**
 * @brief Renderiza la lista de usuarios disponibles desde `GET /api/users` para autocompletar usuario.
 * @param {HTMLElement} container Contenedor donde se insertan las tarjetas de usuario.
 * @param {HTMLElement} errorEl Elemento para mostrar mensajes de error.
 */
async function loadQuickUsers(container, errorEl) {
  if (!container) return;

  try {
    const users = await apiRequest("/api/users");
    container.innerHTML = "";

    if (!Array.isArray(users) || users.length === 0) {
      container.innerHTML =
        "<p style='color:var(--text-muted); font-size:0.85rem;'>No hay usuarios registrados en la base de datos.</p>";
      return;
    }

    users.forEach((u) => {
      const meta = ROLE_META[u.level] || { name: u.roleName || "Usuario", color: "#64748b" };
      const chip = document.createElement("div");
      chip.className = "user-chip";
      chip.style.cssText =
        "padding: 8px; border: 1px solid var(--border); border-radius: 6px; margin-bottom: 8px; " +
        "cursor: pointer; background: var(--bg-input); display: flex; justify-content: space-between; align-items: center;";

      chip.innerHTML = `
        <div>
          <strong>${u.user}</strong>
          <div style="font-size:0.8rem; color:var(--text-muted);">${u.fullName}</div>
        </div>
        <span class="badge" style="background:${meta.color}; color:#fff; padding: 2px 6px; border-radius: 4px; font-size: 0.75rem;">
          LVL ${u.level} - ${meta.name}
        </span>
      `;

      chip.addEventListener("click", () => {
        const userInput = document.getElementById("username");
        const passInput = document.getElementById("password");
        if (userInput) userInput.value = u.user;
        if (passInput) {
          passInput.value = "";
          passInput.focus();
        }
        if (errorEl) errorEl.textContent = "";
      });

      container.appendChild(chip);
    });
  } catch (err) {
    container.innerHTML =
      "<p style='color:var(--text-muted); font-size:0.85rem;'>Backend desconectado. Enciende FastAPI.</p>";
  }
}

document.addEventListener("DOMContentLoaded", () => {
  initTheme();

  // Si ya existe sesión activa, ir directo al dashboard
  if (getActiveSession()) {
    window.location.href = "dashboard.html";
    return;
  }

  const loginForm = document.getElementById("login-form");
  const loginError = document.getElementById("login-error");
  const quickUsersList = document.getElementById("quick-users-list");

  loadQuickUsers(quickUsersList, loginError);

  if (loginForm) {
    loginForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (loginError) loginError.textContent = "";

      const userVal = document.getElementById("username")?.value || "";
      const passVal = document.getElementById("password")?.value || "";

      const session = await loginUser(userVal, passVal);

      if (!session) {
        if (loginError) {
          loginError.textContent = "Error: Credenciales inválidas o servidor inactivo.";
        }
        return;
      }

      window.location.href = "dashboard.html";
    });
  }
});