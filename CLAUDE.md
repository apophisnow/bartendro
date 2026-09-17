# Working in this repo

Traps that have actually caught someone, and the reasons behind them. The
README is the tour; this is the short list of things that look fine and are
not.

## Run the checks the way CI does

From the repo root:

```sh
uv run pytest -q                       # the server
uv run scripts/gen-openapi.py --check  # the spec still matches the endpoints
cd frontend && npm run build           # TYPECHECK + bundle -- see below
cd frontend && npm run lint
cd frontend && npx prettier --check .
cd frontend && npm test
```

`pytest` runs from the root, not from `ui/`. The suite takes a little over two
minutes; it is not hanging.

### `npx tsc --noEmit` checks nothing

The root `tsconfig.json` is `"files": []` with project references, so a plain
`tsc` compiles an empty program and exits 0. It will report success over any
number of type errors.

**Use `npx tsc -b`** (or `npm run build`, which runs `tsc -b` first). This is
also what `.github/workflows/ci.yml` says, in the comment above its build step.

## The API contract is generated, in one direction

`ui/bartendro/schema.py` → `openapi.json` → `frontend/src/schema.d.ts`. Nothing
in `frontend/src/types.ts` describes a shape; every type there is an alias into
the generated file. After editing a pydantic model:

```sh
uv run scripts/gen-openapi.py && (cd frontend && npm run gen:api)
```

Forgetting this fails the `contract` job in CI rather than anything local.

### Adding a required field to `Session` breaks four things

It has a default in Python, so nothing there complains, and four places
elsewhere assume they know every field:

- `NOBODY` in `frontend/src/context/AuthContext.tsx`
- the anonymous session in `frontend/src/api.ts`
- any `Session` literal in a frontend test
- the exact-dict assertions in `ui/tests/test_auth.py` and
  `ui/tests/test_glasses.py`

The last two are deliberate tripwires: they assert the whole session dict so a
new field cannot reach the browser unnoticed. Update them; do not loosen them.
The frontend ones only surface under `tsc -b`.

## A new `GET` endpoint needs a line in `test_verbs.py`

`READS` is an allowlist. Anything answering a GET that is not in it fails the
suite, on the argument that a GET which changes something should have been a
POST. Add the route with a comment saying what it reads.

## Alembic: batch mode copies tables, so constraints must be named

`render_as_batch=True`, and SQLite has no useful `ALTER`. `op.batch_alter_table`
rebuilds the table from its constraints and refuses any without a name:

```
ValueError: Constraint must have a name
```

The traceback points at the `with` line and names neither the table nor the
constraint, so a migration with two batches in it says nothing about which.

**What is anonymous:** `sa.Column(..., sa.ForeignKey("x.id"))` and
`sa.Column(..., unique=True)`. Both are the obvious spelling and both are wrong
inside a batch. Name them --
`batch.create_foreign_key("t_x_fk", "x", ["x_id"], ["id"])`,
`batch.create_unique_constraint("t_x_undx", ["x_id"])` -- and do the same in any
`copy_from` table handed to it.

Reflection also cannot see CHECK constraints or a partial index's `WHERE`
clause, so a `copy_from` describing the table by hand is what carries those
through the copy. Migrations 0024 and 0029 both do this for `tag`.

Drop an index *before* the column it covers, or the copy rebuilds it against a
column on its way out.

Verify with `.schema` afterwards, and round-trip the downgrade against a
populated database rather than an empty schema.

## A write that changes the screen has to be read back

There is no store and no query cache. Every page holds its own `useState` and
fills it from a `fetch` on mount, so a write that changes something the page is
*showing* leaves it showing the old value until somebody reloads.

It is easy to miss because the write works: the request returns 200, the toast
says so, and the figure above it does not move. That reads as a machine that
has stopped working, which is worse than no toast.

The ones that bit, all of them pours: a shot and a test dispense both come off
`remaining_ml` on the card that is showing it, and the pour that empties a
bottle takes every drink using it off the menu -- see `state_of` in levels.py.
So `handleAction` on the dispensers page reads back in its `finally`, and the
menu, the shots page, the batch page and the lucky modal all re-read after
pouring.

Two habits that avoid it:

- **Use what came back.** Most write endpoints return the new row, so update
  state from the response rather than firing a second request -- the card is
  then right before any refetch lands, and right if one never does.
- **Refresh in `finally`, quietly.** A failure part-way through is exactly when
  the screen and the machine are most likely to disagree. Quietly, because a
  refresh that fails should leave the list already on screen alone; only a
  first load has nothing to fall back to.

Related, and the reason one of these looked like a frontend bug when it was
not: everything under `/ws/` sets `Cache-Control: no-store` in the
`after_request` hook in `bartendro/__init__.py`. None of these responses carry
an ETag or a Last-Modified, so without it a browser is left guessing how long
an answer is good for, and guessing wrong looks exactly the same as not
refreshing at all.

## Helpers do not live in component files

eslint's `react-refresh/only-export-components` fails the build if a module
exporting a component also exports anything else. Pure helpers go in
`frontend/src/lib/`, which is also where they can be unit tested without a DOM
-- `lib/welcome.ts`, `lib/vessels.ts`, `lib/pouring.ts` are all there for this
reason, each with a test file beside it.

## Test clients share login state

A second `app.test_client()` is **not** an independent browser for anything
auth-related. `conftest.py` wraps each test in one `app.app_context()`, so
Flask-Login's cached user on `g` outlives the client that logged it in.

Which means a test that logs in as staff and then asserts a *different* client
is refused will pass whatever the code does -- staff bypass most gates by
design. Two device-pairing tests were written that way and proved nothing.

Log out explicitly (`client.delete('/ws/session')`) before asserting a refusal,
and assert `session['authenticated'] is False` to prove the setup is what you
think it is. Then mutation-test the gate: stub it permanently open and confirm
the test fails.

## flake8 noise is pre-existing

`E501`, and a handful of `F401`/`E302` in older modules. Compare before and
after rather than chasing the count to zero; the line length in particular is
not enforced anywhere.

## House style

Commit subjects are a short poetic line, and the body is prose explaining
*why*, not what changed -- `git log` is the reference. Comments follow the same
rule: they say what a reader could not work out from the code, which is usually
the alternative that was rejected and the reason.
