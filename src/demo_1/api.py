"""FastAPI backend for the Sentinals dashboard.

Run with:  uv run sentinals-api   (serves on http://localhost:8000)
"""

from functools import lru_cache

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from demo_1.github_app import GitHubApp, GitHubAppError

APP_SLUG = "sentinals-technas12"

app = FastAPI(title="Sentinals API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


@lru_cache(maxsize=1)
def github() -> GitHubApp:
    return GitHubApp()


def _gh():
    try:
        return github()
    except GitHubAppError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


def _get_json(path: str, params: dict | None = None):
    try:
        resp = _gh().get(path, params)
    except GitHubAppError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    if resp.status_code == 404:
        raise HTTPException(status_code=404, detail="Not found or the app has no access")
    if resp.status_code >= 400:
        raise HTTPException(status_code=502, detail=f"GitHub error {resp.status_code}")
    return resp.json()


@app.get("/api/health")
def health() -> dict:
    return {"ok": True}


@app.get("/api/app")
def app_info() -> dict:
    return {
        "slug": APP_SLUG,
        "manage_url": f"https://github.com/apps/{APP_SLUG}/installations/new",
    }


@app.get("/api/repos")
def list_repos() -> list[dict]:
    try:
        repos = _gh().list_repos()
    except GitHubAppError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return sorted(
        (
            {
                "owner": r["owner"]["login"],
                "name": r["name"],
                "full_name": r["full_name"],
                "private": r["private"],
            }
            for r in repos
        ),
        key=lambda r: r["full_name"].lower(),
    )


@app.get("/api/repos/{owner}/{repo}")
def repo_detail(owner: str, repo: str) -> dict:
    r = _get_json(f"/repos/{owner}/{repo}")
    return {
        "full_name": r["full_name"],
        "description": r["description"],
        "html_url": r["html_url"],
        "private": r["private"],
        "default_branch": r["default_branch"],
        "language": r["language"],
        "stars": r["stargazers_count"],
        "forks": r["forks_count"],
        "open_issues": r["open_issues_count"],
        "pushed_at": r["pushed_at"],
    }


@app.get("/api/repos/{owner}/{repo}/pulls")
def repo_pulls(owner: str, repo: str) -> list[dict]:
    pulls = _get_json(
        f"/repos/{owner}/{repo}/pulls",
        {"state": "open", "per_page": 50, "sort": "updated", "direction": "desc"},
    )
    return [
        {
            "number": p["number"],
            "title": p["title"],
            "html_url": p["html_url"],
            "author": p["user"]["login"],
            "draft": p["draft"],
            "head": p["head"]["ref"],
            "base": p["base"]["ref"],
            "updated_at": p["updated_at"],
        }
        for p in pulls
    ]


def run() -> None:
    from demo_1.utils import get_project_root

    uvicorn.run(
        "demo_1.api:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
        reload_dirs=[str(get_project_root() / "src")],
    )
