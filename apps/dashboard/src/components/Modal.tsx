"use client";
/** Confirm / form modal. One job: a centred glass dialog that closes on Escape and backdrop click. */
import { useEffect, type ReactNode } from "react";

export function Modal({ open, title, onClose, children }: { open: boolean; title: string; onClose: () => void; children: ReactNode }) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-ink/30 p-3 backdrop-blur-sm sm:items-center" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-label={title} className="glass-solid max-h-[90vh] w-full max-w-md overflow-y-auto p-5" onClick={(e) => e.stopPropagation()}>
        <h2 className="mb-3 text-base font-semibold tracking-tight">{title}</h2>
        {children}
      </div>
    </div>
  );
}

export function Confirm({ open, title, body, action, danger, onClose, onConfirm, busy }: {
  open: boolean; title: string; body: ReactNode; action: string; danger?: boolean; busy?: boolean; onClose: () => void; onConfirm: () => void;
}) {
  return (
    <Modal open={open} title={title} onClose={onClose}>
      <div className="text-sm text-mute">{body}</div>
      <div className="mt-4 flex justify-end gap-2">
        <button className="btn-ghost" onClick={onClose}>Cancel</button>
        <button className={danger ? "btn-danger" : "btn-primary"} disabled={busy} onClick={onConfirm}>{action}</button>
      </div>
    </Modal>
  );
}
