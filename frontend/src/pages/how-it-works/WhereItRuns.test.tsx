import { screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import meAdmin from "../../test/fixtures/me-admin.json";
import resources from "../../test/fixtures/platform-resources.json";
import { json, routeFetch } from "../../test/fakeFetch";
import { renderApp, renderWithProviders } from "../../test/render";
import { WhereItRuns } from "./WhereItRuns";

describe("Where it runs", () => {
  it("renders every resource link in a new tab, and values without a url as mono text", async () => {
    routeFetch({ "/api/me": meAdmin, "/api/platform/resources": resources });
    renderWithProviders(<WhereItRuns />);
    expect(await screen.findByTestId("where-it-runs")).toHaveTextContent("opening one uses your own permissions");
    const links = screen.getAllByTestId("where-link");
    expect(links).toHaveLength(3);
    for (const a of links) {
      expect(a).toHaveAttribute("target", "_blank");
      expect(a).toHaveAttribute("rel", "noreferrer");
    }
    expect(links[1]).toHaveAttribute("href", "https://example.cloud.databricks.com/lakebase/projects/stryker-demo");
    expect(screen.getByTestId("where-value")).toHaveTextContent("stryker_uc09_concur_spend");
    expect(screen.getByTestId("where-value").tagName).toBe("SPAN");
    expect(screen.getAllByTestId("where-group")).toHaveLength(3);
  });

  it("renders nothing when the lookup fails", async () => {
    const f = routeFetch({ "/api/me": meAdmin, "/api/platform/resources": json({ detail: "boom" }, 500) });
    renderWithProviders(<div data-testid="host"><WhereItRuns /></div>);
    await waitFor(() => expect(f.callsTo("GET", "/api/platform/resources")).toHaveLength(1));
    await new Promise((r) => setTimeout(r, 20));
    expect(screen.getByTestId("host")).toBeEmptyDOMElement();
  });

  it("renders nothing for an empty or malformed payload", async () => {
    for (const body of [{ groups: [] }, { groups: [{ title: "Empty", items: [] }] }, { nope: true }]) {
      const f = routeFetch({ "/api/me": meAdmin, "/api/platform/resources": body });
      const { unmount } = renderWithProviders(<div data-testid="host"><WhereItRuns /></div>);
      await waitFor(() => expect(f.callsTo("GET", "/api/platform/resources")).toHaveLength(1));
      await new Promise((r) => setTimeout(r, 20));
      expect(screen.getByTestId("host")).toBeEmptyDOMElement();
      unmount();
    }
  });

  it("is part of the How It Works page, under the flow and the numbered steps", async () => {
    routeFetch({ "/api/me": meAdmin, "/api/platform/resources": resources });
    renderApp("/");
    expect(await screen.findByTestId("flow")).toHaveTextContent("Concur DDS");
    expect(screen.getByTestId("steps")).toHaveTextContent("STEP 1");
    expect(await screen.findByTestId("where-it-runs")).toBeInTheDocument();
  });
});
