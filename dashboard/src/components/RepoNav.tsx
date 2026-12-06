"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

import type { RepoSummary } from "@/lib/api";

export function RepoNav({ repos }: { repos: RepoSummary[] }) {
  const pathname = usePathname();
  const [query, setQuery] = useState("");

  const q = query.trim().toLowerCase();
  const shown = q ? repos.filter((r) => r.name.toLowerCase().includes(q)) : repos;

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="pb-2 pr-1">
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={`Filter ${repos.length} repos…`}
          className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-sm text-zinc-200 placeholder:text-zinc-500 focus:border-cyan-600 focus:outline-none"
        />
      </div>
      <nav className="min-h-0 flex-1 overflow-y-auto pb-3 pr-1">
        {shown.length === 0 && (
          <p className="px-2 py-3 text-sm text-zinc-500">No repos match “{query}”.</p>
        )}
        <ul className="space-y-0.5">
          {shown.map((r) => {
            const href = `/repos/${r.owner}/${r.name}`;
            const active = pathname === href || pathname.startsWith(`${href}/`);
            return (
              <li key={r.full_name}>
                <Link
                  href={href}
                  className={`flex items-center gap-2 rounded-md px-2 py-1.5 text-sm transition-colors ${
                    active
                      ? "bg-cyan-500/15 text-cyan-300"
                      : "text-zinc-300 hover:bg-zinc-800/70 hover:text-zinc-100"
                  }`}
                >
                  <span className="truncate">{r.name}</span>
                  {r.private && (
                    <span className="ml-auto shrink-0 rounded border border-zinc-700 px-1 text-[10px] uppercase tracking-wide text-zinc-500">
                      private
                    </span>
                  )}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
    </div>
  );
}
