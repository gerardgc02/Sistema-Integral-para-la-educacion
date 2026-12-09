/**
 * @file config.js
 * @brief Configuración global del frontend para el Sistema Escolar RBAC.
 */

/** @brief URL base del servidor FastAPI. */
const isLocalStaticFrontend =
  ["localhost", "127.0.0.1"].includes(window.location.hostname) &&
  window.location.port === "5500";
const API_BASE_URL = isLocalStaticFrontend
  ? "http://127.0.0.1:8000/api"
  : "/api";

/** @brief Clave de almacenamiento local para persistir el tema claro/oscuro. */
const THEME_STORAGE_KEY = "rbac_theme";