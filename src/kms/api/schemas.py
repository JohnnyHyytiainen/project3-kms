# schemas.py
# Kod: Engelska
# Kommentarer: Svenska

from typing import Literal

from pydantic import BaseModel, Field

from kms.generation.exam_instructions import ExamTurn
from kms.retrieval.rerank import RerankedHit
from kms.retrieval.search import SearchHit

# Språk är begränsat till Svenska + Engelska först
Language = Literal["Swedish", "English"]


# ===== Formerna på det som kommer IN och kommer ut =====
class SearchResponse(BaseModel):
    question: str
    hits: list[SearchHit]


class CoursesResponse(BaseModel):
    courses: list[str]


# Body till /ask-endpointen. Samma gränser som q och k i /search
class AskRequest(BaseModel):
    question: str = Field(min_length=1, description="The question")
    k: int = Field(default=5, ge=1, le=20, description="The number of sources")
    courses: list[str] | None = Field(
        default=None,
        description="Limit the search to these courses. None searches EVERY course",
    )


class AskResponse(BaseModel):
    question: str
    answer: str
    sources: list[RerankedHit]


# Body till /quiz-endpointen. Ett quiz gäller EN kurs eller alla
class QuizRequest(BaseModel):
    course: str | None = Field(
        default=None,
        description="The course the questions come from. None draws from EVERY course",
    )
    topic: str | None = Field(
        default=None,
        min_length=1,
        description="What the questions are about. None draws random parts of the course",
    )
    count: int = Field(default=5, ge=1, le=10, description="The number of questions")
    language: Language = "Swedish"


# EN fråga på väg ut - alternativen är random och källan ligger i frågan
class QuizItem(BaseModel):
    question: str
    options: list[str]
    correct_answer: str
    explanation: str
    # Med ämne kommer källan från reranker, utan ämne är det en random chunk
    source: RerankedHit | SearchHit


class QuizResponse(BaseModel):
    course: str | None
    topic: str | None
    questions: list[QuizItem]


# Body till /exam/question-endpointen. Ett förhör gäller EN kurs eller alla
class ExamQuestionRequest(BaseModel):
    course: str | None = Field(
        default=None,
        description="The course the question comes from. None draws from EVERY course",
    )
    topic: str | None = Field(
        default=None,
        min_length=1,
        description="What the question is about. None draws random parts of the course",
    )
    language: Language = "Swedish"
    # Taket håller nere prompten i ett långt förhör
    history: list[ExamTurn] = Field(
        default=[],
        max_length=30,
        description="The earlier turns of the exam, the oldest first",
    )


class ExamQuestionResponse(BaseModel):
    # Båda är None när kursen inte täcker ämnet
    question: str | None
    source: RerankedHit | SearchHit | None


# Body till /exam/grade-endpointen. Källan pekas ut med de två numren ur /exam/question
class ExamGradeRequest(BaseModel):
    question: str = Field(min_length=1, description="The question from /exam/question")
    answer: str = Field(
        min_length=1, max_length=2000, description="The answer the student wrote"
    )
    document_id: int = Field(description="document_id of the question's source")
    chunk_index: int = Field(description="chunk_index of the question's source")
    language: Language = "Swedish"
