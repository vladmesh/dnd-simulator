# D&D Simulator

A text RPG set in a living fantasy world. It uses D&D 5e rules, and the game handles all the bookkeeping for you. You don't need to know the rules, gather a group or find a dungeon master.

The world is a stack of simulation layers: geography and weather, politics, settlements, ecology (monster squads and lairs), and individual creatures. Each layer ticks at its own rate, and lower layers never depend on upper ones. Creatures act through swappable *brains*. A brain can be rule-based utility scoring (no LLM calls at all), an LLM, or a human player. The engine treats all of them the same way.

Currently implemented:

- turn-based D&D 5e combat on a grid battle map: initiative, multi-action turns (action / bonus action / movement / reaction), opportunity attacks, conditions, fleeing a scene
- Fighter, Rogue and Paladin with level-1/level-2 class features, XP and level-up
- SRD weapons, armor, shields and accessories, inventory, trading, loot
- factions, reputation and combat sides; lairs, random encounters by location and time of day
- NPC "inner self" (relations, mood, goals, drifting alignment), digested by rules or, for LLM-driven NPCs, by the model
- versioned saves with reproducible world and dice seeds
- a web UI with a player screen and a game-master screen (world editor built from reusable content templates, live session controls)
- English and Russian localisation (Russian is the default)

The game is fully playable without any LLM. An OpenRouter key only adds LLM-driven NPCs.

Work in progress: expect rough edges. See [docs/VISION.md](docs/VISION.md) for where the project is going and [docs/ROADMAP.md](docs/ROADMAP.md) for what is planned next.

## Requirements

- Python 3.12+ and [uv](https://docs.astral.sh/uv/)
- Node.js 20.19+ or 22.12+ (required by Vite 8) for the web UI
- Docker with Compose, only for the integration tests and the containerized frontend
- `lsof`: `make serve` and `make clean` use it to free ports

## Quick start

```bash
make install                         # Python dependencies (uv sync)
(cd frontend && npm ci)              # frontend dependencies

make serve       # API on http://localhost:8001 (Swagger UI at /docs)
make frontend    # in another terminal: web UI on http://localhost:5173
```

Open http://localhost:5173 and pick **Player** to create a character and start a session, or **Master** to browse and edit worlds. The Vite dev server proxies `/api` (including the WebSocket) and `/health` to port 8001. `make up` starts both servers from a single terminal.

Game content (worlds, NPCs, monsters, items) is plain YAML under [`content/`](content/). The bundled world is `sword_vale`.

## Configuration

The server reads environment variables. A `.env` file in the repository root is loaded on startup. Set `DND_LANGUAGE`, `DND_EVICT_GRACE_SECONDS`, `DND_ROUND_STOP_TIMEOUT_SECONDS` and `CORS_ALLOWED_ORIGINS` in the shell rather than the file. They are read at import time.

| Variable | Default | Purpose |
|---|---|---|
| `OPENROUTER_API_KEY` | — | Enables LLM-driven NPCs (`ai: llm` in content). Without it every NPC uses the rule-based brain. |
| `LLM_MODEL` | — | OpenRouter model id. Required when `OPENROUTER_API_KEY` is set. |
| `LLM_BASE_URL` | `https://openrouter.ai/api/v1` | Any OpenAI-compatible endpoint; `OPENROUTER_API_KEY` is then sent to it as the bearer token. |
| `DND_LANGUAGE` | `ru` | Default game language (`ru` or `en`). |
| `DND_CONTENT_DIR` | `content/` | Directory with worlds, library templates and catalogs. |
| `DND_SAVES_DIR` | `saves/` | Directory for session autosaves and named saves (JSON). |
| `DND_WORLD_SEED` | random (logged) | Seed for the world simulation layers. |
| `DND_DICE_SEED` | random | Initial seed for each session's dice. |
| `DND_AUTOSAVE_SECONDS` | `120` | Periodic autosave interval. Must be greater than 0. |
| `DND_ROUND_STOP_TIMEOUT_SECONDS` | `5` | How long load or eviction waits for the round thread to stop. |
| `DND_EVICT_GRACE_SECONDS` | `1.5` | How long a session waits after the last player disconnects before it is saved and unloaded. |
| `LOG_LEVEL` | `WARNING` | Log level. `DEBUG` on a TTY gives pretty console output. |
| `LOG_DIR` | — | With `LOG_LEVEL=DEBUG`, also writes per-session JSONL logs here (see [docs/LOGGING.md](docs/LOGGING.md)). |
| `CORS_ALLOWED_ORIGINS` | `*` | Comma-separated CORS origins for the REST API. |
| `WS_ALLOWED_ORIGINS` | any | Comma-separated origins allowed to open the game WebSocket. |

Saves are JSON files in `DND_SAVES_DIR` (default `saves/`).

## Public demo mode

Public demo mode lets strangers play without reaching the Dungeon Master tools. It is read on every request, so the variables may live in `.env`.

| Variable | Default | Purpose |
|---|---|---|
| `DND_PUBLIC_DEMO` | unset | `1` turns public demo mode on. Any other value, or none, leaves it off. |
| `DND_MASTER_TOKEN` | unset | Master token. In public demo mode a master write must send `Authorization: Bearer <token>`. |
| `DND_WORLD_ALLOWLIST` | `sword_vale` | Comma-separated world ids playable in public demo mode, surrounding whitespace trimmed. Ignored outside public demo mode. A value without any world id makes public-mode world requests fail with a server error. |

In public demo mode:

- Every `POST`, `PUT`, `PATCH` and `DELETE` under `/api/master/` answers `401` without a bearer token and `403` with a wrong one. With `DND_MASTER_TOKEN` unset, every such request is refused.
- Read-only `GET` master endpoints, the player API and the game WebSocket stay open. A player starts a game through `POST /api/player/sessions` and changes its language through `PUT /api/player/sessions/{session_id}/lang`.
- `GET /api/master/worlds` lists only the allowlisted worlds, in allowlist order. `GET /api/master/worlds/{world_id}`, every `GET` below it and every session start (`POST /api/player/sessions`, `POST /api/master/sessions`) naming a world outside the allowlist answers `404`, with or without the master token.
- `/play` skips the world picker: it starts a session in the first allowlisted world and opens character creation.
- `GET /api/player/setup-config` reports `public_demo: true`; the landing page hides the Dungeon Master entry and `/master` and `/master/:sessionId` redirect to `/`.

The LLM budget caps provider calls in any mode. Both limits are read once at server startup (`.env` included); a value that is not a non-negative integer stops startup with an error naming the variable.

| Variable | Default | Purpose |
|---|---|---|
| `DND_LLM_SESSION_LIMIT` | unset (unlimited) | Provider calls one game session may make. |
| `DND_LLM_DAILY_LIMIT` | unset (unlimited) | Provider calls per UTC day across all sessions of the server process. |

Every provider call counts: NPC decisions, reactions, each retry of a decision, and inner-self digests. Once a limit is used up, `ai: llm` NPCs decide and react with the rule-based brain and digests keep the rule-derived result, so play continues; the server logs `llm_budget_exhausted` with `limit` set to `session` or `daily`. The counters live in memory only: a server restart resets both, and the daily counter also resets when the UTC date changes. Without `OPENROUTER_API_KEY` every `ai: llm` NPC is rule-based.

## Development

```bash
make check              # backend + frontend lint, type check and unit tests (CI minus Docker tests)
make check-backend      # ruff + mypy (strict) + pytest
make check-frontend     # eslint + tsc -b + vitest
make test               # pytest (unit tests)
make test-integration   # backend + integration tests in Docker Compose
make test-frontend-container  # production frontend image + backend, smoke tests through the nginx proxy
make format             # auto-format and auto-fix Python code
make setup-hooks        # install pre-commit (format) and pre-push (scope-filtered check) git hooks
make messages           # extract _/ngettext/N_ strings to .pot (pybabel)
make compile-messages   # compile .po → .mo
make clean              # stop dev servers, wipe saves/ and logs/
```

Frontend type checking uses `tsc -b` so that the referenced projects (app, tests, Vite config) are all checked. `tsc --noEmit` against the root `frontend/tsconfig.json` checks nothing. `cd frontend && npm run build` runs the same type check before bundling.

Server strings go through gettext: `_()`, `ngettext()` for counts, and `N_()` for module-level constants translated at the point of use. After adding or changing one:

1. `make messages` regenerates `src/dnd_simulator/locale/messages.pot` with `pybabel extract` (mapping in `babel.cfg`).
2. Add the Russian translation to `src/dnd_simulator/locale/ru/LC_MESSAGES/dnd_simulator.po` by hand. Do not run `pybabel update` on it: it also holds translations for msgids built at runtime (enum values, item and race names) that extraction cannot see, and an update would make them obsolete.
3. `make compile-messages` rebuilds the `.mo`.

`tests/unit/test_i18n_catalog.py` fails in `make check` when the template is stale, a code msgid has no ru translation, or the `.mo` does not match the `.po`.

### Containerized stack

`docker-compose.test.yml` runs the backend (`Dockerfile`) and, behind the `frontend` profile, the production web UI (`frontend/Dockerfile`: a Node build stage, then nginx). nginx serves the built SPA, falls back to `index.html` for client-side routes, and proxies `/api` (including the game WebSocket) and `/health` to `$BACKEND_URL` (default `http://backend:8001`), the same routes the Vite dev server proxies. `make test-integration` does not build or start the frontend. `make test-frontend-container` builds both images and runs `tests/frontend_proxy/` against the nginx container: index, hashed assets, SPA fallback, `/health`, REST and a player WebSocket session, all through the proxy. To use the stack in a browser:

```bash
env UID="$(id -u)" GID="$(id -g)" docker compose -f docker-compose.test.yml --profile frontend up --build backend frontend
# web UI on http://localhost:8080 (FRONTEND_PORT overrides the port)
```

This stack uses the integration test content (`tests/integration/content`) and `DND_DICE_SEED=42`.

CI (GitHub Actions) runs the backend checks, the frontend checks, the integration tests and the frontend container smoke tests. It skips the halves a change doesn't touch. The frontend container smoke tests run for every scope except docs-only.

## Project layout

```
src/dnd_simulator/
  core/            models, Layer interface, World, entity hierarchy, brains
  layers/          geography, politics, settlements, ecology, entities
  rules/           D&D mechanics (combat, movement, leveling, loot, ...)
  round.py         turn loop: multi-action turns with budget enforcement
  service/         GameService: sessions, commands, action dispatch
  adapters/api/    FastAPI REST + WebSocket
  llm/             OpenRouter client, LLM brain, prompts, tools
  storage/         versioned JSON saves
  content_loader/  YAML loading, content schemas, world assembly
content/           worlds, reusable layer templates, item and monster catalogs
frontend/          React + TypeScript web UI (Vite, shadcn/ui, Zustand)
tests/             unit and integration tests
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for how the pieces fit together.

## Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md): system design, module map, data flow
- [docs/VISION.md](docs/VISION.md): product vision (in Russian)
- [docs/ROADMAP.md](docs/ROADMAP.md): planned work (in Russian)
- [docs/LOGGING.md](docs/LOGGING.md): structured logging and log files
- [docs/e2e-playbook.md](docs/e2e-playbook.md): manual/browser end-to-end regression scenarios
- [AGENTS.md](AGENTS.md): instructions for AI coding agents working in this repository
