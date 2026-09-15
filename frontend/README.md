# frontend

The web interface: a React app that talks to the Flask server in [`../ui`](../ui)
over the `/ws/*` JSON API, and replaces the Jinja pages the original shipped
with.

It serves two audiences from one bundle. The front page is a kiosk — a guest
walks up to a tablet and picks a drink. Everything under `/admin` is the bar
staff's: what is loaded in which pump, the recipes, the network, the logs.

## Running it

From the repo root, both halves at once:

```sh
./scripts/dev.sh
```

That starts Flask with `--software-only` (simulated pumps, nothing to wire up)
and Vite in front of it on <http://localhost:5173>. Ctrl-C stops both.

To point the UI at a real machine instead of a local backend:

```sh
npm install
BARTENDRO=http://bartendro.local npm run dev   # robot on your network
BARTENDRO=http://10.0.0.1 npm run dev          # joined to the robot's own AP
```

Only three things are proxied ([vite.config.ts](vite.config.ts)): `/ws`,
`/static` (uploaded drink photos, served by Flask), and the two auth routes
`/admin/login` and `/admin/logout`. Everything else under `/admin` is a
client-side route — proxying all of it would 404 on a refresh or a pasted link,
since Flask has no such routes.

### Commands

|                  |                                                        |
| ---------------- | ------------------------------------------------------ |
| `npm run dev`    | Dev server with HMR.                                   |
| `npm run build`  | Typecheck (`tsc -b`) then build to `dist/`.            |
| `npm test`       | Vitest, once. `npm run test:watch` to leave it running. |
| `npm run lint`   | ESLint.                                                |
| `npm run format` | Prettier over everything. `format:check` to just ask.  |

## The API contract

Both halves — what the machine answers with, and what it accepts — are
**generated, not written**. The chain runs one way:

```
ui/bartendro/schema.py     pydantic models -- the single source of truth
  -> ui/openapi.json       uv run scripts/gen-openapi.py
  -> src/schema.d.ts       npm run gen:api
  -> src/types.ts          readable names for the above
```

The endpoints take their bodies _through_ those models and serialise their
answers _through_ them, so neither side can disagree with the spec: a response
that has drifted fails rather than quietly sending something else, and a body
that is not the shape described never reaches the view. CI then checks the
committed `openapi.json` and `schema.d.ts` are current, so a shape that changes
without being regenerated fails the build instead of the browser.

After changing a shape:

```sh
cd .. && uv run scripts/gen-openapi.py && cd frontend && npm run gen:api
```

[src/types.ts](src/types.ts) is names for the generated shapes and nothing else,
apart from a couple of things that never cross the wire. Every call still goes
through [src/api.ts](src/api.ts).

Requests and responses are shaped the opposite way round, deliberately. A
response carries every field, because pydantic writes them all — so the
generated type has no optional properties, and nothing has to be guarded
against an absence the machine cannot produce. A request field with a default
is genuinely optional, because a caller may leave it out; leaving it out means
"do not change this", which is why a partial save of the options table cannot
clobber the wifi settings. Where a screen holds a complete one of something the
wire will accept in pieces — the recipe editor, say — `types.ts` names that
with `Required<...>`.

`API_BASE` is the empty string, so every request is relative. The same bundle
works behind the Vite dev proxy and behind nginx on the robot, with no
build-time switch and nothing to configure at runtime.

Two conventions hold across the API. Every `/ws/` endpoint answers with JSON,
never a bare string. And real failures are HTTP status codes — 400 for a bad
ask, 401 for logged out, 422 for a body that is not the shape the contract
describes, 503 for busy, 500 for broken — while something that can fail without
being an error, such as a pump that will not answer a ping, comes back as
`{ok: false, message}` at 200.

400 and 422 are worth keeping apart. A 400 means the machine understood the ask
and refuses it — an ingredient it does not have, a drink over the limit — and
carries a sentence worth showing someone. A 422 means the request was never the
shape the contract describes, and carries pydantic's account of which field was
wrong; a client generated from that same contract cannot produce one.


## Deploying

There is no deploy step here; `../scripts/deploy.sh` does both halves.

```sh
cd .. && ./scripts/deploy.sh --ui     # build here, rsync to /opt/bartendro/www
```

The build runs on your laptop — the Pi has no Node, and `frontend/` is excluded
from the source that goes to the robot. Only `dist/` is copied, into `www/`,
where nginx serves it straight off disk.

## Layout

```
src/
  api.ts          Every call to the backend, in one file.
  schema.d.ts     Generated from ../ui/openapi.json. Do not edit.
  types.ts        Readable names for the generated shapes.
  formula.ts      Recipe arithmetic: parts -> ml, strength, sizing.
  main.tsx        Routes. Admin pages are lazy so the kiosk never loads them.
  pages/          One file per screen. pages/admin/ is the staff side.
  components/     Shared pieces. components/ui/ is shadcn, mostly untouched.
  context/        Auth, theme, machine status, display options.
  hooks/          useLiveOptions -- reads and writes the options table.
  lib/            Logic with no React in it, and its tests.
```

Anything in `lib/` is plain functions and is unit tested. Components are not,
by design: the parts worth testing were moved out into `lib/` and `formula.ts`
instead.

## Conventions

- Prettier with `printWidth: 100`. Run `npm run format` before committing.
- `@/` resolves to `src/`.
- Comments say **why**, not what. The tricky parts here are all about the
  machine — a pump that answers but has no bottle, a pour that holds an HTTP
  request open for three minutes — and that context is not recoverable from
  the code.
