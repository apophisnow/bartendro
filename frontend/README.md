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

Every call goes through [src/api.ts](src/api.ts), and every shape it returns is
declared in [src/types.ts](src/types.ts), written against the Flask endpoints in
[`../ui/bartendro/view/ws/`](../ui/bartendro/view/ws).

`API_BASE` is the empty string, so every request is relative. The same bundle
works behind the Vite dev proxy and behind nginx on the robot, with no
build-time switch and nothing to configure at runtime.

**`types.ts` is currently a hand transcription, and nothing checks it against
the server.** A field renamed in Flask fails at runtime, not at `tsc`. Until
that is replaced by types generated from the backend's OpenAPI spec, treat a
change on either side as a change to both — which is the whole reason this
lives in the same repo now.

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
  types.ts        The API contract as TypeScript, written by hand.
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
