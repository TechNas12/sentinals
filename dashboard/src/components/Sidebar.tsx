import Link from "next/link";
import { Suspense } from "react";

import { getRepos } from "@/lib/api";
import { RepoNav } from "./RepoNav";
import { SidebarSection } from "./SidebarSection";

function RepoIcon() {
  return (
    <svg viewBox="0 0 16 16" aria-hidden className="size-4 text-zinc-400" fill="currentColor">
      <path d="M2 2.5A2.5 2.5 0 0 1 4.5 0h8.75a.75.75 0 0 1 .75.75v12.5a.75.75 0 0 1-.75.75h-2.5a.75.75 0 0 1 0-1.5h1.75v-2h-8a1 1 0 0 0-.714 1.7.75.75 0 1 1-1.072 1.05A2.495 2.495 0 0 1 2 11.5Zm10.5-1h-8a1 1 0 0 0-1 1v6.708A2.486 2.486 0 0 1 4.5 9h8ZM5 12.25a.25.25 0 0 1 .25-.25h3.5a.25.25 0 0 1 .25.25v3.25a.25.25 0 0 1-.4.2l-1.45-1.087a.249.249 0 0 0-.3 0L5.4 15.7a.25.25 0 0 1-.4-.2Z" />
    </svg>
  );
}

async function RepoList() {
  let repos;
  try {
    repos = await getRepos();
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Could not load repositories.";
    return (
      <p className="mx-3 rounded-md border border-red-900/60 bg-red-950/40 p-3 text-xs text-red-300">
        {msg}
      </p>
    );
  }
  return <RepoNav repos={repos} />;
}

function RepoListSkeleton() {
  return (
    <div className="space-y-2 px-2 py-2">
      {Array.from({ length: 10 }).map((_, i) => (
        <div key={i} className="h-4 animate-pulse rounded bg-zinc-800" />
      ))}
    </div>
  );
}

export function Sidebar() {
  return (
    <aside className="flex h-screen w-64 shrink-0 flex-col border-r border-zinc-800 bg-zinc-950">
      <Link href="/" className="flex items-center gap-2 px-4 py-4">
        <span className="grid size-7 place-items-center rounded-md bg-cyan-500/20 text-sm font-bold text-cyan-300">
          S
        </span>
        <span className="font-semibold tracking-tight text-zinc-100">Sentinals</span>
      </Link>
      <SidebarSection title="Repositories" icon={<RepoIcon />}>
        <Suspense fallback={<RepoListSkeleton />}>
          <RepoList />
        </Suspense>
      </SidebarSection>
    </aside>
  );
}
