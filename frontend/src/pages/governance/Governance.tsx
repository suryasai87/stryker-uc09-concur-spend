import { CheckCircle2, ChevronDown, ChevronRight, FlaskConical, KeyRound, Lock, Play, ShieldCheck, XCircle } from "lucide-react";
import { useState } from "react";
import type { Governance as GovernanceData, GovernanceProof } from "../../api/types";
import { useApi } from "../../api/useApi";
import { Masked } from "../../components/Masked";
import { Button, Card, Chip, CodeBlock, EmptyState, ErrorState, PageHeader, PageLoading, Skeleton, TableWrap, td, th, type Tone } from "../../components/ui";
import { usePageMeta } from "../../context/PageMeta";
import { date, dateTime, int, usd } from "../../lib/format";

const layerTone = (l: string): Tone => (l === "gold" ? "primary" : l === "silver" ? "info" : l === "bronze" ? "warning" : "neutral");

function Match({ ok }: { ok: boolean }) {
  return ok
    ? <span className="inline-flex items-center gap-1 font-semibold text-success" data-testid="match-yes"><CheckCircle2 size={14} aria-hidden /> match</span>
    : <span className="inline-flex items-center gap-1 font-semibold text-destructive" data-testid="match-no"><XCircle size={14} aria-hidden /> mismatch</span>;
}

function FunctionBlock({ f }: { f: GovernanceData["functions"][number] }) {
  const [open, setOpen] = useState(false);
  return (
    <li className="rounded-lg border border-border bg-background/40" data-testid="uc-function">
      <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} className="flex w-full items-center gap-2 px-3 py-2 text-left">
        {open ? <ChevronDown size={14} aria-hidden /> : <ChevronRight size={14} aria-hidden />}
        <span className="font-mono text-ui-sm font-semibold">{f.name}</span>
        <Chip tone={f.kind === "mask" ? "warning" : f.kind === "row_filter" ? "violet" : "neutral"}>{f.kind.replace("_", " ")}</Chip>
        <span className="min-w-0 flex-1 truncate text-ui-xs text-muted-foreground">{f.comment}</span>
      </button>
      {open && <div className="px-3 pb-3"><CodeBlock code={f.definition} label={f.name} /></div>}
    </li>
  );
}

function ProofPanel({ proof }: { proof: GovernanceProof }) {
  const a = proof.as_you;
  if (!a || !proof.mask_function) {
    return (
      <div data-testid="proof-degraded">
        <EmptyState title="Live proof unavailable right now" detail={proof.meta?.note || "Unity Catalog did not answer the proof queries; run it again in a moment."} />
      </div>
    );
  }
  return (
    <div className="space-y-4" data-testid="proof">
      <div className="grid gap-4 xl:grid-cols-2">
        <div className="space-y-2">
          <h3 className="flex items-center gap-2 text-ui-sm font-bold">As you <Chip tone={a.mode === "obo" ? "success" : "info"}>{a.mode === "obo" ? "on-behalf-of-user" : "app rule"}</Chip></h3>
          <CodeBlock code={a.sql} label="query run as you" />
          <div className="flex flex-wrap items-center gap-4 text-ui-sm">
            <span><b className="num">{int(a.rows_visible)}</b> rows visible</span>
            <span><b className="num">{usd(a.spend_usd)}</b> spend</span>
            <span><b className="num">{int(a.app_rule_rows)}</b> rows by the app rule</span>
            <Match ok={a.match} />
          </div>
          {a.sample.length > 0 && (
            <TableWrap label="Sample rows">
              <thead><tr><th className={th}>Employee ID</th><th className={th}>Name</th><th className={`${th} text-right`}>Amount</th></tr></thead>
              <tbody>
                {a.sample.map((s, i) => (
                  <tr key={`${s.employee_id}-${i}`}><td className={`${td} font-mono text-ui-xs`}>{s.employee_id}</td><td className={td}><Masked value={s.employee_name} /></td><td className={`${td} num text-right`}>{usd(s.amount_usd)}</td></tr>
                ))}
              </tbody>
            </TableWrap>
          )}
        </div>
        <div className="space-y-2">
          <h3 className="text-ui-sm font-bold">Mask function call</h3>
          <CodeBlock code={proof.mask_function.sql} label="mask function" />
          <div className="rounded-lg border border-border bg-background/40 p-3 text-ui-sm">
            <div className="text-ui-2xs font-semibold uppercase tracking-[0.08em] text-muted-foreground">Input</div>
            <div className="font-mono text-ui-xs">{proof.mask_function.input_hint}</div>
            <div className="mt-2 text-ui-2xs font-semibold uppercase tracking-[0.08em] text-muted-foreground">Output for you</div>
            <div data-testid="mask-output"><Masked value={proof.mask_function.output} /></div>
          </div>
        </div>
      </div>
      <div>
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <h3 className="text-ui-sm font-bold">Parity: UC row filter vs the app rule, per persona</h3>
          {proof.all_match
            ? <Chip tone="success" icon={<CheckCircle2 size={11} aria-hidden />} testId="all-match">All personas match</Chip>
            : <Chip tone="destructive" icon={<XCircle size={11} aria-hidden />} testId="not-all-match">Some personas differ</Chip>}
          {proof.run_id !== null && <span className="font-mono text-ui-2xs text-muted-foreground">parity run #{proof.run_id} saved in Lakebase</span>}
        </div>
        <TableWrap label="Parity">
          <thead><tr><th className={th}>Persona</th><th className={`${th} text-right`}>UC rows</th><th className={`${th} text-right`}>App rows</th><th className={`${th} text-right`}>UC spend</th><th className={`${th} text-right`}>App spend</th><th className={th}>Result</th></tr></thead>
          <tbody>
            {proof.parity.map((p) => (
              <tr key={p.worker_id} data-testid="parity-row">
                <td className={td}><Masked value={p.persona} /><div className="font-mono text-ui-2xs text-muted-foreground">{p.worker_id}</div></td>
                <td className={`${td} num text-right`}>{int(p.uc_rows)}</td><td className={`${td} num text-right`}>{int(p.app_rows)}</td>
                <td className={`${td} num text-right`}>{usd(p.uc_spend_usd)}</td><td className={`${td} num text-right`}>{usd(p.app_spend_usd)}</td>
                <td className={td}><Match ok={p.match} /></td>
              </tr>
            ))}
          </tbody>
        </TableWrap>
      </div>
    </div>
  );
}

export default function Governance() {
  const { data, error, loading, reload } = useApi<GovernanceData>("/api/governance");
  const [runProof, setRunProof] = useState(0);
  const proof = useApi<GovernanceProof>(runProof > 0 ? "/api/governance/proof" : null);
  usePageMeta(proof.data?.meta ?? data?.meta);

  if (!data && loading) return <PageLoading label="Loading governance" />;
  if (!data) return <ErrorState detail={error?.detail} onRetry={reload} />;

  return (
    <div className="space-y-5">
      <PageHeader icon={<ShieldCheck size={18} aria-hidden />} title="Governance"
        subtitle="How Unity Catalog protects this data: column masks on every PII column, one org-hierarchy row filter, and entitlements for finance audit and PII. Run the live proof to compare UC with the app rule." />

      {data.explanation.length > 0 && (
        <Card title="How the rules work">
          <ul className="list-disc space-y-1 pl-5 text-ui-sm leading-relaxed text-foreground/90" data-testid="explanation">
            {data.explanation.map((e, i) => <li key={i}>{e}</li>)}
          </ul>
        </Card>
      )}

      <Card title="Live proof" subtitle="Runs real queries now: as you, the mask function, and every persona through both the UC filter and the app rule."
        actions={<Button variant="primary" icon={<Play size={13} aria-hidden />} busy={proof.loading} onClick={() => { if (runProof > 0) proof.reload(); setRunProof((n) => n + 1); }} data-testid="run-proof">{runProof ? "Run again" : "Run live proof"}</Button>}
        testId="proof-card">
        {runProof === 0 ? <p className="text-ui-sm text-muted-foreground">Not run yet. Each run executes the queries and records a parity run.</p>
          : proof.loading && !proof.data ? <div className="space-y-2"><Skeleton className="h-28" /><Skeleton className="h-40" /></div>
            : proof.data ? <ProofPanel proof={proof.data} />
              : <ErrorState title="The live proof could not run" detail={proof.error?.detail} onRetry={proof.reload} />}
      </Card>

      <div className="grid gap-4 2xl:grid-cols-2">
        <Card title={<span className="inline-flex items-center gap-2"><Lock size={15} aria-hidden /> Column masks</span>} subtitle={`${int(data.masks.length)} masked columns`}>
          {data.masks.length ? (
            <TableWrap label="Column masks">
              <thead><tr><th className={th}>Table</th><th className={th}>Column</th><th className={th}>Mask function</th><th className={th}>Masked example</th><th className={th}>Layer</th></tr></thead>
              <tbody>
                {data.masks.map((m) => (
                  <tr key={`${m.table}.${m.column}`} data-testid="mask-row">
                    <td className={`${td} font-mono text-ui-xs`}>{m.table}</td><td className={`${td} font-mono text-ui-xs`}>{m.column}</td>
                    <td className={`${td} font-mono text-ui-xs`}>{m.mask_function}</td><td className={td}><Masked value={m.masked_example} force /></td>
                    <td className={td}><Chip tone={layerTone(m.layer)}>{m.layer}</Chip></td>
                  </tr>
                ))}
              </tbody>
            </TableWrap>
          ) : <EmptyState title="No column masks found" />}
        </Card>
        <Card title={<span className="inline-flex items-center gap-2"><FlaskConical size={15} aria-hidden /> Row filters</span>} subtitle="The org-hierarchy filter on every table with employee rows">
          {data.row_filters.length ? (
            <TableWrap label="Row filters">
              <thead><tr><th className={th}>Table</th><th className={th}>Function</th><th className={th}>Columns</th><th className={th}>Layer</th></tr></thead>
              <tbody>
                {data.row_filters.map((r) => (
                  <tr key={r.table} data-testid="row-filter-row">
                    <td className={`${td} font-mono text-ui-xs`}>{r.table}</td><td className={`${td} font-mono text-ui-xs`}>{r.filter_function}</td>
                    <td className={`${td} font-mono text-ui-xs`}>{r.columns.join(", ")}</td><td className={td}><Chip tone={layerTone(r.layer)}>{r.layer}</Chip></td>
                  </tr>
                ))}
              </tbody>
            </TableWrap>
          ) : <EmptyState title="No row filters found" />}
        </Card>
      </div>

      <Card title="Unity Catalog functions" subtitle="The SQL behind every mask and the row filter (click to expand)">
        {data.functions.length ? <ul className="space-y-2">{data.functions.map((f) => <FunctionBlock key={f.name} f={f} />)}</ul> : <EmptyState title="No functions found" />}
      </Card>

      <Card title="Access matrix: who can see what" subtitle="Each Workday persona through the same rule" testId="access-matrix">
        {data.access_matrix.length ? (
          <TableWrap label="Access matrix">
            <thead><tr><th className={th}>Persona</th><th className={th}>Level</th><th className={`${th} text-right`}>Rows visible</th><th className={`${th} text-right`}>Spend</th><th className={th}>PII</th><th className={th}>Basis</th></tr></thead>
            <tbody>
              {data.access_matrix.map((a) => (
                <tr key={a.worker_id}>
                  <td className={td}><Masked value={a.persona} /><div className="font-mono text-ui-2xs text-muted-foreground">{a.worker_id}</div></td>
                  <td className={td}>{a.level_label}</td><td className={`${td} num text-right`}>{int(a.rows_visible)}</td><td className={`${td} num text-right`}>{usd(a.spend_usd)}</td>
                  <td className={td}><Chip tone={a.pii === "unmasked" ? "destructive" : "neutral"} icon={<Lock size={10} aria-hidden />}>{a.pii}</Chip></td>
                  <td className={`${td} text-ui-xs text-muted-foreground`}>{a.basis}</td>
                </tr>
              ))}
            </tbody>
          </TableWrap>
        ) : <EmptyState title="No personas" />}
      </Card>

      <div className="grid gap-4 2xl:grid-cols-2">
        <Card title={<span className="inline-flex items-center gap-2"><KeyRound size={15} aria-hidden /> UC entitlements</span>} subtitle="Who holds PII_UNMASK or FINANCE_AUDIT (manage them on the Admin page)">
          {data.entitlements.length ? (
            <TableWrap label="Entitlements">
              <thead><tr><th className={th}>Principal</th><th className={th}>Entitlement</th><th className={th}>Reason</th><th className={th}>Granted</th><th className={th}>Expires</th></tr></thead>
              <tbody>
                {data.entitlements.map((e) => (
                  <tr key={`${e.principal}-${e.entitlement}`}>
                    <td className={`${td} font-mono text-ui-xs`}>{e.principal}</td>
                    <td className={td}><Chip tone={e.entitlement === "PII_UNMASK" ? "destructive" : "violet"}>{e.entitlement}</Chip></td>
                    <td className={`${td} text-ui-xs`}>{e.reason}</td>
                    <td className={`${td} whitespace-nowrap text-ui-xs`}>{date(e.granted_at)}<div className="text-ui-2xs text-muted-foreground">{e.granted_by}</div></td>
                    <td className={`${td} whitespace-nowrap text-ui-xs`}>{e.expires_at ? date(e.expires_at) : "never"}</td>
                  </tr>
                ))}
              </tbody>
            </TableWrap>
          ) : <EmptyState title="No entitlements granted" detail="Nobody can see all rows or clear PII." />}
        </Card>
        <Card title="Entitlement change history" subtitle="Delta history of the entitlements table">
          {data.entitlement_history.length ? (
            <TableWrap label="Entitlement history">
              <thead><tr><th className={th}>Version</th><th className={th}>When</th><th className={th}>Who</th><th className={th}>Operation</th></tr></thead>
              <tbody>
                {data.entitlement_history.map((h) => (
                  <tr key={h.version}><td className={`${td} num`}>{h.version}</td><td className={`${td} whitespace-nowrap text-ui-xs`}>{dateTime(h.timestamp)}</td><td className={`${td} text-ui-xs`}>{h.user}</td><td className={`${td} font-mono text-ui-xs`}>{h.operation}</td></tr>
                ))}
              </tbody>
            </TableWrap>
          ) : <EmptyState title="No history yet" />}
        </Card>
      </div>
    </div>
  );
}
