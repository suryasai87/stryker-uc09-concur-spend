import { motion } from "framer-motion";
import type { ReactNode } from "react";
import { cx, type Tone } from "./ui";

const ACCENT: Record<Tone, string> = {
  neutral: "text-muted-foreground", primary: "text-primary", success: "text-success", warning: "text-warning",
  destructive: "text-destructive", info: "text-info", violet: "text-violet", teal: "text-db-teal",
};

/** A KPI tile: label, big value, optional sub-line; `testId` lets tests find each tile. */
export function Kpi({ label, value, sub, icon, tone = "primary", testId, delay = 0 }: {
  label: string; value: ReactNode; sub?: ReactNode; icon?: ReactNode; tone?: Tone; testId?: string; delay?: number;
}) {
  return (
    <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4, ease: "easeOut", delay }}
      data-testid={testId} className="glass card-hover min-w-0 rounded-xl p-3.5">
      <div className="flex items-center justify-between gap-2">
        <span className="truncate text-ui-2xs font-bold uppercase tracking-[0.1em] text-muted-foreground">{label}</span>
        {icon && <span className={cx("shrink-0", ACCENT[tone])}>{icon}</span>}
      </div>
      <div className="num mt-1.5 truncate text-ui-xl font-bold" data-testid={testId ? `${testId}-value` : undefined}>{value}</div>
      {sub && <div className="mt-0.5 truncate text-ui-xs text-muted-foreground">{sub}</div>}
    </motion.div>
  );
}
