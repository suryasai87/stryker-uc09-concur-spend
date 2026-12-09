import { fireEvent, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import meAdmin from "../../test/fixtures/me-admin.json";
import tree from "../../test/fixtures/org-tree.json";
import personas from "../../test/fixtures/personas.json";
import { routeFetch } from "../../test/fakeFetch";
import { renderApp } from "../../test/render";

describe("Org drill-down", () => {
  it("expands and collapses the reportee tree and links a person to their reports", async () => {
    routeFetch({ "/api/me": meAdmin, "/api/personas": personas, "/api/org/tree": tree });
    renderApp("/org");
    const t = await screen.findByTestId("org-tree");
    // root expanded: its direct reports are visible, deeper levels are not
    expect(within(t).getByTestId("org-node-W1010")).toBeInTheDocument();
    expect(within(t).queryByTestId("org-node-W1031")).not.toBeInTheDocument();
    fireEvent.click(screen.getByTestId("expand-all"));
    expect(within(t).getByTestId("org-node-W1031")).toBeInTheDocument();
    fireEvent.click(screen.getByTestId("collapse-all"));
    expect(within(t).queryByTestId("org-node-W1010")).not.toBeInTheDocument();
    fireEvent.click(screen.getByTestId("expand-all"));

    const rep = within(t).getByTestId("org-node-W1031");
    fireEvent.click(within(rep).getAllByRole("button")[0]);
    const detail = screen.getByTestId("org-detail");
    expect(detail).toHaveTextContent("Sales Representative");
    expect(detail).toHaveTextContent("$160,000.00");
    expect(within(detail).getByTestId("masked-value")).toHaveTextContent("S*** T***");
    expect(screen.getByTestId("org-detail-reports")).toHaveAttribute("href", "/reports?employee_id=W1031");
    expect(within(t).getAllByRole("meter")[0]).toHaveAttribute("aria-valuemax", "400000");
  });
});
