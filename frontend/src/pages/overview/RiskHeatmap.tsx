import { useMemo } from "react";
import type { Overview } from "../../api/types";
import { EmptyState, Tooltip } from "../../components/ui";
import { int, usd } from "../../lib/format";

type Heat = Overview["risk_heatmap"];

/** Expense types (rows) × AppZen flags (columns); colour intensity follows the count. A plain CSS grid. */
export function RiskHeatmap({ heat }: { heat: Heat | null | undefined }) {
  const rows = heat?.rows ?? [];
  const cols = heat?.cols ?? [];
  const cells = useMemo(() => {
    const m = new Map<string, { count: number; spend_usd: number }>();
    for (const c of heat?.cells ?? []) m.set(`${c.row}\u0000${c.col}`, { count: c.count, spend_usd: c.spend_usd });
    return m;
  }, [heat]);
  const max = Math.max(0, ...[...cells.values()].map((c) => c.count));
  if (!rows.length || !cols.length) return <EmptyState title="No AppZen flags in scope" detail="No audited entry in your scope carries a policy flag." />;
  return (
    <div className="overflow-x-auto" data-testid="risk-heatmap">
      <div role="table" aria-label="Policy-risk heatmap: expense types by AppZen flag" className="grid min-w-max gap-1"
        style={{ gridTemplateColumns: `minmax(140px, 190px) repeat(${cols.length}, minmax(76px, 1fr))` }}>
        <div role="row" className="contents">
          <div role="columnheader" className="px-1 text-ui-2xs font-bold uppercase tracking-[0.08em] text-muted-foreground">Expense type</div>
          {cols.map((c) => (
            <div key={c} role="columnheader" className="px-1 text-center text-ui-2xs font-semibold leading-tight text-muted-foreground" title={c}>{c.replace(/_/g, " ")}</div>
          ))}
        </div>
        {rows.map((r) => (
          <div key={r} role="row" className="contents">
            <div role="rowheader" className="flex items-center truncate px-1 text-ui-xs font-semibold" title={r}>{r}</div>
            {cols.map((c) => {
              const cell = cells.get(`${r}\u0000${c}`);
              const n = cell?.count ?? 0;
              const a = n > 0 && max > 0 ? 0.12 + 0.78 * (n / max) : 0;
              const label = `${r} × ${c.replace(/_/g, " ")}: ${int(n)} ${n === 1 ? "entry" : "entries"}, ${usd(cell?.spend_usd ?? 0)}`;
              return (
                <Tooltip key={c} content={<span><b>{r}</b> · {c.replace(/_/g, " ")}<br />{int(n)} {n === 1 ? "entry" : "entries"} · {usd(cell?.spend_usd ?? 0)}</span>} side="top" className="w-full">
                  <div role="cell" tabIndex={0} aria-label={label} data-testid="heat-cell" data-count={n}
                    className="num grid h-9 w-full place-items-center rounded-md border border-border/50 text-ui-xs font-semibold outline-none focus:ring-2 focus:ring-ring/50"
                    style={{ background: n > 0 ? `hsl(var(--destructive) / ${a.toFixed(3)})` : "hsl(var(--muted) / 0.35)", color: a > 0.55 ? "hsl(0 0% 100%)" : undefined }}>
                    {n > 0 ? int(n) : ""}
                  </div>
                </Tooltip>
              );
            })}
          </div>
        ))}
      </div>
      <div className="mt-2 flex items-center gap-2 text-ui-2xs text-muted-foreground">
        <span>fewer</span>
        <span className="h-2 w-28 rounded-full" style={{ background: "linear-gradient(90deg, hsl(var(--destructive) / 0.12), hsl(var(--destructive) / 0.9))" }} aria-hidden />
        <span>more flagged entries</span>
      </div>
    </div>
  );
}
