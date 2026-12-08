"""FastAPI backend for the Sentinals dashboard.

Run with:  uv run sentinals-api   (serves on http://localhost:8000)
"""

import hashlib
import hmac
import json
import os
from functools import lru_cache
from typing import Literal

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from demo_1.commit_graph import RepoNotFound, build_commit_graph
from demo_1.fix_prompts import add_prompts
from demo_1.github_app import GitHubApp, GitHubAppError
from demo_1.llm import LLM, LLMError
from demo_1.pr_chat import CHAT_EVENTS
from demo_1.pr_chat import handle_event as handle_chat_event
from demo_1.pr_review import REVIEW_ACTIONS, dry_run_forced, pr_reviews
from demo_1.pr_trigger import auto_review_enabled, on_pull_request
from demo_1.security_audit import (
    MAX_SELECTED_PATHS,
    AuditBusy,
    AuditError,
    audits,
    list_reviewable,
    valid_name,
)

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


@app.get("/api/repos/{owner}/{repo}/languages")
def repo_languages(owner: str, repo: str) -> list[dict]:
    """Bytes of code per language, largest first, with percentages like GitHub shows."""
    data: dict[str, int] = _get_json(f"/repos/{owner}/{repo}/languages")
    total = sum(data.values())
    if not total:
        return []
    return [
        {"name": name, "bytes": size, "percent": round(size * 100 / total, 1)}
        for name, size in sorted(data.items(), key=lambda kv: kv[1], reverse=True)
    ]


@app.get("/api/repos/{owner}/{repo}/commit-graph")
def repo_commit_graph(owner: str, repo: str) -> dict:
    """Commits from every branch, children before parents, for drawing a git graph."""
    try:
        return build_commit_graph(_gh(), owner, repo)
    except RepoNotFound as exc:
        raise HTTPException(status_code=404, detail="Not found or the app has no access") from exc
    except (GitHubAppError, httpx.HTTPError) as exc:
        raise HTTPException(status_code=502, detail=f"GitHub error: {exc}") from exc


def _check_names(owner: str, repo: str) -> None:
    if not (valid_name(owner) and valid_name(repo)):
        raise HTTPException(status_code=400, detail="Invalid owner or repository name")


class AuditSelection(BaseModel):
    """Which files an audit reviews. An empty body means "recommended"."""

    mode: Literal["recommended", "all", "custom"] = "recommended"
    paths: list[str] | None = Field(default=None, max_length=MAX_SELECTED_PATHS)
    commit_sha: str | None = Field(default=None, pattern=r"^[0-9a-f]{40}$")


@app.get("/api/repos/{owner}/{repo}/audit/files")
def audit_files(owner: str, repo: str) -> dict:
    """Every file of the default branch, split into reviewable and excluded, for the file picker."""
    _check_names(owner, repo)
    r = _get_json(f"/repos/{owner}/{repo}")
    try:
        return list_reviewable(_gh(), r["owner"]["login"], r["name"], r["default_branch"])
    except AuditError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (GitHubAppError, httpx.HTTPError) as exc:
        raise HTTPException(status_code=502, detail=f"GitHub error: {exc}") from exc


@app.post("/api/repos/{owner}/{repo}/audit", status_code=202)
def start_audit(owner: str, repo: str, request: Request, selection: AuditSelection | None = None) -> dict:
    """Start an AI security audit of the repo's default branch (runs in the background).

    Requires a JSON content type: browsers can't send that cross-site without a CORS
    preflight, and CORS here only allows GET, so other websites can't start paid runs.
    """
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
        raise HTTPException(status_code=415, detail="Send Content-Type: application/json")
    _check_names(owner, repo)
    selection = selection or AuditSelection()
    if selection.mode == "custom" and not selection.paths:
        raise HTTPException(status_code=400, detail="Choose at least one file to audit.")
    r = _get_json(f"/repos/{owner}/{repo}")
    try:
        llm = LLM()
    except LLMError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    info = {
        "owner": r["owner"]["login"],
        "repo": r["name"],
        "full_name": r["full_name"],
        "html_url": r["html_url"],
        "private": r["private"],
        "default_branch": r["default_branch"],
    }
    try:
        run = audits.start(_gh(), llm, info, selection.model_dump())
    except AuditBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"run_id": run["id"], "status": run["status"]}


@app.get("/api/repos/{owner}/{repo}/audit")
def latest_audit(owner: str, repo: str) -> dict | None:
    """The latest audit run (running or finished), or null if the repo was never audited."""
    _check_names(owner, repo)
    run = audits.latest(owner, repo)
    if run and run.get("result"):
        run = {**run, "result": add_prompts(run["result"], f"the {run['full_name']} repository")}
    return run


@app.get("/api/repos/{owner}/{repo}/audits")
def audit_history(owner: str, repo: str) -> list[dict]:
    _check_names(owner, repo)
    return audits.history(owner, repo)


def _llm_or_500() -> LLM:
    try:
        return LLM()
    except LLMError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/repos/{owner}/{repo}/pulls/{number}/security-review", status_code=202)
def start_pr_review(owner: str, repo: str, number: int, request: Request, dry_run: bool = False) -> dict:
    """Review a PR for security issues and post the result on it (dry_run: build it, don't post)."""
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
        raise HTTPException(status_code=415, detail="Send Content-Type: application/json")
    _check_names(owner, repo)
    pr = _get_json(f"/repos/{owner}/{repo}/pulls/{number}")
    run = pr_reviews.start(
        _gh(),
        _llm_or_500(),
        pr["base"]["repo"]["owner"]["login"],
        pr["base"]["repo"]["name"],
        number,
        dry_run or dry_run_forced(),
    )
    return {"status": run["status"], "dry_run": run["dry_run"]}


@app.get("/api/repos/{owner}/{repo}/pulls/{number}/security-review")
def pr_review_status(owner: str, repo: str, number: int) -> dict | None:
    _check_names(owner, repo)
    return pr_reviews.latest(owner, repo, number)


@app.post("/api/webhooks/github", status_code=202)
async def github_webhook(request: Request) -> dict:
    """GitHub App webhook (forwarded by smee).

    pull_request: offer a security audit on the PR (a checkbox in the Sentinals comment);
        with SENTINALS_AUTO_REVIEW=1, review it right away instead.
    issue_comment / pull_request_review_comment: the checkbox being ticked, and chat
        messages to the bot.
    """
    secret = os.getenv("GITHUB_WEBHOOK_SECRET")
    if not secret:
        raise HTTPException(status_code=500, detail="GITHUB_WEBHOOK_SECRET is not set in .env")
    body = await request.body()
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(request.headers.get("x-hub-signature-256", ""), expected):
        raise HTTPException(status_code=401, detail="Bad webhook signature")

    event = request.headers.get("x-github-event", "")
    if event == "ping":
        return {"ok": True}
    if event != "pull_request" and event not in CHAT_EVENTS:
        return {"ignored": f"event {event}"}
    payload = json.loads(body)
    gh = _gh()
    if str((payload.get("installation") or {}).get("id")) != str(gh.installation_id):
        return {"ignored": "another installation"}
    if event in CHAT_EVENTS:
        return await run_in_threadpool(handle_chat_event, gh, event, payload)

    action = payload.get("action")
    pr = payload.get("pull_request") or {}
    if action not in REVIEW_ACTIONS:
        return {"ignored": f"action {action}"}
    if pr.get("draft") or pr.get("state") != "open":
        return {"ignored": "draft or closed pull request"}
    if not auto_review_enabled():
        return await run_in_threadpool(on_pull_request, gh, payload, dry_run_forced())
    try:
        llm = LLM()
    except LLMError as exc:
        return {"ignored": str(exc)}
    repo_info = payload["repository"]
    run = pr_reviews.start(
        gh, llm, repo_info["owner"]["login"], repo_info["name"], pr["number"], dry_run_forced()
    )
    return {"status": run["status"], "pull_request": pr["number"]}


def run() -> None:
    from demo_1.utils import get_project_root

    uvicorn.run(
        "demo_1.api:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
        reload_dirs=[str(get_project_root() / "src")],
    )
