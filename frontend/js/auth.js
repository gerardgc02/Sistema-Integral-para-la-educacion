/**
 * @file auth.js
 * @brief Módulo de autenticación, sesión y metadatos de roles RBAC.
 */

/** @brief Clave de almacenamiento en `sessionStorage` para la sesión activa. */
const SESSION_KEY = "rbac_active_session";

/** @brief Metadatos visuales y nombres por nivel de rol RBAC. */
const ROLE_META = {
  1: { name: "Alumno",         color: "var(--lvl1)" },
  2: { name: "Maestro",        color: "var(--lvl2)" },
  3: { name: "Control Escolar", color: "var(--lvl3)" },
  4: { name: "Soporte",        color: "var(--lvl4)" },
  5: { name: "Dirección",      color: "#7c3aed" }
};

/**
 * @brief Autentica un usuario contra `/api/login` y guarda su sesión en `sessionStorage`.
 * @param {string} username Nombre de usuario.
 * @param {string} password Contraseña en texto plano.
 * @return {Promise<Object|null>} Objeto de sesión si es válido, o `null` si falla.
 */
async function loginUser(username, password) {
  try {
    const userData = await apiRequest("/api/login", {
      method: "POST",
      body: JSON.stringify({
        username: username.trim(),
        password: password
      })
    });

    const sessionPayload = {
      id: userData.id,
      user: userData.user,
      fullName: userData.fullName,
      level: userData.level,
      roleName: userData.roleName
    };

    sessionStorage.setItem(SESSION_KEY, JSON.stringify(sessionPayload));
    return sessionPayload;
  } catch (error) {
    if (error.status === 401) {
      return null;
    }
    console.error("Error de conexión con el backend:", error);
    alert(
      `No se pudo conectar con el servidor backend (${error.message}). ` +
      `Asegúrate de que FastAPI esté corriendo en ${API_BASE_URL}`
    );
    return null;
  }
}

/**
 * @brief Recupera la sesión activa desde `sessionStorage`.
 * @return {Object|null} Sesión parseada o `null` si no existe.
 */
function getActiveSession() {
  const raw = sessionStorage.getItem(SESSION_KEY);
  return raw ? JSON.parse(raw) : null;
}

/**
 * @brief Exige una sesión activa; si no existe, redirige al portal SPA.
 * @return {Object|null} Sesión activa o `null` tras iniciar redirección.
 */
function requireAuth() {
  const session = getActiveSession();
  if (!session) {
    window.location.href = "portal.html";
    return null;
  }
  return session;
}

/**
 * @brief Limpia la sesión actual y redirige al portal SPA.
 */
function logoutUser() {
  sessionStorage.removeItem(SESSION_KEY);
  window.location.href = "portal.html";
}