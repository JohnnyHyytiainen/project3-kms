# source_chunk.py - EN källa ur Postgres, förhörets rättning läser samma text som frågan byggdes på
# Kod: Engelska
# Kommentarer: Svenska

"""
Looks up one chunk by its document + its place in the document.
The page sends the two numbers back with the students answer,
+ the text to grade against comes from Postgres.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from kms.db.models import Chunk
from kms.embedding.embed import course_tags_for
from kms.retrieval.search import SearchHit


def get_source(
    document_id: int, chunk_index: int, *, session: Session
) -> SearchHit | None:
    """
    Returns the chunk in the same form as search() or None when it is missing.
    """
    # Paret är unikt i chunks (uq_chunks_document_id_chunk_index) med högst en rad
    statement = select(Chunk).where(
        Chunk.document_id == document_id, Chunk.chunk_index == chunk_index
    )
    chunk = session.execute(statement).scalar_one_or_none()
    if chunk is None:
        return None
    return SearchHit(
        rank=1,
        # Ingen fråga har ställts, inget avstånd finns
        distance=None,
        text=chunk.content,
        document_id=chunk.document.id,
        chunk_index=chunk.chunk_index,
        filename=chunk.document.filename,
        source_type=chunk.document.source_type,
        courses=course_tags_for(chunk.document),
        source_location=chunk.source_location,
    )
