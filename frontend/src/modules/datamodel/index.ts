// Public surface of the data-model explorer module (see README.md). The Data Model page lazy-loads it; the
// React Flow canvas inside is a second lazy chunk.
export { ErExplorer } from "./ErExplorer";
export type { ErExplorerProps } from "./ErExplorer";
export { DEFAULT_LAKEBASE_SCHEMA, archKind, humanize, inferPrimaryKey, parseEnd, TABLE_LABELS, toErModel } from "./adapter";
export { MEDALLION_LANES, PRODUCTS } from "./config";
export { layoutEr, focusOf, gridOf } from "./layout";
export type { ErLayout } from "./layout";
export { LEVELS, LEVEL_META } from "./types";
export type {
  ErArchEdge, ErArchNode, ErColumn, ErDomain, ErEnd, ErFocus, ErLane, ErLevel, ErModel, ErRelationship, ErTable,
} from "./types";
