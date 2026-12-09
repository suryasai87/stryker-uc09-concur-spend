import { AlertTriangle, BadgeDollarSign, Clock4, CreditCard, FileText, HeartPulse, LayoutDashboard, ListChecks, Receipt, ShieldAlert } from "lucide-react";
import type { ReactElement } from "react";
import { Link } from "react-router-dom";
import {
  Area, Bar, BarChart, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip as RTooltip, XAxis, YAxis,
} from "recharts";
import type { Overview as OverviewData } from "../../api/types";
import { useApi } from "../../api/useApi";
import { C, axisProps, tooltipProps } from "../../components/charts";
import { Kpi } from "../../components/Kpi";
import { Masked } from "../../components/Masked";
import { Card, Chip, EmptyState, ErrorState, PageHeader, PageLoading, TableWrap, severityTone, td, th } from "../../components/ui";
import { usePageMeta } from "../../context/PageMeta";
import { int, month, pct, usd, usdCompact } from "../../lib/format";
import { RiskHeatmap } from "./RiskHeatmap";

const money = (v: unknown) => usd(typeof v === "number" ? v : Number(v));

function ChartBox({ children, height = 260 }: { children: ReactElement; height?: number }) {
  return <div style={{ width: "100%", height }}><ResponsiveContainer width="100%" height="100%">{children}</ResponsiveContainer></div>;
}

export default function Overview() {
  const { data, error, loading, reload } = useApi<OverviewData>("/api/overview");
  usePageMeta(data?.meta);
  if (!data && loading) return <PageLoading label="Loading spend overview" />;
  if (!data) return <ErrorState detail={error?.detail} onRetry={reload} />;
  const k = data.kpis;
  const piiMasked = data.meta.pii === "masked";
  const ccData = data.by_cost_center.map((c) => ({ ...c, label: c.cost_center_name || c.cost_center_id }));

  return (
    <div className="space-y-5">
      <PageHeader icon={<LayoutDashboard size={18} aria-hidden />} title="Spend Overview"
        subtitle={<>Concur spend in your scope: <b className="text-foreground">{data.meta.scope_label}</b>. Every number below already passed the Unity Catalog org-hierarchy row filter.</>} />

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5" data-testid="kpis">
        <Kpi testId="kpi-total" label="Total spend" value={usdCompact(k.total_spend_usd)} sub={`${int(k.employees_with_spend)} employees with spend`} icon={<BadgeDollarSign size={16} aria-hidden />} />
        <Kpi testId="kpi-reports" label="Reports" value={int(k.reports)} sub={`${int(k.entries)} entries`} icon={<FileText size={16} aria-hidden />} tone="info" delay={0.03} />
        <Kpi testId="kpi-entries" label="Entries" value={int(k.entries)} sub="expense lines in scope" icon={<Receipt size={16} aria-hidden />} tone="info" delay={0.06} />
        <Kpi testId="kpi-avg" label="Avg per report" value={usdCompact(k.avg_per_report_usd)} sub={usd(k.avg_per_report_usd)} icon={<ListChecks size={16} aria-hidden />} tone="neutral" delay={0.09} />
        <Kpi testId="kpi-hcp" label="HCP spend" value={usdCompact(k.hcp_spend_usd)} sub={`${int(k.hcp_interactions)} HCP interactions · ${int(k.hcp_over_cap)} over cap`} icon={<HeartPulse size={16} aria-hidden />} tone={k.hcp_over_cap > 0 ? "warning" : "teal"} delay={0.12} />
        <Kpi testId="kpi-high-risk" label="High-risk spend" value={pct(k.high_risk_pct)} sub={`${usdCompact(k.high_risk_spend_usd)} flagged HIGH by AppZen`} icon={<ShieldAlert size={16} aria-hidden />} tone="destructive" delay={0.15} />
        <Kpi testId="kpi-findings" label="Open findings" value={int(k.open_findings)} sub={`${usdCompact(k.potential_recovery_usd)} potential recovery`} icon={<AlertTriangle size={16} aria-hidden />} tone="warning" delay={0.18} />
        <Kpi testId="kpi-card" label="Unexpensed card" value={usdCompact(k.unexpensed_card_usd)} sub={`${int(k.unexpensed_card_count)} transactions · oldest ${int(k.oldest_unexpensed_days)} days`} icon={<CreditCard size={16} aria-hidden />} tone="violet" delay={0.21} />
        <Kpi testId="kpi-overdue" label="Overdue approvals" value={int(k.overdue_approvals)} sub="reports past the approval SLA" icon={<Clock4 size={16} aria-hidden />} tone={k.overdue_approvals > 0 ? "destructive" : "success"} delay={0.24} />
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2" title="Monthly trend" subtitle="Spend (area) with the AppZen HIGH-risk portion (line)">
          {data.trend.length ? (
            <ChartBox>
              <ComposedChart data={data.trend} margin={{ top: 8, right: 12, left: 4, bottom: 0 }}>
                <defs>
                  <linearGradient id="spendFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor={C.primary} stopOpacity={0.45} />
                    <stop offset="100%" stopColor={C.primary} stopOpacity={0.02} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke={C.grid} strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="month" tickFormatter={month} {...axisProps} />
                <YAxis tickFormatter={(v: number) => usdCompact(v)} width={64} {...axisProps} />
                <RTooltip {...tooltipProps} labelFormatter={(l) => month(String(l))} formatter={money} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Area type="monotone" dataKey="spend_usd" name="Spend" stroke={C.primary} fill="url(#spendFill)" strokeWidth={2} />
                <Line type="monotone" dataKey="high_risk_usd" name="High-risk spend" stroke={C.risk} strokeWidth={2} dot={{ r: 2.5 }} />
              </ComposedChart>
            </ChartBox>
          ) : <EmptyState title="No spend yet" />}
        </Card>
        <Card title="By expense type" subtitle="Spend per Concur expense type">
          {data.by_expense_type.length ? (
            <ChartBox height={Math.max(220, data.by_expense_type.length * 30)}>
              <BarChart data={data.by_expense_type} layout="vertical" margin={{ top: 4, right: 12, left: 4, bottom: 0 }}>
                <CartesianGrid stroke={C.grid} strokeDasharray="3 3" horizontal={false} />
                <XAxis type="number" tickFormatter={(v: number) => usdCompact(v)} {...axisProps} />
                <YAxis type="category" dataKey="expense_type" width={118} {...axisProps} />
                <RTooltip {...tooltipProps} formatter={money} />
                <Bar dataKey="spend_usd" name="Spend" fill={C.primary} radius={[0, 4, 4, 0]} />
              </BarChart>
            </ChartBox>
          ) : <EmptyState title="No expense types" />}
        </Card>
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="By country" subtitle="Employee home country">
          {data.by_country.length ? (
            <ChartBox>
              <BarChart data={data.by_country} margin={{ top: 8, right: 12, left: 4, bottom: 0 }}>
                <CartesianGrid stroke={C.grid} strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="country" {...axisProps} />
                <YAxis tickFormatter={(v: number) => usdCompact(v)} width={64} {...axisProps} />
                <RTooltip {...tooltipProps} formatter={money} />
                <Bar dataKey="spend_usd" name="Spend" fill={C.info} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ChartBox>
          ) : <EmptyState title="No countries" />}
        </Card>
        <Card title="By cost centre" subtitle="Allocation grain (a split entry counts in each cost centre)">
          {ccData.length ? (
            <ChartBox>
              <BarChart data={ccData} margin={{ top: 8, right: 12, left: 4, bottom: 0 }}>
                <CartesianGrid stroke={C.grid} strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="label" {...axisProps} interval={0} tickFormatter={(v: string) => (v.length > 14 ? `${v.slice(0, 13)}…` : v)} />
                <YAxis tickFormatter={(v: number) => usdCompact(v)} width={64} {...axisProps} />
                <RTooltip {...tooltipProps} formatter={money} />
                <Bar dataKey="spend_usd" name="Spend" fill={C.teal} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ChartBox>
          ) : <EmptyState title="No cost centres" />}
        </Card>
      </div>

      <div className="grid gap-4 xl:grid-cols-5">
        <Card className="xl:col-span-3" title="Policy-risk heatmap" subtitle="Expense types × AppZen flags. Hover a cell for the count and spend." testId="heatmap-card">
          <RiskHeatmap heat={data.risk_heatmap} />
        </Card>
        <Card className="xl:col-span-2" title="Insights" subtitle="Rule-computed from the spend in your scope" testId="insights">
          {data.insights.length ? (
            <ul className="space-y-2.5">
              {data.insights.map((ins) => (
                <li key={ins.id} className="rounded-lg border border-border bg-background/40 p-3" data-testid="insight">
                  <div className="flex flex-wrap items-center gap-2">
                    <Chip tone={severityTone(ins.severity)}>{ins.severity}</Chip>
                    <span className="min-w-0 flex-1 text-ui-sm font-bold">{ins.title}</span>
                    {ins.metric && <span className="num text-ui-sm font-bold text-primary">{ins.metric}</span>}
                  </div>
                  <p className="mt-1 text-ui-xs leading-relaxed text-muted-foreground">{ins.detail}</p>
                  {ins.link && (ins.link.startsWith("/")
                    ? <Link to={ins.link} className="mt-1 inline-block text-ui-xs font-semibold text-primary hover:underline">Open →</Link>
                    : <a href={ins.link} target="_blank" rel="noreferrer" className="mt-1 inline-block text-ui-xs font-semibold text-primary hover:underline">Open →</a>)}
                </li>
              ))}
            </ul>
          ) : <EmptyState title="Nothing stands out" detail="No rule fired for the spend in your scope." />}
        </Card>
      </div>

      <Card title="Top spenders" subtitle="Top 8 employees in your scope. Names are masked by Unity Catalog unless you hold PII_UNMASK." testId="top-spenders">
        {data.top_spenders.length ? (
          <TableWrap label="Top spenders">
            <thead><tr><th className={th}>Employee</th><th className={th}>Title</th><th className={th}>Country</th><th className={`${th} text-right`}>Spend</th><th className={`${th} text-right`}>Entries</th><th className={`${th} text-right`}>High-risk</th><th className={th} /></tr></thead>
            <tbody>
              {data.top_spenders.map((t) => (
                <tr key={t.worker_id} className="hover:bg-muted/30">
                  <td className={td}><Masked value={t.name} force={piiMasked} field="employee.name" /></td>
                  <td className={td}>{t.job_title}</td>
                  <td className={td}>{t.country}</td>
                  <td className={`${td} num text-right`}>{usd(t.spend_usd)}</td>
                  <td className={`${td} num text-right`}>{int(t.entries)}</td>
                  <td className={`${td} num text-right`}>{t.high_risk_entries > 0 ? <Chip tone="destructive">{int(t.high_risk_entries)}</Chip> : "0"}</td>
                  <td className={`${td} text-right`}><Link to={`/reports?employee_id=${encodeURIComponent(t.worker_id)}`} className="text-ui-xs font-semibold text-primary hover:underline">Reports →</Link></td>
                </tr>
              ))}
            </tbody>
          </TableWrap>
        ) : <EmptyState title="No spend in scope" />}
      </Card>
    </div>
  );
}
