import { BellRing, ChevronDown, ChevronRight, Mail, MessageSquare } from "lucide-react";
import { useId, useState } from "react";
import { Link } from "react-router-dom";
import type { OutboxMsg, OutboxResponse } from "../../api/types";
import { useApi } from "../../api/useApi";
import { Card, Chip, EmptyState, ErrorState, Field, InlineAlert, PageHeader, PageLoading, Select, cx, type Tone } from "../../components/ui";
import { usePageMeta } from "../../context/PageMeta";
import { dateTime, int } from "../../lib/format";

const KIND_TONE: Record<OutboxMsg["kind"], Tone> = { ESCALATION: "destructive", REMINDER: "warning", RECOVERY_NOTICE: "info" };
const STATUS_TONE: Record<OutboxMsg["status"], Tone> = { SIMULATED: "warning", SENT: "success", FAILED: "destructive" };

function Message({ m }: { m: OutboxMsg }) {
  const [open, setOpen] = useState(false);
  return (
    <li className="rounded-lg border border-border bg-background/40" data-testid="outbox-msg">
      <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} className="flex w-full flex-wrap items-center gap-2 px-3 py-2 text-left">
        {open ? <ChevronDown size={14} className="text-muted-foreground" aria-hidden /> : <ChevronRight size={14} className="text-muted-foreground" aria-hidden />}
        <Chip tone={KIND_TONE[m.kind] ?? "neutral"}>{m.kind.replace(/_/g, " ")}</Chip>
        <Chip icon={m.channel === "TEAMS" ? <MessageSquare size={10} aria-hidden /> : <Mail size={10} aria-hidden />}>{m.channel}</Chip>
        <span className="min-w-0 flex-1 truncate text-ui-sm font-semibold">{m.subject}</span>
        <span className="text-ui-xs text-muted-foreground">→ {m.recipient}</span>
        <Chip tone={STATUS_TONE[m.status] ?? "neutral"} testId="outbox-status">{m.status}</Chip>
        <span className="num text-ui-2xs text-muted-foreground">{dateTime(m.created_at)}</span>
      </button>
      {open && (
        <div className="border-t border-border px-3 py-2.5">
          <pre className="whitespace-pre-wrap break-words font-sans text-ui-sm leading-relaxed text-foreground/90">{m.body}</pre>
          {m.related_entry_id && (
            <Link to={`/audit?entry_id=${encodeURIComponent(m.related_entry_id)}`} className="mt-2 inline-block text-ui-xs font-semibold text-primary hover:underline">
              Related finding {m.related_entry_id} →
            </Link>
          )}
        </div>
      )}
      {!open && m.related_entry_id && (
        <div className="px-3 pb-2 pl-9 text-ui-2xs text-muted-foreground">
          entry <Link to={`/audit?entry_id=${encodeURIComponent(m.related_entry_id)}`} className="font-mono text-primary hover:underline">{m.related_entry_id}</Link>
        </div>
      )}
    </li>
  );
}

export default function Outbox() {
  const { data, error, loading, reload } = useApi<OutboxResponse>("/api/outbox");
  usePageMeta(data?.meta);
  const [kind, setKind] = useState("");
  const kindId = useId();
  if (!data && loading) return <PageLoading label="Loading outbox" />;
  if (!data) return <ErrorState detail={error?.detail} onRetry={reload} />;
  const ch = data.channels ?? { teams: "simulated", email: "simulated" };
  const simulated = ch.teams === "simulated" || ch.email === "simulated";
  const msgs = kind ? data.messages.filter((m) => m.kind === kind) : data.messages;
  return (
    <div className="space-y-5">
      <PageHeader icon={<BellRing size={18} aria-hidden />} title="Outbox"
        subtitle="Notifications the app queued in Lakebase: SLA reminders and escalations to managers, and recovery notices to employees." />
      {simulated && (
        <InlineAlert tone="warning" testId="simulated-banner">
          Teams and email are <b>simulated</b> unless configured: messages are recorded here with status SIMULATED and nothing is delivered.
          {" "}Teams: <b className={cx(ch.teams === "configured" && "text-success")}>{ch.teams}</b> · Email: <b className={cx(ch.email === "configured" && "text-success")}>{ch.email}</b>.
        </InlineAlert>
      )}
      <Card title={`${int(msgs.length)} message${msgs.length === 1 ? "" : "s"}`}
        actions={(
          <Field label="Kind" htmlFor={kindId} className="w-[200px]">
            <Select id={kindId} name="kind" value={kind} onChange={(e) => setKind(e.target.value)}>
              <option value="">All kinds</option>
              <option value="ESCALATION">Escalation</option>
              <option value="REMINDER">Reminder</option>
              <option value="RECOVERY_NOTICE">Recovery notice</option>
            </Select>
          </Field>
        )}>
        {msgs.length ? <ul className="space-y-2">{msgs.map((m) => <Message key={m.id} m={m} />)}</ul>
          : <EmptyState title="The outbox is empty" detail="Run the SLA check on the audit queue, or recover a finding, to queue a notice." />}
      </Card>
    </div>
  );
}
