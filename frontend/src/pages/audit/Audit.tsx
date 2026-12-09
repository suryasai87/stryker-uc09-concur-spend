import { AlarmClock, CheckCircle2, Flag, History, ScrollText, Search, Timer, Undo2 } from "lucide-react";
import { useCallback, useEffect, useId, useMemo, useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { apiPost, errorText, withQuery } from "../../api/client";
import type { DispositionAction, DispositionResponse, Finding, FindingsResponse, RunSlaResponse } from "../../api/types";
import { useApi } from "../../api/useApi";
import { Masked } from "../../components/Masked";
import {
  Bar, Button, Card, Chip, EmptyState, ErrorState, Field, InlineAlert, Input, PageHeader, PageLoading, Select, TableWrap, Tooltip, riskTone, td, th,
} from "../../components/ui";
import { usePageMeta } from "../../context/PageMeta";
import { useSession, writeBlockReason } from "../../context/Session";
import { useToast } from "../../context/Toast";
import { date, int, usd } from "../../lib/format";
import { CONFLICT_TEXT, DispositionDialog } from "./DispositionDialog";
import { HistoryDrawer } from "./HistoryDrawer";
import { actionTone, findingStatusTone } from "./tones";

const STATUSES = ["OPEN", "APPROVED", "FLAGGED", "RECOVERY"] as const;
const RISKS = ["HIGH", "MEDIUM", "LOW"] as const;

function ActionButton({ label, icon, variant, disabledReason, onClick, testId }: {
  label: string; icon: ReactNode; variant: "success" | "primary" | "danger" | "outline"; disabledReason: string | null; onClick: () => void; testId: string;
}) {
  const btn = (
    <Button size="sm" variant={variant} icon={icon} disabled={!!disabledReason} onClick={onClick} data-testid={testId}
      aria-label={disabledReason ? `${label} (unavailable: ${disabledReason})` : label}>{label}</Button>
  );
  // one stable structure whether or not the action is allowed (so the button is never remounted when access resolves)
  return <Tooltip content={disabledReason} side="top"><span tabIndex={disabledReason ? 0 : undefined} className="inline-flex">{btn}</span></Tooltip>;
}

export default function Audit() {
  const [params, setParams] = useSearchParams();
  const status = params.get("status") ?? "";
  const risk = params.get("risk") ?? "";
  const [q, setQ] = useState(params.get("entry_id") ?? "");
  const ids = { status: useId(), risk: useId(), q: useId() };
  const session = useSession();
  const toast = useToast();
  const blocked = writeBlockReason(session, ["appzen_reviewer", "admin"], "act on findings");

  const { data, error, loading, reload } = useApi<FindingsResponse>(withQuery("/api/findings", { status, risk }));
  usePageMeta(data?.meta);

  const [patched, setPatched] = useState<Record<string, Finding>>({});
  useEffect(() => { setPatched({}); }, [data]);
  const [dialog, setDialog] = useState<{ finding: Finding; action: DispositionAction } | null>(null);
  const [historyFor, setHistoryFor] = useState<string | null>(null);
  const [conflict, setConflict] = useState(false);
  const [sla, setSla] = useState<RunSlaResponse | null>(null);
  const [slaBusy, setSlaBusy] = useState(false);
  const [slaError, setSlaError] = useState<string | null>(null);

  const rows = useMemo(() => {
    const list = (data?.findings ?? []).map((f) => patched[f.entry_id] ?? f);
    const needle = q.trim().toLowerCase();
    if (!needle) return list;
    return list.filter((f) => [f.entry_id, f.report_id, f.employee_id, f.employee_name, f.vendor_name, f.expense_type, ...f.flags].some((v) => String(v ?? "").toLowerCase().includes(needle)));
  }, [data, patched, q]);

  const set = (k: string, v: string) => setParams((p) => { const n = new URLSearchParams(p); if (v) n.set(k, v); else n.delete(k); return n; });

  const onDone = useCallback((r: DispositionResponse, action: DispositionAction) => {
    setDialog(null);
    setConflict(false);
    setPatched((p) => ({ ...p, [r.finding.entry_id]: r.finding }));
    toast("success", `${action === "APPROVE" ? "Approved" : action === "FLAG" ? "Flagged" : "Recovery queued for"} ${r.finding.entry_id}${r.outbox_id !== null ? " · notice queued in the outbox" : ""}`);
  }, [toast]);

  const onConflict = useCallback(() => {
    setDialog(null);
    setConflict(true);
    toast("info", CONFLICT_TEXT);
    reload();
  }, [reload, toast]);

  async function runSla() {
    setSlaBusy(true);
    setSlaError(null);
    try {
      const r = await apiPost<RunSlaResponse>("/api/findings/run-sla", {});
      setSla(r);
      toast("success", `SLA check: ${r.evaluated} evaluated, ${r.breached} breached, ${r.created} notice${r.created === 1 ? "" : "s"} created`);
      reload();
    } catch (e) {
      setSlaError(errorText(e));
    } finally {
      setSlaBusy(false);
    }
  }

  const maxScore = 100;
  const piiMasked = data?.meta.pii !== "unmasked";

  return (
    <div className="space-y-5">
      <PageHeader icon={<ScrollText size={18} aria-hidden />} title="AppZen Audit Queue"
        subtitle="AppZen risk findings on entries in your scope. Reviewers approve, flag or recover; every disposition is versioned in Lakebase and recovery notices go to the outbox."
        actions={(
          <ActionButton label="Run SLA check" icon={<AlarmClock size={13} aria-hidden />} variant="outline" disabledReason={blocked}
            onClick={() => void runSla()} testId="run-sla" />
        )} />

      {conflict && <InlineAlert tone="warning" testId="conflict-alert">{CONFLICT_TEXT}: the queue now shows the latest version. Review it and try again.</InlineAlert>}
      {blocked && !(session.meLoading && !session.me) && <InlineAlert tone="info" testId="readonly-alert">{blocked}</InlineAlert>}
      {slaBusy && <InlineAlert tone="info">Running the SLA check…</InlineAlert>}
      {slaError && <InlineAlert tone="destructive" testId="sla-error">{slaError}</InlineAlert>}
      {sla && (
        <Card title="SLA check result" testId="sla-result" actions={<Button size="sm" variant="ghost" onClick={() => setSla(null)}>Dismiss</Button>}>
          <div className="flex flex-wrap gap-4 text-ui-sm">
            <span><b className="num">{int(sla.evaluated)}</b> evaluated</span>
            <span><b className="num text-destructive">{int(sla.breached)}</b> breached</span>
            <span><b className="num text-primary">{int(sla.created)}</b> reminders / escalations created</span>
          </div>
          {sla.messages.length > 0 && (
            <ul className="mt-3 space-y-1.5">
              {sla.messages.map((m) => (
                <li key={m.id} className="flex flex-wrap items-center gap-2 text-ui-xs">
                  <Chip tone={m.kind === "ESCALATION" ? "destructive" : m.kind === "REMINDER" ? "warning" : "info"}>{m.kind}</Chip>
                  <Chip>{m.channel}</Chip><span className="font-medium">{m.subject}</span><span className="text-muted-foreground">→ {m.recipient}</span>
                  <Chip tone={m.status === "FAILED" ? "destructive" : m.status === "SENT" ? "success" : "warning"}>{m.status}</Chip>
                </li>
              ))}
            </ul>
          )}
          <Link to="/outbox" className="mt-2 inline-block text-ui-xs font-semibold text-primary hover:underline">Open the outbox →</Link>
        </Card>
      )}

      <Card>
        <div className="flex flex-wrap items-end gap-3">
          <Field label="Search" htmlFor={ids.q} className="min-w-[220px] flex-1">
            <div className="relative">
              <Search size={14} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground" aria-hidden />
              <Input id={ids.q} name="q" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Entry, report, vendor, flag" className="pl-8" />
            </div>
          </Field>
          <Field label="Status" htmlFor={ids.status} className="w-[180px]">
            <Select id={ids.status} name="status" value={status} onChange={(e) => set("status", e.target.value)}>
              <option value="">All statuses</option>
              {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
            </Select>
          </Field>
          <Field label="Risk" htmlFor={ids.risk} className="w-[160px]">
            <Select id={ids.risk} name="risk" value={risk} onChange={(e) => set("risk", e.target.value)}>
              <option value="">All risk levels</option>
              {RISKS.map((s) => <option key={s} value={s}>{s}</option>)}
            </Select>
          </Field>
        </div>
        {data && data.sla_rules.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-2 text-ui-xs" data-testid="sla-rules">
            <span className="inline-flex items-center gap-1 font-semibold text-muted-foreground"><Timer size={13} aria-hidden /> SLA rules</span>
            {data.sla_rules.map((r) => (
              <span key={r.risk_level} className="inline-flex items-center gap-1.5 rounded-full border border-border px-2 py-0.5">
                <Chip tone={riskTone(r.risk_level)}>{r.risk_level}</Chip><span className="num">{r.sla_days} days</span><span className="text-muted-foreground">then {r.action}</span>
              </span>
            ))}
          </div>
        )}
      </Card>

      {!data && loading ? <PageLoading label="Loading findings" /> : !data ? <ErrorState detail={error?.detail} onRetry={reload} /> : (
        <Card title={`${int(rows.length)} finding${rows.length === 1 ? "" : "s"}`} subtitle={data.meta.scope_label}>
          {rows.length ? (
            <TableWrap label="AppZen findings">
              <thead>
                <tr>
                  <th className={th}>Entry</th><th className={th}>Employee</th><th className={th}>Expense</th><th className={`${th} text-right`}>Amount</th>
                  <th className={th}>Risk</th><th className={th}>Flags</th><th className={th}>AppZen says</th><th className={th}>Status</th>
                  <th className={th}>Age vs SLA</th><th className={th}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((f) => (
                  <tr key={f.entry_id} className="hover:bg-muted/30" data-testid={`finding-${f.entry_id}`}>
                    <td className={td}>
                      <div className="font-mono text-ui-xs font-semibold">{f.entry_id}</div>
                      <Link to={`/reports/${encodeURIComponent(f.report_id)}`} className="font-mono text-ui-2xs text-primary hover:underline">{f.report_id}</Link>
                    </td>
                    <td className={td}><Masked value={f.employee_name} force={piiMasked} field="employee.name" /></td>
                    <td className={td}>
                      <div className="font-medium">{f.expense_type}</div>
                      <div className="text-ui-2xs text-muted-foreground">{f.vendor_name} · {date(f.transaction_date)}</div>
                    </td>
                    <td className={`${td} num whitespace-nowrap text-right`}>
                      {usd(f.amount_usd)}
                      {f.potential_recovery_usd > 0 && <div className="text-ui-2xs text-muted-foreground">recover {usd(f.potential_recovery_usd)}</div>}
                    </td>
                    <td className={`${td} min-w-[120px]`}>
                      <div className="flex items-center gap-1.5"><Chip tone={riskTone(f.risk_level)}>{f.risk_level}</Chip><span className="num text-ui-xs">{Math.round(f.risk_score)}</span></div>
                      <Bar className="mt-1" value={f.risk_score} max={maxScore} tone={riskTone(f.risk_level)} label={`Risk score ${Math.round(f.risk_score)} of ${maxScore}`} />
                    </td>
                    <td className={`${td} max-w-[220px]`} title={f.flag_details}>
                      <div className="flex flex-wrap gap-1">{f.flags.map((x) => <Chip key={x} tone="warning">{x.replace(/_/g, " ")}</Chip>)}</div>
                    </td>
                    <td className={td}><Chip tone={actionTone(f.recommended_action)}>{f.recommended_action}</Chip></td>
                    <td className={td}>
                      <Chip tone={findingStatusTone(f.status)} testId={`status-${f.entry_id}`}>{f.status}</Chip>
                      {f.reviewer && <div className="mt-0.5 max-w-[160px] truncate text-ui-2xs text-muted-foreground" title={f.reason ?? undefined}>{f.reviewer}</div>}
                      {f.recovery_amount_usd !== null && <div className="num text-ui-2xs text-destructive">{usd(f.recovery_amount_usd)}</div>}
                    </td>
                    <td className={`${td} whitespace-nowrap`}>
                      <span className="num text-ui-xs">{int(f.age_days)} / {int(f.sla_days)} d</span>
                      {f.sla_breached && <div><Chip tone="destructive" className="mt-0.5" testId="sla-breached">SLA breached</Chip></div>}
                    </td>
                    <td className={td}>
                      <div className="flex flex-wrap gap-1">
                        <ActionButton label="Approve" icon={<CheckCircle2 size={12} aria-hidden />} variant="success" disabledReason={blocked}
                          onClick={() => setDialog({ finding: f, action: "APPROVE" })} testId={`approve-${f.entry_id}`} />
                        <ActionButton label="Flag" icon={<Flag size={12} aria-hidden />} variant="primary" disabledReason={blocked}
                          onClick={() => setDialog({ finding: f, action: "FLAG" })} testId={`flag-${f.entry_id}`} />
                        <ActionButton label="Recover" icon={<Undo2 size={12} aria-hidden />} variant="danger" disabledReason={blocked}
                          onClick={() => setDialog({ finding: f, action: "RECOVER" })} testId={`recover-${f.entry_id}`} />
                        <Button size="sm" variant="ghost" icon={<History size={12} aria-hidden />} onClick={() => setHistoryFor(f.entry_id)} data-testid={`history-${f.entry_id}`}>History</Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </TableWrap>
          ) : <EmptyState title="No findings match" detail="Nothing in your scope for these filters." />}
        </Card>
      )}

      <DispositionDialog finding={dialog?.finding ?? null} action={dialog?.action ?? null} onClose={() => setDialog(null)} onDone={onDone} onConflict={onConflict} />
      <HistoryDrawer entryId={historyFor} onClose={() => setHistoryFor(null)} />
    </div>
  );
}
