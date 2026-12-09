import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import ents from "../../test/fixtures/admin-entitlements.json";
import jobs from "../../test/fixtures/admin-jobs.json";
import roles from "../../test/fixtures/admin-roles.json";
import meAdmin from "../../test/fixtures/me-admin.json";
import personas from "../../test/fixtures/personas.json";
import { json, routeFetch, type Handler } from "../../test/fakeFetch";
import { renderApp } from "../../test/render";

function setup(extra: Record<string, Handler> = {}) {
  const f = routeFetch({ "/api/me": meAdmin, "/api/personas": personas, "/api/admin/roles": roles, "/api/admin/entitlements": ents, "/api/admin/jobs": jobs, ...extra });
  renderApp("/admin");
  return { f, user: userEvent.setup() };
}

describe("Admin", () => {
  it("grants an app role with a reason (the role list comes from the server)", async () => {
    const { f, user } = setup({ "POST /api/admin/roles": { ok: true } });
    const form = await screen.findByTestId("grant-role-form");
    expect(within(within(form).getByLabelText("Role")).getAllByRole("option").map((o) => o.textContent)).toEqual(["admin", "appzen_reviewer", "viewer"]);
    await user.type(within(form).getByLabelText("Email"), "not-an-email");
    await user.click(within(form).getByRole("button", { name: "Grant" }));
    expect(await screen.findByTestId("role-error")).toHaveTextContent("Enter a valid email address.");
    await user.clear(within(form).getByLabelText("Email"));
    await user.type(within(form).getByLabelText("Email"), "new.reviewer@example.com");
    await user.selectOptions(within(form).getByLabelText("Role"), "appzen_reviewer");
    await user.type(within(form).getByLabelText("Reason"), "Joins the AP audit team");
    await user.click(within(form).getByRole("button", { name: "Grant" }));
    await waitFor(() => expect(f.callsTo("POST", "/api/admin/roles")).toHaveLength(1));
    expect(f.callsTo("POST", "/api/admin/roles")[0].body).toEqual({ email: "new.reviewer@example.com", role: "appzen_reviewer", reason: "Joins the AP audit team" });
  });

  it("shows the server's last-admin guard (409) when revoking the only admin", async () => {
    const { user } = setup({ "POST /api/admin/roles/revoke": json({ detail: "Cannot revoke the last admin" }, 409) });
    const section = await screen.findByTestId("roles-section");
    await user.click((await within(section).findAllByRole("button", { name: "Revoke" }))[0]);
    const dialog = await screen.findByTestId("revoke-dialog");
    await user.type(within(dialog).getByLabelText("Reason (required)"), "Leaving the team");
    await user.click(within(dialog).getByRole("button", { name: "Revoke" }));
    expect(await within(dialog).findByTestId("revoke-error")).toHaveTextContent("Cannot revoke the last admin");
  });

  it("lists UC entitlements (granted as you) and starts the medallion rebuild with a run link", async () => {
    const { user } = setup({ "POST /api/admin/rebuild": { run_id: 9002, url: "https://example.cloud.databricks.com/jobs/123/runs/9002" } });
    const ent = await screen.findByTestId("entitlements-section");
    expect(ent).toHaveTextContent("run as you against Unity Catalog (on-behalf-of-user); UC checks that you may change it");
    expect(await within(ent).findByText("auditor@example.com")).toBeInTheDocument();
    const jobsCard = screen.getByTestId("jobs-section");
    await user.click(within(jobsCard).getByTestId("rebuild"));
    const link = await within(jobsCard).findByRole("link", { name: /Open the run/ });
    expect(link).toHaveAttribute("href", "https://example.cloud.databricks.com/jobs/123/runs/9002");
    expect(link).toHaveAttribute("target", "_blank");
  });
});
