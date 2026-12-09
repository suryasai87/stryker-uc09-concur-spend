import { onTestFinished, vi } from "vitest";

/**
 * jsdom cannot decode images or rasterise: a fake Image that "loads" and a 2D context that records the draw.
 * The canvas prototype methods are replaced directly and put back when the calling test finishes.
 */
export function fakeRaster(blobs: (Blob | null)[] = []) {
  class FakeImage {
    onload: (() => void) | null = null;
    onerror: (() => void) | null = null;
    decoding = "";
    set src(_v: string) { setTimeout(() => this.onload?.(), 0); }
  }
  vi.stubGlobal("Image", FakeImage);
  const proto = HTMLCanvasElement.prototype;
  const original = { getContext: proto.getContext, toBlob: proto.toBlob };
  const sizes: [number, number][] = [];
  const ctx = { drawImage: vi.fn(), imageSmoothingQuality: "" };
  proto.getContext = function getContext(this: HTMLCanvasElement) {
    sizes.push([this.width, this.height]);
    return ctx as unknown as CanvasRenderingContext2D;
  } as unknown as typeof proto.getContext;
  let i = 0;
  proto.toBlob = function toBlob(cb: BlobCallback) {
    const next = i < blobs.length ? blobs[i] : new Blob(["\x89PNG"], { type: "image/png" });
    i += 1;
    cb(next);
  };
  onTestFinished(() => {
    proto.getContext = original.getContext;
    proto.toBlob = original.toBlob;
  });
  return { ctx, sizes };
}

/** Records <a download> clicks instead of navigating (restored when the test finishes). */
export function captureDownloads(onClick: (a: HTMLAnchorElement) => void = () => {}) {
  const proto = HTMLAnchorElement.prototype;
  const original = proto.click;
  proto.click = function click(this: HTMLAnchorElement) { onClick(this); };
  onTestFinished(() => { proto.click = original; });
}
