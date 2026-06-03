# Copilot Instructions for Strava-Agent

## Project Overview

- This is a monorepo with:
- Python backend in `src/` (FastAPI + LangGraph/LangChain + Strava tools)
- React + TypeScript frontend in `frontend/` (Vite + Tailwind)
- Keep backend and frontend changes aligned when API contracts change.

## Persistent Learnings

- Always read `.github/copilot-learnings.md` before implementing changes.
- Always append or update `.github/copilot-learnings.md` after completing meaningful work.
- Treat `.github/copilot-learnings.md` as a durable knowledge base, not a changelog.
- Only record high-value, non-obvious findings (pitfalls, guardrails, integration gotchas, recurring failure patterns).
- Do not log routine edits, file lists, or task-by-task activity.
- Track valuable findings, repeated failures, root causes, and practical guardrails.
- Keep learnings concise, factual, and action-oriented.

## Architecture and Boundaries

- Respect the backend layered flow:
- Routes (`src/routes/*`) -> Services (`src/services/*`) -> Agent/business logic (`src/coaching_agent.py`, `src/factories/*`) -> Models (`src/models/*`)
- Keep routes thin: parse input, call services, map exceptions to HTTP errors.
- Place business logic in services or agent/tool factories, not in route handlers.
- Continue to use dependency injection from `src/setup/dependencies.py` for service access.

## Backend Conventions (Python)

- Target Python 3.13+.
- Use type hints throughout and keep existing docstring style.
- Use Google-style docstrings for all functions and methods (include Args/Returns/Raises when applicable).
- Use Pydantic models from `src/models/*` for request/response schemas.
- Prefer explicit, structured error handling with logging before raising HTTP errors.
- Follow existing async patterns:
- Public request handlers are async.
- Agent calls use async invocation (`ainvoke`/`astream`) where applicable.
- Do not hardcode secrets or tokens; use environment variables (`STRAVA_CLIENT_ID`, `STRAVA_CLIENT_SECRET`, `MY_REFRESH_TOKEN`).
- Do not commit generated auth artifacts or credentials.

## Agent and Tooling Guidance

- `src/coaching_agent.py` is the orchestration entrypoint for LLM + tools.
- Keep tool interfaces stable and strongly typed through models in `src/models/tools.py`.
- For Strava data retrieval, keep data-fetch tools in `src/factories/tools.py` and calculation tools in `src/factories/metrics.py`.
- Preserve the instruction that arithmetic over activity data should go through metrics tools.
- Keep responses grounded in tool outputs; avoid fabricating unavailable data.

## Frontend Conventions (React + TypeScript)

- Keep API communication centralized in `frontend/src/services/api.ts`.
- Keep UI state in components and pass typed data through models in `frontend/src/types/*`.
- If backend schema changes, update both:
- `frontend/src/types/api.ts`
- `frontend/src/services/api.ts`
- Use functional components and hooks, matching current style.
- Keep styling in Tailwind utility classes and shared rules in `frontend/src/styles/index.css`.

## API and Contract Changes

- When adding/changing backend endpoints:
- Update route model usage in `src/routes/*`.
- Update/extend Pydantic models in `src/models/*`.
- Update frontend API client and TS types in `frontend/src/services/api.ts` and `frontend/src/types/api.ts`.
- Prefer backward-compatible response changes unless explicitly requested.

## Logging and Error Handling

- Use module-level loggers (`getLogger(__name__)`) as in existing files.
- Log actionable context (operation and relevant IDs), but never sensitive values.
- In routes, map validation issues to 400 and unexpected failures to 500.

## Local Development Commands

- Backend setup: `uv sync`
- Backend run: `cd src && python -m uvicorn server:app --reload`
- Frontend setup: `cd frontend && npm install`
- Frontend run: `cd frontend && npm run dev`
- Frontend build check: `cd frontend && npm run build`

## Copilot Response Preferences for This Repo

- Prefer minimal, focused diffs that preserve existing naming and structure.
- Avoid introducing new frameworks or major abstractions without request.
- Keep comments concise and only where logic is non-obvious.
- When uncertain about behavior, mirror existing patterns in adjacent files.
