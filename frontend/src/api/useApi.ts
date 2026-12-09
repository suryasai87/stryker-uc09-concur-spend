import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { ApiError, apiGet } from "./client";

/**
 * Bumped whenever the data the server would return changes for everyone on screen (the admin switched
 * "View as employee", or exited it): every mounted useApi refetches.
 */
export const DataVersionContext = createContext(0);

export interface ApiState<T> {
  data: T | null;
  error: ApiError | null;
  loading: boolean;
  reload: () => void;
}

/** GET `path` (null = do not fetch). Refetches on path change, on reload() and on a data-version bump. */
export function useApi<T>(path: string | null): ApiState<T> {
  const version = useContext(DataVersionContext);
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState<boolean>(path !== null);
  const [tick, setTick] = useState(0);
  const lastPath = useRef<string | null>(path);

  useEffect(() => {
    if (path === null) {
      setLoading(false);
      return undefined;
    }
    if (lastPath.current !== path) {
      lastPath.current = path;
      setData(null);
    }
    const ctrl = new AbortController();
    setLoading(true);
    setError(null);
    apiGet<T>(path, ctrl.signal)
      .then((d) => {
        if (ctrl.signal.aborted) return;
        setData(d);
        setLoading(false);
      })
      .catch((e: unknown) => {
        if (ctrl.signal.aborted) return;
        setError(e instanceof ApiError ? e : new ApiError(0, e instanceof Error ? e.message : String(e)));
        setLoading(false);
      });
    return () => ctrl.abort();
  }, [path, tick, version]);

  const reload = useCallback(() => setTick((n) => n + 1), []);
  return { data, error, loading, reload };
}
