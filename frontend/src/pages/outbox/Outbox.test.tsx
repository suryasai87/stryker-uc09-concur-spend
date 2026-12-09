import { fireEvent, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import meAdmin from "../../test/fixtures/me-admin.json";
import outbox from "../../test/fixtures/outbox.json";
import personas from "../../test/fixtures/personas.json";
import { routeFetch } from "../../test/fakeFetch";
import { renderApp } from "../../test/render";

describe("Outbox", () => {
  it("says Teams and email are simulated, lists messages and expands the body with the related finding", async () => {
    routeFetch({ "/api/me": meAdmin, "/api/personas": personas, "/api/outbox": outbox });
    renderApp("/outbox");
    expect(await screen.findByTestId("simulated-banner")).toHaveTextContent("simulated unless configured");
    const msgs = screen.getAllByTestId("outbox-msg");
    expect(msgs).toHaveLength(2);
    expect(within(msgs[0]).getByTestId("outbox-status")).toHaveTextContent("SIMULATED");
    fireEvent.click(within(msgs[0]).getAllByRole("button")[0]);
    expect(msgs[0]).toHaveTextContent("Finding E-5001 is 9 days old (SLA 5).");
    expect(within(msgs[0]).getByRole("link", { name: "Related finding E-5001 →" })).toHaveAttribute("href", "/audit?entry_id=E-5001");
    expect(await screen.findByTestId("source-pill")).toHaveTextContent("Lakebase · as you (OBO)");
  });
});
