# AGENTS.md

## Stack

- **Backend:** Django 6 + DRF, Huey background tasks, SQLite by default (optional Postgres)
- **Frontend:** Lit web components, Hotwired Turbo, esbuild
- **Tooling:** Python 3.13, [uv](https://docs.astral.sh/uv/), Node.js, ruff, pytest, prettier, djlint

## Layout

| Path | Purpose |
|------|---------|
| `bookmarks/` | Main Django app (models, views, API, services, templates, frontend, tests) |
| `bookmarks/api/` | REST API |
| `bookmarks/services/` | Business logic (import/export, favicons, archiving, tags, etc.) |
| `bookmarks/frontend/` | JS components (Lit) |
| `bookmarks/styles/` | CSS themes |
| `bookmarks/tests/`, `bookmarks/tests_e2e/` | Unit/integration and Playwright e2e tests |
| `docs/` | Astro documentation site (separate package) |
| `docker/`, `scripts/` | Packaging and release helpers |
| `Makefile` | Canonical dev commands |

Prefer changing behavior in `bookmarks/services/` and thin views/API layers over stuffing logic into views.

## Setup

Prereqs: Python 3.13, uv, Node.js.

```bash
make init                          # uv sync, data dirs, migrate, npm install
uv run manage.py createsuperuser   # create a login for http://localhost:8000
```

## Day-to-day commands

Run these from the repo root. Always use `make` targets when one exists; use `uv run` only for commands without a Make target (e.g. `manage.py`, scoped pytest). Do not use ad-hoc venvs.

| Task | Command |
|------|---------|
| Django dev server | `make serve-bg` → http://127.0.0.1:8000 (see below) |
| Frontend watch build | `make frontend-bg` (`npm run dev`) |
| Background tasks (Huey) | `make tasks-bg` (`manage.py run_huey`) |
| Unit/integration tests | `make test` (`pytest -n auto`) |
| Lint (Python) | `make lint` (`ruff check bookmarks`) |
| Format | `make format` (ruff + djlint + prettier) |
| E2E tests | `make e2e` (builds static assets + Playwright Chromium) |
| One-off management | `uv run manage.py <cmd>` |

Production-style frontend build (used by e2e prep): `npm run build`.
Both npm commands use the esbuild CLI in `package.json` to bundle JavaScript and CSS into
`bookmarks/static/bundle.js`, `theme-light.css`, and `theme-dark.css`, with source maps.
The production build uses `bookmarks/frontend/index.js` and minifies the output.
The watch build uses `bookmarks/frontend/dev.js`, which also loads the development tools,
and rebuilds when JavaScript or imported styles change.

## Long-running processes

The dev server, the Huey worker and the frontend watcher never exit on their own. **Do not run `make serve`, `make tasks` or `make frontend` directly** — they block the shell forever and will stall a non-interactive session. Use the `-bg` variants, which start the process detached and return as soon as it is up:

| Task | Start | Stop | Logs |
|------|-------|------|------|
| Dev server | `make serve-bg` | `make serve-stop` | `make serve-logs` (also `make serve-status`) |
| Huey worker | `make tasks-bg` | `make tasks-stop` | `make tasks-logs` |
| Frontend watcher | `make frontend-bg` | `make frontend-stop` | `make frontend-logs` |

- `make serve-bg` polls `http://127.0.0.1:8000/` and only returns once the server answers, so the next command can hit it immediately. A non-zero exit means startup failed; the tail of the log is printed for you.
- Override host/port when 8000 is taken (e.g. parallel agents on one machine): `make serve-bg PORT=8001`. All targets are idempotent — starting an already-running process is a no-op.
- State lives in `tmp/<name>.pid` and `tmp/<name>.log` (gitignored). The underlying helper is `scripts/dev-process.sh`.
- **Always stop what you started** (`make serve-stop`) before finishing, or the port stays occupied for the next session.
- Prefer tests over a manual server: `bookmarks/tests_e2e/` uses `LiveServerTestCase` (`bookmarks/tests_e2e/helpers.py:14`), which starts and tears down its own server, so `make e2e` needs no running server. Reach for `make serve-bg` only for manual browser / computer-use verification.

## Testing guidance

- Default: `make test`. Scope with pytest paths when iterating, e.g. `uv run pytest bookmarks/tests/test_bookmarks_api.py -q`.
- E2E lives under `bookmarks/tests_e2e/` (`e2e_test_*.py`); needs `make prepare-e2e` / `make e2e`.
- After behavior changes, run the nearest existing tests; add coverage next to similar tests in `bookmarks/tests/`.
- Don’t commit failing lint: `make lint` before finishing.

## Conventions

- Keep changes minimal and aligned with existing Django patterns in `bookmarks/`.
- Python: ruff-enforced style (isort, pyupgrade, bugbear, etc.); line length is not enforced (`E501` ignored).
- Templates: Django templates under `bookmarks/templates/`; format with djlint via `make format`.
- JS/CSS: edit `bookmarks/frontend/` and `bookmarks/styles/`; format with prettier via `make format`.
- User-facing options and Docker env vars are documented via `.env.sample` and `docs/`; update docs when adding options.
- Prefer small, focused PRs. Larger features should be discussed first (see README contributing note).
- Always open PRs against `warpdotdev-demos/linkding` (this fork / `origin`). Never open PRs against the upstream `sissbruecker/linkding` repository.

## Out of scope / caution

- Do not bump dependencies or rewrite Docker/release scripts unless the task requires it.
- `docs/` is a separate Node/Astro project; only touch it for documentation tasks.
- Default DB is SQLite under local `data/`; treat `data/` as local state (not source).
