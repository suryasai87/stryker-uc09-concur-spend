import { History } from "lucide-react";
import type { FindingHistoryResponse } from "../../api/types";
import { useApi } from "../../api/useApi";
import { Chip, EmptyState, ErrorState, SideDrawer, Skeleton } from "../../components/ui";
import { dateTime, usd } from "../../lib/format";
import { findingStatusTone } from "./tones";

export function HistoryDrawer({ entryId, onClose }: { entryId: string | null; onClose: () => void }) {
  const { data, error, loading, reload } = useApi<FindingHistoryResponse>(entryId ? `/api/findings/${encodeURIComponent(entryId)}/history` : null);
  return (
    <SideDrawer open={!!entryId} onClose={onClose} testId="history-drawer" width={480}
      title={<span className="inline-flex items-center gap-2"><History size={16} aria-hidden /> Disposition history</span>}
      subtitle={entryId ? <>Entry <span className="font-mono">{entryId}</span> · from Lakebase</> : undefined}>
      {loading && !data ? <div className="space-y-2">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-16" />)}</div>
        : !data ? <ErrorState detail={error?.detail} onRetry={reload} />
          : data.history.length === 0 ? <EmptyState title="No dispositions yet" detail="Nobody has approved, flagged or recovered this finding." />
            : (
              <ol className="relative space-y-3 border-l border-border pl-4" data-testid="history-list">
                {data.history.map((h) => (
                  <li key={h.id} className="relative">
                    <span className="absolute -left-[21px] top-1.5 h-2.5 w-2.5 rounded-full border-2 border-background bg-primary" aria-hidden />
                    <div className="flex flex-wrap items-center gap-1.5 text-ui-xs">
                      <Chip tone="primary">{h.action}</Chip>
                      <Chip tone={findingStatusTone(h.from_status)}>{h.from_status}</Chip>→<Chip tone={findingStatusTone(h.to_status)}>{h.to_status}</Chip>
                      {h.recovery_amount_usd !== null && <span className="num font-semibold">{usd(h.recovery_amount_usd)}</span>}
                    </div>
                    <p className="mt-1 text-ui-sm">{h.reason}</p>
                    <p className="mt-0.5 text-ui-2xs text-muted-foreground">{h.actor} · {dateTime(h.acted_at)}</p>
                  </li>
                ))}
              </ol>
            )}
    </SideDrawer>
  );
}
