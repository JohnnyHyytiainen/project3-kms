# quiz.py
# Formen på quizet, quizagenten + frågorna från den
# Kod: Engelska
# Kommentarer: Svenska

import re
from pydantic import BaseModel, Field, model_validator
from pydantic_ai import Agent, NativeOutput

from kms.config import settings
from kms.generation.agent import build_answer_model
from kms.generation.quiz_instructions import QUIZ_INSTRUCTIONS, build_quiz_prompt
from kms.retrieval.search import SearchHit

# Regex för att ta kunna ta bort missvisande svarsalternativ som hamnar i fel ordning
OPTION_LABEL = re.compile(r"^[A-D][.):]\s+")


# ===== 1: Formen på EN fråga och på HELA svaret från modellen =====
# Samma tanke som AskResponse i API't, här är det dock MODELLEN som fyller i fälten
class QuizQuestion(BaseModel):
    question: str
    correct_answer: str = Field(description="Full text of the correct answer")
    # Exakt TRE fel svar, annan siffra och modellen får försöka igen
    wrong_answers: list[str] = Field(
        min_length=3, max_length=3, description="Full text of each wrong answer"
    )
    explanation: str
    source: int = Field(ge=1, description="Number of the source the question uses")

    # Körs när alla fält är ifyllda. Felet går tillbaka till modellen, som får försöka igen
    @model_validator(mode="after")
    def check_options(self) -> "QuizQuestion":
        """
        The correct answer is written out in full, and all four options differ.
        The page compares the chosen text with correct_answer.
        A label in front of an option, like "A", "C", is removed.
        """
        if self.correct_answer.strip(" .):").upper() in ("A", "B", "C", "D"):
            raise ValueError(
                "correct_answer is a letter, write the full text of the correct answer"
            )
        # Modellen kan ibland en bokstav framför och API't blandar sen ordningen, det leder till förvirring
        self.correct_answer = OPTION_LABEL.sub("", self.correct_answer)
        self.wrong_answers = [OPTION_LABEL.sub("", text) for text in self.wrong_answers]
        if len({self.correct_answer, *self.wrong_answers}) != 4:
            raise ValueError(
                "Two options have the same text, write four different ones"
            )
        return self


class Quiz(BaseModel):
    questions: list[QuizQuestion]


# ===== 2: Agenten =====
# Samma modell från Grunden med egen instruktion + form på svaret
quiz_agent = Agent(
    build_answer_model(
        base_url=settings.ANSWER_BASE_URL,
        api_key=settings.ANSWER_API_KEY,
        model_name=settings.ANSWER_MODEL,
    ),
    instructions=QUIZ_INSTRUCTIONS,
    # NativeOutput - formen skickas med anropet som JSON-schema
    output_type=NativeOutput(Quiz),
)


# ===== 3: Frågorna =====
def generate_quiz(
    hits: list[SearchHit], *, count: int, language: str, topic: str | None = None
) -> list[QuizQuestion]:
    """
    Sends the sources to the quiz agent and returns the questions.

    The list can be shorter than the count and
    empty when the sources dont cover the topic.
    Every question points at a source in hits.

    Tests swap the model with quiz_agent.override(model=..) and NEVER call Grunden.
    """
    result = quiz_agent.run_sync(
        build_quiz_prompt(hits, count=count, language=language, topic=topic)
    )
    # Formen känner inte till antalet källor. En fråga vars källa saknas faller bort här
    return [q for q in result.output.questions if q.source <= len(hits)]
