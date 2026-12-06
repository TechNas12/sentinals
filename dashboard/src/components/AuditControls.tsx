"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, useTransition } from "react";

import { runAudit } from "@/app/repos/[owner]/[repo]/security/actions";

/** "Run audit" button. While an audit runs, re-renders the page every few seconds. */
export function AuditControls({
  owner,
  repo,
  running,
  step,
}: {
  owner: string;
  repo: string;
  running: boolean;
  step: string | null;
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!running) return;
    const id = setInterval(() => router.refresh(), 3000);
    return () => clearInterval(id);
  }, [running, router]);

  const busy = pending || running;

  return (
    <div className="flex max-w-[16rem] flex-col items-end gap-2">
      <button
        type="button"
        disabled={busy}
        onClick={() =>
          startTransition(async () => {
            setError(null);
            const res = await runAudit(owner, repo);
            if (res.error) setError(res.error);
          })
        }
        className="inline-flex items-center gap-2 rounded-md bg-cyan-600 px-3.5 py-2 text-sm font-medium text-white transition-colors hover:bg-cyan-500 disabled:cursor-not-allowed disabled:bg-zinc-700 disabled:text-zinc-300"
      >
        {busy && <span className="size-3 animate-spin rounded-full border-2 border-white/40 border-t-white" />}
        {running ? step || "Running…" : pending ? "Starting…" : "Run audit"}
      </button>
      {error && <p className="text-right text-xs text-red-300">{error}</p>}
    </div>
  );
}
