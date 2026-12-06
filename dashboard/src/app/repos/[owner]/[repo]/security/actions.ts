"use server";

import { refresh } from "next/cache";

import { ApiError, startAudit } from "@/lib/api";

const NAME = /^[A-Za-z0-9._-]{1,100}$/;

export async function runAudit(owner: string, repo: string): Promise<{ error: string | null }> {
  if (!NAME.test(owner) || !NAME.test(repo)) return { error: "Invalid repository name." };
  try {
    await startAudit(owner, repo);
  } catch (err) {
    return { error: err instanceof ApiError ? err.message : "Could not start the audit." };
  }
  refresh();
  return { error: null };
}
