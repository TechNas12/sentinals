"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import { loadAuditFiles } from "@/app/repos/[owner]/[repo]/security/actions";
import type { AuditFiles, AuditSelection } from "@/lib/api";

type FileEntry = AuditFiles["files"][number];

type Folder = {
  name: string;
  path: string;
  folders: Map<string, Folder>;
  files: FileEntry[];
};

function buildTree(files: FileEntry[]): Folder {
  const root: Folder = { name: "", path: "", folders: new Map(), files: [] };
  for (const f of files) {
    const parts = f.path.split("/");
    let node = root;
    for (const part of parts.slice(0, -1)) {
      let next = node.folders.get(part);
      if (!next) {
        next = { name: part, path: node.path ? `${node.path}/${part}` : part, folders: new Map(), files: [] };
        node.folders.set(part, next);
      }
      node = next;
    }
    node.files.push(f);
  }
  return root;
}

function allFiles(node: Folder): FileEntry[] {
  return [...node.files, ...[...node.folders.values()].flatMap(allFiles)];
}

function kb(bytes: number) {
  return bytes < 1000 ? `${bytes} B` : `${Math.round(bytes / 1000)} KB`;
}

function Checkbox({
  checked,
  indeterminate = false,
  onChange,
  label,
}: {
  checked: boolean;
  indeterminate?: boolean;
  onChange: () => void;
  label: string;
}) {
  return (
    <input
      type="checkbox"
      aria-label={label}
      checked={checked}
      ref={(el) => {
        if (el) el.indeterminate = indeterminate;
      }}
      onChange={onChange}
      className="size-3.5 shrink-0 cursor-pointer accent-cyan-500"
    />
  );
}

/**
 * Choose exactly which files an audit reviews: a modal by default, or a panel inside the page
 * with `inline`. `initialPaths` pre-selects those files (e.g. the last run's); else all files.
 */
export function AuditFilePicker({
  owner,
  repo,
  starting,
  error,
  onClose,
  onStart,
  inline = false,
  initialPaths,
  disabled = false,
}: {
  owner: string;
  repo: string;
  starting: boolean;
  error: string | null;
  onClose?: () => void;
  onStart: (selection: AuditSelection) => void;
  inline?: boolean;
  initialPaths?: string[];
  disabled?: boolean;
}) {
  const [data, setData] = useState<AuditFiles | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [filter, setFilter] = useState("");
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  const dialogRef = useRef<HTMLDivElement>(null);
  // Read once when the list loads; later changes to the prop don't reset the user's choice.
  const initialPathsRef = useRef(initialPaths);

  useEffect(() => {
    let alive = true;
    loadAuditFiles(owner, repo).then((res) => {
      if (!alive) return;
      if (res.error || !res.data) {
        setLoadError(res.error ?? "Could not list the files.");
        return;
      }
      setData(res.data);
      const known = new Set(res.data.files.map((f) => f.path));
      const initial = (initialPathsRef.current ?? []).filter((p) => known.has(p));
      setSelected(initial.length ? new Set(initial) : known);
    });
    return () => {
      alive = false;
    };
  }, [owner, repo]);

  // Latest close handler and busy flag, read by the once-mounted key listener.
  const closeRef = useRef(onClose);
  const startingRef = useRef(starting);
  useEffect(() => {
    closeRef.current = onClose;
    startingRef.current = starting;
  });

  useEffect(() => {
    if (inline) return;
    dialogRef.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && !startingRef.current && closeRef.current?.();
    document.addEventListener("keydown", onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
    };
  }, [inline]);

  const needle = filter.trim().toLowerCase();
  const visible = useMemo(
    () => (data?.files ?? []).filter((f) => !needle || f.path.toLowerCase().includes(needle)),
    [data, needle],
  );
  const tree = useMemo(() => buildTree(visible), [visible]);

  const chosen = (data?.files ?? []).filter((f) => selected.has(f.path));
  const chosenBytes = chosen.reduce((n, f) => n + f.bytes, 0);
  const batchBytes = data?.batch_bytes ?? 40_000;
  const calls = chosen.length ? Math.ceil(chosenBytes / batchBytes) + 2 : 0;

  function setMany(paths: string[], on: boolean) {
    setSelected((prev) => {
      const next = new Set(prev);
      for (const p of paths) {
        if (on) next.add(p);
        else next.delete(p);
      }
      return next;
    });
  }

  function toggleFolder(path: string) {
    setCollapsed((prev) => {
      const next = new Set(prev);
      if (next.has(path)) next.delete(path);
      else next.add(path);
      return next;
    });
  }

  function renderFolder(node: Folder, depth: number): React.ReactNode {
    const folders = [...node.folders.values()].sort((a, b) => a.name.localeCompare(b.name));
    const files = [...node.files].sort((a, b) => a.path.localeCompare(b.path));
    return (
      <>
        {folders.map((folder) => {
          const inside = allFiles(folder);
          const on = inside.filter((f) => selected.has(f.path)).length;
          const open = needle !== "" || !collapsed.has(folder.path);
          return (
            <li key={`d:${folder.path}`}>
              <div
                className="flex items-center gap-2 rounded px-2 py-1 hover:bg-zinc-800/60"
                style={{ paddingLeft: `${depth * 16 + 8}px` }}
              >
                <Checkbox
                  label={`Select folder ${folder.path}`}
                  checked={on === inside.length}
                  indeterminate={on > 0 && on < inside.length}
                  onChange={() => setMany(inside.map((f) => f.path), on !== inside.length)}
                />
                <button
                  type="button"
                  onClick={() => toggleFolder(folder.path)}
                  className="flex min-w-0 flex-1 items-center gap-1.5 text-left text-zinc-300"
                  aria-expanded={open}
                >
                  <svg
                    viewBox="0 0 16 16"
                    aria-hidden
                    className={`size-3 shrink-0 text-zinc-500 transition-transform ${open ? "rotate-90" : ""}`}
                    fill="currentColor"
                  >
                    <path d="M6.22 3.22a.75.75 0 0 1 1.06 0l4.25 4.25a.75.75 0 0 1 0 1.06l-4.25 4.25a.75.75 0 0 1-1.06-1.06L9.94 8 6.22 4.28a.75.75 0 0 1 0-1.06Z" />
                  </svg>
                  <span className="truncate">{folder.name}/</span>
                  <span className="ml-auto shrink-0 pl-2 text-[11px] text-zinc-600">
                    {on}/{inside.length}
                  </span>
                </button>
              </div>
              {open && <ul>{renderFolder(folder, depth + 1)}</ul>}
            </li>
          );
        })}
        {files.map((f) => {
          const parts = Math.ceil(f.bytes / batchBytes);
          return (
            <li key={f.path}>
              <label
                className="flex cursor-pointer items-center gap-2 rounded px-2 py-1 hover:bg-zinc-800/60"
                style={{ paddingLeft: `${depth * 16 + 8}px` }}
              >
                <Checkbox
                  label={`Select ${f.path}`}
                  checked={selected.has(f.path)}
                  onChange={() => setMany([f.path], !selected.has(f.path))}
                />
                <span className="truncate text-zinc-400">{f.path.split("/").pop()}</span>
                {f.recommended && (
                  <span className="shrink-0 rounded border border-cyan-900/70 px-1 text-[10px] text-cyan-400/90">
                    recommended
                  </span>
                )}
                <span className="ml-auto shrink-0 pl-2 text-[11px] text-zinc-600">
                  {kb(f.bytes)}
                  {parts > 1 && ` · ${parts} parts`}
                </span>
              </label>
            </li>
          );
        })}
      </>
    );
  }

  const visiblePaths = visible.map((f) => f.path);
  const lastRun = (initialPaths ?? []).filter((p) => data?.files.some((f) => f.path === p));

  const panel = (
    <div
      ref={dialogRef}
      role={inline ? "region" : "dialog"}
      aria-modal={inline ? undefined : true}
      aria-labelledby="audit-picker-title"
      tabIndex={-1}
      className={
        inline
          ? "flex h-[36rem] flex-col rounded-lg border border-zinc-800 bg-zinc-900 text-sm outline-none"
          : "flex h-[min(85vh,44rem)] w-full max-w-2xl flex-col rounded-lg border border-zinc-700 bg-zinc-900 text-sm shadow-2xl shadow-black/50 outline-none"
      }
    >
      <div className="border-b border-zinc-800 px-5 py-4">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 id="audit-picker-title" className="text-base font-semibold text-zinc-100">
              {inline ? "Choose the files" : "Choose files to audit"}
            </h2>
            <p className="mt-1 text-xs text-zinc-500">
              {owner}/{repo}
              {data && (
                <>
                  {" "}
                  · commit <span className="font-mono">{data.commit_sha.slice(0, 7)}</span> ·{" "}
                  {data.files.length} reviewable files
                </>
              )}
            </p>
          </div>
          {!inline && (
            <button
              type="button"
              onClick={onClose}
              disabled={starting}
              aria-label="Close"
              className="rounded p-1 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-200 disabled:opacity-40"
            >
              <svg viewBox="0 0 16 16" aria-hidden className="size-4" fill="currentColor">
                <path d="M3.72 3.72a.75.75 0 0 1 1.06 0L8 6.94l3.22-3.22a.75.75 0 1 1 1.06 1.06L9.06 8l3.22 3.22a.75.75 0 1 1-1.06 1.06L8 9.06l-3.22 3.22a.75.75 0 0 1-1.06-1.06L6.94 8 3.72 4.78a.75.75 0 0 1 0-1.06Z" />
              </svg>
            </button>
          )}
        </div>
        {data && (
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <input
              type="search"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              placeholder="Filter by path, e.g. actions/ or .sql"
              aria-label="Filter files"
              className="min-w-[12rem] flex-1 rounded-md border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-sm text-zinc-200 placeholder:text-zinc-600 focus:border-cyan-600 focus:outline-none"
            />
            <button
              type="button"
              onClick={() => setMany(visiblePaths, true)}
              className="rounded-md border border-zinc-700 px-2.5 py-1.5 text-xs text-zinc-300 hover:bg-zinc-800"
            >
              {needle ? "Select shown" : "Select all"}
            </button>
            <button
              type="button"
              onClick={() => setMany(visiblePaths, false)}
              className="rounded-md border border-zinc-700 px-2.5 py-1.5 text-xs text-zinc-300 hover:bg-zinc-800"
            >
              {needle ? "Clear shown" : "Clear all"}
            </button>
            <button
              type="button"
              onClick={() => setSelected(new Set(data.files.filter((f) => f.recommended).map((f) => f.path)))}
              className="rounded-md border border-zinc-700 px-2.5 py-1.5 text-xs text-zinc-300 hover:bg-zinc-800"
            >
              Recommended only
            </button>
            {lastRun.length > 0 && (
              <button
                type="button"
                onClick={() => setSelected(new Set(lastRun))}
                className="rounded-md border border-zinc-700 px-2.5 py-1.5 text-xs text-zinc-300 hover:bg-zinc-800"
              >
                Last run&apos;s files
              </button>
            )}
          </div>
        )}
      </div>

      <div className="min-h-[12rem] flex-1 overflow-y-auto px-3 py-2">
        {loadError && (
          <p className="m-2 rounded-md border border-red-900/60 bg-red-950/40 p-3 text-red-300">{loadError}</p>
        )}
        {!data && !loadError && (
          <div className="space-y-2 p-2" aria-label="Loading files">
            {Array.from({ length: 8 }, (_, i) => (
              <div key={i} className="h-5 animate-pulse rounded bg-zinc-800/70" />
            ))}
          </div>
        )}
        {data && visible.length === 0 && (
          <p className="p-4 text-center text-zinc-500">No files match “{filter}”.</p>
        )}
        {data && visible.length > 0 && <ul className="font-mono text-xs">{renderFolder(tree, 0)}</ul>}
        {data && data.excluded.length > 0 && !needle && (
          <details className="mx-2 mt-3 border-t border-zinc-800 pt-2 text-xs">
            <summary className="cursor-pointer text-zinc-500 hover:text-zinc-300">
              Not reviewable ({data.excluded.length}): images, lock files, docs, styles, secrets
            </summary>
            <ul className="mt-2 space-y-0.5 font-mono text-zinc-600">
              {data.excluded.map((x) => (
                <li key={x.path} className="truncate">
                  {x.path} <span className="font-sans">— {x.reason}</span>
                </li>
              ))}
            </ul>
          </details>
        )}
        {data?.truncated && (
          <p className="mx-2 mt-2 text-xs text-amber-300/90">
            GitHub returned a partial file list for this large repository; some files may be missing.
          </p>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-3 border-t border-zinc-800 px-5 py-3">
        <p className="text-xs text-zinc-400">
          <span className="text-zinc-200">{chosen.length}</span> files · {kb(chosenBytes)} · about{" "}
          {calls} model calls
        </p>
        {error && <p className="w-full text-xs text-red-300 sm:order-last">{error}</p>}
        <div className="ml-auto flex gap-2">
          {!inline && (
            <button
              type="button"
              onClick={onClose}
              disabled={starting}
              className="rounded-md px-3 py-1.5 text-sm text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200 disabled:opacity-40"
            >
              Cancel
            </button>
          )}
          <button
            type="button"
            disabled={!data || chosen.length === 0 || starting || disabled}
            onClick={() =>
              data &&
              onStart(
                chosen.length === data.files.length
                  ? { mode: "all", commit_sha: data.commit_sha }
                  : { mode: "custom", paths: chosen.map((f) => f.path), commit_sha: data.commit_sha },
              )
            }
            className="inline-flex items-center gap-2 rounded-md bg-cyan-600 px-3.5 py-1.5 text-sm font-medium text-white hover:bg-cyan-500 disabled:cursor-not-allowed disabled:bg-zinc-700 disabled:text-zinc-400"
          >
            {starting && (
              <span className="size-3 animate-spin rounded-full border-2 border-white/40 border-t-white motion-reduce:animate-none" />
            )}
            {starting ? "Starting…" : `Audit ${chosen.length} file${chosen.length === 1 ? "" : "s"}`}
          </button>
        </div>
      </div>
    </div>
  );

  if (inline) return panel;
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
      onMouseDown={(e) => e.target === e.currentTarget && !starting && onClose?.()}
    >
      {panel}
    </div>
  );
}
