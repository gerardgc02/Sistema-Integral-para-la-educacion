/**
 * @file dashboard.js
 * @brief Renderizado del panel principal según el nivel RBAC.
 */

/**
 * @brief Renderiza en `#modules-container` las tarjetas autorizadas para el usuario.
 * @param {Object} session Sesión activa del usuario.
 */
function renderModules(session) {
  const grid = document.getElementById("modules-container");
  if (!grid) return;

  grid.innerHTML = "";

  SYSTEM_MODULES
    .filter((module) => module.allowedLevels.includes(session.level))
    .forEach((module) => {
      const card = document.createElement("div");
      card.className = "module-card";

      card.innerHTML = `
        <div>
          <div class="module-header">
            <strong><span aria-hidden="true">${module.icon}</span> ${module.title}</strong>
            <span class="perm-tag perm-rw">Disponible</span>
          </div>
          <p style="font-size:0.85rem; color:var(--text-muted); margin-top:10px;">${module.desc}</p>
        </div>
        <div class="module-actions">
          <button class="active-btn" type="button">Acceder al Módulo</button>
        </div>
      `;

      card.querySelector("button").addEventListener("click", () => {
        logToConsole(`Abriendo el módulo [${module.id}] con credenciales de Nivel ${session.level}.`);
        window.location.href = module.route(session.level);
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
