import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import meAdminViewing from "../test/fixtures/me-admin-viewing.json";
import meAdmin from "../test/fixtures/me-admin.json";
import meViewer from "../test/fixtures/me-viewer.json";
import overview from "../test/fixtures/overview.json";
import personas from "../test/fixtures/personas.json";
import resources from "../test/fixtures/platform-resources.json";
import { routeFetch, type FakeRequest } from "../test/fakeFetch";
import { renderApp } from "../test/render";
import { NAV, SIDEBAR_KEY } from "./nav";

const viewing = (r: FakeRequest) => (r.headers.get("X-UC09-View-As") ? meAdminViewing : meAdmin);

function adminRoutes(extra: Record<string, unknown> = {}) {
  return routeFetch({ "/api/me": viewing, "/api/personas": personas, "/api/platform/resources": resources, "/api/overview": overview, ...extra });
}

describe("app shell", () => {
  it("lists every page in the sidebar with How It Works first (and it is the default route)", async () => {
    adminRoutes();
    renderApp("/");
    const nav = await screen.findByTestId("sidebar");
    const links = within(nav).getAllByRole("link");
    expect(links.map((l) => l.textContent?.trim())).toEqual(NAV.map((n) => n.label));
    expect(links.map((l) => l.textContent?.trim())).toEqual([
      "How It Works", "Spend Overview", "Org Drill-down", "Report Explorer", "AppZen Audit Queue", "Outbox", "Governance", "Data Model", "Admin"]);
    expect(links[0]).toHaveAttribute("href", "/");
    expect(links[0]).toHaveAttribute("aria-current", "page");
    expect(await screen.findByRole("heading", { level: 1, name: "How It Works" })).toBeInTheDocument();
    expect(screen.getByText("Concur Spend · Stryker")).toBeInTheDocument();
  });

  it("persists the sidebar collapse in localStorage across reloads", async () => {
    adminRoutes();
    const first = renderApp("/");
    const btn = await screen.findByTestId("sidebar-collapse");
    expect(screen.getByTestId("sidebar")).toHaveAttribute("data-collapsed", "false");
    fireEvent.click(btn);
    expect(screen.getByTestId("sidebar")).toHaveAttribute("data-collapsed", "true");
    expect(localStorage.getItem(SIDEBAR_KEY)).toBe("true");
    first.unmount();
    adminRoutes();
    renderApp("/");
    expect(await screen.findByTestId("sidebar")).toHaveAttribute("data-collapsed", "true");
    fireEvent.click(screen.getByTestId("sidebar-collapse"));
    expect(localStorage.getItem(SIDEBAR_KEY)).toBe("false");
  });

  it("toggles the theme on <html> (dark by default) and remembers it", async () => {
    adminRoutes();
    renderApp("/");
    const toggle = await screen.findByTestId("theme-toggle");
    expect(document.documentElement).toHaveClass("dark");
    fireEvent.click(toggle);
    expect(document.documentElement).toHaveClass("light");
    expect(document.documentElement).not.toHaveClass("dark");
    expect(localStorage.getItem("uc09.theme")).toBe("light");
  });

  it("shows the identity chip with the viewer's email and app roles", async () => {
    adminRoutes();
    renderApp("/");
    const chip = await screen.findByTestId("identity-chip");
    expect(chip).toHaveTextContent("deployer@example.com");
    expect(chip).toHaveTextContent("admin");
    expect(chip).toHaveTextContent("appzen reviewer");
  });

  it("admins can view as an employee: the choice persists, every fetch carries the header, a banner explains it, Exit clears it", async () => {
    const f = adminRoutes();
    renderApp("/overview");
    const user = userEvent.setup();
    await screen.findByTestId("kpis");
    const select = await screen.findByRole("combobox", { name: "View as employee" });
    expect(select).toHaveAttribute("name", "view_as");
    await waitFor(() => expect(within(select).getAllByRole("option")).toHaveLength(5));
    expect(within(select).getByRole("option", { name: /D\*\*\* P\*\*\* · Divisional President · L2 · President · 13 reportees \(you\)/ })).toBeInTheDocument();
    expect(f.callsTo("GET", "/api/overview")[0].headers.get("X-UC09-View-As")).toBeNull();

    await user.selectOptions(select, "W1010");
    expect(localStorage.getItem("uc09.viewAs")).toBe("W1010");
    const banner = await screen.findByTestId("view-as-banner");
    expect(banner).toHaveTextContent("Viewing as M*** R*** (VP Sales East)");
    expect(banner).toHaveTextContent("read-only, PII always masked; the same org-hierarchy rule as the UC row filter is applied server-side");
    await waitFor(() => expect(f.callsTo("GET", "/api/overview").length).toBeGreaterThanOrEqual(2));
    const after = f.calls.slice(f.calls.findIndex((c) => c.headers.get("X-UC09-View-As") === "W1010"));
    expect(after.length).toBeGreaterThan(0);
    expect(after.every((c) => c.headers.get("X-UC09-View-As") === "W1010")).toBe(true);
    expect(after.some((c) => c.path === "/api/overview")).toBe(true);
    expect(after.some((c) => c.path === "/api/me")).toBe(true);

    fireEvent.click(screen.getByTestId("exit-view-as"));
    expect(localStorage.getItem("uc09.viewAs")).toBeNull();
    await waitFor(() => expect(screen.queryByTestId("view-as-banner")).not.toBeInTheDocument());
  });

  it("non-admins get no view-as switcher and see an access notice on Admin", async () => {
    routeFetch({ "/api/me": meViewer, "/api/platform/resources": resources });
    renderApp("/admin");
    expect(await screen.findByTestId("admin-denied")).toHaveTextContent("Admins only");
    expect(screen.queryByRole("combobox", { name: "View as employee" })).not.toBeInTheDocument();
    await waitFor(() => expect(within(screen.getByTestId("sidebar")).getByLabelText("admins only")).toBeInTheDocument());
  });

  it("an unknown route renders the not-found page inside the shell", async () => {
    adminRoutes();
    renderApp("/nowhere");
    expect(await screen.findByText("Page not found")).toBeInTheDocument();
    expect(screen.getByTestId("navbar")).toBeInTheDocument();
  });

  it("a page that crashes is contained by its error boundary; the shell keeps working", async () => {
    adminRoutes({ "/api/overview": { meta: overview.meta, kpis: null } });
    renderApp("/overview");
    expect(await screen.findByTestId("error-boundary")).toHaveTextContent("This page hit an unexpected error");
    expect(screen.getByTestId("sidebar")).toBeInTheDocument();
    fireEvent.click(within(screen.getByTestId("sidebar")).getByRole("link", { name: "Outbox" }));
    await waitFor(() => expect(screen.queryByTestId("error-boundary")).not.toBeInTheDocument());
  });
});
