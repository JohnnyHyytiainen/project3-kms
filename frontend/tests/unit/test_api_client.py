# test_api_client.py - klienten mot mock API.
# Kod: Engelska
# Kommentarer: Svenska

"""
Tests for kms_frontend.api_client.
httpx.MockTransport for mocked API, no server, no network.
"""

import json

import httpx
import pytest

from kms_frontend.api_client import (
    ApiError,
    ask,
    build_client,
    create_quiz,
    get_courses,
    get_exam_question,
    grade_exam_answer,
)

ANSWER = {"question": "q", "answer": "the answer", "sources": [{"document_id": 1}]}

# Sidans meningar till user samma text som i api_client.py
MISCONFIGURED = "Page is not correctly configured. Please contact an administrator + your loved ones."
NOT_ACCEPTED = "Query was not accepted. Write a new one and try again."
SERVER_ERROR = (
    "Websites server hit an unexpected error, here have a generic catch all 500 error."
)
UNEXPECTED = "Unexpected response from the API."
TOO_SLOW = "Answer took too long. Try again."
UNREACHABLE = "API can't be reached right now."


# ===== 1: Mocked API, sparar varje request den får =====
class FakeApi:
    """
    Answers with the given status and body, or raises the given error.
    Checks nothing.
    """

    def __init__(
        self,
        status: int = 200,
        body: dict | None = None,
        error: type[httpx.TransportError] | None = None,
    ):
        self.status = status
        self.body = body
        self.error = error
        # Testerna läser härifrån vad klienten faktiskt skickade
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.error is not None:
            raise self.error("fake error", request=request)
        return httpx.Response(self.status, json=self.body)


def make_client(
    fake: FakeApi, api_key: str = "key", timeout: float = 5.0
) -> httpx.Client:
    """
    The real build_client, with the fake API as transport.
    """
    return build_client("http://kms.test", api_key, timeout, httpx.MockTransport(fake))


# ===== 2: Det klienten skickar, två värden var, inget av dom är standardvärdet =====
@pytest.mark.parametrize("api_key", ["key-one", "key-two"])
def test_build_client_sends_the_key_in_x_api_key(api_key):
    fake = FakeApi(body=ANSWER)
    ask(make_client(fake, api_key=api_key), "q", 5)
    assert fake.requests[0].headers["X-API-Key"] == api_key


@pytest.mark.parametrize("timeout", [3.5, 42.0])
def test_build_client_sets_the_timeout(timeout):
    client = make_client(FakeApi(), timeout=timeout)
    # timeout gäller för väntan på svaret, anslutningen har egen fast cap
    assert client.timeout.read == timeout
    assert client.timeout.connect == 5.0


@pytest.mark.parametrize(
    ("question", "k", "courses"),
    [("what is a CTE?", 3, ["sql"]), ("vad är RAG?", 12, ["aiops", "linux"])],
)
def test_ask_posts_question_k_and_courses_to_ask(question, k, courses):
    fake = FakeApi(body=ANSWER)
    ask(make_client(fake), question, k, courses)
    request = fake.requests[0]
    assert request.method == "POST"
    assert request.url.path == "/ask"
    assert json.loads(request.content) == {
        "question": question,
        "k": k,
        "courses": courses,
    }


def test_ask_without_courses_sends_null():
    # Standardvärdet None ska bli null i body
    # Null i body == API ska automatiskt söka i ALLA kurser
    fake = FakeApi(body=ANSWER)
    ask(make_client(fake), "q", 5)
    assert json.loads(fake.requests[0].content)["courses"] is None


# ===== 3: Ett svar kom, statuskoden avgör =====
def test_ask_returns_the_body_on_200():
    assert ask(make_client(FakeApi(body=ANSWER)), "q", 5) == ANSWER


@pytest.mark.parametrize(
    ("status", "message"),
    [
        (401, MISCONFIGURED),
        (422, NOT_ACCEPTED),
        (500, SERVER_ERROR),
        (503, SERVER_ERROR),
        (418, UNEXPECTED),
    ],
)
def test_ask_turns_an_error_status_into_a_message_for_the_user(status, message):
    with pytest.raises(ApiError) as exc_info:
        ask(make_client(FakeApi(status=status)), "q", 5)
    assert str(exc_info.value) == message


# ===== 4: Inget svar alls =====
def test_ask_turns_a_timeout_into_the_timeout_message():
    with pytest.raises(ApiError) as exc_info:
        ask(make_client(FakeApi(error=httpx.ReadTimeout)), "q", 5)
    assert str(exc_info.value) == TOO_SLOW


def test_ask_turns_a_refused_connection_into_the_unreachable_message():
    with pytest.raises(ApiError) as exc_info:
        ask(make_client(FakeApi(error=httpx.ConnectError)), "q", 5)
    assert str(exc_info.value) == UNREACHABLE


# ===== 5: KURSERNA =====
@pytest.mark.parametrize("course_list", [["sql"], ["aiops", "linux"]])
def test_get_courses_returns_the_list_from_get_courses(course_list):
    fake = FakeApi(body={"courses": course_list})
    result = get_courses(make_client(fake))
    request = fake.requests[0]
    assert request.method == "GET"
    assert request.url.path == "/courses"
    assert result == course_list


def test_get_courses_turns_an_error_status_into_a_message_for_the_user():
    # Samma failure path som ask(), genom _request funktionen
    with pytest.raises(ApiError) as exc_info:
        get_courses(make_client(FakeApi(status=500)))
    assert str(exc_info.value) == SERVER_ERROR


# ===== 6: QUIZET =====
@pytest.mark.parametrize(
    "choices",
    [
        {"course": "python", "topic": "Bella", "count": 6, "language": "English"},
        # Utan ämne - topic == null, och API't slumpar alla källorna
        {"course": "sql", "topic": None, "count": 9, "language": "Swedish"},
    ],
)
def test_create_quiz_posts_the_choices_and_returns_the_body(choices):
    body = {"questions": [{"question": "What kind of animal is Bella?"}]}
    fake = FakeApi(body=body)
    result = create_quiz(make_client(fake), **choices)
    request = fake.requests[0]
    assert request.method == "POST"
    assert request.url.path == "/quiz"
    assert json.loads(request.content) == choices
    assert result == body


def test_create_quiz_turns_a_timeout_into_the_timeout_message():
    # Samma failure path som ask(), genom _request funktionen
    with pytest.raises(ApiError) as exc_info:
        create_quiz(
            make_client(FakeApi(error=httpx.ReadTimeout)),
            course="python",
            topic=None,
            count=5,
            language="Swedish",
        )
    assert str(exc_info.value) == TOO_SLOW


# ===== Förhöret, frågan och rättningen =====
@pytest.mark.parametrize(
    ("topic", "history"),
    [("Bella", []), (None, [{"question": "Who is Bella?", "answer": "The boss"}])],
)
def test_get_exam_question_posts_the_choices_and_the_history(topic, history):
    choices = {
        "course": "python",
        "topic": topic,
        "language": "English",
        "history": history,
    }
    body = {"question": "What does Bella want?", "source": {"document_id": 1}}
    fake = FakeApi(body=body)
    result = get_exam_question(make_client(fake), **choices)
    request = fake.requests[0]
    assert (request.method, request.url.path) == ("POST", "/exam/question")
    assert json.loads(request.content) == choices
    assert result == body


def test_grade_exam_answer_points_out_the_source():
    body = {"feedback": "World domination it is.", "verdict": "correct"}
    fake = FakeApi(body=body)
    result = grade_exam_answer(
        make_client(fake),
        question="What does Bella want?",
        answer="The world",
        source={"document_id": 4, "chunk_index": 2, "text": "Bella plots."},
        language="English",
    )
    request = fake.requests[0]
    assert (request.method, request.url.path) == ("POST", "/exam/grade")
    # Källans text stannar på sidan, API't läser den ur Postgres
    assert json.loads(request.content) == {
        "question": "What does Bella want?",
        "answer": "The world",
        "document_id": 4,
        "chunk_index": 2,
        "language": "English",
    }
    assert result == body
