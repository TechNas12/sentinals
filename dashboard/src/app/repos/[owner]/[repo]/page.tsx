import { Suspense } from "react";

import { ApiError, formatDate, getPulls, getRepo } from "@/lib/api";

type Params = Promise<{ owner: string; repo: string }>;

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-lg border border-zinc-800 bg-zinc-900 px-4 py-3">
      <div className="text-xs uppercase tracking-wide text-zinc-500">{label}</div>
      <div className="mt-1 text-lg font-semibold text-zinc-100">{value}</div>
    </div>
  );
}

async function RepoView({ params }: { params: Params }) {
  const { owner, repo } = await params;

  let detail, pulls;
  try {
    [detail, pulls] = await Promise.all([getRepo(owner, repo), getPulls(owner, repo)]);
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

  return (
    <div className="mx-auto max-w-5xl space-y-8 p-8">
      <header>
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-semibold text-zinc-100">{detail.full_name}</h1>
          <span className="rounded-full border border-zinc-700 px-2 py-0.5 text-xs text-zinc-400">
            {detail.private ? "Private" : "Public"}
          </span>
          <a
            href={detail.html_url}
            target="_blank"
            rel="noreferrer"
            className="ml-auto text-sm text-cyan-400 hover:text-cyan-300"
          >
            Open on GitHub ↗
          </a>
        </div>
        <p className="mt-2 text-zinc-400">{detail.description ?? "No description."}</p>
      </header>

      <section className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Language" value={detail.language ?? "—"} />
        <Stat label="Default branch" value={detail.default_branch} />
        <Stat label="Open PRs" value={pulls.length} />
        <Stat label="Last push" value={formatDate(detail.pushed_at)} />
      </section>

      <section>
        <h2 className="mb-3 text-sm font-medium uppercase tracking-wider text-zinc-500">
          Open pull requests
        </h2>
        {pulls.length === 0 ? (
          <p className="rounded-lg border border-dashed border-zinc-800 p-6 text-center text-sm text-zinc-500">
            No open pull requests.
          </p>
        ) : (
          <ul className="divide-y divide-zinc-800 overflow-hidden rounded-lg border border-zinc-800 bg-zinc-900">
            {pulls.map((pr) => (
              <li key={pr.number} className="px-4 py-3">
                <a
                  href={pr.html_url}
                  target="_blank"
                  rel="noreferrer"
                  className="font-medium text-zinc-100 hover:text-cyan-300"
                >
                  {pr.title}
                </a>
                {pr.draft && (
                  <span className="ml-2 rounded border border-zinc-700 px-1.5 text-xs text-zinc-400">
                    Draft
                  </span>
                )}
                <div className="mt-1 text-xs text-zinc-500">
                  #{pr.number} by {pr.author} · {pr.head} → {pr.base} · updated{" "}
                  {formatDate(pr.updated_at)}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

function RepoSkeleton() {
  return (
    <div className="mx-auto max-w-5xl space-y-6 p-8">
      <div className="h-7 w-72 animate-pulse rounded bg-zinc-800" />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className="h-16 animate-pulse rounded-lg bg-zinc-800/70" />
        ))}
      </div>
      <div className="h-40 animate-pulse rounded-lg bg-zinc-800/50" />
    </div>
  );
}

export default function RepoPage({ params }: { params: Params }) {
  return (
    <Suspense fallback={<RepoSkeleton />}>
      <RepoView params={params} />
    </Suspense>
  );
}
