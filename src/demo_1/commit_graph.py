"""Builds the data behind the dashboard's git commit graph.

Commits are collected from every branch, de-duplicated, and put in
topological order: a commit always comes before its parents, and among the
commits that are ready to show, the newest goes first (like `git log --graph
--date-order`).
"""

import heapq
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from demo_1.github_app import GitHubApp

MAX_BRANCHES = 30
COMMITS_PER_BRANCH = 100
MAX_COMMITS = 300


class RepoNotFound(Exception):
    pass


def _simplify(c: dict) -> dict:
    commit = c["commit"]
    author = c.get("author") or {}
    return {
        "sha": c["sha"],
        "parents": [p["sha"] for p in c["parents"]],
        "message": commit["message"].split("\n", 1)[0],
        "author": author.get("login") or commit["author"]["name"],
        "avatar_url": author.get("avatar_url"),
        "date": commit["committer"]["date"],
        "html_url": c["html_url"],
    }


def topo_order(commits: dict[str, dict]) -> list[dict]:
    """Children before parents; newest first among commits that are ready."""
    children_left = {sha: 0 for sha in commits}
    for c in commits.values():
        for p in c["parents"]:
            if p in children_left:
                children_left[p] += 1

    ready: list[tuple[float, str]] = []

    def push(sha: str) -> None:
        # heapq pops the smallest, so negate the timestamp to pop the newest first.
        heapq.heappush(ready, (-_timestamp(commits[sha]["date"]), sha))

    for sha, n in children_left.items():
        if n == 0:
            push(sha)

    ordered = []
    while ready:
        _, sha = heapq.heappop(ready)
        c = commits[sha]
        ordered.append(c)
        for p in c["parents"]:
            if p in children_left:
                children_left[p] -= 1
                if children_left[p] == 0:
                    push(p)
    return ordered


def _timestamp(iso: str) -> float:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()


def build_commit_graph(gh: GitHubApp, owner: str, repo: str) -> dict:
    base = f"/repos/{owner}/{repo}"

    repo_resp = gh.get(base)
    if repo_resp.status_code == 404:
        raise RepoNotFound()
    repo_resp.raise_for_status()
    default_branch = repo_resp.json()["default_branch"]

    br_resp = gh.get(f"{base}/branches", {"per_page": 100})
    br_resp.raise_for_status()
    branches = [{"name": b["name"], "sha": b["commit"]["sha"]} for b in br_resp.json()]
    # Default branch first, then the rest alphabetically; cap how many we walk.
    branches.sort(key=lambda b: (b["name"] != default_branch, b["name"].lower()))
    branches = branches[:MAX_BRANCHES]

    def fetch(branch: dict) -> list[dict]:
        resp = gh.get(f"{base}/commits", {"sha": branch["sha"], "per_page": COMMITS_PER_BRANCH})
        if resp.status_code == 409:  # empty repository
            return []
        resp.raise_for_status()
        return [_simplify(c) for c in resp.json()]

    commits: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        for batch in pool.map(fetch, branches):
            for c in batch:
                commits.setdefault(c["sha"], c)

    ordered = topo_order(commits)
    truncated = len(ordered) > MAX_COMMITS
    ordered = ordered[:MAX_COMMITS]

    return {
        "default_branch": default_branch,
        "branches": branches,
        "commits": ordered,
        "truncated": truncated,
    }
