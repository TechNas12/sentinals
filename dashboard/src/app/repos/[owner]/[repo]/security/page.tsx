import Link from "next/link";
import { Suspense } from "react";

import { AuditControls } from "@/components/AuditControls";
import { AuditLive } from "@/components/AuditLive";
import { CopyButton } from "@/components/CopyButton";
import { SecurityTabs, type LastRun } from "@/components/SecurityTabs";
import {
  ApiError,
  getAudit,
  getRepo,
  type AuditRun,
  type Finding,
  type Severity,
  type ThreatModel,
} from "@/lib/api";

type Params = Promise<{ owner: string; repo: string }>;

const SEVERITIES: Severity[] = ["critical", "high", "medium", "low", "info"];

const SEV_STYLE: Record<Severity, string> = {
  critical: "border-red-700/70 bg-red-950/60 text-red-300",
  high: "border-orange-700/70 bg-orange-950/50 text-orange-300",
  medium: "border-amber-700/60 bg-amber-950/40 text-amber-300",
  low: "border-sky-800/70 bg-sky-950/40 text-sky-300",
  info: "border-zinc-700 bg-zinc-800/60 text-zinc-300",
};

function Card({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-lg border border-zinc-800 bg-zinc-900 p-5">
      <h2 className="mb-4 text-sm font-medium uppercase tracking-wider text-zinc-500">{title}</h2>
      {children}
    </section>
  );
}

function SeverityBadge({ severity }: { severity: Severity }) {
  return (
    <span
      className={`rounded border px-1.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide ${SEV_STYLE[severity]}`}
    >
      {severity}
    </span>
  );
}

function Tag({ children }: { children: React.ReactNode }) {
  return (
    <span className="rounded border border-zinc-700 px-1.5 py-0.5 text-[11px] text-zinc-400">
      {children}
    </span>
  );
}

function blobUrl(run: AuditRun, file: string, start: number | null, end: number | null) {
  const path = file.split("/").map(encodeURIComponent).join("/");
  const ref = run.commit_sha ?? run.default_branch;
  const anchor = start ? `#L${start}${end && end !== start ? `-L${end}` : ""}` : "";
  return `${run.html_url}/blob/${ref}/${path}${anchor}`;
}

function location(file: string, start: number | null, end: number | null) {
  if (!start) return file;
  return end && end !== start ? `${file}:${start}-${end}` : `${file}:${start}`;
}

function formatWhen(iso: string | null) {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** A ready-to-paste prompt for a coding agent, collapsed until opened. */
function PromptBlock({ summary, prompt }: { summary: string; prompt: string }) {
  return (
    <details className="group mt-3 rounded-md border border-zinc-800 bg-zinc-950/60">
      <summary className="flex cursor-pointer list-none items-center gap-2 px-3 py-2 text-xs text-zinc-400 hover:text-zinc-200 [&::-webkit-details-marker]:hidden">
        <svg
          viewBox="0 0 16 16"
          aria-hidden
          className="size-3 transition-transform group-open:rotate-90"
          fill="currentColor"
        >
          <path d="M6.22 3.22a.75.75 0 0 1 1.06 0l4.25 4.25a.75.75 0 0 1 0 1.06l-4.25 4.25a.75.75 0 0 1-1.06-1.06L9.94 8 6.22 4.28a.75.75 0 0 1 0-1.06Z" />
        </svg>
        {summary}
      </summary>
      <div className="relative border-t border-zinc-800">
        <CopyButton text={prompt} label="Copy" className="absolute right-2 top-2 bg-zinc-900" />
        <pre className="max-h-96 overflow-auto whitespace-pre-wrap break-words p-3 pr-20 font-mono text-[12px] leading-relaxed text-zinc-300">
          {prompt}
        </pre>
      </div>
    </details>
  );
}

function FindingItem({ run, f }: { run: AuditRun; f: Finding }) {
  return (
    <li id={f.id} className="scroll-mt-6 px-5 py-4">
      <div className="flex flex-wrap items-center gap-2">
        <SeverityBadge severity={f.severity} />
        <span className="font-medium text-zinc-100">{f.title}</span>
        <span className="text-xs text-zinc-600">{f.id}</span>
        <span className="ml-auto flex flex-wrap gap-1.5">
          <Tag>{f.cwe}</Tag>
          <Tag>{f.owasp}</Tag>
          <Tag>{f.confidence} confidence</Tag>
          {f.source === "local" && <Tag>file check</Tag>}
        </span>
      </div>
      <a
        href={blobUrl(run, f.file, f.line_start, f.line_end)}
        target="_blank"
        rel="noreferrer"
        className="mt-1 inline-block font-mono text-xs text-cyan-400 hover:text-cyan-300"
      >
        {location(f.file, f.line_start, f.line_end)} ↗
      </a>
      {f.also_at && f.also_at.length > 0 && (
        <span className="ml-2 text-xs text-zinc-500">
          also at{" "}
          {f.also_at.map((a, i) => (
            <a
              key={i}
              href={blobUrl(run, a.file, a.line_start, a.line_end)}
              target="_blank"
              rel="noreferrer"
              className="font-mono text-cyan-500 hover:text-cyan-300"
            >
              {i > 0 && ", "}
              {location(a.file, a.line_start, a.line_end)}
            </a>
          ))}
        </span>
      )}
      <pre className="mt-3 overflow-x-auto rounded-md border border-zinc-800 bg-zinc-950 p-3 font-mono text-xs leading-relaxed text-zinc-300">
        {f.evidence}
      </pre>
      <dl className="mt-3 grid gap-2 text-sm md:grid-cols-[8rem_1fr]">
        <dt className="text-zinc-500">Why it matters</dt>
        <dd className="text-zinc-300">{f.explanation}</dd>
        <dt className="text-zinc-500">Attack</dt>
        <dd className="text-zinc-300">{f.attack_scenario}</dd>
        <dt className="text-zinc-500">Fix</dt>
        <dd className="text-emerald-300/90">{f.fix}</dd>
        {f.triage_note && (
          <>
            <dt className="text-zinc-500">Triage</dt>
            <dd className="text-zinc-400">{f.triage_note}</dd>
          </>
        )}
      </dl>
      {f.agent_prompt && <PromptBlock summary="Prompt for AI agent" prompt={f.agent_prompt} />}
    </li>
  );
}

function ThreatModelCard({ tm }: { tm: ThreatModel }) {
  return (
    <Card title="Threat model (STRIDE)">
      <p className="text-sm text-zinc-300">{tm.summary}</p>
      <div className="mt-5 grid gap-5 md:grid-cols-2">
        <div>
          <h3 className="mb-2 text-xs font-medium uppercase tracking-wide text-zinc-500">Assets</h3>
          <ul className="flex flex-wrap gap-1.5">
            {tm.assets.map((a) => (
              <li key={a} className="rounded border border-zinc-700 px-2 py-0.5 text-xs text-zinc-300">
                {a}
              </li>
            ))}
          </ul>
          <h3 className="mb-2 mt-4 text-xs font-medium uppercase tracking-wide text-zinc-500">
            Trust boundaries
          </h3>
          <ul className="space-y-1.5 text-sm">
            {tm.trust_boundaries.map((b) => (
              <li key={b.name}>
                <span className="text-zinc-200">{b.name}</span>
                <span className="text-zinc-500"> — {b.description}</span>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h3 className="mb-2 text-xs font-medium uppercase tracking-wide text-zinc-500">
            Entry points
          </h3>
          <ul className="space-y-1.5 text-sm">
            {tm.entry_points.map((e, i) => (
              <li key={i}>
                <span className="text-zinc-200">{e.name}</span>{" "}
                <span className="text-xs text-zinc-500">
                  ({e.kind}, <span className="font-mono">{e.location}</span>)
                </span>
                <div className="text-zinc-500">{e.description}</div>
              </li>
            ))}
          </ul>
        </div>
      </div>
      {tm.threats.length > 0 && (
        <div className="mt-6 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase tracking-wide text-zinc-500">
              <tr className="border-b border-zinc-800">
                <th className="py-2 pr-3 font-medium">STRIDE</th>
                <th className="py-2 pr-3 font-medium">Threat</th>
                <th className="py-2 pr-3 font-medium">Likelihood / impact</th>
                <th className="py-2 font-medium">Mitigation</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-800/70 align-top">
              {tm.threats.map((t, i) => (
                <tr key={i}>
                  <td className="py-2 pr-3 whitespace-nowrap text-zinc-400">{t.stride}</td>
                  <td className="py-2 pr-3">
                    <div className="text-zinc-200">{t.title}</div>
                    <div className="text-xs text-zinc-500">
                      {t.boundary} · {t.description}
                    </div>
                  </td>
                  <td className="py-2 pr-3 whitespace-nowrap text-zinc-400">
                    {t.likelihood} / {t.impact}
                  </td>
                  <td className="py-2 text-zinc-400">{t.mitigation}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

function modeLabel(run: AuditRun) {
  const mode = run.result?.coverage.mode ?? run.selection?.mode ?? "recommended";
  if (mode === "all") return "All files";
  if (mode === "custom") return `Custom: ${run.result?.coverage.files_reviewed.length ?? 0} chosen files`;
  return "Recommended files";
}

function AuditReport({ run }: { run: AuditRun }) {
  const r = run.result!;
  const skipped = r.coverage.files_skipped;
  return (
    <>
      <section className="rounded-lg border border-zinc-800 bg-zinc-900 p-5">
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-sm text-zinc-500">Overall risk</span>
          <SeverityBadge severity={r.overall_risk} />
        </div>
        <p className="mt-3 text-zinc-300">{r.summary}</p>
        <div className="mt-4 grid grid-cols-5 gap-2">
          {SEVERITIES.map((s) => (
            <div key={s} className={`rounded-md border px-3 py-2 ${SEV_STYLE[s]}`}>
              <div className="text-[11px] uppercase tracking-wide opacity-80">{s}</div>
              <div className="text-xl font-semibold">{r.counts[s]}</div>
            </div>
          ))}
        </div>
      </section>

      <section>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-medium uppercase tracking-wider text-zinc-500">
            Findings ({r.findings.length})
          </h2>
          {r.agent_prompt_all && (
            <CopyButton text={r.agent_prompt_all} label="Copy prompt to fix all" />
          )}
        </div>
        {r.agent_prompt_all && r.findings.length > 1 && (
          <div className="mb-3">
            <PromptBlock
              summary={`Prompt for AI agent: fix all ${r.findings.length} findings`}
              prompt={r.agent_prompt_all}
            />
          </div>
        )}
        {r.findings.length === 0 ? (
          <p className="rounded-lg border border-dashed border-zinc-800 p-6 text-center text-sm text-zinc-500">
            No verified findings.
          </p>
        ) : (
          <ul className="divide-y divide-zinc-800 overflow-hidden rounded-lg border border-zinc-800 bg-zinc-900">
            {r.findings.map((f) => (
              <FindingItem key={f.id} run={run} f={f} />
            ))}
          </ul>
        )}
      </section>

      {r.attack_chains.length > 0 && (
        <Card title="Attack chains">
          <ul className="space-y-5">
            {r.attack_chains.map((c, i) => (
              <li key={i}>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium text-zinc-100">{c.title}</span>
                  {c.finding_ids.map((id) => (
                    <a key={id} href={`#${id}`} className="text-xs text-cyan-400 hover:text-cyan-300">
                      {id}
                    </a>
                  ))}
                </div>
                <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm text-zinc-300">
                  {c.steps.map((s, j) => (
                    <li key={j}>{s}</li>
                  ))}
                </ol>
                <p className="mt-2 text-sm text-zinc-500">Impact: {c.impact}</p>
              </li>
            ))}
          </ul>
        </Card>
      )}

      <ThreatModelCard tm={r.threat_model} />

      <Card title="Coverage">
        <p className="mb-2">
          <span className="rounded border border-zinc-700 px-1.5 py-0.5 text-[11px] text-zinc-300">
            {modeLabel(run)}
          </span>
        </p>
        <p className="text-sm text-zinc-400">
          Reviewed {r.coverage.files_reviewed.length} of {r.coverage.files_total} files (
          {Math.round(r.coverage.bytes_reviewed / 1000)} KB) at{" "}
          <span className="font-mono text-zinc-300">{run.commit_sha?.slice(0, 7)}</span> with{" "}
          <span className="text-zinc-300">{run.model}</span> · {run.usage.calls} model calls ·{" "}
          {(run.usage.prompt_tokens + run.usage.completion_tokens).toLocaleString()} tokens.
          Dropped {r.dropped.unverified} unverified, {r.dropped.triaged_out} false positives,{" "}
          {r.dropped.duplicates} duplicates.
        </p>
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer text-zinc-400 hover:text-zinc-200">
            Files reviewed ({r.coverage.files_reviewed.length})
          </summary>
          <ul className="mt-2 columns-2 font-mono text-xs text-zinc-400">
            {r.coverage.files_reviewed.map((p) => (
              <li key={p} className="truncate">
                {p}
              </li>
            ))}
          </ul>
        </details>
        {skipped.length > 0 && (
          <details className="mt-2 text-sm">
            <summary className="cursor-pointer text-zinc-400 hover:text-zinc-200">
              Files skipped ({skipped.length})
            </summary>
            <ul className="mt-2 space-y-0.5 font-mono text-xs text-zinc-500">
              {skipped.map((s) => (
                <li key={s.path} className="truncate">
                  {s.path} <span className="font-sans text-zinc-600">— {s.reason}</span>
                </li>
              ))}
            </ul>
          </details>
        )}
      </Card>
    </>
  );
}

async function SecurityView({ params }: { params: Params }) {
  const { owner, repo } = await params;

  let detail, run;
  try {
    [detail, run] = await Promise.all([getRepo(owner, repo), getAudit(owner, repo)]);
  } catch (err) {
    const msg =
      err instanceof ApiError && err.status === 404
        ? `${owner}/${repo} was not found, or the Sentinals app has no access to it.`
        : err instanceof Error
          ? err.message
          : "Something went wrong.";
    return (
      <div className="p-8">
        <p className="rounded-md border border-red-900/60 bg-red-950/40 p-4 text-sm text-red-300">
          {msg}
        </p>
      </div>
    );
  }

  const running = run?.status === "running";

  return (
    <div className="mx-auto max-w-5xl space-y-8 p-8">
      <header className="flex flex-wrap items-start gap-4">
        <div className="min-w-[18rem] flex-1">
          <Link
            href={`/repos/${owner}/${repo}`}
            className="text-sm text-zinc-500 hover:text-zinc-300"
          >
            ← {detail.full_name}
          </Link>
          <h1 className="mt-1 text-2xl font-semibold text-zinc-100">Security audit</h1>
          <p className="mt-2 text-sm text-zinc-400">
            AI threat model and code review of the default branch. Every finding quotes the code
            it points at, and that quote is checked against the file.
            {detail.private && (
              <span className="text-amber-300/90">
                {" "}
                This repo is private: its code is sent to OpenAI when you run an audit.
              </span>
            )}
          </p>
        </div>
        <AuditControls owner={owner} repo={repo} running={running} />
      </header>

      {!run && (
        <p className="rounded-lg border border-dashed border-zinc-800 p-10 text-center text-sm text-zinc-500">
          This repository has not been audited yet. Click <b>Run audit</b> to audit the recommended
          files, every file, or the files you choose.
        </p>
      )}

      {run && (
        <p className="text-xs text-zinc-500">
          {running ? "Started" : "Last run"} {formatWhen(run.started_at)}
          {run.commit_sha && (
            <>
              {" "}
              · commit <span className="font-mono">{run.commit_sha.slice(0, 7)}</span>
            </>
          )}
        </p>
      )}

      {run && running && (
        <AuditLive
          key={run.id}
          owner={owner}
          repo={repo}
          initial={{
            status: run.status,
            step: run.step,
            started_at: run.started_at,
            error: run.error,
            live: run.live ?? null,
          }}
        />
      )}

      {run?.status === "failed" && (
        <p className="rounded-md border border-red-900/60 bg-red-950/40 p-4 text-sm text-red-300">
          The audit failed: {run.error}
        </p>
      )}

      {run && (
        <SecurityTabs
          owner={owner}
          repo={repo}
          defaultBranch={detail.default_branch}
          running={running}
          lastRun={lastRunOf(run)}
          report={run.status === "done" && run.result ? <AuditReport run={run} /> : null}
        />
      )}
    </div>
  );
}

/** What the run reviewed (or was asked to review, if it didn't finish), for "Re-run audit". */
function lastRunOf(run: AuditRun): LastRun {
  const mode = run.result?.coverage.mode ?? run.selection?.mode ?? "recommended";
  const paths = run.result?.coverage.files_reviewed ?? run.selection?.paths ?? [];
  return { mode, paths, commit_sha: run.commit_sha, started_at: run.started_at, status: run.status };
}

function SecuritySkeleton() {
  return (
    <div className="mx-auto max-w-5xl space-y-6 p-8">
      <div className="h-7 w-72 animate-pulse rounded bg-zinc-800" />
      <div className="h-24 animate-pulse rounded-lg bg-zinc-800/60" />
      <div className="h-64 animate-pulse rounded-lg bg-zinc-800/50" />
    </div>
  );
}

export default function SecurityPage({ params }: { params: Params }) {
  return (
    <Suspense fallback={<SecuritySkeleton />}>
      <SecurityView params={params} />
    </Suspense>
  );
}
