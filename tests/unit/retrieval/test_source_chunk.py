# test_source_chunk.py - Tester för uppslaget av EN källa i kms.retrieval.source_chunk
# Kod: Engelska
# Kommentarer: Svenska
#
# Villkoren sitter i SQL queryn, fixturen session ur conftest.py ger en in memory DB.
#
# A1: Dokumentet OCH platsen avgör vilken chunk som kommer tillbaka, två dokument har samma platser.
# B1: En chunk som saknas ger None.

import uuid

import pytest

from kms.db.models import Chunk, Course, Document, DocumentStatus, SourceFile
from kms.retrieval.source_chunk import get_source


@pytest.fixture
def bella_documents(session):
    """
    Two documents about Bella with two chunks each, chunk_index 0 and 1 in both.
    """
    course = Course(course_tag="python")
    documents = [
        Document(
            filename=filename,
            source_type="pdf",
            status=DocumentStatus.EMBEDDED,
            file_hash=uuid.uuid4().hex,
            source_files=[SourceFile(course=course, source_path=filename)],
            chunks=[
                Chunk(
                    chunk_index=index,
                    content=f"{filename} part {index}",
                    char_count=20,
                    vector_id=uuid.uuid4(),
                    source_location={"page": index + 1},
                )
                for index in range(2)
            ],
        )
        for filename in ("bella_plans.pdf", "bella_army.pdf")
    ]
    session.add_all(documents)
    session.commit()
    return documents


# A1:
@pytest.mark.parametrize(("number", "chunk_index"), [(0, 1), (1, 0)])
def test_document_and_index_pick_the_chunk(
    session, bella_documents, number, chunk_index
):
    document = bella_documents[number]

    hit = get_source(document.id, chunk_index, session=session)

    assert hit.text == f"{document.filename} part {chunk_index}"
    assert (hit.document_id, hit.chunk_index) == (document.id, chunk_index)
    assert (hit.filename, hit.source_type) == (document.filename, "pdf")
    assert hit.courses == ["python"]
    assert hit.source_location == {"page": chunk_index + 1}


# B1:
def test_missing_chunk_gives_none(session, bella_documents):
    assert get_source(bella_documents[0].id, 7, session=session) is None
