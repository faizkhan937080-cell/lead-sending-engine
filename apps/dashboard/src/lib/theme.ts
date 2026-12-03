/** Day / Night theme (PR #36). One job: read, apply and save the choice. Key itcodlab-theme; "light" is the default. */
export type Theme = "light" | "dark";
export const THEME_KEY = "itcodlab-theme";

export const readTheme = (store?: { getItem: (k: string) => string | null }): Theme => {
  try { return (store ?? window.localStorage).getItem(THEME_KEY) === "dark" ? "dark" : "light"; } catch { return "light"; }
};
export const nextTheme = (t: Theme): Theme => (t === "dark" ? "light" : "dark");
export function applyTheme(t: Theme, root?: { classList: { toggle: (c: string, on: boolean) => void }; style?: { colorScheme: string } }, store?: { setItem: (k: string, v: string) => void }): void {
  const el = root ?? document.documentElement;
  el.classList.toggle("dark", t === "dark");
  if (el.style) el.style.colorScheme = t;
  try { (store ?? window.localStorage).setItem(THEME_KEY, t); } catch { /* private mode: keep working */ }
}
/** Runs before first paint (inline in <head>) so Night mode never flashes white. */
export const THEME_BOOT = `try{if(localStorage.getItem("${THEME_KEY}")==="dark"){document.documentElement.classList.add("dark");document.documentElement.style.colorScheme="dark"}}catch(e){}`;
