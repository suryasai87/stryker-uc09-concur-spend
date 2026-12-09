import { Menu, Moon, Sun, UserRound } from "lucide-react";
import { PiiBadge, SourcePill } from "../components/SourcePill";
import { Tooltip } from "../components/ui";
import { usePageMetaValue } from "../context/PageMeta";
import { useSession } from "../context/Session";
import { useTheme } from "../context/Theme";
import { useMediaQuery } from "../lib/useMediaQuery";
import { ViewAsSwitcher } from "./ViewAs";

function Logo() {
  return (
    <svg width="28" height="28" viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="7" fill="hsl(var(--primary))" />
      <path d="M8 21l5-10 4 7 3-4 4 7" stroke="hsl(var(--primary-foreground))" strokeWidth="2.6" fill="none" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function Navbar({ onMenu }: { onMenu: () => void }) {
  const { theme, toggle } = useTheme();
  const s = useSession();
  const pageMeta = usePageMetaValue();
  const meta = pageMeta ?? s.me?.meta ?? null;
  const roles = s.me?.app_roles ?? [];
  const md = useMediaQuery("(min-width: 768px)");
  const lg = useMediaQuery("(min-width: 1024px)");
  return (
    <header className="z-[1000] flex h-14 shrink-0 items-center gap-2 border-b border-border bg-background/85 px-3 backdrop-blur md:px-4" data-testid="navbar">
      <button type="button" onClick={onMenu} className="rounded-md p-1.5 text-muted-foreground hover:bg-muted md:hidden" aria-label="Open navigation">
        <Menu size={18} aria-hidden />
      </button>
      <a href="/" className="flex shrink-0 items-center gap-2" aria-label="Concur Spend · Stryker home">
        <Logo />
        <span className="hidden text-ui-md font-extrabold tracking-tight sm:inline">Concur Spend · Stryker</span>
      </a>
      {md && (
        <div className="ml-2 flex min-w-0 items-center gap-2">
          <SourcePill meta={meta} personaName={s.viewAsWorker?.name} />
          <PiiBadge meta={meta} />
        </div>
      )}
      <div className="ml-auto flex min-w-0 items-center gap-2">
        {lg && <ViewAsSwitcher />}
        {s.me && (
          <Tooltip content={(
            <span className="block space-y-0.5">
              <span className="block font-semibold">{s.me.email}</span>
              <span className="block">App roles: {roles.length ? roles.join(", ") : "none"}</span>
              <span className="block">UC entitlements: {s.me.data_entitlements?.length ? s.me.data_entitlements.join(", ") : "none"}</span>
              <span className="block">On-behalf-of-user: {s.me.obo_available ? "available" : "not available (app rule)"}</span>
            </span>
          )}>
            <span tabIndex={0} data-testid="identity-chip" className="hidden items-center gap-1.5 rounded-full border border-border bg-card px-2 py-0.5 text-ui-xs outline-none sm:inline-flex">
              <UserRound size={13} className="text-muted-foreground" aria-hidden />
              <span className="max-w-[180px] truncate font-medium">{s.me.email}</span>
              {roles.map((r) => (
                <span key={r} className="rounded bg-muted px-1 text-[10px] font-bold uppercase tracking-wide text-muted-foreground">{r.replace("_", " ")}</span>
              ))}
            </span>
          </Tooltip>
        )}
        <button type="button" onClick={toggle} data-testid="theme-toggle" className="rounded-md p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground"
          aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}>
          {theme === "dark" ? <Sun size={17} aria-hidden /> : <Moon size={17} aria-hidden />}
        </button>
      </div>
    </header>
  );
}

/** Compact second row on narrow screens: the pill, PII badge and the view-as switcher stay reachable. */
export function NavbarSubrow() {
  const s = useSession();
  const pageMeta = usePageMetaValue();
  const meta = pageMeta ?? s.me?.meta ?? null;
  const md = useMediaQuery("(min-width: 768px)");
  const lg = useMediaQuery("(min-width: 1024px)");
  const pill = !md && !!meta;
  const switcher = !lg && !!s.me?.can_view_as;
  if (!pill && !switcher) return null;
  return (
    <div className="flex flex-wrap items-center gap-2 border-b border-border bg-background/70 px-3 py-1.5" data-testid="navbar-subrow">
      {pill && <span className="flex items-center gap-2"><SourcePill meta={meta} personaName={s.viewAsWorker?.name} compact /><PiiBadge meta={meta} /></span>}
      {switcher && <ViewAsSwitcher />}
    </div>
  );
}
