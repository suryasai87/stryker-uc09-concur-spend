import { fireEvent, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import meAdmin from "../../test/fixtures/me-admin.json";
import personas from "../../test/fixtures/personas.json";
import detail from "../../test/fixtures/report-detail.json";
import { json, routeFetch } from "../../test/fakeFetch";
import { renderApp } from "../../test/render";
import { PII_NOTICE } from "./ReportDetail";

function setup(path = "/reports/R-301") {
  routeFetch({ "/api/me": meAdmin, "/api/personas": personas, "/api/reports/R-301": detail, "/api/reports/R-999": json({ detail: "Report not found" }, 404) });
  renderApp(path);
}

describe("Report detail", () => {
  it("shows every masked employee field with a lock icon and the UC masking notice", async () => {
    setup();
    const card = await screen.findByTestId("employee-card");
    const masked = within(card).getAllByTestId("masked-value");
    expect(masked.map((m) => m.getAttribute("data-field"))).toEqual(["employee.name", "employee.work_email", "employee.national_id", "employee.bank_account", "employee.home_address"]);
    expect(within(card).getAllByTestId("lock-icon")).toHaveLength(5);
    expect(masked[2]).toHaveTextContent("***-**-6789");
    expect(masked[2]).toHaveAccessibleName("***-**-6789 (Masked by Unity Catalog column mask)");
    expect(screen.getByTestId("pii-notice")).toHaveTextContent(PII_NOTICE);
    expect(PII_NOTICE).toContain("the app never unmasks");
  });

  it("entries show the masked card and AppZen risk; expanding reveals allocations, HCP attendees (masked) and personal items", async () => {
    setup();
    const rows = await screen.findAllByTestId("entry-row");
    expect(rows).toHaveLength(2);
    expect(within(rows[0]).getByTestId("masked-value")).toHaveTextContent("**** **** **** 4242");
    expect(within(rows[0]).getByTestId("risk-chip")).toHaveTextContent("HIGH · 91");

    fireEvent.click(within(rows[0]).getByRole("button", { name: "Show details of entry E-5001" }));
    const d1 = await screen.findByTestId("entry-detail-E-5001");
    expect(d1).toHaveTextContent("Sales East · NE");
    expect(d1).toHaveTextContent("70% · $875.00");
    const personal = within(within(d1).getByTestId("itemizations")).getAllByRole("listitem").find((li) => li.getAttribute("data-personal") === "true")!;
    expect(personal).toHaveTextContent("Minibar");
    expect(personal).toHaveTextContent("personal");

    fireEvent.click(within(rows[1]).getByRole("button", { name: "Show details of entry E-5004" }));
    const att = within(await screen.findByTestId("entry-detail-E-5004")).getByTestId("attendees");
    expect(within(att).getAllByTestId("hcp-badge")).toHaveLength(1);
    const maskedAtt = within(att).getAllByTestId("masked-value");
    expect(maskedAtt.map((m) => m.getAttribute("data-field"))).toEqual(["attendees.attendee_name", "attendees.npi", "attendees.attendee_name"]);
    expect(maskedAtt[1]).toHaveTextContent("******1234");
  });

  it("a report outside the viewer's org scope (404) gets a friendly state", async () => {
    setup("/reports/R-999");
    const empty = await screen.findByTestId("not-in-scope");
    expect(empty).toHaveTextContent("Not in your org scope");
    expect(empty).toHaveTextContent("R-999");
    expect(screen.queryByTestId("error-state")).not.toBeInTheDocument();
  });
});
