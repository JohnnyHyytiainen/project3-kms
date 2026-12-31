# exam.py
# POST /exam endpoint
# Kod: Engelska
# Kommentarer: Svenska

from fastapi import APIRouter, Depends, HTTPException

from kms.api.dependencies import (
    CollectionDep,
    CourseTagsDep,
    EmbeddingClientDep,
    RerankerClientDep,
    SessionDep,
    require_api_key,
    require_known_courses,
)
from kms.api.schemas import (
    ExamGradeRequest,
    ExamQuestionRequest,
    ExamQuestionResponse,
)
from kms.generation.exam import (
    ExamGrade,
    generate_exam_grade,
    generate_exam_question,
)
from kms.retrieval.course_sources import find_course_sources
from kms.retrieval.source_chunk import get_source

# Låset gäller varje endpoint i den här filen
router = APIRouter(dependencies=[Depends(require_api_key)])
router = APIRouter(prefix="/exam", dependencies=[Depends(require_api_key)])


@router.post("/question", dependencies=[Depends(require_api_key)])
def exam_question_endpoint(
    body: ExamQuestionRequest,
    session: SessionDep,
    openai_client: EmbeddingClientDep,
    collection: CollectionDep,
    rerank_client: RerankerClientDep,
    known_courses: CourseTagsDep,
) -> ExamQuestionResponse:
    """
    Writes ONE open question from ONE course or from EVERY course,
    using the source it is built on.
    The sources are found the same way as in /quiz.
    """
    if body.course is not None:
        require_known_courses([body.course], known_courses)
    hits = find_course_sources(
        body.course,
        body.topic,
        session=session,
        openai_client=openai_client,
        collection=collection,
        rerank_client=rerank_client,
    )
    question = generate_exam_question(
        hits, language=body.language, topic=body.topic, history=body.history
    )
    if question is None:
        return ExamQuestionResponse(question=None, source=None)
    return ExamQuestionResponse(
        question=question.question, source=hits[question.source - 1]
    )


@router.post("/grade", dependencies=[Depends(require_api_key)])
def exam_grade_endpoint(body: ExamGradeRequest, session: SessionDep) -> ExamGrade:
    """
    Grades the students answer against the source of the question.
    The text of the source is read from Postgres.
    """
    hit = get_source(body.document_id, body.chunk_index, session=session)
    # Indexet kan ha byggts om mellan frågan och svaret
    if hit is None:
        raise HTTPException(status_code=404, detail="The source does not exist")
    return generate_exam_grade(
        hit, question=body.question, answer=body.answer, language=body.language
    )
