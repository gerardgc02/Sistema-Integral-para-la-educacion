/**
 * @file schedule.js
 * @brief Renderizado del calendario semanal de clases para `schedule.html`.
 */

const WEEK_DAYS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes"];

const FALLBACK_SCHEDULES = {
  1: [
    {
      hora: "07:00 - 09:00",
      Lunes: "Sistemas Embebidos<span class='room-tag'>Lab. Electrónica 3</span>",
      Martes: "Arquitectura de Computadoras<span class='room-tag'>Aula 204</span>",
      Miércoles: "Sistemas Embebidos<span class='room-tag'>Lab. Electrónica 3</span>",
      Jueves: "Arquitectura de Computadoras<span class='room-tag'>Aula 204</span>",
      Viernes: "Redes de Computadoras<span class='room-tag'>Lab. Redes 1</span>",
    },
    {
      hora: "09:00 - 11:00",
      Lunes: "Sistemas Operativos y Kernel<span class='room-tag'>Lab. Sistemas 2</span>",
      Martes: "Redes de Computadoras<span class='room-tag'>Lab. Redes 1</span>",
      Miércoles: "Sistemas Operativos y Kernel<span class='room-tag'>Lab. Sistemas 2</span>",
      Jueves: "Matemáticas Discretas<span class='room-tag'>Aula 105</span>",
      Viernes: "Sistemas Operativos y Kernel<span class='room-tag'>Lab. Sistemas 2</span>",
    },
    {
      hora: "11:00 - 12:00",
      Lunes: "Asesoría / Tutoría<span class='room-tag'>Cubículo 12</span>",
      Martes: "Estudio Libre<span class='room-tag'>Biblioteca</span>",
      Miércoles: "Asesoría / Tutoría<span class='room-tag'>Cubículo 12</span>",
      Jueves: "Estudio Libre<span class='room-tag'>Biblioteca</span>",
      Viernes: "Revisión de Proyectos<span class='room-tag'>Lab. Central</span>",
    },
  ],
  2: [
    {
      hora: "08:00 - 10:00",
      Lunes: "Microcontroladores ARM (Grupo A)<span class='room-tag'>Lab. Embedded</span>",
      Martes: "Asesorías Docentes<span class='room-tag'>Cubículo 4B</span>",
      Miércoles: "Microcontroladores ARM (Grupo A)<span class='room-tag'>Lab. Embedded</span>",
      Jueves: "Junta de Academia<span class='room-tag'>Sala Juntas</span>",
      Viernes: "Sistemas Digitales Avanzados<span class='room-tag'>Lab. Electrónica</span>",
    },
    {
      hora: "10:00 - 12:00",
      Lunes: "Sistemas Digitales Avanzados<span class='room-tag'>Lab. Electrónica</span>",
      Martes: "Microcontroladores ARM (Grupo A)<span class='room-tag'>Lab. Embedded</span>",
      Miércoles: "Sistemas Digitales Avanzados<span class='room-tag'>Lab. Electrónica</span>",
      Jueves: "Asesorías Docentes<span class='room-tag'>Cubículo 4B</span>",
      Viernes: "Investigación y Desarrollo<span class='room-tag'>Lab. Central</span>",
    },
  ],
};

/**
 * @brief Normaliza el nombre de un día de la semana para mapearlo a `WEEK_DAYS`.
 * @param {string} dayName Nombre del día devuelto por la API.
 * @return {string} Nombre canónico del día.
 */
function normalizeDay(dayName = "") {
  const clean = dayName
    .trim()
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "");

  const map = {
    lunes: "Lunes",
    martes: "Martes",
    miercoles: "Miércoles",
    jueves: "Jueves",
    viernes: "Viernes",
  };
  return map[clean] || dayName;
}

/**
 * @brief Agrupa una lista plana de registros de `/api/schedules` en filas por bloque horario.
 * @param {Array<Object>} records Registros provenientes de `GET /api/schedules`.
 * @return {Array<Object>} Filas listas para renderizar en la tabla semanal.
 */
function groupSchedulesBySlot(records) {
  const slotsMap = new Map();

  records.forEach((item) => {
    const slotKey = `${item.startTime} - ${item.endTime}`;
    const dayKey = normalizeDay(item.day);
    if (!WEEK_DAYS.includes(dayKey)) return;

    if (!slotsMap.has(slotKey)) {
      slotsMap.set(slotKey, {
        hora: slotKey,
        Lunes: "",
        Martes: "",
        Miércoles: "",
        Jueves: "",
        Viernes: "",
      });
    }

    const row = slotsMap.get(slotKey);
    const subjectLabel = item.subjectName
      ? `<strong>${item.subjectCode}</strong> - ${item.subjectName}`
      : `<strong>${item.subjectCode}</strong>`;
    const teacherLabel = item.teacherName ? ` · ${item.teacherName}` : "";
    const cellHtml = `${subjectLabel}${teacherLabel}<span class='room-tag'>${item.room}</span>`;

    row[dayKey] = row[dayKey] ? `${row[dayKey]}<hr style="border:0;border-top:1px solid var(--border);margin:6px 0;">${cellHtml}` : cellHtml;
  });

  return Array.from(slotsMap.values()).sort((a, b) => a.hora.localeCompare(b.hora));
}

/**
 * @brief Renderiza las filas del calendario semanal en `#schedule-table-body`.
 * @param {Array<Object>} rows Filas con `hora` y columnas por día.
 */
function renderScheduleRows(rows) {
  const tbody = document.getElementById("schedule-table-body");
  if (!tbody) return;

  tbody.innerHTML = "";

  rows.forEach((row) => {
    const tr = document.createElement("tr");
    const dayCells = WEEK_DAYS.map((day) => {
      const content = row[day] || `<span style="color:var(--text-muted);font-size:0.78rem;">—</span>`;
      return `<td><div class="class-cell">${content}</div></td>`;
    }).join("");

    tr.innerHTML = `<td>${row.hora}</td>${dayCells}`;
    tbody.appendChild(tr);
  });
}

/**
 * @brief Obtiene horarios desde `/api/schedules` o usa `FALLBACK_SCHEDULES` si no hay datos.
 * @param {Object} session Sesión activa del usuario.
 */
async function loadSchedule(session) {
  const fallbackRows = FALLBACK_SCHEDULES[session.level] || FALLBACK_SCHEDULES[1];

  try {
    const apiSchedules = await apiRequest("/api/schedules");
    if (Array.isArray(apiSchedules) && apiSchedules.length > 0) {
      const filtered =
        session.level === 2
          ? apiSchedules.filter((s) => Number(s.user_id) === Number(session.id))
          : apiSchedules;

      const grouped = groupSchedulesBySlot(filtered.length > 0 ? filtered : apiSchedules);
      if (grouped.length > 0) {
        renderScheduleRows(grouped);
        return;
      }
    }
    renderScheduleRows(fallbackRows);
  } catch (err) {
    console.warn("Usando horario de respaldo por error en API:", err.message);
    renderScheduleRows(fallbackRows);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  initTheme();

  const currentSession = requireAuth();
  if (!currentSession) return;

  renderUserTopbar(currentSession);
  loadSchedule(currentSession);
});