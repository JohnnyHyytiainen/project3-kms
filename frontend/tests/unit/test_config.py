# test_config.py - sidans inställningar
# Kod: Engelska
# Kommentarer: Svenska

"""
Tests for kms_frontend.config. _env_file=None keeps a local frontend/.env out of the tests.
"""

import pydantic
import pytest

from kms_frontend.config import Settings

KEY = "k" * 32
URL = "http://localhost:8000/"


# ===== 1: Varje test börjar utan sidans variabler i miljön =====
@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("KMS_API_URL", "KMS_API_KEY", "KMS_API_TIMEOUT"):
        monkeypatch.delenv(name, raising=False)


# ===== 2: Det som läses in, två värden var, inga av standardvärdena =====
# HttpUrl skriver en adress utan sökväg med / på slutet
@pytest.mark.parametrize("url", ["http://localhost:8000/", "https://kms.example.com/"])
def test_reads_the_api_url(monkeypatch, url):
    monkeypatch.setenv("KMS_API_URL", url)
    monkeypatch.setenv("KMS_API_KEY", KEY)
    assert str(Settings(_env_file=None).KMS_API_URL) == url


@pytest.mark.parametrize("key", ["a" * 32, "b" * 40])
def test_reads_the_api_key(monkeypatch, key):
    monkeypatch.setenv("KMS_API_URL", URL)
    monkeypatch.setenv("KMS_API_KEY", key)
    assert Settings(_env_file=None).KMS_API_KEY == key


@pytest.mark.parametrize("timeout", ["12.5", "60"])
def test_reads_the_timeout(monkeypatch, timeout):
    monkeypatch.setenv("KMS_API_URL", URL)
    monkeypatch.setenv("KMS_API_KEY", KEY)
    monkeypatch.setenv("KMS_API_TIMEOUT", timeout)
    assert Settings(_env_file=None).KMS_API_TIMEOUT == float(timeout)


def test_timeout_is_30_seconds_when_unset(monkeypatch):
    monkeypatch.setenv("KMS_API_URL", URL)
    monkeypatch.setenv("KMS_API_KEY", KEY)
    assert Settings(_env_file=None).KMS_API_TIMEOUT == 30.0


# ===== 3: Fel konfiguration stoppar starten =====
@pytest.mark.parametrize(
    ("url", "key", "timeout"),
    [
        (None, KEY, None),  # address missing
        ("localhost:8000", KEY, None),  # adress saknar http://
        (URL, "CHANGE_ME", None),  # placeholder ur .env.example
        (URL, KEY, "0"),  # ingen väntan alls
    ],
)
def test_wrong_settings_stop_the_start(monkeypatch, url, key, timeout):
    for name, value in (
        ("KMS_API_URL", url),
        ("KMS_API_KEY", key),
        ("KMS_API_TIMEOUT", timeout),
    ):
        if value is not None:
            monkeypatch.setenv(name, value)
    with pytest.raises(pydantic.ValidationError):
        Settings(_env_file=None)


def test_an_unknown_name_in_env_file_stops_the_start(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(f"KMS_API_URL={URL}\nKMS_API_KEY={KEY}\nDB_PASSWORD=secret\n")
    with pytest.raises(pydantic.ValidationError):
        Settings(_env_file=env_file)
