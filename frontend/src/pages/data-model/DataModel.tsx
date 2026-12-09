import { Database, Filter, Lock, Network } from "lucide-react";
import { lazy, Suspense, useMemo } from "react";
import type { DataModel as DataModelData } from "../../api/types";
import { useApi } from "../../api/useApi";
import { ErrorBoundary } from "../../components/ErrorBoundary";
import { SourcePill } from "../../components/SourcePill";
import { Card, Chip, EmptyState, ErrorState, PageHeader, PageLoading, Skeleton, TableWrap, Tooltip, td, th, type Tone } from "../../components/ui";
import { usePageMeta } from "../../context/PageMeta";
import { useSession } from "../../context/Session";
import { useTheme } from "../../context/Theme";
import { int } from "../../lib/format";
import { toErModel } from "../../modules/datamodel/adapter";

const ErExplorer = lazy(() => import("../../modules/datamodel/ErExplorer"));

export const FILE_PREFIX = "stryker-uc09-concur-spend-data-model";

const LAYER_TONE: Record<string, Tone> = { bronze: "warning", silver: "info", gold: "primary", security: "violet", lakebase: "teal" };

interface Row { id: string; name: string; layer: string; comment: string; rows: number | null; masked: { name: string; fn: string | null }[]; rowFilter: string | null }

function rowsOf(d: DataModelData | null): Row[] {
  if (!d) return [];
  const out: Row[] = [];
  for (const s of Array.isArray(d.schemas) ? d.schemas : []) {
    for (const t of Array.isArray(s.tables) ? s.tables : []) {
      out.push({
        id: t.table || `${s.name}.${t.name}`, name: t.name, layer: s.name, comment: t.comment, rows: t.row_count,
        masked: (t.columns ?? []).filter((c) => c.masked).map((c) => ({ name: c.name, fn: c.mask_function })), rowFilter: t.row_filter ?? null,
      });
    }
  }
  for (const t of Array.isArray(d.lakebase?.tables) ? d.lakebase.tables : []) {
    out.push({ id: `${d.lakebase.schema}.${t.name}`, name: t.name, layer: "lakebase", comment: t.comment, rows: t.row_count, masked: [], rowFilter: null });
  }
  return out;
}

export default function DataModel() {
  const { data, error, loading, reload } = useApi<DataModelData>("/api/data-model");
  usePageMeta(data?.meta);
  const { theme } = useTheme();
  const s = useSession();
  const model = useMemo(() => (data ? toErModel(data) : null), [data]);
  const rows = useMemo(() => rowsOf(data), [data]);

  if (!data && loading) return <PageLoading label="Loading data model" />;
  if (!data || !model) return <ErrorState detail={error?.detail} onRetry={reload} />;

  return (
    <div className="space-y-5">
      <PageHeader icon={<Network size={18} aria-hidden />} title="Data Model"
        subtitle={<>From the five systems of record outside the boundary down to every column. Catalog <span className="font-mono">{data.catalog}</span>; Lakebase schema <span className="font-mono">{data.lakebase?.schema}</span>. Lock = Unity Catalog column mask, RLS = the org-hierarchy row filter.</>} />
      <Card className="!p-3 md:!p-4" testId="er-card">
        {model.tables.length === 0 ? <EmptyState title="No tables yet" detail="The medallion job has not built the schemas, or the metadata lookup failed." /> : (
          <ErrorBoundary label="The data-model explorer" resetKey={data.meta.as_of}>
            <Suspense fallback={<Skeleton className="w-full" style={{ height: "min(70vh, 760px)" }} />}>
              <ErExplorer model={model} filePrefix={FILE_PREFIX} dark={theme === "dark"}
                sourceSlot={<SourcePill meta={data.meta} personaName={s.viewAsWorker?.name} compact />} />
            </Suspense>
          </ErrorBoundary>
        )}
      </Card>
      <Card title={<span className="inline-flex items-center gap-2"><Database size={15} aria-hidden /> Tables</span>}
        subtitle={`${int(rows.length)} tables · ${int(rows.reduce((n, r) => n + r.masked.length, 0))} masked columns · ${int(rows.filter((r) => r.rowFilter).length)} row-filtered tables`} testId="table-list">
        {rows.length ? (
          <TableWrap label="Tables">
            <thead><tr><th className={th}>Table</th><th className={th}>Layer</th><th className={`${th} text-right`}>Rows</th><th className={th}>Masked columns</th><th className={th}>Row filter</th></tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} data-testid="table-row">
                  <td className={td}><div className="font-mono text-ui-xs font-semibold">{r.id}</div><div className="max-w-[460px] truncate text-ui-2xs text-muted-foreground" title={r.comment}>{r.comment}</div></td>
                  <td className={td}><Chip tone={LAYER_TONE[r.layer] ?? "neutral"}>{r.layer}</Chip></td>
                  <td className={`${td} num text-right`}>{r.rows === null ? "—" : int(r.rows)}</td>
                  <td className={td}>
                    {r.masked.length ? (
                      <div className="flex flex-wrap gap-1">
                        {r.masked.map((m) => (
                          <Tooltip key={m.name} content={`Masked by ${m.fn ?? "a Unity Catalog column mask"}`} side="top">
                            <span tabIndex={0} className="inline-flex items-center gap-1 rounded bg-warning/12 px-1.5 py-px font-mono text-ui-2xs text-warning" data-testid="masked-col">
                              <Lock size={10} aria-hidden />{m.name}
                            </span>
                          </Tooltip>
                        ))}
                      </div>
                    ) : <span className="text-ui-2xs text-muted-foreground">none</span>}
                  </td>
                  <td className={td}>{r.rowFilter ? <Chip tone="violet" icon={<Filter size={10} aria-hidden />} title={r.rowFilter} testId="row-filter-badge">org hierarchy</Chip> : <span className="text-ui-2xs text-muted-foreground">none</span>}</td>
                </tr>
              ))}
            </tbody>
          </TableWrap>
        ) : <EmptyState title="No tables" />}
      </Card>
    </div>
  );
}
