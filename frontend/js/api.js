/**
 * @file api.js
 * @brief Cliente HTTP centralizado para consumir la API REST de FastAPI.
 */

/**
 * @brief Construye una cadena legible a partir de errores de validación (422) si existen.
 * @param {Array<Object>} [fields=[]] Arreglo de errores de campo devuelto por el backend.
 * @return {string} Resumen de campos con error o cadena vacía.
 */
function formatValidationFields(fields = []) {
  if (!Array.isArray(fields) || fields.length === 0) return "";
  return fields
    .map((item) => `${item.field}: ${item.msg}`)
    .join(" | ");
}

/**
 * @brief Ejecuta una petición JSON contra el backend y normaliza errores HTTP.
 * @param {string} endpoint Ruta relativa (por ejemplo, `"/api/users"` o `"/api/login"`).
 * @param {RequestInit} [options={}] Opciones de `fetch` (`method`, `body`, `headers`, etc.).
 * @return {Promise<any>} Cuerpo JSON parseado de la respuesta.
 * @throws {Error} Error con el mensaje de la API y propiedades `status`, `code` y `payload`.
 */
 async function apiRequest(endpoint, options = {}) {
  if (!endpoint || endpoint === "/") {
    throw new Error("Endpoint API no especificado o inválido.");
  }

  if (!endpoint.startsWith("/")) {
    endpoint = `/${endpoint}`;
  }

  const headers = {
    "Content-Type": "application/json",
    ...(options.headers || {}),
  };

  if (options.body instanceof FormData) {
    delete headers["Content-Type"];
  }

  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    ...options,
    headers,
  });

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    const baseMessage =
      data?.error?.message ||
      data?.detail ||
      `Error HTTP ${response.status} al consultar ${endpoint}`;

    const fieldsSummary = formatValidationFields(data?.error?.fields);
    const fullMessage = fieldsSummary
      ? `${baseMessage} (${fieldsSummary})`
      : baseMessage;

    const err = new Error(fullMessage);
    err.status = response.status;
    err.code = data?.error?.code || `HTTP_${response.status}`;
    err.payload = data;
    throw err;
  }

  return data;
}