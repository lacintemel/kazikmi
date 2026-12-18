"""Core tables for the market index publisher and quote reader."""

from kazikmi.db.index_schema_v1 import index_tables
from kazikmi.models import Base

indices, segments, history, current = index_tables(Base.metadata)
