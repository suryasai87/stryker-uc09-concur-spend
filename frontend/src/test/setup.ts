import "@testing-library/jest-dom/vitest";
import { cleanup, configure } from "@testing-library/react";
import { MotionGlobalConfig } from "framer-motion";
import { afterEach, vi } from "vitest";

// lazy page chunks (and recharts / React Flow) take a moment to load on the first test of a file
configure({ asyncUtilTimeout: 5000 });

// exit animations finish instantly in jsdom (AnimatePresence would otherwise keep closed dialogs mounted)
MotionGlobalConfig.skipAnimations = true;

// ── jsdom gaps used by framer-motion, recharts and React Flow ─────────────────────────────────────────────
if (!window.matchMedia) {
  Object.defineProperty(window, "matchMedia", {
    writable: true,
    value: (query: string) => ({
      matches: false, media: query, onchange: null,
      addListener: () => {}, removeListener: () => {}, addEventListener: () => {}, removeEventListener: () => {}, dispatchEvent: () => false,
    }),
  });
}

class ResizeObserverShim {
  private cb: ResizeObserverCallback;
  constructor(cb: ResizeObserverCallback) { this.cb = cb; }
  observe(target: Element) {
    this.cb([{ target, contentRect: { width: 1200, height: 800 } } as unknown as ResizeObserverEntry], this as unknown as ResizeObserver);
  }
  unobserve() {}
  disconnect() {}
}
if (!("ResizeObserver" in globalThis)) (globalThis as unknown as { ResizeObserver: unknown }).ResizeObserver = ResizeObserverShim;

if (!("DOMMatrixReadOnly" in globalThis)) {
  // xyflow reads the viewport zoom from `new DOMMatrixReadOnly(transform).m22`
  class DOMMatrixReadOnlyShim {
    m22: number; a = 1; b = 0; c = 0; d = 1; e = 0; f = 0;
    constructor(init?: string | number[]) {
      const s = typeof init === "string" ? init.match(/scale\(([0-9.]+)\)/) : null;
      this.m22 = s ? Number(s[1]) : 1;
    }
  }
  (globalThis as unknown as { DOMMatrixReadOnly: unknown }).DOMMatrixReadOnly = DOMMatrixReadOnlyShim;
  (globalThis as unknown as { DOMMatrix: unknown }).DOMMatrix = DOMMatrixReadOnlyShim;
}

if (!Element.prototype.scrollTo) Element.prototype.scrollTo = function scrollTo() {} as typeof Element.prototype.scrollTo;
if (!Element.prototype.scrollIntoView) Element.prototype.scrollIntoView = function scrollIntoView() {};
Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: vi.fn(async () => {}) } });

afterEach(() => {
  cleanup();
  try { localStorage.clear(); } catch { /* private mode */ }
  document.documentElement.className = "dark";
});
