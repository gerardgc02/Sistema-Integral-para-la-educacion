/**
 * @file manage_schedules.js
 * @brief Gestión CRUD de horarios y aulas con filtros para `manage_schedules.html` (niveles 3-4).
 */

let allSchedules = [];
let editingId = null;

/**
 * @brief Obtiene los valores marcados en los checkboxes de días de la semana.
 * @return {Array<string>} Días seleccionados.
 */
function getSelectedDays() {
  return Array.from(document.querySelectorAll('input[name="day"]:checked')).map(
    (cb) => cb.value
  );
}

/**
 * @brief Marca o desmarca los checkboxes de días según el arreglo indicado.
 * @param {Array<string>} [days=[]] Días a marcar.
 */
function setSelectedDays(days = []) {
  document.querySelectorAll('input[name="day"]').forEach((cb) => {
    cb.checked = days.includes(cb.value);
  });
}

/**
 * @brief Carga profesores (nivel >= 2) y materias en los `<select>` del formulario.
 */
async function loadSelectOptions() {
  const teacherSel = document.getElementById("f-teacher");
  const subjectSel = document.getElementById("f-subject");
  const formError = document.getElementById("form-error");

  try {
    const [users, subjects] = await Promise.all([
      apiRequest("/api/users"),
      apiRequest("/api/subjects"),
    ]);

    if (teacherSel) {
      teacherSel.innerHTML = '<option value="">Seleccione un profesor...</option>';
      users
        .filter((u) => u.level >= 2)
        .forEach((u) => {
          const opt = document.createElement("option");
          opt.value = u.id;
          opt.textContent = `${u.fullName} (${u.roleName})`;
          teacherSel.appendChild(opt);
        });
    }

    if (subjectSel) {
      subjectSel.innerHTML = '<option value="">Seleccione una materia...</option>';
      subjects.forEach((sub) => {
        const opt = document.createElement("option");
        opt.value = sub.id;
        opt.textContent = `[${sub.code}] ${sub.name} (Semestre ${sub.semester})`;
        subjectSel.appendChild(opt);
      });
    }
  } catch (err) {
    console.error("Error cargando catálogos auxiliares:", err);
    if (formError) formError.textContent = err.message;
  }
}

/**
 * @brief Renderiza la tabla aplicando los filtros de semestre, día y texto.
 */
function renderFilteredSchedules() {
  const tbody = document.getElementById("schedules-table-body");
  if (!tbody) return;

  const semVal = document.getElementById("filter-semester")?.value || "";
  const dayVal = document.getElementById("filter-day")?.value || "";
  const textVal = (document.getElementById("filter-search")?.value || "")
    .toLowerCase()
    .trim();

  const filtered = allSchedules.filter((item) => {
    const matchSem = !semVal || String(item.semester) === semVal;
    const matchDay = !dayVal || item.day === dayVal;
    const matchText =
      !textVal ||
      (item.subjectCode && item.subjectCode.toLowerCase().includes(textVal)) ||
      (item.subjectName && item.subjectName.toLowerCase().includes(textVal)) ||
      (item.teacherName && item.teacherName.toLowerCase().includes(textVal)) ||
      (item.room && item.room.toLowerCase().includes(textVal));

    return matchSem && matchDay && matchText;
  });

  tbody.innerHTML = "";

  if (filtered.length === 0) {
    tbody.innerHTML =
      '<tr><td colspan="5" style="text-align: center; color: var(--text-muted); padding: 20px;">No se encontraron horarios con los filtros seleccionados.</td></tr>';
    return;
  }

  filtered.forEach((sch) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>
        <strong>${sch.day}</strong><br>
        <span style="font-size: 0.78rem; color: var(--text-muted);">${sch.startTime} - ${sch.endTime}</span>
      </td>
      <td>
        <strong>${sch.subjectCode}</strong><br>
        <span style="font-size: 0.78rem; color: var(--text-muted);">${sch.subjectName || ""}</span>
      </td>
      <td>${sch.teacherName || sch.studentUser}</td>
      <td><code>${sch.room}</code></td>
      <td>
        <div class="action-btns">
          <button type="button" class="btn-edit" data-action="edit" data-id="${sch.id}">Editar</button>
          <button type="button" class="btn-delete" data-action="delete" data-id="${sch.id}">Eliminar</button>
        </div>
      </td>
    `;
    tbody.appendChild(tr);
  });
}

/**
 * @brief Obtiene todos los horarios desde `GET /api/schedules` y actualiza la vista.
 */
async function loadSchedulesTable() {
  const tbody = document.getElementById("schedules-table-body");
  try {
    allSchedules = await apiRequest("/api/schedules");
    renderFilteredSchedules();
  } catch (err) {
    console.error("Error de conexión:", err);
    if (tbody) {
      tbody.innerHTML =
        '<tr><td colspan="5" style="color: #ef4444; text-align: center;">Error conectando con FastAPI.</td></tr>';
    }
  }
}

/**
 * @brief Restaura el formulario a modo creación.
 */
function resetFormMode() {
  editingId = null;
  document.getElementById("form-title").textContent = "Asignar Horario / Clase";
  document.getElementById("submit-btn").textContent = "Asignar Clase";
  document.getElementById("cancel-edit-btn").style.display = "none";
  document.getElementById("form-error").textContent = "";
  document.getElementById("schedule-form").reset();
  document.getElementById("f-period").value = "2026-1";
  setSelectedDays([]);
}

/**
 * @brief Carga un horario existente en el formulario para editarlo (`PUT /api/schedules/{id}`).
 * @param {number} id Identificador del horario.
 */
function startEdit(id) {
  const item = allSchedules.find((s) => s.id === id);
  if (!item) return;

  editingId = id;
  document.getElementById("form-title").textContent = `Editar Horario (ID: ${id})`;
  document.getElementById("submit-btn").textContent = "Actualizar Cambios";
  document.getElementById("cancel-edit-btn").style.display = "block";
  document.getElementById("form-error").textContent = "";

  document.getElementById("f-teacher").value = item.user_id || "";
  document.getElementById("f-subject").value = item.subject_id || "";
  document.getElementById("f-period").value = item.semester_period || "2026-1";
  document.getElementById("f-start").value = item.startTime || "";
  document.getElementById("f-end").value = item.endTime || "";
  document.getElementById("f-room").value = item.room || "";

  setSelectedDays(item.day ? [item.day] : []);
  window.scrollTo({ top: 0, behavior: "smooth" });
}

/**
 * @brief Elimina un horario por ID (`DELETE /api/schedules/{id}`).
 * @param {number} id Identificador del horario.
 */
async function deleteSchedule(id) {
  if (!confirm("¿Estás seguro de eliminar esta asignación de horario?")) return;
  try {
    await apiRequest(`/api/schedules/${id}`, { method: "DELETE" });
    await loadSchedulesTable();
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

  if (currentSession.level < 3) {
    alert("Acceso denegado: Se requieren privilegios de Director.");
    window.location.href = "dashboard.html";
    return;
  }

  renderUserTopbar(currentSession);

  const form = document.getElementById("schedule-form");
  const cancelEditBtn = document.getElementById("cancel-edit-btn");
  const tbody = document.getElementById("schedules-table-body");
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
      if (btn.dataset.action === "delete") deleteSchedule(id);
    });
  }

  if (form) {
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (formError) formError.textContent = "";

      const checkedDays = getSelectedDays();
      if (checkedDays.length === 0) {
        if (formError) {
          formError.textContent = "Debes seleccionar al menos un día de la semana.";
        }
        return;
      }

      const basePayload = {
        user_id: parseInt(document.getElementById("f-teacher").value, 10),
        subject_id: parseInt(document.getElementById("f-subject").value, 10),
        semester_period: document.getElementById("f-period").value.trim(),
        start_time: document.getElementById("f-start").value,
        end_time: document.getElementById("f-end").value,
        room: document.getElementById("f-room").value.trim(),
      };

      try {
        if (editingId) {
          await apiRequest(`/api/schedules/${editingId}`, {
            method: "PUT",
            body: JSON.stringify({
              ...basePayload,
              day_of_week: checkedDays[0],
            }),
          });
          resetFormMode();
          await loadSchedulesTable();
        } else {
          for (const day of checkedDays) {
            await apiRequest("/api/schedules", {
              method: "POST",
              body: JSON.stringify({
                ...basePayload,
                day_of_week: day,
              }),
            });
          }
          form.reset();
          document.getElementById("f-period").value = "2026-1";
          await loadSchedulesTable();
        }
      } catch (err) {
        if (formError) formError.textContent = err.message;
      }
    });
  }

  document.getElementById("filter-semester")?.addEventListener("change", renderFilteredSchedules);
  document.getElementById("filter-day")?.addEventListener("change", renderFilteredSchedules);
  document.getElementById("filter-search")?.addEventListener("input", renderFilteredSchedules);

  loadSelectOptions();
  loadSchedulesTable();
});