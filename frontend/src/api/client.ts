// The one fetch path for the app: every request carries the browser session cookies and, while an admin is viewing
// as an employee, the `X-UC09-View-As` header (read from localStorage on EVERY call, so a switch applies at once).
export const VIEW_AS_KEY = "uc09.viewAs";
export const VIEW_AS_HEADER = "X-UC09-View-As";

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;
  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export function readViewAs(): string | null {
  try {
    const v = localStorage.getItem(VIEW_AS_KEY);
    return v && v.trim() ? v.trim() : null;
  } catch {
    return null;
  }
}

export function writeViewAs(workerId: string | null): void {
  try {
    if (workerId) localStorage.setItem(VIEW_AS_KEY, workerId);
    else localStorage.removeItem(VIEW_AS_KEY);
  } catch {
    /* private mode: the header simply is not sent */
  }
}

export function requestHeaders(extra: Record<string, string> = {}): Record<string, string> {
  const h: Record<string, string> = { Accept: "application/json", ...extra };
  const viewAs = readViewAs();
  if (viewAs) h[VIEW_AS_HEADER] = viewAs;
  return h;
}

/** FastAPI error bodies: {"detail": "text"} or, for 422 validation errors, {"detail": [{"msg": ...}, ...]}. */
export function detailOf(body: unknown, status: number, statusText = ""): string {
  if (body && typeof body === "object" && "detail" in body) {
    const d = (body as { detail: unknown }).detail;
    if (typeof d === "string" && d.trim()) return d;
    if (Array.isArray(d)) {
      const msgs = d.map((x) => (x && typeof x === "object" && "msg" in x ? String((x as { msg: unknown }).msg) : String(x))).filter(Boolean);
      if (msgs.length) return msgs.join("; ");
    }
  }
  if (typeof body === "string" && body.trim() && body.length < 300) return body.trim();
  if (status === 0) return "The server could not be reached. Check your connection and try again.";
  return `Request failed (${status}${statusText ? ` ${statusText}` : ""})`;
}

async function readBody(res: Response): Promise<unknown> {
  const text = await res.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

async function send<T>(method: "GET" | "POST", path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      method,
      credentials: "include",
      headers: requestHeaders(body !== undefined ? { "Content-Type": "application/json" } : {}),
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal,
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ApiError(0, detailOf(null, 0));
  }
  const parsed = await readBody(res);
  if (!res.ok) throw new ApiError(res.status, detailOf(parsed, res.status, res.statusText));
  return parsed as T;
}

export function apiGet<T>(path: string, signal?: AbortSignal): Promise<T> {
  return send<T>("GET", path, undefined, signal);
}

/** POST JSON; a 4xx/5xx rejects with an ApiError whose `detail` is the server's human message. */
export function apiPost<T>(path: string, body: unknown = {}): Promise<T> {
  return send<T>("POST", path, body);
}

export function errorText(e: unknown): string {
  if (e instanceof ApiError) return e.detail;
  if (e instanceof Error) return e.message;
  return String(e);
}

/** "/api/reports" + {q: "x", status: ""} → "/api/reports?q=x" (empty values are left out). */
export function withQuery(path: string, params: Record<string, string | null | undefined>): string {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== null && v !== undefined && String(v).trim() !== "") qs.set(k, String(v).trim());
  const s = qs.toString();
  return s ? `${path}?${s}` : path;
}
