import { Suspense, useEffect, useRef, useState } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { ErrorBoundary } from "../components/ErrorBoundary";
import { PageLoading } from "../components/ui";
import { Navbar, NavbarSubrow } from "./Navbar";
import { Sidebar } from "./Sidebar";
import { ViewAsBanner } from "./ViewAs";

/** App shell: fixed navbar + collapsible sidebar + one scrollable <main>. Each route gets its own ErrorBoundary. */
export function Layout() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const { pathname } = useLocation();
  const main = useRef<HTMLElement | null>(null);
  useEffect(() => {
    main.current?.scrollTo?.({ top: 0 });
    setMobileOpen(false);
  }, [pathname]);
  return (
    <div className="app-ambient flex flex-col" style={{ height: "100vh" }}>
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-[2000] focus:rounded focus:bg-primary focus:px-3 focus:py-1.5 focus:text-primary-foreground">Skip to content</a>
      <Navbar onMenu={() => setMobileOpen(true)} />
      <NavbarSubrow />
      <ViewAsBanner />
      <div className="flex min-h-0 flex-1">
        <Sidebar mobileOpen={mobileOpen} onClose={() => setMobileOpen(false)} />
        <main id="main" ref={main} className="min-w-0 flex-1 overflow-y-auto" data-testid="main">
          <div className="mx-auto w-full max-w-[1680px] px-4 py-5 md:px-6 md:py-6">
            <ErrorBoundary resetKey={pathname} label="This page">
              <Suspense fallback={<PageLoading />}>
                <Outlet />
              </Suspense>
            </ErrorBoundary>
          </div>
        </main>
      </div>
    </div>
  );
}
