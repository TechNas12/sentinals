"use client";

import { useMemo, useState } from "react";

import type { CommitGraph } from "@/lib/api";
import { layoutGraph } from "@/lib/gitGraph";

// Lane colors: the dataviz skill's validated dark-mode categorical order.
const COLORS = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"];
const SURFACE = "#18181b"; // zinc-900, the card behind the graph

const ROW = 32;
const LANE = 16;
const PAD = 12;
const DOT = 4.5;

const color = (i: number) => COLORS[i % COLORS.length];
const xOf = (col: number) => PAD + col * LANE;
const yOf = (row: number) => row * ROW + ROW / 2;

function edgePath(r1: number, c1: number, r2: number, c2: number): string {
  const [x1, y1, x2, y2] = [xOf(c1), yOf(r1), xOf(c2), yOf(r2)];
  if (x1 === x2) return `M${x1} ${y1}V${y2}`;
  // Bend within one row so lines between columns read as branches/merges.
  const mid = (y1 + y2) / 2;
  return `M${x1} ${y1}C${x1} ${mid} ${x2} ${mid} ${x2} ${y2}`;
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}

export function GitGraph({ graph }: { graph: CommitGraph }) {
  const [hovered, setHovered] = useState<number | null>(null);
  const layout = useMemo(() => layoutGraph(graph.commits), [graph.commits]);

  // Branch names pointing at each commit.
  const refs = useMemo(() => {
    const map = new Map<string, string[]>();
    for (const b of graph.branches) map.set(b.sha, [...(map.get(b.sha) ?? []), b.name]);
    return map;
  }, [graph.branches]);

  const { commits } = graph;
  if (commits.length === 0) {
    return <p className="text-sm text-zinc-500">No commits yet.</p>;
  }

  const graphWidth = PAD * 2 + (layout.columns - 1) * LANE;
  const height = commits.length * ROW;

  return (
    <div>
      <p className="mb-3 text-sm text-zinc-400">
        <span className="font-semibold text-zinc-100">{commits.length}</span>{" "}
        {commits.length === 1 ? "commit" : "commits"} across{" "}
        <span className="font-semibold text-zinc-100">{graph.branches.length}</span>{" "}
        {graph.branches.length === 1 ? "branch" : "branches"}
        {graph.truncated && " (showing the most recent)"}
      </p>

      <div className="max-h-[640px] overflow-y-auto rounded-md border border-zinc-800">
        <div className="relative" style={{ height }}>
          <svg
            width={graphWidth}
            height={height}
            className="absolute left-0 top-0"
            role="img"
            aria-label={`Commit graph with ${commits.length} commits`}
          >
            {layout.edges.map((e, i) => (
              <path
                key={i}
                d={edgePath(e.row1, e.col1, e.row2, e.col2)}
                fill="none"
                stroke={color(e.color)}
                strokeWidth={2}
                strokeLinecap="round"
                opacity={e.row2 % 1 ? 0.45 : 1}
              />
            ))}
            {layout.nodes.map((n) => {
              const merge = commits[n.row].parents.length > 1;
              const r = hovered === n.row ? DOT + 1.5 : DOT;
              return (
                <circle
                  key={n.row}
                  cx={xOf(n.col)}
                  cy={yOf(n.row)}
                  r={r}
                  fill={merge ? SURFACE : color(n.color)}
                  stroke={merge ? color(n.color) : SURFACE}
                  strokeWidth={2}
                />
              );
            })}
          </svg>

          <ol style={{ paddingLeft: graphWidth }} onMouseLeave={() => setHovered(null)}>
            {commits.map((c, row) => (
              <li
                key={c.sha}
                onMouseEnter={() => setHovered(row)}
                style={{ height: ROW }}
                className={`flex items-center gap-3 pr-3 text-sm ${
                  hovered === row ? "bg-zinc-800/70" : ""
                }`}
              >
                <span className="flex min-w-0 flex-1 items-center gap-2">
                  {(refs.get(c.sha) ?? []).map((name) => (
                    <span
                      key={name}
                      className={`shrink-0 rounded border px-1.5 text-xs leading-5 ${
                        name === graph.default_branch
                          ? "border-cyan-700 bg-cyan-500/10 text-cyan-200"
                          : "border-zinc-700 bg-zinc-800 text-zinc-200"
                      }`}
                    >
                      {name}
                    </span>
                  ))}
                  <span className="truncate text-zinc-200" title={c.message}>
                    {c.message}
                  </span>
                </span>
                <span className="hidden w-28 shrink-0 truncate text-zinc-400 md:block">
                  {c.author}
                </span>
                <a
                  href={c.html_url}
                  target="_blank"
                  rel="noreferrer"
                  className="w-16 shrink-0 font-mono text-xs text-zinc-400 hover:text-cyan-300"
                >
                  {c.sha.slice(0, 7)}
                </a>
                <span className="w-24 shrink-0 text-right text-xs text-zinc-500">
                  {formatDate(c.date)}
                </span>
              </li>
            ))}
          </ol>
        </div>
      </div>
    </div>
  );
}
