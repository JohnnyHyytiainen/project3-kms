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


# --- 2: En request, fyra steg ---
def ask(
    client: httpx.Client,
    question: str,
    k: int,
    courses: list[str] | None = None,
) -> dict[str, Any]:
    """
    Sends user query to POST /ask endpoint and returns the answers + sources.
    courses limits the search to those corses, None searches EVERY course.

    Raise API error with a msg for the user if no usable answer is returned.
    """
    try:
        # courses=None blir till null i JSON, null i JSON == API't söker i ALLA kurser
        response = client.post(
            "/ask", json={"question": question, "k": k, "courses": courses}
        )
    # Inge svar att ge == ingen statuskod som går att läsa.
    # därför nested nested errors lol
    except httpx.TimeoutException as exc:
        logger.warning("POST /ask has timed out: %s", exc)
        raise ApiError("Answer took too long. Try again.") from exc
    except httpx.TransportError as exc:
        logger.warning("POST /ask got no response: %s", exc)
        raise ApiError("API can't be reached right now.") from exc

    # Svar kom tillbaka, statuskod ska avgöra vad sidan visar
    if response.status_code == 200:
        return response.json()
    # Info för loggning + kort output till user
    logger.warning("POST /ask returned %s: %s", response.status_code, response.text)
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
