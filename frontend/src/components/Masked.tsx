import { Lock } from "lucide-react";
import { MASK_TOOLTIP, isMasked } from "../lib/mask";
import { Tooltip, cx } from "./ui";

/**
 * Renders a value; when it is masked (contains "***", is listed in `maskedFields`, or `force` says the response
 * carried masked PII for this column) it gets a lock icon, muted mono styling and the "Masked by Unity Catalog column
 * mask" tooltip, so masking is always visible.
 */
export function Masked({ value, field, maskedFields, force, className, empty = "—" }: {
  value: string | null | undefined; field?: string; maskedFields?: readonly string[]; force?: boolean; className?: string; empty?: string;
}) {
  const v = value ?? "";
  if (!v) return <span className={cx("text-muted-foreground", className)}>{empty}</span>;
  if (!(force || isMasked(v, field, maskedFields))) return <span className={className}>{v}</span>;
  return (
    <Tooltip content={MASK_TOOLTIP}>
      <span tabIndex={0} data-testid="masked-value" data-field={field} aria-label={`${v} (${MASK_TOOLTIP})`}
        className={cx("inline-flex max-w-full items-center gap-1 rounded bg-muted/70 px-1 font-mono text-[0.92em] text-muted-foreground outline-none", className)}>
        <Lock size={11} className="shrink-0 text-warning" aria-hidden data-testid="lock-icon" />
        <span className="truncate">{v}</span>
      </span>
    </Tooltip>
  );
}
