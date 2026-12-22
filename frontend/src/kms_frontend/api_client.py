# api_client.py
# Kod: Engelska
# Kommentarer: Svenska

"""
Http client for KMS API, only module on the page that talk HTTP
"""

import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

# Gränsen för att ansluta till API:t, samma som openai-bibliotekets standard
CONNECT_TIMEOUT = 5.0


class ApiError(Exception):
    """
    The API gave no usable answer as output for user.
    """


# --- 1: Min client byggs en gång och lämnas ut, tänk mönstret med lifespan i APIt ---
def build_client(
    base_url: str,
    api_key: str,
    timeout: float,
    transport: httpx.BaseTransport | None = None,
) -> httpx.Client:
    """
    Returns the client the page uses to reach the API. The page builds it once
    per server process, and every visitor shares it. Every request carries the
    key in X-API-Key.

    If page is running, transport is None. Tests passes a fake API.
    timeout is the wait for the answer. Connecting has its own limit, CONNECT_TIMEOUT.
    """
    return httpx.Client(
        base_url=base_url,
        headers={"X-API-Key": api_key},
        # Två gränser: timeout för svaret, CONNECT_TIMEOUT för anslutningen
        timeout=httpx.Timeout(timeout, connect=CONNECT_TIMEOUT),
        transport=transport,
    )


# Priv funktion, FAFO!
# --- 2: Ett anrop mot API't, fyra steg. Alla anrop på sidan går hit ---
def _request(
    client: httpx.Client,
    method: str,
    path: str,
    json: dict[str, Any] | None = None,
) -> Any:
    """
    Sends one request to the API and returns the JSON body on 200.
    Raises ApiError with a message for the user if no usable answer is returned.
    """
    try:
        response = client.request(method, path, json=json)
    # Inge svar att ge == ingen statuskod som går att läsa.
    # därför nested nested errors lol
    except httpx.TimeoutException as exc:
        logger.warning("%s %s has timed out: %s", method, path, exc)
        raise ApiError("Answer took too long. Try again.") from exc
    except httpx.TransportError as exc:
        logger.warning("%s %s got no response: %s", method, path, exc)
        raise ApiError("API can't be reached right now.") from exc

    # Svar kom tillbaka, statuskod ska avgöra vad sidan visar
    if response.status_code == 200:
        return response.json()
    # Info för loggning + kort output till user
    logger.warning(
        "%s %s returned %s: %s", method, path, response.status_code, response.text
    )
    if response.status_code == 401:
        raise ApiError(
            "Page is not correctly configured. Please contact an administrator + your loved ones."
        )
    if response.status_code == 422:
        raise ApiError("Query was not accepted. Write a new one and try again.")
    if response.status_code >= 500:
        raise ApiError(
            "Websites server hit an unexpected error, here have a generic catch all 500 error."
        )
    raise ApiError("Unexpected response from the API.")


# --- 3: Fråga via /ask ---
def ask(
    client: httpx.Client,
    question: str,
    k: int,
    courses: list[str] | None = None,
) -> dict[str, Any]:
    """
    Sends user query to POST /ask endpoint and returns the answer + sources.
    courses limits the search to those courses. None searches every course.
    Raises ApiError with a message for the user if no usable answer is returned.
    """
    # courses=None blir null i JSON
    # Null i JSON == API't söker i ALLA kurser
    return _request(
        client,
        "POST",
        "/ask",
        json={"question": question, "k": k, "courses": courses},
    )


# ---- 4: Kurserna som en sökning kan BEGRÄNSAS till ---
def get_courses(client: httpx.Client) -> list[str]:
    """
    Fetches every course from GET /courses endpoint that is sorted by the API.
    Raises ApiError with a message for user if no usable or relevant answer is returned.
    """
    # API't svarar med {"courses": [course x....]}, sidan behöver BARA själva listan
    return _request(client, "GET", "/courses")["courses"]


# ===== 5: Ett quiz via /quiz-endpoint =====
def create_quiz(
    client: httpx.Client,
    *,
    course: str | None,
    topic: str | None,
    count: int,
    language: str,
) -> dict[str, Any]:
    """
    Sends the choices to POST /quiz endpoint and returns the questions,
    each with its own options, correct answer, explanation and source.
    course = None draws from EVERY course, topic = None gives RANDOM parts.

    Raises an ApiError with msg for the user if no usable answer is returned.
    """
    return _request(
        client,
        "POST",
        "/quiz",
        json={"course": course, "topic": topic, "count": count, "language": language},
    )


# ===== 6: Förhörets nästa fråga via /exam/question =====
def get_exam_question(
    client: httpx.Client,
    *,
    course: str | None,
    topic: str | None,
    language: str,
    history: list[dict[str, str]],
) -> dict[str, Any]:
    """
    Returns the next question with its source, both None when there is no question.
    """
    return _request(
        client,
        "POST",
        "/exam/question",
        json={
            "course": course,
            "topic": topic,
            "language": language,
            "history": history,
        },
    )


# ===== 7: Rättningen av ett svar via /exam/grade =====
def grade_exam_answer(
    client: httpx.Client,
    *,
    question: str,
    answer: str,
    source: dict[str, Any],
    language: str,
) -> dict[str, str]:
    """
    Returns the feedback and the verdict for one written answer.
    """
    return _request(
        client,
        "POST",
        "/exam/grade",
        json={
            "question": question,
            "answer": answer,
            "document_id": source["document_id"],
            "chunk_index": source["chunk_index"],
            "language": language,
        },
    )
