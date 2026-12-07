"""Security-only review of a pull request, posted on GitHub like a code-review bot.

Started on request: ticking the "Run security audit" checkbox in the Sentinals comment
on the PR (see pr_trigger.py), mentioning `@sentinals review`, or by hand through the
API. With SENTINALS_AUTO_REVIEW=1 every PR is reviewed when opened or pushed to. For
each run:
  1. Read the PR's changed files and their diffs, and fetch each changed file at the
     PR head (nothing is cloned or executed). Sensitive files (.env, keys) are
     flagged without reading them.
  2. The LLM reviews the diffs (with the full new file for context) for security
     issues the change introduces or makes worse.
  3. Each finding's evidence quote is verified against the file at the PR head,
     then triaged (false positives dropped, duplicates merged, severity re-ranked).
  4. New findings on changed lines are posted as inline review comments; one
     summary comment on the PR is created and then updated on every push.
     Findings already posted (matched by a fingerprint) are not posted again.
"""

import base64
import hashlib
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import PurePosixPath
from urllib.parse import quote

from demo_1.fix_prompts import combined_prompt, details_block, finding_prompt
from demo_1.github_app import GitHubApp, GitHubAppError
from demo_1.security_audit import (
    BATCH_BYTES,
    MAX_FILE_BYTES,
    REVIEW_BUDGET_BYTES,
    SEVERITY_ORDER,
    SYSTEM,
    AuditError,
    LLMLike,
    Progress,
    RawFinding,
    _issues_by_file,
    ReviewResult,
    TriageResult,
    _local_findings,
    _score,
    apply_triage,
    evidence_lines,
    is_sensitive,
    mask_secrets,
    now_iso,
    plural,
    skip_reason,
    triage_prompt,
    verify_evidence,
)
from demo_1.utils import get_artifacts_dir

MAX_PR_FILES = 300
FULL_FILE_LIMIT = 25_000
SUMMARY_MARKER = "<!-- sentinals:security-summary -->"
FP_MARKER = re.compile(r"<!-- sentinals:fp=([0-9a-f]{12}) -->")
REVIEW_ACTIONS = {"opened", "reopened", "synchronize", "ready_for_review"}
SEV_ICON = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🔵", "info": "⚪"}

# The "button" in the Sentinals comment: a task-list checkbox. Ticking it edits the
# comment, GitHub sends an issue_comment "edited" webhook, and pr_trigger starts a review.
CTA_MARKER = "<!-- sentinals:run-audit -->"
CTA_RE = re.compile(r"^- \[([ xX])\] " + re.escape(CTA_MARKER) + r".*$", re.M)
STALE_MARKER = "<!-- sentinals:stale -->"


def cta_line(label: str) -> str:
    return f"- [ ] {CTA_MARKER} {label}"


def cta_ticked(body: str) -> bool:
    m = CTA_RE.search(body or "")
    return bool(m and m.group(1) in "xX")


def stale_line(old_sha: str, new_sha: str) -> str:
    return (
        f"{STALE_MARKER}⚠️ **New commits since the last audit** (`{old_sha[:7]}` → `{new_sha[:7]}`). "
        "Tick the box below to audit the latest push."
    )


def find_summary_comment(gh: GitHubApp, owner: str, repo: str, number: int) -> dict | None:
    """The Sentinals comment on the PR (welcome → progress → results), if posted."""
    bot = f"{gh.app_slug()}[bot]"
    found = None
    for c in _paginate(gh, f"/repos/{owner}/{repo}/issues/{number}/comments"):
        if c.get("user", {}).get("login") == bot and SUMMARY_MARKER in (c.get("body") or ""):
            found = c
    return found


def dry_run_forced() -> bool:
    """SENTINALS_REVIEW_DRY_RUN=1 builds reviews without posting them (for testing)."""
    return os.getenv("SENTINALS_REVIEW_DRY_RUN", "").lower() in {"1", "true", "yes"}


# --------------------------------------------------------------------------- #
# Reading the pull request
# --------------------------------------------------------------------------- #

_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def parse_patch(patch: str) -> tuple[str, set[int], set[int]]:
    """Render a unified diff with new-file line numbers.

    Returns (rendered text, added line numbers, commentable line numbers). GitHub
    accepts review comments on any new-file line shown in a hunk (added or context).
    """
    rendered: list[str] = []
    added: set[int] = set()
    commentable: set[int] = set()
    new = 0
    for line in patch.splitlines():
        m = _HUNK.match(line)
        if m:
            new = int(m.group(1))
            rendered.append(line)
        elif line.startswith("\\"):  # "\ No newline at end of file"
            continue
        elif line.startswith("+"):
            added.add(new)
            commentable.add(new)
            rendered.append(f"{new:>5} + {line[1:]}")
            new += 1
        elif line.startswith("-"):
            rendered.append(f"      - {line[1:]}")
        else:
            commentable.add(new)
            rendered.append(f"{new:>5}   {line[1:]}")
            new += 1
    return "\n".join(rendered), added, commentable


def _get_ok(gh: GitHubApp, path: str, params: dict | None = None):
    resp = gh.get(path, params)
    if resp.status_code == 404:
        raise AuditError("Pull request not found, or the app has no access.")
    if resp.status_code >= 400:
        raise AuditError(f"GitHub error {resp.status_code} for {path}")
    return resp.json()


def _list_files(gh: GitHubApp, owner: str, repo: str, number: int) -> list[dict]:
    files: list[dict] = []
    page = 1
    while len(files) < MAX_PR_FILES:
        batch = _get_ok(
            gh, f"/repos/{owner}/{repo}/pulls/{number}/files", {"per_page": 100, "page": page}
        )
        files += batch
        if len(batch) < 100:
            break
        page += 1
    return files[:MAX_PR_FILES]


def _file_at(gh: GitHubApp, owner: str, repo: str, path: str, ref: str) -> str | None:
    resp = gh.get(f"/repos/{owner}/{repo}/contents/{quote(path)}", {"ref": ref})
    if resp.status_code != 200:
        return None
    data = resp.json()
    if not isinstance(data, dict) or data.get("encoding") != "base64":
        return None
    raw = base64.b64decode(data["content"])
    if b"\0" in raw[:8000]:
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _paginate(gh: GitHubApp, path: str, pages: int = 5) -> list[dict]:
    items: list[dict] = []
    for page in range(1, pages + 1):
        resp = gh.get(path, {"per_page": 100, "page": page})
        if resp.status_code != 200:
            break
        batch = resp.json()
        items += batch
        if len(batch) < 100:
            break
    return items


# --------------------------------------------------------------------------- #
# Prompt
# --------------------------------------------------------------------------- #


def _file_block(path: str, info: dict, full_text: str | None) -> str:
    parts = [
        f"=== FILE: {path} ===",
        f"status: {info['status']} (+{info['additions']} -{info['deletions']})",
        "--- CHANGES (new-file line numbers; '+' added, '-' removed) ---",
        info["rendered"],
    ]
    if full_text is not None:
        lines = full_text.splitlines()
        width = len(str(len(lines))) or 1
        parts.append("--- FULL FILE AT PR HEAD ---")
        parts.append("\n".join(f"{i:>{width}}| {l}" for i, l in enumerate(lines, 1)))
    return "\n".join(parts)


def _review_prompt(repo: str, pr: dict, blocks: list[str]) -> str:
    body = (pr.get("body") or "")[:3000]
    return (
        f"Repository: {repo}\nPull request #{pr['number']}: {pr['title']}\n"
        f"Merging {pr['head']['ref']} into {pr['base']['ref']}\n\n"
        "Review the changes in this pull request for SECURITY issues only: injection (SQL, "
        "command, code, template, path traversal), broken authentication or authorization, "
        "hardcoded secrets, insecure crypto or randomness, unsafe deserialization, SSRF, XSS, "
        "CSRF, insecure configuration (debug mode, permissive CORS, disabled TLS checks), "
        "sensitive data in logs or responses, missing validation that enables a real attack, "
        "vulnerable or risky dependency changes, and dangerous CI/CD or container changes.\n"
        "Rules:\n"
        "- Report issues the change introduces or makes worse: code on '+' lines, or a "
        "protection removed on '-' lines (then quote the nearest remaining line of the new "
        "file). Ignore pre-existing issues the change does not touch.\n"
        "- No style, performance or general code-quality comments.\n"
        "- evidence_quote: copy 1 to 5 consecutive lines EXACTLY from the NEW version of the "
        "file, without line numbers or the '+' marker.\n"
        "- line_start / line_end: new-file line numbers of that quote.\n"
        "- cwe like 'CWE-89'; owasp like 'A03:2021-Injection' (OWASP Top 10 2021).\n"
        "- attack_scenario: how an attacker would abuse it, in plain words. fix: the concrete "
        "change to make in this PR.\n"
        "- Return an empty list if the change has no real security issue.\n\n"
        f"<repo_content>\nPR DESCRIPTION:\n{body}\n\n" + "\n\n".join(blocks) + "\n</repo_content>"
    )


# --------------------------------------------------------------------------- #
# The review
# --------------------------------------------------------------------------- #

_DIFF_PREFIX = re.compile(r"^\s*\d+ [+ ] ", re.M)


def _fingerprint(*parts: str) -> str:
    return hashlib.sha1("|".join(" ".join(p.split()) for p in parts).encode()).hexdigest()[:12]


def review_pull_request(gh: GitHubApp, llm: LLMLike, owner: str, repo: str, number: int, progress: Progress) -> dict:
    progress.phase("download", "Reading the pull request", f"Reading pull request #{number}")
    pr = _get_ok(gh, f"/repos/{owner}/{repo}/pulls/{number}")
    head_sha = pr["head"]["sha"]
    full_name = pr["base"]["repo"]["full_name"]
    progress.run["head_sha"] = head_sha
    changed = _list_files(gh, owner, repo, number)
    progress.log(f"{len(changed)} changed files at {head_sha[:7]}")

    skipped: list[dict] = []
    sensitive: list[str] = []
    candidates: dict[str, dict] = {}
    for f in changed:
        path, status = f["filename"], f["status"]
        if status == "removed":
            skipped.append({"path": path, "reason": "deleted in this PR"})
            continue
        if is_sensitive(path):
            sensitive.append(path)
            skipped.append({"path": path, "reason": "sensitive file (not sent to the model)"})
            continue
        reason = skip_reason(path, 0)
        if reason:
            skipped.append({"path": path, "reason": reason})
            continue
        if not f.get("patch"):
            skipped.append({"path": path, "reason": "no text diff (binary, renamed only or too large)"})
            continue
        rendered, added, commentable = parse_patch(f["patch"])
        candidates[path] = {
            "status": status,
            "additions": f["additions"],
            "deletions": f["deletions"],
            "rendered": rendered,
            "added": added,
            "commentable": commentable,
        }

    progress.phase("select", "Fetching changed files", f"Fetching {len(candidates)} changed files at the PR head")
    with ThreadPoolExecutor(max_workers=8) as pool:
        texts = dict(
            zip(candidates, pool.map(lambda p: _file_at(gh, owner, repo, p, head_sha), candidates))
        )
    files: dict[str, str] = {}
    for path in list(candidates):
        text = texts[path]
        if text is None:
            skipped.append({"path": path, "reason": "could not read the file at the PR head"})
            del candidates[path]
        else:
            files[path] = text

    # Highest-value files first; diffs always, full files while the budget allows.
    order = sorted(
        candidates,
        key=lambda p: (-(_score(p, files[p]) + min(20, candidates[p]["additions"] // 5)), p),
    )
    blocks: dict[str, str] = {}
    used = 0
    for path in order:
        info = candidates[path]
        size_full = len(files[path])
        with_full = size_full <= min(FULL_FILE_LIMIT, MAX_FILE_BYTES)
        block = _file_block(path, info, files[path] if with_full else None)
        if used + len(block) > REVIEW_BUDGET_BYTES:
            block = _file_block(path, info, None)  # try the diff alone
        if used + len(block) > REVIEW_BUDGET_BYTES:
            skipped.append({"path": path, "reason": "over the review budget"})
            continue
        blocks[path] = block
        used += len(block)
    reviewed = list(blocks)
    progress.set_files(reviewed)
    progress.log(f"Reviewing {len(reviewed)} of {len(changed)} changed files; skipped {len(skipped)}")
    if sensitive:
        progress.log("Flagged sensitive files without reading them: " + ", ".join(sensitive[:5]))

    raw: list[RawFinding] = []
    batches: list[list[str]] = []
    current: list[str] = []
    size = 0
    for path in reviewed:
        if current and size + len(blocks[path]) > BATCH_BYTES:
            batches.append(current)
            current, size = [], 0
        current.append(path)
        size += len(blocks[path])
    if current:
        batches.append(current)
    progress.phase("review", "Reviewing changes", f"Reviewing the changes in {plural(len(batches), 'batch', 'batches')}")
    for i, batch in enumerate(batches, 1):
        progress.scanning(batch, i, len(batches), verb="Reviewing changed")
        prompt = _review_prompt(full_name, pr, [blocks[p] for p in batch])
        found = llm.parse(SYSTEM, prompt, ReviewResult).findings
        raw += found
        progress.scanned(batch, _issues_by_file(found))

    progress.phase("verify", "Verifying evidence", f"Checking {len(raw)} quotes against the code")
    verified: list[dict] = []
    unverified = 0
    for f in raw:
        if f.file not in blocks:
            unverified += 1
            continue
        f = f.model_copy(update={"evidence_quote": _DIFF_PREFIX.sub("", f.evidence_quote)})
        lines = verify_evidence(f, files)
        if lines is None:
            unverified += 1
            continue
        start, end = lines
        info = candidates[f.file]
        touched = set(range(start, end + 1))
        on_added = touched & info["added"]
        if on_added or end in info["commentable"]:
            line = end if end in info["commentable"] else max(on_added)
            first = start if start < line and set(range(start, line + 1)) <= info["commentable"] else None
            placement = {"placement": "inline", "comment_line": line, "comment_start_line": first}
        else:
            placement = {"placement": "summary", "comment_line": None, "comment_start_line": None}
        evidence = evidence_lines(files[f.file], start, end)
        verified.append(
            {
                **f.model_dump(exclude={"evidence_quote", "line_start", "line_end"}),
                "line_start": start,
                "line_end": end,
                "evidence": mask_secrets(evidence),
                "source": "llm",
                "fp": _fingerprint(f.file, f.cwe, evidence),
                **placement,
            }
        )
    for f in _local_findings(sensitive):
        verified.append(
            {
                **f,
                "fp": _fingerprint(f["file"], f["cwe"], f["title"]),
                "placement": "file",
                "comment_line": None,
                "comment_start_line": None,
            }
        )
    for i, f in enumerate(verified, 1):
        f["id"] = f"F{i}"

    triaged_out = duplicates = 0
    chains: list[dict] = []
    if verified:
        progress.phase("triage", "Triaging findings", f"Ranking {len(verified)} findings")
        context = (
            f"Pull request #{number}: {pr['title']}\n"
            f"Changed files: {json.dumps([c['filename'] for c in changed][:100])}\n"
            "Rank by what this change exposes once merged."
        )
        triage = llm.parse(SYSTEM, triage_prompt(full_name, context, verified), TriageResult)
        findings, chains, triaged_out, duplicates = apply_triage(verified, triage)
        overall_risk, summary = triage.overall_risk, triage.summary
    else:
        findings = []
        overall_risk, summary = "info", "No security issues found in the changed code."

    findings.sort(key=lambda f: (SEVERITY_ORDER.index(f["severity"]), f["file"], f["line_start"] or 0))
    return {
        "pr": {
            "number": number,
            "title": pr["title"],
            "html_url": pr["html_url"],
            "repo_html_url": pr["base"]["repo"]["html_url"],
            "head_sha": head_sha,
            "head": pr["head"]["ref"],
            "base": pr["base"]["ref"],
        },
        "summary": summary,
        "overall_risk": overall_risk,
        "counts": {s: sum(1 for f in findings if f["severity"] == s) for s in SEVERITY_ORDER},
        "findings": findings,
        "attack_chains": chains,
        "dropped": {"unverified": unverified, "triaged_out": triaged_out, "duplicates": duplicates},
        "coverage": {
            "files_changed": len(changed),
            "files_reviewed": reviewed,
            "files_skipped": skipped,
        },
    }


# --------------------------------------------------------------------------- #
# Rendering and posting on GitHub
# --------------------------------------------------------------------------- #

_MENTION = re.compile(r"@(?=[A-Za-z0-9])")


def _md(text: str) -> str:
    """Model text is derived from untrusted code: don't let it ping people or forge markers."""
    return _MENTION.sub("@​", text.replace("<!--", "&lt;!--"))


def _link(result: dict, f: dict) -> str:
    pr = result["pr"]
    loc = f["file"]
    anchor = ""
    if f["line_start"]:
        loc += f":{f['line_start']}" + (f"-{f['line_end']}" if f["line_end"] != f["line_start"] else "")
        anchor = f"#L{f['line_start']}" + (f"-L{f['line_end']}" if f["line_end"] != f["line_start"] else "")
    url = f"{pr['repo_html_url']}/blob/{pr['head_sha']}/{quote(f['file'])}{anchor}"
    return f"[`{loc}`]({url})"


def comment_body(f: dict) -> str:
    sev = f["severity"]
    lines = [
        f"{SEV_ICON[sev]} **{sev.capitalize()} · {_md(f['title'])}**",
        f"`{_md(f['cwe'])}` · `{_md(f['owasp'])}` · {f['confidence']} confidence",
        "",
        _md(f["explanation"]),
        "",
        f"**How it could be exploited:** {_md(f['attack_scenario'])}",
        "",
        f"**Suggested fix:** {_md(f['fix'])}",
        "",
        details_block("🤖 Prompt for AI agents", finding_prompt(f)),
        "",
        "<sub>🔒 Sentinals security review</sub>",
        f"<!-- sentinals:fp={f['fp']} -->",
    ]
    return "\n".join(lines)


def summary_body(
    result: dict, run: dict, new_count: int, dismissed: int = 0, current_sha: str | None = None
) -> str:
    pr = result["pr"]
    sha7 = pr["head_sha"][:7]
    findings = result["findings"]
    in_pr = [f for f in findings if f["placement"] != "summary"]
    outside = [f for f in findings if f["placement"] == "summary"]
    cov = result["coverage"]
    risk = result["overall_risk"]
    out = [
        SUMMARY_MARKER,
        "## 🔒 Sentinals security review",
        "",
    ]
    # Commits pushed while the review ran: say so, and offer a new run.
    if current_sha and current_sha != pr["head_sha"]:
        out += [stale_line(pr["head_sha"], current_sha), ""]
    out += [
        f"**Overall risk:** {SEV_ICON[risk]} {risk.capitalize()} · "
        f"**{len(in_pr)} finding{'s' if len(in_pr) != 1 else ''}** in the changed code · "
        f"reviewed {len(cov['files_reviewed'])} of {cov['files_changed']} changed files at `{sha7}`"
        + (f" · {new_count} new inline comment{'s' if new_count != 1 else ''}" if new_count else ""),
        "",
        _md(result["summary"]),
        "",
    ]

    def table(items: list[dict]) -> list[str]:
        rows = ["| | Severity | Finding | Location |", "|---|---|---|---|"]
        for f in items:
            title = _md(f["title"]).replace("|", "\\|")
            rows.append(
                f"| {f['id']} | {SEV_ICON[f['severity']]} {f['severity'].capitalize()} | {title} `{_md(f['cwe'])}` | {_link(result, f)} |"
            )
        return rows

    if in_pr:
        out += table(in_pr)
        where = f"pull request #{pr['number']} ({pr['head']} → {pr['base']})"
        out += ["", details_block(
            "🤖 Prompt for AI agents: fix the issue in this PR" if len(in_pr) == 1
            else f"🤖 Prompt for AI agents: fix all {len(in_pr)} issues in this PR",
            combined_prompt(in_pr, where),
        )]
    else:
        out.append("✅ No security issues found in the changed code.")

    if result["attack_chains"]:
        out += ["", "### Attack chains"]
        for c in result["attack_chains"]:
            out.append(f"- **{_md(c['title'])}** ({' → '.join(c['finding_ids'])}): {_md(c['impact'])}")

    if outside:
        out += ["", f"<details><summary>Also noticed in changed files, outside the changed lines ({len(outside)})</summary>", ""]
        out += table(outside)
        out += ["", details_block(
            "🤖 Prompt for AI agents: fix these too",
            combined_prompt(outside, f"the files changed by pull request #{pr['number']}"),
        )]
        out += ["", "</details>"]

    skipped = cov["files_skipped"]
    usage = run.get("usage") or {}
    out += [
        "",
        "<details><summary>Review details</summary>",
        "",
        f"- Model: `{run.get('model')}` · {usage.get('calls', 0)} calls · "
        f"{usage.get('prompt_tokens', 0) + usage.get('completion_tokens', 0):,} tokens",
        f"- Dropped: {result['dropped']['unverified']} unverified, "
        f"{result['dropped']['triaged_out']} false positives, {result['dropped']['duplicates']} duplicates",
        "- Reviewed: " + (", ".join(f"`{p}`" for p in cov["files_reviewed"]) or "none"),
    ]
    if dismissed:
        out.append(f"- Dismissed by reviewers: {dismissed}")
    if skipped:
        out.append("- Skipped: " + ", ".join(f"`{s['path']}` ({s['reason']})" for s in skipped[:40]))
    stale = bool(current_sha and current_sha != pr["head_sha"])
    out += [
        "",
        "</details>",
        "",
        cta_line(
            "🔒 **Run security audit** on the latest push" if stale else "🔁 **Re-run security audit**"
        ),
        "",
        f"<sub>AI-generated; every finding is checked against the code at `{sha7}`. "
        "Tick the box to review again after new pushes. Security issues only.</sub>",
    ]
    return "\n".join(out)


def post_review(gh: GitHubApp, owner: str, repo: str, result: dict, run: dict, dry_run: bool) -> dict:
    number = result["pr"]["number"]
    bot = f"{gh.app_slug()}[bot]"

    posted_fps: set[str] = set()
    for c in _paginate(gh, f"/repos/{owner}/{repo}/pulls/{number}/comments"):
        if c.get("user", {}).get("login") == bot:
            posted_fps.update(FP_MARKER.findall(c.get("body") or ""))

    # Findings a reviewer dismissed in chat are neither posted again nor listed.
    dismissed = load_dismissed(owner, repo, number)
    hidden = sum(1 for f in result["findings"] if f["fp"] in dismissed)
    result = {**result, "findings": [f for f in result["findings"] if f["fp"] not in dismissed]}

    new = [f for f in result["findings"] if f["placement"] != "summary" and f["fp"] not in posted_fps]
    head_sha = result["pr"]["head_sha"]
    comments = []
    file_comments = []  # file-level comments need their own API call
    for f in new:
        if f["placement"] == "file":
            file_comments.append(
                {"commit_id": head_sha, "path": f["file"], "body": comment_body(f), "subject_type": "file"}
            )
            continue
        c = {"path": f["file"], "body": comment_body(f), "line": f["comment_line"], "side": "RIGHT"}
        if f["comment_start_line"]:
            c["start_line"] = f["comment_start_line"]
            c["start_side"] = "RIGHT"
        comments.append(c)

    total_new = len(comments) + len(file_comments)
    review = None
    if total_new:
        review = {
            "commit_id": head_sha,
            "event": "COMMENT",
            "body": f"🔒 Sentinals found {total_new} new security issue"
            f"{'s' if total_new != 1 else ''} in this push. The summary comment lists everything.",
            "comments": comments,
        }

    current = gh.get(f"/repos/{owner}/{repo}/pulls/{number}")
    current_sha = current.json()["head"]["sha"] if current.status_code == 200 else None
    summary = summary_body(result, run, total_new, hidden, current_sha)
    existing = find_summary_comment(gh, owner, repo, number)
    out = {
        "dry_run": dry_run,
        "already_posted": len(posted_fps),
        "review": review,
        "file_comments": file_comments,
        "summary": summary,
        "summary_comment_id": existing["id"] if existing else None,
    }
    if dry_run:
        return out

    if review:
        resp = gh.request("POST", f"/repos/{owner}/{repo}/pulls/{number}/reviews", json=review)
        if resp.status_code == 422:
            # A line GitHub won't accept (e.g. the diff moved): post the comments as text instead.
            fallback = {
                "commit_id": review["commit_id"],
                "event": "COMMENT",
                "body": review["body"]
                + "\n\n"
                + "\n\n---\n\n".join(f"{_link(result, f)}\n\n{comment_body(f)}" for f in new),
            }
            resp = gh.request("POST", f"/repos/{owner}/{repo}/pulls/{number}/reviews", json=fallback)
            out["fallback"] = True
        if resp.status_code >= 400:
            raise AuditError(f"Could not post the review ({resp.status_code}): {resp.text[:200]}")
        out["review_url"] = resp.json().get("html_url")

    for c in file_comments:
        resp = gh.request("POST", f"/repos/{owner}/{repo}/pulls/{number}/comments", json=c)
        if resp.status_code >= 400:
            raise AuditError(f"Could not post a file comment ({resp.status_code}): {resp.text[:200]}")

    if existing:
        resp = gh.request("PATCH", f"/repos/{owner}/{repo}/issues/comments/{existing['id']}", json={"body": summary})
    else:
        resp = gh.request("POST", f"/repos/{owner}/{repo}/issues/{number}/comments", json={"body": summary})
    if resp.status_code >= 400:
        raise AuditError(f"Could not post the summary comment ({resp.status_code}): {resp.text[:200]}")
    out["summary_url"] = resp.json().get("html_url")
    out["summary"] = None  # posted; no need to keep a copy
    return out


# --------------------------------------------------------------------------- #
# Runs: one per PR at a time; a push during a run queues one more run
# --------------------------------------------------------------------------- #


def _record_path(owner: str, repo: str, number: int, suffix: str = ""):
    folder = get_artifacts_dir() / "pr_reviews" / f"{owner.lower()}__{repo.lower()}"
    return folder / f"pr-{number}{suffix}.json"


def _read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def _write_json(path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    tmp.replace(path)


def load_dismissed(owner: str, repo: str, number: int) -> dict[str, dict]:
    """Fingerprint -> who dismissed it and when."""
    return _read_json(_record_path(owner, repo, number, ".dismissed"), {})


def dismiss(owner: str, repo: str, number: int, fp: str, by: str, title: str) -> None:
    dismissed = load_dismissed(owner, repo, number)
    dismissed[fp] = {"by": by, "at": now_iso(), "title": title}
    _write_json(_record_path(owner, repo, number, ".dismissed"), dismissed)


PHASE_LABELS = {
    "download": "Read the PR",
    "select": "Fetch changed files",
    "threat_model": "Threat model",
    "review": "Review changes",
    "verify": "Verify evidence",
    "triage": "Triage",
}
FILE_STATE = {"done": "✅", "scanning": "🔍", "queued": "⏳"}


def progress_body(run: dict) -> str:
    """The summary comment while a review is running."""
    live = run.get("live") or {}
    sha = (run.get("head_sha") or "")[:7]
    phases = [p for p in live.get("phases", []) if p != "threat_model"]  # PR reviews skip it
    current = live.get("phase")
    idx = phases.index(current) if current in phases else 0
    files = live.get("files", [])
    done = sum(1 for f in files if f["state"] == "done")
    rail = " → ".join(
        f"**{PHASE_LABELS[p]}**" if p == current else (f"~~{PHASE_LABELS[p]}~~" if i < idx else PHASE_LABELS[p])
        for i, p in enumerate(phases)
    )
    out = [
        SUMMARY_MARKER,
        "## 🔒 Sentinals security review",
        "",
        f"⏳ **Review in progress**{f' for `{sha}`' if sha else ''}"
        + (f", requested by **{_md(run['requested_by'])}**" if run.get("requested_by") else "")
        + f": {_md(run.get('step') or '')}…",
        "",
        rail,
        "",
    ]
    if files:
        out.append(
            f"{done} of {len(files)} files reviewed"
            + (f" · {live.get('potential_issues', 0)} possible issues to verify so far" if live.get("potential_issues") else "")
        )
        out += ["", "| | File | Status |", "|---|---|---|"]
        for f in files[:30]:
            status = {
                "done": f"{f['issues']} possible issue{'s' if f['issues'] != 1 else ''}" if f["issues"] else "nothing found",
                "scanning": "**reviewing now**",
                "queued": "queued",
            }[f["state"]]
            out.append(f"| {FILE_STATE[f['state']]} | `{f['path']}` | {status} |")
        if len(files) > 30:
            out.append(f"| | and {len(files) - 30} more | |")
    log = live.get("log", [])[-8:]
    if log:
        out += ["", "<details><summary>Activity</summary>", ""]
        out += [f"- `{e['at'][11:19]}` {_md(e['text'])}" for e in log]
        out += ["", "</details>"]
    out += ["", "<sub>This comment updates while the review runs and turns into the results when it's done.</sub>"]
    return "\n".join(out)


class LiveComment:
    """Keeps the PR's summary comment showing live progress (throttled).

    In a dry run nothing is posted; the latest body is kept on the run for inspection.
    """

    MIN_INTERVAL = 4.0

    def __init__(self, gh: GitHubApp, run: dict) -> None:
        self.gh = gh
        self.run = run
        self.comment_id: int | None = None
        self.looked_up = False
        self.last_sent = 0.0
        self.last_phase = None

    def _base(self) -> str:
        return f"/repos/{self.run['owner']}/{self.run['repo']}/issues"

    def _send(self, body: str) -> None:
        if self.run["dry_run"]:
            self.run["progress_comment"] = body
            return
        if not self.looked_up:
            self.looked_up = True
            found = find_summary_comment(self.gh, self.run["owner"], self.run["repo"], self.run["number"])
            self.comment_id = found["id"] if found else None
        if self.comment_id:
            self.gh.request("PATCH", f"{self._base()}/comments/{self.comment_id}", json={"body": body})
        else:
            resp = self.gh.request("POST", f"{self._base()}/{self.run['number']}/comments", json={"body": body})
            if resp.status_code < 400:
                self.comment_id = resp.json()["id"]

    def update(self, run: dict) -> None:
        phase = (run.get("live") or {}).get("phase")
        now = time.monotonic()
        if phase == self.last_phase and now - self.last_sent < self.MIN_INTERVAL:
            return
        self.last_phase, self.last_sent = phase, now
        self._send(progress_body(run))

    def failed(self) -> None:
        try:
            self._send(
                f"{SUMMARY_MARKER}\n## 🔒 Sentinals security review\n\n"
                f"⚠️ **The review failed:** {_md(self.run.get('error') or 'unknown error')}\n\n"
                + cta_line("🔁 **Try again**")
                + f"\n\n<sub>Or mention `@{self.gh.app_slug()} review`.</sub>"
            )
        except Exception:
            pass


class PRReviewManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._active: dict[str, dict] = {}

    @staticmethod
    def _key(owner: str, repo: str, number: int) -> str:
        return f"{owner}/{repo}#{number}".lower()

    def _save(self, run: dict) -> None:
        path = _record_path(run["owner"], run["repo"], run["number"])
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(run, indent=1), encoding="utf-8")
        tmp.replace(path)

    def is_running(self, owner: str, repo: str, number: int) -> bool:
        with self._lock:
            return self._key(owner, repo, number) in self._active

    def start(
        self, gh: GitHubApp, llm: LLMLike, owner: str, repo: str, number: int, dry_run: bool,
        requested_by: str | None = None,
    ) -> dict:
        key = self._key(owner, repo, number)
        with self._lock:
            active = self._active.get(key)
            if active:
                active["rerun"] = True  # a newer push arrived: review again when this run ends
                return active
            run = {
                "owner": owner,
                "repo": repo,
                "number": number,
                "status": "running",
                "step": "Queued",
                "rerun": False,
                "requested_by": requested_by,
                "dry_run": dry_run,
                "model": llm.model,
                "started_at": now_iso(),
                "finished_at": None,
                "error": None,
                "usage": llm.usage,
                "result": None,
                "posted": None,
            }
            self._active[key] = run
        threading.Thread(target=self._work, args=(gh, llm, run, key), daemon=True).start()
        return run

    def _work(self, gh: GitHubApp, llm: LLMLike, run: dict, key: str) -> None:
        while True:
            live = LiveComment(gh, run)
            progress = Progress(run, on_change=live.update)
            try:
                result = review_pull_request(gh, llm, run["owner"], run["repo"], run["number"], progress)
                run["step"] = "Posting on GitHub" if not run["dry_run"] else "Building the review"
                run["posted"] = post_review(gh, run["owner"], run["repo"], result, run, run["dry_run"])
                run["result"] = result
                run["status"] = "done"
                run["error"] = None
                run["step"] = "Done"
            except Exception as exc:
                run["status"] = "failed"
                run["error"] = str(exc) if isinstance(exc, (AuditError, GitHubAppError)) else f"{type(exc).__name__}: {exc}"
                live.failed()
            run["finished_at"] = now_iso()
            run["usage"] = dict(llm.usage)
            self._save(run)
            with self._lock:
                if run.get("rerun"):
                    run.update(rerun=False, status="running", step="Queued (new push)", started_at=now_iso(), finished_at=None)
                    continue
                self._active.pop(key, None)
                return

    def latest(self, owner: str, repo: str, number: int) -> dict | None:
        with self._lock:
            active = self._active.get(self._key(owner, repo, number))
            if active:
                return dict(active)
        path = _record_path(owner, repo, number)
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None


pr_reviews = PRReviewManager()
