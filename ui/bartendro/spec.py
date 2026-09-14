# -*- coding: utf-8 -*-
"""
The API contract, and the one place it is declared.

Endpoints carry `@api.validate(resp=Response(HTTP_200=SomeModel))`. That does
three jobs at once:

  - serialises the return value through the model, so what goes on the wire is
    the model rather than whatever dict the view happened to build;
  - refuses to answer if the two disagree, which turns a silent contract drift
    into a 500 the test suite sees;
  - records the shape, so scripts/gen-openapi.py can write openapi.json and the
    frontend generates its TypeScript from it.

Before this, frontend/src/types.ts was a hand transcription of what the views
appeared to return, and nothing checked it. Twice the UI shipped fields the
server did not have.

Nothing calls `api.register(app)`. Registering would serve the spec and a docs
UI from the robot itself -- more surface on a machine that sits on an open
network at a party, to say something a generated file already says. The
generator sets `api.app` by hand instead.
"""

from spectree import SpecTree


def _name(model):
    """`DispenserInfo`, not `DispenserInfo.3a64a9f`.

    Spectree hashes model names by default so that two same-named models in
    different modules cannot collide. Every model here lives in one module, so
    the hash buys nothing and costs readable TypeScript on the other side.
    """
    return model.__name__


def _nested_name(parent, child):
    """A model referenced by another keeps its own name, not a dotted path."""
    return child


api = SpecTree(
    "flask",
    title="Bartendro",
    version="1.0.0",
    description="The drink robot's HTTP API. Consumed by frontend/.",
    naming_strategy=_name,
    nested_naming_strategy=_nested_name,
    # Strict: a route appears in the spec only once it carries @api.validate.
    # That is what lets this be adopted a few endpoints at a time -- an
    # undecorated route is absent from the spec rather than in it and wrong.
    mode="strict",
)
