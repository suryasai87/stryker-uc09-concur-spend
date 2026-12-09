import { ArrowLeft, ChevronDown, ChevronRight, CreditCard, FileText, HeartPulse, Lock, ShieldOff, Sparkles, UserRound } from "lucide-react";
import { Fragment, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import type { ReportDetail as ReportDetailData, ReportEntry } from "../../api/types";
import { useApi } from "../../api/useApi";
import { Masked } from "../../components/Masked";
import { Card, Chip, EmptyState, ErrorState, InlineAlert, PageHeader, PageLoading, TableWrap, cx, riskTone, td, th } from "../../components/ui";
import { usePageMeta } from "../../context/PageMeta";
import { date, int, usd } from "../../lib/format";
import { statusTone } from "./status";

export const PII_NOTICE = "PII is masked by Unity Catalog column masks; only principals with the PII_UNMASK entitlement see clear values (the app never unmasks)";

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-ui-2xs font-semibold uppercase tracking-[0.08em] text-muted-foreground">{label}</dt>
      <dd className="mt-0.5 break-words text-ui-sm">{children}</dd>
    </div>
  );
}

function money(amount: number, currency: string) {
  try {
    return new Intl.NumberFormat("en-US", { style: "currency", currency: currency || "USD", minimumFractionDigits: 2 }).format(amount);
  } catch {
    return `${amount.toFixed(2)} ${currency}`;
  }
}

function EntryDetail({ e, mf }: { e: ReportEntry; mf: string[] }) {
  return (
    <div className="grid gap-4 p-3 lg:grid-cols-3" data-testid={`entry-detail-${e.entry_id}`}>
      <div className="space-y-2 lg:col-span-3">
        <div className="text-ui-xs"><span className="text-muted-foreground">Business purpose: </span>{e.business_purpose || "—"}</div>
        {e.appzen && (
          <div className="flex flex-wrap items-center gap-1.5 text-ui-xs">
            <Sparkles size={13} className="text-primary" aria-hidden /><span className="text-muted-foreground">AppZen recommends</span>
            <Chip tone={e.appzen.recommended_action === "RECOVER" ? "destructive" : e.appzen.recommended_action === "REVIEW" ? "warning" : "success"}>{e.appzen.recommended_action}</Chip>
            {e.appzen.flags.map((f) => <Chip key={f} tone="warning">{f.replace(/_/g, " ")}</Chip>)}
          </div>
        )}
      </div>
      <div>
        <h4 className="mb-1.5 text-ui-2xs font-bold uppercase tracking-[0.1em] text-muted-foreground">Allocations</h4>
        {e.allocations.length ? (
          <ul className="space-y-1 text-ui-xs">
            {e.allocations.map((a) => (
              <li key={a.allocation_id} className="flex items-baseline justify-between gap-2 rounded border border-border/60 px-2 py-1">
                <span className="min-w-0 truncate">{a.cost_center_name} <span className="font-mono text-muted-foreground">{a.cost_center_id}</span></span>
                <span className="num shrink-0">{a.pct}% · {usd(a.amount_usd)}</span>
              </li>
            ))}
          </ul>
        ) : <p className="text-ui-xs text-muted-foreground">Not split (100% to the employee's cost centre).</p>}
      </div>
      <div>
        <h4 className="mb-1.5 text-ui-2xs font-bold uppercase tracking-[0.1em] text-muted-foreground">Attendees (Concur ADE)</h4>
        {e.attendees.length ? (
          <ul className="space-y-1 text-ui-xs" data-testid="attendees">
            {e.attendees.map((a, i) => (
              <li key={`${a.attendee_name}-${i}`} className="rounded border border-border/60 px-2 py-1">
                <div className="flex flex-wrap items-center gap-1.5">
                  <Masked value={a.attendee_name} field="attendees.attendee_name" maskedFields={mf} />
                  {a.is_hcp && <Chip tone="teal" icon={<HeartPulse size={10} aria-hidden />} testId="hcp-badge">HCP</Chip>}
                  <span className="text-muted-foreground">{a.attendee_type}</span>
                  <span className="num ml-auto">{usd(a.amount_usd)}</span>
                </div>
                <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-muted-foreground">
                  <span>{a.institution || "—"}</span>
                  {a.npi !== null && <span className="inline-flex items-center gap-1">NPI <Masked value={a.npi} field="attendees.npi" maskedFields={mf} /></span>}
                </div>
              </li>
            ))}
          </ul>
        ) : <p className="text-ui-xs text-muted-foreground">No attendees.</p>}
      </div>
      <div>
        <h4 className="mb-1.5 text-ui-2xs font-bold uppercase tracking-[0.1em] text-muted-foreground">Itemizations (Concur DDS)</h4>
        {e.itemizations.length ? (
          <ul className="space-y-1 text-ui-xs" data-testid="itemizations">
            {e.itemizations.map((it, i) => (
              <li key={`${it.itemization_type}-${i}`} data-personal={it.is_personal}
                className={cx("flex items-center justify-between gap-2 rounded border px-2 py-1", it.is_personal ? "border-warning/60 bg-warning/12" : "border-border/60")}>
                <span className="flex items-center gap-1.5">{it.itemization_type}{it.is_personal && <Chip tone="warning">personal</Chip>}</span>
                <span className="num">{money(it.amount, e.transaction_currency)}</span>
              </li>
            ))}
          </ul>
        ) : <p className="text-ui-xs text-muted-foreground">No itemizations.</p>}
      </div>
    </div>
  );
}

export default function ReportDetail() {
  const { reportId = "" } = useParams();
  const { data, error, loading, reload } = useApi<ReportDetailData>(`/api/reports/${encodeURIComponent(reportId)}`);
  usePageMeta(data?.meta);
  const [open, setOpen] = useState<Set<string>>(new Set());

  const back = <Link to="/reports" className="inline-flex items-center gap-1.5 text-ui-sm font-semibold text-primary hover:underline"><ArrowLeft size={14} aria-hidden /> All reports</Link>;
  if (!data && loading) return <PageLoading label="Loading report" />;
  if (!data && error?.status === 404) {
    return (
      <div className="space-y-4">
        {back}
        <div data-testid="not-in-scope">
          <EmptyState icon={<ShieldOff size={18} aria-hidden />} title="Not in your org scope"
            detail={<>Report <code className="font-mono">{reportId}</code> belongs to someone outside your Workday org. The Unity Catalog row filter returned nothing, so there is nothing to show.</>} />
        </div>
      </div>
    );
  }
  if (!data) return <div className="space-y-4">{back}<ErrorState detail={error?.detail} onRetry={reload} /></div>;

  const { report: r, employee: emp, entries } = data;
  const mf = data.masked_fields ?? [];
  const piiMasked = data.meta.pii === "masked";
  const toggle = (id: string) => setOpen((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });

  return (
    <div className="space-y-5">
      {back}
      <PageHeader icon={<FileText size={18} aria-hidden />} title={r.report_name || r.report_id}
        subtitle={<><span className="font-mono">{r.report_id}</span> · submitted {date(r.submit_date)} · {r.purpose}</>}
        actions={<><Chip tone={statusTone(r.approval_status)}>{r.approval_status}</Chip><Chip tone={statusTone(r.payment_status)}>{r.payment_status}</Chip></>} />

      <InlineAlert tone="info" icon={<Lock size={15} className="mt-0.5 shrink-0" aria-hidden />} testId="pii-notice">{PII_NOTICE}</InlineAlert>

      <div className="grid gap-4 xl:grid-cols-3">
        <Card title="Report" className="xl:col-span-2">
          <dl className="grid grid-cols-2 gap-x-6 gap-y-3 md:grid-cols-3">
            <Fact label="Total"><span className="num font-semibold">{usd(r.total_usd)}</span> <span className="text-muted-foreground">({r.currency})</span></Fact>
            <Fact label="Entries"><span className="num">{int(r.entries)}</span></Fact>
            <Fact label="High-risk entries">{r.high_risk_entries > 0 ? <Chip tone="destructive">{int(r.high_risk_entries)}</Chip> : "0"}</Fact>
            <Fact label="Policy">{r.policy_name}</Fact>
            <Fact label="Approver"><Masked value={r.approver_name} field="report.approver_name" maskedFields={mf} /></Fact>
            <Fact label="Days pending"><span className="num">{r.days_pending === null ? "—" : int(r.days_pending)}</span></Fact>
            <Fact label="SAE batch"><span className="font-mono text-ui-xs">{r.sae_batch_id}</span></Fact>
            <Fact label="Purpose">{r.purpose}</Fact>
          </dl>
        </Card>
        <Card title={<span className="inline-flex items-center gap-2"><UserRound size={15} aria-hidden /> Employee (Workday)</span>} testId="employee-card">
          <dl className="grid gap-3">
            <Fact label="Name"><Masked value={emp.name} field="employee.name" maskedFields={mf} force={piiMasked} /></Fact>
            <Fact label="Work email"><Masked value={emp.work_email} field="employee.work_email" maskedFields={mf} /></Fact>
            <Fact label="National ID"><Masked value={emp.national_id} field="employee.national_id" maskedFields={mf} /></Fact>
            <Fact label="Bank account"><Masked value={emp.bank_account} field="employee.bank_account" maskedFields={mf} /></Fact>
            <Fact label="Home address"><Masked value={emp.home_address} field="employee.home_address" maskedFields={mf} /></Fact>
            <Fact label="Role">{emp.job_title} · {emp.level_label}</Fact>
            <Fact label="Org · cost centre">{emp.org_name} · <span className="font-mono">{emp.cost_center_id}</span> · {emp.country}</Fact>
          </dl>
        </Card>
      </div>

      <Card title="Entries" subtitle="Expand a row for allocations (SAE), attendees (ADE) and itemizations (DDS)." testId="entries">
        {entries.length ? (
          <TableWrap label="Report entries">
            <thead>
              <tr>
                <th className={th}><span className="sr-only">Expand</span></th><th className={th}>Date</th><th className={th}>Expense type</th><th className={th}>Vendor</th>
                <th className={`${th} text-right`}>Amount</th><th className={`${th} text-right`}>USD</th><th className={th}>Payment</th><th className={th}>Card</th>
                <th className={th}>Receipt</th><th className={th}>AppZen</th>
              </tr>
            </thead>
            <tbody>
              {entries.map((e) => {
                const isOpen = open.has(e.entry_id);
                const hasHcp = e.attendees.some((a) => a.is_hcp);
                return (
                  <Fragment key={e.entry_id}>
                    <tr className={cx("hover:bg-muted/30", isOpen && "bg-muted/25")} data-testid="entry-row">
                      <td className={td}>
                        <button type="button" onClick={() => toggle(e.entry_id)} aria-expanded={isOpen} aria-label={`${isOpen ? "Hide" : "Show"} details of entry ${e.entry_id}`}
                          className="grid h-6 w-6 place-items-center rounded text-muted-foreground hover:bg-muted hover:text-foreground">
                          {isOpen ? <ChevronDown size={14} aria-hidden /> : <ChevronRight size={14} aria-hidden />}
                        </button>
                      </td>
                      <td className={`${td} whitespace-nowrap`}>{date(e.transaction_date)}</td>
                      <td className={td}>
                        <span className="font-medium">{e.expense_type}</span>
                        {hasHcp && <Chip tone="teal" className="ml-1.5" icon={<HeartPulse size={10} aria-hidden />}>HCP</Chip>}
                      </td>
                      <td className={td}>{e.vendor_name}<div className="text-ui-2xs text-muted-foreground">{e.vendor_city}, {e.vendor_country}</div></td>
                      <td className={`${td} num whitespace-nowrap text-right`}>{money(e.transaction_amount, e.transaction_currency)}</td>
                      <td className={`${td} num whitespace-nowrap text-right`}>{usd(e.amount_usd)}</td>
                      <td className={td}>{e.payment_type}</td>
                      <td className={td}>{e.card_last4 ? <span className="inline-flex items-center gap-1"><CreditCard size={12} className="text-muted-foreground" aria-hidden /><Masked value={e.card_last4} field="entries.card_last4" maskedFields={mf} /></span> : <span className="text-muted-foreground">—</span>}</td>
                      <td className={td}><Chip tone={/missing|none|no /i.test(e.receipt_status) ? "warning" : "neutral"}>{e.receipt_status}</Chip></td>
                      <td className={td}>
                        {e.appzen ? (
                          <div className="flex flex-wrap items-center gap-1">
                            <Chip tone={riskTone(e.appzen.risk_level)} testId="risk-chip">{e.appzen.risk_level} · {Math.round(e.appzen.risk_score)}</Chip>
                            {e.appzen.flags.slice(0, 2).map((f) => <Chip key={f} tone="warning">{f.replace(/_/g, " ")}</Chip>)}
                            {e.appzen.flags.length > 2 && <Chip>+{e.appzen.flags.length - 2}</Chip>}
                          </div>
                        ) : <span className="text-ui-xs text-muted-foreground">not audited</span>}
                      </td>
                    </tr>
                    {isOpen && (
                      <tr><td colSpan={10} className="border-b border-border/60 bg-background/40 p-0"><EntryDetail e={e} mf={mf} /></td></tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </TableWrap>
        ) : <EmptyState title="No entries" />}
      </Card>
    </div>
  );
}
