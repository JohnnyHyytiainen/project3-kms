# test_course_sources.py
# Test för källorna till quiz och förhör i kms.retrieval.course_sources
# Kod: Engelska
# Kommentarer: Svenska
#
# Vägen med ett ämne ska testas genom endpointsen i api/test_api.py.
#
# A1: Utan ämne kommer källorna bara ur den valda kursen.

import uuid

import pytest

from kms.db.models import Chunk, Course, Document, DocumentStatus, SourceFile
from kms.retrieval.course_sources import find_course_sources


def add_slides(session, filename, course_tag):
    """
    One pdf with one chunk, in a course of its own.
    """
    document = Document(
        filename=filename,
        source_type="pdf",
        status=DocumentStatus.EMBEDDED,
        file_hash=uuid.uuid4().hex,
    )
    document.source_files = [
        SourceFile(
            course=Course(course_tag=course_tag), source_path=f"lesson/{filename}"
        )
    ]
    document.chunks = [
        Chunk(
            chunk_index=0,
            content="Bella ".ljust(300, "."),
            char_count=300,
            vector_id=uuid.uuid4(),
        )
    ]
    session.add(document)


# A1:
@pytest.mark.parametrize(
    ("course", "expected"),
    [("python", "slides_bella.pdf"), ("ai_ops", "slides_rabbits.pdf")],
)
def test_without_topic_the_sources_come_from_the_course(session, course, expected):
    add_slides(session, "slides_bella.pdf", "python")
    add_slides(session, "slides_rabbits.pdf", "ai_ops")
    session.commit()

    # Klienterna är None: utan ämne anropas varken Chroma eller Grunden
    hits = find_course_sources(
        course,
        None,
        session=session,
        openai_client=None,
        collection=None,
        rerank_client=None,
    )

    assert [hit.filename for hit in hits] == [expected]
