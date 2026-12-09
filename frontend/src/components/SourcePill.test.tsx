import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Meta } from "../api/types";
import { PiiBadge, SourcePill, pillState } from "./SourcePill";

const base: Meta = {
  source: "uc", mode: "obo", viewer_email: "deployer@example.com", scope_worker_id: "W1001", scope_label: "Your org (14 people)",
  pii: "masked", as_of: "2026-12-09T09:00:00Z",
};

function pill(meta: Meta, persona?: string) {
  render(<SourcePill meta={meta} personaName={persona} />);
  return screen.getByTestId("source-pill");
}

describe("source pill", () => {
  it("obo → green 'Unity Catalog · as you (OBO)'", () => {
    const p = pill(base);
    expect(p).toHaveTextContent("Unity Catalog · as you (OBO)");
    expect(p).toHaveAttribute("data-tone", "success");
    expect(p).toHaveAttribute("data-kind", "obo");
  });

  it("app_rule → blue 'Unity Catalog · app rule'", () => {
    const p = pill({ ...base, mode: "app_rule", note: "OBO token unavailable; the shared hierarchy rule was applied" });
    expect(p).toHaveTextContent("Unity Catalog · app rule");
    expect(p).toHaveAttribute("data-tone", "info");
    expect(screen.getByTestId("source-pill-tooltip")).toHaveTextContent("OBO token unavailable; the shared hierarchy rule was applied");
  });

  it("view_as → violet 'Viewing as <persona>'", () => {
    const p = pill({ ...base, mode: "view_as", scope_label: "M*** R***'s org (7 people)" }, "M*** R***");
    expect(p).toHaveTextContent("Viewing as M*** R***");
    expect(p).toHaveAttribute("data-tone", "violet");
    expect(screen.getByTestId("source-pill-tooltip")).toHaveTextContent("Scope: M*** R***'s org (7 people)");
  });

  it("synthetic source → amber 'Synthetic', whatever the mode", () => {
    for (const mode of ["obo", "app_rule", "synthetic"] as const) {
      const { unmount } = render(<SourcePill meta={{ ...base, source: "synthetic", mode, note: "UC unreachable" }} />);
      const p = screen.getByTestId("source-pill");
      expect(p).toHaveTextContent("Synthetic");
      expect(p).toHaveAttribute("data-tone", "warning");
      unmount();
    }
    expect(pillState({ ...base, source: "lakebase" }).label).toBe("Lakebase · as you (OBO)");
  });

  it("the tooltip carries the note, scope and PII state", () => {
    pill({ ...base, note: "Row filter applied by UC", pii: "unmasked" });
    const tip = screen.getByTestId("source-pill-tooltip");
    expect(tip).toHaveTextContent("Row filter applied by UC");
    expect(tip).toHaveTextContent("Scope: Your org (14 people)");
    expect(tip).toHaveTextContent("PII: unmasked (PII_UNMASK)");
  });

  it("renders nothing without meta", () => {
    const { container } = render(<SourcePill meta={null} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("PII badge", () => {
  it("masked vs unmasked", () => {
    const { unmount } = render(<PiiBadge meta={base} />);
    expect(screen.getByTestId("pii-badge")).toHaveTextContent("PII masked by UC");
    unmount();
    render(<PiiBadge meta={{ ...base, pii: "unmasked" }} />);
    expect(screen.getByTestId("pii-badge")).toHaveTextContent("PII unmasked · PII_UNMASK");
  });
});
