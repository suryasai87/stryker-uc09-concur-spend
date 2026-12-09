import { CheckCircle2, Flag, Undo2 } from "lucide-react";
import { useId, useState, type FormEvent, type ReactNode } from "react";
import { ApiError, apiPost } from "../../api/client";
import type { DispositionAction, DispositionRequest, DispositionResponse, Finding } from "../../api/types";
import { Masked } from "../../components/Masked";
import { Button, Dialog, Field, InlineAlert, Input, Textarea } from "../../components/ui";
import { usd } from "../../lib/format";

export const MIN_REASON = 5;
export const CONFLICT_TEXT = "Someone else changed this finding, reloaded";

const META: Record<DispositionAction, { title: string; verb: string; icon: ReactNode; variant: "success" | "danger" | "primary" }> = {
  APPROVE: { title: "Approve finding", verb: "Approve", icon: <CheckCircle2 size={14} aria-hidden />, variant: "success" },
  FLAG: { title: "Flag for follow-up", verb: "Flag", icon: <Flag size={14} aria-hidden />, variant: "primary" },
  RECOVER: { title: "Recover from employee", verb: "Recover", icon: <Undo2 size={14} aria-hidden />, variant: "danger" },
};

/** Approve / Flag / Recover with a required reason (and a recovery amount ≤ the entry amount for Recover). */
export function DispositionDialog({ finding, action, onClose, onDone, onConflict }: {
  finding: Finding | null; action: DispositionAction | null; onClose: () => void;
  onDone: (r: DispositionResponse, action: DispositionAction) => void; onConflict: () => void;
}) {
  const open = !!finding && !!action;
  return (
    <Dialog open={open} onClose={onClose} testId="disposition-dialog" title={action ? META[action].title : ""}
      subtitle={finding ? <>Entry <span className="font-mono">{finding.entry_id}</span> · {finding.expense_type} · {usd(finding.amount_usd)}</> : undefined}>
      {finding && action && <DispositionForm key={`${finding.entry_id}-${action}-${finding.version}`} finding={finding} action={action} onClose={onClose} onDone={onDone} onConflict={onConflict} />}
    </Dialog>
  );
}

function DispositionForm({ finding, action, onClose, onDone, onConflict }: {
  finding: Finding; action: DispositionAction; onClose: () => void;
  onDone: (r: DispositionResponse, action: DispositionAction) => void; onConflict: () => void;
}) {
  const ids = { reason: useId(), amount: useId() };
  const defaultRecovery = finding.potential_recovery_usd > 0 ? Math.min(finding.potential_recovery_usd, finding.amount_usd) : finding.amount_usd;
  const [reason, setReason] = useState("");
  const [amount, setAmount] = useState(String(Number(defaultRecovery.toFixed(2))));
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [serverError, setServerError] = useState<string | null>(null);

  const reasonError = reason.trim().length < MIN_REASON ? `Reason must be at least ${MIN_REASON} characters.` : null;
  const amountNum = Number(amount);
  const amountError = action !== "RECOVER" ? null
    : !amount.trim() || !Number.isFinite(amountNum) ? "Enter a recovery amount."
      : amountNum <= 0 ? "The recovery amount must be more than $0."
        : amountNum > finding.amount_usd + 1e-9 ? `The recovery amount cannot exceed the entry amount (${usd(finding.amount_usd)}).` : null;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setTried(true);
    setServerError(null);
    if (reasonError || amountError) return;
    const body: DispositionRequest = { action, reason: reason.trim(), expected_version: finding.version };
    if (action === "RECOVER") body.recovery_amount_usd = Math.round(amountNum * 100) / 100;
    setBusy(true);
    try {
      const r = await apiPost<DispositionResponse>(`/api/findings/${encodeURIComponent(finding.entry_id)}/disposition`, body);
      onDone(r, action);
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) { onConflict(); return; }
      setServerError(err instanceof ApiError ? err.detail : String(err));
    } finally {
      setBusy(false);
    }
  }

  const m = META[action];
  return (
    <form onSubmit={submit} noValidate className="space-y-3" data-testid="disposition-form">
      <div className="rounded-lg border border-border bg-background/40 p-2.5 text-ui-xs">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span><span className="text-muted-foreground">Employee </span><Masked value={finding.employee_name} /></span>
          <span><span className="text-muted-foreground">Vendor </span>{finding.vendor_name}</span>
          <span><span className="text-muted-foreground">AppZen </span>{finding.risk_level} · {Math.round(finding.risk_score)} · recommends {finding.recommended_action}</span>
        </div>
        {finding.flag_details && <p className="mt-1 text-muted-foreground">{finding.flag_details}</p>}
      </div>
      <Field label="Reason (required)" htmlFor={ids.reason} hint={`At least ${MIN_REASON} characters. Stored in the disposition history in Lakebase.`}>
        <Textarea id={ids.reason} name="reason" value={reason} onChange={(e) => setReason(e.target.value)} data-autofocus
          aria-invalid={tried && !!reasonError} aria-describedby={tried && reasonError ? `${ids.reason}-err` : undefined}
          placeholder={action === "APPROVE" ? "e.g. Receipt verified with the attendee list" : action === "FLAG" ? "e.g. Ask the manager to confirm the business purpose" : "e.g. Personal items on the hotel folio"} />
      </Field>
      {tried && reasonError && <p id={`${ids.reason}-err`} role="alert" className="text-ui-xs font-semibold text-destructive" data-testid="reason-error">{reasonError}</p>}
      {action === "RECOVER" && (
        <>
          <Field label="Recovery amount (USD)" htmlFor={ids.amount} hint={`AppZen potential recovery ${usd(finding.potential_recovery_usd)} · entry amount ${usd(finding.amount_usd)} (maximum).`}>
            <Input id={ids.amount} name="recovery_amount_usd" type="number" inputMode="decimal" min={0} step="0.01" max={finding.amount_usd} value={amount}
              onChange={(e) => setAmount(e.target.value)} aria-invalid={tried && !!amountError} />
          </Field>
          {tried && amountError && <p role="alert" className="text-ui-xs font-semibold text-destructive" data-testid="amount-error">{amountError}</p>}
        </>
      )}
      {serverError && <InlineAlert tone="destructive" testId="disposition-error">{serverError}</InlineAlert>}
      <div className="flex flex-wrap justify-end gap-2 pt-1">
        <Button variant="ghost" onClick={onClose}>Cancel</Button>
        <Button type="submit" variant={m.variant} icon={m.icon} busy={busy} data-testid="disposition-submit">{m.verb}</Button>
      </div>
    </form>
  );
}
