"use client";

import { useEffect, useRef, useState, useTransition } from "react";

import { runAudit } from "@/app/repos/[owner]/[repo]/security/actions";
import { AuditFilePicker } from "@/components/AuditFilePicker";
import type { AuditSelection } from "@/lib/api";

const CHOICES: { mode: "recommended" | "all"; label: string; hint: string }[] = [
  {
    mode: "recommended",
    label: "Recommended files",
    hint: "The most security-relevant files, up to 150 KB. Fastest.",
  },
  {
    mode: "all",
    label: "All files",
    hint: "Every source, config and script file. Large files are read in parts.",
  },
];

/** "Run audit" menu. Progress itself is shown by <AuditLive> while the audit runs. */
export function AuditControls({
  owner,
  repo,
  running,
}: {
  owner: string;
  repo: string;
  running: boolean;
}) {
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [pickerOpen, setPickerOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  const busy = pending || running;

  useEffect(() => {
    if (!menuOpen) return;
    const onDown = (e: MouseEvent) => {
      if (!menuRef.current?.contains(e.target as Node)) setMenuOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setMenuOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [menuOpen]);

  function start(selection: AuditSelection, after?: () => void) {
    setMenuOpen(false);
    startTransition(async () => {
      setError(null);
      const res = await runAudit(owner, repo, selection);
      if (res.error) setError(res.error);
      else after?.();
    });
  }

  return (
    <div ref={menuRef} className="relative flex max-w-[18rem] flex-col items-end gap-2">
      <button
        type="button"
        disabled={busy}
        aria-haspopup="menu"
        aria-expanded={menuOpen}
        onClick={() => setMenuOpen((o) => !o)}
        className="inline-flex items-center gap-2 rounded-md bg-cyan-600 px-3.5 py-2 text-sm font-medium text-white transition-colors hover:bg-cyan-500 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 disabled:cursor-not-allowed disabled:bg-zinc-700 disabled:text-zinc-300"
      >
        {busy && (
          <span className="size-3 animate-spin rounded-full border-2 border-white/40 border-t-white motion-reduce:animate-none" />
        )}
        {running ? "Auditing…" : pending ? "Starting…" : "Run audit"}
        {!busy && (
          <svg viewBox="0 0 16 16" aria-hidden className="size-3.5" fill="currentColor">
            <path d="M4.22 6.22a.75.75 0 0 1 1.06 0L8 8.94l2.72-2.72a.75.75 0 1 1 1.06 1.06l-3.25 3.25a.75.75 0 0 1-1.06 0L4.22 7.28a.75.75 0 0 1 0-1.06Z" />
          </svg>
        )}
      </button>

      {menuOpen && (
        <div
          role="menu"
          className="absolute right-0 top-full z-20 mt-1 w-72 overflow-hidden rounded-lg border border-zinc-700 bg-zinc-900 shadow-xl shadow-black/40"
        >
          {CHOICES.map((c) => (
            <button
              key={c.mode}
              type="button"
              role="menuitem"
              onClick={() => start({ mode: c.mode })}
              className="block w-full px-4 py-2.5 text-left hover:bg-zinc-800 focus-visible:bg-zinc-800 focus-visible:outline-none"
            >
              <span className="block text-sm text-zinc-100">{c.label}</span>
              <span className="block text-xs text-zinc-500">{c.hint}</span>
            </button>
          ))}
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              setMenuOpen(false);
              setPickerOpen(true);
            }}
            className="block w-full border-t border-zinc-800 px-4 py-2.5 text-left hover:bg-zinc-800 focus-visible:bg-zinc-800 focus-visible:outline-none"
          >
            <span className="block text-sm text-zinc-100">Choose files…</span>
            <span className="block text-xs text-zinc-500">Pick exactly which files to review.</span>
          </button>
        </div>
      )}

      {error && !pickerOpen && <p className="text-right text-xs text-red-300">{error}</p>}

      {pickerOpen && (
        <AuditFilePicker
          owner={owner}
          repo={repo}
          starting={pending}
          error={error}
          onClose={() => {
            setPickerOpen(false);
            setError(null);
          }}
          onStart={(selection) => start(selection, () => setPickerOpen(false))}
        />
      )}
    </div>
  );
}
