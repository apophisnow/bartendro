# -*- coding: utf-8 -*-
"""The endpoint one drag in the ingredient tree writes through."""


def get(id):
    from bartendro import db
    from bartendro.model.ingredient import Ingredient

    db.session.expire_all()
    return db.session.get(Ingredient, id)


def post(client, rows):
    res = client.post('/ws/ingredients/bulk', json=rows)
    return res.status_code, res.get_data(as_text=True).strip()


def test_a_move_and_its_renumbering_land_together(tree):
    code, _ = post(tree, [{"id": 5, "parent_id": 2, "substitute_rank": 2},
                          {"id": 3, "substitute_rank": 1}])
    assert code == 200
    assert (get(5).parent_id, get(5).substitute_rank) == (2, 2)
    assert get(3).substitute_rank == 1


def test_a_loop_split_across_two_rows_is_refused(tree):
    # Neither row is a loop against the stored tree; together they are.
    code, body = post(tree, [{"id": 2, "parent_id": 5}, {"id": 5, "parent_id": 2}])
    assert code == 400
    assert 'inside it' in body
    assert get(2).parent_id == 1, "nothing may be written when the set is refused"
    assert get(5).parent_id == 1


def test_nothing_may_be_filed_under_itself(tree):
    code, _ = post(tree, [{"id": 2, "parent_id": 2}])
    assert code == 400


def test_a_bottle_cannot_hold_things(tree):
    code, body = post(tree, [{"id": 5, "parent_id": 3}])
    assert code == 400
    assert 'not a category' in body


def test_but_the_same_gesture_may_promote_it(tree):
    # Dropping a row onto a bottle promotes the target and files the row under
    # it at once; the promotion counts even though it is not yet written.
    code, _ = post(tree, [{"id": 3, "is_category": True},
                          {"id": 5, "parent_id": 3, "substitute_rank": 0}])
    assert code == 200
    assert get(3).is_category is True
    assert get(5).parent_id == 3


def test_a_category_holding_things_cannot_stop_being_one(tree):
    code, body = post(tree, [{"id": 2, "is_category": False}])
    assert code == 400
    assert 'Eagle Rare' in body


def test_an_emptied_category_may_stop_being_one(tree):
    code, _ = post(tree, [{"id": 3, "parent_id": 1}, {"id": 4, "parent_id": 1},
                          {"id": 2, "is_category": False}])
    assert code == 200
    assert get(2).is_category is False


def test_an_unknown_id_takes_the_whole_request_down(tree):
    code, _ = post(tree, [{"id": 5, "parent_id": 2}, {"id": 999999, "parent_id": 2}])
    assert code == 400
    assert get(5).parent_id == 1, "its companion must not have been half-applied"


def test_a_list_is_required(tree):
    assert post(tree, {"id": 5})[0] == 400


def test_an_empty_request_is_harmless(tree):
    assert post(tree, [])[0] == 200


def test_absent_fields_are_left_alone(tree):
    post(tree, [{"id": 3, "substitute_rank": 7}])
    assert get(3).parent_id == 2 and get(3).can_substitute is True


class TestTheEdgeThatBlocksSubstitution:
    """What the link button on a row writes, and what it does to pouring."""

    def reaches(self, id, name):
        from bartendro import substitution
        return name in [i.name for i in substitution.candidates(get(id))]

    def test_a_cut_edge_hides_the_whole_branch_from_above(self, tree):
        assert self.reaches(12, 'Absolut Citron'), "its own category still reaches it"
        assert not self.reaches(10, 'Absolut Citron'), "but plain vodka does not"

    def test_the_cut_can_be_restored(self, tree):
        assert post(tree, [{"id": 12, "can_substitute": True}])[0] == 200
        assert self.reaches(10, 'Absolut Citron')

    def test_and_made(self, tree):
        assert self.reaches(1, 'Eagle Rare')
        assert post(tree, [{"id": 2, "can_substitute": False}])[0] == 200
        assert not self.reaches(1, 'Eagle Rare'), "the bourbons go with Bourbon"
