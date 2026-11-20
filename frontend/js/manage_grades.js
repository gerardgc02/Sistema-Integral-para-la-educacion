/**
 * @file manage_grades.js
 * @brief Lógica CRUD de calificaciones por unidad para `manage_grades.html` (niveles 2-4).
 */

let allGrades = [];
let editingId = null;

/**
 * @brief Formatea una calificación numérica a un decimal o devuelve `"-"`.
 * @param {number|null|undefined} val Valor numérico de la unidad.
 * @return {string} Cadena formateada.
 */
function formatScore(val) {
  return val !== null && val !== undefined ? Number(val).toFixed(1) : "-";
}

/**
 * @brief Parsea un campo de entrada numérico o devuelve `null` si está vacío.
 * @param {HTMLInputElement|null} input Campo `<input type="number">`.
 * @return {number|null} Número flotante o `null`.
 */
function parseOptionalScore(input) {
  if (!input || input.value.trim() === "") return null;
  const parsed = parseFloat(input.value);
  return Number.isNaN(parsed) ? null : parsed;
}

/**
 * @brief Carga alumnos (nivel 1) y materias en los `<select>` del formulario.
 */
async function loadSelects() {
  const studentSel = document.getElementById("f-student");
  const subjectSel = document.getElementById("f-subject");
  const formError = document.getElementById("form-error");

  try {
    const [users, subjects] = await Promise.all([
      apiRequest("/api/users"),
      apiRequest("/api/subjects"),
    ]);

    if (studentSel) {
      studentSel.innerHTML = '<option value="">Seleccione un alumno...</option>';
      users
        .filter((u) => u.level === 1)
        .forEach((u) => {
          const opt = document.createElement("option");
          opt.value = u.id;
          opt.textContent = `${u.fullName} (${u.user})`;
          studentSel.appendChild(opt);
        });
    }

    if (subjectSel) {
      subjectSel.innerHTML = '<option value="">Seleccione una materia...</option>';
      subjects.forEach((sub) => {
        const opt = document.createElement("option");
        opt.value = sub.id;
        opt.textContent = `[${sub.code}] ${sub.name}`;
        subjectSel.appendChild(opt);
      });
    }
  } catch (err) {
    console.error("Error cargando catálogos:", err);
    if (formError) formError.textContent = err.message;
  }
}

/**
 * @brief Renderiza la tabla del historial de calificaciones registradas.
 */
function renderGradesTable() {
  const tbody = document.getElementById("grades-table-body");
  if (!tbody) return;

  tbody.innerHTML = "";
  if (allGrades.length === 0) {
    tbody.innerHTML =
      '<tr><td colspan="6" style="text-align: center; color: var(--text-muted); padding: 20px;">No hay calificaciones registradas.</td></tr>';
    return;
  }

  allGrades.forEach((g) => {
    const unitsStr = [
      formatScore(g.unit_1),
      formatScore(g.unit_2),
      formatScore(g.unit_3),
      formatScore(g.unit_4),
    ].join(" | ");

    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td><strong>${g.studentName}</strong></td>
      <td><strong>${g.subjectCode}</strong> - ${g.subjectName}</td>
      <td>${g.semester_period}</td>
      <td><code>${unitsStr}</code></td>
      <td><span style="font-weight: bold; color: var(--accent);">${g.status || "Cursando"}</span></td>
      <td>
        <div class="action-btns">
          <button type="button" class="btn-edit" data-action="edit" data-id="${g.id}">Editar</button>
          <button type="button" class="btn-delete" data-action="delete" data-id="${g.id}">Eliminar</button>
        </div>
      </td>
    `;
    tbody.appendChild(tr);
  });
}

/**
 * @brief Consulta `GET /api/grades` y actualiza la tabla.
 */
async function loadGrades() {
  const tbody = document.getElementById("grades-table-body");
  try {
    allGrades = await apiRequest("/api/grades");
    renderGradesTable();
  } catch (err) {
    console.error(err);
    if (tbody) {
      tbody.innerHTML =
        '<tr><td colspan="6" style="color: #ef4444; text-align: center;">Error conectando con la API.</td></tr>';
    }
  }
}

/**
 * @brief Restaura el formulario a modo creación.
 */
function resetFormMode() {
  const form = document.getElementById("grade-form");
  const formTitle = document.getElementById("form-title");
  const submitBtn = document.getElementById("submit-btn");
  const cancelEditBtn = document.getElementById("cancel-edit-btn");
  const studentSel = document.getElementById("f-student");
  const subjectSel = document.getElementById("f-subject");
  const periodInp = document.getElementById("f-period");
  const formError = document.getElementById("form-error");

  editingId = null;
  if (formTitle) formTitle.textContent = "Asentar Calificaciones";
  if (submitBtn) submitBtn.textContent = "Guardar Calificación";
  if (cancelEditBtn) cancelEditBtn.style.display = "none";
  if (formError) formError.textContent = "";
  if (form) form.reset();
  if (periodInp) periodInp.value = "2026-1";
  if (studentSel) studentSel.disabled = false;
  if (subjectSel) subjectSel.disabled = false;
}

/**
 * @brief Carga un registro existente en el formulario para editarlo (`PUT /api/grades/{id}`).
 * @param {number} id Identificador de la calificación.
 */
function startEdit(id) {
  const item = allGrades.find((g) => g.id === id);
  if (!item) return;

  editingId = id;
  document.getElementById("form-title").textContent = `Editar Calificación (ID: ${id})`;
  document.getElementById("submit-btn").textContent = "Actualizar Cambios";
  document.getElementById("cancel-edit-btn").style.display = "block";

  const studentSel = document.getElementById("f-student");
  const subjectSel = document.getElementById("f-subject");
  studentSel.value = item.user_id;
  subjectSel.value = item.subject_id;
  studentSel.disabled = true;
  subjectSel.disabled = true;

  document.getElementById("f-period").value = item.semester_period || "2026-1";
  document.getElementById("f-u1").value = item.unit_1 !== null && item.unit_1 !== undefined ? item.unit_1 : "";
  document.getElementById("f-u2").value = item.unit_2 !== null && item.unit_2 !== undefined ? item.unit_2 : "";
  document.getElementById("f-u3").value = item.unit_3 !== null && item.unit_3 !== undefined ? item.unit_3 : "";
  document.getElementById("f-u4").value = item.unit_4 !== null && item.unit_4 !== undefined ? item.unit_4 : "";
  document.getElementById("f-status").value = item.status || "Cursando";

  window.scrollTo({ top: 0, behavior: "smooth" });
}

/**
 * @brief Elimina un registro de calificación (`DELETE /api/grades/{id}`).
 * @param {number} id Identificador de la calificación.
 */
async function deleteGrade(id) {
  if (!confirm("¿Eliminar este registro de calificaciones?")) return;
  try {
    await apiRequest(`/api/grades/${id}`, { method: "DELETE" });
    await loadGrades();
    if (editingId === id) {
      resetFormMode();
    }
  } catch (err) {
    alert(err.message);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  initTheme();

  const currentSession = requireAuth();
  if (!currentSession) return;

  if (currentSession.level < 2) {
    alert("Acceso denegado: Se requieren privilegios de Maestro o Director.");
    window.location.href = "dashboard.html";
    return;
  }

  renderUserTopbar(currentSession);

  const form = document.getElementById("grade-form");
  const cancelEditBtn = document.getElementById("cancel-edit-btn");
  const tbody = document.getElementById("grades-table-body");
  const formError = document.getElementById("form-error");

  if (cancelEditBtn) {
    cancelEditBtn.addEventListener("click", resetFormMode);
  }

  if (tbody) {
    tbody.addEventListener("click", (e) => {
      const btn = e.target.closest("button[data-action]");
      if (!btn) return;
      const id = parseInt(btn.dataset.id, 10);
      if (btn.dataset.action === "edit") startEdit(id);
      if (btn.dataset.action === "delete") deleteGrade(id);
    });
  }

  if (form) {
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (formError) formError.textContent = "";

      const payload = {
        user_id: parseInt(document.getElementById("f-student").value, 10),
        subject_id: parseInt(document.getElementById("f-subject").value, 10),
        semester_period: document.getElementById("f-period").value.trim(),
        unit_1: parseOptionalScore(document.getElementById("f-u1")),
        unit_2: parseOptionalScore(document.getElementById("f-u2")),
        unit_3: parseOptionalScore(document.getElementById("f-u3")),
        unit_4: parseOptionalScore(document.getElementById("f-u4")),
        status: document.getElementById("f-status").value,
      };

      try {
        if (editingId) {
          await apiRequest(`/api/grades/${editingId}`, {
            method: "PUT",
            body: JSON.stringify(payload),
          });
        } else {
          await apiRequest("/api/grades", {
            method: "POST",
            body: JSON.stringify(payload),
          });
        }

        resetFormMode();
        await loadGrades();
      } catch (err) {
        if (formError) formError.textContent = err.message;
      }
    });
  }

  loadSelects();
  loadGrades();
});