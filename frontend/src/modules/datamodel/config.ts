// Presentation defaults shared by every adapter: Databricks products (badges + legend) and the swimlanes.
// UC09 lanes: bronze → silver → gold → UC governance (security) + Lakebase operational state.
import type { ErLane, ErProduct } from "./types";

export const PRODUCTS: Record<string, ErProduct> = {
  "unity-catalog": { key: "unity-catalog", label: "Unity Catalog", role: "Governed tables, column masks, the org-hierarchy row filter, comments and lineage" },
  "delta-lake": { key: "delta-lake", label: "Delta Lake", role: "Open table format of the medallion layers" },
  lakebase: { key: "lakebase", label: "Lakebase", role: "Managed Postgres for dispositions, app roles, the outbox and parity runs" },
  mlflow: { key: "mlflow", label: "MLflow", role: "Experiments and registered models in Unity Catalog" },
  genie: { key: "genie", label: "Genie", role: "Natural-language questions over governed views" },
  "databricks-apps": { key: "databricks-apps", label: "Databricks Apps", role: "The app itself: queries on behalf of the user, writes only its own state" },
  databricks: { key: "databricks", label: "Databricks", role: "The platform boundary" },
  snowflake: { key: "snowflake", label: "Snowflake", role: "External data foundation (read in place)" },
};

/** Products the legend explains, in order. */
export const LEGEND_PRODUCTS = ["unity-catalog", "delta-lake", "lakebase", "databricks-apps"];

export const MEDALLION_LANES: ErLane[] = [
  { id: "bronze", title: "Bronze", tag: "as landed", hue: 22, sat: 78, products: ["unity-catalog", "delta-lake"],
    meaning: "Workday, Concur SAE / DDS / ADE and AppZen extracts as landed, masked and row-filtered", storage: "Unity Catalog Delta tables" },
  { id: "silver", title: "Silver", tag: "conformed", hue: 214, sat: 22, products: ["unity-catalog", "delta-lake"],
    meaning: "Conformed to USD with the current manager chain; ref_* reference tables", storage: "Unity Catalog Delta tables" },
  { id: "gold", title: "Gold", tag: "facts", hue: 40, sat: 88, products: ["unity-catalog", "delta-lake"],
    meaning: "Spend fact at allocation grain, attendee fact, audit findings and the org closure", storage: "Unity Catalog Delta tables" },
  { id: "security", title: "UC governance", tag: "security", hue: 263, sat: 58, products: ["unity-catalog"],
    meaning: "UC governance: entitlements, principal map", storage: "Unity Catalog Delta tables" },
  { id: "lakebase", title: "Lakebase", tag: "operational", hue: 183, sat: 70, products: ["lakebase"],
    meaning: "Dispositions and history, app roles, the notification outbox and parity runs", storage: "Lakebase Postgres" },
];

/** A lane for a layer the defaults do not know (kept neutral so it never looks like a status colour). */
export function fallbackLane(id: string): ErLane {
  return { id, title: id.charAt(0).toUpperCase() + id.slice(1), tag: "layer", hue: 220, sat: 10, products: ["unity-catalog"],
    meaning: "", storage: "" };
}
