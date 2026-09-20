# -*- coding: utf-8 -*-
"""Renaming and re-filing one ingredient.

What the tidy-names panel does, a row at a time.
"""


def get(id):
    from bartendro import db
    from bartendro.model.ingredient import Ingredient

    db.session.expire_all()
    return db.session.get(Ingredient, id)


def save(client, payload):
    res = client.post('/ws/ingredients/save', json=payload)
    return res.status_code, res.get_json()


def test_a_sort_key_becomes_a_name_and_a_place(tree):
    # "Citrus Vodka, Absolut Citron" written the way it is spoken, and filed.
    code, _ = save(tree, {"id": 13, "name": "Absolut Citron Citrus Vodka",
                          "brand": "Absolut", "desc": "", "abv": 40, "character": 1,
                          "parent_id": 12})
    assert code == 200
    assert get(13).name == "Absolut Citron Citrus Vodka"
    assert get(13).parent_id == 12


def test_a_category_can_be_created_and_filed_under_in_two_writes(tree):
    code, created = save(tree, {"name": "Vermouth", "desc": "", "brand": "",
                                "abv": 0, "character": 0})
    assert code == 200
    new_id = created['id']

    code, _ = save(tree, {"id": 11, "name": "Sweet Vermouth", "desc": "", "brand": "",
                          "abv": 16, "character": 1, "parent_id": new_id})
    assert code == 200
    assert get(11).parent_id == new_id


def test_the_whole_row_has_to_be_sent(tree):
    """An absent brand or description is stored as an empty one, not left alone.

    Pinned because it is a trap rather than a decision: every caller has to
    send the fields it does not mean to change.
    """
    save(tree, {"id": 3, "name": "Eagle Rare", "brand": "Buffalo Trace",
                "desc": "A bourbon", "abv": 45, "character": 1})
    assert (get(3).brand, get(3).desc) == ("Buffalo Trace", "A bourbon")

    save(tree, {"id": 3, "name": "Eagle Rare 10 Year"})
    assert (get(3).brand, get(3).desc) == ("", ""), "omitted fields are wiped"


def test_pictures_survive_a_rename(tree):
    from bartendro import db

    item = get(3)
    item.image_light = '/static/ingredients/3-light.jpg'
    db.session.commit()

    save(tree, {"id": 3, "name": "Eagle Rare 10 Year", "brand": "", "desc": "",
                "abv": 45, "character": 1, "image_light": '/static/ingredients/3-light.jpg',
                "image_dark": ""})
    assert get(3).image_light == '/static/ingredients/3-light.jpg'


def test_filing_under_an_ingredient_that_does_not_exist_is_refused(tree):
    code, _ = save(tree, {"id": 5, "name": "Rye", "brand": "", "desc": "",
                          "abv": 45, "character": 1, "parent_id": 999999})
    assert code == 400


def test_a_garnish_is_always_added_by_hand(tree):
    """Not a default the form fills in: a fact the row has to hold on its own.

    Kept true at the point of writing so no read path has to remember the
    exception -- the mixer asks whether something is external and gets the
    right answer without knowing what a garnish is.
    """
    from bartendro.model.ingredient import TYPE_GARNISH

    code, _ = save(tree, {"id": 11, "name": "Lime Wheel", "brand": "", "desc": "",
                          "abv": 0, "character": 0, "type": TYPE_GARNISH,
                          "external": False})
    assert code == 200
    assert get(11).external is True


def test_anything_else_keeps_the_answer_it_was_given(tree):
    """A sweet liqueur, which is the pair of facts that could not both be told.

    Its strength is in `abv` and its flavour in `character`, and neither says
    anything about who pours it -- so `external` is left exactly as sent.
    """
    from bartendro.model.ingredient import CHARACTER_SWEET

    save(tree, {"id": 11, "name": "Chartreuse", "brand": "", "desc": "", "abv": 55,
                "character": CHARACTER_SWEET, "external": True})
    assert get(11).external is True

    save(tree, {"id": 11, "name": "Chartreuse", "brand": "", "desc": "", "abv": 55,
                "character": CHARACTER_SWEET, "external": False})
    assert get(11).external is False
