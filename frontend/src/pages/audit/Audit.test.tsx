import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import findings from "../../test/fixtures/findings.json";
import meAdminViewing from "../../test/fixtures/me-admin-viewing.json";
import meAdmin from "../../test/fixtures/me-admin.json";
import meViewer from "../../test/fixtures/me-viewer.json";
import personas from "../../test/fixtures/personas.json";
import { json, routeFetch, type Handler } from "../../test/fakeFetch";
import { renderApp } from "../../test/render";

const F1 = findings.findings[0];

function setup(extra: Record<string, Handler> = {}, me: Handler = meAdmin) {
  const f = routeFetch({ "/api/me": me, "/api/personas": personas, "/api/findings": findings, ...extra });
  renderApp("/audit");
  return { f, user: userEvent.setup() };
}

async function openDialog(user: ReturnType<typeof userEvent.setup>, action: "approve" | "flag" | "recover", entry = "E-5001") {
  await screen.findByTestId(`${action}-${entry}`);
  await waitFor(() => expect(screen.getByTestId(`${action}-${entry}`)).toBeEnabled()); // /api/me (the reviewer role) may land after the queue
  await user.click(screen.getByTestId(`${action}-${entry}`));
  return screen.findByTestId("disposition-dialog");
}

describe("AppZen audit queue", () => {
  it("lists findings with risk, flags, SLA age and the SLA rules legend", async () => {
    setup();
    const row = await screen.findByTestId("finding-E-5001");
    expect(row).toHaveTextContent("HIGH");
    expect(row).toHaveTextContent("PERSONAL ITEMS");
    expect(row).toHaveTextContent("9 / 5 d");
    expect(within(row).getByTestId("sla-breached")).toHaveTextContent("SLA breached");
    expect(within(screen.getByTestId("finding-E-5002")).queryByTestId("sla-breached")).not.toBeInTheDocument();
    expect(screen.getByTestId("sla-rules")).toHaveTextContent("HIGH5 daysthen escalate to the manager");
  });

  it("the disposition dialog requires a reason of at least 5 characters and POSTs expected_version", async () => {
    const posted: unknown[] = [];
    const { f, user } = setup({
      "POST /api/findings/E-5001/disposition": (r) => {
        posted.push(r.body);
        return { finding: { ...F1, status: "APPROVED", version: F1.version + 1, reviewer: "deployer@example.com", reason: "Receipt verified" }, history_id: 77, outbox_id: null };
      },
    });
    const dialog = await openDialog(user, "approve");
    const reason = within(dialog).getByLabelText("Reason (required)");
    await user.type(reason, "ok!");
    await user.click(within(dialog).getByTestId("disposition-submit"));
    expect(within(dialog).getByTestId("reason-error")).toHaveTextContent("Reason must be at least 5 characters.");
    expect(f.callsTo("POST", "/api/findings/E-5001/disposition")).toHaveLength(0);

    await user.clear(reason);
    await user.type(reason, "Receipt verified");
    await user.click(within(dialog).getByTestId("disposition-submit"));
    await waitFor(() => expect(posted).toHaveLength(1));
    expect(posted[0]).toEqual({ action: "APPROVE", reason: "Receipt verified", expected_version: 3 });
    await waitFor(() => expect(screen.queryByTestId("disposition-dialog")).not.toBeInTheDocument());
    expect(screen.getByTestId("status-E-5001")).toHaveTextContent("APPROVED");
  });

  it("Recover defaults to AppZen's potential recovery and refuses more than the entry amount", async () => {
    const posted: Record<string, unknown>[] = [];
    const { user } = setup({
      "POST /api/findings/E-5001/disposition": (r) => {
        posted.push(r.body as Record<string, unknown>);
        return { finding: { ...F1, status: "RECOVERY", version: 4, recovery_amount_usd: 350 }, history_id: 78, outbox_id: 12 };
      },
    });
    const dialog = await openDialog(user, "recover");
    const amount = within(dialog).getByLabelText("Recovery amount (USD)");
    expect(amount).toHaveValue(400);
    await user.type(within(dialog).getByLabelText("Reason (required)"), "Minibar on the folio");
    await user.clear(amount);
    await user.type(amount, "2000");
    await user.click(within(dialog).getByTestId("disposition-submit"));
    expect(within(dialog).getByTestId("amount-error")).toHaveTextContent("cannot exceed the entry amount ($1,250.00)");
    expect(posted).toHaveLength(0);
    await user.clear(amount);
    await user.type(amount, "350");
    await user.click(within(dialog).getByTestId("disposition-submit"));
    await waitFor(() => expect(posted).toHaveLength(1));
    expect(posted[0]).toEqual({ action: "RECOVER", reason: "Minibar on the folio", recovery_amount_usd: 350, expected_version: 3 });
    expect(await screen.findByTestId("status-E-5001")).toHaveTextContent("RECOVERY");
  });

  it("a 409 version conflict says someone else changed it and reloads the queue", async () => {
    const { f, user } = setup({ "POST /api/findings/E-5001/disposition": json({ detail: "version conflict" }, 409) });
    const dialog = await openDialog(user, "flag");
    await user.type(within(dialog).getByLabelText("Reason (required)"), "Ask the manager");
    await user.click(within(dialog).getByTestId("disposition-submit"));
    expect(await screen.findByTestId("conflict-alert")).toHaveTextContent("Someone else changed this finding, reloaded");
    await waitFor(() => expect(f.callsTo("GET", "/api/findings").length).toBe(2));
    expect(screen.queryByTestId("disposition-dialog")).not.toBeInTheDocument();
  });

  it("a 403 shows the server's detail inside the dialog", async () => {
    const { user } = setup({ "POST /api/findings/E-5001/disposition": json({ detail: "This finding is outside your org scope" }, 403) });
    const dialog = await openDialog(user, "approve");
    await user.type(within(dialog).getByLabelText("Reason (required)"), "Looks fine to me");
    await user.click(within(dialog).getByTestId("disposition-submit"));
    expect(await within(dialog).findByTestId("disposition-error")).toHaveTextContent("This finding is outside your org scope");
  });

  it("viewers without the reviewer role cannot act (buttons disabled with the reason)", async () => {
    setup({}, meViewer);
    await screen.findByTestId("approve-E-5001");
    await waitFor(() => expect(screen.getByTestId("readonly-alert")).toBeInTheDocument());
    expect(screen.getByTestId("approve-E-5001")).toBeDisabled();
    expect(screen.getByTestId("run-sla")).toBeDisabled();
    expect(screen.getByTestId("readonly-alert")).toHaveTextContent("Requires the appzen reviewer or admin app role.");
  });

  it("view-as mode is read-only", async () => {
    localStorage.setItem("uc09.viewAs", "W1010");
    setup({}, meAdminViewing);
    await screen.findByTestId("recover-E-5001");
    await waitFor(() => expect(screen.getByTestId("readonly-alert")).toHaveTextContent("Read-only"));
    expect(screen.getByTestId("recover-E-5001")).toBeDisabled();
    expect(screen.getByTestId("readonly-alert")).toHaveTextContent('Read-only while viewing as an employee. Exit "View as" to act on findings.');
  });

  it("Run SLA check shows the reminders and escalations it created", async () => {
    const { user } = setup({
      "POST /api/findings/run-sla": { evaluated: 3, breached: 1, created: 1, messages: [
        { id: 9, kind: "ESCALATION", channel: "TEAMS", recipient: "manager@example.com", subject: "SLA breached: E-5001", body: "…", status: "SIMULATED", related_entry_id: "E-5001", created_at: "2026-12-09T09:00:00Z" }] },
    });
    await screen.findByTestId("run-sla");
    await waitFor(() => expect(screen.getByTestId("run-sla")).toBeEnabled());
    await user.click(screen.getByTestId("run-sla"));
    const res = await screen.findByTestId("sla-result");
    expect(res).toHaveTextContent("3 evaluated");
    expect(res).toHaveTextContent("1 breached");
    expect(res).toHaveTextContent("SLA breached: E-5001");
    expect(res).toHaveTextContent("SIMULATED");
  });

  it("the history drawer lists every disposition from Lakebase", async () => {
    setup({ "/api/findings/E-5001/history": { meta: findings.meta, history: [
      { id: 1, action: "FLAG", from_status: "OPEN", to_status: "FLAGGED", reason: "Ask the manager", recovery_amount_usd: null, actor: "reviewer@example.com", acted_at: "2026-12-05T10:00:00Z" }] } });
    fireEvent.click(await screen.findByTestId("history-E-5001"));
    const drawer = await screen.findByTestId("history-drawer");
    expect(await within(drawer).findByTestId("history-list")).toHaveTextContent("Ask the manager");
    expect(drawer).toHaveTextContent("reviewer@example.com");
  });
});
