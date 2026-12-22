# quiz_fakes.py - attrapper(mocks/stubs) för quizet, delas mellan generation/ och api/
#
# Kod: Engelska
# Kommentarer: Svenska
#
# Används av generation/test_quiz.py + api/test_api.py scripten.
# INGEN TESTFIL - samma upplägg som search_fakes.py

import json

from pydantic_ai.messages import ModelResponse, TextPart
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.profiles import ModelProfile


def make_question(**changes):
    """
    A valid question the way the model sends it.
    A test changes only the field it is about.
    """
    question = {
        "question": "What kind of animal is Bella?",
        "correct_answer": "A rabbit",
        "wrong_answers": ["A cat", "A dog", "A rooster"],
        "explanation": "Bella is a rabbit with four paws and two long ears.",
        "source": 1,
    }
    return question | changes


def quiz_model(*answers, prompts=None):
    """
    Stand-in for the model behind quiz_agent. Every call gets the next list of questions.
    The prompt of each call is saved in prompts when the test passes a list.
    """
    waiting = iter(answers)

    def reply(messages, info):
        if prompts is not None:
            prompts.append(messages[-1].parts[-1].content)
        return ModelResponse(parts=[TextPart(json.dumps({"questions": next(waiting)}))])

    # quiz_agent skickar formen som JSON-schema, attrappen måste säga att den klarar det
    return FunctionModel(reply, profile=ModelProfile(supports_json_schema_output=True))
