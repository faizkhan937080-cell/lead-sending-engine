import { describe, expect, it } from "vitest";
import { THEME_BOOT, THEME_KEY, applyTheme, nextTheme, readTheme } from "../src/lib/theme";

const mem = () => { const m: Record<string, string> = {}; return { m, getItem: (k: string) => m[k] ?? null, setItem: (k: string, v: string) => { m[k] = v; } }; };
const root = () => { const cls = new Set<string>(); return { cls, style: { colorScheme: "" }, classList: { toggle: (c: string, on: boolean) => (on ? cls.add(c) : cls.delete(c)) } }; };

describe("Day / Night theme", () => {
  it("defaults to light and flips both ways", () => {
    expect(readTheme(mem())).toBe("light"); expect(nextTheme("light")).toBe("dark"); expect(nextTheme("dark")).toBe("light");
  });
  it("saves the choice under itcodlab-theme and restores it", () => {
    const s = mem(), r = root();
    applyTheme("dark", r, s);
    expect(THEME_KEY).toBe("itcodlab-theme"); expect(s.m[THEME_KEY]).toBe("dark");
    expect(r.cls.has("dark")).toBe(true); expect(r.style.colorScheme).toBe("dark"); expect(readTheme(s)).toBe("dark");
    applyTheme("light", r, s); expect(r.cls.has("dark")).toBe(false); expect(readTheme(s)).toBe("light");
  });
  it("ignores junk storage and the boot script targets the same key", () => {
    const s = mem(); s.m[THEME_KEY] = "purple"; expect(readTheme(s)).toBe("light");
    expect(THEME_BOOT).toContain("itcodlab-theme"); expect(THEME_BOOT).toContain('classList.add("dark")');
  });
});
