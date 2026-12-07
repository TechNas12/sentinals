# 🔒 Sentinals

**An AI security auditor that lives in GitHub.** Sentinals is a GitHub App with a web dashboard. It builds a STRIDE threat model of your repositories, reviews the code for vulnerabilities, checks every finding against the real source, and reviews pull requests for security issues right in the PR conversation, with a ready-to-paste fix prompt for your AI coding agent.

![Sentinals dashboard: a repository with its stats, language breakdown and commit graph](docs/images/repo-overview.png)

---

## Contents

- [Features](#features)
  - [Repository dashboard](#1-repository-dashboard)
  - [AI security audit](#2-ai-security-audit-of-a-whole-repository)
  - [Live audit progress](#3-live-audit-progress)
  - [Fix prompts for AI agents](#4-fix-prompts-for-ai-coding-agents)
  - [Pull request security review](#5-pull-request-security-review-click-to-run)
  - [Chat with the reviewer](#6-chat-with-the-reviewer-in-the-pr)
  - [Terminal CLI](#7-terminal-cli)
- [How it works](#how-it-works)
- [Tech stack](#tech-stack)
- [Project structure](#project-structure)
- [Getting started](#getting-started)
- [Configuration](#configuration)
- [API reference](#api-reference)
- [Security design](#security-design)
- [Data and storage](#data-and-storage)
- [Limits](#limits)
- [Troubleshooting](#troubleshooting)

---

## Features

### 1. Repository dashboard

A Next.js dashboard for every repository the GitHub App is installed on.

- **Sidebar** with all accessible repos, a filter box and a `private` tag on private repos. The current repo stays highlighted on its sub-pages.
- **Repo header** with visibility, description, a link to GitHub and a **Security audit** button.
- **Stat cards:** main language, default branch, open pull requests and last push.
- **Language bar** in GitHub linguist colours, with byte percentages. Languages under 0.5% are grouped as "Other".
- **Open pull requests** with author, head → base branches, draft tag and last update.
- **Commit graph** of every branch, de-duplicated and ordered newest first like `git log --graph --date-order`, drawn as lanes with branch labels, merge commits, authors, short SHAs and dates. It streams in behind a skeleton while it loads.

![Commit graph across 7 branches](docs/images/commit-graph.png)

### 2. AI security audit of a whole repository

One click on **Run audit** audits the default branch.

![Security audit report: overall risk, severity counts and the first finding](docs/images/security-report.png)

**The pipeline:**

1. **Download:** the default-branch snapshot (`.tar.gz`, up to 100 MB) is read **in memory**. Nothing is extracted to disk and nothing is executed.
2. **Pick files:** the most security-relevant source files are picked within a 150 KB budget (at most 60 files, 60 KB per file). Routes, auth, config, manifests and files with risky patterns rank first; vendored code, lock files, binaries and build output are skipped. **Sensitive files** (`.env`, private keys, keystores, credential stores) are flagged locally and **never sent to the model**.
3. **Threat model (pass A):** the LLM builds a STRIDE threat model: assets, trust boundaries, entry points, and threats with likelihood, impact and mitigation.
4. **Code review (pass B):** the selected files are reviewed in batches of about 40 KB. Each finding must quote the code it points at.
5. **Verify:** every evidence quote is matched against the real file. Findings whose quote can't be found are **dropped**, and line numbers are corrected from the real match. Secrets inside evidence are **masked**.
6. **Triage (pass C):** the LLM merges duplicates, re-ranks severity, removes false positives and writes **attack chains** that link findings together.

**The report shows:**

- the overall risk, a summary, and counts per severity (critical, high, medium, low, info);
- each finding with its severity, CWE, OWASP category, confidence, a link to the exact lines on GitHub, the quoted code, why it matters, the attack scenario, the fix and the triage note;
- attack chains, the full STRIDE threat model, and coverage: files reviewed and skipped (with reasons), commit, model, number of model calls, tokens used, and how many findings were dropped as unverified, false positives or duplicates.

Only one audit runs per repo at a time, and every run is saved, so the history is kept.

| Attack chains | STRIDE threat model |
|---|---|
| ![Attack chains linking findings](docs/images/attack-chains.png) | ![STRIDE threat model with assets, trust boundaries, entry points and threats](docs/images/threat-model.png) |

### 3. Live audit progress

While an audit runs, the Security page polls every 1.2 s and shows what is happening:

- a progress bar with the current step, % done and an elapsed timer;
- a six-step rail (download → pick files → threat model → review → verify → triage) with the current step pulsing;
- the list of selected files, where the batch being scanned gets a moving scan beam and finished files show "N to verify" or "clean";
- a running count of possible issues, the threat summary and entry points as soon as they exist, and an activity feed (for example "Scanning api.py, github_app.py (batch 1 of 5)").

Animations respect `prefers-reduced-motion`. When the run ends, the page turns into the report.

### 4. Fix prompts for AI coding agents

Every finding comes with a ready-to-paste prompt for an AI coding agent (Claude Code, Cursor, Copilot and so on). It gives the location, the problem, the quoted code, how to fix it, and guardrails (check the finding still applies, don't weaken other checks, add a test). There is also **one combined prompt** for all findings, most severe first, behind a **Copy prompt to fix all** button.

![A finding with its AI-agent prompt expanded](docs/images/ai-fix-prompt.png)

### 5. Pull request security review (click-to-run)

Sentinals reviews pull requests for **security issues only**, in the style of CodeRabbit.

- **Click to run:** when a PR is opened, reopened or marked ready for review, Sentinals posts one comment with a checkbox, `Run security audit on this pull request`. Ticking it starts the review. Only people with **write access** can start one; if anyone else ticks it, the box is unticked again.
- **Live progress in the comment:** the same comment shows "Starting… requested by X", then the phase rail, the file table and the activity log while the review runs (at most one edit every 4 s, plus one whenever the phase changes).
- **Results:** the comment becomes the summary: overall risk, a findings table with links to the code, a combined AI-agent prompt, attack chains, review details (model, calls, tokens, files reviewed and skipped) and an unticked **Re-run security audit** box.
- **Inline comments:** each new finding on a changed line is posted as an inline review comment with its CWE / OWASP tags, explanation, exploit scenario, suggested fix and a **🤖 Prompt for AI agents** block. Committed sensitive files get file-level comments.
- **No duplicates:** findings are fingerprinted, so a finding already posted is not posted again after a push. Dismissed findings stay dismissed.
- **New commits:** after a push, the comment shows a "New commits since the last audit (`old` → `new`)" banner and the box is unticked; nothing runs until someone ticks it again.
- **Input:** the PR diff plus each changed file at the PR head. Nothing is cloned or executed.
- **Options:** `SENTINALS_AUTO_REVIEW=1` reviews every PR automatically on open and push; `SENTINALS_REVIEW_DRY_RUN=1` builds reviews without posting anything.

| Summary comment with the Re-run box | Inline finding with its AI-agent prompt |
|---|---|
| ![Sentinals summary comment on a pull request](docs/images/pr-summary.png) | ![An inline Sentinals finding on a changed line](docs/images/pr-inline-finding.png) |

![The Sentinals review: a short note plus inline comments on the changed code](docs/images/pr-review-overview.png)

### 6. Chat with the reviewer in the PR

Mention the bot in the PR conversation (`@sentinals` or the app's own `@<app-slug>`), or reply to one of its inline comments:

| Command | What it does |
|---|---|
| `review` | Runs a new security review of the PR and records who asked. |
| `ignore` | In a finding's thread: dismisses that finding so it isn't raised again. |
| `help` | Lists the commands. |
| anything else | A question, e.g. *why is this high?*, *show me the fix*. It is answered from the latest review, the finding being discussed, the code around it at the reviewed commit, and the last 10 messages in the thread. |

Only repository owners, members and collaborators get answers, so nobody else can spend your OpenAI credits. Bot comments are ignored, so it never answers itself, and model text can't @-mention people.

### 7. Terminal CLI

The project started as a terminal tool and still ships one: `uv run demo1`.

| Command | What it does |
|---|---|
| `clone <url>` or just paste a GitHub URL | Clones the repository into `artifacts/` with a progress bar. |
| `list` | Lists the cloned repositories. |
| `help` | Shows the commands. |
| `exit` / `quit` | Exits. |

---

## How it works

```mermaid
flowchart LR
    subgraph GitHub
        PR[Pull requests and comments]
        API[GitHub REST API]
    end
    PR -- webhooks --> SMEE["smee.io channel"]
    SMEE -- forwarded by demo_1.smee --> BE
    subgraph Local
        UI["Next.js dashboard :3000"] -- REST --> BE["FastAPI sentinals-api :8000"]
        BE --> STORE[("artifacts/*.json")]
    end
    BE -- GitHub App JWT and installation token --> API
    BE -- structured outputs --> LLM["OpenAI-compatible model"]
```

- The **FastAPI backend** signs in as the GitHub App (JWT → installation token, cached and refreshed), reads repositories, posts PR comments and runs audits and reviews in background threads.
- **Webhooks** reach the local machine through a smee.io channel and the `demo_1.smee` forwarder. Each one is checked with HMAC-SHA256 before anything is read.
- The **LLM client** uses OpenAI structured outputs (`chat.completions.parse` with Pydantic schemas), so every answer is validated JSON. Any OpenAI-compatible endpoint works through `OPENAI_BASE_URL`.
- The **dashboard** is server-rendered Next.js. It calls the API from the server and polls a same-origin route for live audit progress.

---

## Tech stack

| Layer | Technology |
|---|---|
| Backend | Python ≥ 3.11, [uv](https://docs.astral.sh/uv/), FastAPI, Uvicorn, httpx, PyJWT (crypto), Pydantic, python-dotenv |
| AI | OpenAI Python SDK, structured outputs; default model `gpt-4o-mini` |
| GitHub | GitHub App (REST API v2022-11-28), webhooks via smee.io |
| Dashboard | Next.js 16 (App Router, Turbopack), React 19, TypeScript, Tailwind CSS 4 |
| CLI | Rich, GitPython |

---

## Project structure

```
demo_1/
├── src/demo_1/              # Python backend
│   ├── api.py               # FastAPI app, routes and webhook endpoint (sentinals-api)
│   ├── github_app.py        # GitHub App auth (JWT → installation token), REST calls, tarball download
│   ├── security_audit.py    # Repository audit: file selection, 3 LLM passes, evidence checks, live progress
│   ├── pr_review.py         # PR security review: diff reading, inline comments, summary comment
│   ├── pr_trigger.py        # Click-to-run checkbox on PRs
│   ├── pr_chat.py           # Chat with the reviewer in PR threads
│   ├── fix_prompts.py       # AI-agent prompts per finding and combined
│   ├── commit_graph.py      # Multi-branch commit graph
│   ├── llm.py               # OpenAI structured-outputs client
│   ├── smee.py              # Webhook forwarder (smee.io → local API)
│   ├── config.py, utils.py  # .env loading, paths
│   └── cli.py, commands.py, __main__.py   # Terminal CLI (demo1)
├── dashboard/               # Next.js dashboard
│   └── src/
│       ├── app/page.tsx                                  # Home
│       ├── app/repos/[owner]/[repo]/page.tsx             # Repo overview
│       ├── app/repos/[owner]/[repo]/security/page.tsx    # Security audit report
│       ├── app/api/audit/[owner]/[repo]/route.ts         # Live progress route (polled)
│       ├── components/  # Sidebar, RepoNav, LanguageBar, GitGraph, AuditControls, AuditLive, CopyButton
│       └── lib/         # API client, git-graph layout, language colours
├── docs/
│   ├── ACTION_LOG.md        # Record of every change to the project
│   └── images/              # README screenshots
├── artifacts/               # Saved audits and PR reviews (git-ignored)
├── .env.example
└── pyproject.toml
```

---

## Getting started

### Prerequisites

- Python 3.11+ and [uv](https://docs.astral.sh/uv/)
- Node.js 20+ and npm
- Git
- An OpenAI API key (or another OpenAI-compatible endpoint)
- A GitHub account to create the GitHub App

### 1. Create the GitHub App

In **GitHub → Settings → Developer settings → GitHub Apps → New GitHub App**:

1. **Webhook URL:** create a channel at [smee.io](https://smee.io) and use its URL. Set a **webhook secret**.
2. **Repository permissions:**
   - Contents: **Read-only**
   - Metadata: **Read-only**
   - Pull requests: **Read & write**
   - Issues: **Read-only**
3. **Subscribe to events:** **Pull request**, **Issue comment**, **Pull request review comment**.
4. Create the app, then **generate a private key** and save the `.pem` file in the project root (it is git-ignored).
5. **Install** the app on your account or organisation and choose the repositories. The installation ID is the number at the end of the installation's settings URL.

If you change permissions later, accept them again on the installation.

### 2. Configure

```powershell
Copy-Item .env.example .env
```

Fill in `.env` (see [Configuration](#configuration)).

### 3. Install dependencies

```powershell
uv sync
```

```powershell
npm --prefix dashboard install
```

### 4. Run

Start each in its own terminal:

```powershell
uv run sentinals-api
```

```powershell
npm --prefix dashboard run dev
```

```powershell
uv run python -m demo_1.smee
```

Open <http://localhost:3000>. The API runs at <http://localhost:8000> (interactive docs at `/docs`). The smee forwarder is only needed for the PR features.

---

## Configuration

All settings live in `.env` in the project root; real environment variables take precedence.

| Variable | Required | Description |
|---|---|---|
| `OPENAI_API_KEY` | for audits and reviews | OpenAI API key. |
| `OPENAI_MODEL` | no | Model to use; defaults to `gpt-4o-mini`. |
| `OPENAI_ORG_ID` | no | OpenAI organisation. |
| `OPENAI_BASE_URL` | no | Any OpenAI-compatible endpoint. |
| `GITHUB_APP_ID` | yes | The GitHub App's ID. |
| `GITHUB_PRIVATE_KEY_PATH` | yes | Path to the app's `.pem` key, relative to the project root. |
| `GITHUB_INSTALLATION_ID` | yes | The installation to act as. Webhooks from other installations are ignored. |
| `GITHUB_WEBHOOK_SECRET` | for PR features | Must match the secret set on the GitHub App. |
| `SMEE_URL` | for PR features | smee.io channel that forwards webhooks. |
| `SENTINALS_REVIEW_DRY_RUN` | no | `1` builds PR reviews and chat replies without posting them. |
| `SENTINALS_AUTO_REVIEW` | no | `1` reviews every PR automatically instead of offering the checkbox. |
| `SENTINALS_WEBHOOK_TARGET` | no | Where the smee forwarder sends webhooks; defaults to `http://127.0.0.1:8000/api/webhooks/github`. |
| `SENTINALS_API_URL` | no (dashboard) | Backend URL for the dashboard; defaults to `http://127.0.0.1:8000`. |

---

## API reference

Base URL `http://localhost:8000`. `POST` routes require `Content-Type: application/json`.

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | Health check. |
| `GET` | `/api/app` | App slug and install link. |
| `GET` | `/api/repos` | Repositories the app can access. |
| `GET` | `/api/repos/{owner}/{repo}` | Repository details. |
| `GET` | `/api/repos/{owner}/{repo}/pulls` | Open pull requests (up to 50, most recently updated first). |
| `GET` | `/api/repos/{owner}/{repo}/languages` | Bytes and percentage per language, largest first. |
| `GET` | `/api/repos/{owner}/{repo}/commit-graph` | Commits from every branch for the git graph. |
| `POST` | `/api/repos/{owner}/{repo}/audit` | Start a security audit (202). 404 no access, 409 already running, 415 wrong content type, 500 no OpenAI key. |
| `GET` | `/api/repos/{owner}/{repo}/audit` | Latest audit (running or finished) with AI-agent prompts, or `null`. |
| `GET` | `/api/repos/{owner}/{repo}/audits` | Audit history. |
| `POST` | `/api/repos/{owner}/{repo}/pulls/{number}/security-review` | Start a PR security review (202). `?dry_run=true` builds it without posting. |
| `GET` | `/api/repos/{owner}/{repo}/pulls/{number}/security-review` | Latest PR review. |
| `POST` | `/api/webhooks/github` | GitHub App webhook (`pull_request`, `issue_comment`, `pull_request_review_comment`, `ping`). 401 on a bad signature. |

The dashboard adds one same-origin route, `GET /api/audit/{owner}/{repo}`, which returns only the live status of a running audit.

---

## Security design

Sentinals handles source code and paid API keys, so it is careful about both:

- **Nothing from a repository is executed.** Audits read the tarball in memory; PR reviews fetch file contents through the API.
- **Secrets stay local.** Sensitive files are flagged by name and type without being read or sent to the model, and secrets quoted in evidence are masked.
- **No made-up findings.** Every finding's quote is checked against the real file; unverifiable ones are dropped.
- **Paid runs can't be triggered by other sites.** `POST` routes require a JSON content type (which needs a CORS preflight) and CORS allows only `GET` from the dashboard origin.
- **Webhooks are authenticated** with HMAC-SHA256 (`X-Hub-Signature-256`, constant-time compare) and must come from the configured installation.
- **Only trusted people spend credits.** Ticking the checkbox needs write access; chat needs owner, member or collaborator.
- **Model output is sanitised** before it is posted, so it can't @-mention people or forge Sentinals' hidden markers.
- **Input validation** on owner and repository names; one audit per repo at a time.
- Private repositories are marked on the Security page, because their code is sent to the model when audited.

---

## Data and storage

Runs are saved as JSON under `artifacts/` (git-ignored):

| Path | Contents |
|---|---|
| `artifacts/audits/<owner>__<repo>/<run-id>.json` | One file per audit run (status, live progress, result, token usage). |
| `artifacts/pr_reviews/<owner>__<repo>/pr-<n>.json` | Latest review of a PR. |
| `artifacts/pr_reviews/<owner>__<repo>/pr-<n>.chat.json` | Chat replies in that PR. |
| `artifacts/pr_reviews/<owner>__<repo>/pr-<n>.dismissed.json` | Findings dismissed with `ignore`. |

---

## Limits

| Setting | Value |
|---|---|
| Max tarball size | 100 MB |
| Max size of one reviewed file | 60 KB |
| Audit review budget | 150 KB, at most 60 files |
| Review batch size | ~40 KB |
| Repo tree lines given to the threat model | 400 |
| PR: max changed files read | 300 |
| PR: full-file context limit | 25 KB |
| Commit graph | 30 branches, 100 commits per branch, 300 commits in total |
| Chat context | 25 lines of code on each side of the finding, last 10 messages |
| Live activity log | last 40 lines |

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| No Sentinals comment appears on a new PR | Make sure `uv run python -m demo_1.smee` is running next to the API. You can redeliver the event from the app's **Advanced → Recent deliveries** page. |
| Ticking the checkbox does nothing | The app needs **Issues: Read-only** and the **Issue comment** event, accepted on the installation. |
| `500: OPENAI_API_KEY …` when starting an audit | Set `OPENAI_API_KEY` in `.env` and restart the API. |
| `Private key not found` | Check `GITHUB_PRIVATE_KEY_PATH`; relative paths start at the project root. |
| Repo shows "not found, or the Sentinals app has no access" | Add the repository to the app's installation. |
| `401 Bad webhook signature` | `GITHUB_WEBHOOK_SECRET` must match the secret on the GitHub App. |

---

## Project history

Every change to the project is recorded in [docs/ACTION_LOG.md](docs/ACTION_LOG.md).
