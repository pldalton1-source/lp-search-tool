# Handoff — Wantlist-First Refresh

**Date:** 2026-06-10  
**Branch:** main  
**Last commit:** 0efa753 — test: strengthen test_migrate_idempotent to assert core tables survive

## What This Is

Redesigning the tracker refresh loop to fetch the Discogs wantlist directly (~10 API calls) instead of text-searching per album (994 API calls). The `wishlist_items` table is being dropped; `releases` becomes the first-class entity.

Design spec: `docs/superpowers/specs/2026-06-10-wantlist-first-refresh-design.md`  
Full plan: `docs/superpowers/plans/2026-06-10-wantlist-first-refresh.md`

## Status

| Task | Status |
|------|--------|
| Task 1: DB schema migration (`db.py` + `test_db_migration.py`) | ✅ Complete |
| Task 2: `WantlistClient.get_wantlist_wants()` | ⬜ Not started |
| Task 3: Rewrite `refresh.py` | ⬜ Not started |
| Task 4: Simplify `bundle.py` + update `test_bundle.py` | ⬜ Not started |
| Task 5: Update `web.py` | ⬜ Not started |
| Task 6: Run migration on live DB + smoke test | ⬜ Not started |

## What Task 1 Did

- Updated `SCHEMA` in `tracker/db.py`: removed `wishlist_items` table, removed `wishlist_item_id` column from `releases`
- Added `migrate_schema()` to `tracker/db.py`: idempotent, drops column then table, uses `ALTER TABLE ... DROP COLUMN` (SQLite 3.51.2 supports this)
- Created `tests/test_db_migration.py` with 5 tests — all passing

## How to Resume

Use **Subagent-Driven Development** (`superpowers:subagent-driven-development`) to continue from Task 2.

The task list is already created in this session (tasks #8–#12). In a new session, recreate the TodoWrite from the plan file and start dispatching at Task 2.

**Task 2 entry point:** `tests/test_wantlist_client.py` (new file) + `tracker/wantlist_client.py` (add `get_wantlist_wants()` method). The full task text is in the plan file at the `## Task 2` section.

## Key Context

- Tasks 2–5 are independent enough to run sequentially without blockers
- Task 6 (live DB migration) depends on all prior tasks being done — do it last
- The live DB is at `tracker.db` — **back it up before Task 6**: `cp tracker.db tracker.db.backup-YYYYMMDD`
- `set_meta`/`get_meta` in `db.py` are pre-existing (Task 1 did not add them); their tests are in `tests/test_refresh_metadata.py`
- `test_bundle.py` currently seeds `wishlist_items` and imports `PRIORITY_WEIGHTS` — Task 4 replaces both

## Tests Passing Now

```
tests/test_db_migration.py         5/5  ✅
tests/test_refresh_metadata.py     (pre-existing, unaffected)
tests/test_refresh_progress.py     (pre-existing, unaffected)
tests/test_tools_routes.py         (pre-existing, unaffected)
tests/test_bundle.py               ⚠️  will break after Task 4 (expected — Task 4 rewrites it)
```

Run baseline: `python -m pytest tests/test_db_migration.py tests/test_refresh_metadata.py tests/test_refresh_progress.py -v`
