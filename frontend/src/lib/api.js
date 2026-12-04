import axios from "axios";

export const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
export const API = `${BACKEND_URL}/api`;

// Read a cookie value by name. Returns "" if the cookie isn't set.
// Used to pull the readable `admin_csrf` double-submit token.
function readCookie(name) {
  if (typeof document === "undefined") return "";
  const row = document.cookie.split("; ").find((r) => r.startsWith(name + "="));
  return row ? decodeURIComponent(row.slice(name.length + 1)) : "";
}

// Axios instance that sends the httpOnly `admin_session` cookie on
// every call (withCredentials) and attaches the `X-CSRF-Token` header
// on mutating methods so the backend's double-submit check passes.
export const api = axios.create({ baseURL: API, withCredentials: true });

api.interceptors.request.use((config) => {
  const method = (config.method || "get").toLowerCase();
  if (["post", "put", "patch", "delete"].includes(method)) {
    const csrf = readCookie("admin_csrf") || (typeof sessionStorage !== "undefined" ? sessionStorage.getItem("admin_csrf") : "");
    if (csrf) config.headers["X-CSRF-Token"] = csrf;
  }
  // Transitional fallback: any browser that still has a legacy localStorage
  // token (from before this migration) keeps working until the next login.
  // Remove this block once we're confident no stale sessions remain.
  const legacy = typeof localStorage !== "undefined" ? localStorage.getItem("admin_token") : null;
  if (legacy && !config.headers.Authorization) {
    config.headers.Authorization = `Bearer ${legacy}`;
  }
  return config;
});

// Share one request (cached 60s) for public lookups many home components ask for at once.
const SHARED_GETS = ["/site-config", "/tours", "/taxi-services", "/rentals", "/gallery", "/home-slides", "/reviews", "/packages", "/promo/status", "/cruise-ships"];
const _getCache = new Map();
const _rawGet = api.get.bind(api);
api.get = (url, config) => {
  if (config || !SHARED_GETS.includes(url) || window.location.pathname.startsWith("/admin")) return _rawGet(url, config);
  const hit = _getCache.get(url);
  if (hit && Date.now() - hit.t < 60000) return hit.p;
  const p = _rawGet(url).catch((e) => { _getCache.delete(url); throw e; });
  _getCache.set(url, { t: Date.now(), p });
  return p;
};
["post", "put", "patch", "delete"].forEach((m) => {
  const raw = api[m].bind(api);
  api[m] = (...args) => { _getCache.clear(); return raw(...args); };
});

// FastAPI 422s return `detail` as an array of objects; flatten to a string so
// `toast.error(detail)` / `{detail}` never crashes React (error #31).
const detailToString = (d) => {
  if (Array.isArray(d)) return d.map((x) => (x && x.msg) || JSON.stringify(x)).join("; ");
  if (d && typeof d === "object") return d.msg || d.message || JSON.stringify(d);
  return d;
};

api.interceptors.response.use(
  (res) => res,
  (error) => {
    const data = error?.response?.data;
    if (data && typeof data === "object" && data.detail !== undefined && typeof data.detail !== "string") {
      data.detail_raw = data.detail;
      data.detail = String(detailToString(data.detail));
    }
    if (data?.detail === "CSRF validation failed") {
      data.detail = "Your admin session expired — please sign out and sign in again.";
    }
    return Promise.reject(error);
  },
);

// Pages use these helpers instead of poking at storage directly, so the
// guard + logout contract stays in one place.
export function isAdminAuthed() {
  if (typeof window === "undefined") return false;
  return !!(
    sessionStorage.getItem("admin_email") ||
    localStorage.getItem("admin_token") // legacy sessions still count
  );
}

export function clearAdminAuth() {
  if (typeof window === "undefined") return;
  sessionStorage.removeItem("admin_email");
  sessionStorage.removeItem("admin_csrf");
  localStorage.removeItem("admin_token");
  localStorage.removeItem("admin_email");
}

export async function adminLogout() {
  try {
    await api.post("/auth/admin-logout");
  } catch (_) {
    /* best effort — cookies are cleared below regardless */
  }
  clearAdminAuth();
}

export const money = (n) =>
  new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(n || 0);

export const STATUS_STEPS = [
  { key: "confirmed", label: "Confirmed" },
  { key: "driver_assigned", label: "Driver Assigned" },
  { key: "en_route", label: "En Route" },
  { key: "arrived", label: "Arrived" },
  { key: "completed", label: "Completed" },
];

export const STATUS_INDEX = (s) => STATUS_STEPS.findIndex((x) => x.key === s);
