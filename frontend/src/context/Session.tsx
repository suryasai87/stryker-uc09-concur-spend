import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { ApiError, apiGet, readViewAs, writeViewAs } from "../api/client";
import type { AppRole, Me, PersonasResponse, Worker } from "../api/types";
import { DataVersionContext } from "../api/useApi";

export interface Session {
  me: Me | null;
  meError: ApiError | null;
  meLoading: boolean;
  /** Worker id the admin is viewing as (persisted in localStorage `uc09.viewAs`), else null. */
  viewAs: string | null;
  setViewAs: (workerId: string | null) => void;
  /** The persona being viewed (from /api/me, else from the persona list). */
  viewAsWorker: Worker | null;
  isViewingAs: boolean;
  personas: Worker[];
  personasLoading: boolean;
  personasError: ApiError | null;
  hasRole: (...roles: AppRole[]) => boolean;
  reloadMe: () => void;
}

const SessionContext = createContext<Session | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [viewAs, setViewAsState] = useState<string | null>(readViewAs);
  const [version, setVersion] = useState(0);
  const [me, setMe] = useState<Me | null>(null);
  const [meError, setMeError] = useState<ApiError | null>(null);
  const [meLoading, setMeLoading] = useState(true);
  const [personas, setPersonas] = useState<Worker[]>([]);
  const [personasLoading, setPersonasLoading] = useState(false);
  const [personasError, setPersonasError] = useState<ApiError | null>(null);

  useEffect(() => {
    const ctrl = new AbortController();
    setMeLoading(true);
    apiGet<Me>("/api/me", ctrl.signal)
      .then((m) => {
        if (ctrl.signal.aborted) return;
        setMe(m);
        setMeError(null);
        setMeLoading(false);
      })
      .catch((e: unknown) => {
        if (ctrl.signal.aborted) return;
        setMeError(e instanceof ApiError ? e : new ApiError(0, String(e)));
        setMeLoading(false);
      });
    return () => ctrl.abort();
  }, [version]);

  const canViewAs = !!me?.can_view_as;
  useEffect(() => {
    if (!canViewAs) return undefined;
    const ctrl = new AbortController();
    setPersonasLoading(true);
    apiGet<PersonasResponse>("/api/personas", ctrl.signal)
      .then((r) => {
        if (ctrl.signal.aborted) return;
        setPersonas(Array.isArray(r?.personas) ? r.personas : []);
        setPersonasError(null);
        setPersonasLoading(false);
      })
      .catch((e: unknown) => {
        if (ctrl.signal.aborted) return;
        setPersonasError(e instanceof ApiError ? e : new ApiError(0, String(e)));
        setPersonasLoading(false);
      });
    return () => ctrl.abort();
  }, [canViewAs]);

  // A stale choice from an earlier admin session: non-admins cannot view as anyone (the server ignores the header).
  useEffect(() => {
    if (me && !me.can_view_as && viewAs) {
      writeViewAs(null);
      setViewAsState(null);
    }
  }, [me, viewAs]);

  const setViewAs = useCallback((workerId: string | null) => {
    const next = workerId && workerId.trim() ? workerId.trim() : null;
    writeViewAs(next);
    setViewAsState(next);
    setVersion((v) => v + 1); // refetch everything on screen under the new scope
  }, []);

  const reloadMe = useCallback(() => setVersion((v) => v + 1), []);

  const value = useMemo<Session>(() => {
    const isViewingAs = !!viewAs && (me ? me.can_view_as : true);
    const viewAsWorker = isViewingAs ? (me?.view_as ?? personas.find((p) => p.worker_id === viewAs) ?? null) : null;
    return {
      me, meError, meLoading, viewAs: isViewingAs ? viewAs : null, setViewAs, viewAsWorker, isViewingAs,
      personas, personasLoading, personasError,
      hasRole: (...roles: AppRole[]) => !!me?.app_roles?.some((r) => roles.includes(r)),
      reloadMe,
    };
  }, [me, meError, meLoading, viewAs, setViewAs, personas, personasLoading, personasError, reloadMe]);

  return (
    <SessionContext.Provider value={value}>
      <DataVersionContext.Provider value={version}>{children}</DataVersionContext.Provider>
    </SessionContext.Provider>
  );
}

const FALLBACK: Session = {
  me: null, meError: null, meLoading: false, viewAs: null, setViewAs: () => {}, viewAsWorker: null, isViewingAs: false,
  personas: [], personasLoading: false, personasError: null, hasRole: () => false, reloadMe: () => {},
};

export function useSession(): Session {
  return useContext(SessionContext) ?? FALLBACK;
}

/** Why a write is not allowed for this viewer (null = allowed). */
export function writeBlockReason(s: Session, roles: AppRole[], what = "act"): string | null {
  if (s.isViewingAs) return `Read-only while viewing as an employee. Exit "View as" to ${what}.`;
  if (!s.me && s.meLoading) return "Checking your access…";
  if (!s.me) return "Your identity could not be loaded, so changes are disabled.";
  if (!s.hasRole(...roles)) return `Requires the ${roles.map((r) => r.replace("_", " ")).join(" or ")} app role.`;
  return null;
}
