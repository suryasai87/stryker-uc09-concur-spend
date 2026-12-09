import { FileSearch, Search, ShieldAlert, X } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { withQuery } from "../../api/client";
import type { ReportsResponse } from "../../api/types";
import { useApi } from "../../api/useApi";
import { Masked } from "../../components/Masked";
import { Card, Chip, EmptyState, ErrorState, Field, Input, PageHeader, PageLoading, Select, TableWrap, td, th } from "../../components/ui";
import { usePageMeta } from "../../context/PageMeta";
import { date, int, usd } from "../../lib/format";
import { statusTone } from "./status";

export default function Reports() {
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const status = params.get("status") ?? "";
  const employeeId = params.get("employee_id") ?? "";
  const [text, setText] = useState(q);
  const ids = { q: useId(), status: useId() };

  // debounce the search box into the URL (the URL is the source of truth, so links and reloads keep the filter)
  useEffect(() => {
    if (text === q) return undefined;
    const t = setTimeout(() => {
      setParams((p) => { const n = new URLSearchParams(p); if (text.trim()) n.set("q", text.trim()); else n.delete("q"); return n; }, { replace: true });
    }, 300);
    return () => clearTimeout(t);
  }, [text, q, setParams]);

  const { data, error, loading, reload } = useApi<ReportsResponse>(withQuery("/api/reports", { q, status, employee_id: employeeId }));
  usePageMeta(data?.meta);

  // status options: every status seen so far, so the list does not shrink while a filter is applied
  const seen = useRef(new Set<string>());
  for (const r of data?.reports ?? []) if (r.approval_status) seen.current.add(r.approval_status);
  if (status) seen.current.add(status);
  const statuses = [...seen.current].sort();
  const piiMasked = data?.meta.pii !== "unmasked";

  const set = (k: string, v: string) => setParams((p) => { const n = new URLSearchParams(p); if (v) n.set(k, v); else n.delete(k); return n; });

  return (
    <div className="space-y-5">
      <PageHeader icon={<FileSearch size={18} aria-hidden />} title="Report Explorer"
        subtitle="Concur expense reports in your org scope (SAE header + entries). Open a report for its entries, allocations, attendees, itemizations and AppZen results." />
      <Card>
        <div className="flex flex-wrap items-end gap-3">
          <Field label="Search" htmlFor={ids.q} className="min-w-[240px] flex-1">
            <div className="relative">
              <Search size={14} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground" aria-hidden />
              <Input id={ids.q} name="q" type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder="Report name, ID or purpose" className="pl-8" />
            </div>
          </Field>
          <Field label="Approval status" htmlFor={ids.status} className="w-[220px]">
            <Select id={ids.status} name="status" value={status} onChange={(e) => set("status", e.target.value)}>
              <option value="">All statuses</option>
              {statuses.map((s) => <option key={s} value={s}>{s}</option>)}
            </Select>
          </Field>
          {employeeId && (
            <span className="mb-1 inline-flex items-center gap-1.5 rounded-full border border-primary/50 bg-primary/12 px-2.5 py-1 text-ui-xs font-semibold text-primary" data-testid="employee-filter">
              Employee {employeeId}
              <button type="button" onClick={() => set("employee_id", "")} aria-label="Clear employee filter" className="rounded-full hover:bg-primary/20"><X size={12} aria-hidden /></button>
            </span>
          )}
        </div>
      </Card>
      {!data && loading ? <PageLoading label="Loading reports" /> : !data ? <ErrorState detail={error?.detail} onRetry={reload} /> : (
        <Card title={`${int(data.reports.length)} report${data.reports.length === 1 ? "" : "s"}`} subtitle={data.meta.scope_label}>
          {data.reports.length ? (
            <TableWrap label="Expense reports">
              <thead>
                <tr>
                  <th className={th}>Report</th><th className={th}>Employee</th><th className={th}>Submitted</th><th className={th}>Approval</th>
                  <th className={th}>Payment</th><th className={`${th} text-right`}>Total</th><th className={`${th} text-right`}>Entries</th>
                  <th className={`${th} text-right`}>High-risk</th><th className={`${th} text-right`}>Days pending</th>
                </tr>
              </thead>
              <tbody>
                {data.reports.map((r) => (
                  <tr key={r.report_id} className="hover:bg-muted/30" data-testid="report-row">
                    <td className={td}>
                      <Link to={`/reports/${encodeURIComponent(r.report_id)}`} className="font-semibold text-primary hover:underline">{r.report_name || r.report_id}</Link>
                      <div className="font-mono text-ui-2xs text-muted-foreground">{r.report_id}</div>
                    </td>
                    <td className={td}><Masked value={r.employee_name} force={piiMasked} field="employee.name" /><div className="font-mono text-ui-2xs text-muted-foreground">{r.employee_id}</div></td>
                    <td className={`${td} whitespace-nowrap`}>{date(r.submit_date)}</td>
                    <td className={td}><Chip tone={statusTone(r.approval_status)}>{r.approval_status}</Chip></td>
                    <td className={td}><Chip tone={statusTone(r.payment_status)}>{r.payment_status}</Chip></td>
                    <td className={`${td} num whitespace-nowrap text-right`}>{usd(r.total_usd)}</td>
                    <td className={`${td} num text-right`}>{int(r.entries)}</td>
                    <td className={`${td} text-right`}>{r.high_risk_entries > 0 ? <Chip tone="destructive" icon={<ShieldAlert size={10} aria-hidden />}>{int(r.high_risk_entries)}</Chip> : <span className="num">0</span>}</td>
                    <td className={`${td} num text-right`}>{r.days_pending === null ? "—" : int(r.days_pending)}</td>
                  </tr>
                ))}
              </tbody>
            </TableWrap>
          ) : <EmptyState title="No reports match" detail="Clear a filter, or this person has no reports in your scope." />}
        </Card>
      )}
    </div>
  );
}
