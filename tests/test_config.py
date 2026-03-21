"""설정 모듈 테스트."""

from src.config import Settings


def test_settings_defaults():
    """기본 설정값이 올바른지 확인."""
    settings = Settings(
        anthropic_api_key="test-key",
        _env_file=None,  # .env 파일 무시
    )
    assert settings.llm_model == "claude-sonnet-4-20250514"
    assert settings.llm_model_small == "claude-haiku-4-5-20251001"
    assert settings.react_min_tool_calls == 3
    assert settings.react_max_tool_calls == 5
    assert settings.graph_chunk_size == 500
    assert settings.simulation_default_rounds == 5
    assert settings.ollama_enabled is True


def test_settings_override():
    """환경변수로 설정을 오버라이드할 수 있는지 확인."""
    settings = Settings(
        anthropic_api_key="test-key",
        react_max_iterations=20,
        graph_chunk_size=1000,
        _env_file=None,
    )
    assert settings.react_max_iterations == 20
    assert settings.graph_chunk_size == 1000
