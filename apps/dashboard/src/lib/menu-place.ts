/** Menu placement (P0 fix). One job: where a fixed-position menu goes so it never leaves the viewport: flips above the button when the space below is short. */
export type Place = { top: number; left: number; maxHeight: number };

export function placeMenu(r: { top: number; bottom: number; left: number; right: number }, vw: number, vh: number, align: "left" | "right", w = 224, want = 320): Place {
  const gap = 4, edge = 8;
  const below = vh - r.bottom - gap - edge, above = r.top - gap - edge;
  const flip = below < Math.min(want, 200) && above > below;
  const maxHeight = Math.max(120, Math.min(want, flip ? above : below));
  const left = align === "right" ? Math.max(edge, Math.min(r.right - w, vw - w - edge)) : Math.max(edge, Math.min(r.left, vw - w - edge));
  return { top: flip ? Math.max(edge, r.top - gap - maxHeight) : r.bottom + gap, left, maxHeight };
}
