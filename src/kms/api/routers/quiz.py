# quiz.py
# POST /quiz endpoint
# Frågorna med facit och källor ut
# Kod: Engelska
# Kommentarer: Svenska

import random

from fastapi import APIRouter, Depends

from kms.api.dependencies import (
    CollectionDep,
    CourseTagsDep,
    EmbeddingClientDep,
    RerankerClientDep,
    SessionDep,
    require_api_key,
    require_known_courses,
)
from kms.api.schemas import QuizItem, QuizRequest, QuizResponse
from kms.generation.quiz import generate_quiz
from kms.retrieval.course_sources import find_course_sources

# Låset gäller varje endpoint i den här filen
router = APIRouter(dependencies=[Depends(require_api_key)])


@router.post("/quiz")
def quiz_endpoint(
    body: QuizRequest,
    session: SessionDep,
    openai_client: EmbeddingClientDep,
    collection: CollectionDep,
    rerank_client: RerankerClientDep,
    known_courses: CourseTagsDep,
) -> QuizResponse:
    """
    Writes a multi-choice quiz from ONE course, or from EVERY course.

    WITH a topic, the sources are found the same way as in /ask,
    WITHOUT a topic they are randomized chunks.

    The list of questions can be SHORTER than the count and empty
    when the course does not cover the topic.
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

    questions = generate_quiz(
        hits, count=body.count, language=body.language, topic=body.topic
    )
    return QuizResponse(
        course=body.course,
        topic=body.topic,
        questions=[
            QuizItem(
                question=q.question,
                # ett sample med k=4 ger alla fyra i en ny och random ordning sen
                options=random.sample([q.correct_answer, *q.wrong_answers], k=4),
                correct_answer=q.correct_answer,
                explanation=q.explanation,
                source=hits[q.source - 1],
            )
            for q in questions
        ],
    )
