# conftest.py - Databasen i minnet för testerna i retrieval/
# Kod: Engelska
# Kommentarer: Svenska
#
# Används av test_random_chunks.py + test_source_chunk.py, deras villkor sitter i SQL-frågan.

import pytest
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session

from kms.db.models import Base


# chunks har en JSONB-kolumn, SQLite skapar den som JSON
@compiles(JSONB, "sqlite")
def jsonb_as_json(element, compiler, **kwargs):
    return "JSON"


@pytest.fixture
def session():
    """
    An empty SQLite DB in memory with every table, one per test.
    """
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()
