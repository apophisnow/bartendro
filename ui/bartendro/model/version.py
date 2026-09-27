# -*- coding: utf-8 -*-
from bartendro import db
from sqlalchemy import Column, Integer

class DatabaseVersion(db.Model):
    """
    This table stores the version of the Bartendro database
    """

    __tablename__ = 'version'
    # No primary key, which is how the 2013 table was written and how every
    # machine still has it. The mapper needs one to tell rows apart, so it is
    # told which column to use rather than the table being given one.
    schema = Column(Integer)
    __mapper_args__ = {'primary_key': [schema]}

    query = db.session.query_property()
    
    def __init__(self, schema=1):
        self.schema = schema

    def update(self, schema):
        self.schema = schema

    def __repr__(self):
        return "<Version(schema %d)>" % (self.schema)
