"use client";

import { useEffect, useState, useTransition } from "react";

import { runAudit } from "@/app/repos/[owner]/[repo]/security/actions";
import { AuditFilePicker } from "@/components/AuditFilePicker";
import type { AuditMode, AuditSelection } from "@/lib/api";

type Tab = "report" | "rerun";

/** What the last run reviewed, so it can be repeated. */
export type LastRun = {
  mode: AuditMode;
  paths: string[];
  commit_sha: string | null;
  started_at: string;
  status: "running" | "done" | "failed";
};

const MODE_LABEL: Record<AuditMode, string> = {
  recommended: "Recommended files",
  all: "All files",
  custom: "Chosen files",
};

function sameSelection(last: LastRun): AuditSelection {
  // No commit_sha: a re-run audits the latest commit of the default branch.
  return last.mode === "custom" ? { mode: "custom", paths: last.paths } : { mode: last.mode };
}

/** "Report" and "Re-run audit" tabs of the Security page. The tab is kept in the URL hash. */
export function SecurityTabs({
  owner,
  repo,
  defaultBranch,
  report,
  lastRun,
  running,
}: {
  owner: string;
  repo: string;
  defaultBranch: string;
  report: React.ReactNode;
  lastRun: LastRun;
  running: boolean;
}) {
  const [tab, setTab] = useState<Tab>("report");
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fromHash = () => setTab(window.location.hash === "#rerun" ? "rerun" : "report");
    fromHash();
    window.addEventListener("hashchange", fromHash);
    return () => window.removeEventListener("hashchange", fromHash);
  }, []);

  function choose(next: Tab) {
    setTab(next);
    const url = `${window.location.pathname}${window.location.search}${next === "rerun" ? "#rerun" : ""}`;
    window.history.replaceState(null, "", url);
  }

  function start(selection: AuditSelection) {
    startTransition(async () => {
      setError(null);
      const res = await runAudit(owner, repo, selection);
      if (res.error) {
        setError(res.error);
        return;
      }
      choose("report");
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  }

  const busy = pending || running;
  const tabs: { id: Tab; label: string }[] = [
    { id: "report", label: "Report" },
    { id: "rerun", label: "Re-run audit" },
  ];

  return (
    <div>
      <div role="tablist" aria-label="Security audit" className="mb-6 flex gap-1 border-b border-zinc-800">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            id={`tab-${t.id}`}
            aria-selected={tab === t.id}
            aria-controls={`panel-${t.id}`}
            onClick={() => choose(t.id)}
            className={`-mb-px border-b-2 px-3 py-2 text-sm transition-colors ${
              tab === t.id
                ? "border-cyan-500 text-zinc-100"
                : "border-transparent text-zinc-500 hover:text-zinc-300"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div role="tabpanel" id="panel-report" aria-labelledby="tab-report" hidden={tab !== "report"} className="space-y-8">
        {report ?? (
          <p className="rounded-lg border border-dashed border-zinc-800 p-10 text-center text-sm text-zinc-500">
            {running
              ? "The report appears here when the audit finishes."
              : "No report: the last audit did not finish. Start a new one from the Re-run audit tab."}
          </p>
        )}
      </div>

      <div role="tabpanel" id="panel-rerun" aria-labelledby="tab-rerun" hidden={tab !== "rerun"} className="space-y-6">
        {running && (
          <p className="rounded-md border border-cyan-900/60 bg-cyan-950/30 p-3 text-sm text-cyan-200">
            An audit is running. You can start another one when it finishes.
          </p>
        )}
        {error && (
          <p className="rounded-md border border-red-900/60 bg-red-950/40 p-3 text-sm text-red-300">{error}</p>
        )}

        <section className="rounded-lg border border-zinc-800 bg-zinc-900 p-5">
          <h2 className="text-sm font-medium uppercase tracking-wider text-zinc-500">Run it again</h2>
          <div className="mt-3 flex flex-wrap items-center gap-4">
            <p className="min-w-[16rem] flex-1 text-sm text-zinc-300">
              Same files as the last run:{" "}
              <span className="rounded border border-zinc-700 px-1.5 py-0.5 text-[11px] text-zinc-300">
                {MODE_LABEL[lastRun.mode]}
              </span>
              {lastRun.mode === "custom" && <> · {lastRun.paths.length} files</>}
              <span className="block text-xs text-zinc-500">
                Last run on commit{" "}
                <span className="font-mono">{lastRun.commit_sha?.slice(0, 7) ?? "—"}</span>. The new run
                reviews the latest commit of <span className="font-mono">{defaultBranch}</span>.
              </span>
            </p>
            <button
              type="button"
              disabled={busy || (lastRun.mode === "custom" && lastRun.paths.length === 0)}
              onClick={() => start(sameSelection(lastRun))}
              className="inline-flex items-center gap-2 rounded-md bg-cyan-600 px-3.5 py-2 text-sm font-medium text-white transition-colors hover:bg-cyan-500 disabled:cursor-not-allowed disabled:bg-zinc-700 disabled:text-zinc-300"
            >
              {pending && (
                <span className="size-3 animate-spin rounded-full border-2 border-white/40 border-t-white motion-reduce:animate-none" />
              )}
              {pending ? "Starting…" : "Re-run audit"}
            </button>
          </div>
          <div className="mt-4 flex flex-wrap gap-2 border-t border-zinc-800 pt-4">
            <span className="self-center text-xs text-zinc-500">Or run with:</span>
            {(["recommended", "all"] as const).map((mode) => (
              <button
                key={mode}
                type="button"
                disabled={busy}
                onClick={() => start({ mode })}
                className="rounded-md border border-zinc-700 px-2.5 py-1.5 text-xs text-zinc-300 hover:bg-zinc-800 disabled:cursor-not-allowed disabled:opacity-40"
              >
                {MODE_LABEL[mode]}
              </button>
            ))}
          </div>
        </section>

        {tab === "rerun" && (
          <AuditFilePicker
            inline
            owner={owner}
            repo={repo}
            starting={pending}
            disabled={running}
            error={null}
            initialPaths={lastRun.paths}
            onStart={start}
          />
        )}
      </div>
    </div>
  );
}
