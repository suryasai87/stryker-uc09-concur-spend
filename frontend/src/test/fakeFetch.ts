import { vi } from "vitest";

export interface FakeRequest { method: string; path: string; query: URLSearchParams; headers: Headers; body: unknown; credentials?: RequestCredentials }
export type Reply = object | string | number | boolean | null;
export type Handler = Reply | ((req: FakeRequest) => Reply | Promise<Reply>);

/** A JSON Response (status defaults to 200). */
export function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

/**
 * Replace global fetch with a tiny router: keys are "GET /api/me" / "POST /api/findings/E-1/disposition" (method
 * defaults to GET; the query string is ignored for matching and handed to the handler). A handler is either the JSON
 * body to return or a function of the request. Unmatched requests get a 404 {"detail"}. Every call is recorded.
 */
export function routeFetch(routes: Record<string, Handler>) {
  const calls: FakeRequest[] = [];
  const table = new Map<string, Handler>();
  for (const [k, v] of Object.entries(routes)) {
    const [m, p] = k.includes(" ") ? k.split(" ", 2) : ["GET", k];
    table.set(`${m.toUpperCase()} ${p}`, v);
  }
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(typeof input === "string" ? input : input instanceof URL ? input.href : input.url, "http://localhost");
    const method = (init?.method ?? "GET").toUpperCase();
    const headers = new Headers(init?.headers);
    let body: unknown = undefined;
    if (typeof init?.body === "string") { try { body = JSON.parse(init.body); } catch { body = init.body; } }
    const req: FakeRequest = { method, path: url.pathname, query: url.searchParams, headers, body, credentials: init?.credentials };
    calls.push(req);
    const h = table.get(`${method} ${url.pathname}`);
    if (h === undefined) return json({ detail: `no fake route for ${method} ${url.pathname}` }, 404);
    const out = typeof h === "function" ? await (h as (r: FakeRequest) => Reply | Promise<Reply>)(req) : h;
    return out instanceof Response ? out : json(out);
  });
  vi.stubGlobal("fetch", fn);
  return {
    fn,
    calls,
    callsTo: (method: string, path: string) => calls.filter((c) => c.method === method.toUpperCase() && c.path === path),
  };
}
