# ADR 0002 — Application layer: SQLite, single-reviewer, scale-ready seams

**Status:** accepted (Phase 6)

## Context
Phase 6 adds the API (Step 27) and reviewer UI (Step 28). Two scoping questions were
open since Phase 1: the data store, and the user/auth model. The project is a
first-pass prototype that should demonstrate real reviewer value now, without premature
enterprise plumbing — but without painting us into a corner either.

## Decision
1. **Stay on SQLite.** Single file, zero-config, already works. No Postgres yet.
2. **Single reviewer, no login.** No auth wall in front of the prototype.
3. **Build clean seams so both can change later without a rewrite:**
   - **Service layer** (`api/service.py`) is the *only* place the application layer reads
     from / writes to the database. Routers and the portal call service functions, never
     SQL directly. Swapping SQLite → Postgres means reimplementing the service layer's
     data access, not touching routers or UI.
   - **Auth seam** (`api/security.py`): every endpoint depends on `get_current_user()`.
     Today it returns a fixed reviewer with a `Role`. Adding real auth (JWT/OAuth) means
     changing that one dependency — the endpoints already carry a `User` and role.
   - **Both the API and the Streamlit portal sit on the same service layer**, so there is
     one source of business logic and the portal doesn't require the API to be running.

## Consequences
- Fast to build and run (one command for the portal; one for the API).
- Postgres migration is localized to the service/data layer.
- Auth/roles are a single-file change, and role checks can be added per-endpoint later.
- Trade-off: the service layer currently uses the existing SQLite helpers directly rather
  than a formal repository interface; if multiple stores are needed, introduce a
  repository abstraction behind the service layer.
