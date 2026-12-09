import { renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { json, routeFetch } from "../test/fakeFetch";
import { ApiError, VIEW_AS_HEADER, VIEW_AS_KEY, apiGet, apiPost, detailOf, withQuery } from "./client";
import { useApi } from "./useApi";

describe("view-as header", () => {
  it("is sent on every GET and POST while localStorage has uc09.viewAs", async () => {
    localStorage.setItem(VIEW_AS_KEY, "W1010");
    const f = routeFetch({ "/api/overview": { ok: true }, "POST /api/findings/run-sla": { evaluated: 0, breached: 0, created: 0, messages: [] } });
    await apiGet("/api/overview");
    await apiPost("/api/findings/run-sla", {});
    expect(f.calls).toHaveLength(2);
    for (const c of f.calls) expect(c.headers.get(VIEW_AS_HEADER)).toBe("W1010");
    expect(VIEW_AS_HEADER).toBe("X-UC09-View-As");
  });

  it("is also sent by the useApi hook", async () => {
    localStorage.setItem(VIEW_AS_KEY, "W1020");
    const f = routeFetch({ "/api/org/tree": { root: null } });
    const { result } = renderHook(() => useApi<{ root: null }>("/api/org/tree"));
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.data).toEqual({ root: null });
    expect(f.calls[0].headers.get("X-UC09-View-As")).toBe("W1020");
  });

  it("is not sent without a choice, and requests carry credentials", async () => {
    const f = routeFetch({ "/api/me": { email: "x" } });
    await apiGet("/api/me");
    expect(f.calls[0].headers.get(VIEW_AS_HEADER)).toBeNull();
    expect(f.calls[0].credentials).toBe("include");
  });
});

describe("errors", () => {
  it("apiPost rejects with the server's detail and status", async () => {
    routeFetch({ "POST /api/findings/E-1/disposition": json({ detail: "Exit View as to act" }, 403) });
    const err = await apiPost("/api/findings/E-1/disposition", { action: "APPROVE" }).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).status).toBe(403);
    expect((err as ApiError).detail).toBe("Exit View as to act");
  });

  it("useApi exposes the error instead of throwing", async () => {
    routeFetch({ "/api/reports/R-9": json({ detail: "not found" }, 404) });
    const { result } = renderHook(() => useApi("/api/reports/R-9"));
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.error?.status).toBe(404);
    expect(result.current.data).toBeNull();
  });

  it("reads FastAPI validation lists and falls back to the status", () => {
    expect(detailOf({ detail: [{ msg: "reason too short" }, { msg: "amount too big" }] }, 422)).toBe("reason too short; amount too big");
    expect(detailOf(null, 503, "Service Unavailable")).toBe("Request failed (503 Service Unavailable)");
    expect(detailOf(null, 0)).toMatch(/could not be reached/);
  });
});

describe("withQuery", () => {
  it("leaves empty params out", () => {
    expect(withQuery("/api/reports", { q: "", status: "Approved", employee_id: null })).toBe("/api/reports?status=Approved");
    expect(withQuery("/api/findings", { status: "", risk: "" })).toBe("/api/findings");
  });
});
