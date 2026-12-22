# exam.py
# Förhöret: formen på frågan, agenten som skriver den + frågan från den
# Kod: Engelska
# Kommentarer: Svenska

from pydantic import BaseModel, Field
from pydantic_ai import Agent, NativeOutput

from kms.config import settings
from kms.generation.agent import build_answer_model
from kms.generation.exam_instructions import (
    EXAM_GRADE_INSTRUCTIONS,
    EXAM_QUESTION_INSTRUCTIONS,
    ExamTurn,
    Verdict,
    build_grade_prompt,
    build_question_prompt,
)
from kms.retrieval.search import SearchHit


# ===== 1: Formen på frågan och på HELA svaret från modellen =====
class ExamQuestion(BaseModel):
    question: str
    source: int = Field(ge=1, description="Number of the source the question uses")


class ExamQuestionReply(BaseModel):
    # Max en fråga, empty list när sources inte täcker ämnet, likadant mönster som Quiz använder
    questions: list[ExamQuestion] = Field(max_length=1)


# ===== 2: Agenten som skriver frågan =====
# Samma modell från Grunden som quiz_agent, med egen instruktion + form på svaret
question_agent = Agent(
    build_answer_model(
        base_url=settings.ANSWER_BASE_URL,
        api_key=settings.ANSWER_API_KEY,
        model_name=settings.ANSWER_MODEL,
    ),
    instructions=EXAM_QUESTION_INSTRUCTIONS,
    output_type=NativeOutput(ExamQuestionReply),
)


# ===== 3: Frågan =====
def generate_exam_question(
    hits: list[SearchHit],
    *,
    language: str,
    topic: str | None = None,
    history: list[ExamTurn] | None = None,
) -> ExamQuestion | None:
    """
    Sends the sources and the earlier turns to the question agent
    and returns one open question.

    None when the sources do not cover the topic, or when the question
    points at a source that is missing from hits.

    Tests swap the model with question_agent.override(model=..) and NEVER call Grunden.
    """
    result = question_agent.run_sync(
        build_question_prompt(hits, language=language, topic=topic, history=history)
    )
    # Formen känner ej till antalet källor, likadan kontroll som i generate_quiz()
    questions = [q for q in result.output.questions if q.source <= len(hits)]
    return questions[0] if questions else None


# ===== 4: Formen på själva rättningen =====
class ExamGrade(BaseModel):
    # Själva ordningen styr - modellen skriver bedömning först och SEN rättar den
    feedback: str
    verdict: Verdict


# ===== 5: Agenten som rättar "provet" =====
grade_agent = Agent(
    build_answer_model(
        base_url=settings.ANSWER_BASE_URL,
        api_key=settings.ANSWER_API_KEY,
        model_name=settings.ANSWER_MODEL,
    ),
    instructions=EXAM_GRADE_INSTRUCTIONS,
    output_type=NativeOutput(ExamGrade),
)


# ====== 6: Rättningen =====
def generate_exam_grade(
    hit: SearchHit, *, question: str, answer: str, language: str
) -> ExamGrade:
    """
    Sends the source, the question and the students answer to the grading agent,
    returns the feedback with its verdict.

    Tests swap out the model with grade_agent.override(model=..) + NEVER call Grunden.
    """
    result = grade_agent.run_sync(
        build_grade_prompt(hit, question=question, answer=answer, language=language)
    )
    return result.output
