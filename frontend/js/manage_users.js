/**
 * @file manage_users.js
 * @brief Alta, filtrado por rol y baja de usuarios para `manage_users.html` (niveles 3-4).
 */

const HEADING_TITLES = {
  "1": "Padrón de Alumnos Registrados",
  "2": "Plantilla Docente (Maestros)",
  "3": "Personal de Control Escolar",
  "4": "Personal de Soporte",
  "5": "Personal de Dirección",
  "all": "Todos los Usuarios del Sistema",
};

let allUsersCache = [];
let activeFilter = "1";
let currentSession = null;

/**
 * @brief Renderiza la tabla filtrada según la pestaña de rol activa.
 */
function renderFilteredTable() {
  const tbody = document.getElementById("users-table-body");
  const tableHeading = document.getElementById("table-heading");
  if (!tbody) return;

  if (tableHeading) {
    tableHeading.textContent = HEADING_TITLES[activeFilter] || "Usuarios";
  }

  const filteredUsers = allUsersCache.filter((u) => {
    if (activeFilter === "all") return true;
    return String(u.level) === activeFilter;
  });

  tbody.innerHTML = "";

  if (filteredUsers.length === 0) {
    tbody.innerHTML =
      '<tr><td colspan="5" style="text-align: center; color: var(--text-muted); padding: 20px;">No hay registros en esta categoría.</td></tr>';
    return;
  }

  filteredUsers.forEach((u) => {
    const roleInfo = ROLE_META[u.level] || { name: u.roleName || "Desconocido", color: "#64748b" };
    const tr = document.createElement("tr");

    tr.innerHTML = `
      <td>${u.id}</td>
      <td><strong>${u.fullName}</strong></td>
      <td>${u.user}</td>
      <td><span class="badge" style="background:${roleInfo.color}; color:#fff; padding: 2px 6px; border-radius: 4px;">${roleInfo.name}</span></td>
      <td>
        <div class="action-btns">
          <button type="button" class="btn-sm btn-del" data-action="delete" data-id="${u.id}" data-user="${u.user}">Eliminar</button>
        </div>
      </td>
    `;
    tbody.appendChild(tr);
  });
}

/**
 * @brief Consulta `GET /api/users` y refresca el padrón en pantalla.
 */
async function fetchUsersFromDB() {
  const tbody = document.getElementById("users-table-body");
  try {
    allUsersCache = await apiRequest("/api/users");
    renderFilteredTable();
  } catch (err) {
    console.error("Error de conexión:", err);
    if (tbody) {
      tbody.innerHTML =
        '<tr><td colspan="5" style="color: #ef4444; text-align: center;">Error conectando con FastAPI.</td></tr>';
    }
  }
}

/**
 * @brief Elimina un usuario mediante `DELETE /api/users/{userId}`.
 * @param {number} userId Identificador del usuario.
 * @param {string} username Nombre de usuario para confirmación y validación.
 */
async function deleteUser(userId, username) {
  if (currentSession && username === currentSession.user) {
    alert("No puedes eliminar tu propia cuenta.");
    return;
  }

  if (!confirm(`¿Eliminar al usuario '${username}' de la base de datos?`)) return;

  try {
    await apiRequest(`/api/users/${userId}`, { method: "DELETE" });
    await fetchUsersFromDB();
  } catch (err) {
    alert(err.message);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  initTheme();

  currentSession = requireAuth();
  if (!currentSession) return;

  if (currentSession.level < 3) {
    alert("Acceso denegado: Se requieren privilegios de Control Escolar o Soporte.");
    window.location.href = "dashboard.html";
    return;
  }

  renderUserTopbar(currentSession);

  const form = document.getElementById("user-crud-form");
  const fullnameInp = document.getElementById("f-fullname");
  const usernameInp = document.getElementById("f-username");
  const passwordInp = document.getElementById("f-password");
  const levelSel = document.getElementById("f-level");
  const formError = document.getElementById("form-error");
  const tbody = document.getElementById("users-table-body");
  const tabButtons = document.querySelectorAll(".tab-btn");

  tabButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      tabButtons.forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");

      activeFilter = btn.getAttribute("data-filter");
      if (activeFilter !== "all" && levelSel) {
        levelSel.value = activeFilter;
      }

      renderFilteredTable();
    });
  });

  if (tbody) {
    tbody.addEventListener("click", (e) => {
      const btn = e.target.closest('button[data-action="delete"]');
      if (!btn) return;
      const userId = parseInt(btn.dataset.id, 10);
      const username = btn.dataset.user || "";
      deleteUser(userId, username);
    });
  }

  if (form) {
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (formError) formError.textContent = "";

      const selectedLevel = parseInt(levelSel?.value || "1", 10);
      const payload = {
        username: (usernameInp?.value || "").trim(),
        password: (passwordInp?.value || "").trim(),
        full_name: (fullnameInp?.value || "").trim(),
        role_id: selectedLevel,
      };

      try {
        await apiRequest("/api/users", {
          method: "POST",
          body: JSON.stringify(payload),
        });

        form.reset();
        if (levelSel) levelSel.value = String(selectedLevel);
        await fetchUsersFromDB();
      } catch (err) {
        if (formError) formError.textContent = err.message;
      }
    });
  }

  fetchUsersFromDB();
});