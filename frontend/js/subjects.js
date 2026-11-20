/**
 * @file subjects.js
 * @brief Renderizado del historial de materias agrupadas por semestre para `subjects.html`.
 */

const HISTORICAL_SUBJECTS = [
  {
    semestre: "Primer Semestre (2023-A)",
    materias: [
      { nombre: "Cálculo Diferencial e Integral", creditos: 5, calificacion: 92, estado: "Aprobada" },
      { nombre: "Fundamentos de Programación (C)", creditos: 6, calificacion: 95, estado: "Aprobada" },
      { nombre: "Química Básica", creditos: 4, calificacion: 88, estado: "Aprobada" },
      { nombre: "Álgebra Lineal", creditos: 5, calificacion: 90, estado: "Aprobada" },
    ],
  },
  {
    semestre: "Segundo Semestre (2023-B)",
    materias: [
      { nombre: "Programación Orientada a Objetos", creditos: 6, calificacion: 91, estado: "Aprobada" },
      { nombre: "Física General", creditos: 5, calificacion: 85, estado: "Aprobada" },
      { nombre: "Matemáticas Discretas", creditos: 5, calificacion: 89, estado: "Aprobada" },
      { nombre: "Electricidad y Magnetismo", creditos: 5, calificacion: 87, estado: "Aprobada" },
    ],
  },
  {
    semestre: "Quinto Semestre (2025-B)",
    materias: [
      { nombre: "Estructuras de Datos y Algoritmos", creditos: 6, calificacion: 94, estado: "Aprobada" },
      { nombre: "Sistemas Digitales", creditos: 5, calificacion: 90, estado: "Aprobada" },
      { nombre: "Señales y Sistemas", creditos: 5, calificacion: 86, estado: "Aprobada" },
      { nombre: "Electrónica Analógica", creditos: 6, calificacion: 88, estado: "Aprobada" },
    ],
  },
  {
    semestre: "Sexto Semestre (2026-B - Actual)",
    materias: [
      { nombre: "Sistemas Embebidos", creditos: 6, calificacion: "-", estado: "Cursando" },
      { nombre: "Arquitectura de Computadoras", creditos: 5, calificacion: "-", estado: "Cursando" },
      { nombre: "Redes de Computadoras", creditos: 5, calificacion: "-", estado: "Cursando" },
      { nombre: "Sistemas Operativos y Kernel", creditos: 6, calificacion: "-", estado: "Cursando" },
    ],
  },
];

/**
 * @brief Renderiza las tarjetas semestrales de asignaturas en `#semesters-wrapper`.
 * @param {Array<Object>} semesters Lista de bloques semestrales con `semestre` y `materias`.
 */
function renderSubjects(semesters) {
  const wrapper = document.getElementById("semesters-wrapper");
  if (!wrapper) return;

  wrapper.innerHTML = "";

  semesters.forEach((block) => {
    const card = document.createElement("div");
    card.className = "semester-card";

    const rowsHTML = block.materias
      .map((sub) => {
        const isAprobada = sub.estado === "Aprobada";
        const badgeClass = isAprobada ? "status-pass" : "status-current";

        return `
          <tr>
            <td><strong>${sub.nombre}</strong></td>
            <td style="text-align: center;">${sub.creditos}</td>
            <td style="text-align: center;"><strong>${sub.calificacion}</strong></td>
            <td style="text-align: right;"><span class="badge-status ${badgeClass}">${sub.estado}</span></td>
          </tr>
        `;
      })
      .join("");

    card.innerHTML = `
      <div class="semester-header">
        <h2 style="font-size: 1.1rem; color: var(--text-main);">${block.semestre}</h2>
      </div>
      <table>
        <thead>
          <tr>
            <th>Asignatura</th>
            <th style="text-align: center;">Créditos</th>
            <th style="text-align: center;">Calificación</th>
            <th style="text-align: right;">Estatus</th>
          </tr>
        </thead>
        <tbody>
          ${rowsHTML}
        </tbody>
      </table>
    `;

    wrapper.appendChild(card);
  });
}

document.addEventListener("DOMContentLoaded", () => {
  initTheme();

  const currentSession = requireAuth();
  if (!currentSession) return;

  renderUserTopbar(currentSession);
  renderSubjects(HISTORICAL_SUBJECTS);
});