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

### 2026-12-07 — Live audit progress and AI-agent fix prompts (CodeRabbit-style)
- **What:**
  - **Semi-verbose progress (backend):** new `Progress` tracker in `security_audit.py`. While an audit or PR review runs, `run["live"]` holds:
    - the current phase (download, pick files, threat model, review, verify, triage);
    - every selected file with its state (queued, scanning, done) and how many possible issues it raised;
    - the running count of possible issues and a short threat-model summary;
    - an activity log (last 40 lines), e.g. "Scanning api.py, github_app.py (batch 1 of 5)", "api.py: 2 possible issues to verify", "Verified 9 of 11; dropped 2…".
  - **Live view on the Security page (dashboard):** new `AuditLive` component polls the new route `/api/audit/[owner]/[repo]` every 1.2 s. It shows:
    - a progress bar, the current step, % done and an elapsed timer;
    - a 6-step rail with the current step pulsing;
    - a file list where the batch being scanned gets a moving scan beam and auto-scrolls into view, and finished files show "N to verify" or "clean";
    - an issues-so-far counter, the threat summary and entry points as soon as they exist, and the activity feed.
    - Animations respect `prefers-reduced-motion`. When the run ends the page refreshes into the report. `AuditControls` is now just the Run button.
  - **Live progress on PRs:** the PR summary comment is created at the start of a review and updated while it runs (phase rail, file table, activity), throttled to one edit per 4 s unless the phase changes. It turns into the results when done.
  - **AI-agent prompts:** new `fix_prompts.py` builds a prompt per finding (location, problem, the quoted code, how to fix, guardrails) and one combined prompt for all findings, most severe first.
    - **Dashboard:** each finding gets a collapsible "Prompt for AI agent" with a Copy button, and the findings header has "Copy prompt to fix all" plus a collapsible combined prompt.
    - **PRs:** each inline comment gets a "🤖 Prompt for AI agents" block, and the summary gets a combined prompt for findings in the PR and one for findings outside the changed lines.
    - **Audit API:** `GET /api/repos/{o}/{r}/audit` adds `agent_prompt` / `agent_prompt_all`, so older saved audits get prompts too.
- **Files:** `src/demo_1/fix_prompts.py` (new), `src/demo_1/security_audit.py`, `src/demo_1/pr_review.py`, `src/demo_1/api.py`, `dashboard/src/components/AuditLive.tsx` (new), `dashboard/src/components/CopyButton.tsx` (new), `dashboard/src/app/api/audit/[owner]/[repo]/route.ts` (new), `dashboard/src/components/AuditControls.tsx`, `dashboard/src/app/repos/[owner]/[repo]/security/page.tsx`, `dashboard/src/lib/api.ts`, `dashboard/src/app/globals.css`
- **Why:** Requested: make the audit semi-verbose (show which file is being scanned) with engaging animation while waiting, and give a combined prompt plus per-issue prompts for an AI coding agent, like CodeRabbit.
- **Status:** committed in `4f47504` (pushed to PR #1). Verified with a fake OpenAI server: a full audit run in a production build of the dashboard, plus a dry-run PR review on PR #1 (nothing posted). tsc and eslint clean; offline tests pass.

## 2026-12-07

### 2026-12-07 — Click-to-run security audit on PRs (CodeRabbit-style checkbox)
- **What:**
  - PRs are no longer reviewed automatically. When a PR is opened, reopened or marked ready (or first pushed to with no Sentinals comment yet), the app posts one comment in the Conversation tab offering an audit, with a task-list checkbox `- [ ] Run security audit on this pull request` as the button.
  - Ticking the box edits the comment; GitHub sends an `issue_comment` `edited` webhook and the new `pr_trigger.handle_checkbox_edit` starts the existing PR review. It only reacts when the Sentinals bot comment's box goes from unticked to ticked, ignores bot edits (including its own progress updates), and checks the person has write access (`/collaborators/{user}/permission`); otherwise it unticks the box again.
  - The same comment then shows "Starting… requested by X", the live progress, and finally the results, which end with an unticked "Re-run security audit" box. A failed run shows a "Try again" box.
  - New pushes after a review: the comment gets a "New commits since the last audit (`old` → `new`)" banner and the box is unticked again; nothing runs until someone ticks it. Pushes during a run are noted in the finished summary the same way.
  - `@sentinals review` still works and records who asked. `SENTINALS_AUTO_REVIEW=1` brings back the old automatic reviews.
  - The repeated "find the Sentinals summary comment" lookup is now one helper, `find_summary_comment`.
- **Files:** `src/demo_1/pr_trigger.py` (new), `src/demo_1/pr_review.py`, `src/demo_1/pr_chat.py`, `src/demo_1/api.py`, `.env.example`
- **Why:** Requested: like CodeRabbit, the app should first post a message on the PR asking to run a security audit, start it when a button is clicked, and post the results in the PR conversation.
- **Setup needed:** none. The app already has the Issue comment event and Pull requests write permission.
- **Status:** committed in `7e878a3` (branch `feat/pr-audit-checkbox`). Offline tests with a fake GitHub client and signed webhooks through the API pass; tried live on TechNas12/dahotre-arts PR 16 (see the next entry).

### 2026-12-07 — First live try of the click-to-run audit on PR 16 (TechNas12/dahotre-arts)
- **What:** No Sentinals comment appeared on PR 16. GitHub had delivered the `pull_request opened` event to the smee.io channel, but the smee forwarder (`uv run python -m demo_1.smee`) wasn't running, so it never reached the local API. Started the forwarder in a terminal tab and had GitHub redeliver that event; the welcome comment with the "Run security audit" checkbox was then posted on PR 16.
  - Also found that the GitHub App is subscribed only to `pull_request` events, so ticking the box can't reach the API yet.
- **Files:** none (setup only)
- **Why:** User reported that the app didn't show up on the trial PR next to CodeRabbit and Strix.
- **Setup needed (GitHub App settings, by the user):** under Permissions add **Issues: Read-only**, subscribe to the **Issue comment** and **Pull request review comment** events, save, then accept the new permissions on the installation. Keep the smee forwarder running next to `sentinals-api`.
- **Status:** done (setup only; the code it tested is in `7e878a3`).
- **Update (same day):** the user ticked the box on PR 16, but no event arrived. The app's settings were still unchanged (events: `pull_request` only; permissions: contents read, metadata read, pull_requests write), so the Issues permission and comment events still need to be saved on the app and accepted on the installation.
- **Update (same day, 10:21):** the user added Issues: Read-only and the Issue comment event to the app and accepted them on the installation. The bot unticked the old box, the user ticked it, and the review ran end to end: started by `issue_comment edited` (requested by TechNas12), live progress in the comment, then 5 findings (3 high, 2 medium) posted as inline comments plus the summary with a Re-run box (finished 10:22:25). 13 of 31 changed files were reviewed; the rest were skipped (over the review budget, or not code).

### 2026-12-07 — Project README with screenshots
- **What:** Added a root `README.md` covering every feature (dashboard, repository security audit pipeline, live progress, AI-agent fix prompts, click-to-run PR review, PR chat, terminal CLI), an architecture diagram (Mermaid), tech stack, project structure, setup (GitHub App permissions and events, `.env`, run commands), configuration, API reference, security design, data storage, limits and troubleshooting. Added nine real screenshots in `docs/images/`: six from the running dashboard (TechNas12/dahotre-arts overview and commit graph; the saved TechNas12/gym audit report, AI-agent prompt, attack chains and threat model) and three from TechNas12/dahotre-arts PR 16 on GitHub (summary comment, review overview, inline finding). Captured with headless Chrome; no new audit was run.
- **Files:** `README.md` (new), `docs/images/*.png` (new: `repo-overview`, `commit-graph`, `security-report`, `ai-fix-prompt`, `attack-chains`, `threat-model`, `pr-summary`, `pr-review-overview`, `pr-inline-finding`)
- **Why:** Requested: a README with sample images from the working product, including all the specifications and features.
- **Status:** committed in `56b253d` (branch `feat/pr-audit-checkbox`)

## 2026-12-08

### 2026-12-08 — Project Stage-I external review deck (16 slides)
- **What:** Built a 16-slide PowerPoint deck for the Stage-I external exam, one slide per required point: title, motivation & introduction, problem statement, key-terms, aim & objectives, scope, literature review, system architecture, H/W & S/W requirements, UML (use case + sequence), modules & functional requirements, NFR & demonstration (~45% progress bars with dashboard and PR screenshots), advantages/limitations/applications, conclusion, references, thank you. It follows the Sem-7 deck's look (college header with both logos, purple `7030A0` / red `C00000`, Calibri, `[01]` cards, footer "AI Native Agentic IDS & NIDS | Academic Year 2026-27") and frames the project as Know → Prevent → Detect & Fix with XSS, SQLi and NIDS agents, using Sentinals as the demo. Diagrams are editable PowerPoint shapes; screenshots come from `docs/images/`; every slide has speaker notes. Generated with pptxgenjs, checked with the pptx validator and by rendering every slide through PowerPoint.
- **Files:** `docs/presentation/AI_Native_Agentic_IDS_NIDS_Stage1.pptx` (new)
- **Why:** Requested: a crisp, compact presentation (16 slides) for the project Stage-I external review in the same colour scheme and narration style as the previous deck, with demo screenshots and GitHub comments.
- **Status:** done (uncommitted)

### 2026-12-08 — Security audit: scan all files or choose them
- **What:** Explained why the dahotre-arts audit skipped ~110 files: type filter, a 60 KB per-file cap, and a 150 KB / 60-file review budget. Then let audits cover every file or a hand-picked set. The type exclusions are unchanged (CLAUDE.md, AGENTS.md, CSS, images, lock files, sensitive files).
  - Backend: an audit now takes a selection `{mode: recommended | all | custom, paths, commit_sha}`. Code files up to 1 MB are reviewed in line-accurate parts of about 40 KB instead of being skipped over 60 KB (PR reviews keep their 60 KB cap). The new `GET /api/repos/{owner}/{repo}/audit/files` lists reviewable and excluded files from the git tree, without a download. Files the user left out show as "not selected".
  - Dashboard: "Run audit" is now a menu (Recommended files / All files / Choose files…). Choose files opens a picker with a folder tree, tri-state checkboxes, a filter, Select all / Clear / Recommended only, and a files · KB · model-calls estimate. The Coverage card shows the mode.
  - Checked: a smoke test on an in-memory repo (chunking, all/custom selection, exclusions); the live file list for TechNas12/dahotre-arts (114 reviewable, 5 large files now included); and in the browser, a custom audit of the 10 `app/actions/*.ts` files plus `lib/supabase/admin.ts`, with `reports.ts` read in 2 parts. That run found 7 verified findings (the earlier run found 2), cost 7 model calls and 76k tokens, and the Coverage card showed "Custom: 11 chosen files". An "All files" run (~38 calls) was not run.
- **Files:** `src/demo_1/security_audit.py`, `src/demo_1/api.py`, `dashboard/src/lib/api.ts`, `dashboard/src/app/repos/[owner]/[repo]/security/actions.ts`, `dashboard/src/app/repos/[owner]/[repo]/security/page.tsx`, `dashboard/src/components/AuditControls.tsx`, `dashboard/src/components/AuditFilePicker.tsx` (new)
- **Why:** Requested: scan all the files in the security audit, or at least give options to select the files; keep the existing file-type exclusions.
- **Status:** committed in `90666cf` (branch `feat/audit-file-selection`)

### 2026-12-08 — "Re-run audit" tab on the Security page
- **What:** The Security page now has two tabs, **Report** and **Re-run audit**, kept in the URL hash (`#rerun`).
  - The Re-run tab has a "Run it again" card. It shows the last run's mode and file count, and one button repeats it on the latest commit of the default branch, using the reviewed files, or the requested ones if the run didn't finish.
  - The card also has quick "Recommended files" / "All files" buttons, and the file picker inline, pre-selected with the last run's files. The picker has a new "Last run's files" preset.
  - While an audit runs, the tab shows a notice and its buttons are disabled.
  - Starting a run switches back to the Report tab, where the live progress shows.
  - `AuditFilePicker` gained `inline`, `initialPaths` and `disabled` props, and the modal from the header menu is unchanged.
  - Checked in the browser: the tabs and hash work, including after a reload. The last run's 11 files were pre-selected. Re-run started a custom audit on the latest `main` commit and switched to the live view, and the buttons were disabled while it ran. That run then failed at review batch 2 with "OpenAI request failed: Connection error", during a brief network outage on this machine. GitHub and OpenAI were reachable again right after, and it wasn't re-run.
- **Files:** `dashboard/src/components/SecurityTabs.tsx` (new), `dashboard/src/components/AuditFilePicker.tsx`, `dashboard/src/app/repos/[owner]/[repo]/security/page.tsx`
- **Why:** Requested: a tab in /security for re-running the audit.
- **Status:** committed in `90666cf` (branch `feat/audit-file-selection`)

### 2026-12-08 — Fix: no button worked when the dashboard was opened by IP
- **What:** On `http://100.86.97.24:3000`, the dashboard rendered but React never hydrated, so "Run audit", the tabs and every other button did nothing. The Next dev server only serves its dev scripts and HMR to localhost. Added `allowedDevOrigins: ["100.86.97.24", ...DEV_ORIGINS]` to `dashboard/next.config.ts`; more hostnames can be added with `DEV_ORIGINS="host1,host2"`. Checked on the IP address: the page hydrates, the Run audit menu opens, and "Choose files…" loads the file list (114 files) through a server action. No audit was started.
- **Files:** `dashboard/next.config.ts`
- **Why:** User reported that the Run audit button was not working.
- **Status:** committed in `90666cf` (branch `feat/audit-file-selection`)
