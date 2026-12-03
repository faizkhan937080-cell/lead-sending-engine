"use client";
/** Day / Night switch (PR #36). Sits next to Refresh in the header. */
import { useEffect, useState } from "react";
import { applyTheme, nextTheme, readTheme, type Theme } from "@/lib/theme";

export function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>("light");
  useEffect(() => setTheme(document.documentElement.classList.contains("dark") ? "dark" : readTheme()), []);
  const label = theme === "dark" ? "Switch to Day Mode" : "Switch to Night Mode";
  return (
    <button type="button" className="btn-ghost min-h-[36px] w-9 px-0 text-base" aria-label={label} title={label}
      onClick={() => { const n = nextTheme(theme); applyTheme(n); setTheme(n); }}>
      <span aria-hidden="true">{theme === "dark" ? "☀️" : "🌙"}</span>
    </button>
  );
}
