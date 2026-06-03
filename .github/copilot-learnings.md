# Copilot Learnings

Purpose: persistent working memory for this repository.
This file is not a changelog.

Use this file before and after each request to improve reliability over time.

## How To Use This File

- Before starting a task:
- Scan this file for relevant lessons, recurring pitfalls, and proven patterns.
- Prefer approaches that have worked before in this codebase.
- Explicitly avoid failure patterns documented here.

- After finishing a task:
- Add concise notes only for non-obvious, reusable findings that improve future requests.
- Capture what worked, what failed, and what to check next time.
- Keep entries short and actionable.

## What To Record

- Valuable findings about architecture, conventions, and integration boundaries.
- Repeated failure points, root causes, and guardrails.
- Test or verification commands that were useful.
- API contract gotchas between backend and frontend.
- Environment or configuration pitfalls.

## What Not To Record

- Routine task summaries or per-request change logs.
- Lists of edited files or commit-style notes.
- Obvious facts already documented elsewhere in the repo.

## Entry Format

Use this template for each new note:

Date: YYYY-MM-DD
Area: backend | frontend | api-contract | tooling | infra
Context: one-line task summary
Finding: key insight or issue
Action: what to do next time
Status: keep | update | obsolete

## Quality Bar

- Prefer facts over opinions.
- Do not store secrets, tokens, credentials, or personal data.
- Update or mark obsolete notes when no longer accurate.
- Avoid long prose; optimize for quick scanning under time pressure.

## Initial Notes

Date: 2026-06-02
Area: api-contract
Context: establishing repository Copilot guidance
Finding: backend and frontend changes must stay synchronized for request/response models.
Action: when endpoint or schema changes, update backend models/routes/services and frontend types/api service in the same task.
Status: keep

Date: 2026-06-02
Area: backend
Context: reviewing service and route layering
Finding: route handlers are thin and should delegate business logic to services/agent modules.
Action: keep orchestration in services and avoid embedding logic in route handlers.
Status: keep

Date: 2026-06-02
Area: infra
Context: added deterministic daily Strava -> Google Sheets sync
Finding: scheduler lifecycle should be owned by dependency initialization and shut down in app lifespan cleanup to avoid orphan jobs.
Action: for future timed workflows, initialize in setup/dependencies and expose status/manual trigger through thin routes.
Status: keep

Date: 2026-06-02
Area: backend
Context: fixing Strava activity typing in Google Sheets sync
Finding: Strava `get_activities` returns summary activities, not detailed activities; typing summary results as detailed causes static type errors and incorrect field assumptions.
Action: normalize Strava responses in `services/strava_service.py` and consume that service from factories/routes/services instead of direct client calls.
Status: keep

Date: 2026-06-02
Area: backend
Context: centralizing environment configuration
Finding: scattering `getenv` calls across modules complicates validation and service construction.
Action: load settings once via `setup/settings.py` and inject `Settings` through `setup/dependencies.py` into services/agents.
Status: keep

Date: 2026-06-02
Area: api-contract
Context: expanding Google Sheets sync to multiple coached athletes
Finding: multi-athlete sync works cleanly by modeling per-athlete Strava token + sheet target in one JSON env setting while preserving legacy single-athlete env fallback for zero-break rollout.
Action: keep per-athlete target parsing in `setup/settings.py` and keep service orchestration in `services/google_sheets_service.py` so routes remain thin.
Status: keep

Date: 2026-06-02
Area: backend
Context: introducing persistent sync state for multi-athlete sheets
Finding: data execution logic belongs in a repository layer; keeping SQL in `repositories/*` and orchestration in services improves maintainability and keeps route handlers thin.
Action: add new persistence work under `src/repositories/` and have services call repositories for query execution/state updates.
Status: keep
