"""Chat with the Sentinals security reviewer inside a pull request (like CodeRabbit chat).

Mention the bot in the PR conversation (`@<app-slug> ...` or `@sentinals ...`), or reply
to one of its inline review comments. Commands:
    review   run a new security review of the PR
    ignore   (in a finding's thread) dismiss that finding; it is not raised again
    help     list the commands
Anything else is a question. It is answered with the latest security review of the PR,
the code around the finding being discussed, and the earlier messages in the thread.

Only people with write access (owner, member, collaborator) get answers, so nobody else
can spend your OpenAI credits. Comments from bots are ignored, so it never answers itself.
"""

import json
import logging
import re
import threading

from pydantic import BaseModel

from demo_1.github_app import GitHubApp
from demo_1.llm import LLM, LLMError
from demo_1.pr_review import (
    FP_MARKER,
    SUMMARY_MARKER,
    _file_at,
    _md,
    _paginate,
    _read_json,
    _record_path,
    _write_json,
    dismiss,
    dry_run_forced,
    load_dismissed,
    now_iso,
    post_review,
    pr_reviews,
)
from demo_1.pr_trigger import handle_checkbox_edit
from demo_1.security_audit import SYSTEM

log = logging.getLogger("sentinals.chat")

CHAT_EVENTS = {"issue_comment", "pull_request_review_comment"}
TRUSTED = {"OWNER", "MEMBER", "COLLABORATOR"}
CODE_WINDOW = 25
HISTORY = 10
CHAT_LOG_LIMIT = 200


class ChatAnswer(BaseModel):
    answer: str


def _mention(slug: str) -> re.Pattern:
    return re.compile(rf"(?<![\w.@])@(?:{re.escape(slug)}|sentinals)(?![\w-])", re.I)


def _command(text: str) -> str:
    words = [w.strip(".!?:,;") for w in text.strip().lower().split()]
    first = words[0] if words else ""
    if not words or first in {"help", "commands", "?"}:
        return "help"
    if first in {"review", "re-review", "rereview"} and len(words) <= 3:
        return "review"
    if first in {"ignore", "dismiss", "resolve"} and len(words) <= 6:
        return "ignore"
    if " ".join(words[:2]) == "false positive":
        return "ignore"
    return "question"


def handle_event(gh: GitHubApp, event: str, payload: dict) -> dict:
    """Decide quickly (inside the webhook request) whether to answer; answer in a thread."""
    if event == "issue_comment" and payload.get("action") == "edited":
        return handle_checkbox_edit(gh, payload, dry_run_forced())  # the "Run security audit" box
    if payload.get("action") != "created":
        return {"ignored": f"action {payload.get('action')}"}
    comment = payload["comment"]
    user = comment.get("user") or {}
    if user.get("type") == "Bot" or user.get("login", "").endswith("[bot]"):
        return {"ignored": "comment by a bot"}
    if comment.get("author_association") not in TRUSTED:
        return {"ignored": "author has no write access"}

    owner = payload["repository"]["owner"]["login"]
    repo = payload["repository"]["name"]
    slug = gh.app_slug()
    body = comment.get("body") or ""
    mentioned = bool(_mention(slug).search(body))

    root = None
    if event == "issue_comment":
        if "pull_request" not in payload.get("issue", {}):
            return {"ignored": "not a pull request"}
        if not mentioned:
            return {"ignored": "bot not mentioned"}
        number = payload["issue"]["number"]
    else:
        number = payload["pull_request"]["number"]
        root_id = comment.get("in_reply_to_id")
        if root_id:
            resp = gh.get(f"/repos/{owner}/{repo}/pulls/comments/{root_id}")
            root = resp.json() if resp.status_code == 200 else None
        else:
            root = comment  # a new inline comment that mentions the bot starts its own thread
        bot_thread = bool(root and (root.get("user") or {}).get("login") == f"{slug}[bot]")
        if not (mentioned or bot_thread):
            return {"ignored": "not a reply to Sentinals and bot not mentioned"}

    threading.Thread(
        target=respond, args=(gh, event, owner, repo, number, comment, root), daemon=True
    ).start()
    return {"status": "answering", "pull_request": number}


# --------------------------------------------------------------------------- #
# Building the answer
# --------------------------------------------------------------------------- #


def _numbered_window(text: str, start: int, end: int) -> str:
    lines = text.splitlines()
    lo = max(1, start - CODE_WINDOW)
    hi = min(len(lines), end + CODE_WINDOW)
    return "\n".join(f"{i:>5}| {lines[i - 1]}" for i in range(lo, hi + 1))


def _thread_history(gh: GitHubApp, owner: str, repo: str, number: int, comment: dict, root: dict | None) -> list[str]:
    if root is not None:
        items = [
            c
            for c in _paginate(gh, f"/repos/{owner}/{repo}/pulls/{number}/comments")
            if c["id"] == root["id"] or c.get("in_reply_to_id") == root["id"]
        ]
    else:
        items = [
            c
            for c in _paginate(gh, f"/repos/{owner}/{repo}/issues/{number}/comments")
            if SUMMARY_MARKER not in (c.get("body") or "")
        ]
    items = [c for c in items if c["id"] != comment["id"]]
    items.sort(key=lambda c: c["created_at"])
    out = []
    for c in items[-HISTORY:]:
        text = FP_MARKER.sub("", c.get("body") or "").strip()
        out.append(f"{c['user']['login']}: {text[:1500]}")
    return out


def _answer(
    gh: GitHubApp, llm, owner: str, repo: str, number: int, comment: dict, root: dict | None,
    question: str, record: dict, finding: dict | None,
) -> str:
    result = record["result"]
    pr = result["pr"]
    findings = [
        {
            "id": f["id"],
            "severity": f["severity"],
            "title": f["title"],
            "cwe": f["cwe"],
            "location": f"{f['file']}:{f['line_start']}" if f["line_start"] else f["file"],
            "explanation": f["explanation"][:400],
            "fix": f["fix"][:400],
        }
        for f in result["findings"][:40]
    ]
    parts = [
        f"PULL REQUEST #{number}: {pr['title']} (reviewed at {pr['head_sha'][:7]})",
        f"REVIEW SUMMARY: {result['summary']} Overall risk: {result['overall_risk']}.",
        "FINDINGS:\n" + json.dumps(findings, indent=1),
    ]
    # The code being discussed: the finding's lines, or the line the comment sits on.
    path = line_start = line_end = None
    if finding and finding.get("line_start"):
        path, line_start, line_end = finding["file"], finding["line_start"], finding["line_end"]
        parts.append("FINDING BEING DISCUSSED:\n" + json.dumps({k: finding[k] for k in (
            "id", "severity", "title", "cwe", "owasp", "file", "line_start", "line_end",
            "evidence", "explanation", "attack_scenario", "fix") if k in finding}, indent=1))
    elif root is not None and root.get("path") and (root.get("line") or root.get("original_line")):
        path = root["path"]
        line_start = line_end = root.get("line") or root.get("original_line")
        if root.get("diff_hunk"):
            parts.append(f"DIFF HUNK THE COMMENT IS ON ({path}):\n{root['diff_hunk'][-3000:]}")
    if path:
        text = _file_at(gh, owner, repo, path, pr["head_sha"])
        if text:
            parts.append(f"CODE AROUND {path}:{line_start} (at {pr['head_sha'][:7]}):\n"
                         + _numbered_window(text, line_start, line_end))
    history = _thread_history(gh, owner, repo, number, comment, root)
    if history:
        parts.append("EARLIER MESSAGES IN THIS THREAD:\n" + "\n---\n".join(history))

    prompt = (
        "You are Sentinals, a security reviewer bot replying in a GitHub pull request. "
        "Answer the question below about the security of this pull request, using the "
        "review findings and code provided. Be concise and concrete: cite file:line, and "
        "show fixed code in fenced code blocks when useful. If a finding looks wrong given "
        "the code, say so plainly. Explain how an issue could be abused in words only, never "
        "with working exploit code. If the question is not about security, say briefly that "
        "you only cover security. Write GitHub markdown, at most about 250 words.\n\n"
        "<repo_content>\n" + "\n\n".join(parts) + "\n</repo_content>\n\n"
        f"<question from=\"{comment['user']['login']}\">\n{question[:4000]}\n</question>"
    )
    return llm.parse(SYSTEM, prompt, ChatAnswer).answer


HELP = (
    "I'm the Sentinals security reviewer. Tick the **Run security audit** box in my summary "
    "comment to review this PR. Mention me in this conversation, or reply to one of "
    "my inline comments:\n\n"
    "- `review`: run a new security review of this PR\n"
    "- `ignore`: in the thread of one of my findings, dismiss it so it isn't raised again\n"
    "- `help`: show this list\n"
    "- anything else: ask about the security review, e.g. *why is this high?*, *show me the fix*, "
    "*is this exploitable if the input is validated upstream?*"
)


def respond(gh: GitHubApp, event: str, owner: str, repo: str, number: int, comment: dict, root: dict | None) -> None:
    slug = gh.app_slug()
    asker = comment["user"]["login"]
    question = _mention(slug).sub("", comment.get("body") or "").strip()
    command = _command(question)
    record = pr_reviews.latest(owner, repo, number) or {}
    result = record.get("result")
    root_fp = None
    if root is not None and (root.get("user") or {}).get("login") == f"{slug}[bot]":
        m = FP_MARKER.search(root.get("body") or "")
        root_fp = m.group(1) if m else None
    finding = next((f for f in (result or {}).get("findings", []) if f["fp"] == root_fp), None)
    dry_run = dry_run_forced()

    try:
        if command == "help":
            reply = HELP
        elif command == "review":
            run = pr_reviews.start(gh, LLM(), owner, repo, number, dry_run, requested_by=asker)
            reply = (
                "A review is already running; I'll review the latest push as soon as it finishes."
                if run.get("rerun")
                else "Starting a security review of the latest push. I'll update the summary comment when it's done."
            )
        elif command == "ignore":
            if not root_fp:
                reply = "To dismiss a finding, reply `ignore` in the thread of that finding's inline comment."
            else:
                title = finding["title"] if finding else "this finding"
                dismiss(owner, repo, number, root_fp, asker, title)
                reply = f"Dismissed **{_md(title)}**. I won't raise it again on this PR."
                if result and not dry_run:
                    post_review(gh, owner, repo, result, record, dry_run=False)  # refresh the summary
        elif not result:
            reply = (
                f"I haven't reviewed this PR yet. Mention me with `review` "
                f"(`@{slug} review`) and ask again once the summary comment appears."
            )
        else:
            reply = _md(_answer(gh, LLM(), owner, repo, number, comment, root, question, record, finding))
    except LLMError as exc:
        reply = f"I couldn't answer: {exc}"
    except Exception:  # never leave a question unanswered without saying so
        log.exception("chat reply failed")
        reply = "Sorry, something went wrong while I was answering. Please try again."

    body = f"@{asker} {reply}\n\n<sub>🔒 Sentinals security chat</sub>"
    if event == "issue_comment":
        first = question.splitlines()[0][:200] if question else ""
        if first and command == "question":
            body = f"> {_md(first)}\n\n{body}"
    posted_url = None
    if not dry_run:
        if root is not None:
            resp = gh.request(
                "POST", f"/repos/{owner}/{repo}/pulls/{number}/comments/{root['id']}/replies", json={"body": body}
            )
        else:
            resp = gh.request("POST", f"/repos/{owner}/{repo}/issues/{number}/comments", json={"body": body})
        if resp.status_code >= 400:
            log.error("could not post chat reply (%s): %s", resp.status_code, resp.text[:200])
        else:
            posted_url = resp.json().get("html_url")

    path = _record_path(owner, repo, number, ".chat")
    entries = _read_json(path, [])
    entries.append({
        "at": now_iso(),
        "user": asker,
        "event": event,
        "thread_root": root["id"] if root is not None else None,
        "finding_fp": root_fp,
        "command": command,
        "question": question,
        "reply": body,
        "dry_run": dry_run,
        "posted_url": posted_url,
        "dismissed_now": bool(command == "ignore" and root_fp and root_fp in load_dismissed(owner, repo, number)),
    })
    _write_json(path, entries[-CHAT_LOG_LIMIT:])
