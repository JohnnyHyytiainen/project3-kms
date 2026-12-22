# test_random_chunks.py - Tester för de slumpade källorna i kms.retrieval.random_chunks
# Kod: Engelska
# Kommentarer: Svenska
#
# Villkoren sitter i SQL-frågan, därför körs den mot en riktig databas: SQLite i minnet.
#
# A1: Bara kursens slides och markdown med minst MIN_CHARS tecken kommer med.
# B1: count är ett tak, och träffarna numreras från 1.
# C1: Ett dokument med två filer i samma kurs ger varje chunk en gång.

import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session

from kms.db.models import Base, Chunk, Course, Document, DocumentStatus, SourceFile
from kms.retrieval.random_chunks import MIN_CHARS, random_hits


# chunks har en JSONB-kolumn, SQLite skapar den som JSON
@compiles(JSONB, "sqlite")
def jsonb_as_json(element, compiler, **kwargs):
    return "JSON"


@pytest.fixture
def session():
    """An empty SQLite database in memory with every table, one per test."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def add_document(session, filename, source_type, course, *, lengths, files=1):
    """One document in the course, with one chunk per length and one row per file on disk."""
    document = Document(
        filename=filename,
        source_type=source_type,
        status=DocumentStatus.EMBEDDED,
        file_hash=uuid.uuid4().hex,
    )
    document.source_files = [
        SourceFile(course=course, source_path=f"{uuid.uuid4()}/{filename}")
        for _ in range(files)
    ]
    document.chunks = [
        Chunk(
            chunk_index=index,
            content="Bella ".ljust(length, "."),
            char_count=length,
            vector_id=uuid.uuid4(),
        )
        for index, length in enumerate(lengths)
    ]
    session.add(document)


# A1:
def test_only_long_slides_and_markdown_from_the_course(session):
    python = Course(course_tag="python")
    ai_ops = Course(course_tag="ai_ops")
    # Gränsen: MIN_CHARS kommer med, ett tecken kortare faller bort
    add_document(
        session, "slides_bella.pdf", "pdf", python, lengths=[MIN_CHARS, MIN_CHARS - 1]
    )
    add_document(session, "README.md", "markdown", python, lengths=[500])
    # Allt nedanför ska väljas bort: transkript, övning och en annan kurs
    add_document(session, "bella_lesson.md", "transcript", python, lengths=[500])
    add_document(session, "Exercise_1.md", "markdown", python, lengths=[500])
    add_document(session, "slides_rabbits.pdf", "pdf", ai_ops, lengths=[500])
    session.commit()

    hits = random_hits("python", 20, session=session)

    assert sorted((hit.filename, len(hit.text)) for hit in hits) == [
        ("README.md", 500),
        ("slides_bella.pdf", MIN_CHARS),
    ]


# B1:
@pytest.mark.parametrize("count", [2, 3])
def test_count_is_the_limit_and_ranks_start_at_one(session, count):
    python = Course(course_tag="python")
    add_document(session, "slides_bella.pdf", "pdf", python, lengths=[300] * 6)
    session.commit()

    hits = random_hits("python", count, session=session)

    assert [hit.rank for hit in hits] == list(range(1, count + 1))


# C1:
def test_document_with_two_files_gives_each_chunk_once(session):
    python = Course(course_tag="python")
    add_document(
        session, "slides_bella.pdf", "pdf", python, lengths=[300, 400], files=2
    )
    session.commit()

    hits = random_hits("python", 20, session=session)

    assert sorted(hit.chunk_index for hit in hits) == [0, 1]
