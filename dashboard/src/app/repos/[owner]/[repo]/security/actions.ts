"use server";

import { refresh } from "next/cache";

import { ApiError, getAuditFiles, startAudit, type AuditFiles, type AuditSelection } from "@/lib/api";

const NAME = /^[A-Za-z0-9._-]{1,100}$/;
const SHA = /^[0-9a-f]{40}$/;
const MODES = new Set(["recommended", "all", "custom"]);
const MAX_PATHS = 5000;

function cleanSelection(selection: AuditSelection | undefined): AuditSelection | string {
  if (!selection) return { mode: "recommended" };
  if (!MODES.has(selection.mode)) return "Unknown audit mode.";
  if (selection.commit_sha && !SHA.test(selection.commit_sha)) return "Invalid commit.";
  if (selection.mode !== "custom") {
    return { mode: selection.mode, commit_sha: selection.commit_sha ?? null };
  }
  const paths = (selection.paths ?? []).filter((p) => typeof p === "string" && p.length < 1000);
  if (paths.length === 0) return "Choose at least one file to audit.";
  if (paths.length > MAX_PATHS) return `Choose at most ${MAX_PATHS} files.`;
  return { mode: "custom", paths, commit_sha: selection.commit_sha ?? null };
}

export async function runAudit(
  owner: string,
  repo: string,
  selection?: AuditSelection,
): Promise<{ error: string | null }> {
  if (!NAME.test(owner) || !NAME.test(repo)) return { error: "Invalid repository name." };
  const clean = cleanSelection(selection);
  if (typeof clean === "string") return { error: clean };
  try {
    await startAudit(owner, repo, clean);
  } catch (err) {
    return { error: err instanceof ApiError ? err.message : "Could not start the audit." };
  }
  refresh();
  return { error: null };
}

export async function loadAuditFiles(
  owner: string,
  repo: string,
): Promise<{ data: AuditFiles | null; error: string | null }> {
  if (!NAME.test(owner) || !NAME.test(repo)) return { data: null, error: "Invalid repository name." };
  try {
    return { data: await getAuditFiles(owner, repo), error: null };
  } catch (err) {
    return { data: null, error: err instanceof ApiError ? err.message : "Could not list the files." };
  }
}
