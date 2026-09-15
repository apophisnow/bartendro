#!/usr/bin/env python
"""
Write openapi.json from the decorated endpoints.

    uv run scripts/gen-openapi.py                 # to ui/openapi.json
    uv run scripts/gen-openapi.py --check         # fail if it is out of date

The frontend generates its TypeScript from the output, so this file is the
join between the two halves and is committed. `--check` is what CI runs: it
fails when someone changes a response without regenerating, which is the drift
that used to reach the browser instead.

Importing the app is enough -- no server is started and no hardware is touched,
since BARTENDRO_SOFTWARE_ONLY is set before the import.
"""

import argparse
import json
import os
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
UI = REPO / "ui"
DEFAULT_OUT = UI / "openapi.json"

# Both must be set before bartendro is imported: the first keeps the driver
# away from a serial port that is not there, and the second puts the database
# somewhere disposable so generating a spec cannot touch a real one.
os.environ["BARTENDRO_SOFTWARE_ONLY"] = "1"
os.environ.setdefault("BARTENDRO_DISPENSER_MAP", os.devnull)

sys.path.insert(0, str(UI))


def build():
    from bartendro import app  # noqa: E402 -- must follow the environment above
    import bartendro.view.ws  # noqa: F401,E402 -- importing registers the routes
    from bartendro.spec import api  # noqa: E402

    # Rather than api.register(app), which would also serve the spec and a docs
    # UI from the robot. This only needs the url_map -- but spectree reaches it
    # through flask's current_app, so there has to be a context to reach it in.
    api.app = app
    with app.app_context():
        return api.spec


# Spectree's own models, which describe a 422 body rather than one of ours.
THEIR_MODELS = ("ValidationError", "ValidationErrorElement")


def _refs(node):
    """Every "#/components/schemas/X" name mentioned anywhere under `node`."""
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/components/schemas/"):
            yield ref.rsplit("/", 1)[1]
        for value in node.values():
            yield from _refs(value)
    elif isinstance(node, list):
        for value in node:
            yield from _refs(value)


def request_models(spec):
    """The schemas a caller sends, rather than ones it receives.

    Found by following every requestBody through to the models nested inside
    it, so OptionsPatch is recognised by way of OptionsSave. A model reachable
    from a request is left out of require_every_field below: a request field
    with a default is genuinely optional, which is the exact opposite of a
    response field with a default.

    A model used by both would come out of here as a request, which is the
    safe way round -- a caller guarding a field it did not need to is a
    nuisance, whereas trusting a field that is absent is a bug.
    """
    schemas = spec.get("components", {}).get("schemas", {})
    found = set()
    pending = [
        name
        for path in spec.get("paths", {}).values()
        for operation in path.values()
        for name in _refs(operation.get("requestBody") or {})
    ]
    while pending:
        name = pending.pop()
        if name in found:
            continue
        found.add(name)
        pending.extend(_refs(schemas.get(name, {})))
    return found


def require_every_field(spec):
    """Mark every property of our response models required.

    Pydantic writes out every field when it serialises -- a field with a
    default gets the default, and an Optional one gets null -- so a response
    always carries all of them. But a field with a default is left out of
    JSON Schema's `required`, and a `default_factory` does not even leave a
    `default` behind to infer from. Taken literally that made half the
    contract optional, and the frontend had to guard `drink.ingredients` and
    `report.drinks` against an absence the server cannot produce.

    Optionality that is real survives this: `Optional[int]` is `int | null`,
    which is a value, not a missing key.
    """
    skip = set(THEIR_MODELS) | request_models(spec)
    for name, schema in spec.get("components", {}).get("schemas", {}).items():
        if name in skip:
            continue
        properties = schema.get("properties")
        if properties:
            schema["required"] = sorted(properties)
    return spec


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-o", "--out", type=pathlib.Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit non-zero if the file on disk differs, and change nothing",
    )
    args = parser.parse_args()

    # sort_keys, so an unrelated change in how Flask orders its url_map does not
    # show up as a diff in a committed file.
    text = json.dumps(require_every_field(build()), indent=2, sort_keys=True) + "\n"

    if args.check:
        if not args.out.exists():
            print("%s does not exist -- run: uv run scripts/gen-openapi.py" % args.out)
            return 1
        if args.out.read_text() != text:
            print(
                "%s is out of date.\n"
                "An endpoint's response changed without the spec being regenerated, so\n"
                "the frontend's types now describe something the server does not send.\n"
                "Run: uv run scripts/gen-openapi.py && (cd frontend && npm run gen:api)"
                % args.out
            )
            return 1
        print("%s is up to date" % args.out.name)
        return 0

    args.out.write_text(text)
    paths = len(json.loads(text).get("paths", {}))
    print("wrote %s (%d paths)" % (args.out, paths))
    return 0


if __name__ == "__main__":
    sys.exit(main())
