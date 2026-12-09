import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import type { Meta } from "../api/types";

const PageMetaContext = createContext<{ meta: Meta | null; setMeta: (m: Meta | null) => void }>({ meta: null, setMeta: () => {} });

/** Each page publishes its response `meta`; the navbar source pill and PII badge read it. */
export function PageMetaProvider({ children }: { children: ReactNode }) {
  const [meta, setMeta] = useState<Meta | null>(null);
  return <PageMetaContext.Provider value={{ meta, setMeta }}>{children}</PageMetaContext.Provider>;
}

export const usePageMetaValue = () => useContext(PageMetaContext).meta;

/** Publish this page's meta while it is mounted (cleared on unmount so the next page never shows a stale pill). */
export function usePageMeta(meta: Meta | null | undefined): void {
  const { setMeta } = useContext(PageMetaContext);
  const key = meta ? JSON.stringify(meta) : "";
  useEffect(() => {
    setMeta(meta ?? null);
  }, [key, setMeta]);
  useEffect(() => () => setMeta(null), [setMeta]);
}
