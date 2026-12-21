# conftest.py - fixtures som sidans tester delar på
# Kod: Engelska
# Kommentarer: Svenska

"""
Fixtures that are shared by the tests in tests/unit.
Every test runs in an empty folder with its own settings,
empty caches and a fake course list.
"""

import pytest
import streamlit as st

import kms_frontend.cache as cache

KEY = "k" * 32

COURSES = ["aiops", "linux", "sql"]


# ===== 1: Varje test körs i tom folder, egna variabler + tomma cacher =====
@pytest.fixture(autouse=True)
def page_env(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("KMS_API_URL", "http://localhost:8000")
    monkeypatch.setenv("KMS_API_KEY", KEY)
    monkeypatch.delenv("KMS_API_TIMEOUT", raising=False)
    # Cacherna lever under testprocessen, klient i cache_resource + kurslistan i cache_data
    st.cache_resource.clear()
    st.cache_data.clear()
    yield
    st.cache_resource.clear()
    st.cache_data.clear()


# ===== 2: Attrappen(fixture) för kurslistan, i varje test =====
@pytest.fixture(autouse=True)
def fake_courses(monkeypatch):
    def fake_get_courses(client):
        return COURSES

    # load_courses() slår upp get_courses i cache.py, så namnet ska bytas där inte här
    monkeypatch.setattr(cache, "get_courses", fake_get_courses)
    return COURSES
