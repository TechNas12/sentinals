// Server-side helpers for talking to the Sentinals FastAPI backend.

const API_URL = process.env.SENTINALS_API_URL ?? "http://127.0.0.1:8000";

export type RepoSummary = {
  owner: string;
  name: string;
  full_name: string;
  private: boolean;
};

export type RepoDetail = {
  full_name: string;
  description: string | null;
  html_url: string;
  private: boolean;
  default_branch: string;
  language: string | null;
  stars: number;
  forks: number;
  open_issues: number;
  pushed_at: string | null;
};

export type PullRequest = {
  number: number;
  title: string;
  html_url: string;
  author: string;
  draft: boolean;
  head: string;
  base: string;
  updated_at: string;
};

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

async function get<T>(path: string): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`);
  } catch {
    throw new ApiError(
      `Can't reach the Sentinals API at ${API_URL}. Start it with: uv run sentinals-api`,
      0,
    );
  }
  if (!res.ok) {
    let detail = `API error ${res.status}`;
    try {
      const body = await res.json();
      if (body?.detail) detail = String(body.detail);
    } catch {}
    throw new ApiError(detail, res.status);
  }
  return res.json() as Promise<T>;
}

export const getRepos = () => get<RepoSummary[]>("/api/repos");

export const getRepo = (owner: string, repo: string) =>
  get<RepoDetail>(`/api/repos/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}`);

export const getPulls = (owner: string, repo: string) =>
  get<PullRequest[]>(
    `/api/repos/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/pulls`,
  );

export type Language = { name: string; bytes: number; percent: number };

export type GraphCommitInfo = {
  sha: string;
  parents: string[];
  message: string; // first line only
  author: string;
  avatar_url: string | null;
  date: string;
  html_url: string;
};

export type CommitGraph = {
  default_branch: string;
  branches: { name: string; sha: string }[];
  commits: GraphCommitInfo[]; // children before parents, newest first
  truncated: boolean;
};

export const getLanguages = (owner: string, repo: string) =>
  get<Language[]>(
    `/api/repos/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/languages`,
  );

export const getCommitGraph = (owner: string, repo: string) =>
  get<CommitGraph>(
    `/api/repos/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/commit-graph`,
  );

export function formatDate(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

// ---- Security audit ------------------------------------------------------

export type Severity = "critical" | "high" | "medium" | "low" | "info";
export type Level = "high" | "medium" | "low";

export type ThreatModel = {
  summary: string;
  components: string[];
  assets: string[];
  entry_points: { name: string; kind: string; location: string; description: string }[];
  trust_boundaries: { name: string; description: string }[];
  threats: {
    stride: string;
    title: string;
    boundary: string;
    description: string;
    likelihood: Level;
    impact: Level;
    mitigation: string;
  }[];
};

export type Finding = {
  id: string;
  title: string;
  cwe: string;
  owasp: string;
  severity: Severity;
  confidence: Level;
  file: string;
  line_start: number | null;
  line_end: number | null;
  evidence: string;
  explanation: string;
  attack_scenario: string;
  fix: string;
  source: "llm" | "local";
  agent_prompt?: string;
  triage_note?: string;
  also_at?: { file: string; line_start: number | null; line_end: number | null }[];
};

export type AttackChain = { title: string; finding_ids: string[]; steps: string[]; impact: string };

export type AuditResult = {
  summary: string;
  overall_risk: Severity;
  counts: Record<Severity, number>;
  threat_model: ThreatModel;
  findings: Finding[];
  attack_chains: AttackChain[];
  dropped: { unverified: number; triaged_out: number; duplicates: number };
  agent_prompt_all?: string | null;
  coverage: {
    mode?: AuditMode;
    files_total: number;
    files_reviewed: string[];
    bytes_reviewed: number;
    files_skipped: { path: string; reason: string }[];
  };
};

export type AuditPhase = "download" | "select" | "threat_model" | "review" | "verify" | "triage";

/** Live progress of a running audit, updated by the backend as it works. */
export type AuditLive = {
  phase: AuditPhase | null;
  phases: AuditPhase[];
  files: { path: string; state: "queued" | "scanning" | "done"; issues: number }[];
  batch: number;
  batches: number;
  potential_issues: number;
  threat: { summary: string; entry_points: string[]; assets: string[]; threats: number } | null;
  log: { at: string; text: string }[];
};

/** What the live view polls for while an audit runs. */
export type AuditStatus = Pick<AuditRun, "status" | "step" | "started_at" | "error"> & {
  live: AuditLive | null;
};

export type AuditRun = {
  id: string;
  owner: string;
  repo: string;
  full_name: string;
  html_url: string;
  private: boolean;
  default_branch: string;
  commit_sha: string | null;
  selection?: AuditSelection;
  model: string;
  status: "running" | "done" | "failed";
  step: string;
  started_at: string;
  finished_at: string | null;
  error: string | null;
  usage: { prompt_tokens: number; completion_tokens: number; calls: number };
  result: AuditResult | null;
  live?: AuditLive | null;
};

export type AuditSummary = Pick<
  AuditRun,
  "id" | "status" | "started_at" | "finished_at" | "commit_sha" | "model"
> & { overall_risk: Severity | null; counts: Record<Severity, number> | null };

const repoPath = (owner: string, repo: string) =>
  `/api/repos/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}`;

export const getAudit = (owner: string, repo: string) =>
  get<AuditRun | null>(`${repoPath(owner, repo)}/audit`);

export const getAudits = (owner: string, repo: string) =>
  get<AuditSummary[]>(`${repoPath(owner, repo)}/audits`);

/** Which files an audit reviews: the scored top picks, every file, or a hand-picked list. */
export type AuditMode = "recommended" | "all" | "custom";

export type AuditSelection = {
  mode: AuditMode;
  paths?: string[] | null;
  commit_sha?: string | null;
};

/** The default branch's files for the audit file picker (paths and sizes, no contents). */
export type AuditFiles = {
  commit_sha: string;
  files: { path: string; bytes: number; recommended: boolean }[];
  excluded: { path: string; reason: string }[];
  truncated: boolean;
  batch_bytes: number;
};

export const getAuditFiles = (owner: string, repo: string) =>
  get<AuditFiles>(`${repoPath(owner, repo)}/audit/files`);

export async function startAudit(
  owner: string,
  repo: string,
  selection?: AuditSelection,
): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${repoPath(owner, repo)}/audit`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(selection ?? {}),
    });
  } catch {
    throw new ApiError(`Can't reach the Sentinals API at ${API_URL}.`, 0);
  }
  if (!res.ok) {
    let detail = `API error ${res.status}`;
    try {
      const body = await res.json();
      if (body?.detail) detail = String(body.detail);
    } catch {}
    throw new ApiError(detail, res.status);
  }
}
