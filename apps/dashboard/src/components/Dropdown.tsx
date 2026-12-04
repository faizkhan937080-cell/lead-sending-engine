"use client";
/** Overflow-safe dropdown (PR #32). One job: a button that opens a menu in a portal with fixed position, so no scrolling table can clip it.
 * Closes on outside click, Escape, scroll and resize. Items can be group labels, links or actions. */
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { useRouter } from "next/navigation";
import { placeMenu, type Place } from "@/lib/menu-place";

export type Item =
  | { group: string }
  | { label: string; onSelect?: () => void; href?: string; danger?: boolean; disabled?: boolean; checked?: boolean };

export function Dropdown({ label, items, align = "right", className = "" }: { label: ReactNode; items: Item[]; align?: "left" | "right"; className?: string }) {
  const router = useRouter();
  const btn = useRef<HTMLButtonElement>(null);
  const [pos, setPos] = useState<Place | null>(null);
  const close = useCallback(() => setPos(null), []);
  useEffect(() => {
    if (!pos) return;
    const key = (e: KeyboardEvent) => e.key === "Escape" && (close(), btn.current?.focus());
    const away = (e: Event) => { if (!(e.target as HTMLElement).closest?.("[data-dropdown-menu]") && !btn.current?.contains(e.target as Node)) close(); };
    const onScroll = (e: Event) => { if (!(e.target as HTMLElement | null)?.closest?.("[data-dropdown-menu]")) close(); }; // scrolling INSIDE the menu must not close it
    window.addEventListener("keydown", key); window.addEventListener("mousedown", away); window.addEventListener("touchstart", away);
    window.addEventListener("scroll", onScroll, true); window.addEventListener("resize", close);
    return () => { window.removeEventListener("keydown", key); window.removeEventListener("mousedown", away); window.removeEventListener("touchstart", away); window.removeEventListener("scroll", onScroll, true); window.removeEventListener("resize", close); };
  }, [pos, close]);
  const open = () => setPos(placeMenu(btn.current!.getBoundingClientRect(), window.innerWidth, window.innerHeight, align));
  const pick = (it: Extract<Item, { label: string }>) => { close(); if (it.href) router.push(it.href); else it.onSelect?.(); };
  return (
    <>
      <button ref={btn} type="button" className={`btn-ghost min-h-[36px] px-3 text-sm ${className}`} aria-haspopup="menu" aria-expanded={pos !== null} onClick={() => (pos ? close() : open())}>{label} <span aria-hidden>▾</span></button>
      {pos && createPortal(
        <div role="menu" data-dropdown-menu className="glass-solid fixed z-[60] w-56 overflow-y-auto overscroll-contain p-1 shadow-lg" style={{ top: pos.top, left: pos.left, maxHeight: pos.maxHeight }}>
          {items.map((it, i) => "group" in it
            ? <div key={i} className="px-3 pb-1 pt-2 text-[10px] font-semibold uppercase tracking-wide text-mute">{it.group}</div>
            : <button key={i} role="menuitem" disabled={it.disabled} onClick={() => pick(it)}
                className={`flex min-h-[40px] w-full items-center justify-between rounded-md px-3 text-left text-sm hover:bg-ink/5 disabled:opacity-40 ${it.danger ? "text-red" : ""}`}>
                {it.label}{it.checked && <span aria-hidden>✓</span>}</button>)}
        </div>, document.body)}
    </>
  );
}
