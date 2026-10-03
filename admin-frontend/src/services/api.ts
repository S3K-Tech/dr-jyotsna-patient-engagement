const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function token() {
  return sessionStorage.getItem("token");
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
  if (response.status === 401 && !path.startsWith("/api/auth/login")) {
    sessionStorage.removeItem("token");
    if (window.location.pathname !== "/login") {
      window.location.assign("/login");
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

export function mediaUrl(preview: string | null) {
  if (!preview) return null;
  if (preview.startsWith("http")) return preview;
  return `${API_URL}${preview}`;
}
