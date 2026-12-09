import { Database, FlaskConical, Lock, LockOpen, ShieldCheck, UserRoundSearch } from "lucide-react";
import type { Meta } from "../api/types";
import { dateTime } from "../lib/format";
import { Tooltip, cx, type Tone } from "./ui";

const SOURCE_LABEL: Record<Meta["source"], string> = {
  uc: "Unity Catalog",
  lakebase: "Lakebase",
  "uc+lakebase": "Unity Catalog + Lakebase",
  synthetic: "Synthetic",
};

export interface PillState { tone: Tone; label: string; kind: "obo" | "app_rule" | "view_as" | "synthetic" }

/** Amber "Synthetic" wins whenever the data is synthetic; otherwise the row-security mode decides the colour. */
export function pillState(meta: Meta, personaName?: string | null): PillState {
  if (meta.source === "synthetic" || meta.mode === "synthetic") return { tone: "warning", label: "Synthetic", kind: "synthetic" };
  const src = SOURCE_LABEL[meta.source] ?? "Unity Catalog";
  if (meta.mode === "view_as") return { tone: "violet", label: `Viewing as ${personaName || "employee"}`, kind: "view_as" };
  if (meta.mode === "app_rule") return { tone: "info", label: `${src} · app rule`, kind: "app_rule" };
  return { tone: "success", label: `${src} · as you (OBO)`, kind: "obo" };
}

const PILL_TONE: Record<string, string> = {
  success: "border-success/45 bg-success/12 text-success",
  info: "border-info/45 bg-info/12 text-info",
  violet: "border-violet/45 bg-violet/12 text-violet",
  warning: "border-warning/55 bg-warning/16 text-warning",
};

const ICON = { obo: ShieldCheck, app_rule: Database, view_as: UserRoundSearch, synthetic: FlaskConical };

/** Where this page's data came from and how row-level security was applied (tooltip: note, scope, PII). */
export function SourcePill({ meta, personaName, compact }: { meta: Meta | null | undefined; personaName?: string | null; compact?: boolean }) {
  if (!meta) return null;
  const st = pillState(meta, personaName);
  const Icon = ICON[st.kind];
  return (
    <Tooltip testId="source-pill-tooltip" content={(
      <span className="block space-y-1">
        <span className="block font-semibold">{st.label}</span>
        {meta.note && <span className="block">{meta.note}</span>}
        <span className="block"><b>Scope:</b> {meta.scope_label || "—"}</span>
        <span className="block"><b>PII:</b> {meta.pii === "unmasked" ? "unmasked (PII_UNMASK)" : "masked by Unity Catalog column masks"}</span>
        <span className="block text-muted-foreground">As of {dateTime(meta.as_of)}</span>
      </span>
    )}>
      <span tabIndex={0} data-testid="source-pill" data-kind={st.kind} data-tone={st.tone}
        className={cx("inline-flex max-w-[260px] items-center gap-1.5 truncate rounded-full border px-2.5 py-0.5 text-ui-xs font-semibold outline-none", PILL_TONE[st.tone])}>
        <Icon size={13} className="shrink-0" aria-hidden />
        <span className={cx("truncate", compact && "max-w-[140px]")}>{st.label}</span>
      </span>
    </Tooltip>
  );
}

/** "PII masked by UC" (lock) or "PII unmasked · PII_UNMASK". */
export function PiiBadge({ meta }: { meta: Meta | null | undefined }) {
  if (!meta) return null;
  const unmasked = meta.pii === "unmasked";
  return (
    <span data-testid="pii-badge" data-pii={meta.pii}
      title={unmasked ? "Unity Catalog returned clear PII because you hold the PII_UNMASK entitlement" : "Unity Catalog column masks hide names, emails, national IDs, bank accounts, addresses, card numbers and NPIs"}
      className={cx("inline-flex items-center gap-1 whitespace-nowrap rounded-full border px-2 py-0.5 text-ui-xs font-semibold",
        unmasked ? "border-destructive/45 bg-destructive/12 text-destructive" : "border-border bg-muted text-foreground/85")}>
      {unmasked ? <LockOpen size={12} aria-hidden /> : <Lock size={12} className="text-warning" aria-hidden />}
      {unmasked ? "PII unmasked · PII_UNMASK" : "PII masked by UC"}
    </span>
  );
}
