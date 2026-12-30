"""Central configuration: everything that comes from .env goes through here."""
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    voyage_api_key: str = os.getenv("VOYAGE_API_KEY", "")
    cohere_api_key: str = os.getenv("COHERE_API_KEY", "")

    postgres_user: str = os.getenv("POSTGRES_USER", "askbaquiano")
    # Coolify provides the generated password as SERVICE_PASSWORD_POSTGRES (see docker-compose.prod.yml)
    postgres_password: str = os.getenv("POSTGRES_PASSWORD") or os.getenv("SERVICE_PASSWORD_POSTGRES", "")
    postgres_db: str = os.getenv("POSTGRES_DB", "askbaquiano")
    postgres_host: str = os.getenv("POSTGRES_HOST", "localhost")
    postgres_port: int = int(os.getenv("POSTGRES_PORT", "5432"))

    qdrant_url: str = os.getenv("QDRANT_URL", "http://localhost:6333")
    elasticsearch_url: str = os.getenv("ELASTICSEARCH_URL", "http://localhost:9200")

    # API: if set, every /api/* request needs "Authorization: Bearer <token>"
    api_token: str = os.getenv("API_TOKEN", "")
    # Production sets this: with no API_TOKEN the API fails closed (503) instead of open
    require_api_token: bool = os.getenv("REQUIRE_API_TOKEN", "").lower() in ("1", "true", "yes")

    @property
    def postgres_dsn(self) -> str:
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


settings = Settings()
