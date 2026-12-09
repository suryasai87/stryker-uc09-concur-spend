import { AlertTriangle, RotateCcw } from "lucide-react";
import { Component, type ErrorInfo, type ReactNode } from "react";

/** Contains a render failure: the shell (and every other page) keeps working. `resetKey` clears it on navigation. */
export class ErrorBoundary extends Component<{ children: ReactNode; resetKey?: string; label?: string }, { error: Error | null }> {
  state = { error: null as Error | null };
  static getDerivedStateFromError(error: Error) {
    return { error };
  }
  componentDidCatch(error: Error, info: ErrorInfo) {
    console.warn(`[${this.props.label ?? "app"}] render error:`, error.message, info.componentStack?.split("\n")[1]?.trim());
  }
  componentDidUpdate(prev: { resetKey?: string }) {
    if (prev.resetKey !== this.props.resetKey && this.state.error) this.setState({ error: null });
  }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div role="alert" data-testid="error-boundary" className="m-4 flex items-start gap-3 rounded-xl border border-destructive/40 bg-card p-5">
        <AlertTriangle size={18} className="mt-0.5 shrink-0 text-destructive" aria-hidden />
        <div className="min-w-0 flex-1">
          <div className="text-ui-md font-bold">{this.props.label ?? "This view"} hit an unexpected error</div>
          <p className="mt-1 break-words text-ui-sm text-muted-foreground">{this.state.error.message || "Unknown error"}. The rest of the app keeps working.</p>
        </div>
        <button type="button" onClick={() => this.setState({ error: null })}
          className="inline-flex items-center gap-1.5 rounded-md border border-border bg-secondary px-2.5 py-1 text-ui-xs font-semibold hover:bg-accent">
          <RotateCcw size={12} aria-hidden /> Try again
        </button>
      </div>
    );
  }
}
