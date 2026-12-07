"""Prompts you can paste into an AI coding agent to fix security findings.

Built from each finding's own fields (no extra model calls): one prompt per finding,
and one combined prompt for all of them, ordered by severity. Every prompt tells the
agent to check the finding against the current code first, because the code may have
changed since the review.
"""

import re

SEVERITY_ORDER = ["critical", "high", "medium", "low", "info"]

GUARDRAILS = (
    "Check the finding against the current code first; if it no longer applies, change nothing. "
    "Keep the existing behavior otherwise, don't weaken other security checks, and add or update a "
    "test that covers the fix if the project has tests."
)


def _fence(text: str) -> str:
    """A backtick fence longer than any run of backticks inside `text`."""
    longest = max((len(m) for m in re.findall(r"`+", text)), default=0)
    return "`" * max(3, longest + 1)


def _location(f: dict) -> str:
    loc = f"`{f['file']}`"
    if f.get("line_start"):
        end = f.get("line_end") or f["line_start"]
        loc += f" around line {f['line_start']}" if end == f["line_start"] else f" around lines {f['line_start']}-{end}"
    return loc


def _code(f: dict) -> str | None:
    evidence = f.get("evidence") or ""
    if not f.get("line_start") or not evidence.strip():
        return None
    fence = _fence(evidence)
    return f"{fence}\n{evidence}\n{fence}"


def finding_prompt(f: dict) -> str:
    """Prompt to fix one finding."""
    parts = [
        f"In {_location(f)}, fix this security issue: {f['title']} "
        f"({f['cwe']}, {f['owasp']}, {f['severity']} severity).",
        "",
        f"Problem: {f['explanation']}",
    ]
    code = _code(f)
    if code:
        parts += ["", "The code in question:", code]
    parts += ["", f"How to fix it: {f['fix']}", "", GUARDRAILS]
    for extra in f.get("also_at") or []:
        line = f" line {extra['line_start']}" if extra.get("line_start") else ""
        parts.append(f"The same issue also appears in `{extra['file']}`{line}; fix it there too.")
    return "\n".join(parts)


def combined_prompt(findings: list[dict], where: str) -> str | None:
    """One prompt to fix every finding, most severe first."""
    if not findings:
        return None
    ordered = sorted(findings, key=lambda f: SEVERITY_ORDER.index(f["severity"]))
    n = len(ordered)
    if n == 1:
        intro = (
            f"Fix the following security issue in {where}. Check it against the current code first "
            "and skip it if it no longer applies. Keep changes minimal and keep existing behavior, "
            "don't weaken other security checks, and add or update tests where the project has them. "
            "When you're done, say what you changed, or why you skipped it."
        )
    else:
        intro = (
            f"Fix the following {n} security issues in {where}, in this order. "
            "For each one, check it against the current code first and skip it if it no longer applies. "
            "Keep changes minimal and keep existing behavior, don't weaken other security checks, and add "
            "or update tests where the project has them. When you're done, list what you changed for each "
            "issue and which ones you skipped and why."
        )
    parts = [intro]
    for i, f in enumerate(ordered, 1):
        parts += [
            "",
            f"{i}. {f['title']} ({f['cwe']}, {f['severity']}) in {_location(f)}",
            f"   Problem: {f['explanation']}",
            f"   Fix: {f['fix']}",
        ]
        for extra in f.get("also_at") or []:
            line = f" line {extra['line_start']}" if extra.get("line_start") else ""
            parts.append(f"   Also at `{extra['file']}`{line}.")
    return "\n".join(parts)


def add_prompts(result: dict, where: str) -> dict:
    """Return a copy of a review/audit result with `agent_prompt` on each finding and
    `agent_prompt_all` on the result. Works on old saved results too."""
    findings = [{**f, "agent_prompt": finding_prompt(f)} for f in result.get("findings", [])]
    return {**result, "findings": findings, "agent_prompt_all": combined_prompt(result.get("findings", []), where)}


def details_block(summary: str, prompt: str) -> str:
    """A collapsible GitHub markdown block holding a copyable prompt."""
    safe = prompt.replace("<!--", "< !--")  # never let model text forge our hidden markers
    fence = _fence(safe)
    return f"<details>\n<summary>{summary}</summary>\n\n{fence}\n{safe}\n{fence}\n\n</details>"
