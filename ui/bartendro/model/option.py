# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import Column, Integer, UnicodeText, Index


class Option(db.Model):
    """
    Configuration options for Bartendro
    """

    __tablename__ = 'option'
    id = Column(Integer, primary_key=True)
    #: Unique, which it was not for a long time -- see migration 0027. The two
    #: halves of the machine disagreed about which copy of a duplicated key was
    #: real: `load_options` walks every row and the last one wins, while a save
    #: reaches for the first. A setting with two rows could not be changed, and
    #: nothing said so.
    key = Column(UnicodeText, nullable=False)
    value = Column(UnicodeText)

    query = db.session.query_property()

    def __init__(self, key='', value=''):
        self.key = key
        self.value = value

    def __repr__(self):
        return "<Option('%s','%s'='%s')>" % (self.id, self.key, self.value)


Index('options_key_undx', Option.key, unique=True)
