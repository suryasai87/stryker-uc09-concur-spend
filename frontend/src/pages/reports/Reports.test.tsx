import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import meAdmin from "../../test/fixtures/me-admin.json";
import personas from "../../test/fixtures/personas.json";
import reports from "../../test/fixtures/reports.json";
import { routeFetch } from "../../test/fakeFetch";
import { renderApp } from "../../test/render";

describe("Report explorer", () => {
  it("filters by status (native select) and employee, sending only non-empty params", async () => {
    const f = routeFetch({ "/api/me": meAdmin, "/api/personas": personas, "/api/reports": reports });
    renderApp("/reports?employee_id=W1031");
    const user = userEvent.setup();
    const rows = await screen.findAllByTestId("report-row");
    expect(rows).toHaveLength(2);
    expect(within(rows[0]).getByTestId("masked-value")).toHaveTextContent("S*** T***");
    expect(within(rows[0]).getByRole("link", { name: "Boston KOL dinner + hotel" })).toHaveAttribute("href", "/reports/R-301");
    expect(screen.getByTestId("employee-filter")).toHaveTextContent("W1031");
    expect(f.callsTo("GET", "/api/reports")[0].query.toString()).toBe("employee_id=W1031");

    const status = screen.getByRole("combobox", { name: "Approval status" });
    expect(status).toHaveAttribute("name", "status");
    await user.selectOptions(status, "Approved");
    await waitFor(() => expect(f.callsTo("GET", "/api/reports").at(-1)!.query.get("status")).toBe("Approved"));
    expect(f.callsTo("GET", "/api/reports").at(-1)!.query.get("q")).toBeNull();
  });
});
