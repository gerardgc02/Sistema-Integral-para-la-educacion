/**
 * @file grades.js
 * @brief Consulta y desglose de calificaciones por unidad para `grades.html`.
 */

/**
 * @brief Formatea el valor de una unidad o muestra un guion atenuado si falta.
 * @param {number|null|undefined} score Calificación de la unidad.
 * @return {string} HTML o texto de la unidad.
 */
function formatUnitCell(score) {
  if (score === null || score === undefined) {
    return '<span style="color:var(--text-muted)">-</span>';
  }
  return Number(score).toFixed(1);
}

/**
 * @brief Construye el badge de promedio final o estatus en curso.
 * @param {Array<number|null|undefined>} units Arreglo con las 4 unidades.
 * @param {string|undefined} status Estatus reportado por el backend.
 * @return {string} HTML del badge de promedio o estatus.
 */
function buildAverageBadge(units, status) {
  const allCompleted = units.every((u) => u !== null && u !== undefined);
  if (allCompleted) {
    const sum = units.reduce((acc, val) => acc + Number(val), 0);
    const avg = (sum / units.length).toFixed(1);
    return `<span class="badge-promedio aprobado">${avg} (Aprobada)</span>`;
  }
  return `<span class="badge-promedio cursando">${status || "En Curso / Pendiente"}</span>`;
}

/**
 * @brief Consulta `GET /api/grades` (filtrando por `student_id` si es nivel 1) y renderiza la tabla.
 * @param {Object} session Sesión activa del usuario.
 */
async function loadRealGrades(session) {
  const tbody = document.getElementById("grades-table-body");
  if (!tbody) return;

  try {
    let endpoint = "/api/grades";
    if (session.level === 1) {
      endpoint += `?student_id=${encodeURIComponent(session.id)}`;
    }

    const grades = await apiRequest(endpoint);
    tbody.innerHTML = "";

    if (!Array.isArray(grades) || grades.length === 0) {
      tbody.innerHTML =
        '<tr><td colspan="6" style="text-align: center; color: var(--text-muted); padding: 20px;">No hay calificaciones registradas en este periodo.</td></tr>';
      return;
    }

    grades.forEach((item) => {
      const units = [item.unit_1, item.unit_2, item.unit_3, item.unit_4];
      const averageBadge = buildAverageBadge(units, item.status);

      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><strong>${item.subjectName || item.subjectCode}</strong></td>
        <td>${formatUnitCell(item.unit_1)}</td>
        <td>${formatUnitCell(item.unit_2)}</td>
        <td>${formatUnitCell(item.unit_3)}</td>
        <td>${formatUnitCell(item.unit_4)}</td>
        <td>${averageBadge}</td>
      `;
      tbody.appendChild(tr);
    });
  } catch (err) {
    console.error("Error de conexión:", err);
    tbody.innerHTML =
      '<tr><td colspan="6" style="color: #ef4444; text-align: center;">Error conectando con FastAPI.</td></tr>';
  }
}

document.addEventListener("DOMContentLoaded", () => {
  initTheme();

  const currentSession = requireAuth();
  if (!currentSession) return;

  renderUserTopbar(currentSession);
  loadRealGrades(currentSession);
});