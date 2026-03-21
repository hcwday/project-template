"""
애플리케이션 설정
pydantic-settings 기반, .env 파일에서 자동 로드
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """전역 설정. config/.env 파일에서 환경변수를 읽는다."""

    model_config = SettingsConfigDict(
        env_file="config/.env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── LLM (Claude API 메인) ──
    anthropic_api_key: str = ""
    llm_model: str = "claude-sonnet-4-20250514"
    llm_model_small: str = "claude-haiku-4-5-20251001"
    llm_max_tokens: int = 4096
    llm_temperature: float = 0.3
    llm_timeout: int = 60

    # ── LLM 폴백 (Ollama) ──
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:14b"
    ollama_enabled: bool = True

    # ── 벡터 DB (Qdrant) ──
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "knowledge_graph"

    # ── PostgreSQL ──
    database_url: str = "postgresql+asyncpg://trendbot:dev@localhost:5432/trendbot"

    # ── FastAPI ──
    app_name: str = "TrendBot"
    app_host: str = "0.0.0.0"
    app_port: int = 8080
    debug: bool = False
    cors_origins: str = "http://localhost:3000"

    # ── 모니터링 ──
    sentry_dsn: str = ""
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"

    # ── 외부 서비스 ──
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    resend_api_key: str = ""

    # ── GraphRAG ──
    graph_chunk_size: int = 500
    graph_chunk_overlap: int = 50
    graph_batch_size: int = 3
    ontology_max_entity_types: int = 10
    ontology_max_edge_types: int = 10

    # ── ReACT ──
    react_max_iterations: int = 10
    react_min_tool_calls: int = 3
    react_max_tool_calls: int = 5

    # ── 시뮬레이션 ──
    simulation_default_rounds: int = 5
    simulation_max_agents: int = 50
    simulation_data_dir: str = "data/simulations"


@lru_cache
def get_settings() -> Settings:
    """싱글턴 설정 인스턴스를 반환한다."""
    return Settings()
