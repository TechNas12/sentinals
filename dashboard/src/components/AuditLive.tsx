"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import type { AuditLive as Live, AuditPhase, AuditStatus } from "@/lib/api";

const STEPS: { key: AuditPhase; label: string }[] = [
  { key: "download", label: "Download" },
  { key: "select", label: "Pick files" },
  { key: "threat_model", label: "Threat model" },
  { key: "review", label: "Review files" },
  { key: "verify", label: "Verify evidence" },
  { key: "triage", label: "Triage" },
];

// Rough share of the total time each step takes; reviewing files dominates.
const WEIGHT: Record<AuditPhase, number> = {
  download: 5,
  select: 5,
  threat_model: 15,
  review: 60,
  verify: 5,
  triage: 10,
};

const POLL_MS = 1200;

function percent(live: Live | null): number {
  if (!live?.phase) return 2;
  let before = 0;
  for (const step of STEPS) {
    if (step.key === live.phase) {
      let share = 0.4;
      if (step.key === "review" && live.files.length) {
        const done = live.files.filter((f) => f.state === "done").length;
        const scanning = live.files.filter((f) => f.state === "scanning").length;
        share = (done + scanning * 0.5) / live.files.length;
      }
      return Math.min(98, before + WEIGHT[step.key] * share);
    }
    before += WEIGHT[step.key];
  }
  return before;
}

function elapsed(since: string, now: number): string {
  const s = Math.max(0, Math.floor((now - Date.parse(since)) / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

function splitPath(path: string): [string, string] {
  const i = path.lastIndexOf("/");
  return i < 0 ? ["", path] : [path.slice(0, i + 1), path.slice(i + 1)];
}

/** Live view of a running audit: steps, the file being reviewed, and what it has found so far. */
export function AuditLive({
  owner,
  repo,
  initial,
}: {
  owner: string;
  repo: string;
  initial: AuditStatus;
}) {
  const router = useRouter();
  const [status, setStatus] = useState<AuditStatus>(initial);
  const [now, setNow] = useState(() => Date.now());
  const [lostContact, setLostContact] = useState(false);
  const listRef = useRef<HTMLUListElement>(null);

  // Poll the live status; when the audit ends, re-render the page to show the report.
  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    const url = `/api/audit/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}`;
    async function tick() {
      try {
        const res = await fetch(url, { cache: "no-store" });
        if (!alive) return;
        if (res.ok) {
          const next = (await res.json()) as AuditStatus | null;
          if (!alive) return;
          setLostContact(false);
          if (next) setStatus(next);
          if (!next || next.status !== "running") {
            router.refresh();
            return;
          }
        } else {
          setLostContact(true);
        }
      } catch {
        if (alive) setLostContact(true);
      }
      if (alive) timer = setTimeout(tick, POLL_MS);
    }
    timer = setTimeout(tick, 600);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [owner, repo, router]);

  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);

  const live = status.live;
  const files = live?.files ?? [];
  const batch = live?.batch ?? 0;

  // Keep the file being reviewed in view inside the list (without scrolling the page).
  useEffect(() => {
    const list = listRef.current;
    const row = list?.querySelector<HTMLElement>('[data-state="scanning"]');
    if (!list || !row) return;
    const top = row.offsetTop - list.clientHeight / 3;
    list.scrollTo({ top: Math.max(0, top), behavior: "smooth" });
  }, [batch]);

  const pct = percent(live);
  const done = files.filter((f) => f.state === "done").length;
  const current = live?.phase ? STEPS.findIndex((s) => s.key === live.phase) : -1;
  const log = (live?.log ?? []).slice(-7);

  return (
    <section
      aria-label="Audit progress"
      className="overflow-hidden rounded-lg border border-cyan-900/50 bg-zinc-900"
    >
      <div
        className="h-1 bg-zinc-800"
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(pct)}
      >
        <div
          className="h-full bg-cyan-400 transition-[width] duration-700 ease-out"
          style={{ width: `${pct}%` }}
        />
      </div>

      <div className="p-5">
        <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
          <h2 className="text-base font-medium text-zinc-100" aria-live="polite">
            {status.step}…
          </h2>
          <span className="text-sm tabular-nums text-zinc-500">{Math.round(pct)}%</span>
          <span
            className="ml-auto text-sm tabular-nums text-zinc-400"
            title="Time since the audit started"
          >
            {elapsed(status.started_at, now)}
          </span>
        </div>
        {lostContact && (
          <p className="mt-1 text-xs text-amber-300/80">
            Can&apos;t reach the Sentinals API right now. Retrying.
          </p>
        )}

        <ol className="mt-4 flex flex-wrap items-center gap-y-2 text-xs">
          {STEPS.map((step, i) => {
            const state = i < current ? "done" : i === current ? "current" : "todo";
            return (
              <li key={step.key} className="flex items-center" aria-current={state === "current" ? "step" : undefined}>
                <span
                  className={`grid size-5 place-items-center rounded-full border text-[10px] font-semibold transition-colors duration-500 ${
                    state === "done"
                      ? "border-cyan-700 bg-cyan-900/60 text-cyan-200"
                      : state === "current"
                        ? "step-pulse border-cyan-300 bg-cyan-400 text-zinc-950"
                        : "border-zinc-700 text-zinc-500"
                  }`}
                >
                  {state === "done" ? "✓" : i + 1}
                </span>
                <span
                  className={`ml-1.5 ${
                    state === "current"
                      ? "text-zinc-100"
                      : state === "done"
                        ? "text-zinc-400"
                        : "text-zinc-600"
                  }`}
                >
                  {step.label}
                </span>
                {i < STEPS.length - 1 && (
                  <span
                    aria-hidden
                    className={`mx-2 h-px w-5 ${i < current ? "bg-cyan-800" : "bg-zinc-800"}`}
                  />
                )}
              </li>
            );
          })}
        </ol>

        <div className="mt-5 grid gap-4 md:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
          <div className="rounded-md border border-zinc-800 bg-zinc-950/60">
            <div className="flex items-center justify-between border-b border-zinc-800 px-3 py-2 text-xs text-zinc-500">
              <span>Files</span>
              <span className="tabular-nums">
                {files.length ? `${done} of ${files.length} reviewed` : "Reading the repository"}
              </span>
            </div>
            <ul ref={listRef} className="relative max-h-72 overflow-y-auto py-1 font-mono text-[12.5px]">
              {files.length === 0
                ? Array.from({ length: 6 }).map((_, i) => (
                    <li key={i} className="px-3 py-1.5">
                      <div className="shimmer h-3.5 rounded" style={{ width: `${45 + ((i * 37) % 45)}%` }} />
                    </li>
                  ))
                : files.map((f) => {
                    const [dir, name] = splitPath(f.path);
                    return (
                      <li
                        key={f.path}
                        data-state={f.state}
                        className={`flex items-center gap-2 px-3 py-1 transition-colors duration-500 ${
                          f.state === "scanning" ? "scan-beam bg-cyan-950/40" : ""
                        }`}
                      >
                        <span
                          aria-hidden
                          className={`w-3 shrink-0 text-center ${
                            f.state === "done"
                              ? "text-cyan-600"
                              : f.state === "scanning"
                                ? "text-cyan-300"
                                : "text-zinc-700"
                          }`}
                        >
                          {f.state === "done" ? "✓" : f.state === "scanning" ? "›" : "·"}
                        </span>
                        <span className="min-w-0 flex-1 truncate" title={f.path}>
                          <span className="text-zinc-600">{dir}</span>
                          <span className={f.state === "queued" ? "text-zinc-500" : "text-zinc-100"}>
                            {name}
                          </span>
                        </span>
                        <span className="shrink-0 font-sans text-[11px]">
                          {f.state === "scanning" && <span className="text-cyan-300">reviewing</span>}
                          {f.state === "done" &&
                            (f.issues ? (
                              <span className="enter-up text-amber-300">{f.issues} to verify</span>
                            ) : (
                              <span className="enter-up text-zinc-600">clean</span>
                            ))}
                        </span>
                      </li>
                    );
                  })}
            </ul>
          </div>

          <div className="flex min-w-0 flex-col gap-4">
            <div className="rounded-md border border-zinc-800 bg-zinc-950/60 p-3">
              <div className="flex items-baseline justify-between gap-3">
                <span className="text-xs text-zinc-500">Possible issues so far</span>
                <span className="text-2xl font-semibold tabular-nums text-amber-300">
                  {live?.potential_issues ?? 0}
                </span>
              </div>
              <p className="mt-1 text-xs text-zinc-500">
                Each one is checked against the code before it&apos;s reported.
              </p>
              {live?.threat ? (
                <div className="enter-up mt-3 border-t border-zinc-800 pt-3">
                  <p className="text-sm leading-relaxed text-zinc-300">{live.threat.summary}</p>
                  {live.threat.entry_points.length > 0 && (
                    <>
                      <p className="mt-3 text-xs text-zinc-500">Entry points</p>
                      <ul className="mt-1 flex flex-wrap gap-1.5">
                        {live.threat.entry_points.map((e) => (
                          <li
                            key={e}
                            className="rounded border border-zinc-700 px-1.5 py-0.5 text-[11px] text-zinc-300"
                          >
                            {e}
                          </li>
                        ))}
                      </ul>
                    </>
                  )}
                </div>
              ) : (
                <p className="mt-3 border-t border-zinc-800 pt-3 text-xs text-zinc-600">
                  What the code does and where input comes in will show here once the threat model
                  is built.
                </p>
              )}
            </div>

            <div className="rounded-md border border-zinc-800 bg-zinc-950/60 p-3">
              <p className="text-xs text-zinc-500">Activity</p>
              <ol className="mt-2 space-y-1.5 text-[12.5px]">
                {log.map((e) => (
                  <li key={e.at + e.text} className="enter-up flex gap-2.5">
                    <span className="shrink-0 tabular-nums text-zinc-600">
                      {new Date(e.at).toLocaleTimeString("en-GB")}
                    </span>
                    <span className="min-w-0 break-words text-zinc-300">{e.text}</span>
                  </li>
                ))}
              </ol>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
