// Small fetch wrapper for the FastAPI backend.
// The Vite dev server proxies /api to http://localhost:8000.

const API_BASE = "/api/v1";
const STORAGE_KEY = "hr-workflow-auth";

export class ApiError extends Error {
  constructor(message, { status = 0, detail = null, payload = null } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
    this.payload = payload;
  }
}

let unauthorizedHandler = null;

export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = handler;
}

export function getStoredSession() {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function storeSession(session) {
  if (session) {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
  } else {
    window.localStorage.removeItem(STORAGE_KEY);
  }
}

export function getToken() {
  return getStoredSession()?.access_token ?? null;
}

function buildUrl(path, params) {
  const url = `${API_BASE}${path}`;
  if (!params) return url;
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      search.set(key, String(value));
    }
  });
  const query = search.toString();
  return query ? `${url}?${query}` : url;
}

export async function request(path, options = {}) {
  const {
    method = "GET",
    body,
    formData,
    params,
    auth = true,
    signal,
    headers: extraHeaders,
  } = options;

  const headers = { Accept: "application/json", ...extraHeaders };
  if (formData === undefined && body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  const token = auth ? getToken() : null;
  if (token) headers.Authorization = `Bearer ${token}`;

  const payloadBody =
    formData !== undefined
      ? formData
      : body === undefined
        ? undefined
        : JSON.stringify(body);

  let response;
  try {
    response = await fetch(buildUrl(path, params), {
      method,
      headers,
      signal,
      body: payloadBody,
    });
  } catch (error) {
    if (error?.name === "AbortError") throw error;
    throw new ApiError("Cannot reach the API. Is the backend running?", {
      status: 0,
    });
  }

  if (response.status === 401 && auth) {
    unauthorizedHandler?.();
  }

  const text = await response.text();
  let payload = null;
  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      payload = text;
    }
  }

  if (!response.ok) {
    let detail = "Request failed";
    if (payload && typeof payload === "object" && "detail" in payload) {
      detail =
        typeof payload.detail === "string"
          ? payload.detail
          : JSON.stringify(payload.detail);
    } else if (typeof payload === "string" && payload) {
      detail = payload;
    }
    throw new ApiError(detail, {
      status: response.status,
      detail,
      payload,
    });
  }

  return payload;
}
