import { AnimatePresence, motion } from "framer-motion";
import { AlertTriangle, CheckCircle2, Info, X } from "lucide-react";
import { createContext, useCallback, useContext, useRef, useState, type ReactNode } from "react";

export type ToastKind = "success" | "error" | "info";
interface ToastItem { id: number; kind: ToastKind; text: string }

const ToastContext = createContext<(kind: ToastKind, text: string) => void>(() => {});

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const seq = useRef(0);
  const dismiss = useCallback((id: number) => setItems((xs) => xs.filter((x) => x.id !== id)), []);
  const push = useCallback((kind: ToastKind, text: string) => {
    const id = ++seq.current;
    setItems((xs) => [...xs.slice(-3), { id, kind, text }]);
    setTimeout(() => dismiss(id), kind === "error" ? 9000 : 5000);
  }, [dismiss]);
  return (
    <ToastContext.Provider value={push}>
      {children}
      <div className="pointer-events-none fixed bottom-4 right-4 z-[1500] flex w-[min(92vw,420px)] flex-col gap-2" aria-live="polite">
        <AnimatePresence>
          {items.map((t) => (
            <motion.div key={t.id} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 8 }}
              transition={{ duration: 0.25, ease: "easeOut" }} role={t.kind === "error" ? "alert" : "status"} data-testid={`toast-${t.kind}`}
              className={`pointer-events-auto flex items-start gap-2.5 rounded-lg border bg-popover px-3.5 py-2.5 text-ui-sm shadow-xl ${
                t.kind === "error" ? "border-destructive/50" : t.kind === "success" ? "border-success/50" : "border-border"}`}>
              {t.kind === "error" ? <AlertTriangle size={16} className="mt-0.5 shrink-0 text-destructive" aria-hidden />
                : t.kind === "success" ? <CheckCircle2 size={16} className="mt-0.5 shrink-0 text-success" aria-hidden />
                  : <Info size={16} className="mt-0.5 shrink-0 text-info" aria-hidden />}
              <span className="min-w-0 flex-1 break-words">{t.text}</span>
              <button type="button" onClick={() => dismiss(t.id)} className="shrink-0 rounded p-0.5 text-muted-foreground hover:text-foreground" aria-label="Dismiss">
                <X size={14} aria-hidden />
              </button>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
    </ToastContext.Provider>
  );
}

export const useToast = () => useContext(ToastContext);
