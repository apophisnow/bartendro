# -*- coding: utf-8 -*-
"""Names that can be said in full or in brief.

A recipe has room to say "Lemon Juice"; a badge on a drink card does not, and
"Lemon" is the same thing to a reader. Which word can go is not something a
rule can work out -- dropping "Juice" from "Lemon Juice" is fine and dropping
"Syrup" from "Simple Syrup" leaves nonsense -- so the person naming it says,
by putting the optional part in braces:

    Lemon {Juice}    ->  "Lemon Juice" in full, "Lemon" in brief
    Simple Syrup     ->  "Simple Syrup" either way

Kept as one stored string rather than two columns. Two would be two things to
change and one of them would be forgotten; here the full form is the stored
name with the braces taken out, so they cannot drift apart.

Braces never leave the server: every payload carries the forms already worked
out, and only the editor sees the version with them in.
"""
import re

BRACKETED = re.compile(r"\s*\{[^{}]*\}")
BRACES = re.compile(r"[{}]")
SPACES = re.compile(r"\s+")


def _tidy(text):
    return SPACES.sub(" ", text or "").strip()


def full(name):
    """Everything, braces removed: "Lemon {Juice}" -> "Lemon Juice"."""
    return _tidy(BRACES.sub("", name or ""))


def short(name):
    """The part that has to be there: "Lemon {Juice}" -> "Lemon".

    A name that is entirely optional keeps all of it, since a blank label
    helps nobody.
    """
    # Complete pairs come out; a stray brace from half-finished typing is
    # simply removed, so a name never shows punctuation nobody meant.
    return _tidy(BRACES.sub("", BRACKETED.sub("", name or ""))) or full(name)


def has_short_form(name):
    """Whether the two forms actually differ."""
    return short(name) != full(name)
