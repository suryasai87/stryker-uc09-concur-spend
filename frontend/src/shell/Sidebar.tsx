import { ChevronsLeft, ChevronsRight, Lock, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { cx } from "../components/ui";
import { useSession } from "../context/Session";
import { NAV, SIDEBAR_KEY, isActive } from "./nav";

function readCollapsed(): boolean {
  try { return localStorage.getItem(SIDEBAR_KEY) === "true"; } catch { return false; }
}

function NavLinks({ narrow, onNavigate }: { narrow: boolean; onNavigate?: () => void }) {
  const { pathname } = useLocation();
  const { me } = useSession();
  return (
    <ul className="space-y-0.5" data-testid="nav-list">
      {NAV.map(({ path, label, icon: Icon, adminOnly }) => {
        const on = isActive(path, pathname);
        const locked = adminOnly && me && !me.is_admin;
        return (
          <li key={path}>
            <Link to={path} onClick={onNavigate} title={narrow ? label : undefined} aria-current={on ? "page" : undefined}
              data-testid={`nav-${path === "/" ? "how-it-works" : path.slice(1)}`}
              className={cx("group relative flex items-center gap-2.5 rounded-lg px-2.5 py-[7px] text-ui-sm font-medium transition",
                on ? "bg-primary/14 text-foreground" : "text-sidebar-foreground/85 hover:bg-sidebar-border/70 hover:text-foreground",
                narrow && "justify-center")}>
              {on && <span className="absolute inset-y-1.5 left-0 w-[3px] rounded-r bg-sidebar-accent" aria-hidden />}
              <Icon size={16} className={cx("shrink-0", on && "text-primary")} aria-hidden />
              {narrow ? <span className="sr-only">{label}</span> : <span className="truncate">{label}</span>}
              {!narrow && locked && <Lock size={11} className="ml-auto text-muted-foreground" aria-label="admins only" />}
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

/** Collapsible left sidebar (collapse persisted in localStorage); below md it is an overlay drawer. */
export function Sidebar({ mobileOpen, onClose }: { mobileOpen: boolean; onClose: () => void }) {
  const [collapsed, setCollapsed] = useState(readCollapsed);
  useEffect(() => {
    try { localStorage.setItem(SIDEBAR_KEY, String(collapsed)); } catch { /* private mode */ }
  }, [collapsed]);

  return (
    <>
      <aside aria-label="Main navigation" data-testid="sidebar" data-collapsed={collapsed ? "true" : "false"}
        className={cx("hidden shrink-0 flex-col border-r border-sidebar-border bg-sidebar text-sidebar-foreground transition-[width] duration-300 md:flex",
          collapsed ? "w-[60px]" : "w-[236px]")}>
        <nav className="flex-1 overflow-y-auto px-2 py-3" aria-label="Pages">
          {!collapsed && <div className="mb-1.5 px-2.5 text-[10.5px] font-extrabold uppercase tracking-[0.16em] text-sidebar-foreground/50">UC09 · Concur spend</div>}
          <NavLinks narrow={collapsed} />
        </nav>
        <button type="button" onClick={() => setCollapsed((c) => !c)} data-testid="sidebar-collapse" aria-expanded={!collapsed}
          className="flex items-center justify-center gap-2 border-t border-sidebar-border p-2.5 text-ui-xs text-muted-foreground hover:bg-sidebar-border/70 hover:text-foreground"
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}>
          {collapsed ? <ChevronsRight size={16} aria-hidden /> : <><ChevronsLeft size={16} aria-hidden /> Collapse</>}
        </button>
      </aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-[1100] md:hidden" data-testid="mobile-nav">
          <div className="absolute inset-0 bg-black/55" onClick={onClose} aria-hidden />
          <aside aria-label="Mobile navigation" className="absolute bottom-0 left-0 top-0 flex w-[270px] flex-col border-r border-sidebar-border bg-sidebar text-sidebar-foreground shadow-2xl">
            <div className="flex items-center justify-between px-3 py-3">
              <span className="text-ui-xs font-bold uppercase tracking-widest text-muted-foreground">Navigate</span>
              <button type="button" onClick={onClose} className="rounded p-1 hover:bg-sidebar-border" aria-label="Close navigation"><X size={16} aria-hidden /></button>
            </div>
            <nav className="flex-1 overflow-y-auto px-2 pb-3" aria-label="Pages (mobile)"><NavLinks narrow={false} onNavigate={onClose} /></nav>
          </aside>
        </div>
      )}
    </>
  );
}
