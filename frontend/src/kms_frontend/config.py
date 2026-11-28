# config.py - sidans egna inställningar
# Kod: Engelska
# Kommentarer: Svenska

"""
Settings for the page. All environment reading for the page happens here.
Read from the pages own environment, or from frontend/.env when it runs locally.
"""

from pydantic import Field, HttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Adressen till APIt. HttpUrl stoppar starten om adressen saknar http:// eller https://
    KMS_API_URL: HttpUrl

    # Samma nyckel som KMS_API_KEY i API:ts .env, och samma krav: minst 32 tecken
    KMS_API_KEY: str = Field(min_length=32)

    # Sekunder att vänta på svaret. Anslutningen har sin egen fasta gräns i api_client
    KMS_API_TIMEOUT: float = Field(default=30.0, gt=0)

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")
