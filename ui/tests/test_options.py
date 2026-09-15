# -*- coding: utf-8 -*-
"""The settings, and the two lists that have to agree about them.

A setting exists twice: as a field on `SystemOptions`, which is what the API
hands out and what the generated TypeScript is built from, and as an entry in
`bartendro_options`, which is the default a machine starts life with. Adding
one to a single list is the easy mistake, and neither half complains -- the
option simply reads back as whatever pydantic invents, or is stored and never
shown. This is here so that mistake fails a build instead of a party.
"""

from bartendro.options import bartendro_options
from bartendro.schema import SystemOptions


def test_every_setting_has_a_default():
    missing = set(SystemOptions.model_fields) - set(bartendro_options)
    assert not missing, (
        "these settings are in SystemOptions but have no default in "
        "bartendro_options, so a fresh machine has no value for them: %s"
        % sorted(missing))


def test_every_default_is_a_setting():
    unreachable = set(bartendro_options) - set(SystemOptions.model_fields)
    assert not unreachable, (
        "these defaults are stored but are in no response model, so nothing "
        "can read them back: %s" % sorted(unreachable))


def test_defaults_agree_on_the_value():
    """The two lists must not merely both know a setting -- they must agree.

    A machine that has never had the setting changed reads the stored default;
    one whose row is missing falls back to the model's. Different values there
    means the same machine answers differently depending on which.
    """
    differing = {
        name: (bartendro_options[name], field.default)
        for name, field in SystemOptions.model_fields.items()
        if name in bartendro_options and bartendro_options[name] != field.default
    }
    assert not differing, (
        "stored default != model default for: %s" % differing)


def test_the_advanced_tools_are_off_to_begin_with():
    """Settings pages fill up with things nobody came for.

    Named rather than left to the pair of tests above, because the value is
    the point: this decides whether a set-up tool sits in front of everybody
    running a bar for the rest of the machine's life.
    """
    assert bartendro_options['show_advanced_tools'] is False
    assert SystemOptions.model_fields['show_advanced_tools'].default is False

