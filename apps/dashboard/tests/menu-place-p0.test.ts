/** P0: Actions menu stays inside the viewport and flips above the button near the bottom edge. */
import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { placeMenu } from "../src/lib/menu-place";

const btn = (top: number) => ({ top, bottom: top + 36, left: 900, right: 980 });

describe("placeMenu", () => {
  it("opens below when there is room", () => {
    const p = placeMenu(btn(100), 1280, 800, "right");
    expect(p.top).toBe(140);
    expect(p.maxHeight).toBeLessThanOrEqual(320);
  });
  it("flips above and never leaves the screen when the button is near the bottom", () => {
    const p = placeMenu(btn(720), 1280, 800, "right");
    expect(p.top + p.maxHeight).toBeLessThanOrEqual(720);
    expect(p.top).toBeGreaterThanOrEqual(8);
    expect(p.maxHeight).toBeGreaterThanOrEqual(120);
  });
  it("clamps horizontally", () => {
    expect(placeMenu({ top: 10, bottom: 46, left: 1270, right: 1279 }, 1280, 800, "right").left).toBeLessThanOrEqual(1280 - 224 - 8);
  });
});

describe("Dropdown source", () => {
  const src = readFileSync(join(__dirname, "..", "src", "components", "Dropdown.tsx"), "utf8");
  it("renders in a body portal, fixed, scrollable, and scrolling inside the menu does not close it", () => {
    expect(src).toContain("createPortal(");
    expect(src).toMatch(/fixed z-\[60\]/);
    expect(src).toContain("overflow-y-auto overscroll-contain");
    expect(src).toContain('closest?.("[data-dropdown-menu]")');
    expect(src).not.toMatch(/addEventListener\("scroll", close/);
  });
});
