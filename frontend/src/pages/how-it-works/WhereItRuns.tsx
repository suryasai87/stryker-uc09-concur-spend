import { ExternalLink, Server } from "lucide-react";
import type { PlatformResources } from "../../api/types";
import { useApi } from "../../api/useApi";
import { Card } from "../../components/ui";

type Group = PlatformResources["groups"][number];

function cleanGroups(data: PlatformResources | null): Group[] {
  if (!data || !Array.isArray(data.groups)) return [];
  return data.groups
    .map((g) => ({
      title: typeof g?.title === "string" ? g.title : "",
      items: Array.isArray(g?.items) ? g.items.filter((it) => it && typeof it.label === "string" && typeof it.value === "string" && (it.label || it.value)) : [],
    }))
    .filter((g) => g.title && g.items.length > 0);
}

/** Deep links to every resource this deployment runs on. Renders nothing when the lookup fails or returns no groups. */
export function WhereItRuns() {
  const { data, error } = useApi<PlatformResources>("/api/platform/resources");
  const groups = error ? [] : cleanGroups(data);
  if (!groups.length) return null;
  return (
    <Card testId="where-it-runs" title={<span className="inline-flex items-center gap-2"><Server size={16} className="text-primary" aria-hidden /> Where it runs</span>}
      subtitle="The real workspace objects behind this app. Links open in a new tab; opening one uses your own permissions.">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {groups.map((g) => (
          <div key={g.title} data-testid="where-group">
            <h3 className="mb-1.5 text-ui-2xs font-bold uppercase tracking-[0.12em] text-muted-foreground">{g.title}</h3>
            <ul className="space-y-1">
              {g.items.map((it, i) => (
                <li key={`${it.label}-${i}`} className="flex min-w-0 items-baseline gap-2 text-ui-sm">
                  <span className="shrink-0 text-muted-foreground">{it.label}</span>
                  {it.url ? (
                    <a href={it.url} target="_blank" rel="noreferrer" data-testid="where-link"
                      className="inline-flex min-w-0 items-center gap-1 truncate font-mono text-ui-xs font-medium text-primary hover:underline">
                      <span className="truncate">{it.value}</span><ExternalLink size={11} className="shrink-0" aria-hidden />
                    </a>
                  ) : (
                    <span className="min-w-0 truncate font-mono text-ui-xs" data-testid="where-value">{it.value}</span>
                  )}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </Card>
  );
}
