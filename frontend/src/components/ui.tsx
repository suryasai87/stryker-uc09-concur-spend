// The app's small UI kit: cards, headers, buttons, chips, fields, dialog, drawer, tooltip, states, code blocks.
// Everything uses the HSL design tokens (bg-card, border-border, text-muted-foreground, bg-primary, …).
import { AnimatePresence, motion } from "framer-motion";
import { AlertTriangle, Check, Copy, Inbox, LoaderCircle, RotateCcw, X } from "lucide-react";
import {
  useEffect, useId, useRef, useState, type ButtonHTMLAttributes, type CSSProperties, type InputHTMLAttributes, type ReactNode,
  type SelectHTMLAttributes, type TextareaHTMLAttributes,
} from "react";
import { createPortal } from "react-dom";

export function cx(...c: (string | false | null | undefined)[]): string {
  return c.filter(Boolean).join(" ");
}

export const ENTER = { initial: { opacity: 0, y: 12 }, animate: { opacity: 1, y: 0 }, transition: { duration: 0.4, ease: "easeOut" as const } };

// ── layout ─────────────────────────────────────────────────────────────────────────────────────────────────
export function Card({ children, className, title, subtitle, actions, testId, delay = 0 }: {
  children: ReactNode; className?: string; title?: ReactNode; subtitle?: ReactNode; actions?: ReactNode; testId?: string; delay?: number;
}) {
  return (
    <motion.section {...ENTER} transition={{ ...ENTER.transition, delay }} data-testid={testId}
      className={cx("glass rounded-xl p-4 md:p-5", className)}>
      {(title || actions) && (
        <header className="mb-3 flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            {title && <h2 className="text-ui-md font-bold leading-tight">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-ui-xs text-muted-foreground">{subtitle}</p>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </header>
      )}
      {children}
    </motion.section>
  );
}

export function PageHeader({ title, subtitle, icon, actions }: { title: string; subtitle?: ReactNode; icon?: ReactNode; actions?: ReactNode }) {
  return (
    <motion.div {...ENTER} className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <h1 className="flex items-center gap-2.5 text-ui-2xl font-extrabold tracking-tight">
          {icon && <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-primary/15 text-primary">{icon}</span>}
          {title}
        </h1>
        {subtitle && <p className="mt-1 max-w-3xl text-ui-sm text-muted-foreground">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </motion.div>
  );
}

// ── buttons ────────────────────────────────────────────────────────────────────────────────────────────────
type BtnVariant = "primary" | "secondary" | "ghost" | "danger" | "success" | "outline";
export function Button({ variant = "secondary", size = "md", busy, icon, children, className, type = "button", ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: BtnVariant; size?: "sm" | "md"; busy?: boolean; icon?: ReactNode }) {
  const v: Record<BtnVariant, string> = {
    primary: "border-primary bg-primary text-primary-foreground hover:opacity-90",
    secondary: "border-border bg-secondary text-secondary-foreground hover:bg-accent",
    outline: "border-border bg-transparent text-foreground hover:bg-muted",
    ghost: "border-transparent bg-transparent text-foreground hover:bg-muted",
    danger: "border-destructive/60 bg-destructive/15 text-destructive hover:bg-destructive/25",
    success: "border-success/60 bg-success/15 text-success hover:bg-success/25",
  };
  return (
    <button type={type} disabled={rest.disabled || busy} aria-busy={busy || undefined}
      className={cx("inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-md border font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-50",
        size === "sm" ? "px-2 py-0.5 text-ui-xs" : "px-3 py-1.5 text-ui-sm", v[variant], className)} {...rest}>
      {busy ? <LoaderCircle size={size === "sm" ? 12 : 14} className="animate-spin" aria-hidden /> : icon}
      {children}
    </button>
  );
}

// ── chips / pills ──────────────────────────────────────────────────────────────────────────────────────────
export type Tone = "neutral" | "primary" | "success" | "warning" | "destructive" | "info" | "violet" | "teal";
const TONE: Record<Tone, string> = {
  neutral: "border-border bg-muted text-muted-foreground",
  primary: "border-primary/40 bg-primary/12 text-primary",
  success: "border-success/40 bg-success/12 text-success",
  warning: "border-warning/45 bg-warning/14 text-warning",
  destructive: "border-destructive/45 bg-destructive/14 text-destructive",
  info: "border-info/40 bg-info/12 text-info",
  violet: "border-violet/40 bg-violet/12 text-violet",
  teal: "border-db-teal/40 bg-db-teal/12 text-db-teal",
};
export function Chip({ tone = "neutral", children, className, icon, title, testId }: {
  tone?: Tone; children: ReactNode; className?: string; icon?: ReactNode; title?: string; testId?: string;
}) {
  return (
    <span title={title} data-testid={testId} data-tone={tone}
      className={cx("inline-flex items-center gap-1 whitespace-nowrap rounded-full border px-2 py-px text-ui-2xs font-semibold", TONE[tone], className)}>
      {icon}
      {children}
    </span>
  );
}

export const riskTone = (level: string | null | undefined): Tone =>
  level === "HIGH" ? "destructive" : level === "MEDIUM" ? "warning" : level === "LOW" ? "success" : "neutral";

export const severityTone = (s: string): Tone => (s === "high" ? "destructive" : s === "medium" ? "warning" : "info");

// ── tooltip (always in the DOM, shown on hover / focus) ─────────────────────────────────────────────────────
export function Tooltip({ content, children, className, side = "bottom", testId }: {
  content: ReactNode; children: ReactNode; className?: string; side?: "bottom" | "top"; testId?: string;
}) {
  const id = useId();
  const has = content !== null && content !== undefined && content !== false && content !== "";
  return (
    <span className={cx("group/tt relative inline-flex", className)} aria-describedby={has ? id : undefined}>
      {children}
      {has && <span role="tooltip" id={id} data-testid={testId}
        className={cx("pointer-events-none invisible absolute left-1/2 z-[1200] w-max max-w-[320px] -translate-x-1/2 rounded-md border border-border bg-popover px-2.5 py-1.5 text-left text-ui-xs font-normal leading-snug text-popover-foreground opacity-0 shadow-xl transition-opacity duration-150 group-focus-within/tt:visible group-focus-within/tt:opacity-100 group-hover/tt:visible group-hover/tt:opacity-100",
          side === "bottom" ? "top-full mt-1.5" : "bottom-full mb-1.5")}>
        {content}
      </span>}
    </span>
  );
}

// ── form fields (native elements, labelled) ────────────────────────────────────────────────────────────────
export function Field({ label, children, hint, htmlFor, className }: { label: string; children: ReactNode; hint?: ReactNode; htmlFor: string; className?: string }) {
  return (
    <div className={cx("flex min-w-0 flex-col gap-1", className)}>
      <label htmlFor={htmlFor} className="text-ui-2xs font-semibold uppercase tracking-[0.08em] text-muted-foreground">{label}</label>
      {children}
      {hint && <div className="text-ui-2xs text-muted-foreground">{hint}</div>}
    </div>
  );
}

const fieldCls = "w-full rounded-md border border-input bg-background/60 px-2.5 py-1.5 text-ui-sm text-foreground outline-none transition focus:border-ring focus:ring-2 focus:ring-ring/30 disabled:opacity-60";

export function Select({ className, ...rest }: SelectHTMLAttributes<HTMLSelectElement>) {
  return <select className={cx(fieldCls, "pr-7", className)} {...rest} />;
}
export function Input({ className, ...rest }: InputHTMLAttributes<HTMLInputElement>) {
  return <input className={cx(fieldCls, className)} {...rest} />;
}
export function Textarea({ className, ...rest }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea className={cx(fieldCls, "min-h-[84px] resize-y", className)} {...rest} />;
}

// ── states ─────────────────────────────────────────────────────────────────────────────────────────────────
export function Skeleton({ className, style }: { className?: string; style?: CSSProperties }) {
  return <div className={cx("skeleton rounded-md", className)} style={style} aria-hidden />;
}

export function PageLoading({ label = "Loading" }: { label?: string }) {
  return (
    <div role="status" aria-label={label} className="space-y-4">
      <Skeleton className="h-9 w-72" />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-24" />)}</div>
      <Skeleton className="h-72" />
    </div>
  );
}

export function EmptyState({ title, detail, icon, action }: { title: string; detail?: ReactNode; icon?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-border px-6 py-10 text-center" data-testid="empty-state">
      <span className="grid h-10 w-10 place-items-center rounded-full bg-muted text-muted-foreground">{icon ?? <Inbox size={18} aria-hidden />}</span>
      <div className="text-ui-md font-semibold">{title}</div>
      {detail && <div className="max-w-md text-ui-sm text-muted-foreground">{detail}</div>}
      {action}
    </div>
  );
}

export function ErrorState({ title = "Could not load this data", detail, onRetry }: { title?: string; detail?: ReactNode; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex items-start gap-3 rounded-xl border border-destructive/40 bg-destructive/8 p-4" data-testid="error-state">
      <AlertTriangle size={18} className="mt-0.5 shrink-0 text-destructive" aria-hidden />
      <div className="min-w-0 flex-1">
        <div className="text-ui-md font-semibold">{title}</div>
        {detail && <div className="mt-0.5 break-words text-ui-sm text-muted-foreground">{detail}</div>}
      </div>
      {onRetry && <Button size="sm" icon={<RotateCcw size={12} aria-hidden />} onClick={onRetry}>Retry</Button>}
    </div>
  );
}

export function InlineAlert({ tone = "warning", children, icon, testId }: { tone?: Tone; children: ReactNode; icon?: ReactNode; testId?: string }) {
  return (
    <div role={tone === "destructive" ? "alert" : "status"} data-testid={testId}
      className={cx("flex items-start gap-2 rounded-lg border px-3 py-2 text-ui-sm", TONE[tone])}>
      {icon ?? <AlertTriangle size={15} className="mt-0.5 shrink-0" aria-hidden />}
      <div className="min-w-0 flex-1 text-foreground/90">{children}</div>
    </div>
  );
}

// ── modal dialog + side drawer ─────────────────────────────────────────────────────────────────────────────
function useModal(open: boolean, onClose: () => void) {
  const panel = useRef<HTMLDivElement>(null);
  const opener = useRef<Element | null>(null);
  // callers pass inline closures: keep the latest in a ref so a parent re-render never re-runs the open/close effect
  // (its cleanup returns focus to the opener, which would steal focus while the user is typing)
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    if (!open) return undefined;
    opener.current = document.activeElement;
    const t = setTimeout(() => {
      const p = panel.current;
      if (!p || p.contains(document.activeElement)) return; // the user is already working inside the dialog
      const first = p.querySelector<HTMLElement>("[data-autofocus]") ?? p.querySelector<HTMLElement>("input, textarea, select");
      (first ?? p).focus();
    }, 20);
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") close.current(); };
    document.addEventListener("keydown", onKey);
    return () => {
      clearTimeout(t);
      document.removeEventListener("keydown", onKey);
      const o = opener.current as HTMLElement | null;
      if (o && typeof o.focus === "function" && o.isConnected) o.focus();
    };
  }, [open]);
  return panel;
}

export function Dialog({ open, onClose, title, subtitle, children, footer, width = 520, testId = "dialog" }: {
  open: boolean; onClose: () => void; title: ReactNode; subtitle?: ReactNode; children: ReactNode; footer?: ReactNode; width?: number; testId?: string;
}) {
  const titleId = useId();
  const panel = useModal(open, onClose);
  if (typeof document === "undefined") return null;
  return createPortal(
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-[1300] grid place-items-center p-4">
          <motion.div className="absolute inset-0 bg-black/55" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose} aria-hidden />
          <motion.div ref={panel} role="dialog" aria-modal="true" aria-labelledby={titleId} tabIndex={-1} data-testid={testId}
            initial={{ opacity: 0, y: 12, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 8 }}
            transition={{ type: "spring", stiffness: 260, damping: 28 }}
            style={{ width: `min(100%, ${width}px)` }} className="relative max-h-[90vh] overflow-y-auto rounded-xl border border-border bg-popover p-5 shadow-2xl outline-none">
            <div className="mb-3 flex items-start justify-between gap-3">
              <div className="min-w-0">
                <h2 id={titleId} className="text-ui-lg font-bold">{title}</h2>
                {subtitle && <p className="mt-0.5 text-ui-sm text-muted-foreground">{subtitle}</p>}
              </div>
              <button type="button" onClick={onClose} aria-label="Close" className="rounded-md p-1 text-muted-foreground hover:bg-muted hover:text-foreground"><X size={16} aria-hidden /></button>
            </div>
            {children}
            {footer && <div className="mt-4 flex flex-wrap justify-end gap-2">{footer}</div>}
          </motion.div>
        </div>
      )}
    </AnimatePresence>,
    document.body,
  );
}

export function SideDrawer({ open, onClose, title, subtitle, children, width = 520, testId = "side-drawer" }: {
  open: boolean; onClose: () => void; title: ReactNode; subtitle?: ReactNode; children: ReactNode; width?: number; testId?: string;
}) {
  const titleId = useId();
  const panel = useModal(open, onClose);
  if (typeof document === "undefined") return null;
  return createPortal(
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-[1250] flex justify-end">
          <motion.div className="absolute inset-0 bg-black/45" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose} aria-hidden />
          <motion.div ref={panel} role="dialog" aria-modal="true" aria-labelledby={titleId} tabIndex={-1} data-testid={testId}
            initial={{ x: width }} animate={{ x: 0 }} exit={{ x: width }} transition={{ type: "spring", stiffness: 260, damping: 30 }}
            style={{ width: `min(100vw, ${width}px)` }} className="relative flex h-full flex-col border-l border-border bg-popover shadow-2xl outline-none">
            <div className="flex items-start justify-between gap-3 border-b border-border px-5 py-4">
              <div className="min-w-0">
                <h2 id={titleId} className="break-words text-ui-lg font-bold">{title}</h2>
                {subtitle && <p className="mt-0.5 text-ui-sm text-muted-foreground">{subtitle}</p>}
              </div>
              <button type="button" onClick={onClose} aria-label="Close" className="rounded-md p-1 text-muted-foreground hover:bg-muted hover:text-foreground"><X size={16} aria-hidden /></button>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">{children}</div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>,
    document.body,
  );
}

// ── code + copy ────────────────────────────────────────────────────────────────────────────────────────────
export function CopyButton({ text, label = "Copy" }: { text: string; label?: string }) {
  const [done, setDone] = useState(false);
  useEffect(() => {
    if (!done) return undefined;
    const t = setTimeout(() => setDone(false), 1600);
    return () => clearTimeout(t);
  }, [done]);
  return (
    <Button size="sm" variant="ghost" aria-label={done ? "Copied" : label}
      icon={done ? <Check size={12} className="text-success" aria-hidden /> : <Copy size={12} aria-hidden />}
      onClick={() => {
        void navigator.clipboard?.writeText(text).then(() => setDone(true), () => setDone(false));
      }}>
      {done ? "Copied" : label}
    </Button>
  );
}

export function CodeBlock({ code, label, className }: { code: string; label?: string; className?: string }) {
  return (
    <div className={cx("overflow-hidden rounded-lg border border-border bg-background/70", className)}>
      <div className="flex items-center justify-between gap-2 border-b border-border px-3 py-1">
        <span className="truncate font-mono text-ui-2xs text-muted-foreground">{label ?? "sql"}</span>
        <CopyButton text={code} />
      </div>
      <pre className="max-h-[360px] overflow-auto p-3 font-mono text-ui-xs leading-relaxed text-foreground/90"><code>{code}</code></pre>
    </div>
  );
}

// ── data table shell ───────────────────────────────────────────────────────────────────────────────────────
export function TableWrap({ children, label, className }: { children: ReactNode; label: string; className?: string }) {
  return (
    <div className={cx("overflow-x-auto rounded-lg border border-border", className)}>
      <table aria-label={label} className="w-full border-collapse text-ui-sm">{children}</table>
    </div>
  );
}
export const th = "whitespace-nowrap border-b border-border bg-muted/60 px-3 py-2 text-left text-ui-2xs font-bold uppercase tracking-[0.08em] text-muted-foreground";
export const td = "border-b border-border/60 px-3 py-2 align-top";

export function Bar({ value, max, tone = "primary", label, className }: { value: number; max: number; tone?: Tone; label?: string; className?: string }) {
  const w = max > 0 ? Math.max(0, Math.min(100, (value / max) * 100)) : 0;
  const color: Record<Tone, string> = {
    neutral: "bg-muted-foreground", primary: "bg-primary", success: "bg-success", warning: "bg-warning", destructive: "bg-destructive",
    info: "bg-info", violet: "bg-violet", teal: "bg-db-teal",
  };
  return (
    <div className={cx("h-1.5 w-full overflow-hidden rounded-full bg-muted", className)} role="meter" aria-valuemin={0} aria-valuemax={max} aria-valuenow={value} aria-label={label}>
      <motion.div className={cx("h-full rounded-full", color[tone])} initial={{ width: 0 }} animate={{ width: `${w}%` }} transition={{ duration: 0.6, ease: "easeOut" }} />
    </div>
  );
}
