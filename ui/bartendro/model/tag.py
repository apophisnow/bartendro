# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import (Boolean, CheckConstraint, Column, ForeignKey, Index,
                        Integer, UnicodeText, text)


class Tag(db.Model):
    """One NFC tag, and the one thing it stands for.

    A tag in the base of a glass, a tag in a wristband and a tag on a bottle
    are the same object to the reader -- a number it read off a chip -- and the
    difference is only what the bar has decided that number means. So the
    number lives here, once, and points at a glass, a person or a container.

    That is the whole reason for the table. Three tables each keeping their own
    uids would each be unique on their own and none of them would stop the same
    tag being a glass and a wristband at the same time, and which one a scan
    found would then depend on the order the code happened to look. Uniqueness
    has to be in one place to mean anything.

    Retired rather than deleted, like everything else a pour might point at: a
    band cut off at the end of a night, or a sticker peeled off a broken
    glass, stops answering without taking its history with it.
    """

    __tablename__ = 'tag'
    __table_args__ = (
        # Exactly one. A tag that is two of them is the ambiguity this table
        # exists to prevent, and one that is none is a number with no meaning.
        # Written as a sum rather than as `!=` because there are three of them
        # now and inequality only ever compared two.
        CheckConstraint('(glass_id IS NOT NULL) + (user_id IS NOT NULL)'
                        ' + (container_id IS NOT NULL) = 1',
                        name='tag_is_one_thing'),
        # One live tag per number. Retired rows keep theirs and stop competing
        # for it, which is what lets a sticker be entered again after the band
        # it was on was cut off -- and what stops `tag_for` believing a number
        # is free while the database says it is taken. See migration 0021.
        Index('tag_uid_live_undx', 'uid', unique=True,
              sqlite_where=text('retired = 0')),
    )

    id = Column(Integer, primary_key=True)
    #: As the reader reports it, uppercase hex without separators. Unique
    #: among tags that still answer; see the index above.
    uid = Column(UnicodeText, nullable=False)
    #: The glass it is stuck to. At most one tag per glass, which the unique
    #: index below enforces -- a glass with two tags is two glasses.
    glass_id = Column(Integer, ForeignKey('glass.id'), nullable=True,
                      unique=True)
    #: Whose wristband it is. Deliberately not unique: bands are lost, cut off
    #: and replaced, and somebody who has been given three over a season is
    #: still one person.
    user_id = Column(Integer, ForeignKey('user.id'), nullable=True)
    #: The vessel it is stuck to. One tag per container, as with a glass: a
    #: bottle with two tags is two bottles.
    container_id = Column(Integer, ForeignKey('container.id'), nullable=True,
                          unique=True)
    #: Stops answering, keeps its history.
    retired = Column(Boolean, nullable=False, default=False)
    created_at = Column(Integer, nullable=False, default=0)

    query = db.session.query_property()

    def __init__(self, uid='', glass_id=None, user_id=None, container_id=None,
                 created_at=0):
        self.uid = uid
        self.glass_id = glass_id
        self.user_id = user_id
        self.container_id = container_id
        self.retired = False
        self.created_at = created_at

    @property
    def is_band(self):
        return self.user_id is not None

    @property
    def is_container(self):
        return self.container_id is not None

    def __repr__(self):
        if self.is_band:
            what = 'user %s' % self.user_id
        elif self.is_container:
            what = 'container %s' % self.container_id
        else:
            what = 'glass %s' % self.glass_id
        return "<Tag(%s,'%s',%s)>" % (self.id or -1, self.uid, what)
