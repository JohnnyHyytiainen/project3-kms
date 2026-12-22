# exam_fakes.py - attrapper(mocks/stubs) för förhöret, delas mellan generation/ och api/
#
# Kod: Engelska
# Kommentarer: Svenska
#
# INGEN TESTFIL - samma upplägg som quiz_fakes.py

import json

from pydantic_ai.messages import ModelResponse, TextPart
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.profiles import ModelProfile


def exam_model(*answers, prompts=None):
    """
    Stand-in for the model behind an exam agent.
    Every call gets the next answer, a dict in the form the agent asks for.
    The prompt of each call is saved in prompts when the test passes a list.
    """
    waiting = iter(answers)

    def reply(messages, info):
        if prompts is not None:
            prompts.append(messages[-1].parts[-1].content)
        return ModelResponse(parts=[TextPart(json.dumps(next(waiting)))])

    # Agenten skickar formen som JSON-schema, mocken(attrappen) måste säga att den klarar det
    return FunctionModel(reply, profile=ModelProfile(supports_json_schema_output=True))
