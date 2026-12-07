"""Click-to-run security audits on pull requests (like CodeRabbit's checkboxes).

When a PR is opened, Sentinals posts one comment in its Conversation tab offering a
security audit. The "button" is a task-list checkbox in that comment:

    - [ ] <!-- sentinals:run-audit --> 🔒 Run security audit on this pull request

Ticking it edits the comment, GitHub sends an `issue_comment` webhook with action
`edited`, and `handle_checkbox_edit` starts the PR review. The same comment then shows
live progress and turns into the results, ending with an unticked "Re-run" box. When new
commits are pushed after a review, the comment says so and the box is unticked again;
nothing runs until someone ticks it.

Only people with write access to the repository can start a review this way.
"""

import logging
import os
import threading

from demo_1.github_app import GitHubApp
from demo_1.llm import LLM, LLMError
from demo_1.pr_review import (
    CTA_RE,
    STALE_MARKER,
    SUMMARY_MARKER,
    _md,
    cta_line,
    cta_ticked,
    find_summary_comment,
    pr_reviews,
    stale_line,
)

log = logging.getLogger("sentinals.trigger")

WRITE_PERMISSIONS = {"admin", "maintain", "write"}

_locks_guard = threading.Lock()
_locks: dict[str, threading.Lock] = {}


def auto_review_enabled() -> bool:
    """SENTINALS_AUTO_REVIEW=1 brings back the old behaviour: review every PR on open/push."""
    return os.getenv("SENTINALS_AUTO_REVIEW", "").lower() in {"1", "true", "yes"}


def _pr_lock(owner: str, repo: str, number: int) -> threading.Lock:
    key = f"{owner}/{repo}#{number}".lower()
    with _locks_guard:
        return _locks.setdefault(key, threading.Lock())


# --------------------------------------------------------------------------- #
# Comment bodies
# --------------------------------------------------------------------------- #


def welcome_body(slug: str) -> str:
    return "\n".join(
        [
            SUMMARY_MARKER,
            "## 🔒 Sentinals security review",
            "",
            "Sentinals can check the changes in this pull request for security issues: "
            "injection, broken auth, hardcoded secrets, unsafe configuration and more. "
            "Findings are posted as comments on the exact lines, with a suggested fix and a "
            "prompt for your AI coding agent.",
            "",
            cta_line("🔒 **Run security audit** on this pull request"),
            "",
            f"<sub>Tick the box to start (needs write access), or comment `@{slug} review`. "
            f"Ask me anything about the results with `@{slug} <question>`.</sub>",
        ]
    )


def starting_body(login: str) -> str:
    return "\n".join(
        [
            SUMMARY_MARKER,
            "## 🔒 Sentinals security review",
            "",
            f"⏳ **Starting the security audit**, requested by **{_md(login)}**…",
            "",
            "<sub>This comment updates while the review runs and turns into the results when it's done.</sub>",
        ]
    )


def reset_checkbox(body: str, label: str) -> str:
    """Untick the CTA (or add one if the comment has none)."""
    if CTA_RE.search(body):
        return CTA_RE.sub(lambda _: cta_line(label), body, count=1)
    return body.rstrip() + "\n\n" + cta_line(label)


def mark_stale(body: str, old_sha: str, new_sha: str) -> str:
    """Add (or replace) the 'new commits since the last audit' banner and untick the box."""
    lines = [l for l in body.splitlines() if STALE_MARKER not in l]
    # Drop a blank line left behind by a removed banner, so banners don't add up.
    for i, line in enumerate(lines):
        if line.startswith("## "):
            while i + 2 < len(lines) and lines[i + 1] == "" and lines[i + 2] == "":
                del lines[i + 1]
            lines[i + 1 : i + 1] = ["", stale_line(old_sha, new_sha)]
            break
    return reset_checkbox("\n".join(lines), "🔒 **Run security audit** on the latest push")


# --------------------------------------------------------------------------- #
# Webhooks
# --------------------------------------------------------------------------- #


def _patch(gh: GitHubApp, owner: str, repo: str, comment_id: int, body: str) -> None:
    resp = gh.request("PATCH", f"/repos/{owner}/{repo}/issues/comments/{comment_id}", json={"body": body})
    if resp.status_code >= 400:
        log.error("could not update the Sentinals comment (%s): %s", resp.status_code, resp.text[:200])


def on_pull_request(gh: GitHubApp, payload: dict, dry_run: bool) -> dict:
    """PR opened / reopened / ready for review / pushed to: offer the audit, don't run it."""
    action = payload.get("action")
    pr = payload["pull_request"]
    owner = payload["repository"]["owner"]["login"]
    repo = payload["repository"]["name"]
    number = pr["number"]
    head = pr["head"]["sha"]

    with _pr_lock(owner, repo, number):
        existing = find_summary_comment(gh, owner, repo, number)
        if existing is None:
            body = welcome_body(gh.app_slug())
            if dry_run:
                return {"status": "welcome (dry run)", "pull_request": number, "body": body}
            resp = gh.request("POST", f"/repos/{owner}/{repo}/issues/{number}/comments", json={"body": body})
            if resp.status_code >= 400:
                return {"error": f"could not post the welcome comment ({resp.status_code})"}
            return {"status": "welcome posted", "pull_request": number, "url": resp.json().get("html_url")}

        if action != "synchronize":
            return {"ignored": "Sentinals comment already on the PR", "pull_request": number}
        if pr_reviews.is_running(owner, repo, number):
            # The finished summary compares head SHAs and offers a new run itself.
            return {"ignored": "review running; its summary will mention the new commits"}
        record = pr_reviews.latest(owner, repo, number) or {}
        last = ((record.get("result") or {}).get("pr") or {}).get("head_sha")
        if not last or last == head:
            return {"ignored": "nothing audited yet, or already audited at this commit"}
        body = mark_stale(existing.get("body") or "", last, head)
        if dry_run:
            return {"status": "marked stale (dry run)", "pull_request": number, "body": body}
        _patch(gh, owner, repo, existing["id"], body)
        return {"status": "marked stale", "pull_request": number}


def _can_write(gh: GitHubApp, owner: str, repo: str, login: str) -> bool:
    resp = gh.get(f"/repos/{owner}/{repo}/collaborators/{login}/permission")
    if resp.status_code != 200:
        return False
    data = resp.json()
    return data.get("permission") in WRITE_PERMISSIONS or data.get("role_name") in WRITE_PERMISSIONS


def handle_checkbox_edit(gh: GitHubApp, payload: dict, dry_run: bool) -> dict:
    """Someone edited a PR comment: if they ticked the Sentinals box, start a review."""
    comment = payload.get("comment") or {}
    issue = payload.get("issue") or {}
    sender = payload.get("sender") or {}
    if "pull_request" not in issue:
        return {"ignored": "not a pull request"}
    slug = gh.app_slug()
    body = comment.get("body") or ""
    if (comment.get("user") or {}).get("login") != f"{slug}[bot]" or SUMMARY_MARKER not in body:
        return {"ignored": "not the Sentinals comment"}
    if sender.get("type") == "Bot":
        return {"ignored": "edited by a bot"}  # includes our own progress updates
    before = (((payload.get("changes") or {}).get("body") or {}).get("from")) or ""
    if not cta_ticked(body) or cta_ticked(before):
        return {"ignored": "run-audit box not newly ticked"}

    owner = payload["repository"]["owner"]["login"]
    repo = payload["repository"]["name"]
    number = issue["number"]
    login = sender.get("login", "")

    if not _can_write(gh, owner, repo, login):
        if not dry_run:
            _patch(gh, owner, repo, comment["id"], reset_checkbox(body, "🔒 **Run security audit** (needs write access)"))
        return {"ignored": f"{login} has no write access"}
    if pr_reviews.is_running(owner, repo, number):
        return {"ignored": "a review is already running"}

    try:
        llm = LLM()
    except LLMError as exc:
        if not dry_run:
            _patch(
                gh, owner, repo, comment["id"],
                f"{SUMMARY_MARKER}\n## 🔒 Sentinals security review\n\n"
                f"⚠️ **Could not start the review:** {_md(str(exc))}\n\n" + cta_line("🔁 **Try again**"),
            )
        return {"error": str(exc)}

    if not dry_run:
        _patch(gh, owner, repo, comment["id"], starting_body(login))
    run = pr_reviews.start(gh, llm, owner, repo, number, dry_run, requested_by=login)
    return {"status": run["status"], "pull_request": number, "requested_by": login, "dry_run": dry_run}
