import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import dataModel from "../../modules/datamodel/__fixtures__/data-model.json";
import meAdmin from "../../test/fixtures/me-admin.json";
import personas from "../../test/fixtures/personas.json";
import { routeFetch } from "../../test/fakeFetch";
import { renderApp } from "../../test/render";

describe("Data Model page", () => {
  it("mounts the ER explorer and a compact table list with row counts, masked columns and row-filter badges", async () => {
    routeFetch({ "/api/me": meAdmin, "/api/personas": personas, "/api/data-model": dataModel });
    renderApp("/data-model");
    await waitFor(() => expect(screen.getByTestId("erd-canvas")).toHaveAttribute("data-level", "architecture"), { timeout: 8000 });
    expect(screen.getByTestId("erd-export-svg")).toHaveTextContent("Export SVG");
    expect(screen.getByTestId("erd-export-png")).toHaveTextContent("Download PNG");
    const list = screen.getByTestId("table-list");
    expect(within(list).getAllByTestId("table-row")).toHaveLength(36);
    expect(within(list).getAllByTestId("masked-col")).toHaveLength(20);
    expect(within(list).getAllByTestId("row-filter-badge")).toHaveLength(20);
    expect(list).toHaveTextContent("stryker_uc09_concur_spend.finding_disposition");
    expect(within(screen.getByTestId("erd")).getByTestId("source-pill")).toHaveTextContent("Unity Catalog + Lakebase · as you (OBO)");
  });

  it("an empty or broken payload never crashes the page", async () => {
    routeFetch({ "/api/me": meAdmin, "/api/data-model": { meta: dataModel.meta, catalog: "x", schemas: "nope" } });
    renderApp("/data-model");
    expect(await screen.findByText("No tables yet")).toBeInTheDocument();
  });
});
