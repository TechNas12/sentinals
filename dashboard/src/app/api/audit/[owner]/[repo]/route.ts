// Live status of a repo's audit, polled by the Security page while an audit runs.
// Same-origin only: it sends no CORS headers, so other sites can't read it.

import type { NextRequest } from "next/server";

import { ApiError, getAudit, type AuditStatus } from "@/lib/api";

const NAME = /^[A-Za-z0-9._-]{1,100}$/;

export async function GET(_req: NextRequest, ctx: RouteContext<"/api/audit/[owner]/[repo]">) {
  const { owner, repo } = await ctx.params;
  if (!NAME.test(owner) || !NAME.test(repo)) {
    return Response.json({ error: "Invalid repository name" }, { status: 400 });
  }
  try {
    const run = await getAudit(owner, repo);
    const body: AuditStatus | null = run
      ? {
          status: run.status,
          step: run.step,
          started_at: run.started_at,
          error: run.error,
          live: run.live ?? null,
        }
      : null;
    return Response.json(body, { headers: { "Cache-Control": "no-store" } });
  } catch (err) {
    const status = err instanceof ApiError && err.status ? err.status : 502;
    return Response.json({ error: err instanceof Error ? err.message : "Error" }, { status });
  }
}
