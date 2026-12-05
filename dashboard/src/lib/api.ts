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

export function formatDate(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}
