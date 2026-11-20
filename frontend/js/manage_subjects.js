/**
 * @file manage_subjects.js
 * @brief Alta y consulta del catálogo de materias para `manage_subjects.html` (niveles 3-4).
 */

/**
 * @brief Carga el catálogo de materias desde `GET /api/subjects` y renderiza la tabla.
 */
async function loadSubjectsTable() {
  const tbody = document.getElementById("subjects-table-body");
  if (!tbody) return;

  try {
    const subjects = await apiRequest("/api/subjects");
    tbody.innerHTML = "";

    if (!Array.isArray(subjects) || subjects.length === 0) {
      tbody.innerHTML =
        '<tr><td colspan="4" style="text-align: center; color: var(--text-muted); padding: 20px;">No hay materias registradas en el catálogo.</td></tr>';
      return;
    }

    subjects.forEach((sub) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><code>${sub.code}</code></td>
        <td><strong>${sub.name}</strong></td>
        <td>${sub.credits}</td>
        <td>Semestre ${sub.semester}</td>
      `;
      tbody.appendChild(tr);
    });
  } catch (err) {
    console.error("Error de conexión:", err);
    tbody.innerHTML =
      '<tr><td colspan="4" style="color: #ef4444; text-align: center;">Error conectando con FastAPI.</td></tr>';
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

  const form = document.getElementById("subject-form");
  const codeInp = document.getElementById("f-code");
  const nameInp = document.getElementById("f-name");
  const creditsInp = document.getElementById("f-credits");
  const semesterSel = document.getElementById("f-semester");
  const formError = document.getElementById("form-error");

  if (form) {
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (formError) formError.textContent = "";

      const payload = {
        code: (codeInp?.value || "").trim().toUpperCase(),
        name: (nameInp?.value || "").trim(),
        credits: parseInt(creditsInp?.value || "6", 10),
        semester_level: parseInt(semesterSel?.value || "1", 10),
      };

      try {
        await apiRequest("/api/subjects", {
          method: "POST",
          body: JSON.stringify(payload),
        });

        form.reset();
        if (creditsInp) creditsInp.value = "6";
        await loadSubjectsTable();
      } catch (err) {
        if (formError) formError.textContent = err.message;
      }
    });
  }

  loadSubjectsTable();
});