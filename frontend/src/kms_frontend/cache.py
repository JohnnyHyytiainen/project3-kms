# Cache.py - Script för cachen(det sidan sparar mellan körningar).
# Time to live blir satt på 1 timme.
# Kod: Engelska
# Kommentarer: Svenska

"""
What the page keeps(caches) between runs:

The HTTP client and the course list.
Every page gets them from here and shares the same cache.
"""

import httpx
import streamlit as st

from kms_frontend.api_client import build_client, get_courses
from kms_frontend.config import Settings

# Konstant för hur LÄNGE kurslistan ska sparas.
# Kurserna ändras bara när korpusen byggs om.
# Korpus är LÅST till 15x kurser inför inlämning
COURSES_TTL = "1h"


# ===== 1: CLIENT =====
# Klienten byggs en gång per serverprocess, samma princip som lifespan i API't
@st.cache_resource
def get_client() -> httpx.Client:
    """
    The pages HTTP client.

    The client gets built on the first run and is reused by every later run.
    """
    # Körs enbart FÖRSTA gången, läser .env och bygger min client, sen är det svar från cachen
    settings = Settings()
    return build_client(
        # HttpUrl är sitt eget object, build_client tar emot en str
        base_url=str(settings.KMS_API_URL),
        api_key=settings.KMS_API_KEY,
        timeout=settings.KMS_API_TIMEOUT,
    )


# ===== 2: KURSLISTAN hämtas max 1 gång per COURSES_TTL, delas av ALLA besök ======
@st.cache_data(ttl=COURSES_TTL)
def load_courses(_client: httpx.Client) -> list[str]:
    """
    Every course a search can be limited to from GET /courses, kept for COURSES_TTL.

    An error(ApiError) reaches the caller and nothing is stored,
    this way the next run asks the API again.
    """
    # Streamlit hashar inte klienten, så funktionen har en enda post i cachen
    # därför _client
    return get_courses(_client)
