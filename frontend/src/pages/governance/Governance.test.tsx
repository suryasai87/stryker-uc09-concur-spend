import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import governance from "../../test/fixtures/governance.json";
import meAdmin from "../../test/fixtures/me-admin.json";
import personas from "../../test/fixtures/personas.json";
import proofMismatch from "../../test/fixtures/proof-mismatch.json";
import proof from "../../test/fixtures/proof.json";
import { routeFetch, type Handler } from "../../test/fakeFetch";
import { renderApp } from "../../test/render";

function setup(p: Handler = proof) {
  const f = routeFetch({ "/api/me": meAdmin, "/api/personas": personas, "/api/governance": governance, "/api/governance/proof": p });
  renderApp("/governance");
  return { f, user: userEvent.setup() };
}

describe("Governance", () => {
  it("lists masks (masked examples shown locked), row filters, functions, entitlements and the access matrix", async () => {
    setup();
    const masks = await screen.findAllByTestId("mask-row");
    expect(masks).toHaveLength(3);
    expect(within(masks[1]).getByTestId("masked-value")).toHaveTextContent("***-**-1234");
    expect(screen.getAllByTestId("row-filter-row")[0]).toHaveTextContent("org_scope_filter");
    expect(screen.getAllByTestId("uc-function")).toHaveLength(2);
    expect(screen.getByTestId("access-matrix")).toHaveTextContent("own + 13 reportees");
    expect(screen.getByTestId("explanation")).toHaveTextContent("Every PII column carries a Unity Catalog column mask.");
  });

  it("runs the live proof on demand: as-you query, mask output, parity rows and the all-match badge", async () => {
    const { f, user } = setup();
    await screen.findAllByTestId("mask-row");
    expect(f.callsTo("GET", "/api/governance/proof")).toHaveLength(0);
    await user.click(screen.getByTestId("run-proof"));
    const panel = await screen.findByTestId("proof");
    const rows = within(panel).getAllByTestId("parity-row");
    expect(rows).toHaveLength(3);
    expect(rows.every((r) => within(r).queryByTestId("match-yes"))).toBe(true);
    expect(within(panel).getByTestId("all-match")).toHaveTextContent("All personas match");
    expect(within(panel).getByTestId("mask-output")).toHaveTextContent("J*** D***");
    expect(panel).toHaveTextContent("2,680 rows visible");
    expect(panel).toHaveTextContent("parity run #17");
  });

  it("shows a degraded notice instead of crashing when the proof payload is degraded", async () => {
    const degraded = { meta: { ...proof.meta, source: "synthetic", mode: "synthetic", note: "Degraded: UCError" }, as_you: null,
      mask_function: null, parity: [], all_match: false, run_id: null };
    const { user } = setup(degraded as unknown as Handler);
    await user.click(await screen.findByTestId("run-proof"));
    expect(await screen.findByTestId("proof-degraded")).toHaveTextContent("Degraded: UCError");
  });

  it("flags a persona whose UC rows differ from the app rule", async () => {
    const { user } = setup(proofMismatch);
    await user.click(await screen.findByTestId("run-proof"));
    const panel = await screen.findByTestId("proof");
    expect(within(panel).getByTestId("not-all-match")).toHaveTextContent("Some personas differ");
    expect(within(panel).queryByTestId("all-match")).not.toBeInTheDocument();
    expect(within(within(panel).getAllByTestId("parity-row")[2]).getByTestId("match-no")).toBeInTheDocument();
  });
});
