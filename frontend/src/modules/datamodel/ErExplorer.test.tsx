import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import fixture from "./__fixtures__/data-model.json";
import { captureDownloads, fakeRaster } from "./__fixtures__/raster";
import { toErModel } from "./adapter";
import { ErExplorer } from "./ErExplorer";

const model = toErModel(fixture);
const SLOW = { timeout: 8000 };
const PREFIX = "stryker-uc09-concur-spend-data-model";

async function canvasAt(level: string) {
  await waitFor(() => expect(screen.getByTestId("erd-canvas")).toHaveAttribute("data-level", level), SLOW);
  return screen.getByTestId("erd-canvas");
}

function setup() {
  render(<ErExplorer model={model} filePrefix={PREFIX} sourceSlot={<span data-testid="src">Unity Catalog</span>} />);
  return userEvent.setup();
}

describe("ErExplorer — zoom levels", () => {
  it("switches between the four levels with the segmented control", async () => {
    const user = setup();
    let c = await canvasAt("architecture");
    expect(c).toHaveAttribute("data-arch", String(model.architecture.nodes.length));
    expect(await screen.findByTestId("erd-arch-workday")).toHaveTextContent("Workday");
    expect(screen.getByTestId("erd-arch-appzen")).toHaveTextContent("AppZen");
    expect(screen.getByTestId("src")).toBeInTheDocument();
    expect(screen.getByTestId("erd-zoom-out")).toBeDisabled();

    await user.click(screen.getByRole("radio", { name: "Domains" }));
    c = await canvasAt("domain");
    expect(c).toHaveAttribute("data-domains", "8");
    expect(await screen.findByTestId("erd-domain-audit")).toHaveTextContent("AppZen audit & dispositions");
    for (const l of ["bronze", "silver", "gold", "security", "lakebase"]) expect(screen.getByTestId(`erd-lane-${l}`)).toBeInTheDocument();
    expect(screen.getAllByTestId("erd-logo-lakebase").length).toBeGreaterThan(0);
    expect(screen.getByTestId("erd-ext-workday")).toBeInTheDocument();

    await user.click(screen.getByRole("radio", { name: "Entities" }));
    c = await canvasAt("entity");
    expect(c).toHaveAttribute("data-tables", "36");
    expect(await screen.findByTestId("erd-table-gold.gold_spend_fact")).toHaveTextContent("Spend fact (allocation grain)");
    expect(screen.getByTestId("erd-table-gold.gold_spend_fact")).not.toHaveTextContent("transaction_month");
    expect(within(screen.getByTestId("erd-table-gold.gold_spend_fact")).getByTestId("erd-row-filter")).toBeInTheDocument();

    await user.click(screen.getByRole("radio", { name: "Columns" }));
    c = await canvasAt("column");
    expect(await within(await screen.findByTestId("erd-table-gold.gold_spend_fact")).findByText("transaction_month")).toBeInTheDocument();
    expect(within(screen.getByTestId("erd-table-silver.silver_worker")).getAllByTestId("erd-masked-col")).toHaveLength(5);
    expect(screen.getByTestId("erd-edges")).toHaveAttribute("data-count", c.getAttribute("data-edges"));
    expect(screen.getByTestId("erd-legend")).toHaveTextContent("Logical foreign key");
  });

  it("clicking zooms in (layer → domains → entities → columns) and the breadcrumb / Zoom out go back up", async () => {
    setup();
    await canvasAt("architecture");
    fireEvent.click(await screen.findByTestId("erd-arch-gold"));
    await canvasAt("domain");
    expect(screen.getByTestId("erd")).toHaveAttribute("data-focus", "gold");
    expect(screen.getByTestId("erd-breadcrumb")).toHaveTextContent("ArchitectureDomainsGold layer");

    fireEvent.click(await screen.findByTestId("erd-domain-expenses"));
    await canvasAt("entity");
    expect(screen.getByTestId("erd")).toHaveAttribute("data-focus", "expenses");
    expect(screen.getByTestId("erd-breadcrumb")).toHaveTextContent("Expense reports & entries (Concur SAE)");
    expect(screen.getByTestId("erd-focus-summary")).toHaveTextContent("Report headers, entries and cost-centre allocations");

    fireEvent.click(await screen.findByTestId("erd-table-silver.silver_allocation"));
    await canvasAt("column");
    expect(screen.getByTestId("erd")).toHaveAttribute("data-focus", "expenses › silver.silver_allocation");
    expect(screen.getByTestId("erd-breadcrumb")).toHaveTextContent("Allocation (USD)");

    // breadcrumb: back to the domain's entities
    fireEvent.click(within(screen.getByTestId("erd-breadcrumb")).getByRole("button", { name: "Expense reports & entries (Concur SAE)" }));
    await canvasAt("entity");
    expect(screen.getByTestId("erd")).toHaveAttribute("data-focus", "expenses");
    // Zoom out: entities → domains (the domain stays highlighted) → architecture
    fireEvent.click(screen.getByTestId("erd-zoom-out"));
    await canvasAt("domain");
    expect(screen.getByTestId("erd")).toHaveAttribute("data-focus", "expenses");
    fireEvent.click(within(screen.getByTestId("erd-breadcrumb")).getByRole("button", { name: "Domains" }));
    await waitFor(() => expect(screen.getByTestId("erd")).toHaveAttribute("data-focus", ""));
    fireEvent.click(screen.getByTestId("erd-zoom-out"));
    await canvasAt("architecture");
    fireEvent.click(screen.getByTestId("erd-fit"));
  });

  it("a table at the Columns level opens the drawer with columns, types, keys, masks, the row filter and relationships", async () => {
    setup();
    await canvasAt("architecture");
    fireEvent.click(screen.getByRole("radio", { name: "Columns" }));
    await canvasAt("column");
    fireEvent.click(await screen.findByTestId("erd-table-silver.silver_allocation"));
    const dialog = await screen.findByTestId("erd-table-drawer");
    const cols = within(dialog).getByRole("table", { name: "Columns of silver_allocation" });
    expect(cols).toHaveTextContent("cost_center_id");
    expect(cols).toHaveTextContent("DECIMAL(5,2)");
    expect(cols).toHaveTextContent("FK → silver.silver_cost_center.cost_center_id");
    expect(dialog).toHaveTextContent("allocation_id (declared)");
    expect(dialog).toHaveTextContent("org_scope_filter(employee_id)");
    expect(within(dialog).getByTestId("erd-drawer-relationships")).toHaveTextContent("allocation of entry");
    // follow a relationship to the other table
    fireEvent.click(within(dialog).getByRole("button", { name: "silver_expense_entry.entry_id" }));
    const entry = await screen.findByRole("table", { name: "Columns of silver_expense_entry" });
    expect(within(entry).getAllByTestId("erd-drawer-masked")).toHaveLength(1); // card_last4
    fireEvent.keyDown(document, { key: "Escape" });
    await waitFor(() => expect(screen.queryByTestId("erd-table-drawer")).not.toBeInTheDocument());
  });

  it("an outside system opens its details (role, what lands where, write-back)", async () => {
    setup();
    await canvasAt("architecture");
    fireEvent.click(await screen.findByTestId("erd-arch-workday"));
    const dialog = await screen.findByTestId("erd-arch-drawer");
    expect(dialog).toHaveTextContent("System of record for workers");
    expect(dialog).toHaveTextContent("Write-back");
    expect(dialog).toHaveTextContent("bronze.bronze_workday_workers");
    expect(await canvasAt("architecture")).toBeInTheDocument(); // details, not a zoom
  });
});

describe("ErExplorer — export", () => {
  it("Export SVG and Download PNG save the current level", async () => {
    fakeRaster();
    vi.stubGlobal("fetch", vi.fn(async () => { throw new Error("offline"); }));
    const saved: { name: string; blob: Blob }[] = [];
    let last: Blob | null = null;
    Object.assign(URL, { createObjectURL: vi.fn((b: Blob) => { last = b; return "blob:x"; }), revokeObjectURL: vi.fn() });
    captureDownloads((a) => { saved.push({ name: a.download, blob: last! }); });
    const user = setup();
    await canvasAt("architecture");
    await user.click(screen.getByRole("radio", { name: "Entities" }));
    await canvasAt("entity");

    await user.click(screen.getByTestId("erd-export-svg"));
    await waitFor(() => expect(screen.getByTestId("erd-export-status")).toHaveTextContent(`Downloaded ${PREFIX}-entities.svg`), SLOW);
    const svg = await saved[0].blob.text();
    expect(saved[0].name).toBe(`${PREFIX}-entities.svg`);
    for (const t of ["gold_spend_fact", "finding_disposition", "data_entitlements", "bronze_workday_workers", "ref_fx_rates"]) expect(svg).toContain(t);

    await user.click(screen.getByTestId("erd-export-png"));
    await waitFor(() => expect(screen.getByTestId("erd-export-status")).toHaveTextContent(`Downloaded ${PREFIX}-entities.png`), SLOW);
    expect(saved[1].name).toBe(`${PREFIX}-entities.png`);
    expect(saved[1].blob.type).toBe("image/png");
  });

  it("a failing export says so and the explorer keeps working", async () => {
    vi.stubGlobal("Image", class { onerror: (() => void) | null = null; set src(_v: string) { setTimeout(() => this.onerror?.(), 0); } });
    vi.stubGlobal("fetch", vi.fn(async () => { throw new Error("offline"); }));
    Object.assign(URL, { createObjectURL: vi.fn(() => "blob:x"), revokeObjectURL: vi.fn() });
    const user = setup();
    await canvasAt("architecture");
    await user.click(screen.getByTestId("erd-export-png"));
    await waitFor(() => expect(screen.getByTestId("erd-export-status")).toHaveTextContent("Export failed: The SVG could not be rasterised"), SLOW);
    expect(screen.getByTestId("erd-export-png")).not.toBeDisabled();
  });
});
