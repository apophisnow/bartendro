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

## Look at the screen before saying a screen is right

A layout is the one thing here that cannot be checked by reading the code that
produces it. Every mistake worth catching on these pages type-checks, builds,
lints and passes the tests: a control on the wrong card, a row drawn for a
vessel nobody has described, a button offering to fill a bottle with no size.

```sh
cp ui/bartendro.db /tmp/shot.db
BARTENDRO_DATABASE_URI=sqlite:////tmp/shot.db ./scripts/dev.sh &
uv run scripts/shoot.py --make-admin --db /tmp/shot.db /admin/dispensers
```

`shoot.py` logs in, waits for the page to finish fetching, and writes a PNG;
`--text` prints what it says, `--full` takes the whole scrolling page, and
`--click "Dispenser 1"` opens something first -- half of what is worth looking
at is behind a click. It drives **the Chrome already on the machine**
(`channel="chrome"`), so there is no `playwright install` and no browser
download -- `uv sync` is the whole setup.

A state the data does not happen to contain is worth forcing rather than
skipping. `page.route` over `/ws/dispensers` with `connected: false` on one row
is how the "No pump" case above was checked on a machine where every pump
answers.

A copy of the database, never `ui/bartendro.db`: `--make-admin` resets a
password to get past the login, and `shoot.py` refuses to do that to the real
one. Point `dev.sh` at the same copy or you photograph the wrong machine.

Doing this is what found "Also in dispenser 2" printed on dispenser 2 -- a
lookup keyed by ingredient where two pumps of the same thing overwrote each
other's answer. It had been on the page for as long as the warning had.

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
through the copy. `tag` has both -- `tag_is_one_thing` and
`tag_uid_live_undx` -- and is the table to look at for the shape of it.

Drop an index *before* the column it covers, or the copy rebuilds it against a
column on its way out.

Verify with `.schema` afterwards against a populated database rather than an
empty schema.

### The first migration consumes what it reads

`0001` takes the 2013 schema to this one, or writes this one out when it finds
an empty database. `bartendro.db.default` is still at the old schema -- its
`alembic_version` is deliberately **empty**, which is what makes a legacy
database read as un-migrated so the migration picks it up. Stamping it would
skip the very thing it is for.

It has no downgrade, so the way to check a change to it is to run it against a
copy of the seed database and compare the result with what the machine already
has. That is what caught every mistake in writing it: a missing `type`
classification, two option rows, four constraint spellings and an index on the
wrong columns.

**None of which any test would have failed on**, and that is the part to
remember for every migration since. The tests build their schema from the
models with `create_all` and never run one. A green suite says nothing about
whether a migration works, so check it the same way: against a copy of a real
database, comparing before with after.

One thing is held by a test: `test_models_match_the_migration` runs the chain
on an empty database and compares it with `create_all`, table by table --
columns, NOT NULL, server defaults, keys, constraints, indexes. So a model
changed without a migration, or a migration without its model, fails the
suite. It knows nothing about the 2013 path or about data, which is why the
before-and-after check above still stands. The models had drifted a long way
before it existed: no server defaults at all, six indexes missing, two unique
constraints no machine had.

Everything up to the first release is in `0001`; the next change is `0002`,
as ordinary alembic. `0002`-`0010` existed before release and were folded in.
`alembic/env.py` re-stamps a database at the old `0010` as `0001` (giving it
two `pour` indexes the old chain had lost) and refuses one stamped partway,
so the machine that was already there needs nothing done by hand.

**For a rename, build the new table and swap it in** -- `_dispenser_is_rebuilt`
in `0001` is the shape of it, and the old `0008` (in `45e87ae`) does four tables at
once, CHECK constraint and partial index included. Batch mode reflects what
it can see, and what it cannot see is the whole problem. And SQLite rewrites
foreign keys on a table rename, so moving the old table aside first points
every referrer at a name that is about to be dropped. Build the new one under
a temporary name and rename *it* into place.

**Anything that reads the database before alembic starts must finish its own
transaction.** SQLAlchemy opens one on the first query; alembic finds it open,
takes it for the caller's, and never commits. SQLite keeps the DDL and drops
every row, and the run exits 0. See `_restamp_the_folded` in `alembic/env.py`.

## A pump does not hold an ingredient, it holds a bottle

`dispenser.ingredient_id` is still there and the whole pour path still reads
it -- `_choose_dispenser`, `_is_loaded_but_empty`, the shot lookup -- but it is
a **copy** of what is standing on the pump, and `loaded_with` in
`view/ws/pump.py` is the only thing that may write it. Anything that
changes what is on a pump goes through there: load, unload, scan, retire, a
vessel's ingredient being corrected.

The reason is a jug of vodka that was relabelled water from the dispensers
page. It kept its price stamp, so a glass of tap water was billed at eight
pence a millilitre, and it kept the vodka -- 169 ml of 40% recorded as 0% abv,
into the BAC estimate. A pump that can be told what it holds is a pump that
can lie about the thing standing on it.

A **tag** is only how a bottle is found again by tapping it. It is not what
makes a bottle real, and it used to be: an untagged one's identity was the
pump, so taking it off a pump retired it. Nothing does that now. **No code
path destroys a vessel on its own.** Off a pump it goes on the shelf, tagged
or not, holding what it held; deleting one is somebody's own act, performed on
a bottle they can see.

What that buys is one rule instead of two, and it costs rows -- a shelf that
collects anonymous bottles with a splash left in them. That is a thing
somebody can look at and throw away. The retired ones never were: they were
filtered out of every listing on the machine, which is how the count grew
unseen in the first place.

Two things follow that are easy to get wrong:

- **Loading refuses over a tagged vessel** (409). Saying what a tagged jug
  holds is an act about the jug, done in `VesselDialog` where the jug is
  what the screen is about. Without that rule the original bug is back.
  Loading over an *untagged* one is fine and always was -- it is how a bar
  with no reader works -- and the displaced bottle goes to the shelf.
- **The old workflow gets the model, not the machinery.** Every loaded pump
  has a vessel, including on the machine that tags nothing and counts
  nothing, and the dispensers page draws it: a bottle glyph and the
  ingredient in a badge, on every pump, with a grip. The alternative was a
  row naming an ingredient with no bottle anywhere near it, which is the old
  model drawn over the new one -- and a bottle nobody can pick up on a page
  whose whole idea is that bottles move.

  **Everything that needs a measurement still waits for one.** No bar, no
  millilitres, no fill buttons, no price: `levels.counting()` wants a
  capacity and returns `None` without one, and `isDescribed` in
  `lib/vessels.ts` gates the whole vessel block on the card. The same shape
  of rule as `showCost = priced > 0` on the orders page. A *figure* nobody
  has supplied hides itself.

  **The ∞ is the deliberate exception.** A pump carrying an unmeasured bottle
  draws one where its level bar would be, with a tooltip saying that giving
  the bottle a size starts the counting. A bar that never sees any of this
  otherwise has no way to learn it exists, and reading the release notes is
  not a plan. If a second exception ever seems necessary, the rule has
  stopped being a rule.

Watch the level trap when writing anything that creates a vessel: `level_for`
with a capacity and **no fill** returns `LEVEL_OUT`, not "unknown". Give a
vessel a size without filling it and you empty the menu on every pump at once.

That is not hypothetical. `_stand_on` lent a vessel the catalogue bottle's
size, so one click on the ingredient dropdown handed the pump a 750 ml bottle
holding nothing and took its drinks off the menu -- on a bar whose only crime
was typing a bottle size in to price a shot. **A size and a fill are one act
or neither**: `_lend_a_size` in `view/ws/pump.py` is the only place a
catalogue bottle reaches a vessel, it is called from the scan and nowhere
else, and the scan decides once whether it is filling so the two cannot
disagree.

## One word for the thing that holds liquid: vessel

`vessel` in the table, `Vessel` in the model and in the response, `/ws/vessels`
on the wire. It was five words at roughly one per layer -- vessel, container,
glass, jug, bottle -- and reading across any two of them was work.

**On screen it is still "glass", "bottle" and "Glassware"**, which are the
right words for a person and are not going to change. The rule is one word per
layer, not one word everywhere: code says vessel, a screen says what somebody
would say out loud.

Three seams where the old word survives on purpose:

- `nfc_glasses`, `guests_may_add_glasses`, `exact_glass_sizes` and the
  `sound_glass_*` options. They are rows in the `option` table and keys the
  browser reads, so renaming them is a migration for a word nobody sees.
- `Session.glass_capacity_ml`, which is a projection of `pour_ceiling()`
  rather than a column, and where `0` already means "no ceiling".
- `PourEntry.glass` and the welcome screen's copy. A drink goes into a glass.

One table means one projection and one listing. `_out` in `view/ws/vessel.py`
describes any vessel, and `GET /ws/vessels?scope=glassware|pump|shelf|all`
lists them -- there were two of each, they disagreed about a jug on the shelf,
and it fell between them: holding something, so not glassware, and on no pump,
so not a bottle either.

The split between the two view modules is what a vessel *is* against what is
in it. `vessel.py` owns entering, tagging, shaping, claiming and service;
`pump.py` owns loading, unloading, filling and what it holds. `pump.py` reads
`vessel.py`, never the other way round -- the three functions that need to go
back the other way import inside the function, and that is why.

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

### And the optimistic write is not type-checked

`setRows(prev => prev.map(r => r.id === n ? { ...r, vessel: v } : r))` is the
shape all of these take, and TypeScript does **not** check the key. Excess
property checking wants a fresh object literal in a contextually typed
position; a literal returned from a `.map` callback is neither, and
`{ ...r, container: v }` is a perfectly good `T & { container: … }`.

So when `container` became `vessel`, four of these went on setting a key
nothing reads -- through `tsc -b`, eslint and the whole suite. Nothing was
ever *wrong* on the screen, because the refetch still arrives and still puts
the right answer there. The page just went back to being slow, which is the
one symptom you cannot see on a fast machine and cannot fail a test on.

`lib/dispensers.ts` is the shape that does get checked: the edit is written
out as a declared `Partial<Row>` first, which is contextually typed, and then
spread. Keep new ones there and give them a test -- `standing`, `bare` and
`moved` each have one, and the mutation check is to spell the field the old
way and watch five of them fail.

Related, and the reason one of these looked like a frontend bug when it was
not: everything under `/ws/` sets `Cache-Control: no-store` in the
`after_request` hook in `bartendro/__init__.py`. None of these responses carry
an ETag or a Last-Modified, so without it a browser is left guessing how long
an answer is good for, and guessing wrong looks exactly the same as not
refreshing at all.

### The other screens read back on their own

Both habits above are still the rule, and they only ever fixed the screen the
write came from. The five that did not -- the menu on the counter, the board on
the wall, the tablet on the shelf -- went on drawing the old machine until
somebody walked over to each one.

`bartendro/changes.py` counts writes: one number, bumped by an `after_request`
hook for every successful non-GET under `/ws/`, so an endpoint added later is
carried without anybody remembering this exists. Screens hear it over
`/ws/changes` (server-sent events) and on the `/ws/status` poll they already
make, which is the fallback for a browser that cannot hold a stream. A screen
subscribes with one line:

```ts
useLiveRefresh(() => load(true));
```

Three things to know before touching it:

- **What changed is deliberately not said.** A topic per kind of thing means a
  decision at every write about which topics it touches, and that is the
  decision somebody eventually gets wrong. A screen re-reading what it already
  knows how to read costs one request and cannot be wrong.
- **Pass the guard on any page with an editor.** `useLiveRefresh(load, !draft)`
  -- a list refetching itself is harmless, a list refetching under somebody
  typing into a row of it is not. The deferred refresh fires when the dialog
  closes. The drinks, ingredients, glassware, people and dispensers pages all
  pass one; the option pages (Settings, Experience, Menu, Maintenance) are left
  out entirely, because a half-typed number in a `NumberRow` is exactly the
  state a refetch would throw away.
- **Different, not larger.** The count is in the server's memory, so a machine
  that restarts counts from zero. Anything comparing revisions with `>` leaves
  every screen in the building waiting for a number that is never coming --
  see `lib/changes.ts`, which is where that rule and its tests live.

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

## flake8: the errors are enforced, the noise is not

CI runs `flake8 --select=F ui` (bar the 2014 factory harness), which is
pyflakes: an undefined name, a test shadowed by another of the same name, an
unused import. The first two had shipped -- a `NameError` on the startup path
that exists to avoid a crash loop, and a test that had never run. An import
kept for its side effect says so with `# noqa: F401`; see `bartendro/__init__.py`.

Everything else is pre-existing style noise, `E501` and `E302` mostly. Compare
before and after rather than chasing the count to zero; the line length in
particular is not enforced anywhere.

## House style

Commit subjects are a short poetic line, and the body is prose explaining
*why*, not what changed -- `git log` is the reference. Comments follow the same
rule: they say what a reader could not work out from the code, which is usually
the alternative that was rejected and the reason.

### Copy on screen is the opposite of a comment

The same instinct that makes a good comment makes a bad tooltip. A comment
explains itself to somebody reading the code; an operator is reading a switch,
already knows what a bar is, and did not ask.

**A label says what the setting does. A hint only earns its place if the label
leaves a real question** -- a default, a gotcha, or an interaction with
something else on the page. "Skipped, it assumes 140 lb" earns it. "Guests say
who they are before the machine will pour", under a switch called *Require
login to dispense*, does not. Ten of the fifty-five hints on the admin pages
were the label said again; they are gone, and most of the rest lost a sentence.

Grep for both spellings when auditing these: `hint="..."` and `hint={...}`. The
longest one in the place was in the second form and survived a whole pass
because it was written as concatenated strings rather than a literal.

Two habits produce the bloat, and both are worth catching in review:

- **The setup sentence.** These arrive as "explanation, then the point" --
  "Sanity check on an ordinary pour, so a mistyped recipe cannot empty a bottle.
  Batch pours ignore it." Only the last clause was unguessable. Cut the setup;
  keep the fact. Most of the trims were exactly this.
- **The rationale that already exists.** If the tooltip argues for the design,
  the argument almost certainly appears verbatim in the comment above it. It
  belongs there, once.

Around 120 characters is where a tooltip stops being read. Anything longer is a
sign the option is named badly, not that it needs more words.

A fact two rows share belongs to the card, not to both of them -- "nothing is
sent to it" was in the email hint and the phone hint before it became one clause
in the card's subtitle. And where a card heading supplies the verb, the labels
under it can be bare nouns: *What a tag can be* -> "Glassware", "Wristbands"
reads fine, and a row that breaks the pattern is the one to fix.

Same rule for a setting's shape. Two booleans and a sentence about which wins
is three states pretending to be four; the sentence goes away when the control
can only be in one of them. See `ChoiceRow`.

A unit is not part of the label either. *Serving size (oz)* names the setting
and then describes the box under it; the box is already a box. The label stays
a name, the unit sits beside the input in muted text, and the `aria-label`
carries it -- `aria-label={`${label}, in ${units.unit}`}` -- because a screen
reader loses it otherwise. `NumberRow` takes a `unit` prop for this; the
hand-rolled inputs on the drinks, people, glasses and profile pages, and in
`VesselDialog`, `ShapeDialog`, `BottleDialog` and `NewBottleDialog`, all spell
it out the same way. The one
place `({units.unit})` still belongs is inside a value -- "Standard (5 oz)" on
a drink card is not a field.
