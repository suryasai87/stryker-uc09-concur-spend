import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import meAdmin from "../../test/fixtures/me-admin.json";
import overview from "../../test/fixtures/overview.json";
import personas from "../../test/fixtures/personas.json";
import { routeFetch } from "../../test/fakeFetch";
import { renderApp } from "../../test/render";

function setup() {
  routeFetch({ "/api/me": meAdmin, "/api/personas": personas, "/api/overview": overview });
  renderApp("/overview");
}

describe("Spend Overview", () => {
  it("renders the KPI cards from the payload (compact USD, counts, sub-lines)", async () => {
    setup();
    const kpis = await screen.findByTestId("kpis");
    expect(within(kpis).getByTestId("kpi-total-value")).toHaveTextContent("$1.2M");
    expect(within(kpis).getByTestId("kpi-reports-value")).toHaveTextContent("420");
    expect(within(kpis).getByTestId("kpi-entries-value")).toHaveTextContent("2,680");
    expect(within(kpis).getByTestId("kpi-avg-value")).toHaveTextContent("$2.9K");
    expect(within(kpis).getByTestId("kpi-hcp")).toHaveTextContent("7 over cap");
    expect(within(kpis).getByTestId("kpi-high-risk-value")).toHaveTextContent("12.3%");
    expect(within(kpis).getByTestId("kpi-findings")).toHaveTextContent("$18.5K potential recovery");
    expect(within(kpis).getByTestId("kpi-card")).toHaveTextContent("37 transactions · oldest 63 days");
    expect(within(kpis).getByTestId("kpi-overdue-value")).toHaveTextContent("5");
  });

  it("draws the policy-risk heatmap as a grid of expense types × AppZen flags", async () => {
    setup();
    const heat = await screen.findByTestId("risk-heatmap");
    const cells = within(heat).getAllByTestId("heat-cell");
    expect(cells).toHaveLength(overview.risk_heatmap.rows.length * overview.risk_heatmap.cols.length);
    const hot = cells.find((c) => c.getAttribute("aria-label")?.startsWith("Hotel × OVER LIMIT"))!;
    expect(hot).toHaveAttribute("data-count", "11");
    expect(hot).toHaveTextContent("11");
    expect(hot.getAttribute("aria-label")).toContain("11 entries, $9,100.00");
    expect(cells.filter((c) => c.getAttribute("data-count") === "0")).toHaveLength(8);
    // the busiest cell is the most intense
    const alpha = (el: HTMLElement) => Number(/\/ ([\d.]+)\)/.exec(el.style.background)?.[1] ?? 0);
    expect(alpha(hot)).toBeGreaterThan(alpha(cells.find((c) => c.getAttribute("data-count") === "3")!));
  });

  it("lists the rule-computed insights and masks top spender names", async () => {
    setup();
    const ins = await screen.findByTestId("insights");
    const items = within(ins).getAllByTestId("insight");
    expect(items).toHaveLength(2);
    expect(items[0]).toHaveTextContent("high");
    expect(items[0]).toHaveTextContent("7 HCP meals over the country cap");
    expect(within(items[0]).getByRole("link", { name: "Open →" })).toHaveAttribute("href", "/audit?risk=HIGH");
    const top = screen.getByTestId("top-spenders");
    expect(within(top).getAllByTestId("masked-value")).toHaveLength(3);
    expect(within(top).getAllByTestId("lock-icon")).toHaveLength(3);
  });

  it("publishes its meta: a synthetic payload turns the source pill amber", async () => {
    setup();
    await screen.findByTestId("kpis");
    const pill = await screen.findByTestId("source-pill");
    expect(pill).toHaveTextContent("Synthetic");
    expect(pill).toHaveAttribute("data-tone", "warning");
    expect(screen.getByTestId("source-pill-tooltip")).toHaveTextContent("Unity Catalog was unreachable; showing labeled synthetic data");
    expect(screen.getByTestId("pii-badge")).toHaveTextContent("PII masked by UC");
  });
});
