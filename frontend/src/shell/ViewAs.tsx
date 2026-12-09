import { LogOut, UserRoundSearch } from "lucide-react";
import { useId } from "react";
import type { Worker } from "../api/types";
import { Button, cx } from "../components/ui";
import { useSession } from "../context/Session";

export function personaLabel(p: Worker): string {
  const n = p.reportee_count ?? 0;
  return `${p.name} · ${p.job_title} · ${p.level_label} · ${n} reportee${n === 1 ? "" : "s"}${p.is_deployer ? " (you)" : ""}`;
}

/** Admin-only "View as employee" switcher: a native, labelled <select> + an "Exit view as" button. */
export function ViewAsSwitcher({ className }: { className?: string }) {
  const s = useSession();
  const id = useId();
  if (!s.me?.can_view_as) return null;
  const current = s.viewAs ?? "";
  const known = s.personas.some((p) => p.worker_id === current);
  return (
    <div className={cx("flex items-center gap-1.5", className)} data-testid="view-as-switcher">
      <label htmlFor={id} className="flex items-center gap-1 text-ui-xs font-semibold text-muted-foreground">
        <UserRoundSearch size={14} aria-hidden /> <span className="hidden xl:inline">View as employee</span><span className="sr-only xl:hidden">View as employee</span>
      </label>
      <select id={id} name="view_as" value={current} disabled={s.personasLoading && !s.personas.length}
        onChange={(e) => s.setViewAs(e.target.value || null)}
        className={cx("max-w-[220px] rounded-md border bg-background/60 px-2 py-1 text-ui-xs outline-none focus:border-ring xl:max-w-[300px]",
          current ? "border-violet/60 text-violet" : "border-input")}>
        <option value="">{s.personasLoading && !s.personas.length ? "Loading personas…" : "Myself (no view as)"}</option>
        {current && !known && <option value={current}>{s.viewAsWorker ? personaLabel(s.viewAsWorker) : current}</option>}
        {s.personas.map((p) => <option key={p.worker_id} value={p.worker_id}>{personaLabel(p)}</option>)}
      </select>
      {current && (
        <Button size="sm" variant="outline" icon={<LogOut size={12} aria-hidden />} onClick={() => s.setViewAs(null)} data-testid="exit-view-as">
          Exit view as
        </Button>
      )}
    </div>
  );
}

export function ViewAsBanner() {
  const s = useSession();
  if (!s.isViewingAs) return null;
  const w = s.viewAsWorker;
  const who = w ? `${w.name} (${w.job_title})` : s.viewAs;
  return (
    <div role="status" data-testid="view-as-banner"
      className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-violet/40 bg-violet/14 px-4 py-1.5 text-ui-xs text-foreground md:px-6">
      <UserRoundSearch size={14} className="shrink-0 text-violet" aria-hidden />
      <span className="min-w-0 flex-1">
        <b className="font-semibold text-violet">Viewing as {who}</b> — read-only, PII always masked; the same org-hierarchy rule as the UC row filter is applied server-side
      </span>
      <button type="button" onClick={() => s.setViewAs(null)} className="font-semibold text-violet underline-offset-2 hover:underline">Exit view as</button>
    </div>
  );
}
