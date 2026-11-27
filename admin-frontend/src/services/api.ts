const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function token() {
  return globalThis.sessionStorage.getItem("token");
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  if (!(options.body instanceof FormData) && !headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  const auth = token();
  if (auth) {
    headers.set("Authorization", `Bearer ${auth}`);
  }
  const response = await fetch(`${API_URL}${path}`, { ...options, headers });
  if (response.status === 403 && !path.startsWith("/api/auth/login")) {
    globalThis.window.dispatchEvent(new CustomEvent("clinic-access-denied"));
  }
  if (response.status === 401 && !path.startsWith("/api/auth/login")) {
    globalThis.sessionStorage.removeItem("token");
    if (globalThis.window.location.pathname !== "/login") {
      globalThis.window.location.assign("/login");
    }
  }
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = await response.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      detail = await response.text();
    }
    throw new ApiError(response.status, detail || "Request failed");
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return response.json() as Promise<T>;
}

export async function downloadFile(path: string, fileName: string) {
  const headers = new Headers();
  const auth = token();
  if (auth) headers.set("Authorization", `Bearer ${auth}`);
  const response = await fetch(`${API_URL}${path}`, { headers, cache: "no-store" });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      detail = (await response.json()).detail ?? detail;
    } catch {
      // Keep the status text.
    }
    throw new ApiError(response.status, detail);
  }
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  link.click();
  URL.revokeObjectURL(url);
}

export function friendlyError(err: unknown, fallback: string) {
  if (!(err instanceof ApiError)) {
    return fallback;
  }
  const raw = err.message.trim();
  if (!raw || raw === "Internal Server Error" || raw === "Unprocessable Entity") {
    return fallback;
  }
  try {
    const parsed = JSON.parse(raw) as unknown;
    if (Array.isArray(parsed)) {
      const messages = parsed
        .map((item) => {
          if (!item || typeof item !== "object" || !("msg" in item)) return "";
          const msg = (item as { msg: unknown }).msg;
          return typeof msg === "string" ? msg.replace(/^Value error,\s*/i, "") : "";
        })
        .filter(Boolean);
      if (messages.length > 0) return messages.join(" ");
    }
  } catch {
    // The API already returned a sentence.
  }
  if (raw.startsWith("{") || raw.startsWith("[")) {
    return fallback;
  }
  return raw;
}

export type ErrorDetail = { code?: string; message: string; [key: string]: unknown };

/** Structured `{code, message}` details from the API, or the plain sentence as the message. */
export function errorDetail(err: unknown, fallback: string): ErrorDetail {
  if (err instanceof ApiError && err.message.trim().startsWith("{")) {
    try {
      const parsed = JSON.parse(err.message) as ErrorDetail;
      if (typeof parsed.message === "string") return parsed;
    } catch {
      // Not structured; fall through.
    }
  }
  return { message: friendlyError(err, fallback) };
}

export function mediaUrl(preview: string | null) {
  if (!preview) return null;
  if (preview.startsWith("http")) return preview;
  return `${API_URL}${preview}`;
}
