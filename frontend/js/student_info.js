/**
 * @file student_info.js
 * @brief Renderizado del expediente académico y de contacto para `student_info.html`.
 */

/**
 * @brief Construye los datos del expediente a partir de la sesión activa.
 * @param {Object} session Sesión autenticada en `sessionStorage`.
 * @return {Object} Campos del perfil académico y de contacto.
 */
function buildStudentProfile(session) {
  const paddedId = String(session.id || 1).padStart(4, "0");
  const normalizedUser = String(session.user || "alumno")
    .trim()
    .toLowerCase()
    .replace(/\s+/g, ".");

  return {
    fullName: session.fullName || "Alumno",
    username: session.user || "alumno",
    enrollment: `ALU-2026-${paddedId}`,
    semester: "6° Semestre (2026-B)",
    program: "Ingeniería en Electrónica y Telecomunicaciones",
    gpa: "9.1 / 10.0",
    email: `${normalizedUser}@escuela.edu`,
    advisor: "Dr. Alberto Ríos",
    phone: "+52 (951) 555-0142",
    emergencyContact: "María Pérez (Madre)",
  };
}

/**
 * @brief Pinta los datos del expediente en el DOM.
 * @param {Object} profile Objeto con campos del alumno.
 */
function renderStudentProfile(profile) {
  const nameEl = document.getElementById("profile-name");
  const userEl = document.getElementById("profile-username");
  const enrollmentEl = document.getElementById("info-enrollment");
  const semesterEl = document.getElementById("info-semester");
  const programEl = document.getElementById("info-program");
  const gpaEl = document.getElementById("info-gpa");
  const emailEl = document.getElementById("info-email");
  const advisorEl = document.getElementById("info-advisor");
  const phoneEl = document.getElementById("info-phone");
  const emergencyEl = document.getElementById("info-emergency");

  if (nameEl) nameEl.textContent = profile.fullName;
  if (userEl) userEl.textContent = `Usuario: ${profile.username}`;
  if (enrollmentEl) enrollmentEl.textContent = profile.enrollment;
  if (semesterEl) semesterEl.textContent = profile.semester;
  if (programEl) programEl.textContent = profile.program;
  if (gpaEl) gpaEl.textContent = profile.gpa;
  if (emailEl) emailEl.textContent = profile.email;
  if (advisorEl) advisorEl.textContent = profile.advisor;
  if (phoneEl) phoneEl.textContent = profile.phone;
  if (emergencyEl) emergencyEl.textContent = profile.emergencyContact;
}

document.addEventListener("DOMContentLoaded", () => {
  initTheme();

  const currentSession = requireAuth();
  if (!currentSession) return;

  renderUserTopbar(currentSession);
  const profile = buildStudentProfile(currentSession);
  renderStudentProfile(profile);
});