import { ExternalLink, KeyRound, Lock, Play, ShieldAlert, Trash2, UserCog, UserPlus, UserRoundSearch, Workflow } from "lucide-react";
import { useId, useState, type FormEvent, type ReactNode } from "react";
import { apiPost, errorText } from "../../api/client";
import type { AdminEntitlements, AdminJobs, AdminRoles, DataEntitlement, RebuildResponse } from "../../api/types";
import { useApi } from "../../api/useApi";
import {
  Button, Card, Chip, Dialog, EmptyState, ErrorState, Field, InlineAlert, Input, PageHeader, PageLoading, Select, Skeleton, TableWrap, Textarea, td, th,
} from "../../components/ui";
import { usePageMeta } from "../../context/PageMeta";
import { useSession } from "../../context/Session";
import { useToast } from "../../context/Toast";
import { dateTime, duration } from "../../lib/format";

const MIN_REASON = 5;
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const ENTITLEMENTS: DataEntitlement[] = ["PII_UNMASK", "FINANCE_AUDIT"];

/** Revoke confirmation with a required reason; surfaces the server's detail (e.g. the 409 last-admin guard). */
function RevokeDialog({ target, onClose, onConfirm }: {
  target: { title: string; what: ReactNode } | null; onClose: () => void; onConfirm: (reason: string) => Promise<void>;
}) {
  const id = useId();
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const ok = reason.trim().length >= MIN_REASON;
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!ok) { setErr(`Reason must be at least ${MIN_REASON} characters.`); return; }
    setBusy(true);
    setErr(null);
    try {
      await onConfirm(reason.trim());
      setReason("");
    } catch (x) {
      setErr(errorText(x));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog open={!!target} onClose={() => { setReason(""); setErr(null); onClose(); }} title={target?.title ?? ""} subtitle={target?.what} testId="revoke-dialog">
      <form onSubmit={submit} noValidate className="space-y-3">
        <Field label="Reason (required)" htmlFor={id}><Textarea id={id} name="reason" value={reason} onChange={(e) => setReason(e.target.value)} data-autofocus /></Field>
        {err && <InlineAlert tone="destructive" testId="revoke-error">{err}</InlineAlert>}
        <div className="flex justify-end gap-2"><Button variant="ghost" onClick={onClose}>Cancel</Button><Button type="submit" variant="danger" icon={<Trash2 size={13} aria-hidden />} busy={busy}>Revoke</Button></div>
      </form>
    </Dialog>
  );
}

function RolesSection({ blocked }: { blocked: string | null }) {
  const { data, error, loading, reload } = useApi<AdminRoles>("/api/admin/roles");
  usePageMeta(data?.meta);
  const toast = useToast();
  const ids = { email: useId(), role: useId(), reason: useId() };
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [revoke, setRevoke] = useState<{ email: string; role: string } | null>(null);
  const roles = data?.roles ?? [];
  const chosenRole = role || roles[0] || "";

  async function grant(e: FormEvent) {
    e.preventDefault();
    setErr(null);
    if (!EMAIL.test(email.trim())) { setErr("Enter a valid email address."); return; }
    if (!chosenRole) { setErr("Choose a role."); return; }
    if (reason.trim().length < MIN_REASON) { setErr(`Reason must be at least ${MIN_REASON} characters.`); return; }
    setBusy(true);
    try {
      await apiPost("/api/admin/roles", { email: email.trim(), role: chosenRole, reason: reason.trim() });
      toast("success", `Granted ${chosenRole} to ${email.trim()}`);
      setEmail(""); setReason("");
      reload();
    } catch (x) {
      setErr(errorText(x));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title={<span className="inline-flex items-center gap-2"><UserCog size={15} aria-hidden /> App roles (Lakebase)</span>}
      subtitle="Who may review AppZen findings (appzen_reviewer) or administer the app (admin). Stored in Lakebase with an audit trail." testId="roles-section">
      {!data && loading ? <Skeleton className="h-40" /> : !data ? <ErrorState detail={error?.detail} onRetry={reload} /> : (
        <div className="space-y-4">
          <form onSubmit={grant} noValidate className="grid gap-3 rounded-lg border border-border bg-background/40 p-3 md:grid-cols-[1.3fr_0.8fr_1.4fr_auto] md:items-end" data-testid="grant-role-form">
            <Field label="Email" htmlFor={ids.email}><Input id={ids.email} name="email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="name@company.com" disabled={!!blocked} /></Field>
            <Field label="Role" htmlFor={ids.role}>
              <Select id={ids.role} name="role" value={chosenRole} onChange={(e) => setRole(e.target.value)} disabled={!!blocked}>
                {roles.map((r) => <option key={r} value={r}>{r}</option>)}
              </Select>
            </Field>
            <Field label="Reason" htmlFor={ids.reason}><Input id={ids.reason} name="reason" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Why this person needs it" disabled={!!blocked} /></Field>
            <Button type="submit" variant="primary" icon={<UserPlus size={13} aria-hidden />} busy={busy} disabled={!!blocked} title={blocked ?? undefined}>Grant</Button>
          </form>
          {err && <InlineAlert tone="destructive" testId="role-error">{err}</InlineAlert>}
          {data.assignments.length ? (
            <TableWrap label="Role assignments">
              <thead><tr><th className={th}>Email</th><th className={th}>Role</th><th className={th}>Granted by</th><th className={th}>Granted</th><th className={th} /></tr></thead>
              <tbody>
                {data.assignments.map((a) => (
                  <tr key={`${a.email}-${a.role}`}>
                    <td className={`${td} font-mono text-ui-xs`}>{a.email}</td><td className={td}><Chip tone={a.role === "admin" ? "primary" : a.role === "appzen_reviewer" ? "info" : "neutral"}>{a.role}</Chip></td>
                    <td className={`${td} text-ui-xs`}>{a.granted_by}</td><td className={`${td} whitespace-nowrap text-ui-xs`}>{dateTime(a.granted_at)}</td>
                    <td className={`${td} text-right`}><Button size="sm" variant="danger" icon={<Trash2 size={12} aria-hidden />} disabled={!!blocked} title={blocked ?? undefined} onClick={() => setRevoke({ email: a.email, role: a.role })}>Revoke</Button></td>
                  </tr>
                ))}
              </tbody>
            </TableWrap>
          ) : <EmptyState title="No role assignments" />}
          <AuditTable rows={data.audit.map((x) => ({ id: x.id, action: x.action, subject: `${x.role} · ${x.email}`, actor: x.actor, reason: x.reason, at: x.at }))} label="Role audit" />
          <RevokeDialog target={revoke ? { title: "Revoke app role", what: <><b>{revoke.role}</b> from <span className="font-mono">{revoke.email}</span>. The last admin cannot be revoked.</> } : null}
            onClose={() => setRevoke(null)}
            onConfirm={async (r) => {
              await apiPost("/api/admin/roles/revoke", { email: revoke!.email, role: revoke!.role, reason: r });
              toast("success", `Revoked ${revoke!.role} from ${revoke!.email}`);
              setRevoke(null);
              reload();
            }} />
        </div>
      )}
    </Card>
  );
}

function AuditTable({ rows, label }: { rows: { id: number; action: string; subject: string; actor: string; reason: string; at: string }[]; label: string }) {
  if (!rows.length) return null;
  return (
    <details className="rounded-lg border border-border">
      <summary className="cursor-pointer px-3 py-2 text-ui-sm font-semibold">{label} ({rows.length})</summary>
      <div className="px-3 pb-3">
        <TableWrap label={label}>
          <thead><tr><th className={th}>When</th><th className={th}>Action</th><th className={th}>What</th><th className={th}>Actor</th><th className={th}>Reason</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}><td className={`${td} whitespace-nowrap text-ui-xs`}>{dateTime(r.at)}</td><td className={td}><Chip tone={r.action === "REVOKE" ? "destructive" : "success"}>{r.action}</Chip></td>
                <td className={`${td} font-mono text-ui-xs`}>{r.subject}</td><td className={`${td} text-ui-xs`}>{r.actor}</td><td className={`${td} text-ui-xs`}>{r.reason}</td></tr>
            ))}
          </tbody>
        </TableWrap>
      </div>
    </details>
  );
}

function EntitlementsSection({ blocked }: { blocked: string | null }) {
  const { data, error, loading, reload } = useApi<AdminEntitlements>("/api/admin/entitlements");
  const toast = useToast();
  const ids = { p: useId(), e: useId(), r: useId() };
  const [principal, setPrincipal] = useState("");
  const [ent, setEnt] = useState<DataEntitlement>("PII_UNMASK");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [revoke, setRevoke] = useState<{ principal: string; entitlement: string } | null>(null);
  const oboBlock = data && !data.obo_available ? "On-behalf-of-user is not available, so the app cannot change UC entitlements as you." : null;
  const disabled = blocked ?? oboBlock;

  async function grant(e: FormEvent) {
    e.preventDefault();
    setErr(null);
    if (!EMAIL.test(principal.trim())) { setErr("Enter the principal's email address."); return; }
    if (reason.trim().length < MIN_REASON) { setErr(`Reason must be at least ${MIN_REASON} characters.`); return; }
    setBusy(true);
    try {
      await apiPost("/api/admin/entitlements", { principal: principal.trim(), entitlement: ent, reason: reason.trim() });
      toast("success", `Granted ${ent} to ${principal.trim()} in Unity Catalog`);
      setPrincipal(""); setReason("");
      reload();
    } catch (x) {
      setErr(errorText(x));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title={<span className="inline-flex items-center gap-2"><KeyRound size={15} aria-hidden /> UC data entitlements</span>}
      subtitle="PII_UNMASK shows clear PII; FINANCE_AUDIT lifts the org-hierarchy row filter." testId="entitlements-section">
      <InlineAlert tone="info" icon={<Lock size={15} className="mt-0.5 shrink-0" aria-hidden />}>
        Grants and revokes run as you against Unity Catalog (on-behalf-of-user); UC checks that you may change it. The app and pipeline principals cannot be granted.
      </InlineAlert>
      {!data && loading ? <Skeleton className="mt-3 h-40" /> : !data ? <div className="mt-3"><ErrorState detail={error?.detail} onRetry={reload} /></div> : (
        <div className="mt-3 space-y-4">
          {oboBlock && <InlineAlert tone="warning">{oboBlock}</InlineAlert>}
          <form onSubmit={grant} noValidate className="grid gap-3 rounded-lg border border-border bg-background/40 p-3 md:grid-cols-[1.3fr_0.8fr_1.4fr_auto] md:items-end" data-testid="grant-entitlement-form">
            <Field label="Principal email" htmlFor={ids.p}><Input id={ids.p} name="principal" type="email" value={principal} onChange={(e) => setPrincipal(e.target.value)} placeholder="name@company.com" disabled={!!disabled} /></Field>
            <Field label="Entitlement" htmlFor={ids.e}>
              <Select id={ids.e} name="entitlement" value={ent} onChange={(e) => setEnt(e.target.value as DataEntitlement)} disabled={!!disabled}>
                {ENTITLEMENTS.map((x) => <option key={x} value={x}>{x}</option>)}
              </Select>
            </Field>
            <Field label="Reason" htmlFor={ids.r}><Input id={ids.r} name="reason" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Ticket or business reason" disabled={!!disabled} /></Field>
            <Button type="submit" variant="primary" icon={<KeyRound size={13} aria-hidden />} busy={busy} disabled={!!disabled} title={disabled ?? undefined}>Grant</Button>
          </form>
          {err && <InlineAlert tone="destructive" testId="entitlement-error">{err}</InlineAlert>}
          {data.entitlements.length ? (
            <TableWrap label="UC entitlements">
              <thead><tr><th className={th}>Principal</th><th className={th}>Entitlement</th><th className={th}>Reason</th><th className={th}>Granted</th><th className={th}>Expires</th><th className={th} /></tr></thead>
              <tbody>
                {data.entitlements.map((x) => (
                  <tr key={`${x.principal}-${x.entitlement}`}>
                    <td className={`${td} font-mono text-ui-xs`}>{x.principal}</td><td className={td}><Chip tone={x.entitlement === "PII_UNMASK" ? "destructive" : "violet"}>{x.entitlement}</Chip></td>
                    <td className={`${td} text-ui-xs`}>{x.reason}</td><td className={`${td} whitespace-nowrap text-ui-xs`}>{dateTime(x.granted_at)}<div className="text-ui-2xs text-muted-foreground">{x.granted_by}</div></td>
                    <td className={`${td} whitespace-nowrap text-ui-xs`}>{x.expires_at ? dateTime(x.expires_at) : "never"}</td>
                    <td className={`${td} text-right`}><Button size="sm" variant="danger" icon={<Trash2 size={12} aria-hidden />} disabled={!!disabled} title={disabled ?? undefined} onClick={() => setRevoke({ principal: x.principal, entitlement: x.entitlement })}>Revoke</Button></td>
                  </tr>
                ))}
              </tbody>
            </TableWrap>
          ) : <EmptyState title="No entitlements" detail="Nobody sees all rows or clear PII." />}
          <AuditTable rows={data.audit.map((x) => ({ id: x.id, action: x.action, subject: `${x.entitlement} · ${x.principal}`, actor: x.actor, reason: x.reason, at: x.at }))} label="Entitlement audit" />
          <RevokeDialog target={revoke ? { title: "Revoke UC entitlement", what: <><b>{revoke.entitlement}</b> from <span className="font-mono">{revoke.principal}</span> (runs as you in Unity Catalog)</> } : null}
            onClose={() => setRevoke(null)}
            onConfirm={async (r) => {
              await apiPost("/api/admin/entitlements/revoke", { principal: revoke!.principal, entitlement: revoke!.entitlement, reason: r });
              toast("success", `Revoked ${revoke!.entitlement} from ${revoke!.principal}`);
              setRevoke(null);
              reload();
            }} />
        </div>
      )}
    </Card>
  );
}

function JobsSection({ blocked }: { blocked: string | null }) {
  const { data, error, loading, reload } = useApi<AdminJobs>("/api/admin/jobs");
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [run, setRun] = useState<RebuildResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);
  async function rebuild() {
    setBusy(true);
    setErr(null);
    try {
      const r = await apiPost<RebuildResponse>("/api/admin/rebuild", {});
      setRun(r);
      toast("success", `Medallion job started (run ${r.run_id})`);
      reload();
    } catch (x) {
      setErr(errorText(x));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card title={<span className="inline-flex items-center gap-2"><Workflow size={15} aria-hidden /> Medallion job</span>} subtitle="Rebuilds silver and gold from bronze (masks and row filters are re-applied by the job)." testId="jobs-section"
      actions={<Button variant="primary" icon={<Play size={13} aria-hidden />} busy={busy} disabled={!!blocked} title={blocked ?? undefined} onClick={() => void rebuild()} data-testid="rebuild">Rebuild silver/gold</Button>}>
      {err && <div className="mb-3"><InlineAlert tone="destructive">{err}</InlineAlert></div>}
      {run && (
        <div className="mb-3"><InlineAlert tone="success">
          Run <span className="font-mono">{run.run_id}</span> started. <a href={run.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-semibold text-primary hover:underline">Open the run <ExternalLink size={11} aria-hidden /></a>
        </InlineAlert></div>
      )}
      {!data && loading ? <Skeleton className="h-28" /> : !data ? <ErrorState detail={error?.detail} onRetry={reload} /> : (
        <div className="space-y-3">
          <div className="text-ui-sm">
            Job: {data.job.url ? <a href={data.job.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-semibold text-primary hover:underline">{data.job.name} <ExternalLink size={11} aria-hidden /></a> : <span className="font-semibold">{data.job.name}</span>}
            {data.job.job_id !== null && <span className="ml-2 font-mono text-ui-xs text-muted-foreground">#{data.job.job_id}</span>}
          </div>
          {data.runs.length ? (
            <TableWrap label="Job runs">
              <thead><tr><th className={th}>Run</th><th className={th}>State</th><th className={th}>Result</th><th className={th}>Started</th><th className={th}>Duration</th></tr></thead>
              <tbody>
                {data.runs.map((r) => (
                  <tr key={r.run_id}>
                    <td className={td}><a href={r.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-mono text-ui-xs text-primary hover:underline">{r.run_id}<ExternalLink size={10} aria-hidden /></a></td>
                    <td className={td}><Chip tone={r.state === "RUNNING" || r.state === "PENDING" ? "info" : "neutral"}>{r.state}</Chip></td>
                    <td className={td}>{r.result ? <Chip tone={r.result === "SUCCESS" ? "success" : "destructive"}>{r.result}</Chip> : "—"}</td>
                    <td className={`${td} whitespace-nowrap text-ui-xs`}>{dateTime(r.started_at)}</td><td className={`${td} num text-ui-xs`}>{duration(r.duration_s)}</td>
                  </tr>
                ))}
              </tbody>
            </TableWrap>
          ) : <EmptyState title="No runs yet" />}
        </div>
      )}
    </Card>
  );
}

export default function Admin() {
  const s = useSession();
  if (s.meLoading && !s.me) return <PageLoading label="Checking access" />;
  if (!s.me?.is_admin) {
    return (
      <div className="space-y-5">
        <PageHeader icon={<UserCog size={18} aria-hidden />} title="Admin" />
        <div data-testid="admin-denied">
          <EmptyState icon={<ShieldAlert size={18} aria-hidden />} title="Admins only"
            detail="App roles, UC entitlements and the medallion job are managed by app admins. Ask an admin to grant you the admin role if you need it." />
        </div>
      </div>
    );
  }
  const blocked = s.isViewingAs ? 'Read-only while viewing as an employee. Exit "View as" to change anything.' : null;
  return (
    <div className="space-y-5">
      <PageHeader icon={<UserCog size={18} aria-hidden />} title="Admin" subtitle="App roles in Lakebase, UC data entitlements (as you), and the medallion rebuild." />
      {blocked && <InlineAlert tone="info">{blocked}</InlineAlert>}
      <RolesSection blocked={blocked} />
      <EntitlementsSection blocked={blocked} />
      <JobsSection blocked={blocked} />
      <Card title={<span className="inline-flex items-center gap-2"><UserRoundSearch size={15} aria-hidden /> View as employee</span>}>
        <ul className="list-disc space-y-1 pl-5 text-ui-sm leading-relaxed text-foreground/90">
          <li>Pick any Workday persona in the navbar switcher to see the app exactly as their org scope allows.</li>
          <li>The app queries as its service principal and applies the same org-hierarchy rule as the UC row filter for that persona (the Governance proof shows both agree).</li>
          <li>PII is always masked while viewing as someone, and every write is blocked (the server returns 403) until you exit.</li>
          <li>The choice is remembered in this browser and sent as the <code className="font-mono">X-UC09-View-As</code> header on every request.</li>
        </ul>
      </Card>
    </div>
  );
}
