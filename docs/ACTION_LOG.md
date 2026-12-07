# Action Log — demo_1 (Sentinals)

A running record of every action taken on this project, oldest first.
New entries go at the bottom. When work listed as uncommitted is committed, update its **Status** with the commit sha.

Entry format:

```
### YYYY-MM-DD — <short title>
- **What:** what was done
- **Files:** files touched
- **Why:** reason / request it came from
- **Status:** done | in progress (uncommitted) | committed in <sha>
```

---

## 2026-12-03

### 2026-12-03 — Repository initialised
- **What:** Created the `demo_1` Python package with a CLI entry point, commands, config loading and utilities; set up `pyproject.toml`, `.python-version`, `.gitignore` and `.env.example`.
- **Files:** `src/demo_1/__init__.py`, `src/demo_1/__main__.py`, `src/demo_1/cli.py`, `src/demo_1/commands.py`, `src/demo_1/config.py`, `src/demo_1/utils.py`, `pyproject.toml`, `.python-version`, `.gitignore`, `.env.example`
- **Why:** Project bootstrap.
- **Status:** committed in `c0d183d`

## 2026-12-06

### 2026-12-06 — Web UI created and connected to the GitHub App
- **What:**
  - Backend: FastAPI server (`sentinals-api`, port 8000) exposing repo, repo detail and pull-request endpoints; GitHub App authentication (JWT → installation token).
  - Frontend: Next.js dashboard in `dashboard/` with a sidebar, repo navigation, and a repo page showing stats (language, default branch, open PR count, last push) and open pull requests; API client in `lib/api.ts`.
  - Dev setup: `.claude/launch.json` for the preview servers; new env keys in `.env.example`.
- **Files:** `src/demo_1/api.py`, `src/demo_1/github_app.py`, `pyproject.toml`, `.env.example`, `.gitignore`, `.claude/launch.json`, `dashboard/**` (incl. `src/app/layout.tsx`, `src/app/page.tsx`, `src/app/repos/[owner]/[repo]/page.tsx`, `src/components/Sidebar.tsx`, `src/components/SidebarSection.tsx`, `src/components/RepoNav.tsx`, `src/lib/api.ts`)
- **Why:** Give the project a web UI backed by the GitHub App.
- **Status:** committed in `e8060ca`

### 2026-12-06 — Language bar and git commit graph on the repo page
- **What:**
  - Backend: added `GET /api/repos/{owner}/{repo}/languages` (bytes per language with percentages, largest first) and `GET /api/repos/{owner}/{repo}/commit-graph` (404 when the app has no access, 502 on GitHub errors).
  - Backend: new `commit_graph.py` — collects commits from every branch, de-duplicates them, and orders them topologically with newest first (like `git log --graph --date-order`); capped at 30 branches / 100 commits per branch / 300 commits total.
  - Frontend: `getLanguages` / `getCommitGraph` and their types in `lib/api.ts`.
  - Frontend: `LanguageBar` component with GitHub linguist colors (`lib/languageColors.ts`); languages under 0.5% grouped as "Other".
  - Frontend: `GitGraph` component with lane layout (`lib/gitGraph.ts`) drawn as SVG dots and edges.
  - Repo page: new "Languages" and "Commit graph" cards; the commit graph streams in behind a Suspense skeleton.
- **Files:** `src/demo_1/api.py`, `src/demo_1/commit_graph.py` (new), `dashboard/src/lib/api.ts`, `dashboard/src/lib/gitGraph.ts` (new), `dashboard/src/lib/languageColors.ts` (new), `dashboard/src/components/GitGraph.tsx` (new), `dashboard/src/components/LanguageBar.tsx` (new), `dashboard/src/app/repos/[owner]/[repo]/page.tsx`
- **Why:** Show a repo's language breakdown and branch/commit history in the dashboard.
- **Status:** committed in `f7722bc`

### 2026-12-06 — Action log started
- **What:** Created this log, back-filled the history above, and added a `CLAUDE.md` rule so every future change is appended here.
- **Files:** `docs/ACTION_LOG.md` (new), `CLAUDE.md` (new)
- **Why:** Requested: keep a record of every action taken on the project.
- **Status:** committed in `f7722bc`

### 2026-12-06 — AI security audit for repos the GitHub App can access
- **What:**
  - Backend: new `security_audit.py`. It downloads the default-branch tarball and reads it in memory (nothing is extracted or executed). It picks security-relevant files within a 150 KB budget, and flags sensitive files (`.env`, keys, credential stores) locally without sending them to the model. Then three LLM passes run: a STRIDE threat model, a file review in batches, and triage (merge duplicates, re-rank severity, attack chains). Every finding's evidence quote is checked against the real file; unverifiable findings are dropped and line numbers corrected. Secrets in evidence are masked. Runs are saved to `artifacts/audits/<owner>__<repo>/<id>.json`, one run per repo at a time.
  - Backend: new `llm.py` (OpenAI structured outputs via `chat.completions.parse`, reads `OPENAI_API_KEY` / `OPENAI_MODEL` / `OPENAI_BASE_URL`). Added `GitHubApp.download_tarball`.
  - API: `POST /api/repos/{owner}/{repo}/audit` (202). It requires `Content-Type: application/json` so other sites can't trigger paid runs; it returns 404 for no access, 500 when the OpenAI key is missing, and 409 when a run is already active. Also `GET .../audit` (latest run) and `GET .../audits` (history).
  - Dashboard: new `/repos/[owner]/[repo]/security` page with a Run audit button (server action + `router.refresh()` polling while running). It shows severity counts, findings with GitHub line links, attack chains, the threat model and coverage. Added a "Security audit" link on the repo page; the sidebar keeps the repo highlighted on sub-pages.
  - Dependency: `openai` added to `pyproject.toml`.
- **Files:** `src/demo_1/security_audit.py` (new), `src/demo_1/llm.py` (new), `src/demo_1/github_app.py`, `src/demo_1/api.py`, `pyproject.toml`, `dashboard/src/lib/api.ts`, `dashboard/src/app/repos/[owner]/[repo]/security/page.tsx` (new), `dashboard/src/app/repos/[owner]/[repo]/security/actions.ts` (new), `dashboard/src/components/AuditControls.tsx` (new), `dashboard/src/app/repos/[owner]/[repo]/page.tsx`, `dashboard/src/components/RepoNav.tsx`
- **Why:** Requested: a security audit (threats, vulnerabilities, attack paths) of the repositories available to the GitHub App, using an AI threat model and triage.
- **Status:** committed in `f7722bc` (branch `feat/security-audit`). Tested end to end against a fake OpenAI-compatible server; not yet run against real OpenAI, because `OPENAI_API_KEY` is empty in `.env`.

### 2026-12-06 — Committed on a new branch
- **What:** Created branch `feat/security-audit` from `main` and committed the language bar / commit graph work, the action log and the AI security audit in one commit (they share `api.py`, `api.ts` and the repo page). Updated the statuses above with the sha.
- **Files:** all files listed in the three entries above; `docs/ACTION_LOG.md`
- **Why:** Requested: commit the changes on a new branch.
- **Status:** committed in `f7722bc`; this log update committed separately on the same branch

### 2026-12-06 — Security-only PR review bot (CodeRabbit-style)
- **What:**
  - New `pr_review.py`. It runs when the GitHub App's `pull_request` webhook fires (opened, reopened, synchronize, ready_for_review; drafts and closed PRs are skipped).
    - **Input:** it reads the PR's diffs and fetches each changed file at the PR head; nothing is cloned or executed. Sensitive files (`.env`, keys) are flagged without being read.
    - **Review:** the LLM reviews the changes for security issues only. Every evidence quote is verified against the file at the head, then triaged.
    - **Posting:** new findings on changed lines are posted as inline review comments; committed sensitive files get file-level comments. One summary comment (risk, findings table, attack chains, details) is created once and updated on every push. Already-posted findings are recognised by a fingerprint and not posted again, and a push during a run queues one more run. Model text is sanitised so it can't @-mention people or forge markers.
  - API: `POST /api/webhooks/github` (HMAC-SHA256 signature check with `GITHUB_WEBHOOK_SECRET`; ignores other installations). `POST /api/repos/{owner}/{repo}/pulls/{number}/security-review` (manual run, `?dry_run=true` to build without posting) and `GET` of the same path (latest run). Records go to `artifacts/pr_reviews/`.
  - `security_audit.py`: triage, evidence and file-filter helpers made reusable (`triage_prompt`, `apply_triage`, `evidence_lines`, `is_sensitive`, `skip_reason`, `now_iso`). `github_app.py`: `request()` for writes and `app_slug()`.
  - `smee.py`: `uv run python -m demo_1.smee` forwards webhooks from `SMEE_URL` to the local API. `.env.example` documents `SENTINALS_REVIEW_DRY_RUN`.
- **Files:** `src/demo_1/pr_review.py` (new), `src/demo_1/smee.py` (new), `src/demo_1/api.py`, `src/demo_1/github_app.py`, `src/demo_1/security_audit.py`, `.env.example`
- **Why:** Requested: on the PR, analyse the code changes and post a security audit the way CodeRabbit reviews, but for security issues only.
- **Status:** committed in `cf1c05c` (pushed to PR #1). Tested in dry-run mode on PR #1 (real GitHub reads, fake OpenAI server, signed test webhooks); nothing has been posted on GitHub yet.

### 2026-12-06 — Chat with the security reviewer in a PR (CodeRabbit-style)
- **What:**
  - New `pr_chat.py`. Mention the bot in the PR conversation (`@<app-slug>` or `@sentinals`) or reply to one of its inline comments, and it answers in that thread.
    - **Commands:** `review` runs a new security review, `ignore` (in a finding's thread) dismisses that finding, and `help` lists the commands.
    - **Questions:** anything else is answered by the LLM using the latest review, the finding being discussed, the code around it at the reviewed commit, and the last 10 messages in the thread.
    - **Safety:** only owners, members and collaborators get answers, so others can't spend OpenAI credits. Bot comments are ignored, so it never answers itself. Model text can't @-mention people.
    - **Logging:** replies are logged to `artifacts/pr_reviews/<repo>/pr-<n>.chat.json`; `SENTINALS_REVIEW_DRY_RUN=1` logs replies without posting.
  - `pr_review.py`: dismissed findings are stored in `pr-<n>.dismissed.json`, are not posted again, are left out of the summary table, and are counted in its details.
  - `api.py`: the webhook now also routes `issue_comment` and `pull_request_review_comment` events to the chat, after the same signature and installation checks.
- **Files:** `src/demo_1/pr_chat.py` (new), `src/demo_1/pr_review.py`, `src/demo_1/api.py`
- **Why:** Requested: be able to converse with the PR's security audit in the PR conversation.
- **Setup needed (GitHub App settings):** subscribe to the "Issue comment" and "Pull request review comment" events (add Issues: read-only if "Issue comment" can't be selected), then accept the new permissions on the installation.
- **Status:** committed in `247dee0` (pushed to PR #1). Tested with signed webhooks against a dry-run API and a fake model; nothing posted on GitHub.

### 2026-12-06 — Silenced GitGuardian false positive
- **What:** GitGuardian flagged a "Generic Password" (incident 42774720) on line 191 of `security_audit.py` in commit `f7722bc`. That line is the list of sensitive filenames the audit skips (`.htpasswd`, `.netrc`, ...), not a secret, and a scan of the PR diff found no real secrets. Added a `# ggignore` comment to that line so future GitGuardian scans skip it. The existing incident still needs to be marked as a false positive in the GitGuardian dashboard.
- **Files:** `src/demo_1/security_audit.py`
- **Why:** Requested after GitGuardian commented on PR #1.
- **Status:** committed in `7c7aedb` (pushed to PR #1)
