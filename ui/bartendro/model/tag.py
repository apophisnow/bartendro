# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import (Boolean, CheckConstraint, Column, ForeignKey, Index,
                        Integer, UnicodeText, UniqueConstraint, text)


class Tag(db.Model):
    """One NFC tag, and the one thing it stands for.

    A tag in the base of a glass and a tag in a wristband are the same object
    to the reader -- a number it read off a chip -- and the difference is only
    what the bar has decided that number means. So the number lives here, once,
    and points at a vessel or at a person.

    That is the whole reason for the table. Two tables each keeping their own
    uids would each be unique on their own and neither would stop the same tag
    being a glass and a wristband at the same time, and which one a scan found
    would then depend on the order the code happened to look. Uniqueness has to
    be in one place to mean anything.

    There was a third target, `container_id`, for a tag on a bottle. Vessels on
    pumps are `vessel` rows now -- see model/vessel.py -- so a tag on a jug is a
    tag on a vessel, and this goes back to the two it started with.

    Retired rather than deleted, like everything else a pour might point at: a
    band cut off at the end of a night, or a sticker peeled off a broken
    glass, stops answering without taking its history with it.
    """

    __tablename__ = 'tag'
    __table_args__ = (
        # Exactly one. A tag that is both is the ambiguity this table exists
        # to prevent, and one that is neither is a number with no meaning.
        # Still written as a sum rather than as `!=`: it read as a sum while
        # there were three targets, and a rule that changes shape whenever a
        # target is added or removed is a rule somebody gets wrong.
        CheckConstraint('(vessel_id IS NOT NULL) + (user_id IS NOT NULL) = 1',
                        name='tag_is_one_thing'),
        # One live tag per number. Retired rows keep theirs and stop competing
        # for it, which is what lets a sticker be entered again after the band
        # it was on was cut off -- and what stops `tag_for` believing a number
        # is free while the database says it is taken.
        #
        # Partial, and reflection cannot see the WHERE clause -- so any batch
        # rebuild of this table has to describe the index by hand or quietly
        # drop it, along with the check above. `0001` creates both.
        Index('tag_uid_live_undx', 'uid', unique=True,
              sqlite_where=text('retired = 0')),
        UniqueConstraint('vessel_id', name='tag_vessel_undx'),
    )

    id = Column(Integer, primary_key=True)
    #: As the reader reports it, uppercase hex without separators. Unique
    #: among tags that still answer; see the index above.
    uid = Column(UnicodeText, nullable=False)
    #: The vessel it is stuck to -- a glass, or a jug standing on a pump. At
    #: most one tag per vessel, which the unique index below enforces: a glass
    #: with two tags is two glasses.
    vessel_id = Column(Integer, ForeignKey('vessel.id'), nullable=True)
    #: Whose wristband it is. Deliberately not unique: bands are lost, cut off
    #: and replaced, and somebody who has been given three over a season is
    #: still one person.
    user_id = Column(Integer, ForeignKey('user.id'), nullable=True)
    #: Stops answering, keeps its history.
    retired = Column(Boolean, nullable=False, default=False, server_default='0')
    created_at = Column(Integer, nullable=False, default=0, server_default='0')

    query = db.session.query_property()

    def __init__(self, uid='', vessel_id=None, user_id=None, created_at=0):
        self.uid = uid
        self.vessel_id = vessel_id
        self.user_id = user_id
        self.retired = False
        self.created_at = created_at

    @property
    def is_band(self):
        return self.user_id is not None

    def __repr__(self):
        what = ('user %s' % self.user_id if self.is_band
                else 'vessel %s' % self.vessel_id)
        return "<Tag(%s,'%s',%s)>" % (self.id or -1, self.uid, what)
