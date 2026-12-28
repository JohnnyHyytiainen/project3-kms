# random_chunks.py - Quizets källor när användaren inte har valt något ämne
# Kod: Engelska
# Kommentarer: Svenska

"""
Sources for a quiz without a topic.
With no topic there is no text to embed,
so chunks are drawn at random from the course, straight from Postgres.
"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kms.db.models import Chunk, Course, Document, SourceFile
from kms.embedding.embed import course_tags_for
from kms.retrieval.search import SearchHit

# Många mindre chunks är rubriker och länklistor
MIN_CHARS = 200


def random_hits(course: str | None, count: int, *, session: Session) -> list[SearchHit]:
    """
    Draws up to count random chunks from the course material, with at least MIN_CHARS characters.
    None as course draws from every course.
    Exercise files are left out on purpose, they hold tasks to solve.
    So is the example data of the labs, like texts about animals.
    Transcripts are left to the quizzes with a topic,
    where the search picks the parts that match.

    Returns the same form as search(), ranked in the order they were drawn.
    """
    statement = (
        select(Chunk)
        .join(Chunk.document)
        .where(
            Document.source_type != "transcript",
            Document.filename.not_ilike("exercise%"),
            # kursernas exempeldata, som texter om djur, ligger i mappar som heter data
            ~Document.source_files.any(SourceFile.source_path.like("%/data/%")),
            Chunk.char_count >= MIN_CHARS,
        )
    )
    if course is not None:
        # Dokumenten som finns i kursen. Ett dokument med två filer i kursen räknas en gång
        document_ids = (
            select(SourceFile.document_id)
            .join(SourceFile.course)
            .where(Course.course_tag == course)
        )
        statement = statement.where(Chunk.document_id.in_(document_ids))
    # Postgres slumpar ordningen, limit tar de första
    chunks = session.execute(statement.order_by(func.random()).limit(count)).scalars()
    return [
        SearchHit(
            rank=rank,
            # Ingen fråga har ställts, då finns inget avstånd
            distance=None,
            text=chunk.content,
            document_id=chunk.document.id,
            chunk_index=chunk.chunk_index,
            filename=chunk.document.filename,
            source_type=chunk.document.source_type,
            courses=course_tags_for(chunk.document),
            source_location=chunk.source_location,
        )
        for rank, chunk in enumerate(chunks, start=1)
    ]
